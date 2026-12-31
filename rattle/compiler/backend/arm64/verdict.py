#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""verdict.py OUT [--wrong] [ROOT...]: the original's verdict over crates of the compiler, as checked for ARM64.

The crate theorems take premises: a binder for each hidden part of an imported type, and, inside their conclusions, what they
import (`CrateIsProved contents imports exports`). The original meets them with a verdict over the compiler. Here a ROOT is an
empty program whose dependencies are the crates of ROOTS, so the verdict links every crate below them and finds each premise
in the crates that own the types and export the functions. Without a ROOT it takes all.

What an accepted verdict says is limited, and it is the original's limit too. The verdict checks that every premise of every
crate theorem below the root is met. Its own statement is about the empty `main`: it doesn't name what the crates export, and
their theorems keep their premises. Crates that are checked in part (left_out.tsv) stay checked in part, and are named.

--wrong then tries WRONG one at a time, and the verdict has to refuse each at the premise that it names: one about an import
that its owner doesn't prove, and one about a hidden field that no crate supplies. The control is the accepted verdict.
A claim of another build can't be tried here: the verdict refuses it before it looks at a premise.

It takes prove.py's settings. With RATTLE_STORE it is for daily work, as quick.py: steps come from the store, it is no full
check and it ends with 10. Without one it runs every step and ends with 0. A refusal gives 1. --mir: no code is made."""
import importlib.util, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.realpath(__file__))
# Each root with the crates that its program depends on. `builds` covers the two builds above the baseline's: `mac_followed`
# brings `mac_quick`, `mac_optimized`, `mac_objects` and `arm64_darwin`, and only `chosen` of the three scripts' crates isn't below it.
# `front` is the front end, and `prover` the front end with the prover and the driver and the crates of the command line that
# rest on no file left out. Neither is the compiler: `backend`, and `rattle` over it, are in no root (UNCHECKED.md).
FRONT = ["lower", "borrowck", "elaborate", "interpreter", "engine", "files", "field_order"]
ROOTS = {"objects": ["mac_objects"], "builds": ["mac_followed", "chosen"], "front": FRONT,
         "prover": [*FRONT, "prover", "driver", "cli", "antt", "known_logic"]}
# Crates whose foreign contracts the verdict may assume, as the original's cli/rattle does (`axioms` in its BUILD.bazel).
FOREIGN = ["antt"]
# The sources that the build computes, which GENERATED has, as ci-proofs' build.sh leaves it.
COMPUTED = ["compiler/cli/source-hash", "compiler/proving/logic-hashes"]
# (name, the root that shows it, the owner, what is made wrong, and what the refusal has to say). With words, the owner's theorem
# is made again with them, so it proves less, and its contracts stay, so that all theorems are of one build. With none, the
# owner's theorem is linked after all others, so that crates which take premises about its types come before it.
WRONG = [
    ("an import that its owner does not prove", "objects", "runtime", ["--only", "object"],
     "needs `runtime::config::impl-RuntimeConfig::new`, which is foreign or which its crate's theorem leaves out"),
    ("a hidden field's premise that no crate before supplies", "objects", "recipes", None, "few-Few-read-Hidden"),
]


def load(out):
    """quick/prove.py as a module. It adds its crates and its libraries to prove.py's, which it gives as `its.prove`."""
    if "quick_prove" in sys.modules: return sys.modules["quick_prove"]  # loading it again would add its libraries again
    os.environ.setdefault("RATTLE", "/none"); os.environ.setdefault("ANTT", "/none")
    if HERE not in sys.path: sys.path.insert(0, HERE)
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("quick_prove", HERE + "/quick/prove.py")
    its = importlib.util.module_from_spec(spec)
    old, sys.argv = sys.argv, ["prove.py", out]
    try: spec.loader.exec_module(its)
    finally: sys.argv = old
    sys.modules["quick_prove"] = its
    its.prove.below.cache_clear()
    add_crates(its.prove)
    return its


