# SPDX-License-Identifier: Apache-2.0
"""Run one tree's runtime tests with one of two arm64 macOS compilers: ours, or rattle-foundation/rattle's.

    run.py OUT --set ours|theirs --side ours|theirs --ours DIR --theirs DIR --rattle FILE [--shard I/N]

--set says whose tests, --side whose compiler, each with its own standard library. --ours and --theirs are the
checkouts. Which tests there are, how each is run and what it has to print are said by their
rattle/bootstrap/macos/check_programs.py for both sides. Only the build differs: their compiler has `build`, and ours
goes through the steps of rattle/tools/arm64-port/upstream-tests/suite.py. One JSON line per check goes to
OUT/results.jsonl. The runtime checks are program_test and rattle_test; those that only the interpreter or
-O3 would run are left out.
"""
import argparse
import concurrent.futures
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from threading import local as Local
import time
import traceback

PATTERNS = ["tests/...", "library/..."]
STEP_SECONDS = 600
here = Local()


def copy(source, target, ignore=None):
    if source.is_dir():
        shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True, ignore=ignore)


def assemble(top, set_name, side, comp, tests, theirs):
    """TOP/rattle: the set's tests over the compiler's library, with their harness."""
    rattle = top / "rattle"
    for part in ("compiler", "examples", "bazel", "tests"):
        copy(tests / "rattle" / part, rattle / part)
    # The library's sources are links into third_party, so that is the compiler's, with the set's tests in it.
    copy(comp / "rattle/third_party", rattle / "third_party")
    for folder in sorted((tests / "rattle/third_party").glob("**/tests")):
        target = rattle / folder.relative_to(tests / "rattle")
        shutil.rmtree(target, ignore_errors=True)
        copy(folder, target)
    copy(comp / "rattle/bazel", rattle / "bazel")
    copy(comp / "rattle/library", rattle / "library", lambda folder, names:
         ["tests"] if Path(folder).parent == comp / "rattle/library" and "tests" in names else [])
    for folder in sorted((tests / "rattle/library").glob("*/tests")):
        copy(folder, rattle / "library" / folder.parent.name / "tests")
    copy(theirs / "rattle/bootstrap/macos", rattle / "bootstrap/macos")
    # Each compiler has its own name for the target.
    mine, other = ("aarch64-macos", "arm64-macos") if side == "ours" else ("arm64-macos", "aarch64-macos")
    for root in [rattle / "tests", *sorted((rattle / "library").glob("*/tests"))]:
        for file in [*root.rglob("*.rt"), *root.rglob("*.rs")]:
            text = file.read_text(errors="surrogateescape")

            def named(found):
                line = found[0].replace(other, mine)
                if side == "ours" and mine not in line:
                    line = line.replace('"x86_64-linux"', f'"x86_64-linux", "{mine}"')
                return line

            new = re.sub(r"(?m)^#!\[targets\(.*\)\]", named, text)
            # tests/language/errors tests the line itself, and no errors_test is run here.
            if new != text:
                file.write_text(new, errors="surrogateescape")
    if set_name == "ours":
        mac_tests(rattle)
    return rattle


