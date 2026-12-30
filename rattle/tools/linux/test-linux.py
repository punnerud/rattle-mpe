#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""test-linux.py WORK: what of the Linux package can be tested without Linux, with a stand-in for the compiler that only
writes the files that a step would. It shows nothing about Rattle: only the packaging, the shipped proof results' keys
and install.sh. WORK is a new folder.

  - the package's folder, rattle-prove from it, and `pack.py collect` of what it "proved"
  - a second install elsewhere takes the library from the shipped results; a changed std, a changed compiler or
    --no-system-cache don't
  - the .deb and the tar.gz are the same bytes twice, and unpack to the expected layout with no dangling link
  - without the proof results rattle-prove says so once; rattle-mpe and rattle-mpe-proofs depend on each other as apt
    needs it, and their files don't overlap
  - install.sh from a folder, on a stand-in for x86-64 Linux, with and without the proofs, an upgrade from an older
    version, removal, and its refusals elsewhere
  - which earlier runs take.py takes from
dpkg and apt aren't here: the workflow's containers try them."""
import glob, io, json, lzma, os, shutil, subprocess, sys, tarfile, unittest.mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
FAKE = r"""#!/bin/sh
# The stand-in. FAKE_LOG gets "step crate" for each step.
step=$1; shift
[ "$step" != --help ] || { echo "usage: rattle STEP (stand-in)"; exit 0; }
crate= out= also=
while [ $# -gt 0 ]; do
  case $1 in --crate-name) crate=$2; shift ;; --output) out=$2; shift ;; --codegen-output) also=$2; shift ;; esac
  shift
done
echo "$step $crate" >> "${FAKE_LOG:-/dev/null}"
case $step in
  logic) mkdir -p "$out"; echo x > "$out/a.oantt" ;;
  *) echo "$step $crate" > "$out"; mkdir -p "$out.cache"; echo big > "$out.cache/x" ;;
