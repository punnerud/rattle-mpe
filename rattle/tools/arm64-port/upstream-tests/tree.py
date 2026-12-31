# SPDX-License-Identifier: Apache-2.0
"""Run this tree's own tests without Bazel: //compiler:runs, and the tests of library/, examples/ and tools/.

    tree.py OUT --antt ANTT [--image DIR] [--group runs|library|examples|tools] [--shard I/N] [--only PATTERN]
    tree.py OUT --inventory

It reads the BUILD files and builds and runs each target as suite.py does for upstream's tests. The tests are
those of a copy of HEAD in OUT/source, which gets the generated crates and, as the compiler's own build does
(M4.2's add-a64-targets.py), `aarch64-macos` beside every `#![targets("x86_64-linux")]`; OUT/targets.txt lists those.

A proof (theorem_test, verdict_test) is not checked here, and what cannot say anything on arm64 macOS has its
reason in NOT_HERE. Both are rows with that reason, never silently left out. Resumable, like suite.py.
"""
import argparse
import concurrent.futures
import csv
import fnmatch
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

import suite

ROOT = suite.ROOT
REPOSITORY = ROOT.parent
TOPS = ("compiler", "library", "examples", "tools")
# What Bazel would not have to be told, since it runs on x86-64 Linux. Each reason is about what the test's subject is.
NOT_HERE = {
    "examples/exprc/cli:run_test": "the example compiles to an x86-64 Linux executable (exprc/src/elf.rt), which the test runs",
    "examples/ray_tracer/demo:run_test": "the program's kernel is x86-64 AVX2 or AVX-512 assembly (ray_tracer/avx2/machine)",
    "tools/tracer/tests/relay:relay_test": "the tracer reads and patches x86-64 ELF executables only (tracer/src/instrument/elf.rt)",
    "tools/tracer/tests/relay:relay.baseline_test": "the tracer reads and patches x86-64 ELF executables only",
    "tools/tracer/tests/relay:relay.o3_test": "the tracer reads and patches x86-64 ELF executables only",
    "tools/stack-depth/tests/*": "stack-depth finds frames in x86-64 machine code (stack-depth/src/frames.rt)",
}
PROOFS = {
    "theorem_test": "a proof: this run checks none. ci-proofs.yml checks proofs",
    "verdict_test": "gets a proof verdict: this run checks no proofs. ci-proofs.yml checks them",
}
ANTT_CRATE = "compiler/antt:antt"
GNU = ":".join(f"/opt/homebrew/opt/{p}/libexec/gnubin" for p in ("coreutils", "findutils", "gawk", "gnu-sed", "grep"))


class TreeNames(suite.Names):
    """What the BUILD files of this tree use beyond those of tests/."""

    def load(self, file, *names, **renamed):
        super().load(file, *names, **renamed)
        if file.endswith(":defs.bzl") and "typeck/tests" in file + self.package and "program_test" in names:
            self["program_test"] = self.rule("data_test")  # another rule of the same name
        self["runfile"] = lambda path: path
        self["select"] = lambda cases: cases.get("//conditions:default")
        self["package_name"] = lambda: self.package
        if "PROCESSOR" in names:
            self["PROCESSOR"] = ""


def evaluate(top):
    targets = {}
    for folder in TOPS:
        for build in sorted((top / folder).rglob("BUILD.bazel")):
            package = str(build.parent.relative_to(top))
            if package == "compiler/antt-facade":  # rules_rust's crates: facade-tests.sh runs its tests
                continue
            try:
                exec(compile(build.read_text(), str(build), "exec"), TreeNames(build.parent, package, targets))
            except Exception as e:  # What was declared above the line stays; a test below it is missed, so say it.
                print(f"tree: {package}/BUILD.bazel: not all of it was read: {e!r}", file=sys.stderr)
    return targets


def inventory(targets):
    """(group, label, rule, variant) of every test in scope, each once."""
    every = [("runs", suite.absolute(x, "compiler")) for x in targets["compiler:runs"]["tests"]]
    listed = {label for _, label in every}
    every += [(label.split("/")[0], label) for label, t in targets.items()
              if label.split("/")[0] in TOPS[1:] and t["kind"].endswith("_test") and label not in listed]
    for group, label in every:
        t = targets.get(label)
        if t is None:
            yield group, label, "missing", "-"
            continue
        if t["kind"] != "program_test":
            yield group, label, t["kind"], "-"
        else:
            for _, _, kind, variant in suite.rows({label: t}):
                yield group, label, kind, variant