def mac_tests(rattle):
    """The programs of tests/rattle-mac that are Rattle alone and need no option of build.sh, as program_tests."""
    folder = rattle / "tests/rattle-mac"
    rows = [line.split("\t") for line in (folder / "expected.tsv").read_text().splitlines() if line and line[0] != "#"]
    rows = [(name, crates, int(status), None if stdout == "-" else stdout)
            for name, crates, status, stdout, options in rows if options in ("-", "--check-with-rustc")]
    (folder / "cross-darwin.stdout").write_text("file ok\nprocess ok\nthread ok\nsocket ok\n")
    rows.append(("darwin-check", "darwin/app.crates", 37, "cross-darwin.stdout"))
    said = ['load("//tests:defs.bzl", "program_test")', 'load("//bazel:rules.bzl", "rattle_library")']
    libraries = {"core", "os", "access", "global", "alloc", "heap", "std"}
    declared = set()
    for name, crates, status, stdout in rows:
        file = folder / crates
        lines = [line.split("#")[0].split() for line in file.read_text().splitlines()]
        lines = [words for words in lines if words]
        if any(words[1].startswith(("c:", "rust:")) for words in lines):
            continue
        deps = []
        for number, (crate, root, *needs) in enumerate(lines):
            root = os.path.relpath(os.path.normpath(file.parent / root), folder)
            labels = [f"//library/{it}:{it}" if it in libraries else f":{it}" for it in needs]
            given = f'root = "{root}", deps = {labels!r}'
            if number < len(lines) - 1:
                if crate not in declared:
                    declared.add(crate)
                    said.append(f'rattle_library(name = "{crate}", {given})')
                continue
            output = ""
            if stdout:
                path = os.path.normpath(folder / stdout)
                output = f', output = "//{os.path.relpath(os.path.dirname(path), rattle)}:{os.path.basename(path)}"'
            said.append(f'program_test(name = "{name}", status = {status}, interpret = False, '
                        f'no_arguments = True, {given}{output})')
    (folder / "BUILD.bazel").write_text("\n".join(said) + "\n")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def watched(cp):
    """Keeps what each program ended with and wrote, so that two failures can be told apart."""
    run_limited = cp.run_limited

    def run(words, seconds, **options):
        program = words[0] == "/bin/sh"
        if program:
            here.stage = "run"
            if here.no_arguments:  # run.sh of tests/rattle-mac gives its programs no argument
                words = [*words[:2], words[2].replace(' "$TEST_TMPDIR" <', " <")]
        done = run_limited(words, seconds, **options)
        if program:
            output = Path(options["env"]["TEST_TMPDIR"]) / "output"
            written = output.read_bytes() if output.exists() else b""
            here.seen = f"{done.returncode}:{hashlib.sha256(written).hexdigest()[:16]}"
        return done

    cp.run_limited = run


