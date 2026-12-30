#!/usr/bin/env python3
# tests.py WORK [NAME...]: builds the original's program tests (tests/**/BUILD.bazel, `program_test`) for
# aarch64-linux with the baseline generator, or with $LEVEL=quick or o3, from $RATTLE (a compiler with the A64
# assembler) and $LINK (link_linux_arm64). NAME is a label such as tests/programs/hello:hello, or a part of one. It writes
# WORK/results.tsv and WORK/built: for each program that was built, ID and ID.{out,status,args,env,in,limits,signal}, and
# skipped.txt with the others and why, which run.sh reads. EXPERIMENTAL: nothing about arm64 Linux is verified.
import concurrent.futures, os, shutil, subprocess, sys, threading

HERE = os.path.dirname(os.path.realpath(__file__))
TOP = os.path.realpath(HERE + "/../..")  # rattle/
LIBRARIES = {"core": [], "os": ["core"], "access": ["core", "os"], "global": ["core"], "alloc": ["core", "global"],
             "heap": ["core", "access", "os"], "std": ["core", "access", "alloc", "global", "heap", "os"]}
LIBRARY = ",".join(LIBRARIES)
SECONDS = 300  # for one step
# How the objects are made: baseline, quick (a dev build) or o3.
LEVEL = os.environ.get("LEVEL", "baseline")
if LEVEL not in ("baseline", "quick", "o3"):
    sys.exit(f"LEVEL={LEVEL} is none of baseline, quick and o3")
if LEVEL == "o3":
    SECONDS = 3600  # O3 of a library takes many minutes, and this compiler is not an optimized one


def calls_of(folder):
    """The rules that a BUILD.bazel calls, as (rule, attributes)."""
    calls = []

    class Rules(dict):
        def __missing__(self, rule):
            return lambda *a, **k: calls.append((rule, k)) or []

    names = Rules(load=lambda *a, **k: None, glob=lambda *a, **k: [], select=lambda d: [], range=range, len=len, str=str,
                  dict=dict, list=list, PANICKED=132, OVERFLOWED=133)
    with open(f"{TOP}/{folder}/BUILD.bazel") as f:
        exec(f.read(), names)
    return calls


def label(text, folder):
    """(folder, name) of a label."""
    if text.startswith("//"):
        at, _, name = text[2:].partition(":")
        return at, name or at.rsplit("/", 1)[-1]
    return folder, text.lstrip(":")


class Refused(Exception):
    pass


