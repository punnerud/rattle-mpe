#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""pack.py: lays out Rattle for x86-64 Linux, and packs it as two .deb files and two tar.gz files: rattle-mpe (compiler,
library, sources, commands) and rattle-mpe-proofs (the shipped proof results). The same input gives the same bytes.

    pack.py version RELEASE                       the version of a release name
    pack.py stage FOLDER PARTS..                  writes the package's folder, what lies in /usr/lib/rattle-mpe, to FOLDER
    pack.py pack OUT RELEASE EPOCH PARTS..        writes OUT/NAME_VERSION_amd64.deb and OUT/NAME-VERSION-x86_64-linux.tar.gz
                                                  for NAME rattle-mpe and rattle-mpe-proofs, with a .sha256 beside each.
                                                  Both archives unpack below rattle-mpe-VERSION/. Needs --store

PARTS:
    --rattle FILE    the compiler (required)
    --library DIR    the built library of tools/linux/build-library.sh
    --store DIR      the shipped proof results of `pack.py collect`
    --fast FILE      the compiler built at -O3 (tools/linux/fast.sh): packed by itself as rattle-mpe-fast, which puts it
                     beside the other as compiler/rattle-fast
    --fast-store DIR that compiler's own proof results, of `pack.py collect` after a run of it: rattle-mpe-fast-proofs.
                     Needs --fast and --store, made at the same place
    --notices DIR    bootstrap/notices.sh's folder
    --buildinfo FILE what was built from what

    pack.py collect USED KEYSOURCE FOLDER         copies the proof results that the file USED names (RATTLE_PROVE_USED) to
                                                  FOLDER, without what only proves a crate again (*.cache, objects)

Sources are taken from the checkout that this file is in, as git lists them. Layout of the installed folder:
    bin/        rattle, rattle-linux, rattle-prove   (/usr/bin links to these)
    compiler/   the executable
    lib/        the standard library, built, for `rattle build --unproved`
    store/      proof results of the standard library, read only: all of rattle-mpe-proofs, and only that
    rattle/ antt/ x86-model/    the sources that the prover reads, placed as in the repository
"""
import gzip, hashlib, io, lzma, os, re, shutil, subprocess, sys, tarfile, tempfile

ROOT = os.path.realpath(os.path.dirname(os.path.realpath(__file__)) + "/../../..")
PACKAGE = "rattle-mpe"
PROOFS = "rattle-mpe-proofs"
FAST = "rattle-mpe-fast"
FAST_PROOFS = "rattle-mpe-fast-proofs"
PREFIX = "usr/lib/rattle-mpe"
COMMANDS = ("rattle", "rattle-linux", "rattle-prove")
# What the installed tools read, as the repository has it. A later tool (rattle/tools/trace-back) goes at its own path.
SOURCES = ("antt/lib", "antt/port", "antt/third_party", "antt/LICENSE", "antt/NOTICE.md", "x86-model",
           "rattle/library", "rattle/logic", "rattle/bazel", "rattle/antt", "rattle/third_party",
           "rattle/tools/prove", "rattle/tools/linux/example", "rattle/LICENSE", "rattle/NOTICE", "LICENSE", "NOTICE")
MAINTAINER = "Rattle MPE (https://github.com/punnerud/rattle-mpe) <noreply@localhost>"
DESCRIPTION = """Rust-like language with contracts checked by a prover (research preview)
 Rattle MPE is a port of Anthropic's Rattle. It compiles programs for x86-64
 Linux and checks their contracts with the AnTT proof checker. It needs a
 processor with AVX2.
 .
 This is a research preview. See /usr/share/doc/rattle-mpe/LINUX.md for what
 is proved and what is trusted."""
PROOFS_DESCRIPTION = """proof results of the standard library for rattle-mpe (research preview)
 The results of proving Rattle MPE's standard library, made by the build of the
 rattle-mpe package of the same version. rattle-prove trusts them and doesn't
 check them again. Without this package it proves the library itself first."""
FAST_DESCRIPTION = """the Rattle MPE compiler built at -O3, optional (research preview)
 The same source as the compiler of rattle-mpe, compiled by itself at -O3, as
 compiler/rattle-fast. RATTLE_FAST=1 makes the commands use it. It writes the
 same output and is faster. It is not covered by the original's proof of the
 compiler's own binary, and its crates aren't verified."""
FAST_PROOFS_DESCRIPTION = """proof results of the standard library made by rattle-mpe-fast
 Results are taken only under the compiler that made them. These are what the
 compiler of rattle-mpe-fast made, so that the first --prove with it needn't
 prove the standard library again."""


def version(release):
    """2026-12-23c, anywhere at the end of the release's name, is 2026.12.23.3."""
    found = re.search(r"(\d{4})-(\d\d)-(\d\d)([a-z]?)$", release)
    if not found: raise SystemExit(f"a release's name ends with its date, as rattle-mpe-2026-12-29 or ...-29b: {release}")
    year, month, day, letter = found.groups()
    return f"{year}.{month}.{day}" + (f".{ord(letter) - ord('a') + 1}" if letter else "")