esac
[ -z "$also" ] || echo layouts > "$also"
"""

fails = []


def check(what, ok):
    print(("ok: " if ok else "FAILED: ") + what)
    if not ok: fails.append(what)


def run(words, **more):
    env = {**os.environ, **{k: str(v) for k, v in more.pop("env", {}).items()}}
    return subprocess.run([str(w) for w in words], env=env, capture_output=True, text=True, **more)


def must(words, **more):
    it = run(words, **more)
    if it.returncode: raise SystemExit(f"{words}: {it.returncode}\n{it.stdout}{it.stderr}")
    return it


def main(work):
    os.makedirs(work)
    work = os.path.realpath(work)
    fake = f"{work}/fake-rattle"
    with open(fake, "w") as f: f.write(FAKE)
    os.chmod(fake, 0o755)
    pack = [sys.executable, "-B", f"{HERE}/pack.py"]
    check("versions", [must([*pack, "version", r]).stdout.strip() for r in ("linux-2026-12-29", "rattle-mpe-2026-12-23c")]
          == ["2026.12.29", "2026.12.23.3"])

    # The builder: stage, prove with an empty system cache, collect.
    built = f"{work}/usr-lib-rattle-mpe"
    must([*pack, "stage", built, "--rattle", fake])
    os.mkdir(f"{work}/none")

    def prove(root, cache, name, system, *options):
        log = f"{work}/{name}.log"
        example = f"{root}/rattle/tools/linux/example"
        words = ["bash", f"{root}/rattle/tools/prove/rattle-prove", "--rattle", f"{root}/compiler/rattle", "--target", "x86_64-linux",
                 "--cache", cache, "--system-cache", system, "--threads", "2", *options, "--output", f"{work}/{name}",
                 f"mylib={example}/mylib,std", f"app={example}/app,std,mylib"]
        it = must(words, env={"FAKE_LOG": log, "RATTLE_PROVE_USED": f"{work}/{name}.used"})
        with open(log) as f: return f.read().split("\n"), it.stderr

    ran, _ = prove(built, f"{work}/cache-builder", "first", f"{work}/none")
    check("the builder proves the library", "theorem std" in ran and "logic core" in ran)
    must([*pack, "collect", f"{work}/first.used", f"{built}/rattle", f"{work}/store"])
    kept = glob.glob(f"{work}/store/**/*", recursive=True)
    check("the store has the theorems and no cache", any(p.endswith("std.theorem") for p in kept) and not any(".cache" in p for p in kept))

    # A user: another place, the store read only, an empty cache.
    user = f"{work}/home/rattle-mpe"
    must([*pack, "stage", user, "--rattle", fake, "--store", f"{work}/store"])
    must(["chmod", "-R", "a-w", f"{user}/store"])
    ran, said = prove(user, f"{work}/cache-user", "second", f"{user}/store")
    check("a user takes the logic and the library from it",
          not any(line.endswith((" core", " std", " alloc")) for line in ran) and "theorem app" in ran
          and "std: proved already, by the package's build" in said)
    ran, _ = prove(user, f"{work}/cache-ignored", "third", f"{user}/store", "--no-system-cache")
    check("--no-system-cache proves all again", "theorem std" in ran and "logic core" in ran)
    with open(f"{user}/rattle/library/std/src/lib.rt", "a") as f: f.write("// changed\n")
    ran, _ = prove(user, f"{work}/cache-changed", "fourth", f"{user}/store")
    check("a changed std is proved again, what is below it isn't", "theorem std" in ran and "theorem core" not in ran)
    with open(f"{user}/compiler/rattle", "a") as f: f.write("# another compiler\n")
    ran, _ = prove(user, f"{work}/cache-compiler", "fifth", f"{user}/store")
    check("another compiler takes nothing", "theorem core" in ran and "logic core" in ran)

    # The small package: no store, and rattle-prove says once what that costs.
    lone = f"{work}/lone/rattle-mpe"
    must([*pack, "stage", lone, "--rattle", fake])

    def wrapper(root, cache, *options):
        example = f"{root}/rattle/tools/linux/example"
        return run(["bash", f"{root}/bin/rattle-prove", "--target", "x86_64-linux", "--cache", cache, "--threads", "2", *options,
                    "--output", f"{work}/lone-program", f"mylib={example}/mylib,std", f"app={example}/app,std,mylib"],
                   env={"RATTLE_CPUINFO": f"{work}/none/cpuinfo"})
    note = "the package rattle-mpe-proofs avoids that"
    it = wrapper(lone, f"{work}/cache-lone", "--library-cached")
    check("without the proofs: one line says that the library is proved here, how long, and what avoids it",
          it.returncode == 1 and it.stderr.count(note) == 1 and "about 45 minutes" in it.stderr and "the logic isn't checked" in it.stderr)
    it = wrapper(lone, f"{work}/cache-lone")
    check("and says it once in a run that proves", it.returncode == 0 and it.stderr.count(note) == 1 and "std: theorem" in it.stderr)
    it = wrapper(lone, f"{work}/cache-lone")
    check("not when the library is in the cache", it.returncode == 0 and note not in it.stderr)

    # rattle-linux without --prove, on a list of crates: the words that the compiler gets.
    small = f"{work}/small"
    os.makedirs(f"{small}/lib"), os.makedirs(f"{small}/compiler")
    shutil.copytree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bin"), f"{small}/bin")
    with open(f"{small}/lib/crates", "w") as f: f.write("core\nalloc core\nstd core alloc\n")
    with open(f"{small}/compiler/rattle", "w") as f: f.write('#!/bin/sh\nwhile [ "$1" != --output ]; do shift; done\necho "$@" > "$2"\n')
    os.chmod(f"{small}/compiler/rattle", 0o755)
    for name, file in (("mylib", "lib"), ("app", "main")):
        os.makedirs(f"{small}/{name}/src")
        with open(f"{small}/{name}/src/{file}.rt", "w") as f: f.write("")
    with open(f"{small}/app.crates", "w") as f: f.write("# a comment\nmylib mylib std\napp app std mylib\n")
    must(["bash", f"{small}/bin/rattle-linux", f"{small}/app.crates", "-o", f"{small}/out"], env={"RATTLE_CPUINFO": f"{work}/none/cpuinfo"})
    with open(f"{small}/out") as f: said = f.read()
    check("a list of crates builds without --prove, with the library that comes built",
          f"std={os.path.realpath(small)}/lib/std.rti,core,alloc" in said and "/mylib/src/lib.rt,core,std" in said and "/app/src/main.rt,core,std,mylib" in said)

    # Packing.
    parts = ["--rattle", fake, "--store", f"{work}/store"]
    for out in ("one", "two"): must([*pack, "pack", f"{work}/{out}", "linux-2026-12-29", "1798500000", *parts])
    deb, proofs_deb = "rattle-mpe_2026.12.29_amd64.deb", "rattle-mpe-proofs_2026.12.29_amd64.deb"
    tgz, proofs_tgz = "rattle-mpe-2026.12.29-x86_64-linux.tar.gz", "rattle-mpe-proofs-2026.12.29-x86_64-linux.tar.gz"
    for name in (deb, proofs_deb, tgz, proofs_tgz):
        with open(f"{work}/one/{name}", "rb") as a, open(f"{work}/two/{name}", "rb") as b:
            check(f"{name}: the same bytes twice", a.read() == b.read())

    def members_of(name):
        members = {}
        with open(f"{work}/one/{name}", "rb") as f:
            check(f"{name}: ar", f.read(8) == b"!<arch>\n")
            while header := f.read(60):
                size = int(header[48:58])
                members[header[:16].decode().strip()] = f.read(size)
                if size % 2: f.read(1)
        check(f"{name}: its members in order", list(members) == ["debian-binary", "control.tar.xz", "data.tar.xz"])
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(members["control.tar.xz"]))) as t:
            control = t.extractfile("./control").read().decode()
            check(f"{name}: no maintainer scripts", sorted(t.getnames()) == [".", "./control", "./md5sums"])
        print(control)
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(members["data.tar.xz"]))) as t:
            names = t.getnames()
            check(f"{name}: no name twice, all of root",
                  len(names) == len(set(names)) and all(m.uid == 0 and m.gid == 0 for m in t.getmembers()))
            files = {m.name for m in t.getmembers() if not m.isdir()}
            t.extractall(f"{work}/unpacked", filter="tar")
        return control, names, files

    control, names, files = members_of(deb)
    check("control of rattle-mpe", "Package: rattle-mpe\n" in control and "Architecture: amd64\n" in control
          and "Depends: mawk | gawk\n" in control and "Recommends: rattle-mpe-proofs (= 2026.12.29)\n" in control)
    for name in ("bin/rattle", "bin/rattle-linux", "bin/rattle-prove", "compiler/rattle", "rattle/bazel/BUILD.bazel",
                 "rattle/library/std/src/lib.rt", "rattle/antt/lib", "antt/lib", "x86-model"):
        check(f"the .deb has {name}", f"./usr/lib/rattle-mpe/{name}" in names)
    check("and no proof results", not any(n.startswith("./usr/lib/rattle-mpe/store") for n in names))
    for name in ("./usr/bin/rattle", "./usr/share/doc/rattle-mpe/LICENSE", "./usr/share/doc/rattle-mpe/NOTICE",
                 "./usr/share/doc/rattle-mpe/copyright", "./usr/share/doc/rattle-mpe/LINUX.md"):
        check(f"the .deb has {name}", name in names)
    control, proofs_names, proofs_files = members_of(proofs_deb)
    check("control of rattle-mpe-proofs", "Package: rattle-mpe-proofs\n" in control and "Architecture: amd64\n" in control
          and "Depends: rattle-mpe (= 2026.12.29)\n" in control and "Recommends" not in control)
    check("the proofs' .deb has the results, its license and nothing else",
          "./usr/lib/rattle-mpe/store/key-source" in proofs_names and "./usr/share/doc/rattle-mpe-proofs/copyright" in proofs_names
          and all(n.startswith(("./usr/lib/rattle-mpe/store/", "./usr/share/doc/rattle-mpe-proofs/")) for n in proofs_files))
    check("the two .deb have no file in common", not files & proofs_files)
    dangling = [p for p in glob.glob(f"{work}/unpacked/**", recursive=True) if os.path.islink(p) and not os.path.exists(p)]
    check(f"no dangling link in the two unpacked {dangling[:3]}", not dangling)
    listed = []
    for name in (tgz, proofs_tgz):
        with tarfile.open(f"{work}/one/{name}") as t:
            listed.append({m.name for m in t.getmembers() if not m.isdir()})
    check("the two tar.gz unpack into one folder, with no file in common",
          not listed[0] & listed[1] and all(n.startswith("rattle-mpe-2026.12.29/") for n in listed[0] | listed[1])
          and "rattle-mpe-2026.12.29/store/key-source" in listed[1]
          and not any(n.startswith("rattle-mpe-2026.12.29/store/") for n in listed[0]))

    # Which earlier runs' artifacts take.py takes.
    sys.path.insert(0, HERE)
    import take
    ours = dict(path=".github/workflows/linux-deb.yml", event="push", head_branch="linux-deb",
                head_repository={"full_name": "a/b"}, repository={"full_name": "a/b"})

    def taken(**more):
        with unittest.mock.patch.object(take.tools, "gh", lambda *_: json.dumps(ours | more)): return take.is_ours("1", "a/b")
    check("a push to linux-deb is taken from, as a start by hand or by the clock",
          taken() and taken(event="workflow_dispatch", head_branch="main") and taken(event="schedule", head_branch="main"))
    check("no other push, event, workflow or a fork's commit",
          not any((taken(head_branch="other"), taken(event="pull_request"), taken(path=".github/workflows/ci-proofs.yml"),
                   taken(path=".github/workflows/another.yml", event="workflow_dispatch"),
                   taken(head_repository={"full_name": "c/b"}), taken(head_repository={"full_name": "c/b"}, event="workflow_dispatch"))))

    # install.sh, on stand-ins for the systems.
    def system(name, machine):
        os.makedirs(f"{work}/sys-{name}")
        with open(f"{work}/sys-{name}/uname", "w") as f: f.write(f'#!/bin/sh\n[ "$1" = -s ] && echo {name} || echo {machine}\n')
        os.chmod(f"{work}/sys-{name}/uname", 0o755)
        return f"{work}/sys-{name}:{os.environ['PATH']}"
    linux = system("Linux", "x86_64")
    with open(f"{work}/cpu", "w") as f: f.write("flags : avx2 bmi2 fma\n")
    with open(f"{work}/old-cpu", "w") as f: f.write("flags : avx\n")
    with open(f"{work}/CHECK", "w") as f: f.write('rattle --help | grep -q stand-in\n')
    shells = ["sh"] + (["dash"] if shutil.which("dash") else [])
    for shell in shells:
        must(["chmod", "-R", "u+w", work])
        it = run([shell, f"{HERE}/test-install.sh", f"{work}/one/{tgz}", f"{work}/one/{proofs_tgz}", "2026.12.29",
                  f"{work}/install-{shell}"],
                 env={"PATH": linux, "RATTLE_CPUINFO": f"{work}/cpu", "CHECK": f". {work}/CHECK", "CHECK_SMALL": f". {work}/CHECK", "FAST": fake})
        print(it.stdout + it.stderr)
        check(f"test-install.sh with {shell}", it.returncode == 0)
    script = f"{HERE}/install.sh"
    for what, env, said in (("a Mac", {"PATH": system("Darwin", "arm64")}, "brew install punnerud/rattle/rattle-macos"),
                            ("another system", {"PATH": system("FreeBSD", "amd64")}, "there is no build"),
                            ("an old processor", {"PATH": linux, "RATTLE_CPUINFO": f"{work}/old-cpu"}, "lacks avx2"),
                            ("no release yet", {"PATH": linux, "RATTLE_CPUINFO": f"{work}/cpu"}, "no release for Linux")):
        it = run(["sh", script, "--prefix", f"{work}/refused"], env=env)
        check(f"refused: {what}", it.returncode == 1 and said in it.stderr and not os.path.exists(f"{work}/refused"))
    it = run(["sh", f"{user}/bin/rattle", "--help"], env={"RATTLE_CPUINFO": f"{work}/old-cpu"})
    check("the command refuses an old processor", it.returncode == 2 and "lacks avx2" in it.stderr)

    must(["chmod", "-R", "u+w", work])
    if fails: raise SystemExit(f"{len(fails)} check(s) failed")
    print("all checks passed")


if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
