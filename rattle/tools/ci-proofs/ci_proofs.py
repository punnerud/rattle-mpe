#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""ci_proofs.py: the full check of the proofs in parts, for jobs on different machines. See README.md.

    ci_proofs.py plan PARTS                     the jobs for these parts, for $GITHUB_OUTPUT
    ci_proofs.py expected PARTS                 every step that has to have a result
    ci_proofs.py unchecked                      fails unless UNCHECKED.md names each crate whose theorem isn't checked on ARM64, and no other
    ci_proofs.py run JOB OUT                    runs a job's steps. Its result is OUT/JOB.json, also if it fails
    ci_proofs.py pack JOB OUT ARCHIVE           packs what later jobs need from a job, and notes the archive's sum
    ci_proofs.py unpack ARCHIVE OUT [SUM]       unpacks it, if it has that sum
    ci_proofs.py earlier JOB FOLDER             fetches what an earlier run of this job left, if the same compiler ran in it
    ci_proofs.py verdict PARTS RESULTS NEEDS    fails unless every expected step was accepted. NEEDS is GitHub's `needs`, as a file

PARTS is some of: arm64 recheck hardware x86 x86-all x86-tests o3 quick shared library verdicts. `all` is the first three, and `all o3` adds one. We prove macOS only, so
the parts about x86-64 are a run of their own.
`shared` and `library` are in our rounds too: `shared` is the crates that the Mac compiler ships with the original's files, whose theorem
no ARM64 part proves, `library` the standard library for aarch64-macos, and `verdicts` the original's verdict over
crates of the compiler as checked for ARM64 (arm64/verdict.py). The steps are prove.py's own functions, so an edit to that
script or to its lists comes along. $COMMIT and $RUN say what is checked, and in which run. With $EARLIER, a folder from `earlier`,
`run` takes the steps from there whose whole input is the same. That is never a full check from nothing. With $PUT_TOGETHER=yes it only
takes those that a run from nothing ran, by the checker that pin.json names."""
import contextlib, functools, glob, hashlib, importlib.util, io, itertools, json, os, re, shutil, struct, subprocess, sys, tempfile, threading, time

import one_step, pin, rows


class Later:
    """A module that is imported when something of it is first asked for. A job of wrong variants has no file of own_checks.py
    (rows.LEFT_OUT) and asks it for nothing, so no row can rest on it."""
    def __init__(self, name): self.name = name
    def __getattr__(self, it): return getattr(importlib.import_module(self.name), it)


own_checks = Later("own_checks")  # the original's own checks, and those that the ground job and `hardware` run after their steps

HERE = os.path.dirname(os.path.realpath(__file__))
REPO = os.path.realpath(HERE + "/../../..")
ARM64 = REPO + "/rattle/compiler/backend/arm64"
PARTS = ("arm64", "recheck", "hardware", "darwin")
FROM_NOTHING, TOGETHER = os.environ.get("FROM_NOTHING") == "yes", os.environ.get("PUT_TOGETHER") == "yes"
DAILY = os.environ.get("DAILY") == "yes"  # the ordinary mode, with pin.json's daily checker in the place of the commit's own
with open(one_step.__file__, "rb") as f: STEP = hashlib.file_digest(f, "sha256").hexdigest()
# Only when they are named: the x86-64 theorems of the compiler's other crates, and what two scripts prove on ARM64.
MORE = ("x86", "x86-all", "x86-tests", "x86-library", "o3", "quick", "shared", "library", "verdicts")
# The jobs of part `verdicts`, each with the root of arm64/verdict.py that it is about. A job whose name ends with -ground hands on
# what it proved, and what it was handed, and a later one starts from the jobs before it in VERDICT_BEFORE.
VERDICT_JOBS = {"verdicts-ground": "objects", "verdicts-builds": "builds", "verdicts-front-ground": "front", "verdicts-prover": "prover"}
VERDICT_BEFORE = {"objects": [], "builds": ["objects"], "front": ["objects"], "prover": ["objects", "front"]}
# Those scripts, what each is about, and the functions that a job calls. An older script without them can't be run a part at a time.
SCRIPTS = {"o3": ("performs/prove.py", "the optimizer", ("left_out", "crates_needed", "theorems_needed", "one_wrong")),
           "quick": ("quick/prove.py", "Quick", ("left_out", "crates_needed", "theorems_needed", "refused_by", "one_wrong", "lay_out_all"))}
# full7: the crates whose x86-64 theorems we run before a release, beside check.sh.
X86 = "heap assembler object runtime hosted adapters x64_backend codegen macho_image macho link resolve cli rattle".split()
# Crates below those that have no theorem, by their own README.md, and the ones in X86 whose theorems rest on what they claim. There are none now.
UNPROVED = {}
X86_TOPS = ("compiler/cli/rattle", "compiler/backend/link", "compiler/resolve")
AXIOMS = {"rattle": ["antt"]}  # what BUILD.bazel lets a crate assume. The step isn't given it, so it must do without.
GROUPS = {"arm64-theorems": 2, "arm64-wrong": 14, "x86-theorems": 4, "x86-all": 12, "x86-tests": 8, "x86-library": 3, "x86-shared": 6, "o3-wrong": 12, "quick-theorems": 3, "quick-wrong": 8, "darwin-wrong": 7}
# Seconds on a busy Mac with one thread, from our logs. They only decide which steps go together.
SECONDS = {"x64_backend": 600, "layout": 520, "runtime": 410, "recipes": 290, "assembler": 260, "link": 260, "object": 200,
           "arm64_theory": 140, "table_listings": 135, "tables": 100, "proof_terms": 7300, "statements": 2900, "simplify": 2100, "resolve": 1500, "rattle": 510, "cli": 225, "macho": 192, "codegen": 210}
# The crates of `shared` whose theorems take longest, each in a job `x86-long-N` of its own, which makes the contracts below it and doesn't
# wait for `x86-ground`. One that isn't in `shared` any more leaves its job empty, and any other is in an `x86-shared` job.
LONG = ("proof_terms", "simplify")
GROUPS["x86-long"] = len(LONG)
# Seconds that an earlier run took (times.py). Like SECONDS, they only decide the order and which job runs what, never whether something
# runs, so a missing or unreadable one is no fault.
TIMES_AT = HERE + "/times.json"
# The crates whose theorem isn't checked on ARM64, with what isn't known because of it.
UNCHECKED = REPO + "/rattle/tools/arm64-port/M7/UNCHECKED.md"
# The changes that prove.py tries one at a time, each in a function of its own.
SINGLE = {"odd_code": "code of one byte that can be loaded", "word_with_stub": "a stub for a NearWord", "field_with_stub": "a reference that may get a stub",
          "plain_load": "a plain load of a shared word", "first_value": "a thread local's first value"}
# Those that try several, with the lists that name them. A name comes with what it is about, as the control among them is a comment.
SEVERAL = {"wrong_limits": ("a constant", ("WRONG_LIMITS", "WRONG_ENCODER", "WRONG_WRITER")), "wrong_programs": ("a program", ("WRONG_PROGRAMS", "WRONG_CODE")),
           "wrong_routines": ("the runtime", ("WRONG_ROUTINES",)), "wrong_steps": ("macOS's machine code", ("WRONG_STEPS",)),
           "wrong_races": ("several threads", ("WRONG_RACES",)), "wrong_macos": ("macOS", ("WRONG_MACOS",)), "order": ("order/", ("WRONG_ORDER",))}
# Those of SEVERAL that run their rows one after another, so that each row is a row of its own here too: by the kind that the row has
# here, the function and the list. wrong_steps changes many functions in one round, so it stays whole. order/'s rows are run by its own
# script, which `order` gives the names of those that are left in the list.
LISTS = {"limits": ("wrong_limits", "WRONG_LIMITS"), "encoder": ("wrong_limits", "WRONG_ENCODER"), "writer": ("wrong_limits", "WRONG_WRITER"),
         "programs": ("wrong_programs", "WRONG_PROGRAMS"), "code": ("wrong_programs", "WRONG_CODE"), "routines": ("wrong_routines", "WRONG_ROUTINES"),
         "macos": ("wrong_macos", "WRONG_MACOS"), "races": ("wrong_races", "WRONG_RACES"), "order": ("order", "WRONG_ORDER")}
SPLIT = {function for function, _ in LISTS.values()}
# Part `darwin`: the wrong variants of arm64_darwin, which their own script tries. A job gives it some of their names.
DARWIN = ARM64 + "/darwin/tests/wrong.py"
# How a row of the baseline's script ends that is wrong and still accepted, and the seconds for a variant by the crate of its last step.
NO_ORDER = "says nothing of order"
LAST_STEP = {"arm64_theory": 150, "codegen": 170, "arm64_theorems": 20, "runtime": 180, "adapters": 105}


OPENED = {os.path.abspath(__file__)}  # each .py file that this process has opened, or its .pyc, so also one that a script loads in a way of its own
sys.addaudithook(lambda event, about: OPENED.add(about[0]) if event == "open" and isinstance(about[0], str) and about[0].endswith((".py", ".pyc")) else None)


def scripts():
    """The scripts of the repository that this process has loaded, with their sums. `recheck` runs one in another process, which isn't here."""
    def source(p):
        try: return importlib.util.source_from_cache(p) if p.endswith(".pyc") else p
        except ValueError: return p
    found = {os.path.relpath(os.path.realpath(source(p)), REPO) for p in list(OPENED)}
    return {p: sum_of(f"{REPO}/{p}") for p in sorted(found) if p.startswith("rattle/") and p.endswith(".py") and os.path.isfile(f"{REPO}/{p}")}


def load(out="/none"):
    """prove.py as a module, with OUT as its folder."""
    os.environ.setdefault("RATTLE", "/none"); os.environ.setdefault("ANTT", "/none")
    if ARM64 not in sys.path: sys.path.insert(0, ARM64)
    sys.dont_write_bytecode = True
    old, sys.argv = sys.argv, ["prove.py", out]
    try: import prove
    finally: sys.argv = old
    return prove


def has_script(part):
    """Whether the part's script is here, and can be run a part at a time."""
    path, _, names = SCRIPTS[part]
    if not os.path.exists(f"{ARM64}/{path}"): return False
    with open(f"{ARM64}/{path}") as f: text = f.read()
    return all(f"\ndef {name}(" in text for name in names)


def load_script(part, out="/none"):
    """The part's script as a module. It adds its crates to prove.py's, so a process can have only one of them."""
    prove = load(out)
    spec = importlib.util.spec_from_file_location(part + "_prove", f"{ARM64}/{SCRIPTS[part][0]}")
    its = importlib.util.module_from_spec(spec)
    old, sys.argv = sys.argv, ["prove.py", out]
    try: spec.loader.exec_module(its)
    finally: sys.argv = old
    prove.below.cache_clear()
    names = [name for name, *_ in its.WRONG]
    if len(set(names)) != len(names): raise SystemExit(f"two wrong variants in {SCRIPTS[part][0]} have one name")
    return its


# ---------------------------------------------------------------------------------------------------- x86

@functools.cache
def rule_of(folder, name):
    with open(f"{REPO}/rattle/{folder}/BUILD.bazel") as f: text = f.read()
    for m in re.finditer(r"^\w+\(\n(.*?)^\)", text, re.M | re.S):
        if f'\n    name = "{name}"' in "\n" + m[1]: return m[1]
    raise SystemExit(f"no rule {folder}:{name}")


def folder_of(path): return path.removeprefix("build/").removesuffix("/src/main.rt")


@functools.cache
def theorem_tests():
    """The labels of the crates under compiler/ that a theorem_test proves, and how many more are in folders of tests."""
    labels, in_tests = [], 0
    for at, folders, names in os.walk(REPO + "/rattle/compiler"):
        folders.sort()
        if "BUILD.bazel" not in names: continue
        folder = os.path.relpath(at, REPO + "/rattle")
        with open(at + "/BUILD.bazel") as f: rules = re.findall(r"^theorem_test\(\n(.*?)^\)", f.read(), re.M | re.S)
        if "tests" in folder.split("/"): in_tests += len(rules); continue
        labels += [re.sub("^:", folder + ":", re.search(r'\n    crate = "([^"]+)"', "\n" + r)[1]).removeprefix("//") for r in rules]
    return labels, in_tests


def attribute(rule, name):
    """An attribute of a rule as its text, or nothing."""
    m = re.search(rf"\n    {name} = (\[.*?\]|[^\n]*?),?\n", "\n" + rule, re.S)
    return m and m[1]


def without_theorem(crates):
    """Those that the build files give no theorem: no theorem_test, nothing that is proved on a build, and no proofs, or only some of
    them, as for those in UNPROVED."""
    tested = {label.split(":")[-1] for label in theorem_tests()[0]}
    return [c for c, (path, *_) in crates.items() if c not in tested and attribute(rule_of(folder_of(path), c), "proves_on_build") == "False"
            and (c in UNPROVED or not os.path.isdir(f"{REPO}/rattle/{folder_of(path)}/proofs"))]


def is_library(crates, c): return crates[c][0].startswith("library/")


def others(prove):
    """The crates of x86-all: all that have a theorem, but for those in X86 and the library's."""
    none = without_theorem(prove.CRATES)
    return [c for c in prove.CRATES if c not in X86 and c not in none and not is_library(prove.CRATES, c)]


def shipped():
    """The crates that the compiler is built from, by its build files."""
    return x86_crates(["compiler/cli/rattle"])


def shared():
    """The crates of the part `shared`: those that the Mac compiler ships and that no script of ARM64 checks, but for those with a change of
    ours below them, which UNCHECKED.md names: what is proved of the original's files says nothing about those. Of the library, only
    nothing, as `library` proves it for macOS. It loads prove.py's scripts and changes their lists, so a job asks for it in a process of its own, with `the_shared`."""
    holes = same_unchecked()  # it loads the scripts
    its = load_script("quick")
    checked = {*its.prove.THEOREMS, *its.performs.theorems_needed(), *its.theorems_needed()}
    all = shipped()
    # What rests on a file of ours is not the original's, also where a verdict of ours checks it.
    out = {*checked, *holes, *ours_not_scripted()[1], *without_theorem(all)}
    return [c for c in all if c not in out and not is_library(all, c)]


@functools.cache
def the_shared():
    said = subprocess.run([sys.executable, "-B", os.path.realpath(__file__), "shared"], capture_output=True, text=True)
    if said.returncode: raise SystemExit(f"the crates of part shared couldn't be listed: {said.stderr[-3000:]}")
    return said.stdout.split()


# ---------------------------------------------------------------------------------------------------- the library for macOS

PROGRAM = "library rattle-prove: the program of tests/rattle-mac/darwin and the library, for aarch64-macos"


def library_crates():
    """Every crate of the library, as targets.py lists them for check.sh and mac-library.sh."""
    said = subprocess.run([sys.executable, "-B", ARM64 + "/targets.py", "--library"], check=True, capture_output=True, text=True).stdout
    return said.strip().split(",")


def library_steps(): return [PROGRAM, *(f"library {c} theorem" for c in library_crates())]


def run_library(result, out, words=None):
    """Proves the library with mac-library.sh, from nothing: it builds its own compiler, and starts with an empty cache. A crate
    counts if rattle-prove left the mark of a finished proof. Where an earlier run did that with the very same input, its whole
    result is taken."""
    key = library_key()
    if not FROM_NOTHING and os.environ.get("REUSE") in ("yes", "together") and (old := earlier_library(key)):
        result.has["whole"] = old["whole"] | {"taken": True}
        print(f"library: taken whole from run {old['whole']['run']}, which had the same input", flush=True)
        for step in library_steps(): result.step(step)
        return
    result.has["whole"] = {"key": key, "run": result.has["run"], "date": round(time.time()), "from_nothing": FROM_NOTHING, "taken": False}
    at, work = out + "/library", out + "/library-work"
    if os.path.exists(at) or os.path.exists(work): raise SystemExit(f"{at} or {work} is there already, and the library is proved from nothing")
    words = words or ["bash", HERE + "/mac-library.sh", os.environ["LIBRARY_SEED"], work, at]
    start = time.time()
    p = subprocess.Popen(words, stdin=subprocess.DEVNULL)  # it takes an hour, so what it says comes out as it goes
    _, status, usage = os.wait4(p.pid, 0)
    p.returncode = code = os.waitstatus_to_exitcode(status)
    result.command("mac-library.sh", code, time.time() - start, usage)
    result.step(PROGRAM, "accepted" if one_step.accepted(code) else "refused")
    for c in library_crates():
        done = glob.glob(f"{glob.escape(at)}/cache/crates/{c}-*/{c}.done")
        result.step(f"library {c} theorem", "accepted" if done else "refused")


LIBRARY_RAN = "from nothing, by a compiler that its job builds from this commit for that target"  # what told_library says of a run that proved them


def told_library(parts):
    """What the verdict says about the library's theorems for macOS."""
    if "library" not in parts: return ["**The library's theorems for aarch64-macos weren't checked here**: that is part `library`."]
    left = []
    for c in library_crates():
        with open(f"{REPO}/rattle/library/{c}/BUILD.bazel") as f: rules = f.read()
        if it := attribute(rules, "unproved"): left.append(f"{c} ({', '.join(re.findall(chr(34) + '([^' + chr(34) + ']+)', it)[::2])})")
    return [f"Part `library` checks the theorems of {', '.join(library_crates())} with `--target aarch64-macos` and the feature `std/linux-calls`, "
            f"{LIBRARY_RAN}. **std's own macOS layer isn't read by it**: with that feature std makes "
            "Linux's system calls, which the runtime's shim, in C and not proved, carries out."
            + (f" Modules that the build files list as unproved are left out: {'; '.join(left)}." if left else "")]


# ---------------------------------------------------------------------------------------------------- the library for x86-64 Linux

def left_unproved(c):
    """The modules of a library crate that the original's BUILD.bazel lists as unproved. Its theorem is about all the others."""
    with open(f"{REPO}/rattle/library/{c}/BUILD.bazel") as f: it = attribute(f.read(), "unproved")
    return re.findall(r'"([^"]+)"', it) if it else []


def library_words(prove, crate, step):
    """What the original gives a step of a library crate beside what every crate gets, as bazel/proofs.bzl and tools/prove/rattle-prove
    do: its depth of types, the modules that it leaves unproved, and that it is sliced."""
    rule = "\n" + rule_of(folder_of(prove.CRATES[crate][0]), crate)
    words, depth = [], attribute(rule, "needs_type_depth")
    if depth is not None and step in ("contracts", "theorem"): words += ["--max-type-depth", depth]
    if step == "theorem": words += [w for m in left_unproved(crate) for w in ("--unproved-module", m)]
    if attribute(rule, "sliced") == "True" and step in ("theorem", "typing"): words += ["--sliced"]
    return words