def our_builder(cp, args, rattle, out):
    """Builds with our compiler, by suite.py of our tree."""
    suite = load(args.ours / "rattle/tools/arm64-port/upstream-tests/suite.py", "suite")

    class Names(suite.Names):
        def load(self, file, *names, **renamed):
            super().load(file, *names, **renamed)
            self["runfile"] = lambda path: path
            self["select"] = lambda cases: cases.get("//conditions:default")
            self["package_name"] = lambda: self.package
            if "PROCESSOR" in names:
                self["PROCESSOR"] = ""

    targets = {}
    for build in sorted([*rattle.glob("tests/**/BUILD.bazel"), *rattle.glob("library/*/tests/**/BUILD.bazel")]):
        package = str(build.parent.relative_to(rattle))
        try:
            exec(compile(build.read_text(), str(build), "exec"), Names(build.parent, package, targets))
        except Exception as error:
            print(f"not all of {package}/BUILD.bazel was read: {error!r}", flush=True)
    runner = suite.Runner(out / "suite", rattle, targets, args.rattle)
    runner.timeout = runner.tests_timeout = STEP_SECONDS

    def translated(step):
        try:
            return step()
        except suite.Unsupported as error:
            raise cp.Unsupported(str(error))
        except suite.Failed as error:
            raise cp.Failure(str(error))

    class Ours(cp.Builder):
        def crate(self, label, is_tested=False):
            return label.removeprefix("//")

        def program(self, label, level):
            if "-O3" in level:
                raise cp.Unsupported("-O3 is not run here")
            target = targets.get(label)
            if target is None:
                raise cp.Unsupported(f"depends on {label}, which is not a test crate or the standard library")
            here.stage = "compile"
            work = Path(tempfile.mkdtemp(prefix="p-", dir=out / "work"))
            return translated(lambda: runner.program(target, "baseline" if "--baseline" in level else "dev", work))

    def unit_tests(builder, test, scratch):
        label = test.label.removeprefix("//")
        work = Path(tempfile.mkdtemp(prefix="u-", dir=out / "work"))
        here.stage = "compile"
        # suite.py raises the same Failed for a step and for a test, so the stage is read from what it says.
        try:
            return translated(lambda: runner.crate_tests(targets[label], work))
        except cp.Failure as error:
            if not re.search(r" exited -?\d+:|^ld: |^clang: ", str(error)):
                here.stage = "run"
            raise

    cp.check_unit_tests = unit_tests
    return Ours


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out", type=Path)
    parser.add_argument("--set", choices=("ours", "theirs"), required=True)
    parser.add_argument("--side", choices=("ours", "theirs"), required=True)
    parser.add_argument("--ours", type=Path, required=True)
    parser.add_argument("--theirs", type=Path, required=True)
    parser.add_argument("--rattle", type=Path, required=True)
    parser.add_argument("--shard", default="0/1")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--only", help="a regular expression that a check's name has to have")
    args = parser.parse_args()
    out = args.out.resolve()
    args.ours, args.theirs, args.rattle = args.ours.resolve(), args.theirs.resolve(), args.rattle.resolve()
    (out / "work").mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MACOSX_DEPLOYMENT_TARGET", "13.0" if args.side == "ours" else "11.0")
    trees = {"ours": args.ours, "theirs": args.theirs}
    rattle = assemble(out / "tree", args.set, args.side, trees[args.side], trees[args.set], args.theirs)
    cp = load(rattle / "bootstrap/macos/check_programs.py", "check_programs")
    watched(cp)
    if args.side == "ours":
        builder = our_builder(cp, args, rattle, out)(args.rattle, out / "cache", 1, STEP_SECONDS)
    else:
        theirs_builder = cp.Builder

        class Theirs(theirs_builder):
            def program(self, built, level):
                here.stage = "compile"
                return super().program(built, level)

            def crate(self, label, is_tested=False):
                here.stage = "compile"
                return super().crate(label, is_tested)

        builder = Theirs(args.rattle, out / "cache", 1, STEP_SECONDS)

    graph = builder.graph
    labels, unread = [], []
    for pattern in PATTERNS:
        for package in cp.packages_of(pattern):
            try:
                graph.read(package)
            except BaseException as error:
                unread.append(package)
                print(f"not all of {package}/BUILD.bazel was read: {error!r}", flush=True)
            labels += graph.packages.get(package, [])
    tests = [graph.tests[it] for it in sorted(set(labels))]
    tests = [t for t in tests if t.kind == "rattle_test" or t.kind == "program_test" and "program" not in t.attributes]
    part, parts = map(int, args.shard.split("/"))
    checks = []
    for test in tests[part::parts]:
        for name, check in cp.checks_of(builder, test).items():
            if not name.endswith("_interpreter_test") and ".o3" not in name and (not args.only or re.search(args.only, name)):
                checks.append((name, test, check))
    print(f"{len(checks)} checks of the {args.set} tests with the {args.side} compiler", flush=True)
    results = (out / "results.jsonl").open("w")
    writing = threading.Lock()

    def run(item):
        name, test, check = item
        start, note, result = time.monotonic(), "", "ok"
        here.stage, here.seen = "harness", ""
        here.no_arguments = bool(test.attributes.get("no_arguments"))
        with tempfile.TemporaryDirectory(prefix="rattle-check-") as scratch:
            try:
                if "manual" in test.attributes.get("tags", []):
                    raise cp.Unsupported("tagged manual")
                note = check(Path(scratch).resolve()) or ""
            except cp.Unsupported as error:
                result, note = "skip", str(error)
            except (cp.Failure, subprocess.TimeoutExpired) as error:
                result, note = "FAIL", str(error)
            except Exception:
                result, note = "FAIL", "the runner: " + traceback.format_exc()[-800:]
                here.stage = "harness"
        if re.match(r"\d+ of \d+ tests failed", note):
            here.stage = "run"
        row = {"set": args.set, "side": args.side, "name": name, "result": result, "stage": here.stage,
               "seen": here.seen, "note": note[:1500], "excuse": cp.reason_against(name) or "",
               "seconds": round(time.monotonic() - start, 1)}
        with writing:
            results.write(json.dumps(row) + "\n")
            results.flush()
            print(f"{result:5} {name} ({row['seconds']}s) {note[:200] if result != 'ok' else ''}", flush=True)

    # Those with loopback share ports, so they run one at a time.
    network = [it for it in checks if it[1].attributes.get("loopback")]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(run, [it for it in checks if not it[1].attributes.get("loopback")]))
    for item in network:
        run(item)
    with writing:
        results.write(json.dumps({"set": args.set, "side": args.side, "shard": args.shard, "done": True,
                                  "checks": len(checks), "unread": unread}) + "\n")
    results.close()


if __name__ == "__main__":
    main()