class Builder:
    def __init__(self, work):
        self.work = os.path.abspath(work)
        self.rattle, self.link = os.environ["RATTLE"], os.environ["LINK"]
        self.made, self.packages = {}, {}
        self.lock, self.locks = threading.Lock(), {}

    def once(self, key):
        with self.lock:
            return self.locks.setdefault(key, threading.RLock())

    def run(self, words, cwd):
        try:
            done = subprocess.run(["nice", "-n", "20", *words], cwd=cwd, capture_output=True, text=True, errors="replace",
                                  timeout=SECONDS)
        except subprocess.TimeoutExpired:
            raise Refused(f"a step takes over {SECONDS} s")
        if done.returncode:
            text = (done.stderr or done.stdout).strip().splitlines()
            raise Refused(next((l for l in text if l.startswith("error")), text[0] if text else f"exit {done.returncode}")[:200])

    def package(self, folder):
        if folder not in self.packages:
            try:
                self.packages[folder] = {k.get("name"): (rule, k) for rule, k in calls_of(folder)}
            except Exception as error:
                raise Refused(f"can't read {folder}/BUILD.bazel: {error}")
        return self.packages[folder]

    def dependency(self, at, name):
        """The crate of a dependency: its key."""
        if at.startswith("library/") and at.split("/", 1)[1] in LIBRARIES and name == at.split("/", 1)[1]:
            key = name
            with self.once(key):
                if key not in self.made:
                    below = [self.dependency(f"library/{d}", d) for d in LIBRARIES[key]]
                    self.crate(key, key, f"{TOP}/library/{key}/src/lib.rt", below)
            return key
        rule, attributes = self.package(at).get(name, (None, None))
        if rule != "rattle_library":
            raise Refused(f"depends on a {rule}")
        key = f"{at}:{name}"
        with self.once(key):
            if key not in self.made:
                self.plain(attributes)
                below = self.below(at, attributes.get("deps", []))
                crate_name = attributes.get("crate_name", name)
                words = self.conditions(crate_name, attributes)
                self.crate(key, crate_name, self.root(at, attributes, "src/lib"), below, words)
        return key

    def plain(self, attributes):
        if attributes.get("processor"):
            raise Refused("not for this machine: it is for x86-64 processors (`processor`)")
        for name in ("cc_deps", "rust_deps"):
            if attributes.get(name) is not None:
                raise Refused("foreign code: nothing links C for this target yet")

    def conditions(self, name, attributes):
        """A crate's own words, as bazel/proofs.bzl's `crate_words` writes them."""
        words = [w for f in attributes.get("crate_features", []) for w in ("--feature", f"{name}/{f}")]
        if not attributes.get("debug_assertions", True):
            words += ["--no-debug-assertions", name]
        if attributes.get("crate_edition"):
            words += ["--edition", f"{name}/{attributes['crate_edition']}"]
        for variable, value in attributes.get("crate_env", {}).items():
            words += ["--env", f"{name}/{variable}={value}"]
        return words

    def below(self, folder, deps):
        keys = [self.dependency("library/core", "core")]
        keys += [self.dependency(*label(d, folder)) for d in deps]
        closure = []

        def visit(key):
            if key not in closure:
                for d in self.made[key][1]:
                    visit(d)
                closure.append(key)

        for key in keys:
            visit(key)
        return closure

    def root(self, folder, attributes, stem):
        if root := attributes.get("root"):
            at, name = label(root, folder)
            return f"{TOP}/{at}/{name}"
        for ending in (".rt", ".rs"):
            if os.path.exists(f"{TOP}/{folder}/{stem}{ending}"):
                return f"{TOP}/{folder}/{stem}{ending}"
        raise Refused(f"no {stem}")

    def crate(self, key, name, root, below, words=()):
        out = f"{self.work}/crates/{key.replace('/', '_').replace(':', '__')}"
        os.makedirs(out, exist_ok=True)
        deps = [w for d in below for w in ("--interface", f"{self.made[d][0]}/it.interface",
                                           "--codegen-interface", f"{self.made[d][0]}/it.rtc")]
        common = ["--library-crates", LIBRARY, "--crate-name", name, "--target", "aarch64-linux", *words]
        if not (os.environ.get("REUSE") and os.path.exists(f"{out}/done")):
            self.run([self.rattle, "interface", *common, "--output", f"{out}/it.interface", "--codegen-output",
                      f"{out}/it.rtc", *deps, root], out)
            if LEVEL == "baseline":
                self.run([self.rattle, "object", *common, "--baseline", "--threads", "2", "--output", f"{out}/it.object",
                          *deps, root], out)
            else:
                self.run([self.rattle, "bodies", *common, "--output", f"{out}/it.rtb", "--export-output",
                          f"{out}/it.rtg", *deps, root], out)
                # O3 reads every body below, and Quick only what the crates below export. Neither falls back to the
                # baseline generator here: a refusal is what the test is to show.
                read = "it.rtb" if LEVEL == "o3" else "it.rtg"
                self.run([self.rattle, "object", "--library-crates", LIBRARY, "--crate-name", name, "--target",
                          "aarch64-linux", "--threads", "2", "--output", f"{out}/it.object", f"{out}/it.rtb",
                          *[f"{self.made[d][0]}/{read}" for d in below], *(["-O3"] if LEVEL == "o3" else [])], out)
            open(f"{out}/done", "w").close()
        self.made[key] = (out, below)

    def program(self, folder, attributes):
        self.plain(attributes)
        name = attributes["name"]
        if name.endswith(".v3"):
            raise Refused("not for this machine: it is for x86-64-v3 processors")
        below = self.below(folder, attributes.get("deps", []))
        key = f"{folder}:{name}!"
        self.crate(key, name, self.root(folder, attributes, "src/main"), below, self.conditions(name, attributes))
        program = f"{self.made[key][0]}/program"
        sizes = [w for n in ("stack_size", "table_space") if attributes.get(n) for w in (f"--{n.replace('_', '-')}", str(attributes[n]))]
        objects = [f"{self.made[d][0]}/it.object" for d in [*below, key]]
        self.run([self.link, "link", "--unproved", "--target", "aarch64-linux", "--library-crates", LIBRARY,
                  "--crate-name", name, "--output", program, *sizes, *objects], self.made[key][0])
        return program

    def keep(self, folder, attributes, program):
        """What run.sh needs of one test."""
        name = attributes["name"]
        ident = folder.removeprefix("tests/").removeprefix("tools/linux-arm64-trial/").replace("/", "-")
        ident = ident if ident.rsplit("-", 1)[-1] == name else f"{ident}-{name}"
        at = f"{self.work}/built/{ident}"
        os.makedirs(f"{self.work}/built", exist_ok=True)

        def file_of(key):
            if not attributes.get(key):
                return b""
            its, leaf = label(attributes[key], folder)
            with open(f"{TOP}/{its}/{leaf}", "rb") as f:
                return f.read()

        shutil.copy(program, at)
        arguments = attributes.get("arguments") or ["@scratch"]
        parts = {"out": file_of("output"), "in": file_of("input"),
                 "status": f"{attributes.get('status', 0)}\n".encode(),
                 "args": "".join(f"{a}\n" for a in arguments).encode(),
                 "signal": attributes.get("signal", "").encode(),
                 "env": "".join(f"{k}={v}\n" for k, v in attributes.get("variables", {}).items()).encode(),
                 "limits": "".join(f"{l}\n" for l in attributes.get("ulimits", ["-s 8192"])).encode()}
        for ending, data in parts.items():
            with open(f"{at}.{ending}", "wb") as f:
                f.write(data)
        return ident