def told_x86_library(parts):
    """What the verdict says about part `x86-library`: each crate, and what its theorem leaves out."""
    if "x86-library" not in parts: return []
    each = [f"- `{c}`" + (f": without the unproved modules {', '.join(left)}" if (left := left_unproved(c)) else "") for c in library_crates()]
    return ["Part `x86-library` checks `theorem` and `typing` of each crate of the standard library, about these sources, ours, for "
            "x86_64-linux. A step that isn't accepted is a fault. No program's verdict is built, and the library's tests aren't proved. "
            "The modules that the original's build files list as unproved are left out here too.", "", *each, ""]


TESTS_LEFT = "The theorems of the compiler's own tests weren't checked here: that is part `x86-tests`."


def not_here(parts):
    """What the parts that ran leave to say about the x86-64 theorems, from the build files."""
    if not {"x86", "x86-all", "x86-tests"} & set(parts):
        if "x86-library" in parts:
            return ["Of the theorems about x86-64, only the library's" + (" and those of part `shared`" if "shared" in parts else "")
                    + " were checked here. The others are the parts `x86`, `x86-all` and `x86-tests`."]
        return [("Of the theorems about x86-64, only those of part `shared` were checked here. The others are" if "shared" in parts else "No theorem about x86-64 was checked here: they are")
                + " the parts `x86`, `x86-all` and `x86-tests`, a run of their own."]
    if "x86-all" not in parts: return [] if "x86-tests" in parts or "x86" not in parts else [TESTS_LEFT]
    crates, said = x86_crates([*X86_TOPS, *theorem_tests()[0]]), []
    said += [f"{c} has no theorem, by its BUILD.bazel." for c in without_theorem(crates)]
    library = [c for c in crates if is_library(crates, c) and not (c in X86 and "x86" in parts)]
    more = [n for n in sorted(os.listdir(REPO + "/rattle/library")) if n not in crates and n != "third_party" and os.path.isdir(f"{REPO}/rattle/library/{n}")]
    if "x86-library" in parts: library = more = []
    else: said.append(f"The library's theorems weren't checked here: {', '.join(library + more)}.")
    for c in library:
        if left := attribute(rule_of(folder_of(crates[c][0]), c), "unproved"): said.append(f"{c} has unproved modules, by its BUILD.bazel: {', '.join(re.findall(chr(34) + '([^' + chr(34) + ']+)', left)[::2])}.")
    if "x86" not in parts: said.append(f"The theorems of part x86 weren't checked here: {', '.join(X86)}.")
    if "x86-tests" not in parts: said.append(TESTS_LEFT)
    return said


def x86_crates(tops=X86_TOPS):
    """The crates below these as prove.py's CRATES has them, from their BUILD.bazel files. A crate whose source the build
    computes is under build/."""
    crates = {"core": ["library/core"]}
    def add(label):
        folder, _, name = label.partition(":")
        name = name or folder.split("/")[-1]
        if name in crates:
            assert folder_of(crates[name][0]) == folder, f"two crates are named {name}"
            return name
        deps = re.search(r"\n    deps = \[(.*?)\]", "\n" + rule_of(folder, name), re.S)
        its = [add(d) for d in re.findall(r'"//([^"]+)"', deps[1])] if deps else []
        at = f"{REPO}/rattle/{folder}/src/"
        path = folder if os.path.exists(at + "lib.rt") else folder + "/src/main.rt" if os.path.exists(at + "main.rt") else "build/" + folder
        crates[name] = [path, "core", *(d for d in its if d != "core")]
        return name
    for top in tops: add(top)
    return crates


def verdicts_front(prove):
    """The crates that only the verdicts over the front end and the prover link: not those below the roots that were there before
    them, whose rows in UNCHECKED.md are about what a theorem checked in part leaves out."""
    import verdict  # beside prove.py
    listed = dict(prove.CRATES)
    verdict.add_crates(prove)
    below = lambda *roots: {c for root in roots for name in verdict.ROOTS[root] for c in [*prove.below(name), name]}
    found = below("prover") - below("objects", "builds")
    prove.CRATES.clear()
    prove.CRATES.update(listed)
    prove.below.cache_clear()
    return found


def unchecked():
    """The compiler's crates whose theorem nothing checks on ARM64, though they have code and rest on a file of ours. prove.py's own rule
    says which those are, and the three scripts' lists and the roots of arm64/verdict.py say what is checked. No name is left out by
    how it begins."""
    return ours_not_scripted()[0]


@functools.cache
def ours_not_scripted():
    """Of the crates with code that rest on a file of ours and that none of the three scripts checks: those that no verdict checks
    either, and those that only the verdicts over the front end and the prover do (part `verdicts`)."""
    its = load_script("quick")  # it loads O3's too
    prove = its.prove
    checked = {*prove.THEOREMS, *its.performs.theorems_needed(), *its.theorems_needed()}
    front = verdicts_front(prove)
    all, own = x86_crates(), {c: [folder_of(it[0]), *it[1:]] for c, it in prove.CRATES.items()}
    computed = {c for c, it in all.items() if it[0].startswith("build/")}  # their source isn't in the repository, but it is code
    prove.CRATES.update({c: [folder_of(it[0]), *it[1:]] for c, it in all.items()})
    for c, it in own.items(): prove.CRATES[c] = [it[0], *dict.fromkeys([*it[1:], *prove.CRATES[c][1:]])]  # what either says that it uses
    prove.below.cache_clear()
    ours = [c for c in prove.CRATES if c not in checked and prove.is_ours(c) and (c in computed or prove.has_code(c))]
    return [c for c in ours if c not in front], [c for c in ours if c in front]


def said_unchecked():
    """The names in UNCHECKED.md, each with what isn't known. A row is `| `crate`, `crate` | why |`."""
    rows = re.findall(r"^\| (`[^|]*`) \| (.*\S) *\|$", open(UNCHECKED).read(), re.M)
    return [name for names, _ in rows for name in re.findall(r"`([^`]+)`", names)]


def same_unchecked():
    holes, said = unchecked(), said_unchecked()
    wrong = [f"{c} has code and rests on a file of ours, and no script checks its theorem: give it one, or say in UNCHECKED.md what isn't known" for c in holes if c not in said]
    wrong += [f"{c} is in UNCHECKED.md, but it is checked, or rests on nothing of ours: take it out" for c in dict.fromkeys(said) if c not in holes]
    wrong += [f"{c} is in UNCHECKED.md twice" for c in dict.fromkeys(said) if said.count(c) > 1]
    if wrong: raise SystemExit("\n".join(wrong))
    return holes


# The logics for tests, each with the layer that it adds to.
TEST_LOGIC = {f'"//compiler:{name}"': (layer, name) for name, layer in (("front_test_logic", "front"), ("backend_test_logic", "backend"), ("test_logic", "whole"))}


def libraries_of(name):
    """A rattle_logic of compiler/BUILD.bazel: the libraries, with their folders."""
    block = re.search(r'\n    name = "%s",(.*?)\n\)' % name, open(REPO + "/rattle/compiler/BUILD.bazel").read(), re.S)[1]
    return {n: folder for folder, n in re.findall(r'"//([^"]+)": "([^"]+)"', block)}


def kind_of(job): return re.sub(r"-\d+$", "", job)


@functools.cache
def crates_of_tests():
    """The labels of the crates that a theorem_test in a folder of tests proves. With `.tests` at the end, it is the crate with its #[test] functions."""
    import original
    return [original.crate_of(label) for kind, label in original.targets() if kind == "theorem_test" and label.startswith("compiler/") and "tests" in label.split(":")[0].split("/")]


def for_x86(prove, kind="x86"):
    """Turns prove.py into the check of the compiler's own crates, with upstream's assembler and nothing from over/. In the jobs `x86-all`,
    `x86-shared`, `x86-long` and `x86-tests` it is about the crates of those parts, and not those in X86. In `x86-library` it is about the
    library's crates, each with the original's own words for them (`library_words`)."""
    with_tests = {l.split(":")[1].removesuffix(".tests") for l in crates_of_tests() if l.endswith(".tests")} if kind == "x86-tests" else set()
    tops = {"x86-all": theorem_tests()[0], "x86-shared": theorem_tests()[0], "x86-long": theorem_tests()[0], "x86-tests": [l.removesuffix(".tests") for l in crates_of_tests()]}.get(kind, [])
    library = library_crates() if kind == "x86-library" else []
    if library:
        tops = [f"library/{c}" for c in library]
        prove.LIBRARY = [*prove.LIBRARY, *(c for c in library if c not in prove.LIBRARY)]
    import layers
    prove.CRATES.clear(); prove.CRATES.update(x86_crates([*X86_TOPS, *tops]))
    # A crate below another is built without its tests, so one can't be both.
    if both := sorted(with_tests & {d for it in prove.CRATES.values() for d in it[1:]}): raise SystemExit(f"these are proved with their tests, and other crates use them: {', '.join(both)}")
    prove.THEOREMS = {c: ["its functions meet their contracts"] for c in (others(prove) if kind == "x86-all" else the_shared() if kind in ("x86-shared", "x86-long") else library if library else [l.split(":")[-1] for l in tops] if tops else X86)}
    prove.below.cache_clear()
    for c in X86:
        if c in UNPROVED or not os.path.isdir(f"{REPO}/rattle/{folder_of(prove.CRATES[c][0])}/proofs"): raise SystemExit(f"{c} is in X86, and has no theorem")
    for c, above in UNPROVED.items():
        if c not in without_theorem(prove.CRATES): raise SystemExit(f"{c} is in UNPROVED, and has a theorem_test now")
        if above != (its := [d for d in X86 if c in prove.below(d)]): raise SystemExit(f"UNPROVED: {c} is below {its}, not {above}")
    # //compiler:logic has some libraries that backend_logic lacks. Only the last layer has them.
    whole, backend = libraries_of("logic"), libraries_of("backend_logic")
    more = [(n, f) for n, f in whole.items() if n not in backend]
    assert more and set(backend) <= set(whole)
    prove.X86_LOGIC = [*prove.X86_LOGIC, *more]
    def split(libraries, base):
        names = [n for n, _ in libraries]
        return dict(zip(layers.LAYERS, (base, names.index("X86"), names.index(more[0][0]), len(names))))
    layers.split = split
    layer_of = layers.layer_of
    layers.layer_of = lambda c, library, build, model: "base" if c == "logic_hashes" else layer_of(c, library, build.replace("/rattle/build/", "/rattle/"), model)

    prove.UNMEASURED = True
    # The record and over/absent are about the ARM64 tree. Here nothing may be left out.
    left_out = prove.parts.left_out
    def none_left_out(proof, crates, wanted, proved):
        folders = {c: [folder_of(it[0]), *it[1:]] for c, it in crates.items()}
        return left_out(proof, folders, wanted, proved)
    prove.parts.left_out, prove.parts.absent_from = none_left_out, lambda folder: set()
    prove.parts.differs = lambda found, out, whole: "\n".join(["modules are left out:"] * any(g for _, g in found.values()) + prove.parts.lines(found))

    class Proof(prove.Proof):
        def words(self, crate):
            """Six crates of the compiler's tests ask for a logic with libraries of tests. Each such logic is checked here once, from nothing."""
            words = super().words(crate)
            if not (more := TEST_LOGIC.get(attribute(rule_of(folder_of(prove.CRATES[crate][0]), crate), "logic"))): return words
            (every, sizes), (layer, name) = prove.libraries(), more
            below = every[:sizes[layer]]  # prove.py has one of the test libraries in all of its layers
            libraries = below + [it for it in ((n, f + "/src") for n, f in libraries_of(name).items()) if it not in below]
            named = layers.words(self.out, layer + "-tests", libraries, {layer + "-tests": len(libraries)})
            if not os.path.exists(layers.folder(self.out, layer + "-tests")):
                with open(f"{self.out}/hashes-{layer}-tests", "w") as f: f.write("".join(self.line_of(*it) for it in libraries))
                # The step's crate name has to be an identifier, which the names of the folders and files here aren't.
                self.must(layer + "_tests", "logic", ["--threads", prove.THREADS, *named], os.path.basename(layers.folder(self.out, layer + "-tests")))
            old = ["--checked-logic", layers.folder(self.out, "whole"), *layers.words(self.out, "whole", every, sizes)]
            at = words.index("--checked-logic")
            if words[at:at + len(old)] != old: raise prove.Surprise(f"{crate} has another logic than its test logic stands on")
            return [*words[:at], "--checked-logic", layers.folder(self.out, layer + "-tests"), *named, *words[at + len(old):]]

        def line_of(self, name, folder):
            """A library's line in the list of hashes, as `logic` of prove.py writes it."""
            its = sorted(prove.files(f"{self.src}/{folder}", ".antt"), key=str.encode)
            text = b""
            for file in its:
                with open(f"{self.src}/{folder}/{file}", "rb") as f: text += f.read() + b"\0"
            return f"{name} {hashlib.sha256(struct.pack('<Q', len(text)) + text).hexdigest()} {' '.join(its)}\n"

        def step(self, crate, step, words, end):
            if library: words = [*library_words(prove, crate, step), *words]
            return super().step(crate, step, ["--tests", *words] if crate in with_tests else words, end)

        def source(self, crate):
            path = prove.CRATES[crate][0]
            return path if path.endswith(".rt") else path + "/src/lib.rt"

        def antt(self, crate, folder, prefix, only=""):
            at = f"{folder_of(prove.CRATES[crate][0])}/{folder}"
            return [w for f in sorted(prove.files(f"{self.src}/{at}", ".antt")) if not only or f == only + ".antt" or f.startswith(only + "/")
                    for w in ("--antt", f"{prefix}{f}={at}/{f}")]

        def theorem(self, crate):
            rule = "\n" + rule_of(folder_of(prove.CRATES[crate][0]), crate)
            axioms = re.search(r"\n    axioms = \[(.*?)\]", rule, re.S)
            asks = re.findall(r'"([^"]+)"', axioms[1]) if axioms else []
            if "\n    unproved = " in rule and not library or asks != AXIOMS.get(crate, []): raise prove.Surprise(f"{crate} asks for something unproved: the original's BUILD.bazel lists unproved modules; use rattle-prove")
            # needs_type_depth and sliced aren't passed on either, but without them a step only refuses more.
            for name in ("processor", "crate_features", "debug_assertions", "crate_edition", "crate_env"):
                if attribute(rule, name): raise prove.Surprise(f"{crate} is proved with {name}, which this step doesn't pass on")
            self.must(crate, "theorem", [*self.words(crate), "--contracts", f"{self.out}/{crate}.contracts",
                                         *self.antt(crate, "proofs", ""), "--untracked", self.source(crate)], crate + ".theorem")
            self.typing(crate)
    return Proof


def lay_out_x86(prove, tree):
    """The repository's folders as they are, and the sources that the build computes. Those of crates come from build.sh."""
    shutil.rmtree(tree, ignore_errors=True)
    os.makedirs(tree + "/rattle/build/scripts/src")
    for n in ("antt", "x86-model"): os.symlink(f"{REPO}/{n}", f"{tree}/{n}")
    for n in ("antt", "bazel", "library", "logic", "compiler"): os.symlink(f"{REPO}/rattle/{n}", f"{tree}/rattle/{n}")
    os.symlink(os.path.realpath(os.environ["GENERATED"]) + "/compiler", tree + "/rattle/build/compiler")
    prove.call_table(tree)
    os.symlink(REPO + "/rattle/logic/semantics/machine/tests/src/Script.antt", tree + "/rattle/build/scripts/src/Script.antt")
    open(tree + "/rattle/build/scripts/src/Lib.antt", "w").write("pub mod Script\n")


# ---------------------------------------------------------------------------------------------------- the plan

@functools.cache
def times():
    try:
        with open(TIMES_AT) as f: its = json.load(f)
        return {kind: {name: float(seconds) for name, seconds in of.items()} for kind, of in its.items()}
    except (OSError, ValueError, TypeError, AttributeError): return {}


def timed(kind, name): return times().get(kind, {}).get(name)


def split(names, count, weight):
    """Puts the names in groups of about the same weight, the heaviest first."""
    groups = [[] for _ in range(count)]
    for name in sorted(names, key=lambda n: (-weight(n), names.index(n))):
        min(groups, key=lambda g: (sum(map(weight, g)), len(g))).append(name)
    return [sorted(g, key=names.index) for g in groups]


def changes(prove):
    """Every wrong variant that prove.py tries on finished outputs: words, theorems, macOS's routines, the thread model, and the single ones."""
    return ([("word", name) for name, *_ in prove.WRONG_WORDS] + [("theorem", name) for name, *_ in prove.WRONG_THEOREMS]
            + [("system", name) for name, *_ in getattr(prove, "WRONG_SYSTEM", ())] + [("threads", name) for _, name, *_ in getattr(prove, "WRONG_THREADS", ())]
            + [("single", name) for name in SINGLE if hasattr(prove, name)]
            + [(kind, row[0]) for kind, (function, listed) in LISTS.items() if hasattr(prove, function) for row in getattr(prove, listed, ())]
            + [("several", name) for name in SEVERAL if name not in SPLIT and hasattr(prove, name)])


def control_theorems(prove): return {name for name, _, module in prove.WRONG_THEOREMS if module is None}
def of_order(prove): return {name for name in control_theorems(prove) if name.endswith(NO_ORDER)}


def said_accepted(prove, name): return f"arm64 {'wrong one accepted' if name in of_order(prove) else 'control accepted'}: {name}"


def weight_of(prove, change):
    """Seconds, from a few logs. A variant that brings a proof of its own says which steps it runs, and the last takes most of the time."""
    kind, name = change
    if seconds := timed("arm64-wrong", f"{kind} {name}"): return seconds
    its = next((it for n, it, _ in prove.WRONG_THEOREMS if n == name), None) if kind == "theorem" else None
    if its and isinstance(its, tuple): return LAST_STEP.get(its[0][-1].split()[0], 150)
    return {"word": 150, "several": 500, "order": 13}.get(kind, 100)  # one of order/'s is a check of its one crate


def several(prove, name):
    """The steps of a function that tries several."""
    about, lists = SEVERAL[name]
    if name == "wrong_steps": return [f"arm64 wrong one refused: {about}, a wrong step in {goal}" for _, goal, *_ in prove.WRONG_STEPS]
    return [f"arm64 {'control accepted' if it[-1] is None else 'wrong one refused'}: {about}, {it[0]}" for l in lists for it in getattr(prove, l)]


def listed_step(prove, kind, name):
    """The step of a row of one of LISTS, as `several` gives it."""
    function, listed = LISTS[kind]
    row, = [it for it in getattr(prove, listed) if it[0] == name]
    return f"arm64 {'control accepted' if row[-1] is None else 'wrong one refused'}: {SEVERAL[function][0]}, {name}"


