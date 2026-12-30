#!/usr/bin/env python3
# native.py RATTLE_FOLDER OUT: the compiler (compiler/cli/bootstrap) and link_linux_arm64 as programs for aarch64-linux,
# compiled by $RATTLE and linked by $LINK, and the standard library's objects. RATTLE_FOLDER is a `rattle` folder whose
# generated sources are there (bootstrap/steps.sh's generate_sources), and whose crates with `#![targets]` name
# aarch64-macos too (tools/arm64-port/M4.2/add-a64-targets.py). OUT gets rattle-compiler, rattle-link, lib/ and
# objects.sum, the sum of each object. EXPERIMENTAL: nothing about arm64 Linux is verified.
import concurrent.futures, hashlib, os, shutil, subprocess, sys, threading

LIBRARIES = ["core", "os", "access", "global", "alloc", "heap", "std"]
PROGRAMS = {"compiler/cli/bootstrap": "rattle-compiler", "compiler/cli/link_linux_arm64": "rattle-link"}


def main():
    tree, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    rattle, link = os.environ["RATTLE"], os.environ["LINK"]
    crates, order, roots_of = {}, {}, {}
    for top in PROGRAMS:
        # The tree has the proved encoder over the x86 one's files (build.sh), so no other assembler takes its place.
        listed = subprocess.run(["bash", f"{tree}/tools/arm64-port/M4.2/gen-crates.sh", tree, top], check=True,
                                env={**os.environ, "RATTLE_TARGET": os.environ.get("RATTLE_TARGET", "aarch64-macos-proved")},
                                capture_output=True, text=True).stdout
        names = []
        for line in listed.splitlines():
            name, root, *deps = line.split()
            # From the tree, so that no path of the machine gets into a program, and every machine writes the same.
            root = os.path.relpath(root, tree)
            crates.setdefault(name, (root, deps))
            names.append(name)
        order[top] = names
    os.makedirs(f"{out}/work", exist_ok=True)
    os.makedirs(f"{out}/lib", exist_ok=True)
    closures = {}

    def closure(name):
        if name not in closures:
            found = []
            for dep in crates[name][1]:
                found += [d for d in [*closure(dep), dep] if d not in found]
            closures[name] = found
        return closures[name]

    done = {name: threading.Event() for name in crates}
    failed = []

    def build(name):
        try:
            for dep in closure(name):
                done[dep].wait()
            if failed:
                return
            stem = f"{out}/work/{name}"
            common = ["--library-crates", ",".join(LIBRARIES), "--crate-name", name, "--target", "aarch64-linux",
                      "--threads", "2"]
            for dep in closure(name):
                common += ["--interface", f"{out}/work/{dep}.interface", "--codegen-interface", f"{out}/work/{dep}.rtc"]
            root = crates[name][0]
            for words in (["interface", *common, "--output", f"{stem}.interface", "--codegen-output", f"{stem}.rtc", root],
                          ["object", *common, "--baseline", "--output", f"{stem}.object", root]):
                ran = subprocess.run([rattle, *words], cwd=tree, capture_output=True, text=True, errors="replace")
                if ran.returncode:
                    failed.append(f"{name}: {words[0]}: exit {ran.returncode}: {(ran.stderr or ran.stdout)[:600]}")
                    return
        finally:
            done[name].set()

    # In an order where a crate comes after those below it, so that no worker waits for one that none has started.
    every = []
    for name in crates:
        every += [d for d in [*closure(name), name] if d not in every]
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS") or os.cpu_count())) as pool:
        list(pool.map(build, every))
    if failed:
        sys.exit("\n".join(failed))
    for top, program in PROGRAMS.items():
        name = top.rsplit("/", 1)[1]
        objects = [f"{out}/work/{d}.object" for d in order[top]]
        subprocess.run([link, "link", "--unproved", "--target", "aarch64-linux", "--library-crates", ",".join(LIBRARIES),
                        "--crate-name", name, "--output", f"{out}/{program}", *objects], cwd=tree, check=True)
    with open(f"{out}/objects.sum", "w") as sums:
        for name in sorted(crates):
            with open(f"{out}/work/{name}.object", "rb") as f:
                sums.write(f"{hashlib.sha256(f.read()).hexdigest()}  {name}.object\n")
    for library in LIBRARIES:
        for ending in ("interface", "rtc", "object"):
            shutil.copy(f"{out}/work/{library}.{ending}", f"{out}/lib/{library}.{ending}")


if __name__ == "__main__":
    main()