# An entry is (path, kind, value, mode): kind "file" with a source path or bytes, or "link" with its target.
def file(path, value, mode=None):
    if mode is None:
        mode = 0o755 if isinstance(value, str) and os.access(value, os.X_OK) else 0o644
    return (path, "file", value, mode)


def link(path, target): return (path, "link", target, 0o777)


def below(folder, to):
    """All that lies in a folder, links kept as they are."""
    for at, folders, names in os.walk(folder):
        folders.sort()
        for name in sorted(names + [f for f in folders if os.path.islink(os.path.join(at, f))]):
            path = os.path.join(at, name)
            where = os.path.join(to, os.path.relpath(path, folder))
            yield link(where, os.readlink(path)) if os.path.islink(path) else file(where, path)


def sources():
    listed = subprocess.run(["git", "-C", ROOT, "ls-files", "-z", "--", *SOURCES], check=True, capture_output=True).stdout
    for path in sorted(listed.decode().split("\0")[:-1]):
        at = os.path.join(ROOT, path)
        yield link(path, os.readlink(at)) if os.path.islink(at) else file(path, at)


def tree(parts):
    """The folder of the package rattle-mpe. Paths are relative to it."""
    yield from sources()
    here = os.path.join(ROOT, "rattle/tools/linux")
    for name in (*COMMANDS, "common.sh"):
        yield file(f"bin/{name}", f"{here}/bin/{name}", 0o755 if name in COMMANDS else 0o644)
    yield file("compiler/rattle", parts["rattle"], 0o755)
    if "library" in parts: yield from below(parts["library"], "lib")
    if "buildinfo" in parts: yield file("BUILDINFO", parts["buildinfo"], 0o644)


def proofs_tree(parts):
    """What rattle-mpe-proofs adds to that folder."""
    yield from below(parts["store"], "store")


def proofs_docs(parts):
    """The licenses and build record of a package other than rattle-mpe."""
    for name in ("LICENSE", "NOTICE"): yield file(name, f"{ROOT}/{name}", 0o644)
    yield file("copyright", f"{ROOT}/LICENSE", 0o644)
    if "buildinfo" in parts: yield file("BUILDINFO", parts["buildinfo"], 0o644)


def fast_tree(parts):
    """What rattle-mpe-fast adds: the compiler built at -O3."""
    yield file("compiler/rattle-fast", parts["fast"], 0o755)


def fast_proofs_tree(parts):
    """What rattle-mpe-fast-proofs adds to the proofs: the results that the -O3 compiler made, under its own keys, in the
    same store. rattle-mpe-proofs has the file that says where they were made, so they have to be made there too."""
    with open(f"{parts['store']}/key-source") as a, open(f"{parts['fast-store']}/key-source") as b:
        if a.read() != b.read(): raise SystemExit("the two stores weren't made at the same place")
    own = [e for e in below(parts["fast-store"], "store") if e[0] != "store/key-source"]
    both = {e[0] for e in own} & {e[0] for e in below(parts["store"], "store")}
    if both or not own: raise SystemExit(f"the second store isn't another compiler's: {sorted(both)[:3]}")
    yield from own


def docs(parts):
    """What goes to /usr/share/doc/rattle-mpe, or to doc/ in the tar.gz."""
    for name in ("LICENSE", "NOTICE"): yield file(name, f"{ROOT}/{name}", 0o644)
    yield file("LICENSE.rattle", f"{ROOT}/rattle/LICENSE", 0o644)
    yield file("NOTICE.rattle", f"{ROOT}/rattle/NOTICE", 0o644)
    yield file("LINUX.md", f"{ROOT}/rattle/tools/release/LINUX.md", 0o644)
    yield file("copyright", f"{ROOT}/LICENSE", 0o644)
    if "notices" in parts: yield from below(parts["notices"], "third-party")
    if "buildinfo" in parts: yield file("BUILDINFO", parts["buildinfo"], 0o644)


def bytes_of(value):
    if isinstance(value, bytes): return value
    with open(value, "rb") as f: return f.read()


def size_of(value): return len(value) if isinstance(value, bytes) else os.path.getsize(value)