def controls_of(prove):
    """The variants that have to be accepted, by name."""
    return (control_theorems(prove) | {name for name, *_, module in getattr(prove, "WRONG_SYSTEM", ()) if module is None}
            | {row[1] for row in getattr(prove, "WRONG_THREADS", ()) if row[4] is None})


@functools.cache
def size_of(folder):
    """Bytes of code, specs and proofs."""
    at = f"{REPO}/rattle/{folder}"
    return sum(os.path.getsize(f"{f}/{n}") for part in ("src", "specs", "lemmas", "proofs") for f, _, names in os.walk(f"{at}/{part}") for n in names)


def guess(prove, crate):
    """Seconds for the split, until a run has measured them: the crates that we have times for took 8 to 30 for each 100 KB."""
    return SECONDS.get(crate) or 10 + size_of(folder_of(prove.CRATES[crate][0])) / 5000 * (2 if is_big(prove, crate) else 1)


@functools.cache
def darwin_rows():
    """The tables of darwin/tests/wrong.py: its own lines make them, from the first up to its first proof."""
    with open(DARWIN) as f: text = f.read()
    its = {}
    exec(compile(text[text.index("\nS, D, M = "):text.index("\nproof = prove.Proof")], DARWIN, "exec"), its)
    return its


def darwin_names(): return [*darwin_rows()["controls"], *darwin_rows()["wrong"], "alarms"]


def darwin_step(name):
    """A row that brings a reason is held as a control: the judge can't tell what its refusal shows."""
    its = darwin_rows()
    if name == "alarms": return "darwin alarms silent"
    if name in its["controls"]: return f"darwin control accepted: {name}"
    return f"darwin row held as a control: {name}" if len(its["wrong"][name]) > 4 else f"darwin wrong one refused: {name}"


def darwin_weight(name):
    """Seconds on an M1: 22 for a row, and 26 where the writer of the file changes."""
    if seconds := timed("darwin-wrong", name): return seconds
    if name == "alarms": return 30
    its = darwin_rows()
    return 26 if (its["controls"].get(name) or its["wrong"][name])[0].startswith("image/") else 22


def group(prove, job):
    kind, number = re.fullmatch(r"(.*)-(\d+)", job).groups()
    if kind == "darwin-wrong": return split(darwin_names(), GROUPS[kind], darwin_weight)[int(number) - 1]
    if kind == "x86-long": return [c for c in LONG[int(number) - 1:int(number)] if c in prove.THEOREMS]
    if kind == "x86-shared": return split([c for c in prove.THEOREMS if c not in LONG], GROUPS[kind], lambda c: timed(kind, c) or guess(prove, c))[int(number) - 1]
    if kind == "x86-library": return split(list(prove.THEOREMS), GROUPS[kind], lambda c: timed(kind, c) or guess(prove, c))[int(number) - 1]
    if kind in ("x86-all", "x86-tests"): return split(list(prove.THEOREMS), GROUPS[kind], lambda c: guess(prove, c))[int(number) - 1]
    if kind == "arm64-wrong": return split(changes(prove), GROUPS[kind], lambda c: weight_of(prove, c))[int(number) - 1]
    return split(list(prove.THEOREMS), GROUPS[kind], lambda c: timed("arm64", c) or SECONDS.get(c, 60))[int(number) - 1]


def asked(text):
    parts = text.split()
    if parts[:1] == ["all"] and not set(parts[1:]) - set(MORE): parts[:1] = PARTS
    if not parts or set(parts) - {*PARTS, *MORE}: raise SystemExit(f"parts: some of {' '.join(PARTS + MORE)}, or `all`, which may have {' or '.join(MORE)} after it")
    for part in SCRIPTS:
        if part in parts and not has_script(part): raise SystemExit(f"this commit has no {SCRIPTS[part][0]} that can be run in parts, so there is no part {part}")
    if "recheck" in parts and "arm64" not in parts: raise SystemExit("recheck needs arm64, whose terms it reads")
    return parts


def jobs(parts):
    own = {"arm64": ["arm64-ground", *(f"{k}-{i + 1}" for k in ("arm64-theorems", "arm64-wrong") for i in range(GROUPS[k])), "arm64-model"],
           "x86": ["x86-ground", *(f"x86-theorems-{i + 1}" for i in range(GROUPS["x86-theorems"])), *own_checks.JOBS],
           "x86-all": ["x86-ground", *(f"x86-all-{i + 1}" for i in range(GROUPS["x86-all"]))],
           "shared": ["x86-ground", *(f"{k}-{i + 1}" for k in ("x86-long", "x86-shared") for i in range(GROUPS[k]))],
           "x86-tests": ["x86-ground", *(f"x86-tests-{i + 1}" for i in range(GROUPS["x86-tests"]))],
           "x86-library": ["x86-ground", *(f"x86-library-{i + 1}" for i in range(GROUPS["x86-library"]))],
           "o3": ["o3-ground", "o3-theorems", *(f"o3-wrong-{i + 1}" for i in range(GROUPS["o3-wrong"])), "o3-recheck"],
           "quick": ["quick-ground", *(f"{k}-{i + 1}" for k in ("quick-theorems", "quick-wrong") for i in range(GROUPS[k])), "quick-recheck"],
           "darwin": ["arm64-ground", *(f"darwin-wrong-{i + 1}" for i in range(GROUPS["darwin-wrong"]))],
           "recheck": ["recheck"], "hardware": ["hardware"], "library": ["library"], "verdicts": list(VERDICT_JOBS)}
    return list(dict.fromkeys(j for p in parts for j in own[p]))


def steps_of(job):
    """What the job has to have accepted, or seen refused."""
    if job in own_checks.JOBS: return own_checks.steps(job)
    if job == "library": return library_steps()
    if job in VERDICT_JOBS: return verdict_steps(job)
    if job.split("-")[0] in SCRIPTS: return script_steps(job)
    if job.startswith("darwin-wrong-"): return [darwin_step(n) for n in group(None, job)]
    prove = load()
    if job.startswith("x86"): for_x86(prove, kind_of(job))
    side = job.split("-")[0]
    ground = list(dict.fromkeys(d for c in prove.THEOREMS for d in [*prove.below(c), c]))
    if job.endswith("-ground"):
        import layers
        return [f"{side} modules left out are the recorded ones"] + [f"{side} {l} logic" for l in layers.LAYERS] + [f"{side} {c} {s}" for c in ground for s in ("interface", "codegen-interface", "contracts")] + (own_checks.mac_steps() if job == "arm64-ground" else [])
    if kind_of(job) == "x86-library": side = "x86 library"  # not the names of part x86's steps, which has some of these crates too
    if re.search(r"-(theorems|all|tests|shared|long|library)-", job): return [f"{side} {c} {s}" for c in group(prove, job) for s in ("theorem", "typing")]
    if "-wrong-" in job:
        controls = controls_of(prove)
        its = group(prove, job)
        found = [said_accepted(prove, n) if n in controls else f"arm64 wrong one refused: {SINGLE.get(n, n)}" for k, n in its if k != "several" and k not in LISTS]
        for kind, name in its: found += several(prove, name) if kind == "several" else [listed_step(prove, kind, name)] if kind in LISTS else []
        if ("single", "first_value") in its: found.append(f"arm64 control accepted: {SINGLE['first_value']}")
        return ["arm64 control accepted: only a comment"] * any(k == "word" for k, _ in its) + found
    if job == "arm64-model": return [f"arm64 wrong model refused by the proofs: {n}" for n, *_ in prove.WRONG_MODEL]
    if job == "hardware": return ["hardware model agrees"] + [f"hardware wrong model refused: {n}" for n, *_ in prove.WRONG_MODEL + prove.WRONG_RICHER] + [own_checks.NUMBERS, own_checks.MEMORY, own_checks.ALONE]
    if job == "recheck": return ["recheck statements", "recheck wrong ones refused"]
    raise SystemExit(f"no job {job}")


def script_steps(job):
    part = job.split("-")[0]
    its = load_script(part)
    import layers  # beside prove.py, which `load` has put in the path
    if job.endswith("-ground"):
        return [f"{part} modules left out are the recorded ones"] + [f"{part} {l} logic" for l in layers.LAYERS] + [f"{part} {c} {s}" for c in its.crates_needed() for s in ("interface", "codegen-interface", "contracts")]
    if job.endswith("-recheck"): return [f"{part} recheck statements"]
    if "-theorems" in job: return [f"{part} {c} {s}" for c in script_theorems(its, job) for s in ("theorem", "typing")]
    return [variant_name(part, variant, getattr(its, "UNORDERED", ())) for variant in script_wrong(its, job)]


def load_verdicts(out="/none"):
    """arm64/verdict.py as a module, and quick/prove.py as it loads it."""
    load(out)
    import verdict as script  # beside prove.py
    return script, script.load(out)


def from_ground(script, prove, job):
    """The crates whose steps the jobs before this one ran."""
    return list(dict.fromkeys(c for root in VERDICT_BEFORE[VERDICT_JOBS[job]] for c in script.crates(prove, root)[:-1]))


def verdict_steps(job):
    script, its = load_verdicts()
    prove, layers, root = its.prove, its.layers, VERDICT_JOBS[job]
    order, done = script.crates(prove, root), from_ground(script, prove, job)
    found = [f"verdicts {l} logic" for l in layers.LAYERS] if root == "objects" else []
    found += [f"verdicts {c} {s}" for c in order if c not in done for s in script.steps_of(prove, c)]
    found += [f"verdicts accepted over {root}"]
    return found + [f"verdicts wrong one refused: {variant[0]}" for variant in script.WRONG if variant[1] == root]


def variant_name(part, variant, unordered=()):
    """A row has a name, a file, the text, what takes its place, who refuses it, and maybe the lemma where."""
    return f"{part} {'wrong one refused' if variant[4] else 'wrong one accepted' if variant in unordered else 'control accepted'}: {variant[0]}"


def script_theorems(its, job):
    """O3's are one job. Of Quick's, `flat` takes most of the time, so it has a job to itself."""
    crates = its.theorems_needed()
    if job == "o3-theorems": return crates
    rest = split([c for c in crates if c != "flat"], GROUPS["quick-theorems"] - 1, lambda c: timed("quick", c) or guess(its.prove, c))
    return [["flat"], *rest][int(job.split("-")[-1]) - 1]


def script_weight(its, kind, variant):
    """A guess. One that `theorem` has to refuse, and the control, go through every crate's contracts first, and in Quick
    through `flat`'s theorem."""
    if seconds := timed(kind, variant[0]): return seconds
    if kind == "o3-wrong": return 5 if (variant[-1] or "").endswith("theorem") else 2
    want = its.refused_by(variant)
    return 16 if want is None or want[1] == "theorem" else 3


def script_wrong(its, job):
    """The job's variants, where no run has shared them out."""
    kind, number = job.rsplit("-", 1)
    of = {variant[0]: variant for variant in its.WRONG}
    weights = {name: script_weight(its, kind, of[name]) for name in of}  # once each, as refused_by reads the sources
    return [of[n] for n in split(list(of), GROUPS[kind], weights.get)[int(number) - 1]]


def fresh(*words):
    """For the plan and the verdict: each job's list in a process of its own, as x86 changes prove.py's."""
    return subprocess.run([sys.executable, "-B", os.path.realpath(__file__), *words], check=True, capture_output=True, text=True).stdout


def expected(parts):
    """Each job with its steps. Only the control with a changed comment is in more than one."""
    return {job: fresh("steps", job).splitlines() for job in jobs(parts)}


# ---------------------------------------------------------------------------------------------------- running a job

class Result:
    """A job's result, written after each step, so that a job that is ended leaves what it had."""
    def __init__(self, job, at):
        self.at, self.lock = f"{os.path.abspath(at)}/{job}.json", threading.RLock()  # a ground job runs several steps at once
        self.has = {"job": job, "commit": os.environ["COMMIT"], "run": os.environ["RUN"], "finished": False, "steps": {}, "commands": [], "used": {}, "made": {}, "kept": {}, "reused": {}, "anew": {}}
        for tool in ("RATTLE", "ANTT", "ANTT_CORE"):
            if os.path.isfile(os.environ.get(tool, "")): self.has["used"][tool.lower()] = sum_of(os.environ[tool])
        self.write()

    def write(self):
        with self.lock:
            with open(self.at + ".new", "w") as f: json.dump(self.has, f, indent=1)
            os.replace(self.at + ".new", self.at)

    def step(self, name, result="accepted"):
        with self.lock: self.has["steps"][name] = result; self.write()

    def step_from(self, name, seconds):
        """One that wasn't run."""
        with self.lock: self.has["commands"].append([name + " (reused)", 0, round(seconds, 1), 0, 0]); self.write()

    def command(self, name, code, seconds, usage):
        peak = usage.ru_maxrss // (1024 if sys.platform == "linux" else 1 << 20)
        with self.lock: self.has["commands"].append([name, code, round(seconds, 1), round(usage.ru_utime + usage.ru_stime, 1), peak]); self.write()
        return peak


def inputs_of(lines):
    """What a step's key is made from, by name, with the start of each sum. They only tell what has changed: the key itself decides."""
    found = {}
    for line in lines:
        name, _, sum = line.rpartition(" ")
        if re.fullmatch("[0-9a-f]{64}", sum): name, sum = name.strip(), sum[:16]
        else: name, sum = line.strip(), ""
        name = re.sub(r"(\S+) \1$", r"\1", name)  # a file is often named as what it is given for
        while name in found: name += " again"
        found[name] = sum
    return found


def changed_in(old, new):
    """Which inputs differ. An entry from before they were noted can't tell."""
    if old is None: return "an input has changed, and the earlier run didn't record which inputs it had"
    said = [f"{n} has changed" for n in new if n in old and old[n] != new[n]] + [f"{n} is new" for n in new if n not in old] + [f"{n} is gone" for n in old if n not in new]
    return "; ".join(said) or "the order of its inputs has changed"


def counts(it):
    """Whether a step counts as proved from nothing: a run from nothing ran it, which takes no step from another. The run that pin.json
    names didn't note that itself, nor how it ran its steps."""
    its = pin.pin()
    return it.get("from_nothing") is True or (it["run"] == its["run"] and "from_nothing" not in it and its.get("seed_step") == STEP)


def may_take_from(said, own):
    """Whether what an earlier run's result has may be looked at for taking, `own` being this run's `rattle`: the very same compiler made
    it. Each step and row is then taken by its key, which has the compiler too (`Kept.placed`, `Rows.refuses`)."""
    return said["used"].get("rattle") == own


class Kept:
    """The key of each step that is accepted, and the sums of what it wrote, as rattle-store has them. With an earlier run's folder, a step
    with the same key is taken from there. A step that can't be given a key just runs.

    Besides the key an entry has where it comes from: the run and commit that ran the step, whether that run was from nothing, how the
    step was run (one_step.py's sum), and the sum of each file of this check that it read."""
    def __init__(self, result, earlier=None):
        spec = importlib.util.spec_from_file_location("rattle_store", REPO + "/rattle/tools/rattle-store/rattle-store.py")
        self.store = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.store)
        self.folder = tempfile.TemporaryDirectory()
        self.hashes, self.lock, self.result, self.earlier, self.old = self.store.Hashes(self.folder.name), threading.Lock(), result, earlier, {}
        self.all, self.damaged = {}, {}
        if earlier:
            with open(earlier + "/result.json") as f: said = json.load(f)
            if not may_take_from(said, result.has["used"]["rattle"]): raise SystemExit("the earlier run had another compiler")
            self.old = {name: {"run": said["run"], **it} for name, it in said["kept"].items()}
            self.all = self.old
            if TOGETHER: self.old = {name: it for name, it in self.old.items() if counts(it)}

    def key(self, words, cwd, started=None):
        """The key, what its messages depend on besides, and the outputs. None for a step that has no key."""
        with self.lock:
            os.chdir(cwd)  # a step names its sources from there, and all of a job's steps have the same
            try: key, lines, outputs = self.store.key_of(words[0], words[1:], self.hashes, started)
            except (self.store.Unknown, OSError, self.store.sqlite3.Error) as e: print(f"  no key: {e}", flush=True); return None
        return key, lines[-1], outputs, next(l for l in lines if l.startswith("started from ")), inputs_of(lines[:-1])

    def written(self, outputs):
        """Every file and folder of the step by its name. The prover's own cache too, as recheck.py reads the terms in it."""
        found = {os.path.basename(p): p for p in self.store.results(outputs).values()}
        for to in outputs.values():
            if os.path.exists(to + ".cache"): found[os.path.basename(to) + ".cache"] = to + ".cache"
        return found

    def take(self, name, found):
        """The run that the result is from, or nothing. After a fault nothing of it is left, as a step could trust what it finds."""
        try: return self.placed(name, found)
        except Exception as e:
            print(f"::warning::{name}: the earlier result couldn't be put in place, so the step runs: {e}", flush=True)
            for to in found[2].values():
                for n in self.old[name]["files"]: self.store.remove(f"{os.path.dirname(os.path.abspath(to))}/{n}")
            return None

    def placed(self, name, found):
        old = self.old.get(name)
        if not old or not found or old["key"] != found[0] or ((old["said"] or TOGETHER) and old["exact"] != found[1]): return None
        if old.get("step", STEP) != STEP: return None
        at = {os.path.dirname(os.path.abspath(to)) for to in found[2].values()}
        if len(at) != 1: return None
        with self.lock:
            for n, sum in old["files"].items():
                path = f"{self.earlier}/proved/{n}"
                if not os.path.exists(path) or self.hashes.any(path) != sum: self.damaged[name] = n; print(f"  {name}: {n} isn't what the earlier run made, so the step runs", flush=True); return None
            to, = at
            for n in old["files"]:
                self.store.remove(f"{to}/{n}"); self.store.clone(f"{self.earlier}/proved/{n}", f"{to}/{n}")
        self.note(name, old)
        return old["run"]

    def why(self, name, found):
        """Why a step runs, though there may be a result of an earlier run."""
        if not self.earlier: return "there is no earlier run to take from"
        if not found: return "it has no key"
        if not (old := self.all.get(name)): return "the earlier run has no result of it"
        if old["key"] != found[0]: return changed_in(old.get("inputs"), found[4])
        if name not in self.old: return "the earlier result doesn't count as proved from nothing"
        if old.get("step", STEP) != STEP: return "one_step.py, which runs a step, has changed"
        if name in self.damaged: return f"the earlier {self.damaged[name]} is missing or damaged"
        if old["exact"] != found[1]: return "a comment has changed in a proof"
        return "the earlier result couldn't be put in place"

    def keep(self, name, words, cwd, before, said):
        """Notes an accepted step for later runs. A fault here only means that they run it again."""
        try: self.noted(name, words, cwd, before, said)
        except Exception as e: print(f"::warning::{name} isn't kept for later runs: {e}", flush=True)

    def noted(self, name, words, cwd, before, said):
        if not before or self.key(words, cwd, before[3]) != before: return  # a file changed while it ran
        with self.lock: sums = {n: self.hashes.any(p) for n, p in self.written(before[2]).items()}
        # What it read of this check: files beside its own output. The others are the commit's, or are in the key alone.
        own = {os.path.dirname(os.path.abspath(to)) for to in before[2].values()}
        with self.lock: reads = {os.path.basename(p): self.hashes.any(p) for _, _, p in self.store.read(words[1:])[0] if p and os.path.dirname(os.path.abspath(p)) in own}
        self.note(name, {"run": self.result.has["run"], "commit": self.result.has["commit"], "from_nothing": FROM_NOTHING, "step": STEP,
                         "key": before[0], "exact": before[1], "said": bool(said), "files": sums, "reads": reads, "inputs": before[4]})

    def note(self, name, it):
        with self.result.lock: self.result.has["kept"][name] = it