def excluded(targets, row):
    _, label, kind, variant = row
    if kind == "missing":
        return "fail", "//compiler:runs names it, and no BUILD file that was read declares it"
    for pattern, reason in NOT_HERE.items():
        if fnmatch.fnmatch(label, pattern):
            return "skip", reason
    if kind in PROOFS:
        return "unrun", PROOFS[kind]
    return suite.excluded(targets[label], variant)


class TreeRunner(suite.Runner):
    tests_timeout = 7200

    def __init__(self, out, top, targets, rattle, image):
        self.image = image
        super().__init__(out, top, targets, rattle)

    def root(self, t):
        # A generated crate's root is a genrule's output, which generate.sh writes under build/.
        generated = self.top / "build" / t["package"] / "src/lib.rt"
        if generated.exists():
            return generated
        return super().root(t)

    def direct(self, t):
        found = []
        for label in super().direct(t):
            while self.targets.get(label, {}).get("kind") == "alias":
                label = suite.absolute(self.targets[label]["actual"], self.targets[label]["package"])
            found.append(label)
        return found

    def foreign(self, t, below, work):
        # compiler/antt calls Rust, which the link takes from the compiler's own image.
        if ANTT_CRATE in below and self.image:
            below = [d for d in below if d != ANTT_CRATE]
        return super().foreign(t, below, work)

    def link(self, t, name, objects, native, work, exe):
        if not any("compiler-antt-antt" in str(o) for o in objects):
            return super().link(t, name, objects, native, work, exe)
        if not self.image:
            raise suite.Unsupported("calls Rust through compiler/antt: give --image")
        linked = work / "linked.o"
        options = [x for size in ("stack_size", "table_space", "foreign_stack") if t.get(size)
                   for x in ("--" + size.replace("_", "-"), t[size])]
        self.step(work / "build.log", "link", "--unproved", "--library-crates", ",".join(suite.STD), "--crate-name", name,
                  *options, "--output", linked, *objects)
        # As tools/release/build-native.sh links the compiler itself.
        libs = [x for x in (self.image / "native-static-libs").read_text().split() if x != "-lSystem"]
        done = subprocess.run(["cc", "-arch", "arm64", linked, *self.runtime, *native, self.image / "librattle_image.a",
                               *libs, "-Wl,-dead_strip", "-o", exe], capture_output=True, text=True)
        if done.returncode:
            raise suite.Failed("ld: " + " ".join(done.stderr.split())[:300])

    def script(self, t, work):
        """An sh_test: its script, with each $(rootpath X) built or found, in the workspace's root."""
        scratch = work / "scratch"
        scratch.mkdir()

        def word(text):
            found = re.fullmatch(r"\$\(rootpath (.+)\)", text)
            if not found:
                return text
            label = suite.absolute(found[1], t["package"])
            program = self.targets.get(label)
            if program is None or program["kind"] != "rattle_binary":
                return self.top / label.replace(":", "/")
            folder = work / program["name"]
            folder.mkdir()
            return self.program(program, "baseline" if program.get("baseline") else "dev", folder)

        words = [word(x) for x in t.get("args", [])]
        with (work / "log").open("wb") as log:
            done = subprocess.run([suite.BASH, t["folder"] / t["srcs"][0], *words], cwd=self.top,
                                  env=dict(os.environ, TEST_TMPDIR=str(scratch), PATH=f"{GNU}:{os.environ['PATH']}"),
                                  stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=900)
        if done.returncode:
            last = ((work / "log").read_text(errors="replace").strip().splitlines() or [""])[-1][:200]
            raise suite.Failed(f"the script exited {done.returncode}: {last}")
        return "exit 0"

    def __call__(self, row):
        _, label, kind, variant = row
        reason = excluded(self.targets, row)
        if reason:
            return reason
        if kind != "sh_test":
            try:
                return super().__call__(row)
            except Exception as e:  # A shape of target that the runner does not know is a finding, not the end of the run.
                return "fail", f"the runner could not run it: {e!r}"[:300]
        work = self.out / "cases" / re.sub(r"[^\w.]", "-", f"{label}-{variant}")
        subprocess.run(["rm", "-rf", work], check=True)
        work.mkdir(parents=True)
        try:
            return "pass", self.script(self.targets[label], work)
        except suite.Unsupported as e:
            return "skip", str(e)
        except suite.Failed as e:
            return "fail", str(e)
        except subprocess.TimeoutExpired as e:
            return "fail", f"timeout after {e.timeout} s"
        except Exception as e:
            return "fail", f"the runner could not run it: {e!r}"[:300]


