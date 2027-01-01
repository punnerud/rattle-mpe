#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""wrong_examples.py COMPILER OUT: shows that AnTT's soundness fixes are in the checker that judges, the one linked
into COMPILER. Needs $ANTT (the arm64 proofs' scripts ask for it) and Python 3.

The examples are those of the fixes' own tests, read from antt/crates/: they came from rattle-foundation/rattle
(https://github.com/rattle-foundation/rattle), Apache-2.0; antt/NOTICE.md names each commit and its author. Each is
written as the lemma files of a small crate and checked by `contracts`, over the base layer of the logic. All 28 have
to come out as below, each refusal with its message. Ends with 0 where they do, and with 1 where one doesn't.

    FIXED (6)    wrong, and a compiler without the fixes accepts it: E269 (a covered operator), R89 (a dropped fixity)
    TRUE (6)     right, and accepted: a refusal would mean the case no longer reaches the checker
    WRONG (5)    wrong, and refused without the fixes too; four of them then with another message
    NOT REACHED (11)  refused by a rule of the compiler's own before the fix is reached, so they show nothing about it:
                 9 name a `mod` block, which the compiler refuses in any file (E302's six, three of E269's), and
                 2 of C104 declare an axiom, which each module of a crate is refused for by itself

Not run, as no source text reaches them: C125 (antt's own cache of parts), numbers with more bits than fit and the
memo of opened faces (binary frames and files; only AnTT's Rust tests reach them). The NAME=PATH fix is the compiler's
own, with its test in compiler/driver/tests/src/equals.rt."""
import os, re, subprocess, sys
sys.dont_write_bytecode = True
if len(sys.argv) != 3 or sys.argv[1].startswith("-"): sys.exit("usage: ANTT=... wrong_examples.py COMPILER OUT")
COMPILER, OUT = (os.path.realpath(a) for a in sys.argv[1:])
REPO = os.path.realpath(os.path.dirname(os.path.realpath(__file__)) + "/../../..")
os.environ["RATTLE"] = COMPILER
os.environ.setdefault("THREADS", "2")


def unescaped(raw, plain):
    """A Rust string: raw, or with the escapes that these tests use."""
    if raw is not None: return raw
    return re.sub(r"\\\n[ \t]*", "", plain).replace("\\n", "\n").replace('\\"', '"')


STRING = r'(?:r#"(.*?)"#|(?:format!\(\s*)?"((?:[^"\\]|\\.)*)")'


def read(path):
    """A test file's constants, and by test function its `let` strings."""
    src = open(f"{REPO}/antt/crates/{path}").read()
    consts = {m[1]: unescaped(m[2], m[3]) for m in re.finditer(r"const (\w+): &str = " + STRING + r"\s*;", src, re.S)}
    parts = re.split(r"\n#\[test\]\nfn (\w+)", src)
    tests = {parts[i]: {m[1]: unescaped(m[2], m[3]) for m in re.finditer(r"let (\w+) = " + STRING, parts[i + 1], re.S)}
             for i in range(1, len(parts), 2)}
    return consts, tests


COVERED, NOT_DECLARED = "which covers the module's", "which is not declared in this block"
OWN_FILE, AXIOM = "this module needs a file of its own", "this rests on the axiom"
MISMATCH = "but this has type"


def cases():
    """(name, class, message or None, modules)."""
    out = []
    def add(name, kind, message, modules): out.append((name, kind, message, modules))

    c, _ = read("antt/tests/cli_covered_module_operator.rs")
    def cli(test): return {"Base": c["BASE"], "T": c["TYPE"], "M": c["MODULE"], "Test": test}
    pre = c["PREAMBLE"]
    add("e269-infix", "FIXED", COVERED, cli(f"use lib.M\n{pre}\npub claim : nil ≡ (zero M.∷ nil)\nclaim = refl\n"))
    add("e269-prefix", "WRONG", MISMATCH, cli(f"use lib.M\n{pre}\npub claim : nil ≡ M.◌∷◌ zero nil\nclaim = refl\n"))
    add("e269-renamed", "TRUE", None, cli(f"use lib.M as Other\n{pre}\npub keeps : nil ≡ (zero Other.∷ nil)\nkeeps = refl\n"))

    c, tests = read("antt-elab/tests/shared_type_module_operator.rs")
    modules_of = {"m": "M", "t": "T", "q": "Q", "l": "L", "m2": "M2"}
    kinds = {
        ("record_field", "accepted"): "TRUE", ("record_field", "refused"): "FIXED",
        ("data_constructor", "term_entry"): "WRONG", ("data_constructor", "pattern_entry"): "WRONG",
        ("same_constructor", "entry"): "TRUE",
        ("nested_module", "accepted"): "TRUE", ("nested_module", "refused"): "FIXED",
        ("multi_segment", "accepted_whole"): "TRUE", ("multi_segment", "refused_whole"): "FIXED",
        ("multi_segment", "refused_rooted"): "FIXED",
        ("named_block", "accepted"): "NOT REACHED", ("named_block", "refused_short"): "NOT REACHED",
        ("named_block", "refused_own"): "NOT REACHED",
        ("sibling_postfix", "entry"): "WRONG",
    }
    for (part, entry), kind in kinds.items():
        lets = next(v for name, v in tests.items() if part in name)
        modules = {"Base": c["BASE"], **{m: lets[k] for k, m in modules_of.items() if k in lets}, "Test": lets[entry]}
        message = OWN_FILE if kind == "NOT REACHED" else None if kind == "TRUE" else COVERED
        add(f"e269-{part}-{entry}", kind, message, modules)

    c, tests = read("antt-elab/tests/qualified_operators_behind_package.rs")
    lets = tests["package_keyword_and_escaped_package_block_do_not_collide"]
    first = ("first : Path ℕ ((suc zero «package».lib.X.+ suc zero) package.lib.X.+ (suc zero package.lib.X.+ suc zero)) "
             "(suc (suc zero))\nfirst = λ i. suc (suc zero)\n")
    bad = "bad : Path ℕ (suc zero «package».lib.X.+ suc zero) (suc zero package.lib.X.+ suc zero)\nbad = λ i. zero\n"
    for name, text in (("first", first), ("bad", bad)):
        add(f"e302-{name}", "NOT REACHED", OWN_FILE, {"X": c["X"], "Use": f"{c['HEADER']}{lets['block']}\n{text}"})
    c, tests = read("antt-elab/tests/qualified_operators_in_one_sequence.rs")
    for decl in tests["flat_true_is_admitted_and_flat_false_is_refused"]["text"].replace("{HEADER}{BLOCK}\n", "").split("\n\n"):
        if decl.strip():
            add("e302-" + decl.split()[0], "NOT REACHED", OWN_FILE,
                {"X": c["X"], "Use": f"{c['HEADER']}{c['BLOCK']}\n{decl.strip()}\n"})

    c, tests = read("antt-elab/tests/mutual_block_fixities.rs")
    # The test's harness takes these operators without a fixity of their own; the compiler wants one.
    base = c["BASE"].replace("abbrev pub ◌+◌", "infixl 6 ◌+◌\nabbrev pub ◌+◌").replace("pub data List", "infixr 5 ◌∷◌\npub data List")
    param = c["PARAM_MOD"].replace("abbrev pub ◌⊕◌", "infixl 6 ◌⊕◌\nabbrev pub ◌⊕◌")
    for name, kind, test in (("late-use", "FIXED", "mutual_refuses_fixity_for_operator_brought_by_late_use"),
                             ("header-use", "WRONG", "mutual_refuses_fixity_for_operator_brought_by_header_use"),
                             ("own", "TRUE", "mutual_accepts_own_operator_shared_constructor_and_where_operator")):
        add(f"r89-{name}", kind, None if kind == "TRUE" else NOT_DECLARED,
            {"Base": base, "WithFixity": c["WITH_FIXITY"], "Param": param, "Use": tests[test]["text"]})

    for name, face in (("pub-use-as", "pub use lib.Low as L\n"), ("pub-use", "pub use lib.Low\n")):
        add(f"c104-{name}", "NOT REACHED", AXIOM, {"Low": "axiom pub P : Type 0\n", "Face": face})
    return out


def renamed(text):
    """The tests' library `lib` is the crate's lemmas here, and so is what stands behind `package.`."""
    text = re.sub(r"\bpackage\.lib\.", "package.Rattle.lib.specs.Lemmas.", text)
    return re.sub(r"(?<![\w.»])lib\.(?=[A-Z])", "Rattle.lib.specs.Lemmas.", text)


def base_logic():
    """The base layer of the logic, checked by COMPILER; the words that name it, and the folder that they are from."""
    sys.argv = ["prove.py", OUT]
    sys.path.insert(0, f"{REPO}/rattle/compiler/backend/arm64")
    import prove, layers
    tree = OUT + "/tree"
    prove.lay_out(tree)
    os.chdir(tree + "/rattle")
    proof = prove.Proof(tree, OUT)
    class Stop(Exception): pass
    def check(layer, words, end):
        proof.must(layer, "logic", ["--threads", os.environ["THREADS"], *words], end)
        if layer == "base": raise Stop
    try: proof.logic(check)
    except Stop: pass
    words = layers.words(OUT, "base", *prove.libraries())
    return ["--checked-logic", layers.folder(OUT, "base"), *words], tree + "/rattle", ",".join(prove.LIBRARY)


def check(name, modules, logic, cwd, library):
    """`contracts` of a crate whose lemmas are the modules: (accepted, what it said)."""
    at = f"{OUT}/cases/{name}"
    files = {f"Lemmas/{m}.antt": renamed(text) for m, text in modules.items()}
    files["Lemmas.antt"] = "".join(f"pub mod {m}\n" for m in modules)
    files["Lib.antt"] = "pub mod Lemmas\n"
    words = []
    for file, text in [("../src/lib.rt", "#![dialect(Rust)]\n"), *files.items()]:
        path = os.path.normpath(f"{at}/specs/{file}")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, "w").write(text)
        if file.endswith(".antt"): words += ["--antt", f"{file}={path}"]
    r = subprocess.run([COMPILER, "contracts", "--target", "x86_64-linux", "--library-crates", library, "--crate-name", "lib",
                        "--output", f"{at}/lib.contracts", "--threads", os.environ["THREADS"], *logic, *words,
                        "--untracked", f"{at}/src/lib.rt"], cwd=cwd, capture_output=True, text=True)
    return r.returncode == 0, r.stdout + r.stderr


def main():
    all = cases()
    os.makedirs(OUT, exist_ok=True)
    logic, cwd, library = base_logic()
    wrong = []
    for name, kind, message, modules in all:
        accepted, said = check(name, modules, logic, cwd, library)
        right = accepted if message is None else not accepted and message in said
        print(f"{'ok  ' if right else 'FAIL'} {kind:11} {name}: {'accepted' if accepted else 'refused'}", flush=True)
        if not right:
            wrong.append(name)
            print("\n".join("     " + line for line in said.splitlines()[:8]))
    counts = {kind: sum(c[1] == kind for c in all) for kind in ("FIXED", "TRUE", "WRONG", "NOT REACHED")}
    print(f"{len(all)} examples: {counts}; {len(wrong)} not as expected")
    sys.exit(1 if wrong or len(all) != 28 else 0)


main()
