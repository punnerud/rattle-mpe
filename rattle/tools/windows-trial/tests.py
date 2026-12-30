#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""tests.py --rattle R --linker L --lib DIR --out OUT [--level baseline|quick|o3] [--jobs N] [--list FILE]: builds the original's program tests of the standard
library (tests/library) for x86_64-windows, as their BUILD.bazel files name them (crates.py reads them), with the baseline generator, or
as levels.sh asks: `quick` is a dev build, `o3` the fastest code; DIR then has the libraries built at O3.

EXPERIMENTAL: nothing about Windows is verified. DIR has the library's interfaces, layouts and objects for that
target, as build.sh leaves them. OUT gets the programs, the files that they are compared with, and tests.json, which
run-tests.py reads on Windows. A test that is skipped is listed there with why. No expected value is changed."""
import argparse, builtins, concurrent.futures, glob, json, os, pathlib, re, shutil, subprocess, sys

sys.dont_write_bytecode = True
import crates

ROOT = pathlib.Path(__file__).resolve().parents[2]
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
    "tests/dialect/conditions:conditions": NOT_WINDOWS + " (a module's file is missing there, on purpose)",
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


# What is particular to Windows in building a crate is `refuses`, with why_skipped for a test as a whole.
def refuses(attributes, files):
    """Why a crate with these files can't be built for Windows; None if it can."""
    if attributes.get("cc_deps"):
        return "links C that is built for Linux"
    if attributes.get("rust_deps"):
        return "links code that cargo builds, which this script does not link"
    # An empty list says that its `extern` blocks are of C's library.
    libc = "cc_deps" in attributes or "rust_deps" in attributes
    for file in files:
        text = file.read_text() if file.is_file() else ""
        if libc and re.search(r'\bextern\s*(?:"C"\s*)?\{', text):
            return "calls C's library, which this script does not link"
        if re.search(r"std::os::(unix|linux)\b|os::\{[^}]*\b(unix|linux)\b", text):
            return "uses std::os::unix or std::os::linux"
        if re.search(r'\bextern\s+"C"\s*\{', text):
            return "calls C functions of Linux"
        if re.search(r"\basm!\s*\(", text):
            return "has inline assembly (Linux system calls)"
    return None


def why_skipped(folder, attributes):
    """Why a test says nothing about Windows, or why this script cannot build it; None if it is built."""
    if attributes.get("signal"):
        return "sends a Unix signal"
    if stack_limit(attributes) is None:
        return "sets limits of the Unix shell (ulimit)"
    return refuses(attributes, [folder / source for source in attributes.get("srcs", [])])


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

    def run(step):
        try:
            done = subprocess.run([str(word) for word in step], cwd=ROOT, capture_output=True, timeout=600)
        except subprocess.TimeoutExpired:
            raise crates.NotBuilt("the compiler did not end in ten minutes")
        if done.returncode:
            errors = done.stderr.decode(errors="replace")
            raise crates.NotBuilt(next((line for line in errors.splitlines() if line.startswith("error")), errors[:300]))

    def library_names(crate):
        return ",".join([*crates.STANDARD, *(it.name for it in [*crate.below, crate]
                                             if it.library and it.name not in crates.STANDARD)])

    def compile_crate(crate, stem):
        """The interface and the object of a crate, at `args.level`, in work/STEM."""
        work = args.out / "work" / stem
        work.mkdir(parents=True, exist_ok=True)
        crate.files = {kind: work / f"it.{kind}" for kind in ("interface", "rtc", "object", "rtg", "rtb")}
        named = ["--library-crates", library_names(crate), "--crate-name", crate.name, "--target", "x86_64-windows",
                 "--threads", str(args.threads)]
        common = [*named, *crate.words]
        for below in crate.below:
            common += ["--interface", below.files["interface"], "--codegen-interface", below.files["rtc"]]
        run([args.rattle, "interface", *common, "--output", crate.files["interface"], "--codegen-output",
             crate.files["rtc"], crate.root])
        if args.level == "baseline":
            return run([args.rattle, "object", *common, "--baseline", "--output", crate.files["object"], crate.root])
        # `bodies`, then `object`: a dev build takes the bodies that the crates below export, and O3 all of theirs.
        run([args.rattle, "bodies", *common, "--export-output", crate.files["rtg"], "--output", crate.files["rtb"], crate.root])
        read = "rtg" if args.level == "quick" else "rtb"
        run([args.rattle, "object", *named, "--output", crate.files["object"], *crate.words,
             *(["-O3"] if args.level == "o3" else []), crate.files["rtb"], *[below.files[read] for below in crate.below]])

    made = crates.Crates(ROOT, args.lib, refuses, compile_crate)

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
        crate_name = name.split(":")[1].replace(".", "_")
        # The root as Bazel names it, from the repository's folder: a program may print it.
        package = folder.relative_to(ROOT).as_posix()
        root = crates.root_of(ROOT, package, attributes, "src/main")
        if root is None:
            return entry | {"not_built": "no root file"}
        try:
            # A probe or a test that names no `deps` has `core` alone.
            below = made.below(package, attributes.get("deps", []))
            program = crates.Crate(crate_name, root, crates.words(crate_name, attributes), below)
            compile_crate(program, stem)
            standard = sorted((it for it in below if it.name in crates.STANDARD), key=lambda it: it.name + ".object")
            others = [it for it in below if it.name not in crates.STANDARD]
            run([args.linker, "link", "--library-crates", library_names(program), "--crate-name", crate_name,
                 "--unproved", "--target", "x86_64-windows", "--stack-size", str(stack_limit(attributes) or 8 << 20),
                 *(["--table-space", str(attributes["table_space"])] if attributes.get("table_space") else []),
                 "--output", args.out / f"{stem}.exe",
                 *[it.files["object"] for it in [*standard, *others, program]]])
        except crates.Skipped as error:
            return entry | {"skipped": str(error)}
        except crates.NotBuilt as error:
            return entry | {"not_built": str(error)[:300]}
        entry |= {"exe": f"{stem}.exe", "status": STATUS.get(attributes.get("status", 0), attributes.get("status", 0)),
                  "arguments": attributes.get("arguments", []), "variables": attributes.get("variables", {})}
        if reason:
            attributes = attributes | {"output": f"{twins[0].stem}.windows.out"}
        for key in ("input", "output"):
            if attributes.get(key):
                try:
                    file = crates.data_file(ROOT, folder.relative_to(ROOT).as_posix(), attributes[key], args.out / "work" / stem)
                except crates.Skipped as error:
                    return {"name": name, "skipped": str(error)}
                shutil.copy(file, args.out / f"{stem}.{key}")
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