# What rattle and AnTT say where memory ran out: Rust's own words for a refused allocation, and AnTT's two (antt-cli).
NO_MEMORY = r"memory allocation of \d+ bytes failed|antt: out of (room|memory)"


class OutOfMemory(Exception):
    """A step that memory ran out for. It isn't a refusal, which a wrong variant would count as a pass of the check."""


def out_of_memory(code, said):
    """Signal 9 is how Linux ends the largest process when the machine has no more."""
    return code == -9 or code != 0 and bool(re.search(NO_MEMORY, said))


def threads_of(words): return int(words[words.index("--threads") + 1]) if "--threads" in words else 1


def with_one_thread(words):
    at = words.index("--threads") + 1
    return [*words[:at], "1", *words[at + 1:]]


def measured(result, note=lambda crate, step, code: None, kept=None):
    """prove.py's `run`, which also notes and prints the time and the peak memory. `kept` is for steps that a later run may take.

    A step that memory ran out for is run once more with one thread, from nothing, as a theorem takes more memory with each. The number of
    threads is in no step's key (rattle-store's IGNORED), as the sources and the kernel's check are the same with any. If it runs out again,
    or had one thread, that is a fault of the job: OutOfMemory, never an answer that a script could read as a refusal."""
    def run(words, cwd):
        start = time.time()
        name = f"{words[words.index('--crate-name') + 1]} {words[1]}"
        before = kept and kept.key(words, cwd)
        if kept and (origin := kept.take(name, before)):
            with result.lock: result.has["reused"][name] = origin
            print(f"  {name}: from run {origin}", flush=True)
            result.step_from(name, time.time() - start); note(*name.split(), 0)
            return 0, ""
        if kept:
            with result.lock: result.has["anew"][name] = kept.why(name, before)
        def once(words, start):
            code, text, usage = one_step.run(words, cwd)
            peak = result.command(name, code, time.time() - start, usage)
            threads = f", with {threads_of(words)} threads" if "--threads" in words else ""
            print(f"  {name}: peak memory {peak} MB, {time.time() - start:.0f} s{threads}", flush=True)
            return code, text
        step, crate = words[1], words[words.index("--crate-name") + 1]
        code, text = once(words, start)
        if out_of_memory(code, text) and threads_of(words) > 1:
            print(f"::warning::{name}: out of memory with {threads_of(words)} threads (exit status {code}). It runs once more, with 1 thread.", flush=True)
            if "--output" in words:
                at = os.path.join(cwd, words[words.index("--output") + 1])
                for path in (at, at + ".cache"):
                    if os.path.isdir(path): shutil.rmtree(path)
                    elif os.path.lexists(path): os.remove(path)
            words = with_one_thread(words)
            code, text = once(words, time.time())
        if out_of_memory(code, text):
            note(crate, step, code)
            raise OutOfMemory(f"{name}: out of memory with {threads_of(words)} thread(s), exit status {code}. That is no verdict on the sources.\n{text[-3000:]}")
        if kept and one_step.accepted(code): kept.keep(name, words, cwd, before, text)
        note(crate, step, code)
        if code < 0: text += f"\nended by signal {-code}, which may mean too little memory"
        return code, text
    return run


def may_keep(job):
    """Jobs whose steps a later run may take. The wrong variants are taken row by row (`run_rows`), and `recheck` always reads
    all terms, and so do the verdicts."""
    if job in VERDICT_JOBS: return False
    return re.search(r"-(ground|theorems|all|shared|long|library)(-|$)|^x86-tests-", job) is not None


class Lines(io.TextIOBase):
    """Prints on, and gives each whole line to a function."""
    def __init__(self, to, see): self.to, self.see, self.rest = to, see, ""
    def write(self, text):
        self.to.write(text); self.to.flush()
        *lines, self.rest = (self.rest + text).split("\n")
        for line in lines: self.see(line)
        return len(text)
    def flush(self): self.to.flush()


# Threads of a large crate's theorem, on a machine with 4 cores and 16 GB; a large crate that isn't here gets 1. These are the ones that
# took over 10 minutes. Peak memory with 1 thread in run 52133686750, in MB: proof_terms 8757, simplify 8178, resolve 6626,
# statements 5452, elaborate 4915, types 4064, typeck 3944, descriptions 3045. Each step prints its peak, so set these by the next runs.
# A step that memory runs out for is run again with 1 (measured).
THEOREM_THREADS = {"proof_terms": 3, "simplify": 3, "resolve": 3, "statements": 4, "elaborate": 4, "types": 4, "typeck": 4, "descriptions": 4}


def is_big(prove, crate):
    """Whether upstream gives the crate's proof more memory than most. A theorem takes more with each thread, so these get the number in
    THEOREM_THREADS, or 1, except for ARM64: there the largest took 2.2 GB with one, of 16."""
    if not getattr(prove, "UNMEASURED", False): return False
    with open(f"{REPO}/rattle/{folder_of(prove.CRATES[crate][0])}/BUILD.bazel") as f: return bool(re.search(r"\n    (large = True|proof_megabytes = )", f.read()))


def given(Proof, prove):
    """A Proof whose interfaces and contracts come from the ground job of this run."""
    class Given(Proof):
        def have(self, crate, *ends):
            gone = [e for e in ends if not os.path.exists(f"{self.out}/{crate}.{e}")]
            if gone: raise prove.Surprise(f"the ground job left no {crate}.{gone[0]}")
        def interface(self, crate): self.have(crate, "interface", "codegen-interface")
        def contracts(self, crate): self.have(crate, "contracts"); return 0, ""
        def theorem(self, crate):
            threads = prove.THREADS
            if is_big(prove, crate): prove.THREADS = str(min(THEOREM_THREADS.get(crate, 1), int(threads)))
            try: super().theorem(crate)
            finally: prove.THREADS = threads
    return Given


def x86_all(prove, Proof, tree, crates, result, of="x86"):
    """The theorems of these crates. Unlike in the other jobs, one that is refused doesn't keep the rest from being tried.
    The contracts of crates that X86_TOPS don't reach aren't in the ground, so they are made here."""
    own, proof = Proof(tree, prove.OUT + "/proved"), given(Proof, prove)(tree, prove.OUT + "/proved")
    needed = [d for d in prove.CRATES if any(d == c or d in prove.below(c) for c in crates)]
    found = prove.parts.left_out(own, prove.CRATES, needed, prove.THEOREMS)
    if gone := prove.parts.told(found): raise prove.Surprise(gone)
    def note(crate, step, code):
        if step in ("theorem", "typing"): result.step(f"{of} {crate} {step}", "refused" if code else "accepted")
    prove.run = measured(result, note, result.keeps)
    memory = lambda c: int(attribute(rule_of(folder_of(prove.CRATES[c][0]), c), "proof_megabytes") or 0)
    refused = []
    for crate in sorted(crates, key=memory):  # the largest last, since one that takes all memory can end the job
        try:
            for d in [*prove.below(crate), crate]:
                if os.path.exists(f"{own.out}/{d}.contracts"): continue
                own.interface(d)
                code, said = own.contracts(d)
                if code: raise prove.Surprise(f"{d} contracts was refused:\n{said[:6000]}")
            proof.theorem(crate)
        except (prove.Surprise, OutOfMemory) as e:
            refused.append(crate)
            for s in ("theorem", "typing"):
                if f"{of} {crate} {s}" not in result.has["steps"]: result.step(f"{of} {crate} {s}", "not tried")
            print(f"REFUSED: {crate}: {e}", flush=True)
    if refused: raise prove.Surprise(f"refused, with the reasons in the log: {', '.join(refused)}")