def graph(prove, top="compiler/cli/rattle"):
    """Each crate below `top`, as its BUILD.bazel has it: the name, the folder and what it depends on."""
    found = {"core": ["library/core"]}
    def add(label):
        folder, _, name = label.partition(":")
        name = name or folder.split("/")[-1]
        if name in found: return name
        with open(f"{prove.REPO}/rattle/{folder}/BUILD.bazel") as f: rules = re.split(r"\n(?=rattle_(?:library|binary)\()", f.read())
        rule, = [r for r in rules if re.search(rf'\n    name = "{name}",', r)]
        deps = re.search(r"\n    deps = \[(.*?)\]", rule, re.S)
        its = [add(d) for d in re.findall(r'"//([^"]+)"', deps[1])] if deps else []
        found[name] = [folder, "core", *(d for d in its if d != "core")]
        return name
    add(top)
    return found


def add_crates(prove):
    """Gives prove.py the crates below the roots that no script lists, from their build files. One that a script lists stays
    as it is there."""
    found = graph(prove)
    def add(name):
        if name in prove.CRATES: return
        folder, *deps = found[name]
        for d in deps: add(d)
        prove.CRATES[name] = [("build/" if folder in COMPUTED else "") + folder, *deps]
    for name in (n for names in ROOTS.values() for n in names): add(name)
    prove.below.cache_clear()


def name_of(root): return "empty_over_" + root


def crates(prove, root):
    """The crates that the verdict of `root` links, each after those that it depends on. The empty program is the last."""
    name = name_of(root)
    prove.CRATES[name] = ["verdict_roots/" + name, "core", "std", *ROOTS[root]]
    prove.below.cache_clear()
    return prove.below(name) + [name]


def lay_out(its, tree, roots):
    """quick/prove.py's tree, and in it the empty programs."""
    its.lay_out_all(tree)  # which removes what else was in the tree
    needed = {its.prove.CRATES[c][0] for root in roots for c in crates(its.prove, root)[:-1]}
    for folder in COMPUTED:
        if "build/" + folder not in needed: continue
        generated = os.environ.get("GENERATED")
        if not generated: raise its.prove.Surprise(f"GENERATED has to name the folder with the sources that the build computes, for {folder}")
        at = f"{tree}/rattle/build/{folder}"
        os.makedirs(at, exist_ok=True)
        os.symlink(os.path.realpath(f"{generated}/{folder}/src"), at + "/src")
        os.symlink(f"{its.prove.REPO}/rattle/{folder}/BUILD.bazel", at + "/BUILD.bazel")
    for root in roots:
        at = f"{tree}/rattle/{its.prove.CRATES[crates(its.prove, root)[-1]][0]}/src"
        os.makedirs(at, exist_ok=True)
        # For the target of every step: `mac_followed` and `arm64_darwin` support no other.
        with open(at + "/lib.rt", "w") as f: f.write('#![targets("x86_64-linux")]\n\npub fn main() {}\n')


def options(prove, crate):
    """What a library's BUILD.bazel asks of its theorem: the depth of types, the modules that stay unproved, and slicing."""
    with open(f"{prove.REPO}/rattle/{prove.CRATES[crate][0].removeprefix('build/')}/BUILD.bazel") as f: build = f.read()
    depth = re.search(r"needs_type_depth = (\d+)", build)
    unproved = re.search(r"\n    unproved = \[(.*?)\]", build, re.S)
    if re.search(r"\n    axioms = ", build): raise prove.Surprise(f"{crate} assumes axioms, which this verdict doesn't allow")
    return (["--max-type-depth", depth[1]] if depth else [],
            [w for m in re.findall(r'"([^"]+)"', unproved[1] if unproved else "") for w in ("--unproved-module", m)],
            "sliced = True" in build)


def is_empty_program(crate): return crate.startswith(name_of(""))


def steps_of(prove, crate):
    """The steps that `build` runs for the crate, by name."""
    typed = is_empty_program(crate) or crate in prove.LIBRARY and options(prove, crate)[2]
    return ["interface", "codegen-interface", *([] if is_empty_program(crate) else ["contracts"]), "theorem", *([] if typed else ["typing"])]


def contracts(proof, prove, crate):
    if is_empty_program(crate): return
    code, said = proof.contracts(crate)
    if code: raise prove.Surprise(f"{crate} contracts was refused:\n{said[:6000]}")


