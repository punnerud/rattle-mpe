#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tests.py --rattle R --linker L --lib DIR --out OUT [--level baseline|quick|o3] [--jobs N] [--list FILE]: builds the original's program tests of the standard
library (tests/library) for x86_64-windows, as their BUILD.bazel files name them, with the baseline generator, or
as levels.sh asks: `quick` is a dev build, `o3` the fastest code; DIR then has the libraries built at O3.

EXPERIMENTAL: nothing about Windows is verified. DIR has the library's interfaces, layouts and objects for that
target, as build.sh leaves them. OUT gets the programs, the files that they are compared with, and tests.json, which
run-tests.py reads on Windows. A test that is skipped is listed there with why. No expected value is changed."""
import argparse, builtins, concurrent.futures, glob, json, os, pathlib, re, shutil, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
LIBRARIES = ["core", "os", "access", "global", "alloc", "heap", "std"]
# A shell reports 132 for a program that dies of SIGILL (a panic) and 133 for SIGTRAP (a stack overflow). The same
# two ends on Windows give these codes.
STATUS = {132: 0xC000001D, 133: 0xC00000FD}

# Tests whose expected output or status is Linux's: they print a path's separator, ask whether "/a" is absolute, or
# print something else that Rust's std documents as the system's own. For each, why, and where Rust says so. A test is
# run with Windows' own expectation only if the file NAME.windows.out is beside it, or a status is given here; the
# original's files are not touched. Such a file is taken from what Rust on Windows prints for the same source
# (run-tests.py shows that), not from what our programs print, unless its line here says how the two differ.
SEPARATOR = "Windows' separator is a backslash, and `join` and `push` put it in (std::path::MAIN_SEPARATOR, PathBuf::push)"
ABSOLUTE = "on Windows a path without a prefix, as \"/a\", is not absolute (std::path::Path::is_absolute)"
WINDOWS = {
    "tests/library/forms:two_views": {"why": SEPARATOR},
    "tests/library/io:descriptors": {"why": "Windows chooses the number of a new descriptor, a handle; the one just freed "
                                     "is usually taken again (1000 of 1000 in one process), unless something else in the "
                                     "process opened a handle in between (Rust's std has no std::os::fd there)",
                                     "may_differ": ["the first was closed: true", "the first was closed: false"]},
    "tests/library/io:vectored": {"why": "a read of a pipe into several buffers stops after the first that holds bytes, "
                                  "as std's on Windows does (std::io::Read::read_vectored)"},
    "tests/library/net:options": {"why": "the time to live of a new socket is the system's, 128 on Windows (ttl gives "
                                  "the IP_TTL option, std::net::UdpSocket::ttl), and the exchange with an IPv4 group over "
                                  "the loopback ends in an error there, in Rust's std too"},
    "tests/library/paths:every_short_path": {"why": SEPARATOR},
    "tests/library/paths:listing": {"why": SEPARATOR},
    "tests/library/paths:own_path": {"why": SEPARATOR},
    "tests/library/paths:owners": {"why": ABSOLUTE},
    "tests/library/paths:shared": {"why": SEPARATOR},
    "tests/library/pointers:no_size": {"why": ABSOLUTE},
    "tests/library/process:exit": {"why": "Windows gives the parent all 32 bits of the code, where Unix keeps 8 "
                                   "(std::process::exit, platform-specific behavior)", "status": 0xFFFFFF07},
    "tests/library/process:variables": {"why": "the names of a library are Windows' (std::env::consts::DLL_PREFIX, "
                                        "DLL_SUFFIX, DLL_EXTENSION)"},
}


# Program tests outside the library whose source is Unix's and that say nothing about Windows, though they build (their
# BUILD files name no sources, so why_skipped reads none). Each is skipped with why.
MODES = "expects Unix's permission bits (std::os::unix::fs::PermissionsExt); Windows has none"
LINUX = "calls what only std::os::linux has, with Linux's numbers"
NOT_WINDOWS = "made for a build that is not Windows: what it has under #[cfg(windows)] must be left out"
C = "calls C's library, or code that cargo builds, which this script does not link"
TOO_LARGE = "over 2 GiB of code or statics, which no Windows executable can have (the loader refuses such an image)"
TOO_DEEP = "asks for a stack above what this build for Windows allows (its stacks are committed whole, at most 1 GiB)"
SKIPPED = {
    "tests/dialect/conditions/modules:modules": NOT_WINDOWS,
    "tests/dialect/module_paths:module_paths": NOT_WINDOWS + " (a module's file is missing there, on purpose)",
    "tests/language/macros/corners:corners": NOT_WINDOWS,
    "tests/language/macros/derived_docs:derived_docs": NOT_WINDOWS,
    "tests/language/macros/modules:modules": NOT_WINDOWS,
    "tests/ffi/closed_peer:closed_peer": C,
    "tests/ffi/forged:forged": C,
    "tests/ffi/libc:libc": C,
    "tests/ffi/rust:rust": C,
    "tests/ffi/rust/handles:handles": C,
    "tests/arrays/large:large": "needs more than 5,000 GiB of address space for its tables and statics",
    "tests/config:large_code": TOO_LARGE,
    "tests/config:large_code_optimized": TOO_LARGE,
    "tests/config:large_data": TOO_LARGE,
    "tests/config:large_data_optimized": TOO_LARGE,
    "tests/config:in_main_has_a_huge_limit": TOO_DEEP,
    "tests/config:hosted_in_main_has_a_huge_limit": TOO_DEEP,
    "tests/config:in_thread_ignores_a_limit_above_memory": TOO_DEEP,
    "tests/buffer_lists/messages:messages": "sends messages over Linux's sockets (std::os::linux); std on Windows has no "
                                            "sendmsg or recvmsg yet",
    "tests/files:files": MODES,
    "tests/files/offsets:offsets": "its source is Unix's (std::os::unix::fs::FileExt) and expects EBADF of a write through a "
                                   "descriptor opened for reading",
    "tests/programs/linux/options:options": LINUX,
    "tests/programs/linux/others:others": LINUX,
    "tests/programs/linux/tcp:tcp": LINUX,
    "tests/programs/linux/unclaimed:unclaimed": LINUX,
    "tests/dialect/views:views": "asserts `/` where Windows' std puts in a backslash (PathBuf::set_file_name); Rust's "
                                 "assert fails there too",
    "tests/language/macros/braced_header:braced_header": "asserts that a field under #[cfg(windows)] is not there",
}


# With more programs than this that are not built, the build has failed.
MOST_NOT_BUILT = 10


def targets(everything=False):
    """The program tests of tests/library, or with `everything` those of all of tests/."""
    for build in sorted(ROOT.glob("tests/**/BUILD.bazel" if everything else "tests/library/*/BUILD.bazel")):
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


def listed(path):
    """The names in a file as quick.txt: one a line, without empty lines, `#` lines and the `level` line."""
    lines = [line.strip() for line in path.read_text().splitlines()]
    return {line for line in lines if line and not line.startswith(("#", "level "))}


def stack_limit(attributes):
    """The stack in bytes that the test's `ulimit` names, which `--stack-size` gives; None for any other limit."""
    limits = attributes.get("ulimits", ["-s 8192"])
    found = re.fullmatch(r"-s (\d+)", limits[0]) if len(limits) == 1 else None
    return int(found[1]) * 1024 if found else None