def check_links(entries):
    """Every link leads to something that is in the package."""
    paths = set()
    for path, *_ in entries:
        while path: paths.add(path); path = os.path.dirname(path)
    for path, kind, value, _ in entries:
        if kind != "link" or value.startswith("../lib/rattle-mpe/"): continue
        to = os.path.normpath(os.path.join(os.path.dirname(path), value))
        if os.path.isabs(value) or to not in paths: raise SystemExit(f"{path} is a link to {value}, which isn't in the package")


def add(tar, entries, top, epoch, sums=None):
    """Writes the entries, sorted, each with its folders first, with fixed owner, mode and time."""
    seen = set()

    def info(name, mode, kind):
        it = tarfile.TarInfo(name)
        it.mode, it.mtime, it.type, it.uid, it.gid, it.uname, it.gname = mode, epoch, kind, 0, 0, "root", "root"
        return it

    def folder(path):
        if path in seen or path in ("", "."): return
        folder(os.path.dirname(path))
        seen.add(path)
        tar.addfile(info(path + "/", 0o755, tarfile.DIRTYPE))

    if top == "./": tar.addfile(info("./", 0o755, tarfile.DIRTYPE))
    else: folder(top.rstrip("/"))
    for path, kind, value, mode in sorted(entries, key=lambda e: e[0]):
        name = top + path
        folder(os.path.dirname(name))
        if kind == "link":
            it = info(name, mode, tarfile.SYMTYPE)
            it.linkname = value
            tar.addfile(it)
            continue
        it = info(name, mode, tarfile.REGTYPE)
        it.size = size_of(value)
        with (io.BytesIO(value) if isinstance(value, bytes) else open(value, "rb")) as f:
            if sums is None: tar.addfile(it, f)
            else:
                data = f.read()
                sums.append(f"{hashlib.md5(data).hexdigest()}  {name.removeprefix('./')}")
                tar.addfile(it, io.BytesIO(data))