def x86_long(prove, Proof, tree, crates, result):
    """A job `x86-long-N`: what `x86_all` needs of the ground, which is the logic and the interfaces and contracts below the crates, and
    then the theorems. The steps of the logic and the contracts are `x86-ground`'s, and aren't noted here."""
    if not crates: return
    own, threads = Proof(tree, prove.OUT + "/proved"), prove.THREADS
    own.logic()
    if prove.JOBS > 1: prove.THREADS = str(max(1, int(prove.THREADS) // 2))
    def contracts(crate):
        code, said = own.contracts(crate)
        if code: raise prove.Surprise(f"{crate} contracts was refused:\n{said[:6000]}")
    import layers
    below = list(dict.fromkeys(d for c in crates for d in [*prove.below(c), c]))
    layers.together([task for d in below for task in ((d + " interface", [e + " interface" for e in prove.below(d)], lambda d=d: own.interface(d)),
                                                       (d + " contracts", [d + " interface", *(e + " contracts" for e in prove.below(d))], lambda d=d: contracts(d)))], prove.JOBS)
    prove.THREADS = threads
    x86_all(prove, Proof, tree, crates, result)


def outcome(prove, crate, step, found):
    """`accepted`, or how many of the crate's modules that is about, as prove.py says it."""
    return prove.parts.verdict(crate, found) if step in ("contracts", "theorem", "typing") else "accepted"


def logic(prove, proof, side, result):
    """The logic, one layer after another with all threads. With JOBS over 1 the steps after it get half as many each."""
    own = proof.must
    def must(layer, step, *more):
        own(layer, step, *more)
        if step == "logic": result.step(f"{side} {layer} logic")
    proof.must = must
    proof.logic()
    if prove.JOBS > 1: prove.THREADS = str(max(1, int(prove.THREADS) // 2))


def ground(prove, Proof, tree, result):
    """Everything below the theorems: the logic, and each crate's interfaces and contracts, in prove.py's order."""
    if os.path.exists(prove.OUT + "/proved"): raise prove.Surprise("there are results here already")
    proof = Proof(tree, prove.OUT + "/proved")
    side = result.has["job"].split("-")[0]
    found = prove.parts.left_out(proof, prove.CRATES, list(prove.CRATES), prove.THEOREMS)
    if said := prove.parts.differs(found, prove.OUT, True): raise prove.Surprise(said)
    result.has["left_out"] = found
    result.step(f"{side} modules left out are the recorded ones")
    prove.parts.left_out = lambda *_: found  # `prove` asks again, below, when it has no THEOREMS
    def note(crate, step, code):
        if not code and step != "logic": result.step(f"{side} {crate} {step}", outcome(prove, crate, step, found))
    prove.run = measured(result, note, result.keeps)
    logic(prove, proof, side, result)
    crates, prove.THEOREMS = list(prove.THEOREMS), {}  # with none, `prove` stops at the contracts
    prove.prove(proof, crates)


def run_script(job, out, result):
    """performs/prove.py's or quick/prove.py's own steps: what is below the theorems, some theorems, or some of the wrong variants."""
    import layers
    part = job.split("-")[0]
    its = load_script(part, out)
    prove, tree = its.prove, its.OUT + "/tree"
    (its.lay_out_all if part == "quick" else prove.lay_out)(tree)
    if job.endswith("-ground") and os.path.exists(its.OUT + "/proved"): raise prove.Surprise("there are results here already")
    proof = prove.Proof(tree, its.OUT + "/proved")
    found = its.left_out(proof)
    def note(crate, step, code):
        if step != "logic": result.step(f"{part} {crate} {step}", "refused" if code else outcome(prove, crate, step, found))
    prove.run = measured(result, note, result.keeps)
    def must(crate, step):
        if said := its.check(proof, crate, step): raise prove.Surprise(f"{crate} {step} was refused:\n{said[:6000]}")
    if job.endswith("-ground"):
        result.has["left_out"] = found
        result.step(f"{part} modules left out are the recorded ones")
        logic(prove, proof, part, result)
        layers.together([(c, prove.below(c), lambda c=c: must(c, "contracts")) for c in its.crates_needed()], prove.JOBS)
    elif "-theorems" in job:
        for crate in script_theorems(its, job): must(crate, "theorem")
    else: return run_rows(Rows(job.rsplit("-", 1)[0], prove, its), job, result)


def snapshot(tree):
    """Each link of the tree with what it points to, and each file with what is in it."""
    found = {}
    for at, folders, files in os.walk(tree):
        for n in folders + files:
            path = os.path.join(at, n)
            if os.path.islink(path): found[path] = ("link", os.readlink(path))
            elif n in files:
                with open(path, "rb") as f: found[path] = ("file", f.read())
            else: found[path] = ("folder", None)
    return found


def put_back(tree, before):
    """prove.py's functions change the tree, and most don't put it back if they stop. The next row must see none of that."""
    now = snapshot(tree)
    for path in sorted(set(now) | set(before), key=len):  # a folder before what is in it
        kind, it = before.get(path, (None, None))
        if now.get(path) == (kind, it) and os.path.lexists(path): continue
        if os.path.isdir(path) and not os.path.islink(path): shutil.rmtree(path)
        elif os.path.lexists(path): os.remove(path)
        if kind == "link": os.symlink(it, path)
        elif kind == "folder": os.makedirs(path, exist_ok=True)
        elif kind == "file":
            with open(path, "wb") as f: f.write(it)


# Rows that prove.py builds together, so that nothing says which of them a failure is about.
TOGETHER_BUILT = ("WRONG_CODE",)


def row_name(listed, row):
    """A row of one of prove.py's lists, by the name that its function prints."""
    return f"a wrong step in {row[1]}" if listed == "WRONG_STEPS" else row[1] if listed == "WRONG_THREADS" else row[0]


def one_by_one(prove, what, call, lists, done, bad, back):
    """Runs one of prove.py's functions for wrong variants. It stops at its first bad row, so then it runs again for the rows after that
    one, until none are left. Each bad row is added to `bad`. `lists` are those of prove.py's that the function reads, in the order in
    which it tries their rows, and `done` has the names that it has printed. `back` puts the tree back."""
    while True:
        try: return call()
        except prove.Surprise as e:
            said = str(e)
            print(f"FAILED: {said}", flush=True)
            back()
        left = [(listed, row_name(listed, row)) for listed in lists for row in getattr(prove, listed) if row_name(listed, row) not in done]
        named = [it for it in left if said.startswith(it[1].removeprefix("a wrong step in ") + ":")]
        # The rows are tried in turn, so the first that has printed nothing is the bad one, unless the message names another.
        first = (named or left or [(None, what)])[0]
        unknown = first[0] in TOGETHER_BUILT or said.startswith("the control") or first[0] == "WRONG_STEPS" and not named
        if not left or unknown:  # nothing says which row it is, or one more run would end the same way
            bad.append(f"{what}: all of {', '.join(name for _, name in left)}" if left else what)
            return None
        bad.append(first[1])
        for listed in lists:
            setattr(prove, listed, [row for row in getattr(prove, listed) if row_name(listed, row) not in done and (listed, row_name(listed, row)) != first])
        if not any(getattr(prove, listed) for listed in lists): return None


# ---------------------------------------------------------------------------------------------------- the rows

# The lists of wrong variants, whose rows a later run may take, and the ground job of each, which shares them out.
ROWS = {"arm64-wrong": "arm64-ground", "darwin-wrong": "arm64-ground", "o3-wrong": "o3-ground", "quick-wrong": "quick-ground"}
# The rows' tables in the scripts, which aren't a part of the code that a row's key has. A row's own value is.
TABLES = r"WRONG(_[A-Z]+)*|wrong|controls|premises"
# The same in variants.py, from which prove.py makes rows of WRONG_THEOREMS, each of which has its value in its key.
VARIANTS = r"REFUSED|CONTROLS|ORDER_ONLY|END_REFUSED|END_CONTROLS"
# Where the rows of a list are run. These functions and all that they reach here are in each row's key.
# Where the reach that a row's key has of this file starts: what runs and judges a row, what makes the copy that it runs in
# (`run_in_copy`) and what puts in place what its job starts from (`unpack`).
RUNNERS = ("run_rows", "arm64_rows", "script_rows", "darwin_run_rows", "run_in_copy", "unpack")
# What no row's key has: it decides which job runs which row, or fetches what a key then has to match. So a new cut of the jobs
# runs no row again.
CUT = (r"GROUPS|SECONDS|LAST_STEP|LONG|TIMES_AT|CUT|group|split|jobs|times|timed|guess|size_of|weight_of|darwin_weight|script_weight"
       r"|script_wrong|earlier|earlier_rows|earlier_library|result_names|CRATE_JOBS")
KEY_DIFFERS = "the row, a file that it rests on, the checker or the code that judges it has changed"
COMMENT = "word only a comment"  # wrong_words' own control, which it runs before any of its rows


def foreign(kind):
    """The start of the paths that only the scripts of another list load, or None: quick/'s script and its tables. A job of this
    list runs without them, and its rows' keys don't have them."""
    return None if kind == "quick-wrong" else os.path.relpath(f"{ARM64}/quick", REPO) + "/"


class Rows:
    """One list of wrong variants: each row's name, its value, the steps that it gives, and its key."""
    def __init__(self, kind, prove, its=None):
        self.kind, self.prove, self.its, self.part = kind, prove, its, kind.split("-")[0]
        self.tree = prove.OUT + "/tree" if prove else None
        self.of = {v[0]: v for v in its.WRONG} if its else {}
        self.owned = self.written = None
        self.moved, self.coded = {}, None

    def names(self):
        if self.kind == "darwin-wrong": return darwin_names()
        if self.its: return list(self.of)
        words = [("word", n) for n, *_ in self.prove.WRONG_WORDS]
        return [COMMENT] * bool(words) + [f"{k} {n}" for k, n in changes(self.prove)]

    def steps(self, row):
        if self.kind == "darwin-wrong": return [darwin_step(row)]
        if self.its: return [variant_name(self.part, self.of[row], getattr(self.its, "UNORDERED", ()))]
        if row == COMMENT: return ["arm64 control accepted: only a comment"]
        kind, name = row.split(" ", 1)
        if kind == "several": return several(self.prove, name)
        if kind in LISTS: return [listed_step(self.prove, kind, name)]
        first = [said_accepted(self.prove, name) if name in controls_of(self.prove) else f"arm64 wrong one refused: {SINGLE.get(name, name)}"]
        return first + [f"arm64 control accepted: {SINGLE['first_value']}"] * (row == "single first_value")

    def guess(self, row):
        """Seconds, until a run has measured the row."""
        if self.kind == "darwin-wrong": return darwin_weight(row)
        if self.its: return script_weight(self.its, self.kind, self.of[row])
        return weight_of(self.prove, ("word", row) if row == COMMENT else tuple(row.split(" ", 1)))

    def value(self, row):
        if self.kind == "darwin-wrong":
            its = darwin_rows()
            return [its["alarms"], its["rings"]] if row == "alarms" else [its["controls"].get(row) or its["wrong"][row], row in its["premises"], row in its["controls"]]
        if self.its:
            variant = self.of[row]
            return [variant, variant in getattr(self.its, "UNORDERED", ()), self.its.refused_by(variant) if self.part == "quick" else None]
        if row == COMMENT: return row
        kind, name = row.split(" ", 1)
        if kind == "single": return name
        if kind == "several": return [getattr(self.prove, l) for l in SEVERAL[name][1] if hasattr(self.prove, l)]
        if kind in LISTS: return [it for it in getattr(self.prove, LISTS[kind][1]) if it[0] == name]
        listed = {"word": "WRONG_WORDS", "theorem": "WRONG_THEOREMS", "system": "WRONG_SYSTEM", "threads": "WRONG_THREADS"}[kind]
        return [it for it in getattr(self.prove, listed) if it[1 if kind == "threads" else 0] == name]

    def declared(self, row):
        """The crates that a row reads, if no command of it names them. All other files are in every row's key."""
        if self.kind == "darwin-wrong": return self.closure("arm64_darwin")
        if row.startswith("threads "): return [["repo", "rattle"]]  # no crate, so only those of all rows
        # order/'s own script has AnTT read its crate's files, with no command of the compiler that would name the crate.
        if row.startswith("order "): return [["tree", "rattle/" + self.prove.CRATES["arm64_order"][0]]]
        return []

    def closure(self, crate):
        return [["tree", "rattle/" + self.prove.CRATES[c][0]] for c in [*self.prove.below(crate), crate]]

    def scripts(self):
        its = [f"{ARM64}/prove.py"] + [f"{ARM64}/{SCRIPTS[p][0]}" for p in {"o3": ["o3"], "quick": ["o3", "quick"]}.get(self.part, [])]
        return its + [DARWIN] * (self.part == "darwin")

    def code(self):
        """The code that runs a row of this list and judges it. A job's scripts don't change while it runs, so it's read once."""
        if self.coded: return self.coded
        arm64 = [f"{ARM64}/{n}" for n in ("refused.py", "parts.py", "layers.py")]
        scripts = self.scripts()
        variants = f"{ARM64}/variants.py"
        self.coded = [rows.code(os.path.abspath(__file__), None, RUNNERS, CUT), *(rows.file_sum(f) for f in arm64),
                *(rows.code(f, TABLES) for f in scripts), rows.file_sum(rows.__file__), STEP, rows.file_sum(REPO + "/rattle/tools/rattle-store/rattle-store.py"),
                *(rows.data_module(it, VARIANTS, tuple(scripts)) for it in [variants] if os.path.isfile(it))]
        return self.coded

    def owners(self):
        """Each keyed file of the repository with the crate folder that it belongs to, or None. A crate is one that the scripts
        list, or any folder that holds a crate's root."""
        if self.owned is None:
            over = f"rattle/{self.prove.A}over/"
            # a file of over/ belongs to the crate that it takes the place of
            placed = {p: "rattle/" + p.removeprefix(over) if p.startswith(over) else p for p in rows.listing(REPO)}
            crates = {"rattle/" + v[0] for v in self.prove.CRATES.values()} | rows.crate_folders(placed.values())
            shared = ["rattle/" + f.removesuffix("/src") for _, f in self.prove.libraries()[0]]
            self.owned = {p: rows.owner(at, crates, (), shared) for p, at in placed.items()}
        return self.owned

    def read(self, folders):
        """The files of the repository that are in the key of a row whose commands name these folders: all but those of other
        crates, those of other lists' scripts, and the scripts whose text is in `code`, without the rows' tables."""
        covered = {os.path.relpath(f, REPO) for f in (os.path.abspath(__file__), *self.scripts(), f"{ARM64}/variants.py")}
        covered.add(os.path.relpath(pin.HERE + "/pin.json", REPO))  # which earlier results count, and no command reads it
        named, owners, other = {path for _, path in folders}, self.owners(), foreign(self.kind)
        return [(p, what) for p, what in sorted(rows.listing(REPO).items())
                if p not in covered and not (other and p.startswith(other)) and (owners[p] is None or owners[p] in named)]

    def made(self):
        """The files of the tree that lay_out writes, instead of linking them: what they are made from may belong to a crate that
        is out of a row's key. Asked first before any row has changed the tree."""
        if self.written is None:
            tops = ["rattle/build", f"rattle/{self.prove.B}abi/tables/listings"]
            found = [os.path.join(at, n) for top in tops for at, _, names in os.walk(f"{self.tree}/{top}") for n in names]
            self.written = sorted((os.path.relpath(p, self.tree), rows.file_sum(p)) for p in found if not os.path.islink(p))
        return self.written

    def inputs(self, row, folders):
        """What a key is made of: the checker, the code, the row's value, the written files, and the files of the repository."""
        tools = [rows.file_sum(os.environ[t]) for t in ("RATTLE", "ANTT", "ANTT_CORE") if os.path.isfile(os.environ.get(t, ""))]
        return tools, self.code(), self.value(row), self.made(), self.read(folders)

    @staticmethod
    def listed(files): return rows.text_sum("".join(f"{path}\0{what}\n" for path, what in files))

    def key(self, row, folders):
        tools, code, value, made, files = self.inputs(row, folders)
        return rows.key([self.kind, row, tools, code, value, made, self.listed(files)])

    def parts(self, row, folders):
        """A short sum of each part of the key, and of the files of each folder, so that a later run can say which of them
        stopped the row. Nothing is taken or refused by these."""
        tools, code, value, made, files = self.inputs(row, folders)
        owners, by = self.owners(), {}
        for it in files: by.setdefault(owners[it[0]], []).append(it)
        return {"checker": rows.part(tools), "code": rows.part(code), "row": rows.part([row, value]), "made": rows.part(made),
                "runner": rows.part([rows.VERSION, rows.image(), rows.environment()]), "other files": rows.part(self.listed(by.get(None, []))),
                "folders": [rows.part(self.listed(by.get(path, []))) for _, path in folders]}

    def stopped(self, row, entry):
        """The parts of the key that differ from the stored entry's: names of parts, and folders."""
        try:
            now, then = self.parts(row, entry["folders"]), entry["parts"]
            found = [n for n in now if n != "folders" and now[n] != then[n]]
            return found + [path for (_, path), a, b in zip(entry["folders"], now["folders"], then["folders"]) if a != b]
        except Exception: return []

    def unneeded(self, crate):
        """The files that a command about this crate is run without, or about none."""
        needed = {path for _, path in self.closure(crate)} if crate in self.prove.CRATES else set()
        return [p for p, of in self.owners().items() if of is not None and of not in needed]

    def away(self, crate):
        """What is moved aside for such a command: `unneeded`, as whole folders where nothing else is in them."""
        if crate not in self.moved: self.moved[crate] = rows.tops(self.unneeded(crate), self.owners())
        return self.moved[crate]

    def refuses(self, row, entry):
        """Why an earlier result of the row isn't taken, or None."""
        if FROM_NOTHING: return "a run from nothing takes nothing"
        if not entry: return "there is no earlier result of it"
        try:
            if not rows.usable(entry) or set(entry["steps"]) != set(self.steps(row)): return "the earlier result is too old, not whole, or of another version"
            if TOGETHER and not counts(entry): return "the earlier result doesn't count as proved from nothing"
            if entry["key"] != self.key(row, entry["folders"]): return KEY_DIFFERS
        except Exception as e: return f"the earlier result can't be read: {type(e).__name__}: {e}"
        return None


class Recorder:
    """Notes, for each row, the commands that the scripts run for it and what they say: which crates they read, whether each
    changed file's crate was among them, the lines that are printed and the refusals that are kept."""
    def __init__(self, its, tree):
        self.its, self.tree, self.before, self.found = its, tree, snapshot(tree), {}
        self.aside, self.lock = rows.is_copy(REPO), threading.Lock()
        self.reset()

    def reset(self):
        self.folders, self.edited, self.lines, self.texts, self.start = set(), {}, [], [], time.time()

    def clean(self): return snapshot(self.tree) == self.before

    def wrap(self, run):
        def recorded(words, cwd):
            crate = None
            try: crate = words[words.index("--crate-name") + 1]; self.command(words[1], crate)
            except Exception as e: self.edited["?"] = False; print(f"  not noted, so the row isn't stored: {e}", flush=True)
            if not self.aside or crate is None: return run(words, cwd)
            with self.lock, rows.hidden(REPO, self.its.away(crate)): return run(words, cwd)
        return recorded

    def command(self, step, crate):
        prove = self.its.prove
        self.folders |= {tuple(f) for f in self.its.closure(crate)}
        for path in not_links(self.tree):  # a changed file takes a link's place, so no link is read
            it = self.before.get(path)
            if it and it[0] == "file":
                with open(path, "rb") as f:
                    if f.read() == it[1]: continue
            at = os.path.relpath(path, self.tree + "/rattle")
            owner = max((c for c in prove.CRATES if at.startswith(prove.CRATES[c][0] + "/")), key=lambda c: len(prove.CRATES[c][0]), default=None)
            in_logic = step == "logic" and any(at.startswith(f + "/") for _, f in prove.LOGIC + prove.X86_LOGIC)
            self.edited[path] = self.edited.get(path, False) or owner == crate or in_logic
            if owner: self.folders.add(("tree", "rattle/" + prove.CRATES[owner][0]))

    def done(self, row):
        self.found[row] = {"folders": self.folders, "unread": [p for p, read in self.edited.items() if not read], "lines": self.lines,
                           "texts": self.texts, "seconds": round(time.time() - self.start, 1)}
        self.reset()


def not_links(folder):
    """The files below it that aren't links. A link to a folder isn't followed."""
    with os.scandir(folder) as its:
        for it in its:
            if it.is_symlink(): continue
            if it.is_dir(): yield from not_links(it.path)
            else: yield it.path


def rows_file(kind, out): return f"{out}/proved/rows-{kind}.json"


def share(job, prove, result):
    """At the end of a ground job: which job of each list runs which row, so that they end together. A row that will likely
    be taken weighs next to nothing, and any other what it took last time. The jobs check each row's key themselves, so this
    only decides who does what, and which of the rows that could be taken run all the same."""
    for kind, ground in ROWS.items():
        if ground != job: continue
        try:
            its = load_script(kind.split("-")[0], prove.OUT) if kind.split("-")[0] in SCRIPTS else None
            of = Rows(kind, its.prove if its else prove, its)
            earlier = {}
            if at := os.environ.get("EARLIER_ROWS"):
                with open(at) as f: earlier = json.load(f).get(kind, {})
            entries, times, names = earlier.get("entries", {}), earlier.get("times", {}), of.names()
            could = [n for n in names if of.refuses(n, entries.get(n)) is None]
            sample = rows.sample(f"{os.environ['RUN']} {kind}", could)
            skipped = set(could) - set(sample)
            groups = split([n for n in names if n != COMMENT], GROUPS[kind], lambda n: 1 if n in skipped else times.get(n) or of.guess(n))
            for group_ in groups:  # wrong_words runs its control wherever it runs rows
                if COMMENT in names and any(n.startswith("word ") for n in group_): group_.insert(0, COMMENT)
            with open(rows_file(kind, prove.OUT), "w") as f: json.dump({"assign": groups, "sample": sample, "entries": {n: entries[n] for n in names if n in entries}}, f)
            print(f"{kind}: {len(names)} rows, of which {len(could)} can be taken and {len(sample)} of those run all the same")
        except Exception as e: print(f"::warning::{kind}: the rows couldn't be shared out, so all of them run: {type(e).__name__}: {e}", flush=True)


def shared_out(of, job, out):
    """The job's rows, the earlier results of those that could be taken, and those of them that run all the same."""
    kind, number = job.rsplit("-", 1)
    try:
        with open(rows_file(kind, out)) as f: its = json.load(f)
        mine = its["assign"][int(number) - 1]
        every = [n for group_ in its["assign"] for n in group_ if n != COMMENT]
        if sorted(every) != sorted(n for n in of.names() if n != COMMENT) or set(mine) - set(of.names()): raise ValueError("the rows are others")
        return mine, its["entries"], [n for n in its["sample"] if n in mine]
    except (OSError, ValueError, KeyError, IndexError) as e:
        if os.path.exists(rows_file(kind, out)): print(f"::warning::{job}: the shares can't be read, so the job has its usual rows: {e}", flush=True)
        if of.its: mine = [v[0] for v in script_wrong(of.its, job)]
        elif kind == "darwin-wrong": mine = group(None, job)
        else:
            mine = [f"{k} {n}" for k, n in group(of.prove, job)]
            if any(n.startswith("word ") for n in mine): mine.insert(0, COMMENT)
        return mine, {}, []


def run_rows(of, job, result):
    """Takes each of the job's rows whose earlier result still stands, runs the others, and notes what a later run may take."""
    mine, entries, sample = shared_out(of, job, of.prove.OUT)
    said = result.has["rows"] = {"kind": of.kind, "taken": {}, "ran": {}, "kept": {}, "checked": {}, "seconds": {}, "sample": sample, "stale": [], "stopped": {}}
    todo = []
    for name in mine:
        entry = entries.get(name)
        why = of.refuses(name, entry) or name in sample and "it could be taken, and runs as the check on that"
        if why:
            said["ran"][name] = why; todo.append(name)
            if why == KEY_DIFFERS: said["stopped"][name] = {"commit": entry.get("commit"), "parts": of.stopped(name, entry)}
            continue
        said["taken"][name] = {"run": entry["run"], "date": entry["date"]}
        said["kept"][name] = entry
        print(f"  {name}: from run {entry['run']}", flush=True)
        for step, got in entry["steps"].items(): result.step(step, got)
    result.write()
    planned = list(dict.fromkeys(s for n in mine for s in of.steps(n)))
    if not todo: return planned
    import refused
    if rows.is_copy(REPO): of.owners(); of.made()  # before the first row, so that nothing that a row writes is among them
    recorder, keep = Recorder(of, of.tree), refused.keep
    def kept(folder, name, text): recorder.texts.append(text or ""); keep(folder, name, text)
    refused.keep = kept
    fault, steps = None, {name: of.steps(name) for name in todo}  # asked now: `one_by_one` takes bad rows out of prove.py's lists
    try: {"arm64-wrong": arm64_rows, "darwin-wrong": darwin_run_rows}.get(of.kind, script_rows)(of, todo, result, recorder)
    except of.prove.Surprise as e: fault = e
    finally: refused.keep = keep
    clean = recorder.clean()
    if not clean: print("::warning::a row left the tree changed, so none of this job's rows is stored", flush=True)
    for name, it in recorder.found.items():
        if name not in todo: continue
        said["seconds"][name] = it["seconds"]
        got = {step: result.has["steps"].get(step, "not tried") for step in steps[name]}
        new = None
        try:
            folders = sorted(map(list, it["folders"] | {tuple(f) for f in of.declared(name)}))
            judged = rows.judgement(it["lines"], it["texts"], ((of.prove.OUT, "OUT"), (REPO, "REPO")))
            new = {"version": rows.VERSION, "run": result.has["run"], "commit": result.has["commit"], "from_nothing": FROM_NOTHING, "step": STEP,
                   "date": round(time.time()), "folders": folders, "steps": got, "judged": judged, "seconds": it["seconds"]}
        except Exception as e: print(f"::warning::{name} isn't stored for later runs: {e}", flush=True)
        if name in sample:
            said["checked"][name] = "same" if new and rows.same(entries[name], new) else "differs"
            if said["checked"][name] == "differs":
                said["stale"].append(name)
                print(f"STALE: {name}: run {entries[name]['run']} stored {entries[name]['steps']} {entries[name]['judged']}, and now it is {got} {new and new['judged']}", flush=True)
                continue
        if not new or not clean or not recorder.aside or not all(v.startswith("accepted") for v in got.values()): continue
        if it["unread"]: print(f"  {name}: no command read the crate of {', '.join(os.path.relpath(p, of.tree) for p in it['unread'])}, so the row isn't stored", flush=True); continue
        if not it["folders"] and not of.declared(name): print(f"  {name}: nothing says what it reads, so the row isn't stored", flush=True); continue
        try: said["kept"][name] = new | {"key": of.key(name, folders), "parts": of.parts(name, folders)}
        except Exception as e: print(f"::warning::{name} isn't stored for later runs: {e}", flush=True)
    result.write()
    if said["stale"]: raise of.prove.Surprise(f"an earlier run's stored result no longer holds, though its key is the same: {'; '.join(said['stale'])}" + (f"\n{fault}" if fault else ""))
    if fault: raise fault
    return planned


def script_rows(of, todo, result, recorder):
    """O3's and Quick's, one at a time."""
    its, prove, tree = of.its, of.prove, of.tree
    proof = prove.Proof(tree, its.OUT + "/proved")
    run, prove.run, failed = prove.run, recorder.wrap(measured(result)), []
    try:
        for name in todo:
            if not recorder.clean(): put_back(tree, recorder.before)
            recorder.reset()
            step, = of.steps(name)
            try:
                with contextlib.redirect_stdout(Lines(sys.stdout, recorder.lines.append)): its.one_wrong(tree, proof, of.of[name])
            except prove.Surprise as e: failed.append(name); result.step(step, "shows nothing"); print(f"FAILED: {e}", flush=True)
            else: result.step(step)
            recorder.done(name)
    finally: prove.run = run
    if failed: raise prove.Surprise(f"wrong variants that show nothing, with the reasons in the log: {'; '.join(failed)}")


def arm64_rows(of, todo, result, recorder):
    """prove.py's functions, with their lists cut down to the rows that run."""
    wrong(of.prove, of.tree, todo, result, recorder)


def wrong(prove, tree, todo, result, recorder):
    unseen, done, bad = of_order(prove), set(), []
    its = [tuple(n.split(" ", 1)) for n in todo if n != COMMENT]
    def see(line):
        recorder.lines.append(line)
        if m := re.fullmatch(r"accepted: control, (.*)", line):
            if m[1] == "only a comment" and about == "":
                if COMMENT in todo: result.step("arm64 control accepted: only a comment"); recorder.done(COMMENT)
                else: recorder.reset()
                return
            done.add(m[1]); result.step(said_accepted(prove, m[1]) if m[1] in unseen else f"arm64 control accepted: {about}{m[1]}")
        elif m := re.fullmatch(r"refused in [^:]*: (.*)", line): done.add(m[1]); result.step(f"arm64 wrong one refused: {about}{m[1]}")
        else: return
        if row: recorder.done(f"{row if isinstance(row, str) else row[m[1]]} {m[1]}")
    about = row = ""
    prove.run = recorder.wrap(measured(result))
    proof = prove.Proof(tree, prove.OUT + "/proved")
    of = lambda kind: {n for k, n in its if k == kind}
    prove.WRONG_WORDS = [w for w in prove.WRONG_WORDS if w[0] in of("word")]
    prove.WRONG_THEOREMS = [w for w in prove.WRONG_THEOREMS if w[0] in of("theorem")]
    system = [w for w in getattr(prove, "WRONG_SYSTEM", ()) if w[0] in of("system")]
    threads = [w for w in getattr(prove, "WRONG_THREADS", ()) if w[1] in of("threads")]
    before = snapshot(tree)
    def back(): put_back(tree, before); recorder.reset()
    def tried(what, call, *lists): recorder.reset(); one_by_one(prove, what, call, lists, done, bad, back)
    with contextlib.redirect_stdout(Lines(sys.stdout, see)):
        row = "word"
        if prove.WRONG_WORDS or COMMENT in todo: tried("wrong_words", lambda: prove.wrong_words(tree, proof), "WRONG_WORDS")
        row = "theorem"
        if prove.WRONG_THEOREMS: tried("wrong_theorems", lambda: prove.wrong_theorems(tree, proof), "WRONG_THEOREMS")
        row = "system"
        if system: prove.WRONG_SYSTEM = system; tried("wrong_system", lambda: prove.wrong_system(tree, proof), "WRONG_SYSTEM")
        row = "threads"
        if threads: prove.WRONG_THREADS = threads; tried("wrong_threads", lambda: prove.wrong_threads(), "WRONG_THREADS")
        for function in SEVERAL:
            listed = {kind: its_list for kind, (of_function, its_list) in LISTS.items() if of_function == function}
            row = {name: kind for kind in listed for name in of(kind)}
            if not row: continue
            about = SEVERAL[function][0] + ", "
            for kind, its_list in listed.items(): setattr(prove, its_list, [it for it in getattr(prove, its_list) if it[0] in of(kind)])
            tried(function, lambda: getattr(prove, function)(tree, proof), *listed.values())
        row = ""
        about = " "  # not wrong_words' any more, so a control with that name is a row's
        for name in SINGLE:
            if name in of("single"): about = ""; tried(SINGLE[name], lambda: getattr(prove, name)(tree, proof)); recorder.done(f"single {name}")
        for name in of("several"):
            about = SEVERAL[name][0] + ", "
            tried(name, lambda: getattr(prove, name)(tree, proof), *(l for l in SEVERAL[name][1] if hasattr(prove, l)))
            recorder.done(f"several {name}")
    if bad: raise prove.Surprise(f"wrong variants that failed or show nothing, with the reasons in the log: {'; '.join(bad)}")


def darwin_run_rows(of, todo, result, recorder):
    """Runs darwin/tests/wrong.py, as it is, for the rows."""
    prove = of.prove
    proof = prove.Proof(of.tree, prove.OUT + "/proved")
    run, prove.run = prove.run, measured(result)
    proof.logic()
    prove.run = recorder.wrap(prove.run)
    good, alarm = {}, []
    def see(line):
        for name in todo:
            if line.startswith((f"ok  {name}: ", f"BAD {name}: ")):
                good[name] = line.startswith("ok ")
                recorder.lines.append(line)
                with contextlib.suppress(OSError):
                    with open(f"{prove.OUT}/said/{name.replace('/', '-')}.txt") as f: recorder.texts.append(f.read())
                recorder.done(name)
                return
        recorder.lines.append(line)
        if re.fullmatch(r"\d+ errors", line) or line.startswith(("ALARM: ", "BROKEN: ")): alarm.append(line)
        if "alarms" in todo and line.startswith(("passed: ", "FAILED: ")):
            good["alarms"] = not alarm
            recorder.lines = [l for l in recorder.lines if not l.startswith(("passed: ", "FAILED: "))]  # its counts are of the job's rows
            with contextlib.suppress(OSError):
                with open(f"{prove.OUT}/refusals/alarms.txt") as f: recorder.texts.append(f.read())
            recorder.done("alarms")
    old, sys.argv = sys.argv, [DARWIN, prove.OUT, *todo]
    recorder.reset()
    try:
        with contextlib.redirect_stdout(Lines(sys.stdout, see)):
            with open(DARWIN) as f: script = compile(f.read(), DARWIN, "exec")
            exec(script, {"__file__": DARWIN, "__name__": "__main__"})
    except SystemExit as e:
        if isinstance(e.code, str): raise prove.Surprise(f"wrong.py: {e.code}")
    finally: sys.argv, prove.run = old, run
    for name in todo: result.step(darwin_step(name), "accepted" if good.get(name) else "shows nothing" if name in good else "not tried")
    if bad := [n for n in todo if not good.get(n)]: raise prove.Surprise(f"wrong variants that failed or show nothing, with the reasons in the log: {'; '.join(bad)}")


def result_names(repo, pattern):
    """The jobs that any recent run has left a result of, whose names match. A run of another cut has other jobs than this one.
    The list of artifacts is the newest first; its first ten pages are some ten runs."""
    import tools
    found = set()
    try:
        for page in range(1, 11):
            its = json.loads(tools.gh("api", f"repos/{repo}/actions/artifacts?per_page=100&page={page}"))["artifacts"]
            found |= {m[1] for it in its if not it["expired"] and (m := re.fullmatch(f"result-({pattern})", it["name"]))}
            if len(its) < 100: break
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as e: print(f"  the artifacts can't be listed: {e}")
    return found


def earlier_rows(kind, folder):
    """What earlier runs with this very compiler stored of a list's rows, and what each row took. Rows move between the jobs, so
    all of their results are read. A row that a later run found stale isn't taken."""
    import tools
    entries, times, stale, unread = {}, {}, {}, {}
    def read(run, name):
        """A result of the job `name` of an earlier run, or None. Its times and what it found stale are noted."""
        try:
            if TOGETHER and run != pin.pin()["run"] and not on_main(run, repo): return None
            shutil.rmtree(folder, ignore_errors=True)
            tools.download(run, f"result-{name}", folder + "/said", repo)
            with open(f"{folder}/said/{name}.json") as f: said = json.load(f)
            if (said["job"], said["run"]) != (name, run): return None
            its = said.get("rows", {})
            for row, seconds in its.get("seconds", {}).items():
                if int(run) >= times.get(row, (0, 0))[0]: times[row] = (int(run), seconds)
            for row in its.get("stale", []): stale[row] = max(int(run), stale.get(row, 0))
            return said
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as e:
            print(f"  run {run} has no result to read any more: {e}")
    try:
        repo, own = os.environ["GITHUB_REPOSITORY"], sum_of(os.environ["RATTLE"])
        own_names = [f"{kind}-{i + 1}" for i in range(GROUPS[kind])]
        for name in [*own_names, *sorted(result_names(repo, rf"{kind}-\d+") - set(own_names))]:
            first = [pin.pin()["run"]] if TOGETHER else []
            own_run = [pin.pin()["daily"]["run"]] if DAILY else []  # the run that a daily checker is from, as in `earlier`
            runs = [run for run in dict.fromkeys([*first, *tools.runs_with(f"result-{name}", repo), *own_run]) if run != os.environ["RUN"]]
            for at, run in enumerate(runs):
                try:
                    # What a run found stale counts above whatever its tests say, as that only makes rows run.
                    if not (said := read(run, name)) or not may_take_from(said, own) or not said.get("finished") or not tested(run, repo): continue
                    for row, entry in said.get("rows", {}).get("kept", {}).items():
                        if int(run) >= entries.get(row, (0, None))[0]: entries[row] = (int(run), entry)
                    unread[name] = runs[at + 1:]
                    break
                except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as e:
                    print(f"  run {run} has no result to read any more: {e}")
        # A job's newest good run may be newer than the one that another job's entry is from, and a run between the two may have
        # found that row stale: rows move between the jobs. So what is newer than the oldest entry is read for that too.
        oldest = min((run for run, _ in entries.values()), default=0)
        for name, runs in unread.items():
            for run in runs:
                if int(run) > oldest: read(run, name)
    except (Exception, SystemExit) as e: print(f"::warning::{kind}: earlier runs couldn't be read, so rows run: {e}")
    shutil.rmtree(folder, ignore_errors=True)
    entries = {row: entry for row, (run, entry) in entries.items() if run > stale.get(row, 0)}
    print(f"{kind}: earlier runs have {len(entries)} rows by the same compiler")
    return {"entries": entries, "times": {row: seconds for row, (_, seconds) in times.items()}}


def pooled(want, by_job):
    """The rows are shared out in the run, so a list's steps have to be somewhere among its jobs, and each in one. Only the
    control with a changed comment may be in several."""
    found = []
    for kind in ROWS:
        jobs_of = [j for j in want if kind_of(j) == kind]
        if not jobs_of: continue
        steps, seen = dict.fromkeys(s for j in jobs_of for s in want[j]), {}
        for job in jobs_of:
            for step, got in by_job.get(job, {"steps": {}})["steps"].items():
                if step not in steps: found.append(f"{step} ({job}): a step that isn't in the list")
                elif step in seen and not step.endswith("only a comment"): found.append(f"{step}: in both {seen[step]} and {job}")
                seen[step] = job
                if step in steps and got != "accepted": found.append(f"{step} ({job}): {got}")
        found += [f"{step} ({kind}): missing" for step in steps if step not in seen]
    return found


def changed_since(commit):
    """The files that changed from an earlier run's commit to this one's, as far as git can say."""
    try:
        pin.have(commit)
        return pin.names(commit, os.environ.get("COMMIT") or "HEAD")
    except (OSError, TypeError, subprocess.SubprocessError): return []


def stopped_by(results, changed=changed_since):
    """Of each list, the rows that had an earlier result and weren't taken, or had none: how many each cause stopped, the one
    that stopped most first. A row with several causes counts under each."""
    said = [r["rows"] for r in results if "rows" in r]
    if not said: return []
    changed, found = functools.cache(changed), []
    ownerless = None
    for kind in dict.fromkeys(r["kind"] for r in said):
        its = [r for r in said if r["kind"] == kind]
        taken = {n for r in its for n in r["taken"]}
        ran = {n: why for r in its for n, why in r["ran"].items() if n not in taken}
        stopped = {n: it for r in its for n, it in r.get("stopped", {}).items()}
        causes = {}
        for name, why in ran.items():
            if why != KEY_DIFFERS: causes.setdefault((why, None), set()).add(name); continue
            it = stopped.get(name, {})
            for part in it.get("parts") or ["a part that the earlier result doesn't name"]: causes.setdefault((part, it.get("commit")), set()).add(name)
        found.append(f"- `{kind}`: {len(taken)} of {len(taken | set(ran))} taken" + (". Not taken, by cause:" if ran else "."))
        merged = {}
        for (part, commit), names in causes.items():
            files = []
            if commit and ("/" in part or part == "other files"):
                every = changed(commit)
                if part == "other files":
                    if ownerless is None: ownerless = outside_crates()
                    files = [p for p in every if ownerless(p)]
                else:
                    over = "rattle/compiler/backend/arm64/over/"
                    files = [p for p in every if (("rattle/" + p.removeprefix(over)) if p.startswith(over) else p).startswith(part + "/")]
            names_, files_ = merged.setdefault(part, (set(), set()))
            names_ |= names; files_ |= set(files)
        for part, (names, files) in sorted(merged.items(), key=lambda it: (-len(it[1][0]), it[0]))[:8]:
            short = sorted(p.removeprefix("rattle/") for p in files)
            found.append(f"  - {len(names)}: {part.removeprefix('rattle/')}" + (f" ({', '.join(short[:3])}{f' and {len(short) - 3} more' if len(short) > 3 else ''})" if short else ""))
        if len(merged) > 8: found.append(f"  - and {len(merged) - 8} causes that stopped fewer")
    return found


def outside_crates():
    """Whether a path is a file that the key of every row has, leaving the scripts aside: keyed, and in no crate's folder."""
    keyed = set(rows.keyed(REPO))
    crates = rows.crate_folders(keyed)
    return lambda p: p in keyed and rows.owner(p, crates) is None


def rows_told(results, now=None):
    """What the verdict says of the rows, and what is wrong with how they were taken."""
    said = [r["rows"] for r in results if "rows" in r]
    taken = list({(r["kind"], n): it for r in said for n, it in r["taken"].items()}.values())  # the control may be in several jobs
    total, found = len({(r["kind"], n) for r in said for n in [*r["taken"], *r["ran"]]}), []
    if not total: return "", found
    for kind in dict.fromkeys(r["kind"] for r in said):
        its = [r for r in said if r["kind"] == kind]
        sample = [n for r in its for n in r["sample"]]
        if any(r["taken"] for r in its) and not sample: found.append(f"{kind}: rows were taken, and none of those that could be ran as the check on that")
        found += [f"{kind}: {n} was to run as the check, and did not" for r in its for n in r["sample"] if n not in r["ran"] or n in r["taken"]]
        found += [f"{kind}: the stored result of {n} no longer holds" for r in its for n in r["stale"]]
    if not taken: return f"0 of {total} wrong variants taken from earlier runs.", found
    oldest = min(taken, key=lambda it: it["date"])
    checked = sum(v == "same" for r in said for v in r["checked"].values())
    return (f"{len(taken)} of {total} wrong variants taken from earlier runs, the oldest last run {int(((now or time.time()) - oldest['date']) // 86400)} days ago, "
            f"in run {oldest['run']}. {checked} more that could be taken ran again, and said the same."
            + (f" The taken ones are from runs {', '.join(runs)}." if len(runs := sorted({it['run'] for it in taken})) > 1 else "")), found


# ---------------------------------------------------------------------------------------------------- the library's key

def library_key():
    """Everything that the job `library` reads: mac-library.sh takes all else out of the tree that it builds in."""
    import tools
    lines = [f"seed {os.environ.get('SEED_SHA256', '')}", f"crates {' '.join(library_crates())}", f"step {STEP}",
             f"code {rows.code(os.path.abspath(__file__), 'GROUPS|SECONDS|LAST_STEP', ('run_library',))}"]
    for path in tools.library_inputs():
        at = f"{REPO}/{path}"
        lines.append(f"link {path} {os.readlink(at)}" if os.path.islink(at) else f"{'program' if os.access(at, os.X_OK) else 'file'} {path} {sum_of(at)}")
    return rows.key(lines)


def earlier_library(key):
    """The newest result of the job from an earlier run with this key, or None. A fault here means that it runs."""
    import tools
    folder = tempfile.mkdtemp()
    try:
        repo = os.environ["GITHUB_REPOSITORY"]
        first = [pin.pin()["run"]] if TOGETHER else []
        for run in dict.fromkeys([*first, *tools.runs_with("result-library", repo)]):
            if run == os.environ["RUN"]: continue
            if TOGETHER and run not in first and not on_main(run, repo): continue
            if not tested(run, repo): continue
            shutil.rmtree(folder, ignore_errors=True)
            tools.download(run, "result-library", folder, repo)
            with open(folder + "/library.json") as f: said = json.load(f)
            whole = said.get("whole", {})
            if (said["job"], said["run"], whole.get("key")) != ("library", run, key) or not said.get("finished"): continue
            if not -rows.SKEW <= rows.age(whole) <= rows.MAX_AGE or TOGETHER and not counts(whole): continue
            if set(said["steps"]) != set(library_steps()) or set(said["steps"].values()) != {"accepted"}: continue
            return said
    except (Exception, SystemExit) as e: print(f"::warning::library: earlier runs couldn't be read, so it runs: {e} {getattr(e, 'stderr', '') or ''}")
    finally: shutil.rmtree(folder, ignore_errors=True)
    return None


def model(prove, result):
    """The second half of prove.py's wrong_model, which --slow asks for. The first half needs an ARM64 Mac."""
    prove.run = measured(result)
    tree = prove.OUT + "/wrong-tree"
    prove.lay_out(tree)
    if hasattr(prove, "lay_wrong_model"): prove.lay_wrong_model(tree)
    else: prove.changed(tree, prove.EXECUTE, [(old, new) for _, old, new, _ in prove.WRONG_MODEL])
    proof = prove.Proof(tree, prove.OUT + "/wrong")
    proof.logic()
    for crate in [*prove.below("arm64_theory"), "arm64_theory"]:
        proof.interface(crate)
        code, said = proof.contracts(crate)
        if code and crate != "arm64_theory": raise prove.Surprise(f"{crate} was refused:\n{said[:3000]}")
    # An older script has no lemmas by name, and then the module has to do.
    if hasattr(prove, "not_in_claim"): missing = {name for name, *_ in prove.WRONG_MODEL for it in prove.not_in_claim(tree, said) if it.startswith(name + ": ")}
    else: missing = {name for name, *_, module in prove.WRONG_MODEL if module not in prove.refused_in(said)}
    bad = []
    for name, *_, module in prove.WRONG_MODEL:
        if code and name not in missing: result.step(f"arm64 wrong model refused by the proofs: {name}"); print(f"refused in {module}: {name}")
        else: bad.append(f"{name}, in {module}")
    if bad: raise prove.Surprise(f"the wrong model wasn't refused: {'; '.join(bad)}")


def hardware(prove, result):
    if (sys.platform, os.uname().machine) != ("darwin", "arm64"): raise prove.Surprise("only an ARM64 Mac can run these instructions")
    done, bad = set(), []
    def see(line):
        if m := re.fullmatch(r"refused by this Mac in \d+ of \d+ cases: (.*)", line): done.add(m[1]); result.step(f"hardware wrong model refused: {m[1]}")
        elif line.startswith("the model agrees with this Mac"): result.step("hardware model agrees")
        elif line.startswith("refused"): raise prove.Surprise(f"a line that no step comes from: {line}")
    with contextlib.redirect_stdout(Lines(sys.stdout, see)):
        prove.hardware()
        one_by_one(prove, "wrong_model", lambda: prove.wrong_model(False), ("WRONG_MODEL", "WRONG_RICHER"), done, bad, lambda: None)  # each lays a tree of its own
    if bad: raise prove.Surprise(f"wrong models that this Mac didn't show: {'; '.join(bad)}")
    own_checks.run_memory(result)
    own_checks.run_guarded_alone(result)


def recheck(prove, result, part=""):
    """For the baseline with wrong ones. For a script of its own only the statements, as --wrong changes the baseline's."""
    said, name = io.StringIO(), f"{part} recheck".strip()
    options = ["--of", os.path.dirname(SCRIPTS[part][0])] if part else ["--wrong"]
    p = subprocess.Popen([sys.executable, "-B", ARM64 + "/recheck.py", prove.OUT, *options], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    start = time.time()
    for line in p.stdout:
        print(line, end="", flush=True); said.write(line)
        if line.startswith("accepted by the kernel (both): "): result.step(name + " statements")
    _, status, usage = os.wait4(p.pid, 0)
    p.returncode = code = os.waitstatus_to_exitcode(status)
    result.command(" ".join(["recheck", *options]), code, time.time() - start, usage)
    if code or not part and "refused by the kernel" not in said.getvalue():
        raise prove.Surprise(f"recheck.py: exit status {code}\n{said.getvalue()[-3000:]}")
    if not part: result.step("recheck wrong ones refused")


def run_verdicts(job, out, result):
    """A job of part `verdicts`: the crates below a root that no job before it proved, the verdict over them, and its wrong variants."""
    script, its = load_verdicts(out)
    prove, layers, root = its.prove, its.layers, VERDICT_JOBS[job]
    tree, at = prove.OUT + "/tree", prove.OUT + "/proved"
    script.lay_out(its, tree, list(script.ROOTS))
    if root == "objects" and os.path.exists(at): raise prove.Surprise("there are results here already")
    proof = prove.Proof(tree, at)
    order, done = script.crates(prove, root), from_ground(script, prove, job)
    found = prove.parts.left_out(proof, prove.CRATES, order, order)
    result.has["left_out"] = found
    def note(crate, step, code):
        if step != "logic": result.step(f"verdicts {crate} {step}", "refused" if code else outcome(prove, crate, step, found))
    prove.run = measured(result, note)
    if root == "objects": logic(prove, proof, "verdicts", result)
    script.accept(proof, prove, layers, root, done, result.command)
    result.step(f"verdicts accepted over {root}")
    prove.run = measured(result)  # a wrong variant's steps are no results
    for variant in script.WRONG:
        if variant[1] != root: continue
        script.one_wrong(tree, proof, prove, layers, variant, at)
        result.step(f"verdicts wrong one refused: {variant[0]}")


def run(job, out):
    for name in ("RATTLE_STORE", "RATTLE_REAL", "COPY_LAYERS"):
        if name in os.environ: raise SystemExit(f"{name} is set, and this check uses no store")
    os.makedirs(out, exist_ok=True)
    prove = load(out)
    import layers
    assert not layers.COPIES
    result, start = Result(job, out), time.time()
    earlier = os.path.abspath(os.environ["EARLIER"]) if os.environ.get("EARLIER") else ""
    result.keeps = Kept(result, earlier or None) if may_keep(job) and "rattle" in result.has["used"] else None
    if os.path.exists(out + "/used.json"): result.has["used"] |= json.load(open(out + "/used.json"))
    tree, planned = prove.OUT + "/tree", None
    try:
        if job.startswith(("arm64", "darwin")) and job != "arm64-model":
            prove.only_contracts(); prove.lay_out(tree); prove.fits_together(tree)
        if job == "arm64-ground": ground(prove, prove.Proof, tree, result); own_checks.run_mac_tables(result, prove)
        elif job.endswith("-recheck"): recheck(prove, result, job.split("-")[0])
        elif job.split("-")[0] in SCRIPTS: planned = run_script(job, out, result)
        elif job == "arm64-model": model(prove, result)
        elif job.startswith(("arm64-wrong-", "darwin-wrong-")): planned = run_rows(Rows(job.rsplit("-", 1)[0], prove), job, result)
        elif job == "hardware": hardware(prove, result)
        elif job == "recheck": recheck(prove, result)
        elif job == "x86-original": own_checks.run_original(result)
        elif job == "library": run_library(result, out)
        elif job in VERDICT_JOBS: run_verdicts(job, out, result)
        elif job == "antt-tests": own_checks.run_tests(result); own_checks.run_numbers(result)
        else:
            Proof = prove.Proof
            if job.startswith("x86"): Proof = for_x86(prove, kind_of(job)); lay_out_x86(prove, tree)
            if job == "x86-ground": ground(prove, Proof, tree, result)
            elif kind_of(job) in ("x86-all", "x86-tests", "x86-shared"): x86_all(prove, Proof, tree, group(prove, job), result)
            elif kind_of(job) == "x86-library": x86_all(prove, Proof, tree, group(prove, job), result, of="x86 library")
            elif kind_of(job) == "x86-long": x86_long(prove, Proof, tree, group(prove, job), result)
            else:
                side = job.split("-")[0]
                found, left_out = {}, prove.parts.left_out
                def kept(*words): found.update(left_out(*words)); return found
                prove.parts.left_out = kept
                prove.run = measured(result, lambda crate, step, code: result.step(f"{side} {crate} {step}", "refused" if code else outcome(prove, crate, step, found)), result.keeps)
                prove.prove(given(Proof, prove)(tree, prove.OUT + "/proved"), group(prove, job))
        if job in ROWS.values(): share(job, prove, result)
        if planned is None: planned = fresh("steps", job).splitlines()
        if more := [s for s in result.has["steps"] if s not in planned]: raise prove.Surprise(f"not in the plan, so `expected` lacks them: {', '.join(more)}")
        missing = [s for s in planned if not result.has["steps"].get(s, "").startswith("accepted")]
        if missing: raise prove.Surprise(f"no result for {', '.join(missing)}")
    except (prove.Surprise, OutOfMemory) as e:
        result.has["fault"] = str(e)[:20000]; result.write()
        sys.exit(f"FAILED: {job}: {e}")
    result.has["scripts"] = scripts()
    result.has["finished"] = True; result.has["seconds"] = round(time.time() - start); result.write()
    print(f"{job}: all {len(result.has['steps'])} steps have the result that they should")


# ---------------------------------------------------------------------------------------------------- between jobs

def sum_of(path):
    with open(path, "rb") as f: return hashlib.file_digest(f, "sha256").hexdigest()


def pack(job, out, archive):
    """A ground job hands on all of proved/, and the others only what their own steps wrote. A job that has failed gives no sum, so none
    of this run's jobs can start from it. It is for a later run, which may take the steps that were accepted."""
    result = json.load(open(f"{out}/{job}.json"))
    names = sorted(os.listdir(out + "/proved")) if os.path.isdir(out + "/proved") else []
    own = {n for it in result["kept"].values() for n in it["files"]}
    if not job.endswith("-ground"): names = [n for n in names if ".theorem" in n or n in own]
    if not result["finished"]: names = [n for n in names if n in own]
    if not names: raise SystemExit("nothing to pack")
    subprocess.run(["tar", "--create", "--use-compress-program", "zstd -T0 -3", "--file", archive, "--directory", out, *(f"proved/{n}" for n in names)], check=True)
    result["made"][os.path.basename(archive)] = sum_of(archive)
    with open(f"{out}/{job}.json", "w") as f: json.dump(result, f, indent=1)
    # GitHub reads what is printed here as outputs, and takes no other lines.
    if result["finished"]: print(f"sum={result['made'][os.path.basename(archive)]}")
    else: print(f"{job} didn't finish, so no job of this run may use this", file=sys.stderr)


def on_main(run, repo):
    """Whether the run was started on main. A branch's run is made by that branch's own workflow, which could note anything, so its steps don't count.
    This isn't in tools.py, since the tools' key has that file."""
    import tools
    return json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}"))["head_branch"] == "main"


def tested(run, repo):
    """Whether a run may give steps: its job `tool-tests`, which tests the tools that note them, is green. A run from before that job had those
    tests in `plan`, without which no step ran. This is GitHub's own list of the jobs, not something that the run wrote."""
    import tools
    jobs = json.loads(tools.gh("api", f"repos/{repo}/actions/runs/{run}/jobs?filter=latest&per_page=100"))["jobs"]
    if all(j["conclusion"] == "success" for j in jobs if j["name"] == "tool-tests"): return True
    print(f"  run {run}: its tool-tests aren't green, so nothing is taken from it")
    return False


# The jobs that share crates out among themselves. The two kinds of the compiler's shared crates are one family.
CRATE_JOBS = re.compile(r"(x86-shared|x86-long|x86-all|x86-tests|x86-library|x86-theorems|arm64-theorems|quick-theorems)-\d+")


def earlier(job, folder):
    """What the newest runs with this very compiler left of the job's steps, put together in `folder`. A step is found by its name,
    which has its crate, and taken by its key: so it may be from a job of another name, as jobs are cut anew. To put a check
    together it is, of each job, the run with the most steps that count. A fault here only means that steps run."""
    if kinds := [k for k, ground in ROWS.items() if ground == job]:
        found = {kind: earlier_rows(kind, folder + "-rows") for kind in kinds}
        with open(folder + "-rows.json", "w") as f: json.dump(found, f)
    import tools
    repo, own = os.environ["GITHUB_REPOSITORY"], sum_of(os.environ["RATTLE"])
    def said_by(run, name):
        """The run's result of the job `name`, if it has steps to take."""
        shutil.rmtree(folder + "/said", ignore_errors=True)
        tools.download(run, f"result-{name}", folder + "/said", repo)
        with open(f"{folder}/said/{name}.json") as f: said = json.load(f)
        if (said["job"], said["run"]) != (name, run) or not may_take_from(said, own) or not said.get("kept") or not said["made"].get(name + ".tar.zst"): return None
        if not said.get("finished"): print(f"  run {run}: {name} failed or didn't end there, so nothing is taken from it"); return None
        return said
    def found(name):
        runs = (run for run in tools.runs_with(f"result-{name}", repo) if run != os.environ["RUN"])
        if not TOGETHER:
            # A daily run also has the run that its checker is from, which may be far down the list, or not in it.
            own_run = [pin.pin()["daily"]["run"]] if DAILY else []
            for run in itertools.chain(runs, own_run):
                if tested(run, repo) and (said := said_by(run, name)): yield said
            return
        old = []
        for run in dict.fromkeys([pin.pin()["run"], *runs]):  # the pin's own first, as many runs may have come after it
            try:
                if run != pin.pin()["run"] and not on_main(run, repo): continue
                if not tested(run, repo): continue
                if (said := said_by(run, name)) and (n := sum(counts({"run": run, **it}) for it in said["kept"].values())): old.append((n, said))
            except (OSError, subprocess.SubprocessError) as e: print(f"  run {run} has no result to read any more: {e}")
        for _, said in sorted(old, key=lambda it: -it[0]): yield said
    def fetched(said, name, names):
        """Puts the files of these steps of the job into the folder."""
        part = f"{folder}/part"
        shutil.rmtree(part, ignore_errors=True)
        tools.download(said["run"], name, part + "/in", repo)
        with contextlib.redirect_stdout(sys.stderr): unpack(f"{part}/in/{name}.tar.zst", part, said["made"][name + ".tar.zst"])
        os.makedirs(folder + "/proved", exist_ok=True)
        for file in {n for step in names for n in said["kept"][step].get("files", ())}:
            if os.path.lexists(f"{part}/proved/{file}") and not os.path.lexists(f"{folder}/proved/{file}"): os.rename(f"{part}/proved/{file}", f"{folder}/proved/{file}")
        shutil.rmtree(part)
    shutil.rmtree(folder, ignore_errors=True)
    try:
        jobs_of, wanted = [job], None  # the jobs that may have proved a step, and the steps that are asked for
        if m := CRATE_JOBS.fullmatch(job):
            kind = "x86-(shared|long)" if m[1] in ("x86-shared", "x86-long") else m[1]
            jobs_of += sorted(result_names(repo, kind + r"-\d+") - {job})
            wanted = {step.split(" ", 1)[1] for step in fresh("steps", job).splitlines()}
        chosen, saids = {}, {}  # each step with the newest run's (job, entry)
        for name in jobs_of:
            try:
                for said in found(name):
                    saids[name] = said
                    for step, entry in said["kept"].items():
                        entry = {"run": said["run"], **entry}
                        if (wanted is not None and step not in wanted) or (TOGETHER and not counts(entry)): continue
                        if step not in chosen or int(said["run"]) > int(saids[chosen[step][0]]["run"]): chosen[step] = name, entry
                    break
            except (Exception, SystemExit) as e: print(f"::warning::{name}: an earlier run couldn't be read: {e} {getattr(e, 'stderr', '') or ''}")
        for name in sorted({name for name, _ in chosen.values()}):
            said, its = saids[name], [step for step, (of, _) in chosen.items() if of == name]
            try:
                fetched(said, name, its)
                print(f"{job}: {len(its)} steps of run {said['run']}, job {name}, by the same compiler, of commit {said['commit']}")
            except (Exception, SystemExit) as e:  # an archive is kept for a shorter time than the result
                print(f"  {name} of run {said['run']}: its outputs can't be had, so its steps run: {e}")
                for step in its: del chosen[step]
        if chosen:
            used = [saids[name] for name, _ in chosen.values()]
            newest = max(used, key=lambda said: int(said["run"]))
            with open(folder + "/result.json", "w") as f:
                json.dump({"run": newest["run"], "commit": newest["commit"], "used": {"rattle": own},
                           "kept": {step: entry for step, (_, entry) in chosen.items()}}, f)
            shutil.rmtree(folder + "/said", ignore_errors=True)
            return
    except (Exception, SystemExit) as e:
        print(f"::warning::{job}: an earlier run couldn't be read, so every step runs: {e} {getattr(e, 'stderr', '') or ''}")
    shutil.rmtree(folder, ignore_errors=True)
    print(f"{job}: no earlier run with this compiler has steps to take")


def unpack(archive, out, sum=None):
    """Without a sum, the verdict compares it with what the job that made it has noted."""
    found = sum_of(archive)
    if sum is not None and found != sum: raise SystemExit(f"{archive} has the sum {found}, not {sum or 'any that was given'}")
    os.makedirs(out, exist_ok=True)
    subprocess.run(["tar", "--extract", "--use-compress-program", "zstd -d", "--file", archive, "--directory", out], check=True)
    used = json.load(open(out + "/used.json")) if os.path.exists(out + "/used.json") else {}
    with open(out + "/used.json", "w") as f: json.dump(used | {os.path.basename(archive): found}, f)
    os.remove(archive)


def unpack_or_fetch(archive, out, sum=None):
    """`unpack`, but on GitHub a damaged download is fetched again from this run, at most twice. Then it is refused. An archive
    without a sum has only zstd's own check here."""
    import tools
    for left in (2, 1, 0):
        try: return unpack(archive, out, sum)
        except (SystemExit, subprocess.CalledProcessError, OSError) as e:
            if not left or sum == "" or "GITHUB_RUN_ID" not in os.environ: raise
            folder, file = os.path.split(archive)
            print(f"::warning::{file} is damaged, so it is fetched again: {e}", file=sys.stderr, flush=True)
            if os.path.exists(archive): os.remove(archive)
            try: tools.download(os.environ["GITHUB_RUN_ID"], file.removesuffix(".tar.zst"), folder, os.environ["GITHUB_REPOSITORY"])
            except subprocess.CalledProcessError as gone: print(f"::warning::{gone} {gone.stderr or ''}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------------------------------- the verdict

def parts_of(results):
    """What the steps of a crate with modules left out have to say, from the lists of the ground jobs."""
    return {f"{r['job'].split('-')[0]} {crate} {step}": load().parts.verdict(crate, r["left_out"])
            for r in results if "left_out" in r for crate, (_, gone) in r["left_out"].items() if gone for step in ("contracts", "theorem", "typing")}


def origins(results): return sorted({run for r in results for run in r.get("reused", {}).values()})


def lists(side, at):
    """The sums of the files that steps read and no step makes: the lists of the logic's sums, and the modules of a crate with modules
    left out that lose lines. prove.py writes them from the commit's sources. So the verdict works them out by itself, in prove.py's
    own way and without running a step, and trusts no job's word for them."""
    os.makedirs(at, exist_ok=True); at = os.path.realpath(at)
    load(at).ANTT = shutil.which("true")  # laying out the tree prints a crate's source with it, which isn't logic
    if side in SCRIPTS: its = load_script(side, at); prove = its.prove; (its.lay_out_all if side == "quick" else prove.lay_out)(at + "/tree"); Proof = prove.Proof
    elif side == "x86": prove = load(at); Proof = for_x86(prove); lay_out_x86(prove, at + "/tree")
    else: prove = load(at); prove.only_contracts(); prove.lay_out(at + "/tree"); Proof = prove.Proof
    proof = Proof(at + "/tree", at + "/proved")
    proof.logic(lambda *_: None)
    for crate in prove.CRATES:
        for part, prefix in (("specs", ""), ("lemmas", "Lemmas/")): proof.antt(crate, part, prefix)
    import layers  # beside prove.py, which `load` has put in the path
    modules = [os.path.basename(p) for p in glob.glob(glob.escape(at) + "/proved/*.antt")]
    return {n: sum_of(f"{at}/proved/{n}") for n in [*(f"hashes-{l}" for l in layers.LAYERS), *modules]}


def lists_read(results):
    """`lists` of each side of the check that read one of those files. Each has a process of its own, as they change prove.py in different ways."""
    found = {}
    for side in sorted({r["job"].split("-")[0] for r in results for it in r.get("kept", {}).values() if any(n.startswith("hashes-") or n.endswith(".antt") for n in it.get("reads", {}))}):
        with tempfile.TemporaryDirectory() as at:
            r = subprocess.run([sys.executable, "-B", os.path.abspath(__file__), "lists", side, at], capture_output=True, text=True, env={**os.environ, "GENERATED": os.environ.get("GENERATED", "/none")})
        # Without them, whatever read one is a fault.
        if r.returncode: print(f"::error::the lists of {side}: {r.stderr[-3000:]}", file=sys.stderr, flush=True)
        else: found[side] = json.loads(r.stdout.splitlines()[-1])
    return found


def other_scripts(results):
    """Where a job loaded a script that isn't the commit's own, by the verdict's copy of the commit, or doesn't say which ones tried its wrong variants."""
    ours = functools.cache(lambda p: sum_of(f"{REPO}/{p}") if os.path.isfile(f"{REPO}/{p}") else "")
    silent = [f"{r['job']}: doesn't say which scripts it loaded" for r in results if "-wrong-" in r["job"] and r["finished"] and not r.get("scripts")]
    return silent + [f"{r['job']}: ran {p} with the sum {sum}, and the commit has {ours(p) or 'no such file'}" for r in results for p, sum in r.get("scripts", {}).items() if ours(p) != sum]


def behind_the_variants(results):
    """The scripts below compiler/ that the jobs with wrong variants loaded, by part."""
    found = {}
    for r in results:
        if "-wrong-" in r["job"]: found.setdefault(r["job"].split("-")[0], {}).update({p: sum for p, sum in r.get("scripts", {}).items() if p.startswith("rattle/compiler/")})
    return found


def origin(it):
    """Where a step that was taken comes from, as its entry says and no more."""
    if counts(it): said = "from nothing" if "from_nothing" in it else "from nothing, as pin.json says of that run"
    else: said = "not from nothing" if "from_nothing" in it else "origin not recorded"
    return f"run {it['run']}, " + (f"commit {it['commit'][:9]}, " if it.get("commit") else "") + said


def reuse(results):
    """What was taken from earlier runs and what ran, in short, and then each step."""
    from collections import Counter
    taken = [(r["job"], name, r.get("kept", {}).get(name)) for r in results for name in r.get("reused", {})]
    ran = [(r["job"], name, why) for r in results for name, why in r.get("anew", {}).items()]
    always = sum(len(r["commands"]) for r in results) - len(taken) - len(ran)
    where = Counter(origin(it) if it else "origin not recorded" for _, _, it in taken)
    whys = Counter(part for _, _, why in ran for part in why.split("; "))
    said = ["### Taken from earlier runs, and run now", "",
            f"{len(taken)} steps are accepted with the store: an earlier run proved them with the same key, and nothing proved them again here. "
            f"{len(ran)} that could have been taken ran now, and {always} more are never taken.", ""]
    said += [f"- {n} from {it}" for it, n in where.most_common()] + ([""] if where else [])
    said += ["Why steps ran, most common first:", "", *(f"- {n}: {it}" for it, n in whys.most_common(20))] if ran else []
    if len(whys) > 20: said += [f"- and {len(whys) - 20} more reasons, in the list below"]
    each = ["", "<details><summary>Each step</summary>", "", "| Job | Step | Key | Where from, or why it ran |", "| --- | --- | --- | --- |"]
    each += [f"| {job} | {name} | {it['key'] if it else ''} | {origin(it) if it else 'origin not recorded'} |" for job, name, it in sorted(taken, key=lambda t: t[:2])]
    each += [f"| {job} | {name} | | ran now: {why[:600]} |" for job, name, why in sorted(ran)]
    return said + [""], each + ["", "</details>", ""]


def broken(results, tools, lists={}):
    """Where a check that is put together has something of unknown origin: another checker, a step taken that doesn't count, or one that
    read a file which no step here made or took, and which isn't the list in `lists` for its side."""
    its = pin.pin()
    found = [f"{name} has the sum {sum or 'of nothing'}, and pin.json says {its[name]}" for name, sum in tools.items() if sum != its[name]]
    made = {(n, sum) for r in results for it in r.get("kept", {}).values() for n, sum in it["files"].items()}
    for r in results:
        for name, it in r.get("kept", {}).items():
            taken = r["reused"].get(name)
            if taken and (it["run"] != taken or not counts(it)): found.append(f"{r['job']}: {name} is from run {taken}, and doesn't count as proved from nothing")
            if not taken and it["run"] != r["run"]: found.append(f"{r['job']}: {name} is noted as from run {it['run']}, and not as taken")
            found += [f"{r['job']}: {name} read a {n} that no step here made or took" for n, sum in it.get("reads", {}).items()
                      if (n, sum) not in made and lists.get(r["job"].split("-")[0], {}).get(n) != sum]
        found += [f"{r['job']}: {name} was taken, and nothing says from where" for name in r.get("reused", {}) if name not in r.get("kept", {})]
        its = r.get("rows", {})
        found += [f"{r['job']}: the row {name} was taken, and doesn't count as proved from nothing" for name in its.get("taken", {}) if not counts(its["kept"].get(name, {"run": ""}))]
    return found


def faults(want, results, needs, commit, run, tools, may_reuse=False):
    """Everything that keeps this from being a pass. `want` has each job with its steps."""
    ids = {"plan", "tool-tests"} | {re.sub(r"-\d+$", "", job) for job in want}  # GitHub's jobs, each with all of its groups
    if ids - {"plan", "tool-tests", "hardware", "library"}: ids.add("build")
    found = [f"job {name}: {needs[name]['result'] if name in needs else 'the verdict did not wait for it'}"
             for name in sorted(ids | set(needs)) if needs.get(name, {}).get("result") != ("success" if name in ids else "skipped")]
    by_job = {}
    for r in results:
        if r["job"] in by_job: found.append(f"{r['job']}: two results")
        by_job[r["job"]] = r
        if (r["commit"], r["run"]) != (commit, run): found.append(f"{r['job']}: a result of commit {r['commit']} in run {r['run']}")
        if not r["finished"]: found.append(f"{r['job']}: didn't finish. {r.get('fault', 'It was ended from outside')[:1500]}")
    made = {name: sum for r in results for name, sum in r["made"].items()}
    for r in results:
        for name, sum in r["used"].items():
            if name == "antt" and r["job"] == "hardware": continue  # that job is on a Mac, and builds its own
            if sum != (tools | made).get(name): found.append(f"{r['job']}: used {name} with the sum {sum}, which no job of this run made")
        if r["job"] not in ("hardware", "antt-tests", "library") and not {"rattle", "antt"} <= set(r["used"]): found.append(f"{r['job']}: doesn't say which compiler it used")
        if r.get("reused") and not may_reuse: found.append(f"{r['job']}: steps of runs {', '.join(origins([r]))}, and this run may take none")
        if (r.get("rows", {}).get("taken") or r.get("whole", {}).get("taken")) and not may_reuse: found.append(f"{r['job']}: results of earlier runs, and this run may take none")
    in_part = parts_of(results)
    for job, steps in want.items():
        if job not in by_job: found.append(f"{job}: no result at all")
        for step in [] if kind_of(job) in ROWS else steps:
            got = by_job.get(job, {"steps": {}})["steps"].get(step, "missing")
            should = in_part.get(step, "accepted")
            if got != should: found.append(f"{step} ({job}): {got}" + (f", and not `{should}`" if got.startswith("accepted") else ""))
    for r in results:
        if kind_of(r["job"]) not in ROWS or r["job"] not in want:
            found += [f"{step} ({r['job']}): a step that isn't in the list" for step in r["steps"] if step not in want.get(r["job"], [])]
    return found + pooled(want, by_job)


def table(results):
    lines = ["| Job | Command | Exit | Seconds | CPU seconds | Peak MiB |", "| --- | --- | --- | --- | --- | --- |"]
    for r in sorted(results, key=lambda r: r["job"]):
        lines += [f"| {r['job']} | {name} | {code} | {s} | {cpu} | {peak} |" for name, code, s, cpu, peak in r["commands"]]
    return "\n".join(lines)


def verdict(parts, folder, needs):
    results = [json.load(open(os.path.join(at, n))) for at, _, names in os.walk(folder) for n in sorted(names) if n.endswith(".json")]
    commit, run = os.environ["COMMIT"], os.environ["RUN"]
    tools = {k: os.environ.get(k.upper() + "_SUM", "") for k in ("rattle", "antt", "antt_core")}
    want = expected(parts)
    needs, from_mac = json.load(open(needs)), ""
    if TOGETHER and "hardware" in want and needs.get("hardware", {}).get("result") == "skipped":
        import hardware as mac  # taken here once more, and not on the plan's word
        try: results.append(mac.take(want["hardware"]) | {"commit": commit, "run": run}); from_mac = pin.pin()["run"]; needs["hardware"] = {"result": "success"}
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e: print(f"::error::the test on a Mac: {e} {getattr(e, 'stderr', '') or ''}", file=sys.stderr, flush=True)
    found = faults(want, results, needs, commit, run, tools, os.environ.get("REUSE") in ("yes", "together"))
    found += other_scripts([r for r in results if not (from_mac and r["job"] == "hardware")])  # that one ran the pinned commit's
    if TOGETHER: found += broken(results, tools, lists_read(results))
    reused, count = sum(len(r.get("reused", {})) for r in results), sum(len(r["commands"]) for r in results)
    of_rows, more = rows_told(results)
    found += more
    if of_rows and (causes := stopped_by(results)): of_rows += "\n\n" + "\n".join(causes)
    taken = len({(r["rows"]["kind"], n) for r in results if "rows" in r for n in r["rows"]["taken"]})
    whole = [r["whole"]["run"] for r in results if r.get("whole", {}).get("taken")]
    old = ([f"{taken} WRONG VARIANTS TAKEN from earlier runs"] if taken else []) + [f"THE LIBRARY'S PROOFS TAKEN WHOLE from run {run}" for run in whole]
    is_full = set(parts) >= set(PARTS) and not reused and not old and not DAILY
    lists = [r["left_out"] for r in results if "left_out" in r]
    in_part = [f"{c} ({n - len(gone)} of {n} modules)" for l in lists for c, (n, gone) in l.items() if gone]
    full = "ACCEPTED: the full check for ARM64 and macOS" + (f", with crates accepted in part: {', '.join(in_part)}" if in_part else "")
    head = "FAILED" if found else full if is_full else ("ACCEPTED" + (f", {reused} OF {count} STEPS REUSED from runs {', '.join(origins(results))}" if reused else "") + "".join(f", {it}" for it in old)
        + f", BUT THIS IS NO FULL CHECK{' FROM NOTHING' if reused or old else ''}: " + ("the parts " if reused or old else "only ") + ' '.join(parts)) + (f". Accepted in part: {', '.join(in_part)}" if in_part else "")
    if TOGETHER and not found:
        head = (f"ACCEPTED, PUT TOGETHER FROM STEPS PROVED FROM NOTHING: {count - reused} of {count} steps ran now, and {reused} are from "
                f"{'runs ' + ', '.join(origins(results)) if reused else 'no other run'}" + "".join(f", {it}" for it in old) + ("" if set(parts) >= set(PARTS) else f". ONLY THE PARTS {' '.join(parts)}")
                + (f". Accepted in part: {', '.join(in_part)}" if in_part else ""))
    daily, differ = pin.pin()["daily"] if DAILY else {}, []
    if DAILY:
        found += [f"{name} has the sum {sum or 'of nothing'}, and pin.json's daily checker has {daily[name]}" for name, sum in tools.items() if sum != daily[name]]
        try: pin.have(daily["commit"]); differ = pin.daily_changed(daily["commit"], commit)
        except (OSError, subprocess.SubprocessError) as e: found.append(f"the files that differ from the pinned compiler's can't be listed: {e}")
        if found: head = "FAILED"
        else: head = (f"ACCEPTED BY THE PINNED COMPILER (daily): rattle {daily['rattle'][:16]}, " + (
                          f"built with -O3 by the compiler accepted at {daily['commit'][:9]} in run {daily['run']} (no theorem covers this binary), accepts these sources. " if daily.get("o3") else
                          f"itself accepted at {daily['commit'][:9]} in run {daily['run']}, accepts these sources. ") +
                      f"{count - reused} of {count} steps ran now" + (f", {reused} are from runs {', '.join(origins(results))}" if reused else "") + "".join(f", {it}" for it in old)
                      + ("" if set(parts) >= set(PARTS) else f". ONLY THE PARTS {' '.join(parts)}") + (f". Accepted in part: {', '.join(in_part)}" if in_part else ""))
    if from_mac and not found: head += f". The model's test on a Mac didn't run now, and is from run {from_mac}, as nothing that it rests on has changed"
    rests = [f"{' and '.join(above)} rest on {c}, which has no theorem" for c, above in UNPROVED.items()] if "x86" in parts else []
    if rests and not found: head += ". " + ". ".join(rests)
    source = os.environ.get("TOOLS_FROM", "")
    built = f"run {source} built from the same input, so it wasn't built again," if source else "this run built"
    its = pin.pin()
    by = (f"The proofs were checked by a fixed `rattle` for x86-64 Linux with the sum {tools['rattle']}, built from commit {its['commit']}. "
          f"This run also built the commit's own, with the sum {os.environ.get('NEW_SUM', '')}, and that one checked nothing here. "
          "**So the pinned compiler accepts the new sources. Whether the new one accepts them is said by the next full run.**\n\n"
          + (f"The run from nothing, {its['run']}, didn't note how it ran its steps. By reading its source, the command, the folder and the exit code are the same as "
             "now, but its steps saw the runner's whole environment, and not a fixed list of variables.\n\n" if its.get("seed_step") else "")
          + (f"**Run {its['run']} ended red, in jobs that no run takes from, those with wrong variants and the second checks, and in no other.** Nothing was taken from them, and all of those of the parts named here ran now:\n\n"
             + "".join(f"- `{n}`: {why}\n" for n, why in its["red"].items()) + "\n" if its.get("red") else "") if TOGETHER else
          f"The proofs were checked by a `rattle` for x86-64 Linux with the sum {tools['rattle']}, which {built} for that commit. ")
    if DAILY:
        by = (f"**This doesn't say that the commit's own compiler accepts these sources, or its own.** The proofs were checked by the `rattle` for x86-64 Linux with the sum {daily['rattle']}, "
              f"with its AnTT and `antt-core`, built from commit {daily['commit']}. " + ("That `rattle` is the accepted one's sources built again with -O3, by the accepted one; no theorem covers what -O3 writes. " if daily.get("o3") else "") +
              f"This run also built the commit's own, with the sum {os.environ.get('NEW_SUM', '')}, and that one checked nothing here. "
              "A run from nothing says it: the weekly one, and the one before a release. The part `library` uses a compiler of its own, not the pinned one.\n\n"
              + (f"{len(differ)} files that a check's answer may rest on differ from the pinned compiler's commit:\n\n" + "".join(f"- `{n}`\n" for n in differ[:100])
                 + (f"- and {len(differ) - 100} more\n" if len(differ) > 100 else "") if differ else "No file that a check's answer may rest on differs from the pinned compiler's commit.") + "\n\n")
    # A run with no fault ends green. Whether it was the full check is said apart from that: here, as an output, and in the name of the job `answer`.
    full_check = "yes" if is_full and not found else "no"
    if to := os.environ.get("GITHUB_OUTPUT"):
        short = "FAILED" if found else f"ACCEPTED{' BY THE PINNED COMPILER (daily)' if DAILY else ''}, {reused} of {count} steps reused" + (f", {taken} wrong variants taken" if taken else "") + f", {'the full check' if is_full else 'no full check from nothing'}"
        with open(to, "a") as f: f.write(f"said={short}\nfull={full_check}\n")
    said = [f"## {head}", "", f"full: {full_check}. Commit {commit}. {sum(map(len, want.values()))} steps expected in {len(want)} jobs, {len(found)} faults.", "",
            by +
            "**The compiler that we ship for the Mac didn't run here, so a pass says nothing about that binary.**", ""]
    for part, (path, about, _) in SCRIPTS.items():
        if part not in parts and os.path.exists(f"{ARM64}/{path}"): said += [f"**What {path} proves of {about} wasn't checked here**" + (f": that is part `{part}`." if has_script(part) else "."), ""]
    if more := not_here(parts): said += ["What isn't in this about x86-64:", "", *("- " + m for m in more), ""]
    said += ["```", *found[:200], "```", ""] if found else []
    if unseen := sorted(s for r in results for s in r["steps"] if " wrong one accepted: " in s):
        said += ["Wrong changes that no theorem here catches. The scripts list them, and ask that they are accepted:", "", *(f"- {s.replace(' wrong one accepted', '')}" for s in unseen), ""]
    if behind := behind_the_variants(results):
        said += ["The scripts that the jobs with wrong variants loaded:", "", *(f"- `{part}`: " + ", ".join(f"{p.removeprefix('rattle/compiler/')} ({sum[:16]})" for p, sum in sorted(its.items())) for part, its in sorted(behind.items())), ""]
    said += [*(l.replace(LIBRARY_RAN, f"as run {', '.join(whole)} proved them from the same input, and not again here") if whole else l for l in told_library(parts)), ""]
    said += told_x86_library(parts)
    if tests := own_checks.told(results): said += [*tests, ""]
    if in_part: said += ["Modules that no step here was given:", "", "```", *(load().parts.told(l) for l in lists if any(g for _, g in l.values())), "```", ""]
    if of_rows: said += [of_rows, ""]
    said += [f"The library's proofs weren't run here: they are taken whole from run {run}, which had the same input." for run in whole] + [""] * bool(whole)
    short, each = reuse(results)
    if reused: said += short
    print("\n".join(said))
    if to := os.environ.get("GITHUB_STEP_SUMMARY"):  # GitHub takes 1 MiB of it at most
        with open(to, "a") as f: f.write("\n".join(said + (each if reused and len("\n".join(each)) < 500_000 else [])) + "\n" + table(results)[:400_000] + "\n")
    sys.exit(1 if found else 0)


def of_rows(job): return job in ROWS.values() or job.rsplit("-", 1)[0] in ROWS


def run_in_copy(job, out):
    """A job of wrong variants, or the ground job that they start from, runs in a copy of the repository with the files that
    `rows.keyed` names and no others, so that no result can rest on a file that isn't in its row's key."""
    out = os.path.abspath(out)
    copy = out + "-keyed"
    if job in ROWS.values(): rows.export(REPO, copy, also=os.path.relpath(HERE, REPO) + "/")
    else: rows.export(REPO, copy, without=foreign(job.rsplit("-", 1)[0]))
    words = [sys.executable, "-B", f"{copy}/rattle/tools/ci-proofs/ci_proofs.py", "run", job, out]
    return subprocess.run(words, cwd=copy, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}).returncode


def main():
    match sys.argv[1:]:
        case ["plan", parts]:
            its = asked(parts)
            print("parts=" + " ".join(its))
            for p in PARTS + MORE: print(f"{p}={'yes' if p in its else 'no'}")
            for k, n in GROUPS.items(): print(f"{k + '-groups' * (k in MORE)}={json.dumps(list(range(1, n + 1)))}")
        case ["unchecked"]: its = same_unchecked(); print(f"UNCHECKED.md names each of the {len(its)} crates whose theorem isn't checked on ARM64")
        case ["shared"]: print("\n".join(shared()))
        case ["steps", job]: print("\n".join(steps_of(job)))
        case ["expected", parts]:
            for job, steps in expected(asked(parts)).items():
                for step in steps: print(f"{job}\t{step}")
        case ["run", job, out] if of_rows(job) and not rows.is_copy(REPO): sys.exit(run_in_copy(job, out))
        case ["run", job, out]: run(job, out)
        case ["pack", job, out, archive]: pack(job, out, archive)
        case ["unpack", archive, out, *sum] if len(sum) < 2: unpack_or_fetch(archive, out, *sum)
        case ["earlier", job, folder]: earlier(job, folder)
        case ["lists", side, at]: print(json.dumps(lists(side, at)))
        case ["verdict", parts, folder, needs]: verdict(asked(parts), folder, needs)
        case _: sys.exit(__doc__)


if __name__ == "__main__": main()