def why_skipped(folder, attributes):
    """Why a test says nothing about Windows, or why this script cannot build it; None if it is built."""
    if attributes.get("signal"):
        return "sends a Unix signal"
    if stack_limit(attributes) is None:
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
    parser.add_argument("--level", choices=["baseline", "quick", "o3"], default="baseline")
    parser.add_argument("--only", help="a regular expression of names")
    parser.add_argument("--list", type=lambda p: pathlib.Path(p).resolve(), help="a file of names, as quick.txt")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    def build(target):
        name, folder, attributes = target
        entry = {"name": name}
        reason = SKIPPED.get(name) or why_skipped(folder, attributes)
        # A test that needs Unix for a side matter has a twin without it, with its own expected output.
        twins = sorted((ROOT / "tools/windows-trial/twins").glob(name.removeprefix("tests/library/").replace("/", ".").replace(":", ".") + ".r[st]"))
        if reason and not twins:
            return entry | {"skipped": reason}
        if reason:
            attributes = attributes | {"root": twins[0].name, "srcs": [twins[0].name]}
            folder = twins[0].parent
        stem = re.sub(r"\W", "_", name.removeprefix("tests/library/"))
        work = args.out / "work" / stem
        work.mkdir(parents=True, exist_ok=True)
        core_only = "//library/std" not in attributes.get("deps", [])
        libraries = ["core"] if core_only else LIBRARIES
        common = ["--library-crates", ",".join(LIBRARIES), "--crate-name", name.split(":")[1].replace(".", "_"), "--target", "x86_64-windows", "--threads", str(args.threads)]
        edition = ["--edition", f"{common[3]}/{attributes['crate_edition']}"] if "crate_edition" in attributes else []
        common += edition
        # What `env!` finds, as the crate's `crate_env` says (bazel/proofs.bzl).
        variables = [word for variable, value in attributes.get("crate_env", {}).items()
                     for word in ("--env", f"{common[3]}/{variable}={value}")]
        common += variables
        for library in libraries:
            common += ["--interface", str(args.lib / f"{library}.interface"),
                       "--codegen-interface", str(args.lib / f"{library}.rtc")]
        # The root as Bazel names it, from the repository's folder: a program may print it.
        stems = [attributes["root"]] if "root" in attributes else ["src/main.rt", "src/main.rs"]
        roots = [folder / s for s in stems if (folder / s).is_file()]
        if not roots:
            return entry | {"not_built": "no root file"}
        root = roots[0].relative_to(ROOT).as_posix()
        interface = [args.rattle, "interface", *common, "--output", work / "app.interface",
                     "--codegen-output", work / "app.rtc", root]
        if args.level == "baseline":
            code = [[args.rattle, "object", *common, "--baseline", "--output", work / "app.object", root]]
        else:
            # `bodies`, then `object`: a dev build takes the bodies that the crates below export, and O3 all of theirs.
            own = work / "app.rtb"
            words = ["--library-crates", ",".join(LIBRARIES), "--crate-name", common[3], "--target", "x86_64-windows",
                     "--threads", str(args.threads), "--output", work / "app.object", *edition, *variables]
            below = [args.lib / f"{library}.{'rtg' if args.level == 'quick' else 'rtb'}" for library in libraries]
            code = [[args.rattle, "bodies", *common, "--export-output", work / "app.rtg", "--output", own, root],
                    [args.rattle, "object", *words, *(["-O3"] if args.level == "o3" else []), own, *below]]
        steps = [
            interface,
            *code,
            [args.linker, "link", "--library-crates", ",".join(LIBRARIES), "--crate-name", common[3], "--unproved",
             "--target", "x86_64-windows", "--stack-size", str(stack_limit(attributes) or 8 << 20),
             *(["--table-space", str(attributes["table_space"])] if attributes.get("table_space") else []),
             "--output", args.out / f"{stem}.exe",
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
        if reason:
            attributes = attributes | {"output": f"{twins[0].stem}.windows.out"}
        for key in ("input", "output"):
            if attributes.get(key):
                shutil.copy(folder / attributes[key], args.out / f"{stem}.{key}")
                entry[key] = f"{stem}.{key}"
        if name.startswith("probes:"):
            (args.out / f"{stem}.reference.rs").write_text((ROOT / root).read_text())
            return entry | {"probe": True, "reference": f"{stem}.reference.rs"}
        if reason:
            entry |= {"windows": f"a twin of the test, without what needs Unix (tools/windows-trial/twins/{twins[0].name})",
                      "reference": f"{stem}.reference.rs"}
            (args.out / f"{stem}.reference.rs").write_text(twins[0].read_text().replace("#![dialect(Rust)]\n", ""))
        if name in WINDOWS:
            own = folder / f"{name.split(':')[1]}.windows.out"
            if "may_differ" in WINDOWS[name]:
                entry |= {"may_differ": WINDOWS[name]["may_differ"], "windows": WINDOWS[name]["why"]}
            if "status" in WINDOWS[name]:
                entry |= {"status": WINDOWS[name]["status"], "windows": WINDOWS[name]["why"]}
            if own.is_file():
                shutil.copy(own, args.out / f"{stem}.output")
                entry |= {"output": f"{stem}.output", "windows": WINDOWS[name]["why"]}
            # The source as Rust reads it, for run-tests.py to ask Rust on Windows.
            source = (ROOT / root).read_text().replace("#![dialect(Rust)]\n", "")
            (args.out / f"{stem}.reference.rs").write_text(source)
            entry["reference"] = f"{stem}.reference.rs"
        if args.list and "reference" not in entry:
            # For run-tests.py to ask Rust on Windows where ours is not as expected.
            (args.out / f"{stem}.reference.rs").write_text((ROOT / root).read_text().replace("#![dialect(Rust)]\n", ""))
            entry["source"] = f"{stem}.reference.rs"
        return entry

    # probes/: small programs that run-tests.py compares with what Rust on Windows makes of the same source.
    probes = []
    for source in sorted((ROOT / "tools/windows-trial/probes").glob("*.r[st]")):
        attributes = {"root": source.name, "deps": ["//library/std"]}
        probes.append((f"probes:{source.stem}", source.parent, attributes))

    # A list may name any program test, or `all` of them.
    names = listed(args.list) if args.list else set()
    chosen = [t for t in [*targets(bool(args.list)), *probes] if not args.only or re.search(args.only, t[0])]
    if args.list and "all" not in names:
        unknown = names - {t[0] for t in chosen}
        if unknown:
            sys.exit(f"error: no test is named {sorted(unknown)[0]}")
        chosen = [t for t in chosen if t[0] in names]
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        entries = list(pool.map(build, chosen))
    shutil.rmtree(args.out / "work", ignore_errors=True)
    (args.out / "tests.json").write_text(json.dumps(entries, indent=1) + "\n")
    built = sum("exe" in e for e in entries)
    print(f"{args.level}: {len(entries)} tests: {built} built, {sum('not_built' in e for e in entries)} not built, "
          f"{sum('skipped' in e for e in entries)} skipped")
    for entry in entries:
        if "not_built" in entry:
            print(f"not built: {entry['name']}: {entry['not_built']}")
    missing = [f"{e['name']}: {e['not_built']}" for e in entries if "not_built" in e]
    # Of all program tests some are known not to build; they are counted by run-tests.py.
    if len(missing) > MOST_NOT_BUILT and "all" not in names:
        sys.exit(f"error: {len(missing)} programs were not built, the first {missing[0]}")


if __name__ == "__main__":
    main()