def prepare(out, antt):
    """OUT/source/rattle: HEAD's sources, with the generated crates and aarch64-macos among the targets."""
    source = out / "source"
    top = source / "rattle"
    if (out / "prepared").exists():
        return top
    subprocess.run(["rm", "-rf", source], check=True)
    source.mkdir(parents=True)
    archive = subprocess.run(["git", "archive", "HEAD", "antt", "rattle", "x86-model"], cwd=REPOSITORY, check=True,
                             capture_output=True).stdout
    subprocess.run(["tar", "-xf", "-"], cwd=source, input=archive, check=True)
    if antt:
        release = top / "build/cargo-mac/release"
        release.mkdir(parents=True)
        subprocess.run(["install", "-m", "755", antt, release / "antt"], check=True)
        with (out / "generate.log").open("wb") as log:
            subprocess.run([suite.BASH, "tools/arm64-port/W8.4/generate.sh", "."], cwd=top, check=True, stdout=log,
                           stderr=subprocess.STDOUT, env=dict(os.environ, RATTLE_TARGET="aarch64-macos",
                                                              ANTT=str(release / "antt")))
    roots = []
    for label, t in evaluate(top).items():
        if t["kind"] in ("rattle_library", "rattle_binary", "program_test", "printed_crate") and not label.startswith("library/"):
            stem = "src/lib" if t["kind"] in ("rattle_library", "printed_crate") else "src/main"
            found = [p for p in ([t["folder"] / t["root"]] if "root" in t else [t["folder"] / f"{stem}{e}" for e in (".rt", ".rs")])
                     if p.is_file()]
            roots += [f"{t['name']} {p}" for p in found[:1]]
    (out / "roots.crates").write_text("\n".join(roots) + "\n")
    subprocess.run([sys.executable, "-B", ROOT / "tools/arm64-port/M4.2/add-a64-targets.py", top, out / "roots.crates",
                    out / "targets.txt"], check=True)
    (out / "prepared").touch()
    return top


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inventory", action="store_true", help="only list the targets, with their exclusions")
    parser.add_argument("--antt", type=Path, help="the antt that generates the generated crates")
    parser.add_argument("--image", type=Path, help="folder with build-native's librattle_image.a and native-static-libs")
    parser.add_argument("--group", action="append", choices=("runs",) + TOPS[1:])
    parser.add_argument("--only", action="append", default=[])
    parser.add_argument("--shard", default="1/1", help="I/N: run only every Nth row, starting at the Ith")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    top = prepare(out, args.antt and args.antt.resolve())
    targets = evaluate(top)
    every = list(inventory(targets))
    path = out / "verdicts.tsv"
    known = {}
    if path.exists():
        with path.open(newline="") as stream:
            known = {tuple(r[:4]): (r[4], r[5]) for r in csv.reader(stream, delimiter="\t") if r[0] != "suite"}

    def save():
        with path.with_suffix(".new").open("w", newline="") as stream:
            writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
            writer.writerow(["suite", "label", "rule", "variant", "status", "detail"])
            for row in every:
                writer.writerow([*row, *(known.get(row) or excluded(targets, row) or ("unrun", "not selected"))])
        path.with_suffix(".new").replace(path)

    if not args.inventory:
        if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
            sys.exit("run natively on Apple Silicon")
        rattle = Path(os.environ.get("RATTLE_BIN") or sys.exit("set RATTLE_BIN")).resolve()
        os.nice(10)
        os.environ.setdefault("MACOSX_DEPLOYMENT_TARGET", "13.0")
        native = TreeRunner(out, top, targets, rattle, args.image and args.image.resolve())
        modelled = suite.Runner(out, top, targets, rattle, linux_calls=True)
        part, parts = map(int, args.shard.split("/"))
        mine = [r for r in every if (not args.group or r[0] in args.group)
                and (not args.only or any(fnmatch.fnmatch(r[1], p) for p in args.only))]
        todo = [r for r in mine[part - 1::parts] if known.get(r, ("unrun",))[0] == "unrun" and not excluded(targets, r)]
        saved = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            futures = {pool.submit(modelled if r[3] == "interpret" else native, r): r for r in todo}
            for future in concurrent.futures.as_completed(futures):
                row = futures[future]
                try:
                    known[row] = future.result()
                except Exception as e:
                    known[row] = "fail", f"the runner could not run it: {e!r}"[:300]
                print(*row[1:], *known[row], flush=True)
                if time.monotonic() - saved > 30:
                    save()
                    saved = time.monotonic()
    save()
    with path.open(newline="") as stream:
        verdicts = {tuple(r[:4]): (r[4], r[5]) for r in csv.reader(stream, delimiter="\t") if r[0] != "suite"}
    suite.summary(verdicts)
    return int(any(s == "fail" for s, _ in verdicts.values()))


if __name__ == "__main__":
    sys.exit(main())
