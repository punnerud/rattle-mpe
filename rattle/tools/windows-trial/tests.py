#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tests.py --rattle R --linker L --lib DIR --out OUT [--jobs N]: builds the original's program tests of the standard
library (tests/library) for x86_64-windows, as their BUILD.bazel files name them, with the baseline generator.

EXPERIMENTAL: nothing about Windows is verified. DIR has the library's interfaces, layouts and objects for that
target, as build.sh leaves them. OUT gets the programs, the files that they are compared with, and tests.json, which
run-tests.py reads on Windows. A test that is skipped is listed there with why. No expected value is changed."""
import argparse, builtins, concurrent.futures, glob, json, os, pathlib, re, shutil, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIBRARIES = ["core", "os", "access", "global", "alloc", "heap", "std"]
# A shell reports 132 for a program that dies of SIGILL (a panic) and 133 for SIGTRAP (a stack overflow). The same
# two ends on Windows give these codes.
STATUS = {132: 0xC000001D, 133: 0xC00000FD}


def targets():
    for build in sorted((ROOT / "tests/library").glob("*/BUILD.bazel")):
        package = build.parent.relative_to(ROOT).as_posix()
        found = []

        def program_test(name, **attributes):
            found.append((f"{package}:{name}", build.parent, attributes))

        # The names that a BUILD file may use: every rule but program_test is left alone.
        class Names(dict):
            def __missing__(self, key):
                if hasattr(builtins, key):
                    raise KeyError(key)
                return lambda *_, **__: None

        def expand(patterns, **_):
            return sorted(os.path.relpath(it, build.parent)
                          for pattern in patterns for it in glob.glob(str(build.parent / pattern), recursive=True))

        exec(compile(build.read_text(), str(build), "exec"),
             Names(program_test=program_test, glob=expand, PANICKED=132, OVERFLOWED=133))
        yield from found


def why_skipped(folder, attributes):
    """Why a test says nothing about Windows, or why this script cannot build it; None if it is built."""
    if attributes.get("signal"):
        return "sends a Unix signal"
    if attributes.get("ulimits", ["-s 8192"]) != ["-s 8192"]:
        return "sets limits of the Unix shell (ulimit)"
    if attributes.get("cc_deps"):
        return "links C that is built for Linux"
    deps = [d for d in attributes.get("deps", []) if d not in ("//library/std", "//library/core")]
    if deps:
        return "has a library of its own, which this script does not build yet"
    for source in attributes.get("srcs", []):
        text = (folder / source).read_text() if (folder / source).is_file() else ""
        if re.search(r"std::os::(unix|linux)\b|os::\{[^}]*\b(unix|linux)\b", text):
            return "uses std::os::unix or std::os::linux"
        if re.search(r'\bextern\s+"C"\s*\{', text):
            return "calls C functions of Linux"
        if re.search(r"\basm!\s*\(", text):
            return "has inline assembly (Linux system calls)"
    return None


def main():
    parser = argparse.ArgumentParser()
    for name in ("rattle", "linker", "lib", "out"):
        parser.add_argument("--" + name, required=True, type=lambda p: pathlib.Path(p).resolve())
    parser.add_argument("--jobs", type=int, default=os.cpu_count())
    parser.add_argument("--threads", type=int, default=2, help="of one compiler")
    parser.add_argument("--only", help="a regular expression of names")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    def build(target):
        name, folder, attributes = target
        entry = {"name": name}
        reason = why_skipped(folder, attributes)
        if reason:
            return entry | {"skipped": reason}
        stem = re.sub(r"\W", "_", name.removeprefix("tests/library/"))
        work = args.out / "work" / stem
        work.mkdir(parents=True, exist_ok=True)
        core_only = "//library/std" not in attributes.get("deps", [])
        libraries = ["core"] if core_only else LIBRARIES
        common = ["--library-crates", ",".join(LIBRARIES), "--crate-name", name.split(":")[1].replace(".", "_"), "--target", "x86_64-windows", "--threads", str(args.threads)]
        for library in libraries:
            common += ["--interface", str(args.lib / f"{library}.interface"),
                       "--codegen-interface", str(args.lib / f"{library}.rtc")]
        # The root as Bazel names it, from the repository's folder: a program may print it.
        stems = [attributes["root"]] if "root" in attributes else ["src/main.rt", "src/main.rs"]
        roots = [folder / s for s in stems if (folder / s).is_file()]
        if not roots:
            return entry | {"not_built": "no root file"}
        root = roots[0].relative_to(ROOT).as_posix()
        steps = [
            [args.rattle, "interface", *common, "--output", work / "app.interface", "--codegen-output", work / "app.rtc", root],
            [args.rattle, "object", *common, "--baseline", "--output", work / "app.object", root],
            [args.linker, "link", "--library-crates", ",".join(LIBRARIES), "--crate-name", common[3], "--unproved",
             "--target", "x86_64-windows", "--output", args.out / f"{stem}.exe",
             *[args.lib / f"{library}.object" for library in sorted(libraries, key=lambda l: l + ".object")],
             work / "app.object"],
        ]
        for step in steps:
            try:
                done = subprocess.run([str(word) for word in step], cwd=ROOT, capture_output=True, timeout=600)
            except subprocess.TimeoutExpired:
                return entry | {"not_built": "the compiler did not end in ten minutes"}
            if done.returncode:
                errors = done.stderr.decode(errors="replace")
                first = next((line for line in errors.splitlines() if line.startswith("error")), errors[:300])
                return entry | {"not_built": first[:300]}
        entry |= {"exe": f"{stem}.exe", "status": STATUS.get(attributes.get("status", 0), attributes.get("status", 0)),
                  "arguments": attributes.get("arguments", []), "variables": attributes.get("variables", {})}
        for key in ("input", "output"):
            if attributes.get(key):
                shutil.copy(folder / attributes[key], args.out / f"{stem}.{key}")
                entry[key] = f"{stem}.{key}"
        return entry

    chosen = [t for t in targets() if not args.only or re.search(args.only, t[0])]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        entries = list(pool.map(build, chosen))
    shutil.rmtree(args.out / "work", ignore_errors=True)
    (args.out / "tests.json").write_text(json.dumps(entries, indent=1) + "\n")
    built = sum("exe" in e for e in entries)
    print(f"{len(entries)} tests: {built} built, {sum('not_built' in e for e in entries)} not built, "
          f"{sum('skipped' in e for e in entries)} skipped")
    for entry in entries:
        if "not_built" in entry:
            print(f"not built: {entry['name']}: {entry['not_built']}")


if __name__ == "__main__":
    main()