def main():
    work, wanted = sys.argv[1], sys.argv[2:]
    builder = Builder(work)
    os.makedirs(work, exist_ok=True)
    folders = sorted(os.path.relpath(root, TOP) for root, _, files in os.walk(f"{TOP}/tests") if "BUILD.bazel" in files)
    folders.append("tools/linux-arm64-trial/programs")
    for library in LIBRARIES:
        builder.dependency(f"library/{library}", library)
    tests = []
    lines = []
    for folder in folders:
        try:
            calls = calls_of(folder)
        except Exception as error:
            lines.append(f"{folder}\trefused\tcan't read its BUILD.bazel: {error}")
            continue
        for rule, attributes in calls:
            its = f"{folder}:{attributes.get('name')}"
            if rule == "program_test" and (not wanted or any(w in its for w in wanted)):
                tests.append((its, folder, attributes))

    def build(test):
        its, folder, attributes = test
        try:
            program = builder.program(folder, attributes)
            return f"{its}\tbuilt\t{builder.keep(folder, attributes, program)}"
        except Refused as error:
            return f"{its}\trefused\t{error}"
        except OSError as error:
            return f"{its}\trefused\t{str(error)[:200]}"

    os.makedirs(f"{work}/built", exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS") or os.cpu_count())) as pool:
        lines += pool.map(build, tests)
    with open(f"{work}/results.tsv", "w") as results:
        results.writelines(line + "\n" for line in lines)
    fields = [line.split("\t") for line in lines]
    with open(f"{work}/built/skipped.txt", "w") as skipped:
        skipped.writelines(f"{f[0]}\t{f[2]}\n" for f in fields if f[1] == "refused")
    built = sum(f[1] == "built" for f in fields)
    print(f"{len(lines)} tests: {built} built, {len(lines) - built} not built")
    if not built:
        sys.exit(1)


if __name__ == "__main__":
    main()