def theorem(proof, prove, crate):
    empty = is_empty_program(crate)
    if not empty and crate not in prove.LIBRARY: return proof.theorem(crate)  # with `typing` after it
    depth, unproved, sliced = ([], [], False) if empty else options(prove, crate)
    own = [] if empty else ["--contracts", f"{proof.out}/{crate}.contracts"]
    proof.must(crate, "theorem", [*depth, *unproved, *proof.words(crate), *own, *proof.antt(crate, "proofs", ""),
                                  *(["--sliced"] if sliced else []), "--untracked", proof.source(crate)], crate + ".theorem")
    if not empty and not sliced: proof.typing(crate)  # a slice's typing is checked again by the verdict


def build(proof, prove, layers, order, done=()):
    """The interfaces, contracts and theorems of `order`, but not of those in `done`, which have to be there. Up to prove.JOBS
    crates at once, and only one theorem, as theorems take the most memory."""
    for crate in done:
        if not os.path.exists(f"{proof.out}/{crate}.theorem"): raise prove.Surprise(f"there is no {crate}.theorem from before")
    todo, tasks, last = [c for c in order if c not in done], [], []
    for c in todo:
        below = [d for d in prove.below(c) if d not in done]
        tasks.append((c + " interface", [d + " interface" for d in below], lambda c=c: proof.interface(c)))
        tasks.append((c + " contracts", [c + " interface", *(d + " contracts" for d in below)], lambda c=c: contracts(proof, prove, c)))
        tasks.append((c + " theorem", [c + " contracts", *last], lambda c=c: theorem(proof, prove, c)))
        last = [c + " theorem"]
    layers.together(tasks, prove.JOBS)


def top_layer(proof, prove, layers, order):
    top = 0
    for c in order:
        about_arm64 = any(prove.CRATES[d][0].startswith(prove.A) or proof.reads_model(d) for d in prove.below(c) + [c])
        layer = layers.layer_of(c, prove.LIBRARY, f"{proof.src}/{prove.CRATES[c][0]}/BUILD.bazel", about_arm64)
        top = max(top, layers.LAYERS.index(layer))
    return layers.LAYERS[top]


def launch(words, cwd, said):
    """Runs the verdict's process, with what it says in the file `said`. Gives its exit code, that text, and what it used."""
    with open(said, "w+") as f:
        run = subprocess.Popen(words, cwd=cwd, stdout=f, stderr=subprocess.STDOUT)
        _, status, used = os.wait4(run.pid, 0)
        run.returncode = os.waitstatus_to_exitcode(status)
        f.seek(0)
        return run.returncode, f.read(), used


def verdict(proof, prove, layers, root, order=None):
    """Runs the verdict over what `build` left in proof.out, linking in `order`. Gives its exit code, what it said, its seconds and
    what it used."""
    order = order or crates(prove, root)
    top = top_layer(proof, prove, layers, order)
    theorems = [f"{proof.out}/{c}.theorem" for c in order]
    if known := getattr(proof, "known", None):  # results from a store are put in place only where a step reads them
        for path in [*theorems, layers.folder(proof.out, top)]:
            for p in [path, *(os.path.dirname(path) + "/" + n for n in known.beside(path))]: known.put(p)
    name = name_of(root)
    words = prove.words_of(proof.out, name, "verdict", [
        "--mir", "--checked-logic", layers.folder(proof.out, top), *layers.words(proof.out, top, *prove.libraries()),
        *(w for c in FOREIGN if c in order for w in ("--axiom", c)), "--threads", prove.THREADS, *theorems], name + ".verdict")
    start = time.time()
    code, text, used = launch([prove.RATTLE, *words], proof.src, f"{proof.out}/{name}.said")
    return code, text, time.time() - start, used


def gigabytes(used): return used.ru_maxrss * (1 if sys.platform == "darwin" else 1024) / 2**30


def accept(proof, prove, layers, root, done=(), note=lambda name, code, seconds, used: None):
    """Makes what the verdict of `root` reads, and runs it. `note` gets what the verdict's process took."""
    order = crates(prove, root)
    build(proof, prove, layers, order, done)
    code, said, seconds, used = verdict(proof, prove, layers, root)
    note(f"{name_of(root)} verdict", code, seconds, used)
    if code: raise prove.Surprise(f"the verdict over {' and '.join(ROOTS[root])} was refused:\n{said[:20000]}")
    part = [c for c in order[:-1] if prove.left_out(proof.tree, c)]
    print(f"accepted: the verdict over {' and '.join(ROOTS[root])}: the premises of the theorems of {len(order) - 1} crates are met"
          f" ({seconds:.0f} s, {gigabytes(used):.1f} GB)."
          + (f" Checked in part, as their theorems are: {', '.join(part)}." if part else ""), flush=True)


