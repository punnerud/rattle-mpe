# SPDX-License-Identifier: Apache-2.0
"""The crates that a program test is made of, as its BUILD.bazel files name them: the standard library's, which are
built before, and every other `rattle_library` below the program, built here in order of its dependencies.

Nothing here is particular to a system. A script gives `refuses`, which says why its system can't build a crate, and
`compile`, which makes a crate's files."""
import builtins, glob, os, pathlib, re, subprocess, threading

# The library's crates that are built before the tests, each with the ones that it names.
STANDARD = {"core": [], "os": ["core"], "access": ["core", "os"], "global": ["core"], "alloc": ["core", "global"],
            "heap": ["core", "access", "os"], "std": ["core", "access", "alloc", "global", "heap", "os"]}


class Skipped(Exception):
    """This system can't build the crate, and why."""


class NotBuilt(Exception):
    """The compiler or the linker refused it."""


class Crate:
    def __init__(self, name, root=None, words=(), below=(), files=None, library=False):
        self.name, self.root, self.words, self.library = name, root, list(words), library
        # Every crate that it stands on, each after its own.
        self.below = list(below)
        # Its `interface`, `rtc`, `object`, `rtg` and `rtb`, as `compile` makes them.
        self.files = files or {}


def label(text, package):
    """(package, name) of a label."""
    if text.startswith("//"):
        at, _, name = text[2:].partition(":")
        return at, name or at.rsplit("/", 1)[-1]
    return package, text.lstrip(":")


def rules(root, package):
    """The rules that a BUILD.bazel calls, by name: (rule, attributes)."""
    folder, found = root / package, {}

    class Names(dict):
        def __missing__(self, rule):
            if hasattr(builtins, rule):
                raise KeyError(rule)

            def call(*_, **attributes):
                if "name" in attributes:
                    found[attributes["name"]] = (rule, attributes)
                return []
            return call

    def expand(patterns, **_):
        return sorted(os.path.relpath(it, folder)
                      for pattern in patterns for it in glob.glob(str(folder / pattern), recursive=True))

    build = folder / "BUILD.bazel"
    exec(compile(build.read_text(), str(build), "exec"), Names(glob=expand, select=lambda _: [], PANICKED=132, OVERFLOWED=133))
    return found


def data_file(root, package, text, work):
    """The file that a test's `input` or `output` names. One that a genrule makes is made in `work` by its command."""
    at, name = label(text, package)
    if (root / at / name).is_file():
        return root / at / name
    for rule, attributes in rules(root, at).values():
        if rule == "genrule" and name in attributes.get("outs", []):
            command = attributes["cmd"]
            for out in attributes["outs"]:
                command = command.replace(f"$(location {out})", out)
            if "$(" not in command and "$@" not in command:
                work.mkdir(parents=True, exist_ok=True)
                if subprocess.run(["bash", "-c", command], cwd=work).returncode == 0 and (work / name).is_file():
                    return work / name
    raise Skipped(f"reads {text}, which Bazel makes and this script can't")


def words(crate, attributes):
    """A crate's own words, as bazel/proofs.bzl's `crate_words` writes them."""
    result = [word for feature in attributes.get("crate_features", []) for word in ("--feature", f"{crate}/{feature}")]
    if not attributes.get("debug_assertions", True):
        result += ["--no-debug-assertions", crate]
    if attributes.get("crate_edition"):
        result += ["--edition", f"{crate}/{attributes['crate_edition']}"]
    for variable, value in attributes.get("crate_env", {}).items():
        result += ["--env", f"{crate}/{variable}={value}"]
    return result


def root_of(root, package, attributes, stem):
    """The file of a crate's root module, from the repository's folder; None if it has none."""
    if "root" in attributes:
        at, name = label(attributes["root"], package)
        found = [f"{at}/{name}"]
    else:
        found = [f"{package}/{stem}{ending}" for ending in (".rt", ".rs")]
    return next((it for it in found if (root / it).is_file()), None)


class Crates:
    def __init__(self, root, standard, refuses, compile):
        """`standard` is the folder of the library's crates; `refuses(attributes, files)` gives a reason or None."""
        self.root, self.refuses, self.compile = root, refuses, compile
        self.made = {name: Crate(name, files={kind: standard / f"{name}.{kind}"
                                              for kind in ("interface", "rtc", "object", "rtg", "rtb")}, library=True)
                     for name in STANDARD}
        for name, its in STANDARD.items():
            self.made[name].below = self.closure([self.made[it] for it in its])
        self.lock, self.locks = threading.Lock(), {}

    def closure(self, crates):
        found = []
        for crate in crates:
            for it in [*crate.below, crate]:
                if it not in found:
                    found.append(it)
        return found

    def below(self, package, deps, core=True):
        """Every crate under a crate of `package` with these `deps`."""
        direct = [self.made["core"]] if core else []
        direct += [self.library(*label(dep, package)) for dep in deps]
        return self.closure(direct)

    def library(self, package, name):
        if package == f"library/{name}" and name in STANDARD:
            return self.made[name]
        key = f"//{package}:{name}"
        with self.lock:
            once = self.locks.setdefault(key, threading.Lock())
        with once:
            if key not in self.made:
                try:
                    self.made[key] = self.build(package, name, key)
                except (Skipped, NotBuilt) as error:
                    self.made[key] = error
            if isinstance(self.made[key], Exception):
                raise self.made[key]
            return self.made[key]

    def build(self, package, name, key):
        try:
            rule, attributes = rules(self.root, package)[name]
        except (OSError, KeyError):
            raise Skipped(f"depends on {key}, which its BUILD.bazel does not name as a rule")
        if rule != "rattle_library":
            raise Skipped(f"depends on {key}, a {rule}, which this script does not build")
        stem = root_of(self.root, package, attributes, "src/lib")
        if stem is None:
            raise NotBuilt(f"its library {key}: no root file")
        files = [self.root / stem, *sorted((self.root / package / "src").rglob("*.r[st]"))]
        if reason := self.refuses(attributes, files):
            raise Skipped(f"its library {key} {reason}")
        below = self.below(package, attributes.get("deps", []), attributes.get("uses_core", True))
        crate_name = name.partition(".")[0]
        # Only a crate in its own folder of //library is the standard library's.
        crate = Crate(crate_name, stem, words(crate_name, attributes), below, library=package == f"library/{crate_name}")
        try:
            self.compile(crate, re.sub(r"\W", "_", key.strip("/")))
        except NotBuilt as error:
            raise NotBuilt(f"its library {key}: {error}")
        return crate