def xz_tar(out, entries, epoch, sums=None):
    """A .tar.xz by the system's xz, whose output doesn't depend on the number of threads (over one)."""
    with open(out, "wb") as to:
        xz = subprocess.Popen(["xz", "-6", "-T2", "-c"], stdin=subprocess.PIPE, stdout=to)
        with tarfile.open(fileobj=xz.stdin, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            add(tar, entries, "./", epoch, sums)
        xz.stdin.close()
        if xz.wait(): raise SystemExit("xz failed")


def ar_member(out, name, size, epoch):
    out.write(f"{name:<16}{epoch:<12}{0:<6}{0:<6}{'100644':<8}{size:<10}`\n".encode())


def deb(out, package, data, fields, description, version_, epoch):
    """A .deb of the entries `data`, whose paths are from /."""
    check_links(data)
    installed = sum((size_of(v) if k == "file" else 0) // 1024 + 1 for _, k, v, _ in data)
    control = (f"Package: {package}\nVersion: {version_}\nArchitecture: amd64\nMaintainer: {MAINTAINER}\n"
               f"Installed-Size: {installed}\n{fields}Section: devel\nPriority: optional\n"
               f"Homepage: https://github.com/punnerud/rattle-mpe\nDescription: {description}\n").encode()
    with tempfile.TemporaryDirectory(dir=os.path.dirname(out)) as work:
        sums = []
        xz_tar(f"{work}/data.tar.xz", data, epoch, sums)
        xz_tar(f"{work}/control.tar.xz", [file("control", control, 0o644),
                                          file("md5sums", ("\n".join(sums) + "\n").encode(), 0o644)], epoch)
        with open(out, "wb") as to:
            to.write(b"!<arch>\n")
            ar_member(to, "debian-binary", 4, epoch)
            to.write(b"2.0\n")
            for name in ("control.tar.xz", "data.tar.xz"):
                size = os.path.getsize(f"{work}/{name}")
                ar_member(to, name, size, epoch)
                with open(f"{work}/{name}", "rb") as f: shutil.copyfileobj(f, to)
                if size % 2: to.write(b"\n")


def tarball(out, entries, top, epoch):
    check_links(entries)
    with open(out, "wb") as to, gzip.GzipFile(fileobj=to, mode="wb", compresslevel=6, mtime=0, filename="") as zipped:
        with tarfile.open(fileobj=zipped, mode="w|", format=tarfile.GNU_FORMAT) as tar:
            add(tar, entries, top, epoch)


def packages(parts, release):
    """For each of the two packages: its name, the .deb's entries, control fields and description, and the tar.gz's
    entries. rattle-mpe only recommends the proofs, so `apt install --no-install-recommends` gets the small one."""
    same = version(release)

    def installed(entries, doc, its_docs):
        return [(f"{PREFIX}/{p}", k, v, m) for p, k, v, m in entries] + [(doc + p, k, v, m) for p, k, v, m in its_docs]

    main_tree = list(tree(parts))
    data = installed(main_tree, f"usr/share/doc/{PACKAGE}/", docs(parts))
    data += [link(f"usr/bin/{name}", f"../lib/rattle-mpe/bin/{name}") for name in COMMANDS]
    yield (PACKAGE, data, f"Depends: mawk | gawk\nRecommends: {PROOFS} (= {same})\n", DESCRIPTION,
           main_tree + [("doc/" + p, k, v, m) for p, k, v, m in docs(parts)])
    def added(name, entries, doc, needs, description):
        return (name, installed(entries, f"usr/share/doc/{name}/", proofs_docs(parts)),
                f"Depends: {', '.join(f'{n} (= {same})' for n in needs)}\n", description,
                entries + [(f"doc/{doc}/" + p, k, v, m) for p, k, v, m in proofs_docs(parts)])

    yield added(PROOFS, list(proofs_tree(parts)), "proofs", [PACKAGE], PROOFS_DESCRIPTION)
    if "fast" in parts:
        yield added(FAST, list(fast_tree(parts)), "fast", [PACKAGE], FAST_DESCRIPTION)
    if "fast-store" in parts:
        yield added(FAST_PROOFS, list(fast_proofs_tree(parts)), "fast-proofs", [FAST, PROOFS], FAST_PROOFS_DESCRIPTION)


def beside(path):
    with open(path, "rb") as f: found = hashlib.file_digest(f, "sha256").hexdigest()
    with open(path + ".sha256", "w") as f: f.write(f"{found}  {os.path.basename(path)}\n")
    print(f"{found}  {os.path.basename(path)}  {os.path.getsize(path)} bytes")


def pack(out, release, epoch, parts):
    os.makedirs(out, exist_ok=True)
    name, epoch = version(release), int(epoch)
    for package, data, fields, description, entries in packages(parts, release):
        path = f"{out}/{package}_{name}_amd64.deb"
        deb(path, package, data, fields, description, name, epoch)
        beside(path)
        path = f"{out}/{package}-{name}-x86_64-linux.tar.gz"
        tarball(path, entries, f"{PACKAGE}-{name}/", epoch)
        beside(path)


def stage(folder, parts):
    if os.path.lexists(folder): raise SystemExit(f"{folder} is there already")
    entries = list(tree(parts)) + (list(proofs_tree(parts)) if "store" in parts else [])
    entries += list(fast_tree(parts)) if "fast" in parts else []
    entries += list(fast_proofs_tree(parts)) if "fast-store" in parts else []
    check_links(entries)
    for path, kind, value, mode in entries:
        at = os.path.join(folder, path)
        os.makedirs(os.path.dirname(at), exist_ok=True)
        if kind == "link": os.symlink(value, at); continue
        with open(at, "wb") as f: f.write(bytes_of(value))
        os.chmod(at, mode)


def collect(used, key_source, folder):
    """The logic and each library crate that a run of rattle-prove named."""
    if os.path.lexists(folder): raise SystemExit(f"{folder} is there already")
    with open(used) as f: folders = sorted(set(f.read().split("\n")) - {""})
    logic = [d for d in folders if os.path.basename(d).startswith("logic-")]
    crates = [d for d in folders if os.path.basename(os.path.dirname(d)) == "crates"]
    names = [os.path.basename(d).rsplit("-", 1)[0] for d in crates]
    if len(logic) != 1 or len(names) != len(set(names)) or len(logic) + len(crates) != len(folders):
        raise SystemExit(f"not the folders of one run: {folders}")
    shutil.copytree(logic[0], f"{folder}/{os.path.basename(logic[0])}")
    for crate in crates:
        shutil.copytree(crate, f"{folder}/crates/{os.path.basename(crate)}",
                        ignore=shutil.ignore_patterns("*.cache", "*.rto", "*.object.*"))
    with open(f"{folder}/key-source", "w") as f: f.write(key_source + "\n")
    print(f"the logic and {len(crates)} crates of the library: {', '.join(sorted(names))}")


def main(words):
    parts, rest = {}, []
    words = list(words)
    while words:
        word = words.pop(0)
        if word in ("--rattle", "--library", "--store", "--fast", "--fast-store", "--notices", "--buildinfo"): parts[word[2:]] = os.path.abspath(words.pop(0))
        else: rest.append(word)
    match rest:
        case ["version", release]: print(version(release))
        case ["stage", folder] if "rattle" in parts: stage(os.path.abspath(folder), parts)
        case ["pack", out, release, epoch] if "rattle" in parts and "store" in parts: pack(os.path.abspath(out), release, epoch, parts)
        case ["collect", used, key_source, folder]: collect(used, key_source, folder)
        case _: raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