def one_wrong(tree, proof, prove, layers, variant, accepted_in):
    """Tries one of WRONG on links to what was accepted in `accepted_in`, and sees the verdict refuse it at what it names."""
    name, root, owner, words, wanted = variant
    keep = prove.OUT + "/verdict-wrong"
    shutil.rmtree(keep, ignore_errors=True)
    os.makedirs(keep)
    if known := getattr(proof, "known", None):  # the owner's step reads what is below, without the store
        for path in list(known.outputs): known.put(path)
    made = [] if words is None else [owner + ".theorem", owner + ".theorem.cache"]
    for item in os.listdir(accepted_in):
        if item not in made and item.split(".")[0] != name_of(root): os.symlink(f"{accepted_in}/{item}", f"{keep}/{item}")
    for end in ("interface", "codegen-interface", "theorem", "theorem.cache"):  # the empty program's, which the verdict reads
        at = f"{accepted_in}/{name_of(root)}.{end}"
        if os.path.exists(at): os.symlink(at, f"{keep}/{name_of(root)}.{end}")
    try:
        wrong, order = prove.Proof(tree, keep), crates(prove, root)
        if words is None:
            order.remove(owner)
            order.insert(len(order) - 1, owner)
        else:
            wrong.must(owner, "theorem", [*words, *wrong.words(owner), "--contracts", f"{keep}/{owner}.contracts",
                                          *wrong.antt(owner, "proofs", ""), "--untracked", wrong.source(owner)], owner + ".theorem")
        code, said, _, _ = verdict(wrong, prove, layers, root, order)
        if not code: raise prove.Surprise(f"{name}: the verdict accepted it")
        if wanted not in said: raise prove.Surprise(f"{name}: refused, but not at {wanted}:\n{said[:6000]}")
        print(f"refused: {name}:\n" + said[:1200], flush=True)
    finally:
        shutil.rmtree(keep, ignore_errors=True)


def main():
    words = sys.argv[1:]
    wrong = "--wrong" in words
    if wrong: words.remove("--wrong")
    if not words or words[0].startswith("-") or set(words[1:]) - set(ROOTS):
        sys.exit(f"usage: verdict.py OUT [--wrong] [ROOT...], with ROOT one of {', '.join(ROOTS)}")
    out, roots = os.path.realpath(words[0]), words[1:] or list(ROOTS)
    store = os.environ.get("RATTLE_STORE")
    if store:  # quick.py's Quick, which reads its arguments as it is loaded
        os.environ.setdefault("THREADS", "2")
        sys.argv = ["quick.py", out]
        sys.path.insert(0, HERE)
        import quick
    its = load(out)
    prove, layers = its.prove, its.layers
    if store and os.path.basename(prove.RATTLE) == "rattle-store.py": prove.RATTLE = os.path.realpath(os.environ["RATTLE_REAL"])
    os.makedirs(out, exist_ok=True)
    tree = out + "/verdict-tree"
    lay_out(its, tree, roots)
    if store: proof = quick.Quick(tree, out + "/verdict", os.path.realpath(store))
    else:
        shutil.rmtree(out + "/verdict", ignore_errors=True)
        proof = prove.Proof(tree, out + "/verdict")
    proof.logic(proof.layer) if store else proof.logic()
    for root in roots:
        accept(proof, prove, layers, root)
        if not wrong: continue
        for variant in WRONG:
            if variant[1] == root: one_wrong(tree, proof, prove, layers, variant, proof.out)
    print("This says that the premises are met, not more: the verdict's own statement is about an empty `main`, and the crate "
          "theorems keep their premises." + (" Results came from a store: it is no full check." if store else ""))
    sys.exit(10 if store else 0)


if __name__ == "__main__":
    try: main()
    except Exception as e:
        if type(e).__name__ != "Surprise": raise
        sys.exit(f"FAILED: {e}")
