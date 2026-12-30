#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""native.py: compiles crates for x86_64-windows with a given compiler, the same way on Linux and on Windows, so that
the two can be compared byte for byte. It runs in a folder that holds `library/`, `compiler/`, `build/compiler/` and
`crates.txt` (a line for each crate, dependencies first: name, root file, dependencies). EXPERIMENTAL.

    native.py build RATTLE OUT [NAME...]       interface and baseline object of the crates named (all if none)
    native.py link LINKER OUT PROGRAM EXE      links PROGRAM and all below it
    native.py sums OUT                         a sha256 for each file of OUT
    native.py compare OUT SUMS                 fails unless each file of OUT has the sum that SUMS names"""
import hashlib, pathlib, subprocess, sys, time

LIBRARIES = "core,os,access,global,alloc,heap,std"


def crates():
    """Each crate's root and all those below it, in the file's order."""
    found = {}
    for line in pathlib.Path("crates.txt").read_text().split("\n"):
        if line:
            name, root, *direct = line.split()
            below = []
            for dependency in direct:
                below += [it for it in [*found[dependency][1], dependency] if it not in below]
            found[name] = (root, below)
    return found


def run(words):
    done = subprocess.run([str(word) for word in words], capture_output=True)
    if done.returncode:
        sys.exit(f"{' '.join(str(word) for word in words[:2])} ... ended with {done.returncode % 2**32:#x}:\n"
                 + done.stderr.decode(errors="replace")[-3000:])


def build(rattle, out, names):
    all_crates = crates()
    for name in names or all_crates:
        root, below = all_crates[name]
        start = time.monotonic()
        common = ["--library-crates", LIBRARIES, "--crate-name", name, "--target", "x86_64-windows", "--threads", "2"]
        for dependency in below:
            common += ["--interface", f"{out}/{dependency}.interface", "--codegen-interface", f"{out}/{dependency}.rtc"]
        run([rattle, "interface", *common, "--output", f"{out}/{name}.interface",
             "--codegen-output", f"{out}/{name}.rtc", root])
        run([rattle, "object", *common, "--baseline", "--output", f"{out}/{name}.object", root])
        print(f"{name}: {time.monotonic() - start:.0f} s", flush=True)


def link(linker, out, program, executable):
    objects = sorted(f"{out}/{name}.object" for name in [*crates()[program][1], program])
    run([linker, "link", "--library-crates", LIBRARIES, "--crate-name", program, "--unproved",
         "--target", "x86_64-windows", "--output", executable, *objects])


def sums(out):
    for file in sorted(pathlib.Path(out).iterdir()):
        print(hashlib.sha256(file.read_bytes()).hexdigest(), file.name)


def compare(out, listed):
    wanted = {name: digest for digest, name in (line.split() for line in pathlib.Path(listed).read_text().split("\n") if line)}
    files = sorted(pathlib.Path(out).iterdir())
    other = [it.name for it in files if wanted.get(it.name) != hashlib.sha256(it.read_bytes()).hexdigest()]
    print(f"{len(files) - len(other)} of {len(files)} files are byte for byte Linux's")
    if other or not files:
        sys.exit("not the same: " + " ".join(other[:40]))


if __name__ == "__main__":
    command, *words = sys.argv[1:]
    if command == "build":
        pathlib.Path(words[1]).mkdir(parents=True, exist_ok=True)
        build(words[0], words[1], words[2:])
    else:
        {"link": link, "sums": sums, "compare": compare}[command](*words)
