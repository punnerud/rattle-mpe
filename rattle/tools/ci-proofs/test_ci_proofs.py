#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""test_ci_proofs.py: the jobs together run what check.sh runs, and the verdict lets nothing missing through.

It takes a stand-in for the compiler, so it needs no prover and checks no proof. The stand-in accepts every step, but for the
wrong variants, which it refuses where prove.py asks for that. Then the commands of `prove.py OUT --slow` are compared
with those of the jobs, word for word."""
import ast, collections, concurrent.futures, contextlib, functools, io, json, os, re, subprocess, sys, tempfile, time, types, unittest, unittest.mock
sys.dont_write_bytecode = True
# The workflow sets these for all of its steps, and ci_proofs.py reads the first two when it is loaded. A test chooses its mode itself.
for name in ("PUT_TOGETHER", "FROM_NOTHING", "DAILY", "REUSE", "GITHUB_STEP_SUMMARY"): os.environ.pop(name, None)
import ci_proofs, pin, tools

os.environ |= {"COMMIT": "c" * 40, "RUN": "1"}
for name in ("RATTLE_STORE", "RATTLE_REAL", "COPY_LAYERS"): os.environ.pop(name, None)  # ci_proofs.py stops at these, and whoever runs this may use a store
MAC_ONLY = "hardware"


def text_of(path):
    with open(path) as f: return f.read()


def put(path, text=""):
    with open(path, "w") as f: f.write(text)


def stand_in(prove, seen, out):
    """prove.py's `run`, without a compiler."""
    now = {}  # what `differs` has found for the step at hand: `run` empties it, as only the script changes the tree
    source = functools.cache(text_of)  # for the repository's own files, which nothing here changes
    def differs(tree, file):
        """The changed copy that is in the tree in place of a link, or nothing."""
        if (tree, file) not in now: now[tree, file] = copy_of(tree, file)
        return now[tree, file]
    def copy_of(tree, file):
        at = os.path.normpath(f"{tree}/{file[5:] if file.startswith('over/') else prove.A + file}")
        return text_of(at) if os.path.exists(at) and os.path.realpath(at).startswith(os.path.realpath(tree) + "/") else ""
    def edited(file, pairs):
        text = text_of(f"{prove.HERE}/{file}")
        for old, new in pairs: text = text.replace(old, new)
        return text
    def has_steps(tree, edits):
        """Whether the tree has these edits, made one after another."""
        texts = {}
        if not all(differs(tree, file) for file, *_ in edits): return False
        for file, old, new in edits: texts[file] = (texts.get(file) or source(f"{prove.HERE}/{file}")).replace(old, new)
        return all(differs(tree, file) == text for file, text in texts.items())
    def has_edits(tree, edits, count=-1):
        """Whether the tree has these edits, each with its file, and in all of those files no more."""
        texts = {}
        if not all(differs(tree, "over/" + file) for file, *_ in edits): return False
        for file, old, new in edits:
            own = f"{prove.HERE}/over/{file}"
            text = texts.get(file) or source(own if os.path.exists(own) else f"{prove.REPO}/rattle/{file}")
            texts[file] = text.replace(old, new, count)
        return all(differs(tree, "over/" + file) == text for file, text in texts.items())
    def in_lemma(tree, claim, edits, crate=None):
        """An error past the statement of the lemma, where refused.py lets it count."""
        its = prove.refused
        def at(path):
            text = text_of(path)
            for n in range(1, text.count("\n") + 2):
                # In a source file it counts a contract only by these words.
                said = f"`{claim}` has goals that its tactic doesn't prove" if path.endswith(".rt") else "the goal fails"
                if its.named_at(text, n) == claim and not its.in_signature(text, n, claim): return f"error: {said}\n --> {os.path.relpath(path, tree)}:{n}:1"
        changed = [os.path.normpath(f"{tree}/{file[5:] if file.startswith('over/') else prove.A + file}") for file in dict.fromkeys(f for f, *_ in edits)]
        # Else in another file of the same crate: its folders are src, specs, lemmas and proofs.
        crates = dict.fromkeys(re.sub(r"/(src|specs|lemmas|proofs)/.*", "", path) for path in changed)
        if crate: crates[f"{tree}/{prove.CRATES[crate][0]}"] = None  # and the one that refuses it, which may only use what is changed
        near = [f"{f}/{n}" for c in crates for f, folders, names in os.walk(c, followlinks=True) if not folders.sort() for n in sorted(names) if n.endswith((".antt", ".rt"))]
        return next(filter(None, map(at, [*changed, *near])), None) or f"error: no lemma {claim} is in the crates that the variant changes"
    def answer(tree, crate, step):
        said = answered(tree, crate, step)
        if not said or said.startswith("error:") or "\nerror:" in said: return said
        # refused.py reads why a step was refused, so the text has to be one that counts.
        place = re.search(r"--> (\S+)", said)
        return f"error: the goal fails, {' '.join(said.split())}\n --> {place[1] if place else 'x/another/Claim.antt'}:1:1\n"
    def answered(tree, crate, step):
        for _, its, claim in prove.EVERY_THEOREM:
            if isinstance(its, tuple) and has_steps(tree, its[1]): return in_lemma(tree, claim, its[1], crate) if claim and f"{crate} {step}" == its[0][-1] else ""
        text = differs(tree, prove.ENCODING)
        if text and (crate, step) == ("arm64_theory", "contracts"):
            # A control changes the same word as a wrong one, and more besides. So the one with most changes is meant.
            its = []
            for name, old, new, module in prove.EVERY_WORD:
                edits = {}
                for file, a, b in [(prove.ENCODING, old, new), *getattr(prove, "ALONG", {}).get(name, [])]: edits.setdefault(file, []).append((a, b))
                if all(differs(tree, file) == edited(file, pairs) for file, pairs in edits.items()): its.append((len(edits), module))
            module = max(its, key=lambda it: it[0])[1] if its else None
            if module: return f"--> x/arm64/theory/lemmas/{module}.antt"
        if differs(tree, prove.EXECUTE) and (crate, step) == ("arm64_theory", "contracts"):
            if hasattr(prove, "MODEL_CLAIMS"): return "\n".join(in_lemma(tree, prove.MODEL_CLAIMS[name], [(f"theory/lemmas/{m}.antt",)]) for name, *_, m in prove.WRONG_MODEL)
            return "\n".join(f"--> x/arm64/theory/lemmas/{m}.antt" for *_, m in prove.WRONG_MODEL)
        if (text := differs(tree, prove.WRITER)) and (crate, step) == ("assembler", "theorem"):
            own = [why for _, old, new, why in getattr(prove, "WRONG_WRITER", ()) if text == edited(prove.WRITER, [(old, new)])]
            return f"assembler-impl-Assembler-{own[0]}-returns" if own else "assembler-not_loadable"
        if differs(tree, prove.FIELDS) and (crate, step) == ("object", "contracts"): return "--> x/object/lemmas/Stubs.antt"
        if differs(tree, prove.REFERENCES) and (crate, step) == ("assembler", "contracts"): return "--> x/assembler/lemmas/Symbols.antt"
        if hasattr(prove, "LINES") and differs(tree, prove.LINES) and (crate, step) == ("tables", "theorem"): return "line-add-returns\nfound 1 error"
        if (crate, step) == ("first_value", "typing") and "pos 1" in text_of(f"{tree}/{prove.CRATES[crate][0]}/proofs/Invariants.antt"):
            return "COUNT doesn't have the type and first value"
        if (crate, step) == ("arm64_theorems", "contracts"):
            for file in ["theorems/lemmas/" + f for f in os.listdir(f"{prove.HERE}/theorems/lemmas")]:
                text = differs(tree, file)
                if not text: continue
                module = next((m for _, edits, m in getattr(prove, "WRONG_RACES", ())
                               if all(a in text_of(f"{prove.HERE}/{file}") for a, _ in edits) and text == edited(file, edits)), None)
                if module: return f"--> x/arm64/theorems/lemmas/{module}.antt"
        for _, file, edits, module in getattr(prove, "WRONG_MACOS", ()):
            # A lemma of the theorems is refused by its own crate, and one of darwin by darwin.
            theirs = module and os.path.isfile(f"{prove.HERE}/theorems/lemmas/{module}.antt")
            own = ("arm64_theorems", "theorems") if theirs else ("arm64_darwin", "darwin")
            if module and (crate, step) == (own[0], "contracts") and differs(tree, file) == edited(file, edits): return f"--> x/arm64/{own[1]}/lemmas/{module}.antt"
        if (crate, step) == ("arm64_darwin", "contracts"):
            for _, file, edits, module in prove.EVERY_ROUTINE:
                at = os.path.normpath(f"darwin/lemmas/{file}.antt")
                if differs(tree, at) == edited(at, edits) and module: return f"--> x/arm64/darwin/lemmas/{module}.antt"
        if hasattr(prove, "WRONG_LIMITS"):
            if differs(tree, prove.FORMS[2]) and (crate, step) == ("arm64_processor", "contracts"): return f"--> x/arm64/{prove.FORMS[2]}"
            if (text := differs(tree, prove.ENCODER)) and (crate, step) == ("assembler", "theorem"):
                why, = [why for _, old, new, why in prove.WRONG_ENCODER if text == edited(prove.ENCODER, [(old, new)])]
                if why: return f"assembler-{why}-returns"
        if hasattr(prove, "WRONG_PROGRAMS") and crate == "codegen":
            for _, file, edits, module in prove.WRONG_PROGRAMS:
                if step == "contracts" and module and differs(tree, file) == edited(file, edits): return f"--> x/codegen/lemmas/{module}.antt"
            if step == "theorem":  # each row of the code alone
                for _, file, old, new, _, claim in prove.WRONG_CODE:
                    if differs(tree, file) == edited(file, [(old, new)]): return f"\nerror: the goal fails, {claim}\n --> x/another/Claim.antt:1:1"
        for _, its, file, old, new, why in getattr(prove, "WRONG_ROUTINES", ()):
            if why and (crate, step) == (its, "theorem") and differs(tree, file) == edited(file, [(old, new)]): return f"error: the goal fails, {why}\n --> x/another/Claim.antt:1:1"
        # One variant may hold all of another's changes, and more besides. So the one with most changes is meant, and it may be one that has to be accepted.
        fits = [(len(old) if isinstance(old, list) else 1, where) for _, file, old, new, where, *_ in prove.O3_WRONG
                if (has_edits(tree, old) if isinstance(old, list) else has_edits(tree, [(file, old, new)], 1))]
        if fits and not max(fits, key=lambda it: it[0])[1]: return ""
        for _, file, old, new, where, *lemma in prove.O3_WRONG:
            if where == f"{crate} {step}" and (has_edits(tree, [(file, old, new)], 1) if isinstance(old, str) else has_edits(tree, old)):
                if lemma and lemma[0]: return in_lemma(tree, lemma[0], [(f"over/{f}", *_) for f, *_ in ([(file, old, new)] if isinstance(old, str) else old)])
                return "error: the goal fails\n --> x/another/Claim.antt:1:1"
        for edits, want in prove.QUICK_WRONG:
            if want and want[:2] == (crate, step) and has_edits(tree, edits): return f"error: the goal fails\n --> x/another/{want[2]}.antt:1:1"
    prove.EVERY_WORD, prove.EVERY_THEOREM = list(prove.WRONG_WORDS), list(prove.WRONG_THEOREMS)
    prove.EVERY_ROUTINE = list(getattr(prove, "WRONG_SYSTEM", ()))
    def check_library(folder):
        for file, _, old, new, module, *_ in getattr(prove, "WRONG_THREADS", ()):
            if module and text_of(f"{folder}/src/{file}.antt") == text_of(f"{prove.REPO}/{prove.REFINEMENT}/threads/src/{file}.antt").replace(old, new):
                return 1, (f"error: the goal fails\n --> {folder}/src/{module}.antt:1:1\n"
                           + "".join(f"threads/src/{m}.antt: 3 declaration(s) admitted, 1 rejected\n" for m in (module, "Proofs/Theorem")))
        return 0, ""
    prove.check_library = check_library
    def run(words, cwd):
        step, crate = words[1], words[words.index("--crate-name") + 1]
        seen.append(tuple(w.replace(out, "OUT") for w in words[1:]))
        now.clear()
        said = answer(cwd, crate, step)
        if said: return 1, said
        to = words[words.index("--output") + 1]
        if step == "logic": os.makedirs(to, exist_ok=True)
        else: put(to)
        return 0, ""
    return run


def stand_in_verdict(seen, out):
    """The verdict's process, which verdict.py starts itself. It refuses a wrong variant at what the variant names, unless ACCEPTS_ALL."""
    import verdict
    def launch(words, cwd, said):
        seen.append(tuple(w.replace(out, "OUT") for w in words[1:]))
        refused = "verdict-wrong" in said and not os.environ.get("ACCEPTS_ALL")
        used = types.SimpleNamespace(ru_maxrss=1, ru_utime=0, ru_stime=0)
        return int(refused), " ".join(variant[-1] for variant in verdict.WRONG) if refused else "", used
    verdict.launch = launch


def play(what, out):
    """In a process of its own: check.sh's script (`whole`) or a job, with the stand-in. Prints its commands and lines."""
    prove = ci_proofs.load(out)
    prove.O3_WRONG, prove.QUICK_WRONG = [], []
    part = what.split("-")[0]
    if part in ci_proofs.SCRIPTS:
        its = ci_proofs.load_script(part, out)
        ci_proofs.load_script = lambda *_: its
        if part == "o3": prove.O3_WRONG = its.WRONG
        else: prove.QUICK_WRONG = [(its.edits_of(v), its.refused_by(v)) for v in its.WRONG]
    prove.parts.RECORD = os.environ.get("RECORD", prove.parts.RECORD)
    seen, said = [], io.StringIO()
    run = stand_in(prove, seen, os.path.realpath(out))
    def note(result, note=lambda *_: None, kept=None):
        def noted(words, cwd):
            code, text = run(words, cwd)
            note(words[words.index("--crate-name") + 1], words[1], code)
            return code, text
        return noted
    ci_proofs.measured, prove.run = note, run
    if part == "verdicts": stand_in_verdict(seen, os.path.realpath(out))
    class Told: returncode, stdout = 1, ""
    prove.compare = lambda model, seed, count, *more: (count - 1, Told) if model.startswith(prove.OUT) else (count, type("Agrees", (), {"returncode": 0, "stdout": ""}))
    def order(tree=None, proof=None):  # it starts a script of its own, which has no use for a stand-in
        for name, *_, where in prove.WRONG_ORDER: print(f"refused in {where}: {name}")
        return len(prove.WRONG_ORDER)
    if hasattr(prove, "WRONG_ORDER"): prove.order = order
    def wrong_steps(tree, proof):  # it reads each function's own refusal, which a stand-in for the compiler can't give
        for _, goal, *_ in prove.WRONG_STEPS: print(f"refused in runtime: a wrong step in {goal}")
        return len(prove.WRONG_STEPS)
    if hasattr(prove, "WRONG_STEPS"): prove.wrong_steps = wrong_steps
    with contextlib.redirect_stdout(said):
        if what == "whole":
            sys.argv = ["prove.py", out, "--slow"]
            prove.main()
            if sys.platform != "darwin": prove.hardware(); prove.wrong_model(True)
        elif what.endswith("-whole"):
            (its if part == "o3" else its.performs).WORDS = ["prove.py", out, "--wrong"]
            its.main()
        else:
            if what == MAC_ONLY:
                sys.platform = "darwin"; os.uname = lambda: type("Mac", (), {"machine": "arm64"})
                own = ci_proofs.own_checks  # it needs cargo and a real Mac
                own.run_memory = lambda result: [result.step(name) for name in (own.NUMBERS, own.MEMORY)]
                own.run_guarded_alone = lambda result: result.step(own.ALONE)
            ci_proofs.run(what, out)
    lines = [l for l in said.getvalue().splitlines() if re.match(r"accepted: control|refused |the model agrees", l)]
    print(json.dumps([seen, lines]))


def shared_of(kind, out, mode):
    """In a process of its own: what the ground job's `share` gives each job of a list, as that job reads it. `full` is a run from nothing, and
    `daily` one where every third row can't be taken from an earlier run and the others can."""
    part = kind.split("-")[0]
    prove = ci_proofs.load(out)
    its = ci_proofs.load_script(part, out) if part in ci_proofs.SCRIPTS else None
    if its: ci_proofs.load_script = lambda *_: its
    of = ci_proofs.Rows(kind, its.prove if its else prove, its)
    names = of.names()
    os.environ["RUN"], os.environ["EARLIER_ROWS"] = "7", out + "/earlier.json"
    put(out + "/earlier.json", json.dumps({kind: {"entries": {n: {} for n in names}, "times": {n: 1 + i % 500 for i, n in enumerate(names)}}}))
    # A ground job may share out two lists, so this goes by each row's own name.
    if mode == "daily": ci_proofs.Rows.refuses = lambda self, row, entry: "changed" if sum(row.encode()) % 3 == 0 else None
    os.makedirs(out + "/proved", exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()) as said:
        ci_proofs.share(ci_proofs.ROWS[kind], its.prove if its else prove, None)
        jobs = [ci_proofs.shared_out(of, f"{kind}-{i + 1}", out) for i in range(ci_proofs.GROUPS[kind])]
    if "::warning::" in said.getvalue(): raise SystemExit(said.getvalue())
    with open(ci_proofs.rows_file(kind, out)) as f: assert len(json.load(f)["assign"]) == ci_proofs.GROUPS[kind]
    print(json.dumps({"names": names, "comment": ci_proofs.COMMENT, "jobs": [mine for mine, *_ in jobs], "sample": [s for *_, s in jobs],
                      "steps": {n: of.steps(n) for n in names}}))


def played(what, out, **more):
    r = subprocess.run([sys.executable, "-B", os.path.realpath(__file__), "play", what, out], capture_output=True, text=True, env={**os.environ, **more})
    if r.returncode: raise AssertionError(f"{what}: {r.stdout[-2000:]}{r.stderr[-6000:]}")
    commands, lines = json.loads(r.stdout.splitlines()[-1])
    return [tuple(c) for c in commands], lines


def stand_in_tools(at):
    """Files with the tools' names. AnTT is asked only for the text of the listings."""
    os.makedirs(at + "/generated/compiler")
    for n in ("rattle", "antt", "antt-core"):
        put(f"{at}/{n}", f"#!/bin/sh\n# {n}\n[ \"$1\" != check ] || {{ echo ' 1 declaration(s) admitted, 0 not'; exit; }}\necho '\"COUNT\"'\n"); os.chmod(f"{at}/{n}", 0o755)
    return {"RATTLE": at + "/rattle", "ANTT": at + "/antt", "GENERATED": at + "/generated"}


def results_of(at): return [json.loads(text_of(f"{at}/{n}")) for n in sorted(os.listdir(at)) if n.endswith(".json") and n != "used.json"]


# The original's lemmas_test.sh needs GNU's find. Apple's has no -printf. On Linux, where the job runs, nothing is skipped.
GNU_FIND = "GNU" in subprocess.run(["find", "--version"], capture_output=True, text=True).stdout
needs_gnu_find = unittest.skipUnless(GNU_FIND or sys.platform == "linux", "lemmas_test.sh needs GNU's find: put it first in PATH to run this")


class Steps(unittest.TestCase):
    def test_the_jobs_run_what_check_sh_runs(self):
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            tools = stand_in_tools(at)
            whole, whole_lines = played("whole", at + "/out", **tools)
            subprocess.run(["rm", "-rf", at + "/out"], check=True)
            ours, lines = [], []
            for job in [*ci_proofs.jobs(["arm64"]), MAC_ONLY]:
                if job == "arm64-model": subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
                c, l = played(job, at + "/out", **tools)
                ours += c; lines += l
            control = [l for l in lines if l == "accepted: control, only a comment"]
            groups = [j for j in ci_proofs.jobs(["arm64"]) if "arm64 control accepted: only a comment" in ci_proofs.fresh("steps", j).splitlines()]
            several = any("a program, only a comment" in s for j in ci_proofs.jobs(["arm64"]) for s in ci_proofs.fresh("steps", j).splitlines())
            self.assertEqual(len(control), len(groups) + several)  # wrong_programs has one of its own, with the same name
            # The control runs once in each group, so its four commands come more often. Nothing else may differ.
            more = collections.Counter(ours) - collections.Counter(whole)
            self.assertEqual(collections.Counter(whole) - collections.Counter(ours), collections.Counter())
            self.assertEqual({(c[0], c[c.index("--crate-name") + 1]) for c in more}, {("contracts", c) for c in ("assembler", "arm64_decoding", "arm64_processor", "arm64_theory")})
            self.assertEqual(sum(more.values()), 4 * (len(groups) - 1))
            names = lambda all: {re.sub(r"^refused by the proofs: .*|^refused in \w+: (?=.*)", "", l) for l in all}
            wanted = {l for l in names(whole_lines) if l}
            self.assertEqual(wanted - names(lines), set())
            print(f"\ncheck.sh --slow runs {len(whole)} commands, and the jobs the same and {sum(more.values())} of the control again")

            # The verdict on these very results, and then on ones with a fault.
            its = results_of(at + "/out")
            want = ci_proofs.expected(["arm64", "hardware"])
            sums = {k: ci_proofs.sum_of(tools[k.upper()]) for k in ("rattle", "antt")}
            needs = {n: {"result": "success"} for n in ("plan", "tool-tests", "build", "arm64-ground", "arm64-theorems", "arm64-wrong", "arm64-model", "hardware")}
            check = lambda results=its, needs=needs, want=want: ci_proofs.faults(want, results, needs, "c" * 40, "1", sums)
            self.assertEqual(check(), [])
            def edited(job, edit):
                copy = json.loads(json.dumps(its))
                edit(next(r for r in copy if r["job"] == job))
                return check(copy)
            step = "arm64 arm64_theory theorem"
            job = next(j for j, s in want.items() if step in s)
            self.assertEqual(edited(job, lambda r: r["steps"].pop(step)), [f"{step} ({job}): missing"])
            self.assertEqual(edited(job, lambda r: r["steps"].update({step: "refused"})), [f"{step} ({job}): refused"])
            # A crate with modules left out has to say so, and one without may not.
            own = next(r for r in its if r["job"] == "arm64-ground")
            record = text_of(ci_proofs.ARM64 + "/left_out.tsv")
            self.assertEqual({f"{c}\t{p}\t{why}" for c, (_, gone) in own["left_out"].items() for p, why in gone.items()}, {l for l in record.splitlines() if l[:1] != "#"})
            count, gone = own["left_out"]["x64_linking"]
            line = next(l for l in record.splitlines() if l.startswith("x64_linking\t"))
            part = "arm64 x64_linking theorem"
            at_job = next(j for j, s in want.items() if part in s)
            self.assertEqual(next(r for r in its if r["job"] == at_job)["steps"][part], f"accepted in part: {count - len(gone)} of {count} modules of x64_linking")
            self.assertIn("and not `accepted in part", edited(at_job, lambda r: r["steps"].update({part: "accepted"}))[0])
            self.assertIn("and not `accepted`", edited(job, lambda r: r["steps"].update({step: "accepted in part: 1 of 2 modules of arm64_theory"}))[0])
            put(at + "/record", record.replace(line, line.replace(".antt", "2.antt", 1)))
            subprocess.run(["rm", "-rf", at + "/out"], check=True)
            with self.assertRaisesRegex(AssertionError, "now left out:  " + re.escape(line)): played("arm64-ground", at + "/out", RECORD=at + "/record", **tools)
            self.assertIn("didn't finish", edited(job, lambda r: r.update(finished=False))[0])
            self.assertIn("a result of commit", edited(job, lambda r: r.update(commit="d" * 40))[0])
            self.assertIn("a result of commit", edited(job, lambda r: r.update(run="2"))[0])
            self.assertIn("which no job of this run made", edited(job, lambda r: r["used"].update(rattle="0" * 64))[0])
            self.assertIn("which no job of this run made", edited(job, lambda r: r["used"].update({"arm64-ground.tar.zst": "0" * 64}))[0])
            self.assertIn("isn't in the list", edited(job, lambda r: r["steps"].update({"arm64 more theorem": "accepted"}))[0])
            self.assertIn(f"{job}: no result at all", check([r for r in its if r["job"] != job]))
            for result in ("failure", "cancelled", "skipped"):
                self.assertEqual(check(needs={**needs, "arm64-theorems": {"result": result}}), [f"job arm64-theorems: {result}"])
            self.assertEqual(check(needs={k: v for k, v in needs.items() if k != "arm64-model"}), ["job arm64-model: the verdict did not wait for it"])
            self.assertEqual(check(needs={**needs, "x86-ground": {"result": "skipped"}}), [])  # a part that wasn't asked for
            self.assertTrue(check([], {}))

    def test_x86_and_a_refusal(self):
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            tools = stand_in_tools(at)
            commands = [c for job in ci_proofs.jobs(["x86"]) if job not in ci_proofs.own_checks.JOBS for c in played(job, at + "/out", JOBS="3" if job == "x86-ground" else "1", THREADS="4", **tools)[0]]
            threads = lambda step: {c[c.index("--threads") + 1] for c in commands if c[0] == step}
            self.assertEqual((threads("logic"), threads("contracts")), ({"4"}, {"2"}))
            named = lambda step: [c[c.index("--crate-name") + 1] for c in commands if c[0] == step]
            self.assertEqual(sorted(named("theorem")), sorted(ci_proofs.X86))
            self.assertEqual(named("typing"), named("theorem"))
            self.assertEqual(len(named("contracts")), len(set(named("contracts"))))
            self.assertLessEqual(set(ci_proofs.X86), set(named("contracts")))
            self.assertFalse(set(ci_proofs.UNPROVED) & set(named("theorem")))
            self.assertLessEqual(set(ci_proofs.UNPROVED), set(named("contracts")))
            self.assertFalse(any(gone for r in results_of(at + "/out") for _, gone in r.get("left_out", {}).values()))
            # The rest of the compiler. Together with X86 it is every theorem_test outside folders of tests, and three crates that have none.
            more = [c for job in ci_proofs.jobs(["x86-all"])[1:] for c in played(job, at + "/out", **tools)[0]]
            proved = [c[c.index("--crate-name") + 1] for c in more if c[0] == "theorem"]
            # Each job reports the steps that the plan has for it. The real jobs take hours, and the verdict comes after all of them.
            self.assertEqual({r["job"]: sorted(r["steps"]) for r in results_of(at + "/out")}, {j: sorted(s) for j, s in ci_proofs.expected(["x86", "x86-all"]).items() if j not in ci_proofs.own_checks.JOBS})
            tested = [label.split(":")[-1] for label in ci_proofs.theorem_tests()[0]]
            self.assertEqual(sorted(proved + [c for c in ci_proofs.X86 if c in tested]), sorted(tested + ["table_listings", "logic_hashes", "compiler_source"]))
            self.assertEqual(sorted(c[c.index("--crate-name") + 1] for c in more if c[0] == "contracts"), ["fresh_pages", "o3_witness"])
            self.assertFalse([c for c in more if c[0] == "logic"])
            print(f"\nx86-all: theorems of {len(proved)} crates")
            # The crates of part shared get their theorems from jobs of their own, on the same ground.
            of_shared = [c for job in ci_proofs.jobs(["shared"]) for c in played(job, at + "/out-shared", **tools)[0] if job != "x86-ground"]
            self.assertEqual(sorted(c[c.index("--crate-name") + 1] for c in of_shared if c[0] == "theorem"), sorted(ci_proofs.the_shared()))
            print(f"shared: theorems of {len(ci_proofs.the_shared())} crates")
            # The compiler's own tests, each with `--tests` on its own steps alone, where the build has that.
            of_tests = [c for job in ci_proofs.jobs(["x86-tests"])[1:] for c in played(job, at + "/out", **tools)[0]]
            labels = ci_proofs.crates_of_tests()
            self.assertEqual(sorted(c[c.index("--crate-name") + 1] for c in of_tests if c[0] == "theorem"), sorted(l.split(":")[1].removesuffix(".tests") for l in labels))
            self.assertEqual({c[c.index("--crate-name") + 1] for c in of_tests if "--tests" in c}, {l.split(":")[1].removesuffix(".tests") for l in labels if l.endswith(".tests")})
            self.assertEqual({c[0] for c in of_tests if "--tests" in c}, {"interface", "codegen-interface", "contracts", "theorem", "typing"})
            # Six of them ask for a logic with libraries of tests. It gets those of its layer, and is checked in the job that needs it, once.
            said = {l: next(c for c in of_tests if c[0] == "theorem" and c[c.index("--crate-name") + 1] == l) for l in ("rewrite_tests", "linux_tests", "body_tests")}
            for crate, layer, more in ("rewrite_tests", "whole", "RattlePruningTests"), ("linux_tests", "backend", "RattleFunctionTests"), ("body_tests", "front", "RattleMachineTests"):
                self.assertEqual(said[crate].count("--checked-logic"), 1)
                self.assertIn(f"OUT/proved/logic-{layer}-tests", said[crate])
                libraries = [w.split("=")[0] for w in said[crate] if w.startswith("Rattle") and "=" in w]
                self.assertIn(more, libraries); self.assertEqual(len(libraries), len(set(libraries)))
                self.assertEqual("RattleRecursion" in libraries, layer == "whole")
                self.assertTrue(text_of(f"{at}/out/proved/hashes-{layer}-tests").startswith(text_of(f"{at}/out/proved/hashes-{layer}")))
            self.assertEqual(sum(c[0] == "logic" for c in of_tests), 3)
            # The compiler refuses a crate name that isn't an identifier, the logic's steps included.
            self.assertEqual({n for c in of_tests if (n := c[c.index("--crate-name") + 1]) and not n.isidentifier()}, set())
            print(f"x86-tests: theorems of {len(labels)} crates")
            job = "x86-all-3"
            steps = ci_proofs.fresh("steps", job).splitlines()
            put(at + "/refuses", "#!/bin/sh\necho no; exit 1\n"); os.chmod(at + "/refuses", 0o755)
            subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", job, at + "/out"], env={**os.environ, **tools, "RATTLE": at + "/refuses"}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            its = json.loads(text_of(f"{at}/out/{job}.json"))
            self.assertEqual(its["steps"], {s: "refused" if s.endswith("theorem") else "not tried" for s in steps})  # one that is refused doesn't stop the rest
            self.assertFalse(its["finished"])
            print(f"\nx86: {len(commands)} commands, contracts of {len(named('contracts'))} crates")
            # A real run of a job with a compiler that refuses: it ends with a fault, and its result says so.
            put(at + "/rattle", "#!/bin/sh\necho no; exit 1\n")
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", "x86-theorems-1", at + "/out2"], env={**os.environ, **tools}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            put(at + "/out/proved/core.contracts")
            subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", "x86-theorems-1", at + "/out"], env={**os.environ, **tools}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            its = json.loads(text_of(at + "/out/x86-theorems-1.json"))
            self.assertFalse(its["finished"])
            self.assertIn("refused", its["steps"].values())
            self.assertEqual(its["commands"][0][1], 1)

    @unittest.skipUnless(ci_proofs.has_script("o3"), "this commit has no performs/prove.py that can be run in parts")
    def test_o3_runs_what_its_script_runs(self): self.runs_what_its_script_runs("o3", "o3-wrong-1")

    @unittest.skipUnless(ci_proofs.has_script("quick"), "this commit has no quick/prove.py that can be run in parts")
    def test_quick_runs_what_its_script_runs(self):
        with_control, = [j for j in ci_proofs.jobs(["quick"]) if any("control" in s for s in ci_proofs.fresh("steps", j).splitlines())]
        self.assertEqual(ci_proofs.fresh("steps", "quick-theorems-1").splitlines(), ["quick flat theorem", "quick flat typing"])
        self.runs_what_its_script_runs("quick", with_control)

    def test_the_verdicts_run_what_their_steps_say(self):
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            tools = stand_in_tools(at)
            ours = [played(j, at + "/out", JOBS="3" if j.endswith("-ground") else "1", **tools)[0] for j in ci_proofs.jobs(["verdicts"])]
            want, its = ci_proofs.expected(["verdicts"]), results_of(at + "/out")
            self.assertEqual({r["job"]: sorted(r["steps"]) for r in its}, {j: sorted(steps) for j, steps in want.items()})
            sums = {k: ci_proofs.sum_of(p) for k, p in (("rattle", tools["RATTLE"]), ("antt", tools["ANTT"]), ("antt_core", at + "/antt-core"))}
            needs = {n: {"result": "success"} for n in ("plan", "tool-tests", "build", *want)}
            self.assertEqual(ci_proofs.faults(want, its, needs, "c" * 40, "1", sums), [])
            # The second job proves no crate that the first one did, and its verdict reads the theorems of both.
            theorems = lambda commands: [c[c.index("--crate-name") + 1] for c in commands if c[0] == "theorem" and "verdict-wrong" not in " ".join(c)]
            ground, builds, front, prover = map(theorems, ours)
            self.assertFalse(set(ground) & set(builds) - {"empty_over_objects"})
            self.assertFalse(set(ground) & set(front) | (set(ground) | set(front)) & set(prover))
            final, = [c for c in ours[1] if c[0] == "verdict"]
            read = [w.removeprefix("OUT/proved/").removesuffix(".theorem") for w in final if w.endswith(".theorem")]
            self.assertEqual(sorted(read), sorted(set(ground) - {"empty_over_objects"} | set(builds)))
            self.assertEqual(read[-1], "empty_over_builds")
            self.assertLessEqual({"mac_followed", "mac_quick", "mac_optimized", "mac_objects"}, set(read))
            # The last verdict of the front end and the prover reads what both jobs before it proved, and may assume what antt's
            # foreign functions promise, as the original's verdict does.
            final, = [c for c in ours[3] if c[0] == "verdict"]
            read = [w.removeprefix("OUT/proved/").removesuffix(".theorem") for w in final if w.endswith(".theorem")]
            self.assertLessEqual({"typeck", "prover", "driver", "cli", "antt"}, set(read))
            self.assertLessEqual((set(front) | set(prover)) - {"empty_over_front"}, set(read))
            self.assertEqual(final[final.index("--axiom") + 1], "antt")
            self.assertEqual(read[-1], "empty_over_prover")
            # A verdict that accepts a wrong variant is a fault of the job.
            subprocess.run(["rm", "-rf", at + "/out"], check=True)
            r = subprocess.run([sys.executable, "-B", os.path.realpath(__file__), "play", "verdicts-ground", at + "/out"], env={**os.environ, **tools, "ACCEPTS_ALL": "1"}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("the verdict accepted it", r.stdout + r.stderr)
        workflow = text_of(ci_proofs.REPO + "/.github/workflows/ci-proofs.yml")
        for job in ci_proofs.jobs(["verdicts"]):
            self.assertIn(f"\n  {job}:\n", workflow)
            self.assertIn(f" {job},", workflow[workflow.index("\n  verdict:\n"):])
        for job, before in (("builds", "verdicts-ground"), ("front-ground", "verdicts-ground"), ("prover", "verdicts-front-ground")):
            self.assertIn(f"needs: [plan, build, {before}]\n", workflow[workflow.index(f"\n  verdicts-{job}:\n"):][:200])
        self.assertNotIn("verdicts", ci_proofs.PARTS)

    def runs_what_its_script_runs(self, part, job):
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            tools = stand_in_tools(at)
            whole, _ = played(part + "-whole", at + "/out", **tools)
            subprocess.run(["rm", "-rf", at + "/out"], check=True)
            ours = [c for j in ci_proofs.jobs([part]) if not j.endswith("-recheck") for c in played(j, at + "/out", JOBS="3" if j == part + "-ground" else "1", **tools)[0]]
            self.assertEqual(collections.Counter(whole), collections.Counter(ours))
            self.reads_its_statements_again(part, at, tools)
            want, its = ci_proofs.expected([part]), results_of(at + "/out")
            sums = {k: ci_proofs.sum_of(p) for k, p in (("rattle", tools["RATTLE"]), ("antt", tools["ANTT"]), ("antt_core", at + "/antt-core"))}
            needs = {n: {"result": "success"} for n in ("plan", "tool-tests", "build", part + "-ground", part + "-theorems", part + "-wrong", part + "-recheck")}
            self.assertEqual(ci_proofs.faults(want, its, needs, "c" * 40, "1", sums), [])
            print(f"\n{ci_proofs.SCRIPTS[part][0]} --wrong runs {len(whole)} commands, and the jobs the same")
            # With a compiler that accepts every wrong variant, each is a fault of its own, and only the control stands.
            subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
            put(at + "/rattle", '#!/bin/sh\nwhile [ "$1" != --output ]; do shift; done\n: > "$2"\n')
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", job, at + "/out"], env={**os.environ, **tools}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            steps = json.loads(text_of(f"{at}/out/{job}.json"))["steps"]
            self.assertEqual(steps, {s: "accepted" if "control" in s else "shows nothing" for s in want[job]})

    def reads_its_statements_again(self, part, at, tools):
        """With a stand-in for antt-core that shows the listed statements, each over one definition. The job's first result is of a run where a
        statement has changed, the second of one where that definition has, under the same name."""
        folder, job = os.path.dirname(ci_proofs.SCRIPTS[part][0]), part + "-recheck"
        ask = "import sys; sys.dont_write_bytecode = True; import recheck; recheck.os.path.isdir = lambda _: True; print(*recheck.inputs([*recheck.THEOREMS, *recheck.SHARED]))"
        env = {**os.environ, **tools, "PYTHONPATH": ci_proofs.ARM64}
        for it in subprocess.run([sys.executable, "-B", "-c", ask, at + "/out", "--of", folder], env=env, check=True, capture_output=True, text=True).stdout.split():
            os.makedirs(it, exist_ok=True)
        rows = "".join(text_of(p) for p in (f"{ci_proofs.ARM64}/{f}/statements.tsv" for f in ("performs", "quick")) if os.path.exists(p))
        put(at + "/rows", rows)
        # The real lists' hashes are of real definitions, so recheck.py gets copies with those of the stand-in's one.
        definition, hash_of = "std.Stand.In", "a" * 64
        ask = f"import sys; sys.argv = ['recheck.py', '/none']; import recheck; its = {{({definition!r}, {hash_of!r})}}; print(recheck.digest(its), recheck.grouped(its)[{definition!r}])"
        digest, short = subprocess.run([sys.executable, "-B", "-c", ask], env=env | {"PYTHONPATH": ci_proofs.ARM64}, check=True, capture_output=True, text=True).stdout.split()
        lists = {}
        for n, of in enumerate(("performs", "quick")):
            real = f"{ci_proofs.ARM64}/{of}/statements.tsv"
            if not os.path.exists(real): continue
            put(f"{at}/list-{n}", "".join(l if l.startswith("#") else "\t".join([*l.rstrip("\n").split("\t")[:2], digest]) + "\n" for l in text_of(real).splitlines(True)))
            put(f"{at}/names-{n}", f"{definition}\t{short}\n")
            lists[os.path.realpath(real)] = f"{at}/list-{n}"
            lists[os.path.realpath(f"{ci_proofs.ARM64}/{of}/definitions.tsv")] = f"{at}/names-{n}"
        put(at + "/sitecustomize.py", f"""import builtins, os
real, lists = builtins.open, {lists!r}
builtins.open = lambda path, *more, **words: real(lists.get(os.path.realpath(path), path) if isinstance(path, str) else path, *more, **words)
""")
        env["PYTHONPATH"] = at + os.pathsep + env["PYTHONPATH"]
        put(at + "/says", hash_of)
        put(at + "/antt-core", f"""#!{sys.executable}
import sys
rows = dict(l.split("\\t")[:2] for l in open({at + "/rows"!r}).read().splitlines() if not l.startswith("#"))
definition = open({at + "/says"!r}).read()
names = [n for w, n in zip(sys.argv, sys.argv[1:]) if w == "--show"]
for n in names: print(f'-- content hash of "std.Stand.In": {{definition}}'); print(f'-- content hash of the statement of "{{n}}": {{rows[n]}}; 0 level parameters\\n-- it rests on 1 other item; axioms: none')
print("checked: 1 item\\npassed")
""")
        os.chmod(at + "/antt-core", 0o755)
        def its():
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", job, at + "/out"], env={**env, "ANTT_CORE": at + "/antt-core"}, capture_output=True, text=True)
            return r.returncode, json.loads(text_of(f"{at}/out/{job}.json"))
        first = next(l for l in text_of(f"{ci_proofs.ARM64}/{folder}/statements.tsv").splitlines() if not l.startswith("#"))
        name, hash, _ = first.split("\t")
        put(at + "/rows", rows.replace(first, name + "\t" + "0" * 64 + "\t" + digest))
        code, result = its()
        self.assertNotEqual(code, 0)
        self.assertEqual((result["steps"], result["finished"]), ({}, False))
        self.assertIn(name + " has another statement", result["fault"])
        put(at + "/rows", rows)
        put(at + "/says", "b" * 64)
        code, result = its()
        self.assertNotEqual(code, 0)
        self.assertIn("definition moved: std.Stand.In  (", result["fault"])
        self.assertIn(" rests on other definitions: std.Stand.In", result["fault"])
        put(at + "/says", hash_of)
        code, result = its()
        self.assertEqual((code, result["steps"]), (0, {part + " recheck statements": "accepted"}))

    def test_a_damaged_download_is_fetched_again(self):
        with tempfile.TemporaryDirectory() as at:
            put(at + "/file", "right"); subprocess.run(["tar", "--create", "--use-compress-program", "zstd", "--file", at + "/good", "--directory", at, "file"], check=True)
            with open(at + "/good", "rb") as f: good = f.read()
            bad, sum, archive = good[:-6] + bytes(b ^ 1 for b in good[-6:]), ci_proofs.sum_of(at + "/good"), at + "/in/tools.tar.zst"
            os.makedirs(at + "/in")
            def write(what):
                with open(archive, "wb") as f: f.write(what)
            def tried(first, *later, sum=sum, env={"GITHUB_RUN_ID": "7", "GITHUB_REPOSITORY": "a/b"}):
                """How often it was fetched, and whether it was refused in the end."""
                write(first); asked = []
                def download(*words):
                    asked.append(words); self.assertFalse(os.path.exists(archive)); it = later[len(asked) - 1]
                    if it is None: raise subprocess.CalledProcessError(1, "gh", stderr="no network")
                    write(it)
                subprocess.run(["rm", "-rf", at + "/out"], check=True)
                with unittest.mock.patch.object(tools, "download", download), unittest.mock.patch.dict(os.environ, env), contextlib.redirect_stderr(io.StringIO()):
                    if not env: os.environ.pop("GITHUB_RUN_ID", None)
                    try: ci_proofs.unpack_or_fetch(archive, at + "/out", sum)
                    except (SystemExit, subprocess.CalledProcessError, OSError): return len(asked), "refused"
                self.assertEqual(set(asked), {("7", "tools", at + "/in", "a/b")} if asked else set())
                self.assertEqual((text_of(at + "/out/file"), json.loads(text_of(at + "/out/used.json"))), ("right", {"tools.tar.zst": ci_proofs.sum_of(at + "/good")}))
                return len(asked), "unpacked"
            self.assertEqual(tried(good), (0, "unpacked"))
            self.assertEqual(tried(bad, good), (1, "unpacked"))
            self.assertEqual(tried(bad, bad, good), (2, "unpacked"))
            self.assertEqual(tried(bad, None, good), (2, "unpacked"))
            self.assertEqual(tried(bad, bad, bad, good), (2, "refused"))
            self.assertEqual(tried(bad, good, sum=None), (1, "unpacked"))  # only zstd's own check
            self.assertEqual(tried(good, good, good, sum="0" * 64), (2, "refused"))
            self.assertEqual(tried(good, good, sum=""), (0, "refused"))  # the job that made it has failed
            self.assertEqual(tried(bad, good, env={}), (0, "refused"))

    def test_handing_on(self):
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/a/proved/x.theorem.cache")
            put(at + "/a/proved/x.theorem", "t"); put(at + "/a/proved/x.contracts", "c")
            put(at + "/a/arm64-theorems-1.json", '{"finished": true, "made": {}, "kept": {}}')
            with contextlib.redirect_stdout(io.StringIO()): ci_proofs.pack("arm64-theorems-1", at + "/a", at + "/t.tar.zst")
            sum = ci_proofs.sum_of(at + "/t.tar.zst")
            with self.assertRaises(SystemExit): ci_proofs.unpack(at + "/t.tar.zst", at + "/b", "0" * 64)
            with self.assertRaises(SystemExit): ci_proofs.unpack(at + "/t.tar.zst", at + "/b", "")
            ci_proofs.unpack(at + "/t.tar.zst", at + "/b", sum)
            self.assertEqual(sorted(os.listdir(at + "/b/proved")), ["x.theorem", "x.theorem.cache"])
            self.assertEqual(json.loads(text_of(at + "/b/used.json")), {"t.tar.zst": sum})
            # One that failed gives no sum, and packs only what its accepted steps wrote.
            put(at + "/a/arm64-theorems-1.json", '{"finished": false, "made": {}, "kept": {}}')
            with self.assertRaises(SystemExit): ci_proofs.pack("arm64-theorems-1", at + "/a", at + "/t.tar.zst")
            put(at + "/a/arm64-theorems-1.json", '{"finished": false, "made": {}, "kept": {"x theorem": {"files": {"x.theorem": "s"}}}}')
            said = io.StringIO()
            with contextlib.redirect_stdout(said): ci_proofs.pack("arm64-theorems-1", at + "/a", at + "/t.tar.zst")
            self.assertEqual(said.getvalue(), "")  # GitHub takes it as outputs, and refuses any other line
            ci_proofs.unpack(at + "/t.tar.zst", at + "/c")
            self.assertEqual(os.listdir(at + "/c/proved"), ["x.theorem"])

    def test_steps_of_an_earlier_run(self):
        """`run` itself, with a program in the compiler's place that writes its own words, twice."""
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            own = stand_in_tools(at)
            put(at + "/rattle", """#!/bin/sh
step=$1; while [ "$1" != --output ]; do shift; done
[ "$step" = logic ] && { mkdir -p "$2"; to=$2/checked; } || to=$2
echo "$step" > "$to"; [ "$step" != contracts ] || { mkdir -p "$2.cache"; echo term > "$2.cache/term"; }
echo "$step $2" >> "$(dirname "$0")/ran"
""")
            def go(out, run, **more):
                put(at + "/ran")
                r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", "arm64-ground", out], env={**os.environ, **own, "RUN": run, "JOBS": "3", **more}, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
                return json.loads(text_of(out + "/arm64-ground.json")), len(text_of(at + "/ran").splitlines())
            first, ran = go(at + "/out", "1")
            tables = len(ci_proofs.own_checks.mac_steps())  # AnTT runs them each time, so no later run takes them
            self.assertEqual((len(first["kept"]), len(first["commands"]), first["reused"]), (ran, ran + tables, {}))
            put(at + "/out/result.json", json.dumps(first))
            again, count = go(at + "/again", "2", EARLIER=at + "/out")
            self.assertEqual((count, set(again["reused"].values()), len(again["reused"])), (0, {"1"}, ran))
            self.assertEqual(again["steps"], first["steps"])
            self.assertEqual(again["kept"], first["kept"])  # with the run that each is from
            for name in ("core.contracts.cache/term", "logic-whole/checked"): self.assertTrue(os.path.isfile(f"{at}/again/proved/{name}"))
            # One with another key, and one whose file isn't what it was, are run again, and no others: they write the same bytes, so what reads them has the same key.
            changed = json.loads(json.dumps(first)); changed["kept"]["core interface"]["key"] = "0" * 64
            put(at + "/out/result.json", json.dumps(changed)); put(at + "/out/proved/os.interface", "damaged")
            third, count = go(at + "/third", "3", EARLIER=at + "/out")
            self.assertEqual(set(first["kept"]) - set(third["reused"]), {"core interface", "os interface"})
            self.assertEqual(count, 2)
            # What was half placed when the disk had a fault is gone, and a step that can't be noted is still accepted.
            os.makedirs(at + "/fifth/proved")
            result = ci_proofs.Result("arm64-ground", at + "/fifth")
            result.has["used"] = first["used"]
            put(at + "/out/result.json", json.dumps(first)); put(at + "/out/proved/os.interface", text_of(at + "/again/proved/os.interface"))
            keeps = ci_proofs.Kept(result, at + "/out")
            def fault(source, to): put(to, "half"); raise OSError("no space")
            keeps.store.clone = fault
            to, old = at + "/fifth/proved/os.interface", first["kept"]["os interface"]
            with contextlib.redirect_stdout(io.StringIO()) as said: self.assertIsNone(keeps.take("os interface", (old["key"], old["exact"], {"--output": to})))
            self.assertIn("no space", said.getvalue()); self.assertFalse(os.path.exists(to))
            with contextlib.redirect_stdout(io.StringIO()) as said: keeps.keep("os interface", [], "/none", ("k",) * 4, "")
            self.assertIn("isn't kept", said.getvalue())
            put(at + "/antt-core", "another"); put(at + "/rattle", text_of(at + "/rattle") + "# another\n")
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", "arm64-ground", at + "/fourth"], env={**os.environ, **own, "EARLIER": at + "/out"}, capture_output=True, text=True)
            self.assertIn("another compiler", r.stderr)
            # The verdict: a fault in a run that may take none, and never a full check in one that may.
            want = {"arm64-ground": ci_proofs.fresh("steps", "arm64-ground").splitlines()}
            needs = {n: {"result": "success"} for n in ("plan", "tool-tests", "build", "arm64-ground")}
            sums = {k: again["used"][k] for k in ("rattle", "antt")}
            self.assertEqual(ci_proofs.faults(want, [again], needs, "c" * 40, "2", sums, True), [])
            self.assertEqual(ci_proofs.faults(want, [again], needs, "c" * 40, "2", sums), ["arm64-ground: steps of runs 1, and this run may take none"])
            os.makedirs(at + "/results"); put(at + "/results/a.json", json.dumps(again)); put(at + "/needs", "{}")
            said, faults = io.StringIO(), ci_proofs.faults
            ci_proofs.faults = lambda *_: []
            try:
                with contextlib.redirect_stdout(said), self.assertRaises(SystemExit) as end: ci_proofs.verdict(list(ci_proofs.PARTS), at + "/results", at + "/needs")
            finally: ci_proofs.faults = faults
            self.assertEqual(end.exception.code, 0)
            self.assertIn("\nfull: no. Commit", said.getvalue())
            self.assertIn(f"ACCEPTED, {ran} OF {ran + tables} STEPS REUSED from runs 1, BUT THIS IS NO FULL CHECK FROM NOTHING", said.getvalue().splitlines()[0])
            print(f"\n{ran} steps of a ground job, all taken by a second run")

    def test_the_verdict_works_out_the_lists_of_the_logic(self):
        with tempfile.TemporaryDirectory() as at:
            read = lambda job: {"job": job, "kept": {"one contracts": {"reads": {"hashes-whole": "5"}}}}
            its = ci_proofs.lists_read([read("arm64-ground"), read("x86-theorems-1"), {"job": "recheck"}])
            self.assertEqual({side: {n for n in l if n.startswith("hashes-")} for side, l in its.items()}, {side: {f"hashes-{l}" for l in ("base", "front", "backend", "whole")} for side in ("arm64", "x86")})
            # A module of a crate with modules left out is a changed copy, which the verdict writes too. Where none is left out, none is.
            self.assertIn("linux.Lib.antt", its["arm64"])
            self.assertNotIn("linux.Lib.antt", its["x86"])
            self.assertNotEqual(its["arm64"]["hashes-whole"], its["x86"]["hashes-whole"])  # only one has the ARM64 model
            self.assertEqual(its["arm64"]["hashes-base"], its["x86"]["hashes-base"])
            self.assertEqual(ci_proofs.lists_read([{"job": "arm64-ground", "kept": {"one contracts": {"reads": {"one.interface": "5"}}}}]), {})

    def test_the_result_from_a_mac(self):
        import hardware
        text = text_of(f"{ci_proofs.REPO}/{hardware.TEST}")
        parts, modules = hardware.parts_of_test(text)
        self.assertNotIn("layers", modules)
        for what, old, new, same in (("a comment", "def lay_model(tree):", "# more\ndef lay_model(tree):", True), ("a crate", "\ndef libraries():", "\ndef libraries():\n    print()", True), ("a case count", "count=1500", "count=1", False),
                                     ("a helper", 'shutil.copytree(HERE + "/model"', 'shutil.copytree(HERE + "/other"', False), ("a seed", "RUNS_HERE = [(1, [])", "RUNS_HERE = [(9, [])", False),
                                     ("a wrong model", '("CFINV does nothing"', '("CFINV does little"', False), ("another reading of the logic", "\ndef compare(", "\nEXECUTE = 'other'\ndef compare(", False)):
            with self.subTest(what):
                self.assertEqual(text.count(old), 1)
                self.assertEqual(hardware.parts_of_test(text.replace(old, new))[0] == parts, same)
        # `name` is used in the test, and a list that only has a comprehension over `name` isn't part of it. With `:=` it is.
        for more, same in (("ANOTHER = [name for name in range(3)]\n", True), ("ANOTHER = [(name := i) for i in range(3)]\n", False)):
            with self.subTest(more): self.assertEqual(hardware.parts_of_test(text.replace("\ndef compare(", "\n" + more + "\ndef compare("))[0] == parts, same)
        with self.assertRaisesRegex(ValueError, "another form"): hardware.parts_of_test(text.replace("    if slow:\n", "    if slow or 1:\n"))
        # The key has what a link leads to, and changes with it.
        all, found = hardware.files_of("HEAD")
        there = os.path.relpath(os.path.realpath(f"{ci_proofs.REPO}/rattle/logic/semantics/integers/src/Integer.antt"), ci_proofs.REPO)
        self.assertTrue(there.startswith("rattle/third_party/") and there in found)
        self.assertFalse({p for p in found if p.startswith("rattle/compiler/") and not p.startswith("rattle/compiler/backend/arm64/model/")})
        before = hardware.key("HEAD")
        with unittest.mock.patch.object(hardware, "files_of", lambda commit: (all | {there: "another"}, found)): self.assertNotEqual(hardware.key("HEAD"), before)
        with unittest.mock.patch.object(hardware, "files_of", lambda commit: (all | {"README.md": "another"}, found)): self.assertEqual(hardware.key("HEAD"), before)
        steps, its = ci_proofs.fresh("steps", "hardware").splitlines(), hardware.pin.pin()
        good = {"job": "hardware", "commit": its["commit"], "run": its["run"], "finished": True, "reused": {}, "steps": {s: "accepted" for s in steps}, "commands": [], "used": {}, "made": {}, "kept": {}}
        self.assertEqual(hardware.fault(good, steps), "")
        for what, more in {"another run": {"run": "1"}, "another commit": {"commit": "0"}, "not finished": {"finished": False}, "taken itself": {"reused": {"a": "1"}}, "a step less": {"steps": {s: "accepted" for s in steps[1:]}},
                           "a step more": {"steps": good["steps"] | {"more": "accepted"}}, "a wrong model accepted": {"steps": good["steps"] | {steps[1]: "refused"}}}.items():
            with self.subTest(what): self.assertNotEqual(hardware.fault(good | more, steps), "")
        with unittest.mock.patch.object(hardware, "key", lambda commit: commit), self.assertRaisesRegex(ValueError, "has changed since"): hardware.take(steps)
        # The verdict takes it itself, and a job that was skipped without that is a fault.
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/results"); put(at + "/needs", json.dumps({"plan": {"result": "success"}, "tool-tests": {"result": "success"}, "hardware": {"result": "skipped"}}))
            def gone(steps): raise ValueError("no such artifact")
            for take, together, code in (lambda steps: json.loads(json.dumps(good)), True, 0), (gone, True, 1), (lambda steps: good, False, 1):
                said = io.StringIO()
                with unittest.mock.patch.object(hardware, "take", take), unittest.mock.patch.multiple(ci_proofs, TOGETHER=together, broken=lambda *_: []), contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as end:
                    ci_proofs.verdict(["hardware"], at + "/results", at + "/needs")
                self.assertEqual(end.exception.code, code, said.getvalue()[:900])
                self.assertEqual(f"is from run {its['run']}, as nothing that it rests on has changed" in said.getvalue().splitlines()[0], not code)

    def test_a_step_that_memory_ran_out_for(self):
        """It runs once more with one thread, the log says so, and a step that still has no memory is a fault and no answer: a script
        would read a status other than 0 as the refusal that a wrong variant has to get."""
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            def rattle(body): put(at + "/rattle", "#!/bin/sh\nwhile [ \"$1\" != --threads ]; do shift; done\nn=$2\necho $n >> " + at + "/ran\n" + body); os.chmod(at + "/rattle", 0o755)
            words = [at + "/rattle", "theorem", "--crate-name", "one", "--output", at + "/one.theorem", "--threads", "3"]
            def go():
                put(at + "/ran"); said, noted = io.StringIO(), []
                with contextlib.redirect_stdout(said):
                    result = ci_proofs.Result("x86-long-1", at)
                    run = ci_proofs.measured(result, lambda crate, step, code: noted.append(code))
                    try: answer = run(words, at)
                    except ci_proofs.OutOfMemory as e: answer = e
                return answer, text_of(at + "/ran").split(), said.getvalue(), noted, result.has["commands"]
            killed, allocation = "kill -9 $$\n", "echo 'memory allocation of 64 bytes failed'; exit 101\n"
            for what, dies in (("killed", killed), ("an allocation", allocation), ("AnTT", "echo 'antt: out of room: this process holds 9 MiB'; exit 3\n")):
                with self.subTest(what):
                    rattle(f"mkdir -p {at}/one.theorem.cache\n[ -e {at}/one.theorem.cache/half ] && exit 1\nif [ $n != 1 ]; then touch {at}/one.theorem.cache/half; {dies.strip()}; fi\n")
                    answer, ran, said, noted, commands = go()
                    self.assertEqual((answer[0], ran, noted), (0, ["3", "1"], [0]))  # nothing of the first try is left
                    self.assertIn("::warning::one theorem: out of memory with 3 threads", said)
                    self.assertRegex(said, r"one theorem: peak memory \d+ MB, \d+ s, with 3 threads\n")
                    self.assertRegex(said, r"one theorem: peak memory \d+ MB, \d+ s, with 1 threads\n")
                    self.assertEqual([c[1] == 0 for c in commands], [False, True])
                with self.subTest(what + " again"):
                    rattle(dies)
                    answer, ran, said, noted, _ = go()
                    self.assertIsInstance(answer, ci_proofs.OutOfMemory)
                    self.assertIn("out of memory with 1 thread(s)", str(answer))
                    self.assertEqual((ran, len(noted), 0 in noted), (["3", "1"], 1, False))
            rattle("echo 'the goal does not follow'; exit 1\n")
            answer, ran, said, noted, _ = go()
            self.assertEqual((answer[0], ran, "out of memory" in said), (1, ["3"], False))

    def test_the_threads_of_a_large_theorem(self):
        seen = {}
        class Proof:
            def theorem(self, crate): seen[crate] = prove.THREADS
        prove = types.SimpleNamespace(THREADS="4", Surprise=Exception)
        with unittest.mock.patch.object(ci_proofs, "is_big", lambda _, c: c != "small"), unittest.mock.patch.dict(ci_proofs.THEOREM_THREADS, {"wide": 3}, clear=True):
            for crate in ("wide", "other", "small"): ci_proofs.given(Proof, prove)().theorem(crate)
            self.assertEqual((seen, prove.THREADS), ({"wide": "3", "other": "1", "small": "4"}, "4"))
            prove.THREADS = "2"
            ci_proofs.given(Proof, prove)().theorem("wide")
            self.assertEqual(seen["wide"], "2")  # no more than the job was given

    def test_what_makes_a_step_run_again(self):
        """Each kind of input is changed once, and the step has to run again. The compiler is a stand-in that refuses a source with the word `wrong`."""
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            for d in ("tree/crate/src", "tree/proofs", "tree/Lemmas", "seed/proved"): os.makedirs(f"{at}/{d}")
            files = {"tree/crate/src/lib.rt": "fn", "tree/proofs/P.antt": "p = 1", "tree/Lemmas/L.antt": "-- said\nl = 1", "seed/proved/low.interface": "i", "seed/proved/low.contracts": "c",
                     "seed/proved/low.contracts.records": "r", "seed/proved/logic": "g",
                     "rattle": "#!/bin/sh\nwhile [ \"$1\" != --output ]; do shift; done\necho ran >> " + at + "/ran\ngrep -q wrong crate/src/lib.rt proofs/P.antt && exit 1\nenv | cut -d = -f 1 > " + at + "/env\necho out > \"$2\"\n"}
            for n, text in files.items(): put(f"{at}/{n}", text)
            os.chmod(at + "/rattle", 0o755); put(at + "/ran")
            def words(out): return [at + "/rattle", "theorem", "--target", "x86_64-linux", "--crate-name", "one", "--output", out + "/one.theorem", "--threads", "1", "--checked-logic", out + "/logic",
                "--interface", out + "/low.interface", "--contracts", out + "/low.contracts", "--antt", "Proofs/P.antt=proofs/P.antt", "--antt", "Lemmas/L.antt=Lemmas/L.antt", "--untracked", "crate/src/lib.rt"]
            count = 0
            def go(change=lambda: None, more=(), earlier=True, code=0, **patches):
                """Whether the step ran, in a new job that has the seed's result beside it."""
                nonlocal count
                count += 1; out = f"{at}/{count}"
                for n in ("low.interface", "low.contracts", "low.contracts.records", "logic"): os.makedirs(out + "/proved", exist_ok=True); put(f"{out}/proved/{n}", text_of(f"{at}/seed/proved/{n}"))
                change()
                before, here = len(text_of(at + "/ran").splitlines()), os.getcwd()
                with unittest.mock.patch.multiple(ci_proofs, TOGETHER=True, **patches), unittest.mock.patch.dict(os.environ, {"RATTLE": at + "/rattle", "RUN": str(count)}), contextlib.redirect_stdout(io.StringIO()):
                    result = ci_proofs.Result("x86-theorems-1", out)
                    ran = ci_proofs.measured(result, kept=ci_proofs.Kept(result, at + "/seed" if earlier else None))([*words(out + "/proved"), *more], at + "/tree")
                os.chdir(here)
                self.assertEqual(ran[0], code)
                for n, text in files.items(): put(f"{at}/{n}", text)
                return len(text_of(at + "/ran").splitlines()) - before == 1, result.has
            ran, seed = go(earlier=False, FROM_NOTHING=True)
            self.assertTrue(ran)
            self.assertEqual(seed["anew"], {"one theorem": "there is no earlier run to take from"})
            entry = seed["kept"]["one theorem"]
            self.assertEqual((entry["run"], entry["commit"], entry["from_nothing"], entry["step"]), ("1", "c" * 40, True, ci_proofs.STEP))
            self.assertEqual(set(entry["reads"]), {"low.interface", "low.contracts", "logic"})
            put(at + "/seed/proved/one.theorem", text_of(at + "/1/proved/one.theorem"))
            def said(**more):
                its = json.loads(json.dumps(seed)); its["kept"]["one theorem"] |= more
                put(at + "/seed/result.json", json.dumps({k: v for k, v in its.items()}))
            said()
            os.environ["ANOTHER_VARIABLE"] = "x"
            ran, again = go()
            self.assertEqual((ran, again["reused"], again["kept"]["one theorem"]), (False, {"one theorem": "1"}, entry))
            self.assertFalse(go(more=("--threads", "2"))[0])  # it only changes the time
            to = lambda n, text: lambda: put(f"{at}/{n}", text)
            here = lambda n, text: lambda: put(f"{at}/{count}/proved/{n}", text)
            def runs_for(why, its):
                self.assertEqual((its[0], its[1]["anew"], its[1]["reused"]), (True, {"one theorem": why}, {}))
            for what, change, why in (("source", to("tree/crate/src/lib.rt", "fn 2"), "root crate/src/lib.rt has changed"), ("proof", to("tree/proofs/P.antt", "p = 2"), "--antt Proofs/P.antt proofs/P.antt has changed"),
                                      ("a lemma", to("tree/Lemmas/L.antt", "-- said\nl = 2"), "--antt Lemmas/L.antt has changed"),
                                      ("a comment", to("tree/Lemmas/L.antt", "-- more\nl = 1"), "a comment has changed in a proof"),
                                      ("interface below", here("low.interface", "2"), "--interface low.interface has changed"), ("contracts below", here("low.contracts", "2"), "--contracts low.contracts has changed"),
                                      ("beside the contracts", here("low.contracts.records", "2"), "beside low.contracts.records has changed"), ("logic", here("logic", "2"), "--checked-logic logic has changed")):
                with self.subTest(what): runs_for(why, go(change))
            for flag in (("--sliced",), ("--max-type-depth", "9"), ("--processor", "avx512")):
                with self.subTest(flag): runs_for(" ".join(flag) + " is new", go(more=flag))
            for name in ("RATTLE_ANY", "ANTT_ANY"):
                with self.subTest(name), unittest.mock.patch.dict(os.environ, {name: "1"}): runs_for(f"env {name}=1 is new", go())
            with self.subTest("another way to run a step"): runs_for("one_step.py, which runs a step, has changed", go(STEP="0" * 64))
            with self.subTest("another compiler"), self.assertRaisesRegex(SystemExit, "another compiler"): go(lambda: put(at + "/rattle", files["rattle"] + "# 2\n"))
            put(at + "/rattle", files["rattle"])
            for what, more in {"a run that wasn't from nothing": {"from_nothing": False}, "an unknown origin": {"from_nothing": None}, "another key": {"key": "0" * 64}}.items():
                said(**more)
                with self.subTest(what): self.assertTrue(go()[0])
            its = json.loads(json.dumps(seed)); del its["kept"]["one theorem"]["from_nothing"], its["kept"]["one theorem"]["step"]
            put(at + "/seed/result.json", json.dumps(its))
            self.assertTrue(go()[0])  # as entries were before: only the pin's own run counts then
            named = ci_proofs.pin.pin() | {"run": "1", "seed_step": ci_proofs.STEP}
            with unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: named): self.assertFalse(go()[0])
            with unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: named | {"seed_step": "0" * 64}): self.assertTrue(go()[0])
            its["kept"]["one theorem"] |= {"key": "0" * 64}; del its["kept"]["one theorem"]["inputs"]
            put(at + "/seed/result.json", json.dumps(its))
            runs_for("an input has changed, and the earlier run didn't record which inputs it had", go())
            said(); put(at + "/seed/proved/one.theorem", "damaged")
            runs_for("the earlier one.theorem is missing or damaged", go())
            put(at + "/seed/proved/one.theorem", text_of(at + "/1/proved/one.theorem"))
            # A wrong source or proof is refused, though the right one is there to take, and nothing is kept of it.
            for n in ("tree/crate/src/lib.rt", "tree/proofs/P.antt"):
                ran, its = go(to(n, "wrong"), code=1)
                self.assertEqual((ran, its["kept"], its["reused"]), (True, {}, {}))
            self.assertFalse(go()[0])
            self.assertNotIn("ANOTHER_VARIABLE", text_of(at + "/env").split())  # a step doesn't see what the key doesn't have
            # The verdict of a run that is put together.
            sums = {k: named[k] for k in ("rattle", "antt", "antt_core")}
            low = {"job": "x86-ground", "run": "2", "reused": {}, "kept": {"low contracts": {"run": "2", "files": entry["reads"], "reads": {}}}}
            top = {"job": "x86-theorems-1", "run": "2", "reused": {"one theorem": "1"}, "kept": {"one theorem": entry}}
            of = lambda **more: [low, top | {"kept": {"one theorem": entry | more}}]
            self.assertEqual(ci_proofs.broken([low, top], sums), [])
            self.assertIn("doesn't count", ci_proofs.broken(of(from_nothing=False), sums)[0])
            self.assertIn("doesn't count", ci_proofs.broken(of(run="3"), sums)[0])
            self.assertIn("nothing says from where", ci_proofs.broken([low, top | {"kept": {}}], sums)[0])
            self.assertIn("that no step here made or took", ci_proofs.broken([top], sums)[0])
            # No step makes the lists of the logic's sums. The verdict's own sums decide, for the side that read one, and no job's word does.
            read = top | {"kept": {"one theorem": entry | {"reads": entry["reads"] | {"hashes-whole": "5"}}}}
            for what, lists, more in (("the same", {"x86": {"hashes-whole": "5"}}, {}), ("another sum", {"x86": {"hashes-whole": "6"}}, {}), ("another list", {"x86": {"hashes-base": "5"}}, {}),
                                      ("another side's", {"arm64": {"hashes-whole": "5"}}, {}), ("none", {}, {}), ("only a job's word", {}, {"lists": {"hashes-whole": "5"}})):
                with self.subTest(what):
                    self.assertEqual(ci_proofs.broken([low | more, read], sums, lists), [] if what == "the same" else ["x86-theorems-1: one theorem read a hashes-whole that no step here made or took"])
            self.assertIn("pin.json says", ci_proofs.broken([low, top], sums | {"rattle": "0"})[0])
            put(at + "/r.json", json.dumps(again | {"commands": [["one theorem (reused)", 0, 0, 0, 0], ["two theorem", 0, 1, 1, 1]]})); put(at + "/needs", "{}"); os.makedirs(at + "/results"); os.replace(at + "/r.json", at + "/results/r.json")
            heard = io.StringIO()
            # A pin at a run that didn't note how it ran its steps, as the first one's. A later pin has no `seed_step`, and says nothing of that.
            with unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: named), unittest.mock.patch.multiple(ci_proofs, TOGETHER=True, faults=lambda *_: [], broken=lambda *_: []), contextlib.redirect_stdout(heard), self.assertRaises(SystemExit) as end:
                ci_proofs.verdict(list(ci_proofs.PARTS), at + "/results", at + "/needs")
            self.assertEqual(end.exception.code, 0)
            self.assertIn("its steps saw the runner's whole environment", heard.getvalue())
            for parts, fault, code in (["arm64"], [], 0), (list(ci_proofs.PARTS), ["one"], 1):
                with unittest.mock.patch.multiple(ci_proofs, TOGETHER=True, faults=lambda *_: [], broken=lambda *_: fault), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as end:
                    ci_proofs.verdict(parts, at + "/results", at + "/needs")
                self.assertEqual(end.exception.code, code)
            self.assertTrue(heard.getvalue().startswith("## ACCEPTED, PUT TOGETHER FROM STEPS PROVED FROM NOTHING: 1 of 2 steps ran now, and 1 are from runs 1"), heard.getvalue()[:300])
            self.assertIn("Whether the new one accepts them is said by the next full run", heard.getvalue())

    def test_a_green_run_says_whether_it_is_the_full_check(self):
        """No fault ends green, whatever ran. `full` is yes only for every part with no step of an earlier run, and no release takes another."""
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/results"); put(at + "/needs", "{}")
            ran = {"job": "arm64-ground", "commands": [["one theorem", 0, 1, 1, 1]], "steps": {}, "used": {}, "reused": {}, "kept": {}}
            taken = ran | {"commands": [["one theorem (reused)", 0, 0, 0, 0]], "reused": {"one theorem": "1"}}
            every = list(ci_proofs.PARTS)
            for what, result, parts, fault, code, full, short in (("all, from nothing", ran, every, [], 0, "yes", "ACCEPTED, 0 of 1 steps reused, the full check"),
                                                                 ("a step taken", taken, every, [], 0, "no", "ACCEPTED, 1 of 1 steps reused, no full check from nothing"),
                                                                 ("only a part", ran, ["arm64"], [], 0, "no", "ACCEPTED, 0 of 1 steps reused, no full check from nothing"),
                                                                 ("a fault", ran, every, ["one"], 1, "no", "FAILED")):
                with self.subTest(what):
                    put(at + "/results/a.json", json.dumps(result)); put(at + "/output", "")
                    with unittest.mock.patch.object(ci_proofs, "faults", lambda *_: fault), unittest.mock.patch.object(ci_proofs, "other_scripts", lambda _: []), unittest.mock.patch.object(ci_proofs, "told_library", lambda _: []), \
                         unittest.mock.patch.dict(os.environ, {"COMMIT": "c" * 40, "RUN": "2", "GITHUB_OUTPUT": at + "/output", "GITHUB_STEP_SUMMARY": ""}), contextlib.redirect_stdout(io.StringIO()) as heard, self.assertRaises(SystemExit) as end:
                        ci_proofs.verdict(parts, at + "/results", at + "/needs")
                    self.assertEqual((end.exception.code, text_of(at + "/output")), (code, f"said={short}\nfull={full}\n"))
                    self.assertIn(f"\nfull: {full}. Commit", heard.getvalue())
            flow = text_of(os.path.join(ci_proofs.REPO, ".github/workflows/ci-proofs.yml"))
            self.assertIn('name: "${{ needs.verdict.outputs.said }} (full: ${{ needs.verdict.outputs.full }})"', flow)
            self.assertIn("id: verdict", flow)

    def test_what_the_report_says(self):
        """Each origin is told as the entry has it. An old entry says nothing about it, and neither does the report, unless pin.json names its run."""
        new = {"run": "5", "commit": "a" * 40, "from_nothing": True, "key": "k1"}
        results = [{"job": "x86-ground", "commands": [["s", 0, 1, 1, 1]] * 7, "kept": {"a theorem": new, "b theorem": new | {"from_nothing": False, "run": "6"}, "c theorem": {"run": "7", "key": "k3"}, "d theorem": {"run": "8", "key": "k4"}},
                    "reused": {"a theorem": "5", "b theorem": "6", "c theorem": "7", "d theorem": "8"}, "anew": {"e theorem": "x has changed; y is new", "f theorem": "x has changed"}}]
        with unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: {"run": "8", "seed_step": ci_proofs.STEP}): short, each = map("\n".join, ci_proofs.reuse(results))
        self.assertIn("4 steps are accepted with the store", short)
        self.assertIn("2 that could have been taken ran now, and 1 more are never taken", short)
        for its in ("run 5, commit aaaaaaaaa, from nothing", "run 6, commit aaaaaaaaa, not from nothing", "run 7, origin not recorded", "run 8, from nothing, as pin.json says of that run"): self.assertIn(f"- 1 from {its}\n", short + "\n")
        self.assertIn("- 2: x has changed\n- 1: y is new", short)
        self.assertIn("| x86-ground | c theorem | k3 | run 7, origin not recorded |", each)
        self.assertIn("| x86-ground | e theorem | | ran now: x has changed; y is new |", each)
        self.assertNotIn("proved from nothing", short + each)

    def test_steps_are_found_under_another_jobs_name(self):
        """A new cut of the jobs costs nothing: a job takes each of its steps from the newest good run of whichever job had it."""
        with tempfile.TemporaryDirectory() as at:
            put(at + "/rattle", "r"); own = ci_proofs.sum_of(at + "/rattle")
            def said(job, run, steps, finished=True):
                return {"job": job, "run": run, "commit": "c", "used": {"rattle": own}, "made": {job + ".tar.zst": "s"}, "finished": finished,
                        "kept": {n: {"run": run, "key": "k" + run, "files": {f"{n.replace(' ', '.')}": "s"}} for n in steps}}
            # The crate's steps were in two jobs of another cut, and a newer job that failed has one too.
            has = {("x86-long-1", "1"): said("x86-long-1", "1", ["proof_terms theorem"]),
                   ("x86-shared-9", "2"): said("x86-shared-9", "2", ["proof_terms typing", "other theorem"]),
                   ("x86-shared-4", "3"): said("x86-shared-4", "3", ["proof_terms theorem"], finished=False),
                   ("x86-all-1", "4"): said("x86-all-1", "4", ["proof_terms theorem"])}
            fetched = []
            def download(run, name, folder, repo):
                os.makedirs(folder, exist_ok=True)
                job = name.removeprefix("result-")
                if name.startswith("result-"): put(f"{folder}/{job}.json", json.dumps(has[job, run]))
                else: fetched.append((name, run)); put(f"{folder}/{name}.tar.zst")
            def unpack(archive, out, sum=None):
                job = os.path.basename(archive).removesuffix(".tar.zst")
                os.makedirs(out + "/proved")
                for (name, _), its in has.items():
                    if name == job: [put(f"{out}/proved/{n}") for it in its["kept"].values() for n in it["files"]]
            def gh(_, path):
                if "/jobs" in path: return json.dumps({"jobs": []})
                return json.dumps({"artifacts": [{"name": "result-" + job, "expired": False} for job, _ in has]})
            with unittest.mock.patch.multiple(ci_proofs, TOGETHER=False, DAILY=False, unpack=unpack, fresh=lambda *_: "x86 proof_terms theorem\nx86 proof_terms typing\n"), \
                    unittest.mock.patch.multiple(tools, download=download, gh=gh, runs_with=lambda name, _: [run for job, run in has if "result-" + job == name]), \
                    unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "RATTLE": at + "/rattle", "RUN": "9"}), contextlib.redirect_stdout(io.StringIO()):
                ci_proofs.earlier("x86-long-1", at + "/earlier")
            found = json.loads(text_of(at + "/earlier/result.json"))
            self.assertEqual({n: it["run"] for n, it in found["kept"].items()}, {"proof_terms theorem": "1", "proof_terms typing": "2"})
            self.assertEqual(sorted(os.listdir(at + "/earlier/proved")), ["proof_terms.theorem", "proof_terms.typing"])
            self.assertEqual(sorted(fetched), [("x86-long-1", "1"), ("x86-shared-9", "2")])

    def test_whose_steps_count(self):
        """To put a check together, `earlier` takes the run with the most steps that count: the pin's own, or one that was started on main."""
        with tempfile.TemporaryDirectory() as at:
            put(at + "/rattle", "r"); own = ci_proofs.sum_of(at + "/rattle")
            entry = {"key": "k", "exact": "e", "said": False, "files": {}, "from_nothing": True}
            branch = {"1": "work", "2": "work", "3": "main", "4": "main"}
            has = {"1": {"a": entry}, "2": dict.fromkeys("abcd", entry), "3": dict.fromkeys("ab", entry), "4": {n: entry | {"from_nothing": n == "a"} for n in "abc"}}
            taken, red = [], {}
            def download(run, name, folder, repo):
                os.makedirs(folder, exist_ok=True)
                if name.startswith("result-"): put(f"{folder}/x86-ground.json", json.dumps({"job": "x86-ground", "run": run, "commit": "c", "used": {"rattle": own}, "made": {"x86-ground.tar.zst": "s"}, "finished": True, "kept": {n: {"run": run, **it} for n, it in has[run].items()}}))
                else: taken.append(run)
            def which(runs):
                taken.clear()
                with (unittest.mock.patch.multiple(ci_proofs, TOGETHER=True, unpack=lambda *_: None), unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: {"run": "1", "seed_step": ""}),
                      unittest.mock.patch.multiple(tools, download=download, runs_with=lambda *_: iter(runs), gh=lambda _, path: json.dumps({"jobs": [{"name": "tool-tests", "conclusion": red.get(path.split("/")[-2], "success")}]} if "/jobs" in path else {"head_branch": branch[path.split("/")[-1]]})),
                      unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "RATTLE": at + "/rattle", "RUN": "9"}), contextlib.redirect_stdout(io.StringIO())): ci_proofs.earlier("x86-ground", at + "/earlier")
                return taken
            self.assertEqual(which(["4", "3", "2"]), ["3"])
            self.assertEqual(which(["2"]), ["1"])  # the pin's own is on a branch here, and pin.json names it
            red.update({"3": "failure"})
            self.assertEqual(which(["4", "3", "2"]), ["1"])  # a run whose tools failed their tests gives nothing, so the pin's own is left
            # The ordinary mode, and a daily run, which also looks at the run that its checker is from.
            def ordinary(runs, **more):
                with unittest.mock.patch.multiple(ci_proofs, TOGETHER=False, **more): return which_in(runs)
            def which_in(runs):
                taken.clear()
                with (unittest.mock.patch.object(ci_proofs, "unpack", lambda *_: None), unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: {"daily": {"run": "2"}}),
                      unittest.mock.patch.multiple(tools, download=download, runs_with=lambda *_: iter(runs), gh=lambda _, path: json.dumps({"jobs": [{"name": "tool-tests", "conclusion": red.get(path.split("/")[-2], "success")}]})),
                      unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "a/b", "RATTLE": at + "/rattle", "RUN": "9"}), contextlib.redirect_stdout(io.StringIO())): ci_proofs.earlier("x86-ground", at + "/earlier")
                return taken
            self.assertEqual(ordinary(["3", "4"], DAILY=False), ["4"])  # in progress, cancelled or failed tests: passed over
            self.assertEqual(ordinary(["3"], DAILY=False), [])
            self.assertEqual(ordinary(["3"], DAILY=True), ["2"])
            red.update({"2": None})
            self.assertEqual(ordinary(["3"], DAILY=True), [])

    def test_a_daily_run(self):
        pin = ci_proofs.pin
        folders = pin.built_in_logic()
        self.assertIn("rattle/logic/contracts/", folders)
        self.assertNotIn("rattle/logic/darwin/", folders)  # an input in the keys, which the compiler doesn't hold to its own
        stopping = ["antt/src/lib.rs", "rattle/bootstrap/steps.sh", "rattle/bazel/BUILD.bazel", "rattle/compiler/antt-facade/src/lib.rt", "x86-model/a", "rattle/logic/contracts/src/Lib.antt"]
        going = ["rattle/compiler/cli/src/steps.rt", "rattle/compiler/backend/codegen/src/lib.rt", "rattle/logic/darwin/src/Lib.antt", "rattle/logic/contracts/README.md", "rattle/library/std/src/lib.rt"]
        with unittest.mock.patch.object(pin, "names", lambda *_: stopping + going): self.assertEqual(pin.stops("a", "b"), stopping)
        jobs = [{"name": n, "conclusion": "success", "steps": [{"name": pin.PINNING, "conclusion": "skipped"}]} for n in sorted(pin.GROUNDS)]
        def ended(jobs, its=None):
            answers = [json.dumps({"status": "completed", "head_sha": "c"}), json.dumps({"total_count": len(jobs), "jobs": jobs})]
            named = {"run": "1", "commit": "x", "daily": its or {"run": "7", "commit": "c", "rattle": "ab" * 32}}
            with unittest.mock.patch.object(pin, "pin", lambda: named), unittest.mock.patch.object(pin.tools, "gh", lambda *w: answers["/jobs" in w[1]]), \
                    unittest.mock.patch.dict(os.environ, GITHUB_REPOSITORY="a/b", DAILY="yes"), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pin.name(), "pin-" + "ab" * 16)
                pin.same_red()
        ended(jobs)
        with self.assertRaisesRegex(SystemExit, "no green quick-ground"): ended([j for j in jobs if j["name"] != "quick-ground"])
        with self.assertRaisesRegex(SystemExit, "checked with a pinned checker"): ended([jobs[0] | {"steps": [{"name": pin.PINNING, "conclusion": "success"}]}, *jobs[1:]])
        with self.assertRaisesRegex(SystemExit, "red in arm64-theorems-1"): ended(jobs + [{"name": "arm64-theorems (1)", "conclusion": "failure"}])
        # The step by that name is the one that the workflow has, and it runs for a daily run.
        flow = text_of(os.path.join(ci_proofs.REPO, ".github/workflows/ci-proofs.yml"))
        self.assertIn(f"      - name: {pin.PINNING}\n        id: pin\n        if: env.PUT_TOGETHER == 'yes' || env.DAILY == 'yes'\n", flow)
        self.assertIn("needs: [tool-tests, plan,", flow)

    def test_the_plan_guards_the_pinned_checker(self):
        """plan.sh is what the workflow runs, and `guard` is what stops a daily run."""
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/repo/rattle/tools/ci-proofs"); os.makedirs(at + "/bin")
            put(at + "/repo/rattle/tools/ci-proofs/plan.sh", text_of(ci_proofs.HERE + "/plan.sh"))
            git = ["git", "-C", at + "/repo", "-c", "user.name=a", "-c", "user.email=a@b", "-c", "commit.gpgsign=false"]
            for words in (["init", "-q"], ["add", "."], ["commit", "-qm", "a"]): subprocess.run(git + words, check=True)
            put(at + "/bin/python3", f'#!/bin/sh\necho "$@" >> {at}/said\ncase "$*" in *"pin.py guard"*) exit 1;; esac\n'); os.chmod(at + "/bin/python3", 0o755)
            for name, guarded in (("DAILY", True), ("PUT_TOGETHER", True), ("FROM_NOTHING", False)):
                put(at + "/said")
                env = {**os.environ, "PATH": f"{at}/bin:{os.environ['PATH']}", "TESTS_APART": "yes", name: "yes"}
                r = subprocess.run(["bash", at + "/repo/rattle/tools/ci-proofs/plan.sh", "all"], env=env, capture_output=True, text=True)
                self.assertEqual("pin.py guard" in text_of(at + "/said"), guarded, name + r.stdout)
                self.assertEqual(r.returncode != 0, guarded, name + r.stdout)

    def test_the_notices_script_stops_no_daily_run(self):
        """notices.sh copies license texts and makes nothing of the checker. It alone is left out: nothing runs it in a build or a
        check, and the files beside it still stop a run."""
        pin, out = ci_proofs.pin, "rattle/bootstrap/notices.sh"
        beside = ["rattle/bootstrap/notices.sh.in", "rattle/bootstrap/notices.md", "rattle/bootstrap/steps.sh", "rattle/bootstrap/image/Cargo.toml"]
        with unittest.mock.patch.object(pin, "names", lambda *_: [out, *beside]): self.assertEqual(pin.stops("a", "b"), beside)
        # A run that is put together didn't count it either, and no key of a proof step's parts had it: the tools don't read it.
        self.assertFalse(pin.is_guarded(out, set(), set()))
        for part in tools.PARTS: self.assertFalse(tools.is_read(out, part), part)
        for path in tools.tracked():
            if path != out and path.endswith((".sh", ".bzl", ".bazel")) and path.startswith(("rattle/bootstrap/", "rattle/bazel/", "rattle/tools/ci-proofs/")):
                self.assertNotIn("notices.sh", text_of(os.path.join(ci_proofs.REPO, path)), path)

    def test_the_bootstrap_proofs_stop_no_daily_run_and_are_named(self):
        """bootstrap/proof/ is judged by AnTT and is no part of the checker. Every other file below rattle/bootstrap/ still stops,
        but for notices.sh, and a daily verdict names the proofs that differ."""
        pin = ci_proofs.pin
        every = [p for p in tools.tracked() if p.startswith("rattle/bootstrap/")]
        proofs = [p for p in every if p.startswith("rattle/bootstrap/proof/")]
        others = [p for p in every if p not in proofs and p != "rattle/bootstrap/notices.sh"]
        self.assertIn("rattle/bootstrap/proof/src/Theorem.antt", proofs)
        self.assertIn("rattle/bootstrap/Compiled.antt", others)
        near = ["rattle/bootstrap/proof.sh", "rattle/bootstrap/proofs/A.antt"]
        with unittest.mock.patch.object(pin, "names", lambda *_: every + near): self.assertEqual(pin.stops("a", "b"), others + near)
        for part in tools.PARTS:
            for path in proofs: self.assertFalse(tools.is_read(path, part), path)
        with unittest.mock.patch.object(pin, "names", lambda *_: proofs + ["README.md"]), unittest.mock.patch.object(pin, "crates", lambda: (set(), set())), \
                unittest.mock.patch.object(pin, "behind_links", lambda *_: set()):
            self.assertEqual(pin.daily_changed("a", "b"), sorted(proofs))
            self.assertEqual(pin.changed("a", "b"), [])  # a run that is put together is as before

    def test_a_link_of_what_stops_a_daily_run(self):
        """Many of the logic's sources are links to third_party, and git's list of changes has only the file there."""
        behind = "rattle/third_party/nola/logic/ownership/src/Stored/World.antt"
        other = "rattle/third_party/nola/NOTICE.md"
        with unittest.mock.patch.object(ci_proofs.pin, "names", lambda *_: [behind, other]):
            self.assertEqual(ci_proofs.pin.stops("a", "b"), [behind])

    def test_the_verdict_of_a_daily_run(self):
        its = {"run": "7", "commit": "c" * 40, "rattle": "ab" * 32, "antt": "cd" * 32, "antt_core": "ef" * 32}
        sums = {k: its[k] for k in ("rattle", "antt", "antt_core")}
        def told(**more):
            with tempfile.TemporaryDirectory() as at:
                os.makedirs(at + "/results")
                put(at + "/needs", json.dumps({n: {"result": "success"} for n in ("plan", "tool-tests")}))
                env = {"COMMIT": "d" * 40, "RUN": "9", "REUSE": "yes", "NEW_SUM": "12" * 32} | {f"{k.upper()}_SUM": v for k, v in (sums | more).items()}
                with (unittest.mock.patch.multiple(ci_proofs, DAILY=True, expected=lambda _: {}), unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: {"daily": its}),
                      unittest.mock.patch.multiple(ci_proofs.pin, have=lambda _: None, daily_changed=lambda *_: ["rattle/compiler/cli/src/steps.rt"]),
                      unittest.mock.patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()) as heard, self.assertRaises(SystemExit) as end):
                    ci_proofs.verdict(list(ci_proofs.PARTS), at + "/results", at + "/needs")
                return end.exception.code, heard.getvalue()
        code, said = told()
        self.assertEqual(code, 0, said)
        self.assertTrue(said.startswith(f"## ACCEPTED BY THE PINNED COMPILER (daily): rattle {'ab' * 8}, itself accepted at {'c' * 9} in run 7, accepts these sources."), said[:300])
        for text in ("full: no.", "doesn't say that the commit's own compiler accepts", "- `rattle/compiler/cli/src/steps.rt`", "12" * 32): self.assertIn(text, said)
        code, said = told(rattle="0" * 64)
        self.assertEqual(code, 1)
        self.assertIn("pin.json's daily checker has", said)


    def test_preflight(self):
        """Each kind of reference is broken once, in the texts that it reads and not on the disk. Then a result in a small repository of its own."""
        import preflight
        def told(change=lambda path, text: text, **more):
            for f in (preflight.text_of, preflight.declared): f.cache_clear()
            read, own = preflight.text_of, functools.cache(lambda path: change(path, read(path)))
            preflight.faults.clear()
            with unittest.mock.patch.dict(sys.modules), unittest.mock.patch.multiple(preflight, text_of=own, by_itself=lambda *_: None, **more):
                for name in ("prove", "layers", "parts"): sys.modules.pop(name, None)  # another test may have made it x86's
                preflight.look()
            preflight.declared.cache_clear()
            return list(preflight.faults)
        self.assertEqual(told(), [])
        line = 1 + text_of(f"{ci_proofs.ARM64}/prove.py").split('"a return that pops 16 bytes"')[0].count("\n")
        self.assertTrue(told(lambda path, text: text.replace("pop_word = 0xF8408490", "p") if path.endswith("specs/Encoding.antt") else text)[0].startswith(f"rattle/compiler/backend/arm64/prove.py:{line}: "))
        for end, old, new, said in (("quick/src/encode/words.rt", "pub fn release<level l>", "pub fn let_go<level l>", "names words.release"),
                                    ("quick/src/encode/words.rt", "pub fn release<level l>", "pub fn more<level l>(out: &mut Encoder) {}\npub fn release<level l>", "is written for"),
                                    ("specs/Encoding.antt", "pop_word = 0xF8408490", "popping = 0xF8408490", "a return that pops 16 bytes"),
                                    ("darwin/lemmas/Example.antt", "are_outside", "lie_outside", "declares calls_are_outside"),
                                    ("arm64/statements.tsv", "Rattle-assembler-", "Rattle-a_gone_crate-", "which the script doesn't prove"),
                                    # A row that `|=` adds, and one that `solved` changes.
                                    ("darwin/lemmas/Correct.antt", "end + 65536 ≤ process.registers.sp", "end + 1 ≤ process.registers.sp", "a stack below a program with arguments"),
                                    ("darwin/lemmas/Loading.antt", "rw outside refl", "rw outer refl", "a pointer in the first page")):
            with self.subTest(said): self.assertIn(said, "\n".join(told(lambda path, text: text.replace(old, new) if path.endswith(end) else text)))
        # A name that no source has, as in the two rows that run 51665253872 didn't count. One that the row declares itself passes.
        word = "pop_word = 0xF8408490"
        def rows_with(new):
            load = ci_proofs.load
            def with_row(out="/none"):
                its = load(out); its.WRONG_WORDS = [*its.WRONG_WORDS, ("a row of the test", word, new, "Words")]; return its
            with unittest.mock.patch.object(ci_proofs, "load", with_row): return [f for f in told() if "a row of the test" in f or "brings in" in f]
        self.assertEqual([f.split(": no source has the name ")[1] for f in rows_with(word + " given is_far_word")], ["is_far_word, which the row brings in"])
        self.assertEqual(rows_with(word + " given is_far_word\n  is_far_word : ℕ"), [])
        self.assertEqual(rows_with(word + " (λ is_far_word. is_far_word) -- and is_near_nothing"), [])
        load = ci_proofs.load
        def with_another(out="/none"): its = load(out); its.WRONG_ANOTHER = [("one", 2)]; return its
        with unittest.mock.patch.object(ci_proofs, "load", with_another): self.assertIn("doesn't know the shape of WRONG_ANOTHER", told()[0])
        with tempfile.TemporaryDirectory() as at:
            git = lambda *words: subprocess.run(["git", "-C", at, "-c", "user.name=a", "-c", "user.email=a", *words], check=True, capture_output=True, text=True).stdout
            os.makedirs(at + "/read"); put(at + "/read/a", "1"); put(at + "/another", "1"); put(at + "/program", "p")
            git("init", "-q"); git("add", "."); git("commit", "-q", "-m", "one")
            def found():
                for f in (preflight.text_of, preflight.files): f.cache_clear()
                preflight.faults.clear(); preflight.results(); return list(preflight.faults)
            with unittest.mock.patch.object(preflight, "ROOT", at):
                preflight.note(at + "/o.measured.json", "HEAD", at + "/program", "/any/where/o.log", ["read", "another"])
                its = json.loads(text_of(at + "/o.measured.json"))
                with self.assertRaisesRegex(SystemExit, "as soon as it is added"): preflight.note(at + "/read/o.measured.json", "HEAD", at + "/program", "o.log", ["read"])
                with self.assertRaisesRegex(SystemExit, "doesn't have gone"): preflight.note(at + "/p.measured.json", "HEAD", at + "/program", "o.log", ["gone"])
                self.assertEqual((its["log"], its["read"]["read"], len(its["compiler"])), ("o.log", git("rev-parse", "HEAD:read").strip(), 64))
                put(at + "/README.md", "[here](o.measured.json)\n"); put(at + "/other", "1"); git("add", "."); git("commit", "-q", "-m", "two")
                self.assertEqual(found(), [])  # nothing that it read has changed
                put(at + "/read/a", "2"); put(at + "/README.md", "[here](gone.measured.json)\n"); git("add", "."); git("commit", "-q", "-m", "three")
                self.assertIn("read is now", found()[0]); self.assertIn("names the result gone.measured.json", found()[1])
                put(at + "/o.measured.json", json.dumps(its | {"old": "for history"})); self.assertEqual(len(found()), 1)
            for f in (preflight.text_of, preflight.files): f.cache_clear()

    def test_the_pin(self):
        folders, used = ci_proofs.pin.crates()
        counts = lambda path: ci_proofs.pin.is_guarded(path, folders, used)
        for path in ("antt/crates/antt-elab/src/lib.rs", "rattle/logic/semantics/integers/src/Any.antt", "rattle/bootstrap/steps.sh", "rattle/compiler/lower/src/lib.rt", "rattle/compiler/cli/rattle/src/proofs.rt",
                     "rattle/compiler/cli/src/disk.rt", "rattle/compiler/proving/prover/src/contracts.rt", "rattle/compiler/backend/x86/assembler/src/lib.rt", "rattle/compiler/backend/object/src/lib.rt",
                     "rattle/compiler/backend/a_new_crate/src/lib.rt", "rattle/compiler/a_new_crate/src/lib.rt"): self.assertTrue(counts(path), path)
        for path in ("rattle/library/std/src/lib.rt", "rattle/compiler/backend/macho/src/lib.rt", "rattle/compiler/backend/runtime/darwin/shim.c", "rattle/compiler/backend/arm64/prove.py", "rattle/compiler/lower/proofs/Any.antt",
                     "rattle/compiler/cli/rattle/src/build.rt", "rattle/tools/ci-proofs/ci_proofs.py", "README.md"): self.assertFalse(counts(path), path)
        # A guarded link leads to a file of third_party, and that one counts as well. Its neighbours that no such link names don't.
        behind, link = ci_proofs.pin.behind_links(folders, used), "rattle/logic/semantics/integers/src/Integer.antt"
        there = os.path.relpath(os.path.realpath(f"{ci_proofs.REPO}/{link}"), ci_proofs.REPO)
        self.assertTrue(there.startswith("rattle/third_party/") and there in behind)
        names = [there, "rattle/third_party/a_new_one/LICENSE", "README.md", link]
        with unittest.mock.patch.object(ci_proofs.pin, "behind_links", lambda *_: behind), unittest.mock.patch.object(ci_proofs.pin.subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 0, "\0".join(names) + "\0", "")), \
                unittest.mock.patch.object(ci_proofs.pin, "crates", lambda: (folders, used)):
            self.assertEqual(ci_proofs.pin.changed("a", "b"), [there, link])
        its = ci_proofs.pin.pin()
        self.assertEqual([len(its[k]) for k in ("rattle", "antt", "antt_core", "commit")], [64, 64, 64, 40])

    def test_a_pin_at_a_run_with_red_jobs(self):
        pin = ci_proofs.pin
        def ended(red, said, status="completed", commit="c"):
            jobs = [{"name": "arm64-ground", "conclusion": "success"}, {"name": "hardware", "conclusion": "skipped"}, {"name": "verdict", "conclusion": "failure"}] + [{"name": n, "conclusion": c} for n, c in red]
            answers = [json.dumps({"status": status, "head_sha": commit}), json.dumps({"total_count": len(jobs), "jobs": jobs})]
            with unittest.mock.patch.object(pin, "pin", lambda: {"run": "7", "commit": "c", "red": said}), unittest.mock.patch.object(pin.tools, "gh", lambda *w: answers["/jobs" in w[1]]), \
                    unittest.mock.patch.dict(os.environ, GITHUB_REPOSITORY="a/b"), contextlib.redirect_stdout(io.StringIO()) as heard:
                pin.same_red()
            return heard.getvalue()
        self.assertEqual(ended([], {}), "the pin's run is green\n")
        self.assertIn("but for arm64-wrong-3, o3-wrong-10", ended([("arm64-wrong (3)", "failure"), ("o3-wrong (10)", "cancelled")], {"arm64-wrong-3": "a", "o3-wrong-10": "b"}))
        self.assertIn("but for quick-recheck, recheck", ended([("quick-recheck", "failure"), ("recheck", "failure")], {"quick-recheck": "a", "recheck": "b"}))
        for job in ("quick-recheck", "recheck", "o3-recheck"): self.assertFalse(ci_proofs.may_keep(job))  # which is why they may be red
        for red, said, more, why in (([("arm64-wrong (3)", "failure")], {}, {}, "red in arm64-wrong-3, and pin.json names none"),
                                     ([], {"arm64-wrong-3": "a"}, {}, "red in no job, and pin.json names arm64-wrong-3"),
                                     ([("arm64-theorems (1)", "failure")], {"arm64-theorems-1": "a"}, {}, "only jobs with wrong variants and second checks"),
                                     ([("hardware", "cancelled")], {"hardware": "a"}, {}, "only jobs with wrong variants and second checks"),
                                     ([("hardware", "cancelled")], {}, {}, "red in hardware, and"),
                                     ([("arm64-wrong (3)", "failure")], {"arm64-wrong-3": " "}, {}, "each with a reason"),
                                     ([], {}, {"status": "in_progress"}, "hasn't ended"), ([], {}, {"commit": "d"}, "is of commit d")):
            with self.subTest(why), self.assertRaisesRegex(SystemExit, why): ended(red, said, **more)

    def test_a_job_with_wrong_variants_goes_on_after_a_bad_row(self):
        class Surprise(Exception): pass
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/tree"); put(at + "/source", "right"); os.symlink(at + "/source", at + "/tree/file")
            rows = [("first", "bad"), ("second", "good"), ("third", "bad"), ("fourth", "good")]
            def wrong_theorems(tree, proof):  # as prove.py's: it stops at its first bad row, and leaves the tree changed
                for name, kind in prove.WRONG_THEOREMS:
                    self.assertTrue(os.path.islink(tree + "/file"), f"{name} sees the change of the row before")
                    os.remove(tree + "/file"); put(tree + "/file", "wrong"); put(tree + "/more", name)
                    if kind == "bad": raise Surprise(f"{name}: refused, but that shows nothing: x")
                    print(f"refused in here: {name}"); os.remove(tree + "/file"); os.remove(tree + "/more"); os.symlink(at + "/source", tree + "/file")
            def wrong_programs(tree, proof):  # its second list is built together
                for name, *_ in prove.WRONG_PROGRAMS: print(f"refused in there: {name}")
                raise Surprise("an error in the wrong code of codegen shows nothing: y")
            prove = types.SimpleNamespace(OUT=at, Surprise=Surprise, Proof=lambda *_: None, WRONG_WORDS=[], WRONG_THEOREMS=list(rows), wrong_theorems=wrong_theorems,
                                          wrong_programs=wrong_programs, WRONG_PROGRAMS=[("a program",)], WRONG_CODE=[("one code",), ("another",)])
            steps, heard = [], io.StringIO()
            with unittest.mock.patch.multiple(ci_proofs, of_order=lambda _: set(), measured=lambda *_: None,
                                              ), \
                    contextlib.redirect_stdout(heard), self.assertRaises(Surprise) as end:
                ci_proofs.wrong(prove, at + "/tree", [*(f"theorem {n}" for n, _ in rows), "several wrong_programs"], types.SimpleNamespace(step=lambda name, *_: steps.append(name)),
                                ci_proofs.Recorder(None, at + "/tree"))
            self.assertEqual(str(end.exception).split("in the log: ")[1], "first; third; wrong_programs: all of one code, another")
            self.assertEqual(steps, ["arm64 wrong one refused: second", "arm64 wrong one refused: fourth", "arm64 wrong one refused: a program, a program"])
            self.assertEqual(os.readlink(at + "/tree/file"), at + "/source"); self.assertFalse(os.path.exists(at + "/tree/more"))
            self.assertEqual(text_of(at + "/source"), "right")
            for name in ("first", "third"): self.assertIn(f"FAILED: {name}: refused", heard.getvalue())

    def test_no_step_of_a_job_that_failed(self):
        with tempfile.TemporaryDirectory() as at:
            put(at + "/rattle", "r"); own = ci_proofs.sum_of(at + "/rattle")
            for finished in (True, False):
                def download(run, name, folder, repo):
                    os.makedirs(folder)
                    put(f"{folder}/{'j.json' if name.startswith('result-') else 'j.tar.zst'}", json.dumps({"job": "j", "run": run, "commit": "c", "used": {"rattle": own}, "kept": {"a": {}}, "made": {"j.tar.zst": "s"}, "finished": finished}))
                with unittest.mock.patch.multiple(tools, runs_with=lambda *_: ["7"], download=download, gh=lambda *_: '{"jobs": []}'), unittest.mock.patch.object(ci_proofs, "unpack", lambda *_: None), \
                        unittest.mock.patch.dict(os.environ, GITHUB_REPOSITORY="a/b", RATTLE=at + "/rattle"), contextlib.redirect_stdout(io.StringIO()) as heard:
                    ci_proofs.earlier("j", at + "/earlier")
                self.assertEqual(os.path.exists(at + "/earlier"), finished)
                self.assertEqual("nothing is taken from it" in heard.getvalue(), not finished)

    def test_the_input_of_the_tools(self):
        for path, part, is_in in (("rattle/compiler/mir/src/lib.rt", "tools", True), ("rattle/compiler/mir/src/lib.rt", "image", False), ("antt/crates/antt/src/main.rs", "antt", True),
                                  ("rattle/compiler/mir/lemmas/A.antt", "tools", False), ("rattle/compiler/mir/tests/src/lib.rt", "tools", False), ("rattle/compiler/resolve/src/tests/a.rt", "tools", True),
                                  ("rattle/compiler/backend/arm64/assembler/src/lib.rt", "tools", False), ("rattle/compiler/backend/abi/tables/model/src/A.antt", "tools", True), ("rattle/logic/sep/src/A.antt", "tools", True)):
            self.assertEqual(tools.is_read(path, part), is_in, path)
        kept = tools.ROOT
        with tempfile.TemporaryDirectory() as at:
            tools.ROOT = at = os.path.realpath(at)
            try:
                for path in ("antt/a.rs", "rattle/third_party/x/b.rt", "rattle/third_party/unused", "rattle/compiler/c/lemmas/L.antt"): os.makedirs(os.path.dirname(f"{at}/{path}"), exist_ok=True); put(f"{at}/{path}", "1")
                os.makedirs(at + "/rattle/compiler/c/src"); os.symlink("../../../third_party/x/b.rt", at + "/rattle/compiler/c/src/b.rt")
                self.assertEqual(tools.inputs("tools"), ["antt/a.rs", "rattle/compiler/c/src/b.rt", "rattle/third_party/x/b.rt"])
                os.environ |= {"SEED_SHA256": "s", "ImageOS": "o", "ImageVersion": "v"}
                keys = lambda: [tools.key(p) for p in ("antt", "tools")]
                before = keys()
                put(at + "/rattle/compiler/c/lemmas/L.antt", "2"); self.assertEqual(keys(), before)
                put(at + "/rattle/third_party/x/b.rt", "2"); after = keys()  # only the link's target
                self.assertEqual((after[0], after[1] == before[1]), (before[0], False))
                os.chmod(at + "/antt/a.rs", 0o755); self.assertFalse(set(keys()) & {*before, *after})
                last = keys(); os.environ["ImageVersion"] = "w"; self.assertFalse(set(keys()) & set(last))
                os.remove(at + "/rattle/third_party/x/b.rt")
                with self.assertRaisesRegex(SystemExit, "which isn't here"): tools.inputs("tools")
            finally: tools.ROOT = kept

    def test_who_may_have_made_it(self):
        good = {"path": tools.WORKFLOW + "@main", "event": "workflow_dispatch", "head_repository": {"full_name": "a/b"}, "repository": {"full_name": "a/b"}}
        kept = tools.gh
        try:
            for change, is_ours in (({}, True), ({"event": "schedule"}, True), ({"event": "pull_request"}, False), ({"event": "pull_request_target"}, False), ({"path": ".github/workflows/other.yml"}, False),
                                    ({"head_repository": {"full_name": "fork/b"}}, False)):
                tools.gh = lambda *_: json.dumps({**good, **change})
                self.assertEqual(tools.is_ours("1", "a/b"), is_ours, change)
            # The workflow that builds the daily checker counts only where it's asked for by name, as pin.py does.
            tools.gh = lambda *_: json.dumps({"path": pin.MADE_BY, "event": "workflow_dispatch", "head_repository": {"full_name": "a/b"}, "repository": {"full_name": "a/b"}})
            self.assertFalse(tools.is_ours("1", "a/b"))
            self.assertTrue(tools.is_ours("1", "a/b", (tools.WORKFLOW, pin.MADE_BY)))
        finally: tools.gh = kept

    def test_keeping_the_tools(self):
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/t/generated"); put(at + "/t/rattle", "r"); put(at + "/t/generated/a", "a")
            os.environ |= {"GITHUB_RUN_ID": "7", "GITHUB_REPOSITORY": "a/b"}
            with contextlib.redirect_stdout(io.StringIO()): tools.keep("tools-k", at + "/t", at + "/k.tar.zst")
            os.remove(at + "/t/from.json")
            gh, runs, download = tools.gh, tools.runs_with, tools.download
            def fake(run, name, folder, repo): os.makedirs(folder); subprocess.run(["cp", at + "/k.tar.zst", folder], check=True)
            tools.runs_with, tools.download = lambda *_: iter([made_by]), fake
            try:
                for made_by, name, is_taken in (("7", "tools-k", True), ("8", "tools-k", False), ("7", "tools-other", False)):
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): self.assertEqual(tools.fetch(name, at + "/f"), is_taken)
                    if is_taken:
                        with contextlib.redirect_stdout(io.StringIO()): tools.compare(at + "/t", at + "/f")
                        put(at + "/f/rattle", "x")
                        with self.assertRaisesRegex(SystemExit, "other bytes than the kept ones: rattle"): tools.compare(at + "/t", at + "/f")
                # An answer that isn't what it should be, such as a run whose repository is gone, is no more than "there is none".
                tools.runs_with = runs
                tools.gh = lambda *w: json.dumps({"artifacts": [{"name": "tools-k", "expired": False, "created_at": "1", "workflow_run": {"id": 7}}]} if "?" in w[1] else
                                                 {"path": tools.WORKFLOW, "event": "schedule", "head_repository": None, "repository": {"full_name": "a/b"}})
                with contextlib.redirect_stderr(io.StringIO()) as said: self.assertFalse(tools.fetch("tools-k", at + "/f"))
                self.assertIn("couldn't be fetched", said.getvalue())
            finally: tools.gh, tools.runs_with, tools.download = gh, runs, download

    def test_a_list_with_an_unproved_crate(self):
        """`macho` had no theorem once. Here it is said to have none, first while it is in X86, then while it has its theorem_test, and then without that."""
        its, (tests, others) = {"macho": ["cli", "rattle"]}, ci_proofs.theorem_tests()
        without = [c for c in ci_proofs.X86 if c != "macho"]
        with unittest.mock.patch.object(ci_proofs, "UNPROVED", its):
            with self.assertRaisesRegex(SystemExit, "macho is in X86"): ci_proofs.for_x86(ci_proofs.load())
            with unittest.mock.patch.object(ci_proofs, "X86", without):
                with self.assertRaisesRegex(SystemExit, "macho is in UNPROVED, and has a theorem_test now"): ci_proofs.for_x86(ci_proofs.load())
                left = [l for l in tests if l.split(":")[-1] != "macho"]
                self.assertEqual(len(left), len(tests) - 1)
                with unittest.mock.patch.object(ci_proofs, "theorem_tests", lambda: (left, others)):
                    ci_proofs.for_x86(ci_proofs.load())
                    with unittest.mock.patch.object(ci_proofs, "UNPROVED", {"macho": ["cli"]}), self.assertRaisesRegex(SystemExit, "macho is below"): ci_proofs.for_x86(ci_proofs.load())

    def test_the_scripts_that_a_job_loaded(self):
        """One that a script loads in its own way is noted too, and the verdict names it and sees another version of it."""
        base = "rattle/compiler/backend/arm64/"
        with tempfile.TemporaryDirectory() as at:
            code = ("import sys, importlib.util as u; sys.dont_write_bytecode = True; import ci_proofs; ci_proofs.load_script('o3', sys.argv[1]); "
                    "s = u.spec_from_file_location('any', ci_proofs.ARM64 + '/targets.py'); u.module_from_spec(s); s.loader.get_code('any'); print(ci_proofs.json.dumps(ci_proofs.scripts()))")
            its = json.loads(subprocess.run([sys.executable, "-B", "-c", code, at], cwd=os.path.dirname(os.path.abspath(ci_proofs.__file__)), check=True, capture_output=True, text=True).stdout.splitlines()[-1])
        self.assertLessEqual({base + "prove.py", base + "performs/prove.py", base + "targets.py", "rattle/tools/ci-proofs/ci_proofs.py"}, set(its))
        self.assertNotIn(base + "quick/prove.py", its)
        job = {"job": "o3-wrong-1", "finished": True, "scripts": its}
        self.assertEqual(ci_proofs.other_scripts([job]), [])
        self.assertIn("doesn't say", ci_proofs.other_scripts([job | {"scripts": {}}])[0])
        self.assertIn("and the commit has", ci_proofs.other_scripts([job | {"scripts": its | {base + "prove.py": "0"}}])[0])
        self.assertIn("no such file", ci_proofs.other_scripts([job | {"scripts": {base + "gone.py": "0"}}])[0])
        named = ci_proofs.behind_the_variants([job, {"job": "o3-ground", "scripts": {base + "other.py": "0"}}])
        self.assertEqual((set(named), base + "targets.py" in named["o3"], base + "other.py" in named["o3"]), ({"o3"}, True, False))

    def test_a_variant_with_a_proof_of_its_own(self):
        import preflight
        class Its: CRATES, WRONG_THEOREMS = {"arm64_theory": []}, [("x, as the theorem says nothing of order", (["arm64_theory contracts"], []), None), ("y", (["arm64_theory contracts"], []), None)]
        self.assertEqual([ci_proofs.said_accepted(Its, n) for n, *_ in Its.WRONG_THEOREMS], ["arm64 wrong one accepted: x, as the theorem says nothing of order", "arm64 control accepted: y"])
        self.assertEqual([ci_proofs.weight_of(Its, c) for c in (("theorem", "y"), ("word", "z"))], [150, 150])
        row = ["p", "f.antt", "a", "b", None]
        self.assertEqual([ci_proofs.variant_name("o3", r, [row]) for r in (row, ["q", *row[1:]], ["r", *row[1:4], "c contracts", None])], ["o3 wrong one accepted: p", "o3 control accepted: q", "o3 wrong one refused: r"])
        def told(steps, edits, claim):
            preflight.faults.clear(); preflight.of_theorem(Its, "a row", steps, edits, claim); return " ".join(preflight.faults)
        with unittest.mock.patch.multiple(preflight, text_of=lambda path: "old : A\n", place=lambda name: name, row=lambda *_: "here", declared=lambda _: {"known"}):
            both = [("f", "old", "new"), ("f", "new", "newer")]  # the second fits only after the first
            self.assertEqual(told(["arm64_theory contracts"], both, "newer"), "")
            self.assertEqual(told(["arm64_theory contracts"], both, "known"), "")
            self.assertIn("nothing declares old", told(["arm64_theory contracts"], both, "old"))
            self.assertIn("f has 0 of: 'new'", told(["arm64_theory contracts"], both[1:], None))
            self.assertIn("gone contracts isn't a crate and a step", told(["gone contracts"], [], None))
        preflight.faults.clear()

    def test_the_verdict_says_what_is_unproved(self):
        with tempfile.TemporaryDirectory() as at:
            put(at + "/needs", "{}")
            its = {"macho": ["cli", "rattle"]}
            for name, unproved, is_said in ((["x86"], its, True), (["arm64"], its, False), (["x86"], ci_proofs.UNPROVED, False)):
                said, faults = io.StringIO(), ci_proofs.faults
                ci_proofs.faults = lambda *_: []
                try:
                    with unittest.mock.patch.object(ci_proofs, "UNPROVED", unproved), contextlib.redirect_stdout(said), self.assertRaises(SystemExit):
                        ci_proofs.verdict(name, at + "/none", at + "/needs")
                finally: ci_proofs.faults = faults
                self.assertEqual("cli and rattle rest on macho, which has no theorem" in said.getvalue().splitlines()[0], is_said)

    def test_every_crate_is_checked_or_named(self):
        """The list as it is, and then with a name too few, one too many, and one twice."""
        ask = "import sys; sys.dont_write_bytecode = True; import ci_proofs; ci_proofs.UNCHECKED = sys.argv[1]; print(len(ci_proofs.same_unchecked()))"
        text = text_of(ci_proofs.UNCHECKED)
        with tempfile.TemporaryDirectory() as at:
            def its(changed):
                put(at + "/list.md", changed)
                r = subprocess.run([sys.executable, "-B", "-c", ask, at + "/list.md"], cwd=ci_proofs.HERE, capture_output=True, text=True)
                return r.returncode, r.stdout.strip() or r.stderr.strip()
            self.assertEqual(its(text), (0, str(len(ci_proofs.said_unchecked()))))
            self.assertTrue(its(text.replace("`backend`", "it"))[1].startswith("backend has code and rests on a file of ours"))
            self.assertTrue(its(text.replace("`backend`", "`backend`, `link`"))[1].startswith("link is in UNCHECKED.md, but it is checked"))
            self.assertEqual(its(text.replace("`backend`", "`backend`, `beside`"))[1], "beside is in UNCHECKED.md twice")

    def test_the_list_of_what_the_original_checks(self):
        import original
        self.assertEqual(original.compare(), [])
        its, rows = original.targets(), list(original.rows())
        def found(targets=its, rows=rows):
            with unittest.mock.patch.multiple(original, targets=lambda: targets, rows=lambda: iter(rows)): return " ".join(original.compare())
        self.assertIn("new_kind_of_test tests/some:one is in no row", found(its + [("new_kind_of_test", "tests/some:one")]))
        self.assertRegex(found(its + [("program_test", "tests/some:one")]), r"program_test tests/\* has \d+ now, and not \d+")
        self.assertRegex(found([t for t in its if t[0] != "trusted_test"]), "trusted_test .* has 0 now, and not 1")
        self.assertIn("is no state", found(rows=[(*r[:4], "soon", r[5]) if r[1] == "trusted_test" else r for r in rows]))
        # Theorems that a part proves can't be called open, and the other way round.
        self.assertIn("the parts prove", found(rows=[(*r[:4], "open", r[5]) if r[1] == "theorem_test" else r for r in rows]))
        self.assertIn("the parts prove", found(rows=[(*r[:4], "part:x86", r[5]) if r[1] == "theorem_test" else r for r in rows]))

    @needs_gnu_find
    def test_lemmas_test_passes_over_no_crate(self):
        """lemmas_test.sh finds crates by the names in their build files, and says nothing of one that has none."""
        import lemmas
        darwin = lemmas.OURS + "darwin"
        with tempfile.TemporaryDirectory() as at:
            lemmas.lay_out(at, True)
            self.assertEqual(lemmas.name_in(f"{at}/{darwin}/BUILD.bazel"), "arm64_darwin")
        real = lemmas.name_in
        for name, said in (None, f"no name: {darwin}"), ("other", f"{darwin}/BUILD.bazel says other, and our scripts say arm64_darwin"):
            with unittest.mock.patch.object(lemmas, "name_in", lambda build: name if build.endswith(darwin + "/BUILD.bazel") else real(build)):
                code, text = lemmas.check(True)
                self.assertEqual(code, 1); self.assertIn(said, text)

    @needs_gnu_find
    def test_a_spec_that_names_a_lemma_module(self):
        """lemmas_test accepts both trees as they are. With one import from lemmas/ more in a spec of ours, it refuses the one for ARM64 and names the module."""
        import lemmas
        real, spec = lemmas.lay_out, lemmas.OURS + "loading/specs/Image.antt"
        def changed(tree, arm64):
            real(tree, arm64)
            if not arm64: return
            text = text_of(f"{tree}/{spec}")
            os.remove(f"{tree}/{spec}")
            put(f"{tree}/{spec}", re.sub("^from ", "from Rattle.arm64_loading.specs.Lemmas.Mapping use ends_inside\nfrom ", text, count=1, flags=re.M))
        for arm64 in (False, True): self.assertEqual(lemmas.check(arm64, True), (0, ""))
        with unittest.mock.patch.object(lemmas, "lay_out", changed):
            self.assertEqual(lemmas.check(False), (0, ""))
            code, text = lemmas.check(True)
        self.assertEqual((code, re.findall(r"^Rattle\..*", text, re.M)), (1, ["Rattle.arm64_loading.specs.Lemmas.Mapping"]))

    def test_the_trusted_files(self):
        """The rule's own answer is that all is well. Then with a file too few in its list, one too many, and a library that isn't trusted."""
        import trusted
        words, = [w for rule, w in trusted.rules("logic/generated") if rule == "trusted_test"]
        self.assertEqual(trusted.check("logic/generated", words)[0], [])
        first, *rest = words["with_proofs"]
        self.assertEqual(trusted.check("logic/generated", words | {"with_proofs": rest})[0], [first + " imports Proofs/"])
        self.assertEqual(trusted.check("logic/generated", words | {"with_proofs": [first, *rest, "logic/specs/src/Lib.antt"]})[0], ["logic/specs/src/Lib.antt no longer imports Proofs/"])
        self.assertIn("logic/triples is below a trusted library", trusted.check("logic/generated", words | {"folders": [f for f in words["folders"] if f != "logic/triples"]})[0])

    def test_antts_numbers_for_memory(self):
        """Both systems' numbers are read, and this system's compiler refuses a wrong one."""
        import own_checks
        text = text_of(f"{ci_proofs.REPO}/{own_checks.RAW}")
        self.assertEqual(own_checks.numbers_of(text, "darwin"), {"MAP": 0x1042, "LARGE": None, "GIVE_BACK": 5})
        self.assertEqual(own_checks.numbers_of(text, "linux"), {"MAP": 0x4022, "LARGE": 14, "GIVE_BACK": 4})
        for name, old, new in (("nothing", "", ""), ("MAP", "0x1042", "0x4022"), ("MAP", "0x1042", "0x1041"), ("GIVE_BACK", "= 5;", "= 4;")) if sys.platform == "darwin" else (("nothing", "", ""), ("MAP", "0x4022", "0x1042"), ("GIVE_BACK", "= 4;", "= 5;")):
            with self.subTest(name + new), tempfile.TemporaryDirectory() as at:
                result = ci_proofs.Result("hardware", at)
                with contextlib.redirect_stdout(io.StringIO()) as said: own_checks.run_numbers(result, text.replace(old, new) if old else text)
                self.assertEqual(result.has["steps"], {own_checks.NUMBERS: "refused" if old else "accepted"}, said.getvalue())
        with self.assertRaises(ValueError): own_checks.as_c(text.replace("LARGE: Option<i32> = None", "LARGE: Option<i32> = Some(1)"), "darwin")
        with self.assertRaises(ValueError): own_checks.numbers_of(text.replace("pub const LARGE", "pub const HUGE"), "darwin")

    def test_the_tables_mounts_are_in_git_or_made_by_the_job(self):
        import own_checks
        prove = ci_proofs.load()
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            os.mkdir(at + "/git")
            its = subprocess.run(["git", "-C", ci_proofs.REPO, "archive", "HEAD", "rattle/logic", "rattle/antt", "antt", "rattle/third_party", "x86-model"], capture_output=True, check=True).stdout
            subprocess.run(["tar", "-x", "-C", at + "/git"], input=its, check=True)
            old, prove.REPO = prove.REPO, at + "/git"
            try: root = own_checks.lay_out_mac_tables(prove, at + "/made")
            finally: prove.REPO = old
            for folder in own_checks.MAC_TABLES: self.assertEqual(own_checks.missing_mounts(root, folder), [], folder)

    def test_the_originals_own_checks(self):
        import own_checks
        self.assertEqual(own_checks.counted("test result: ok. 3 passed; 0 failed; 1 ignored; 0 measured\nx\ntest result: FAILED. 2 passed; 1 failed; 0 ignored; 0"), ([5, 1, 1], 2))
        self.assertEqual(own_checks.counted("nothing"), ([0, 0, 0], 0))
        # A project file that lists an axiom which its build file doesn't allow, in a library below.
        with tempfile.TemporaryDirectory() as at:
            for name, text in ("a", '{"mounts": {"B": "../b"}, "axioms": ["Prim.Axiom.lem"]}'), ("b", '{"mounts": {"A": "../a"}, "axioms": ["B.any"]}'):
                os.mkdir(f"{at}/{name}"); put(f"{at}/{name}/antt-project.json", text)
            self.assertEqual(own_checks.axioms_of(at + "/a") - own_checks.AXIOMS, {"B.any"})
            put(at + "/b/antt-project.json", '{"\\u0061xioms": ["B.any"]}')
            with self.assertRaises(ValueError): own_checks.axioms_of(at + "/a")
        for folder, allowed in own_checks.libraries().items(): self.assertLessEqual(own_checks.axioms_of(f"{ci_proofs.REPO}/rattle/{folder}"), own_checks.AXIOMS | allowed, folder)
        # cargo's exit code isn't enough: a run with no test, or with one that failed, isn't accepted.
        with tempfile.TemporaryDirectory() as at:
            def its(text, code=0):
                result = ci_proofs.Result("antt-tests", at)
                with contextlib.redirect_stdout(io.StringIO()): own_checks.run_tests(result, [sys.executable, "-c", f"import sys; print({text!r}); sys.exit({code})"])
                return list(result.has["steps"].values())
            self.assertEqual(its("test result: ok. 3 passed; 0 failed; 1 ignored;"), ["accepted"])
            for text, code in ("", 0), ("test result: ok. 3 passed; 0 failed; 1 ignored;", 1), ("test result: FAILED. 3 passed; 1 failed; 1 ignored;", 0): self.assertEqual(its(text, code), ["refused"])

    def test_the_rules_of_a_build_file(self):
        import original
        with tempfile.TemporaryDirectory() as at, unittest.mock.patch.object(original, "ROOT", at):
            with open(at + "/BUILD.bazel", "w") as f:
                f.write('load("a", "b")\nsh_test(name = "short")\n[program_test(\n    name = "it_" + n,\n    proofs = [],\n) for n in "ab"]\nrattle_library(\n    name = "last",\n)\n')
            self.assertEqual({(rule, words["name"]) for rule, words in original.calls("BUILD.bazel")}, {("sh_test", "short"), ("program_test", "'it_' + n"), ("rattle_library", "last")})

    def test_preflight_reads_the_paths_of_the_ports_checks(self):
        import preflight
        lines = ["from pathlib import Path", "import os", "HERE = os.path.dirname(os.path.realpath(__file__))", "def main(folder):",
                 "    with open(HERE + '/own.txt') as f:", "        runtime = Path('../../../compiler/runtime')", "        code = (runtime/'encode.rt').read_text()",
                 "        more = (folder/'x.rt').read_text(), os.path.join(HERE, '..', f'{HERE}.tsv')", "    runtime = folder", "    return (runtime/'gone.rt').read_text()", "ROOT = os.path.normpath(HERE + '/../../..')", "text = open(ROOT + '/logic/gone.antt')"]
        script = preflight.PORT + "M7-any/check.py"
        with unittest.mock.patch.object(preflight, "text_of", lambda path: "\n".join(lines)): found = preflight.paths_in(script)
        self.assertLessEqual({(5, f"{preflight.ROOT}/{preflight.PORT}M7-any/own.txt"), (6, "../../../compiler/runtime"), (7, "../../../compiler/runtime/encode.rt")}, set(found))
        self.assertFalse([p for _, p in found if p.endswith("runtime/gone.rt")])
        with unittest.mock.patch.multiple(preflight, text_of=lambda path: "\n".join(lines), files=lambda: [script], faults=[], looked={}):
            preflight.of_port()
            self.assertEqual(preflight.faults, [f"{script}:6: there is no rattle/compiler/runtime", f"{script}:7: there is no rattle/compiler/runtime/encode.rt", f"{script}:12: there is no rattle/logic/gone.antt"])

    def test_recheck_lists_every_theorem(self):
        """`recheck` starts late, and stops before it reads any term if statements.tsv lacks one of prove.py's theorems, or has
        the theorem of a crate whose terms that run doesn't read."""
        ask = """import os, sys; sys.dont_write_bytecode = True; sys.argv = ["recheck.py", "/none", *sys.argv[1:]]
import recheck
names = [l.split("\\t")[0] for l in open(recheck.LIST) if not l.startswith("#")]
print(*recheck.left_out(names), *recheck.strays(names, {**recheck.THEOREMS, **recheck.SHARED}), sep=", ")"""
        env = {**os.environ, "RATTLE": "/none", "ANTT": "/none", "PYTHONPATH": ci_proofs.ARM64}
        for of in ("", "performs", "quick"):  # a generator gets its list when someone has read its statements
            if of and not os.path.exists(f"{ci_proofs.ARM64}/{of}/statements.tsv"): continue
            words = [sys.executable, "-B", "-c", ask, *(["--of", of] if of else [])]
            said = subprocess.run(words, env=env, check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(said, "", f"{of or 'the baseline'}'s statements.tsv lacks these, or has these to take out")

    def asked(self, script):
        """What a script that imports recheck.py prints."""
        ask = 'import sys; sys.dont_write_bytecode = True; sys.argv = ["recheck.py", "/none"]\nimport recheck\n' + script
        env = {**os.environ, "RATTLE": "/none", "ANTT": "/none", "PYTHONPATH": ci_proofs.ARM64}
        return subprocess.run([sys.executable, "-B", "-c", ask], env=env, check=True, capture_output=True, text=True).stdout.splitlines()

    def test_recheck_writes_nothing_moved_unasked(self):
        """A new row gets its hashes, and a row whose statement or definitions have others is printed and stops the writing."""
        said = self.asked("""
it = lambda h: {("std.A", h)}
found = {n: (s, "none") for n, s in (("new", "3"), ("same", "1"), ("other", "2"), ("meant", "1"))}
now = {"new": it("x"), "same": it("x"), "other": it("x"), "meant": it("y")}
D, known = recheck.digest, recheck.grouped(it("x"))
print(recheck.rewritten({"new": ("", ""), "same": ("1", "")}, found, now, known, False) == {"new": ("3", D(it("x"))), "same": ("1", D(it("x")))})
for rows in ({"other": ("1", D(it("x")))}, {"meant": ("1", D(it("x")))}):
    print(len(recheck.rewritten(rows, found, now, known, True)))
    try: recheck.rewritten(rows, found, now, known, False)
    except recheck.prove.Surprise: print("stopped")
""")
        self.assertEqual(said, ["True", "moved: other\t1 -> 2", "1", "moved: other\t1 -> 2", "stopped",
                                "meant rests on other definitions: std.A", "definition moved: std.A  (1 rows)", "1",
                                "meant rests on other definitions: std.A", "definition moved: std.A  (1 rows)", "stopped"])

    def test_recheck_sees_a_definition_that_changed_under_its_name(self):
        """The statement's hash stays as it was, so only the hash of the definitions can tell. The programs' code and the numbers of a
        crate's pieces of contracts move nothing."""
        said = self.asked('''
def output(spec="1", lemma="1", proof="1", code="1", contract="1", piece="1", library="1", premise="1"):
    lines = ["kernel: both", "native extensions enabled: nat; items that took an answer from native code: 0", "-- built in"]
    for name, hash in (("std.List.Defs.List", library), ("Rattle-a-specs.M.is_right", "1"), ("Rattle-a-specs.M.is_right.@unfolding", spec),
                       ("Rattle-a-specs.Lemmas.M.helps.@unfolding", lemma), ("RattleB.Proofs.M.helps", proof), ("Rattle-a-specs.Lemmas.M.Suits", premise), ("Rattle-a-crate-code.code", code),
                       ("Rattle-a-contracts-'.piece'0_" + piece + ".f-ensures", contract)):
        lines.append('-- content hash of "' + name + '": ' + hash * 64)
    lines.append('-- content hash of the statement of "T": ' + "5" * 64 + "; 0 level parameters")
    return "\\n".join([*lines, "-- it rests on 8 other items; items that took an answer from native code: 0; axioms: none", "passed"])
first = recheck.shown(output())["T"]
rows, known = {"T": ("5" * 64, recheck.digest(first))}, recheck.grouped(first)
print(*known)
for change in ({}, dict(code="2", piece="2"), dict(spec="2"), dict(contract="2"), dict(library="2"), dict(premise="2"), dict(lemma="2"), dict(proof="2")):
    print(recheck.faults(rows, 0, output(**change), known)[:1])
''')
        self.assertEqual(said[0], "Rattle-a-contracts.f Rattle-a-specs.Lemmas.M Rattle-a-specs.Lemmas.M.Suits Rattle-a-specs.M.is_right RattleB.Proofs.M std.List.Defs.List")
        moved = ("Rattle-a-specs.M.is_right", "Rattle-a-contracts.f", "std.List.Defs.List", "Rattle-a-specs.Lemmas.M.Suits", "Rattle-a-specs.Lemmas.M", "RattleB.Proofs.M")
        self.assertEqual(said[1:], ["[]", "[]", *(f"['T rests on other definitions: {name}']" for name in moved)])

    def test_every_wrong_variant_is_read_by_its_run(self):
        """A run reads what was made before the edit of every crate that it doesn't make again. So each row's run makes
        again each crate from an edited one up to the last that it runs, and has an edit in one of them."""
        ask = """import os, sys; sys.dont_write_bytecode = True; A = os.environ["PYTHONPATH"]; sys.argv = ["prove.py", "/none"]
import importlib.util, re
import prove as p
def bad(name, files, run, target):
    closure = [*p.below(target), target]
    edited = {p.crate_of(f) for f in files} & set(closure)
    need = [c for c in closure if c in edited or edited & set(p.below(c))]
    if not edited or set(need) - set(run): print(name, "| makes again", run, "| has to", need)
def derived(name, files, target): bad(name, files, p.remade(files, target), target)
for name, file, edits, module in p.WRONG_MACOS: derived(name, [file], "arm64_darwin")
for name, file, edits, module in p.WRONG_PROGRAMS: derived(name, [file], "codegen")
for name, (steps, edits), claim in p.WRONG_THEOREMS:
    run = [s.split()[0] for s in steps]
    bad(name, [f for f, *_ in edits], run, run[-1])
for name, edits, module in p.WRONG_RACES: bad(name, [f"theorems/lemmas/{module}.antt"], ["arm64_theorems"], "arm64_theorems")
for name, crate, file, *_ in p.WRONG_ROUTINES: bad(name, [file], [crate], crate)
for file, goal, *_ in p.WRONG_STEPS: bad(goal, [file], ["runtime"], "runtime")
words = ["assembler", "arm64_decoding", "arm64_processor", "arm64_theory"]
for name, *_ in p.WRONG_WORDS: bad(name, [p.ENCODING], words, words[-1])
for name, *_ in p.WRONG_LIMITS: bad(name, list(p.FORMS), words[:3], words[2])
for file, rows in ((p.ENCODER, p.WRONG_ENCODER), (p.WRITER, p.WRONG_WRITER)):
    for name, *_ in rows: bad(name, [file], ["assembler"], "assembler")
for name, file, *_ in p.WRONG_SYSTEM: derived(name, [os.path.normpath(f"darwin/lemmas/{file}.antt")], "arm64_darwin")
for name, file, *_ in p.WRONG_CODE:
    bad(name, [file] + ([p.PROOFS[name][0]] if name in p.PROOFS else []), ["codegen"], "codegen")
text = open(A + "/darwin/tests/wrong.py").read()
its = {}
exec(compile(text[text.index("\\nS, D, M = "):text.index("\\nproof = prove.Proof")], "wrong.py", "exec"), its)
for name, row in [*its["controls"].items(), *its["wrong"].items()]:
    image = [f for f in row[0].split() if f.startswith("image/")]
    files = [f"../macho/{f}" if f.startswith("image/") else f"darwin/{f}" for f in row[0].split()]
    bad(name, files, (["macho_image"] if image else []) + ["arm64_darwin"], "arm64_darwin")
"""
        env = {**os.environ, "RATTLE": "/none", "ANTT": "/none", "PYTHONPATH": ci_proofs.ARM64}
        said = subprocess.run([sys.executable, "-B", "-c", ask], env=env, check=True, capture_output=True, text=True).stdout
        self.assertEqual(said, "", "these rows' runs don't read their edit")

    def test_every_end_theorem_is_listed_and_has_a_row(self):
        """`recheck` looks at the listed theorems' statements and no others. So a theorem of a whole program that our
        documents name is in prove.py's THEOREMS and has a row, and so are the Mac's end theorems, what gives their premise
        about calls and what shows that their premises hold together."""
        named = {"mac_program_follows", "mac_fair_program_follows", "theorem_applies", "covered_keeps",
                 "mac_threads_follow", "spawn_from_run", "guard_turns", "threads_theorem_applies",
                 "words_are", "fair_theorem_applies"}
        for at in ("README.md", "rattle/docs/STATUS.md", "rattle/tools/arm64-port/M7/UNCHECKED.md"):
            with open(f"{ci_proofs.REPO}/{at}") as f:
                for quoted in re.findall(r"`([^`\n]*)`", f.read()):
                    named |= set(re.findall(r"\b\w+(?:_follows?|_implements)(?:_at_main)?\b", quoted))
        ask = """import sys; sys.dont_write_bytecode = True; sys.argv = ["recheck.py", "/none"]
import recheck
quick = recheck.theorems("quick")[0]  # a theorem about a build with the passes is in its list
listed = {n.rsplit(".", 1)[-1] for of in (recheck.THEOREMS, quick) for all in of.values() for n in all}
rows = {row.rsplit(".", 1)[-1] for of in ("", "quick") for row in recheck.rows_of(of)}
print(*sorted(n for n in sys.stdin.read().split() if n not in listed or n not in rows))"""
        env = {**os.environ, "RATTLE": "/none", "ANTT": "/none", "PYTHONPATH": ci_proofs.ARM64}
        said = subprocess.run([sys.executable, "-B", "-c", ask], input=" ".join(named), env=env, check=True,
                              capture_output=True, text=True).stdout.strip()
        self.assertEqual(said, "", "not in THEOREMS, or without a row in statements.tsv")

    def test_every_crate_that_ships_with_a_theorem_is_in_a_part(self):
        """By the steps that the jobs of our rounds have, and not by the list that the part shared is made from."""
        ships = ci_proofs.shipped()
        theirs = [c for c in ships if c not in ci_proofs.without_theorem(ships)]
        steps = [s.split() for its in ci_proofs.expected(["arm64", "o3", "quick", "shared", "library"]).values() for s in its]
        proved = {s[1] for s in steps if s[-1] == "theorem"}
        nowhere = [c for c in theirs if c not in proved and c not in ci_proofs.said_unchecked()]
        self.assertEqual(nowhere, [])
        self.assertLessEqual({c for c in ships if ci_proofs.is_library(ships, c)}, set(ci_proofs.library_crates()))
        of_shared = {s[1] for job, its in ci_proofs.expected(["shared"]).items() if job != "x86-ground" for s in (it.split() for it in its)}
        self.assertFalse(of_shared & set(ci_proofs.said_unchecked()))
        self.assertLessEqual(of_shared, set(ships))

    def test_the_library_for_x86(self):
        """Part x86-library: each crate's theorem in one job, with the original's words for it, on x86-ground's contracts."""
        crates = ci_proofs.library_crates()
        jobs = ci_proofs.jobs(["x86-library"])
        self.assertEqual(jobs, ["x86-ground", *(f"x86-library-{i + 1}" for i in range(ci_proofs.GROUPS["x86-library"]))])
        steps = ci_proofs.expected(["x86-library"])
        self.assertEqual(sorted(s for job in jobs[1:] for s in steps[job]), sorted(f"x86 library {c} {s}" for c in crates for s in ("theorem", "typing")))
        # core and std take longest, so they don't share a job.
        of = {c: job for job in jobs[1:] for c in crates if f"x86 library {c} theorem" in steps[job]}
        self.assertNotEqual(of["core"], of["std"])
        for job in jobs[1:]:
            self.assertTrue(ci_proofs.may_keep(job))
            self.assertTrue(ci_proofs.CRATE_JOBS.fullmatch(job))
        self.assertFalse(ci_proofs.may_keep("library"))
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            tools = stand_in_tools(at)
            # What x86-ground hands on of the library: its contracts of every crate that the compiler uses. Playing it all takes minutes.
            ground = sorted(set(crates) - {"arena", "bump", "redundant"})
            self.assertLessEqual({f"x86 {c} contracts" for c in ground}, set(ci_proofs.fresh("steps", "x86-ground").splitlines()))
            os.makedirs(at + "/out/proved")
            for c in ground:
                for end in ("interface", "codegen-interface", "contracts"): put(f"{at}/out/proved/{c}.{end}")
            own = [c for job in jobs[1:] for c in played(job, at + "/out", THREADS="4", **tools)[0]]
            named = lambda step, said=own: [c[c.index("--crate-name") + 1] for c in said if c[0] == step]
            self.assertEqual(sorted(named("theorem")), sorted(crates))
            self.assertEqual(sorted(named("typing")), sorted(crates))
            # Only the crates that the ground doesn't reach get their contracts here.
            self.assertEqual(sorted(named("contracts")), ["arena", "bump", "redundant"])
            self.assertEqual({r["job"]: sorted(r["steps"]) for r in results_of(at + "/out")}, {j: sorted(steps[j]) for j in jobs[1:]})
            words = lambda step, crate: next(c for c in own if c[0] == step and c[c.index("--crate-name") + 1] == crate)
            after = lambda said, word: [said[i + 1] for i, w in enumerate(said) if w == word]
            std, typing = words("theorem", "std"), words("typing", "std")
            self.assertEqual(after(std, "--unproved-module"), ci_proofs.left_unproved("std"))
            self.assertEqual(len(ci_proofs.left_unproved("std")), 5)
            self.assertEqual((after(std, "--max-type-depth"), "--sliced" in std), (["9"], True))
            self.assertEqual((after(typing, "--max-type-depth"), after(typing, "--unproved-module"), "--sliced" in typing), ([], [], True))
            self.assertEqual(after(words("theorem", "access"), "--max-type-depth"), ["0"])
            self.assertNotIn("--sliced", words("theorem", "redundant"))
            for crate in crates:
                self.assertIn(crate, after(words("theorem", crate), "--library-crates")[0].split(","))
            # One that is refused doesn't keep the others from being tried, and the job fails.
            job = of["alloc"]
            put(at + "/refuses", "#!/bin/sh\necho no; exit 1\n"); os.chmod(at + "/refuses", 0o755)
            subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
            r = subprocess.run([sys.executable, "-B", ci_proofs.__file__, "run", job, at + "/out"], env={**os.environ, **tools, "RATTLE": at + "/refuses"}, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            its = json.loads(text_of(f"{at}/out/{job}.json"))
            self.assertFalse(its["finished"])
            self.assertEqual(sorted(its["steps"]), sorted(steps[job]))
            self.assertNotIn("accepted", its["steps"].values())
            # The part x86 passes none of the library's words to library/heap, which it proves too.
            subprocess.run(["rm", "-rf", at + "/out/tree"], check=True)
            job = next(j for j in ci_proofs.jobs(["x86"]) if j.startswith("x86-theorems-") and "x86 heap theorem" in ci_proofs.fresh("steps", j).splitlines())
            for name in ci_proofs.fresh("steps", "x86-ground").splitlines():
                if name.endswith(" contracts"):
                    for end in ("interface", "codegen-interface", "contracts"): put(f"{at}/out/proved/{name.split()[1]}.{end}")
            theirs = played(job, at + "/out", **tools)[0]
            heap = next(c for c in theirs if c[0] == "theorem" and c[c.index("--crate-name") + 1] == "heap")
            self.assertFalse({"--sliced", "--max-type-depth", "--unproved-module"} & set(heap))
        said = "\n".join(ci_proofs.told_x86_library(["x86-library"]))
        for c in crates: self.assertIn(f"- `{c}`", said)
        for c in ("core", "alloc", "std"):
            for module in ci_proofs.left_unproved(c): self.assertIn(module, said)
        self.assertEqual(ci_proofs.told_x86_library(["x86"]), [])
        self.assertIn("only the library's", " ".join(ci_proofs.not_here(["x86-library"])))
        both = " ".join(ci_proofs.not_here(["x86-all", "x86-library"]))
        self.assertNotIn("library's theorems weren't checked", both)
        self.assertIn("library's theorems weren't checked", " ".join(ci_proofs.not_here(["x86-all"])))
        self.assertFalse(set(ci_proofs.asked("x86-library")) >= set(ci_proofs.PARTS))
        flow = text_of(ci_proofs.REPO + "/.github/workflows/ci-proofs.yml")
        for words in ("job: x86-library-${{ matrix.group }}", "fromJSON(needs.plan.outputs.x86-library-groups)", "x86-all, x86-library, x86-tests,"):
            self.assertIn(words, flow)

    def test_the_library_for_macos(self):
        """With a stand-in for mac-library.sh: a crate counts only with the mark of its proof."""
        with tempfile.TemporaryDirectory() as at:
            crates = ci_proofs.library_crates()
            self.assertLessEqual({"access", "alloc", "core", "global", "heap", "os", "std"}, set(crates))
            def ran(out, done, code):
                os.makedirs(out)
                words = ["sh", "-c", "".join(f"mkdir -p {out}/library/cache/crates/{c}-1; : > {out}/library/cache/crates/{c}-1/{c}.done; " for c in done) + f"exit {code}"]
                result = ci_proofs.Result("library", out)
                ci_proofs.run_library(result, out, words)
                return result.has["steps"]
            self.assertEqual(ran(at + "/all", crates, 0), {s: "accepted" for s in ci_proofs.steps_of("library")})
            self.assertEqual([s for s, r in ran(at + "/one", crates[1:], 1).items() if r != "accepted"], [ci_proofs.PROGRAM, f"library {crates[0]} theorem"])
            with self.assertRaises(SystemExit): ci_proofs.run_library(ci_proofs.Result("library", at + "/all"), at + "/all", ["true"])
        self.assertIn("std's own macOS layer isn't read", ci_proofs.told_library(["library"])[0])
        self.assertIn("weren't checked here", ci_proofs.told_library(["arm64"])[0])

    def test_which_rows_to_try(self):
        import rows_to_try as its
        source = 'A = "a.antt"\nWRONG = [\n    ("one", A, "x", "y", None),\n    ("two", "b", "x", "y", "c d"),\n]\n'
        rows, others = its.rows_of(source)
        self.assertEqual(sorted(rows), ["one", "two"])
        self.assertNotEqual(rows["one"], its.rows_of(source.replace("a.antt", "z.antt"))[0]["one"])  # a name that the row uses
        self.assertEqual(rows["two"], its.rows_of(source.replace('"x", "y", None', '"x", "z", None'))[0]["two"])
        lemma = "  pub f : A\n  f = g\n      h\n\n  pub i : B\n  i = f\n"
        self.assertEqual(its.lemma_at(lemma, "f"), "  pub f : A\n  f = g\n      h")
        self.assertNotEqual(its.lemma_at(lemma, "f"), its.lemma_at(lemma.replace("      h", "      j"), "f"))
        self.assertEqual(its.lemma_at(lemma, "f"), its.lemma_at(lemma.replace("i = f", "i = g"), "f"))
        with tempfile.TemporaryDirectory() as at:
            os.makedirs(at + "/all/result-x"); os.makedirs(at + "/logs"); put(at + "/all/result-x/x.json", '{"commit": "c"}')
            put(at + "/logs/o3-wrong-1.log", "refused by a contracts, at p/Q.antt:3: one\naccepted, as the control has to be: two\nFAILED: x\n")
            put(at + "/logs/quick-wrong-1.log", "refused in Q, at p/Q.antt:4: three\naccepted: four\n")
            self.assertEqual(its.said_last(at), ("c", {("o3", "one"): ("p/Q.antt", 3), ("o3", "two"): None, ("quick", "three"): ("p/Q.antt", 4), ("quick", "four"): None}))

    def test_ci_proofs(self):
        for bad in ("", "arm", "recheck", "all arm64"):
            with self.assertRaises(SystemExit): ci_proofs.asked(bad)
        self.assertEqual(ci_proofs.asked("all"), list(ci_proofs.PARTS))
        self.assertEqual(ci_proofs.asked("all x86-all"), [*ci_proofs.PARTS, "x86-all"])
        with tempfile.TemporaryDirectory() as at:
            put(at + "/old.py", "\ndef check(proof, crate, step):\n")
            for part, (_, *more) in list(ci_proofs.SCRIPTS.items()):
                for path in ("/none", at + "/old.py"):
                    with unittest.mock.patch.dict(ci_proofs.SCRIPTS, {part: (os.path.relpath(path, ci_proofs.ARM64), *more)}):
                        with self.assertRaisesRegex(SystemExit, f"no part {part}"): ci_proofs.asked("all " + part)
        # Two outputs of a job with one name would hide each other.
        names = [l.split("=")[0] for l in ci_proofs.fresh("plan", "x86-all").splitlines()]
        self.assertEqual(len(names), len(set(names)))
        said = " ".join(ci_proofs.not_here(["x86-all"]))
        self.assertNotIn("has no theorem", said)
        for words in ("std has unproved modules", "the compiler's own tests weren't checked here"): self.assertIn(words, said)


class Layout(unittest.TestCase):
    """How the steps are cut into jobs: times.json and the guesses decide only which job runs what."""

    def arm64_wrong(self, prove):
        """The steps of all jobs `arm64-wrong`, as the plan lists them."""
        with unittest.mock.patch.object(ci_proofs, "load", lambda out="/none": prove):
            return [s for i in range(ci_proofs.GROUPS["arm64-wrong"]) for s in ci_proofs.steps_of(f"arm64-wrong-{i + 1}")]

    def test_every_variant_of_a_list_is_in_one_job(self):
        prove = ci_proofs.load()
        steps = self.arm64_wrong(prove)
        control = "arm64 control accepted: only a comment"
        self.assertEqual([s for s, n in collections.Counter(steps).items() if n > 1 and s != control], [])
        # By `several`, which reads every list of a function and knows nothing of LISTS. So a list that LISTS lacks shows here.
        of_functions = [s for name in ci_proofs.SEVERAL if hasattr(prove, name) for s in ci_proofs.several(prove, name)]
        self.assertGreater(len(of_functions), 300)
        self.assertEqual(sorted(set(of_functions) - set(steps)), [])
        for function in ci_proofs.SPLIT:
            self.assertEqual(sorted(ci_proofs.SEVERAL[function][1]), sorted(listed for of, listed in ci_proofs.LISTS.values() if of == function))
            names = [row[0] for listed in ci_proofs.SEVERAL[function][1] for row in getattr(prove, listed)]
            self.assertEqual(len(names), len(set(names)), function)
        rows = ci_proofs.Rows("arm64-wrong", prove)
        self.assertEqual(sorted(s for n in rows.names() for s in rows.steps(n)), sorted(set(steps)))

    def test_every_variant_runs_once_in_a_daily_and_in_a_full_run(self):
        """The split that the ground job makes, and the one that the verdict's list of jobs is made from, each against the full list."""
        workflow = text_of(ci_proofs.REPO + "/.github/workflows/ci-proofs.yml")
        wanted = ci_proofs.jobs(["arm64", "darwin", "o3", "quick"])
        def of(kind, mode):
            with tempfile.TemporaryDirectory() as at:
                env = {**os.environ, **({"FROM_NOTHING": "yes"} if mode == "full" else {"DAILY": "yes"})}
                r = subprocess.run([sys.executable, "-B", os.path.realpath(__file__), "shared", kind, os.path.realpath(at), mode], capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-6000:])
                return json.loads(r.stdout.splitlines()[-1])
        cases = [(kind, mode) for kind in ci_proofs.ROWS for mode in ("full", "daily")]
        with concurrent.futures.ThreadPoolExecutor(2) as pool: found = list(pool.map(lambda it: of(*it), cases))
        for (kind, mode), its in zip(cases, found):
            with self.subTest(kind=kind, mode=mode):
                count = ci_proofs.GROUPS[kind]
                self.assertEqual([j for j in wanted if ci_proofs.kind_of(j) == kind], [f"{kind}-{i + 1}" for i in range(count)])
                self.assertIn(f"group: ${{{{ fromJSON(needs.plan.outputs.{kind}) }}}}", workflow)
                run = collections.Counter(n for job in its["jobs"] for n in job if n != its["comment"])
                self.assertEqual(run, collections.Counter(n for n in its["names"] if n != its["comment"]))
                if its["comment"] in its["names"]: self.assertTrue(any(its["comment"] in job for job in its["jobs"]))
                self.assertEqual(any(its["sample"]), mode == "daily")
                # The verdict's list: the steps that the jobs of the kind are to have between them.
                listed = {s for i in range(count) for s in ci_proofs.fresh("steps", f"{kind}-{i + 1}").splitlines()}
                self.assertEqual(listed, {s for n in its["names"] for s in its["steps"][n]})
                want = {f"{kind}-{i + 1}": [s for n in job for s in its["steps"][n]] for i, job in enumerate(its["jobs"])}
                ran = {job: {"steps": dict.fromkeys(steps, "accepted")} for job, steps in want.items()}
                self.assertEqual(ci_proofs.pooled(want, ran), [])
                lost = next(s for s in want[f"{kind}-{count}"] if not s.endswith("only a comment"))
                del ran[f"{kind}-{count}"]["steps"][lost]
                self.assertEqual(ci_proofs.pooled(want, ran), [f"{lost} ({kind}): missing"])

    def test_order_runs_the_rows_that_it_is_given(self):
        """order/'s script is given the names that are left in WRONG_ORDER, and what it prints is seen line by line."""
        prove = ci_proofs.load()
        rows = ci_proofs.Rows("arm64-wrong", prove)
        names = [n for n in rows.names() if n.startswith("order ")]
        self.assertEqual(names, [f"order {row[0]}" for row in prove.WRONG_ORDER])
        self.assertGreater(len(names), 200)
        with tempfile.TemporaryDirectory() as at:
            put(at + "/antt", "#!/bin/sh\necho ' 1 declaration(s) admitted, 0 not, in 0.1 s'\n"); os.chmod(at + "/antt", 0o755)
            first = re.escape(prove.WRONG_ORDER[5][0])
            # AnTT here accepts all, so the first variant that is asked for isn't refused, and no other one is tried.
            with unittest.mock.patch.object(prove, "ANTT", at + "/antt"), unittest.mock.patch.object(prove, "WRONG_ORDER", prove.WRONG_ORDER[5:7]), \
                 contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(prove.Surprise, "(?s)^order/: .*NOT REFUSED in .*: " + first):
                prove.order()
            put(at + "/antt", "#!/bin/sh\necho refused\nexit 1\n")
            with unittest.mock.patch.object(prove, "ANTT", at + "/antt"), contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(prove.Surprise, "^the control of order/: "):
                prove.order()

    def test_a_job_runs_only_its_own_variants_of_a_function(self):
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            os.makedirs(at + "/tree")
            calls, steps = [], []
            def wrong_programs(tree, proof):
                calls.append(([r[0] for r in prove.WRONG_PROGRAMS], [r[0] for r in prove.WRONG_CODE]))
                for name, *_ in prove.WRONG_PROGRAMS + prove.WRONG_CODE: print(f"refused in there: {name}")
            prove = types.SimpleNamespace(OUT=at, Surprise=Exception, Proof=lambda *_: None, WRONG_WORDS=[], WRONG_THEOREMS=[], wrong_programs=wrong_programs,
                                          WRONG_PROGRAMS=[("a", "M"), ("b", "M")], WRONG_CODE=[("c", "M"), ("d", "M")])
            recorder = ci_proofs.Recorder(None, at + "/tree")
            with unittest.mock.patch.multiple(ci_proofs, of_order=lambda _: set(), measured=lambda *_: None), contextlib.redirect_stdout(io.StringIO()):
                ci_proofs.wrong(prove, at + "/tree", ["programs b", "code c"], types.SimpleNamespace(step=lambda name, *_: steps.append(name)), recorder)
            self.assertEqual(calls, [(["b"], ["c"])])
            self.assertEqual(steps, ["arm64 wrong one refused: a program, b", "arm64 wrong one refused: a program, c"])
            self.assertEqual(sorted(recorder.found), ["code c", "programs b"])

    def test_a_time_that_is_missing_or_wrong_drops_nothing(self):
        prove = ci_proofs.load()
        x86 = types.SimpleNamespace(THEOREMS={c: [] for c in [*ci_proofs.LONG, "resolve", "rattle", "cli", "macho"]})
        def cut():
            ci_proofs.times.cache_clear()
            theorems = [c for kind in ("x86-long", "x86-shared") for i in range(ci_proofs.GROUPS[kind]) for c in ci_proofs.group(x86, f"{kind}-{i + 1}")]
            return sorted(set(self.arm64_wrong(prove))), sorted(theorems), sorted(n for i in range(ci_proofs.GROUPS["darwin-wrong"]) for n in ci_proofs.group(None, f"darwin-wrong-{i + 1}"))
        try:
            with tempfile.TemporaryDirectory() as at:
                measured = cut()
                self.assertEqual(measured[1], sorted(x86.THEOREMS))  # each in one job
                self.assertEqual(measured[2], sorted(ci_proofs.darwin_names()))
                for text in (None, "not json", "[1]", json.dumps({"arm64-wrong": {"no such row": 1e9}, "x86-shared": {"gone": 1}})):
                    if text is not None: put(at + "/times.json", text)
                    with unittest.mock.patch.object(ci_proofs, "TIMES_AT", at + "/times.json"): self.assertEqual(cut(), measured, text)
        finally: ci_proofs.times.cache_clear()

    def test_the_long_theorems_have_jobs_of_their_own(self):
        self.assertLessEqual(set(ci_proofs.LONG), set(ci_proofs.the_shared()))
        workflow = text_of(ci_proofs.REPO + "/.github/workflows/ci-proofs.yml")
        job = workflow[workflow.index("\n  x86-long:\n"):workflow.index("\n  x86-shared:\n")]
        self.assertIn("needs: [plan, build]\n", job)
        self.assertNotIn("ground", job.replace("with the grounds", ""))
        self.assertIn(" x86-long,", workflow[workflow.index("\n  verdict:\n"):])
        with tempfile.TemporaryDirectory() as at:
            at = os.path.realpath(at)
            commands, _ = played("x86-long-1", at + "/out", JOBS="3", THREADS="4", **stand_in_tools(at))
            named = lambda step: [c[c.index("--crate-name") + 1] for c in commands if c[0] == step]
            self.assertEqual(named("theorem"), [ci_proofs.LONG[0]])
            self.assertEqual(named("typing"), [ci_proofs.LONG[0]])
            self.assertIn(ci_proofs.LONG[0], named("contracts"))
            self.assertEqual(len(named("contracts")), len(set(named("contracts"))))
            self.assertEqual(sorted(named("contracts")), sorted(named("interface")))
            self.assertTrue(named("logic"))
            result, = results_of(at + "/out")
            self.assertEqual(sorted(result["steps"]), sorted(f"x86 {ci_proofs.LONG[0]} {s}" for s in ("theorem", "typing")))
            self.assertTrue(result["finished"])

    def test_the_times_of_a_run(self):
        import times
        results = [{"job": "x86-long-1", "commands": [["a theorem", 0, 10.4, 1, 1], ["a typing", 0, 2, 1, 1], ["a contracts", 0, 99, 1, 1]]},
                   {"job": "x86-shared-2", "commands": [["b theorem", 0, 5, 1, 1]]},
                   {"job": "arm64-wrong-1", "commands": [], "rows": {"kind": "arm64-wrong", "seconds": {"word x": 3}}},
                   {"job": "arm64-wrong-2", "commands": [], "rows": {"kind": "arm64-wrong", "seconds": {"word x": 7.6, "word y": 1}}}]
        with tempfile.TemporaryDirectory() as at:
            for r in results:
                os.makedirs(f"{at}/results/result-{r['job']}")
                put(f"{at}/results/result-{r['job']}/{r['job']}.json", json.dumps(r))
            put(at + "/times.json", json.dumps({"x86-shared": {"old": 4, "b": 1}}))
            with contextlib.redirect_stdout(io.StringIO()): times.main(at + "/results", at + "/times.json")
            self.assertEqual(json.loads(text_of(at + "/times.json")), {"arm64-wrong": {"word x": 8, "word y": 1}, "x86-shared": {"a": 12, "b": 5, "old": 4}})


class World:
    """A small tree of crates and a script with rows, for part `o3`: `low`, `mid` on it, and `other` beside them."""
    ROWS = [("a change in mid", "mid", "mid"), ("another in mid", "mid", "mid"), ("a change in other", "other", "other"), ("another in other", "other", "other")]

    def __init__(self, at):
        self.at = at
        self.repo, self.arm64, self.rows = at + "/repo", at + "/arm64", [list(r) for r in self.ROWS]
        self.accepted, self.ran, self.run = set(), [], 0
        for crate in ("low", "mid", "other", "logic"): self.write(f"{self.repo}/rattle/{crate}/src/lib.rt", f"right {crate}\n")
        for name in ("refused.py", "parts.py", "layers.py"): self.write(f"{self.arm64}/{name}", f"def its(): return '{name}'\n")
        self.write(f"{self.arm64}/prove.py", "def judge(): return LIMIT\nLIMIT = 1\nWRONG = [1]\n")
        self.write(f"{self.arm64}/performs/prove.py", "def one_wrong(): pass\n")
        self.write(f"{self.repo}/rattle/tools/rattle-store/rattle-store.py", "")
        self.write(f"{self.repo}/{ci_proofs.rows.COPY}", "")  # as `export` marks the copy that the rows run in
        self.seen = []  # for each command, which crates' sources it could read
        self.write(f"{at}/rattle", "one compiler")

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        put(path, text)

    def script(self, out):
        crates = {"low": ["low"], "mid": ["mid", "low"], "other": ["other"]}
        def below(crate): return crates[crate][1:]
        class Surprise(Exception): pass
        prove = types.SimpleNamespace(OUT=out, A="a/", B="b/", CRATES=crates, below=below, LOGIC=[("L", "logic")], X86_LOGIC=[], Surprise=Surprise,
                                      libraries=lambda: ([("L", "logic/src")], None),
                                      Proof=lambda *_: None, run=None)
        def one_wrong(tree, proof, variant):
            name, edited, read = variant[0], variant[1], variant[2]
            self.ran.append(name)
            at = f"{tree}/rattle/{edited}/src/lib.rt"
            to = os.readlink(at); os.remove(at); put(at, "wrong")
            try: prove.run(["rattle", "contracts", "--crate-name", read], tree)
            finally: os.remove(at); os.symlink(to, at)
            if name in self.accepted: raise Surprise(f"{name}: accepted")
            print(f"refused by {read} contracts, at {edited}/src/lib.rt:{self.line}: {name}\n    the goal fails\n    | error: x\n    |  --> {edited}/src/lib.rt:{self.line}:1")
        return types.SimpleNamespace(WRONG=[(*r, "", "refused") for r in self.rows], UNORDERED=[], OUT=out, prove=prove, one_wrong=one_wrong)

    line = 1

    def command(self, words, cwd):
        crate = words[words.index("--crate-name") + 1]
        self.seen.append((crate, {c for c in ("low", "mid", "other", "logic") if os.path.exists(f"{self.repo}/rattle/{c}/src/lib.rt")}))
        return 0, ""

    def go(self, earlier=None, **more):
        """One run: the ground job shares the rows out, and one job takes or runs them. Gives its result and the fault."""
        self.run += 1
        out = f"{self.at}/out{self.run}"
        os.makedirs(out + "/tree/rattle"); os.makedirs(out + "/proved")
        for crate in ("low", "mid", "other", "logic"):
            os.makedirs(f"{out}/tree/rattle/{crate}/src")
            os.symlink(f"{self.repo}/rattle/{crate}/src/lib.rt", f"{out}/tree/rattle/{crate}/src/lib.rt")
        env = {"RUN": str(self.run), "RATTLE": self.at + "/rattle", "ImageOS": "one", "ImageVersion": "1", **more}
        with unittest.mock.patch.dict(os.environ, env), unittest.mock.patch.multiple(ci_proofs, ARM64=self.arm64, REPO=self.repo,
                load_script=lambda part, out: self.script(out), measured=lambda *_: self.command,
                GROUPS={**ci_proofs.GROUPS, "o3-wrong": 1}), contextlib.redirect_stdout(io.StringIO()) as self.said:
            os.environ.pop("EARLIER_ROWS", None)
            if earlier:
                os.environ["EARLIER_ROWS"] = out + "/earlier.json"
                put(out + "/earlier.json", json.dumps({"o3-wrong": {"entries": earlier, "times": {}}}))
            ci_proofs.rows.listing.cache_clear(); ci_proofs.rows.code.cache_clear()
            its = self.script(out)
            ci_proofs.share("o3-ground", its.prove, None)
            result = ci_proofs.Result("o3-wrong-1", out)
            fault = None
            self.ran = []
            try: ci_proofs.run_rows(ci_proofs.Rows("o3-wrong", its.prove, its), "o3-wrong-1", result)
            except its.prove.Surprise as e: fault = str(e)
        return result.has, fault


class Rows(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, ci_proofs.ARM64)  # for refused.py, whose `keep` is noted
        self.folder = tempfile.TemporaryDirectory()
        self.world = World(os.path.realpath(self.folder.name))
        self.first, fault = self.world.go()
        self.assertIsNone(fault)
        self.kept = self.first["rows"]["kept"]
        self.names = [r[0] for r in World.ROWS]

    def tearDown(self): self.folder.cleanup()

    def taken(self, **more):
        """A run after the first: the rows taken, and those that ran for another reason than as the check."""
        result, fault = self.world.go(json.loads(json.dumps(self.kept)), **more)
        self.assertIsNone(fault)
        its = result["rows"]
        self.assertEqual(sorted(its["taken"]) + [], sorted(set(self.names) - set(its["ran"])))
        self.assertEqual(set(self.world.ran), set(its["ran"]))
        return set(its["taken"]), {n for n in its["ran"] if n not in its["sample"]}, its

    def test_an_unchanged_row_is_taken_and_one_of_them_checked(self):
        self.assertEqual(set(self.kept), set(self.names))
        taken, ran, its = self.taken()
        self.assertEqual((len(taken), ran, len(its["sample"])), (3, set(), 1))
        self.assertEqual(its["checked"], {its["sample"][0]: "same"})
        self.assertEqual(its["kept"][min(taken)]["run"], "1")
        self.assertEqual(its["kept"][its["sample"][0]]["run"], "2")  # it ran, so it is as new as that
        again, _, _ = self.taken()
        self.assertEqual(len(again), 3)

    def test_a_changed_source_below_the_row(self):
        self.world.write(self.world.repo + "/rattle/low/src/lib.rt", "changed\n")
        taken, ran, its = self.taken()
        self.assertTrue(taken <= {"a change in other", "another in other"} and taken, taken)
        self.assertLessEqual({"a change in mid", "another in mid"}, set(its["ran"]))

    def test_a_new_file_beside_the_sources(self):
        self.world.write(self.world.repo + "/rattle/mid/lemmas/New.antt", "new\n")
        os.makedirs(self.world.at + "/unused")
        # The tree of each run links what is in the repository, so the new file is linked too.
        go = self.world.go
        def linked(earlier=None, **more):
            out = f"{self.world.at}/out{self.world.run + 1}"
            os.makedirs(out + "/tree/rattle/mid/lemmas"); os.symlink(self.world.repo + "/rattle/mid/lemmas/New.antt", out + "/tree/rattle/mid/lemmas/New.antt")
            with unittest.mock.patch.object(os, "makedirs", functools.partial(os.makedirs, exist_ok=True)): return go(earlier, **more)
        self.world.go = linked
        taken, _, _ = self.taken()
        self.assertFalse(taken & {"a change in mid", "another in mid"})

    def test_each_kind_of_file_runs_the_rows_that_it_must_and_no_others(self):
        mid, other = {"a change in mid", "another in mid"}, {"a change in other", "another in other"}
        every = mid | other
        # Each change, and the rows that it has to run. Each of the others is taken, or runs as the check.
        changes = {"a statement below mid": ("repo/rattle/low/specs/Said.antt", mid),
                   "a lemma below mid": ("repo/rattle/low/lemmas/Proved.antt", mid),
                   "the source of other": ("repo/rattle/other/src/lib.rt", other),
                   "a file of logic": ("repo/rattle/logic/src/Logic.antt", every),
                   "a file of no crate": ("repo/rattle/bazel/BUILD.bazel", every),
                   "the store's script": ("repo/rattle/tools/rattle-store/rattle-store.py", every),
                   "the code that judges": ("arm64/refused.py", every),
                   "the runner of the steps": ("arm64/performs/prove.py", every),
                   "a crate that no list names": ("repo/rattle/front/src/steps.rt", set()),
                   "a program of a test below a crate": ("repo/rattle/low/tests/one/src/main.rt", set())}
        for crate in ("front", "low/tests/one"): self.world.write(f"{self.world.repo}/rattle/{crate}/src/main.rt", "one\n")
        self.world.write(f"{self.world.repo}/rattle/front/src/steps.rt", "one\n")
        self.first, fault = self.world.go()
        self.assertIsNone(fault)
        self.kept = self.first["rows"]["kept"]
        for name, (path, must) in changes.items():
            at = f"{self.world.at}/{path}"
            was = text_of(at) if os.path.exists(at) else None
            self.world.write(at, (was or "") + "def more(): return 2\n")
            taken, ran, its = self.taken()
            self.assertEqual(every - taken - set(its["sample"]), must - set(its["sample"]), name)
            self.assertFalse(taken & must, name)
            if was is None: os.remove(at)
            else: put(at, was)

    def test_a_crate_that_no_list_names_is_away(self):
        for path in ("front/src/lib.rt", "low/tests/one/src/main.rt"): self.world.write(f"{self.world.repo}/rattle/{path}", "one\n")
        seen, command = [], self.world.command
        def looking(words, cwd):
            seen.extend(p for p in ("front/src/lib.rt", "low/tests/one/src/main.rt") if os.path.exists(f"{self.world.repo}/rattle/{p}"))
            return command(words, cwd)
        self.world.command = looking
        self.first, fault = self.world.go()
        self.assertEqual((fault, seen), (None, []))

    def test_the_tables_of_variants_are_each_rows_own(self):
        rows, at = ci_proofs.rows, self.world.arm64
        def code(table="[1]", used="'a'", unused="'b'", script="import variants\nWRONG = variants.REFUSED\ndef judge(): return variants.LIMIT\n"):
            put(at + "/variants.py", f"A = {unused}\nLIMIT = {used}\nREFUSED = [(A, {table})]\nREFUSED += [A]\n")
            put(at + "/uses.py", script)
            rows.code.cache_clear()
            return rows.data_module(at + "/variants.py", ci_proofs.VARIANTS, (at + "/uses.py",))
        same = code()
        self.assertEqual(code(table="[2]"), same)
        self.assertEqual(code(unused="'c'"), same)  # a name that only a table takes: its value is in the rows that have it
        self.assertNotEqual(code(used="'c'"), same)  # one that the script takes itself
        for script in ("import variants\nX = getattr(variants, 'A')\n", "from variants import LIMIT\n"):
            self.assertEqual(code(script=script), rows.file_sum(at + "/variants.py"), script)
        # The rows' key has what `data_module` says of the variants.py beside prove.py.
        put(at + "/variants.py", "LIMIT = 1\nREFUSED = []\ndef made(): return LIMIT\n")
        rows.code.cache_clear()
        self.first, _ = self.world.go(); self.kept = self.first["rows"]["kept"]
        put(at + "/variants.py", "LIMIT = 1\nREFUSED = [2]\ndef made(): return LIMIT\n")
        self.assertEqual(len(self.taken()[0]), 3)
        put(at + "/variants.py", "LIMIT = 2\nREFUSED = [2]\ndef made(): return LIMIT\n")
        self.assertEqual(self.taken()[0], set())

    def test_the_files_of_ci_proofs_and_of_other_lists(self):
        left = ci_proofs.rows.LEFT_OUT.search
        here = "rattle/tools/ci-proofs/"
        for name in ("ci_proofs.py", "rows.py", "one_step.py", "pin.py", "tools.py", "pin.json"): self.assertFalse(left(here + name), name)
        for name in ("own_checks.py", "lemmas.py", "original.py", "trusted.py", "original.tsv", "plan.sh", "preflight.py", "test_ci_proofs.py",
                     "times.json", "hardware.py"): self.assertTrue(left(here + name), name)
        for name in ("quick.py", "recheck.py", "targets.py", "targets.tsv", "check.sh", "definitions.tsv", "quick/definitions.tsv"):
            self.assertTrue(left("rattle/compiler/backend/arm64/" + name), name)
        for name in ("prove.py", "variants.py", "raw_code.py", "raw_code.tsv", "left_out.tsv", "quick/prove.py", "order/tests/check.py"):
            self.assertFalse(left("rattle/compiler/backend/arm64/" + name), name)
        for kind in ci_proofs.ROWS:
            self.assertEqual(ci_proofs.foreign(kind), None if kind == "quick-wrong" else "rattle/compiler/backend/arm64/quick/", kind)
        kept = (here + "own_checks.py", "rattle/mid/quick/prove.py", "rattle/mid/src/lib.rt")
        for path in kept: self.world.write(f"{self.world.repo}/{path}", "x\n")
        for more, gone in (({}, {kept[0]}), ({"also": here}, set()), ({"without": "rattle/mid/quick/"}, {kept[0], kept[1]})):
            to = self.world.at + "/copy"
            ci_proofs.rows.listing.cache_clear()
            with contextlib.redirect_stdout(io.StringIO()): ci_proofs.rows.export(self.world.repo, to, **more)
            self.assertEqual({p for p in kept if not os.path.exists(f"{to}/{p}")}, gone, more)
            self.assertNotIn(kept[0], ci_proofs.rows.listing(to), more)  # a ground's copy has it, and no key does

    def test_the_verdict_says_what_stopped_a_row(self):
        self.world.write(f"{self.world.repo}/rattle/low/src/lib.rt", "changed\n")
        self.world.write(f"{self.world.repo}/rattle/bazel/BUILD.bazel", "new\n")
        for entry in self.kept.values(): entry["commit"] = "c" * 40
        result, fault = self.world.go(json.loads(json.dumps(self.kept)), RATTLE_FUEL="3")
        self.assertIsNone(fault)
        stopped = result["rows"]["stopped"]
        self.assertEqual(set(stopped), set(self.names))
        self.assertEqual(stopped["a change in mid"]["parts"], ["runner", "other files", "rattle/low"])
        self.assertEqual(stopped["a change in other"]["parts"], ["runner", "other files"])
        with unittest.mock.patch.object(ci_proofs, "outside_crates", lambda: lambda p: p.startswith("rattle/bazel/")):
            told = ci_proofs.stopped_by([result], lambda commit: ["rattle/low/src/lib.rt", "rattle/bazel/BUILD.bazel", "docs/a.md"])
        self.assertEqual(told, ["- `o3-wrong`: 0 of 4 taken. Not taken, by cause:", "  - 4: other files (bazel/BUILD.bazel)", "  - 4: runner",
                                "  - 2: low (low/src/lib.rt)"])
        del self.kept["a change in mid"]
        result, _ = self.world.go(json.loads(json.dumps(self.kept)))
        told = ci_proofs.stopped_by([result], lambda commit: [])
        self.assertIn("  - 1: there is no earlier result of it", told)

    def test_a_rows_steps_are_asked_before_it_runs(self):
        """prove.py's functions lose their bad rows from their lists, and a row that is gone has no steps to ask for."""
        real = ci_proofs.script_rows
        def rows_gone(of, *more):
            real(of, *more)
            def gone(name): raise KeyError(name)
            of.steps = gone
        with unittest.mock.patch.object(ci_proofs, "script_rows", rows_gone): result, fault = self.world.go()
        self.assertEqual((fault, set(result["rows"]["kept"])), (None, set(self.names)))

    def test_a_command_reads_only_the_files_of_its_key(self):
        of = {"mid": {"mid", "low", "logic"}, "other": {"other", "logic"}}
        self.assertEqual({c for c, _ in self.world.seen}, set(of))
        for crate, could in self.world.seen: self.assertEqual(could, of[crate], crate)
        for crate in ("low", "mid", "other", "logic"): self.assertTrue(os.path.exists(f"{self.world.repo}/rattle/{crate}/src/lib.rt"))

    def test_whole_folders_are_moved_where_nothing_else_is_in_them(self):
        every = ["a/kept", "a/b/gone", "a/b/c/gone", "d/gone", "d/e/kept", "f/gone", "top"]
        gone = ["a/b/gone", "a/b/c/gone", "d/gone", "f/gone", "top"]
        self.assertEqual(ci_proofs.rows.tops(gone, every), ["a/b", "d/gone", "f", "top"])

    def test_only_a_copy_stores_a_row(self):
        os.remove(f"{self.world.repo}/{ci_proofs.rows.COPY}")
        result, fault = self.world.go()
        self.assertEqual((fault, result["rows"]["kept"]), (None, {}))

    def test_a_file_that_nobody_listed(self):
        for path in ("rattle/somewhere/new/file.antt", "x86-model/x86-user/antt/New.antt", "rattle/logic/target/File.antt"):
            self.world.write(f"{self.world.repo}/{path}", "new\n")
            self.assertEqual(self.taken()[0], set(), path)
            os.remove(f"{self.world.repo}/{path}")

    def test_a_link_and_where_it_leads(self):
        os.makedirs(f"{self.world.repo}/rattle/third_party")
        put(f"{self.world.repo}/rattle/third_party/a", "a\n"); put(f"{self.world.repo}/rattle/third_party/b", "a\n")
        os.symlink("../third_party/a", f"{self.world.repo}/rattle/logic/linked")
        self.first, _ = self.world.go(); self.kept = self.first["rows"]["kept"]
        os.remove(f"{self.world.repo}/rattle/logic/linked"); os.symlink("../third_party/b", f"{self.world.repo}/rattle/logic/linked")
        self.assertEqual(self.taken()[0], set())

    def test_a_file_that_the_layout_writes(self):
        real = self.world.go
        def laid_out(earlier=None, **more):
            out = f"{self.world.at}/out{self.world.run + 1}"
            self.world.write(f"{out}/tree/rattle/build/call-table/src/lib.antt", "another table\n")
            with unittest.mock.patch.object(os, "makedirs", functools.partial(os.makedirs, exist_ok=True)): return real(earlier, **more)
        self.world.go = laid_out
        self.assertEqual(self.taken()[0], set())

    def test_a_link_out_of_the_repository(self):
        os.symlink(f"{self.world.at}/rattle", f"{self.world.repo}/rattle/logic/out")
        ci_proofs.rows.listing.cache_clear()
        with self.assertRaisesRegex(SystemExit, "leads out of the repository"): ci_proofs.rows.listing(self.world.repo)

    def test_the_copy(self):
        kept = ("rattle/logic/tests/a.antt", "rattle/logic/target/a.antt", "rattle/mid/src/lib.rt")
        gone = ("rattle/README.md", "rattle/tests/a.rt", "rattle/tools/other/a.py", "rattle/compiler/backend/arm64/statements.tsv")
        for path in (*kept[:2], *gone): self.world.write(f"{self.world.repo}/{path}", "x\n")
        to = self.world.at + "/copy"
        with contextlib.redirect_stdout(io.StringIO()): ci_proofs.rows.export(self.world.repo, to)
        for path in kept: self.assertTrue(os.path.isfile(f"{to}/{path}"), path)
        for path in gone: self.assertFalse(os.path.exists(f"{to}/{path}"), path)
        ci_proofs.rows.listing.cache_clear()
        self.assertEqual(ci_proofs.rows.listing(to), ci_proofs.rows.listing(self.world.repo))

    def test_a_changed_row(self):
        self.world.rows[0][2] = "other"  # reads another crate
        self.world.rows[0][1] = "other"
        taken, ran, its = self.taken()
        self.assertNotIn("a change in mid", taken)
        self.assertIn("has changed", its["ran"]["a change in mid"])
        self.assertLessEqual(ran, {"a change in mid"})

    def test_a_changed_judge(self):
        for path in ("refused.py", "performs/prove.py", "parts.py"):
            was = text_of(f"{self.world.arm64}/{path}")
            put(f"{self.world.arm64}/{path}", was + "def more(): return 2\n")
            self.assertEqual(self.taken()[0], set(), path)
            put(f"{self.world.arm64}/{path}", was)
        put(self.world.arm64 + "/prove.py", "def judge(): return LIMIT\nLIMIT = 2\nWRONG = [1]\n")  # a constant that the judge reads
        self.assertEqual(self.taken()[0], set())
        # Comments, main and another row in a table don't run another row again.
        put(self.world.arm64 + "/prove.py", '"""Words."""\n# more\ndef judge(): return LIMIT\ndef main(): pass\nLIMIT = 1\nWRONG = [1, 2]\n')
        self.assertEqual(len(self.taken()[0]), 3)

    def test_a_changed_checker_or_environment(self):
        for more in ({"ImageVersion": "2"}, {"RATTLE_FUEL": "3"}):
            self.assertEqual(self.taken(**more)[0], set(), more)
        with unittest.mock.patch.object(ci_proofs.rows, "VERSION", 3): self.assertEqual(self.taken()[0], set())
        put(self.world.at + "/rattle", "another compiler")
        self.assertEqual(self.taken()[0], set())

    def test_what_is_never_stored(self):
        self.world.accepted = {"a change in mid"}
        self.world.rows[2] = ["a change in other", "other", "mid"]  # its changed crate isn't rebuilt
        result, fault = self.world.go()
        self.assertIn("a change in mid", fault)
        self.assertEqual(set(result["rows"]["kept"]), {"another in mid", "another in other"})
        self.assertIn("no command read the crate of rattle/other/src/lib.rt", self.world.said.getvalue())
        self.world.accepted = set()
        again, fault = self.world.go(result["rows"]["kept"])
        self.assertIsNone(fault)
        self.assertLessEqual({"a change in mid", "a change in other"}, set(again["rows"]["ran"]))

    def test_a_missing_old_or_damaged_entry(self):
        del self.kept["a change in mid"]
        self.kept["another in mid"] = {"run": "1"}
        self.kept["a change in other"]["date"] -= ci_proofs.rows.MAX_AGE + 1
        self.kept["another in other"]["judged"] = None
        self.assertEqual(self.taken()[0], set())

    def test_from_nothing_takes_nothing(self):
        with unittest.mock.patch.object(ci_proofs, "FROM_NOTHING", True): self.assertEqual(self.taken()[0], set())
        with unittest.mock.patch.object(ci_proofs, "TOGETHER", True): self.assertEqual(self.taken()[0], set())  # none of them is from nothing
        for entry in self.kept.values(): entry["from_nothing"] = True
        with unittest.mock.patch.object(ci_proofs, "TOGETHER", True): self.assertEqual(len(self.taken()[0]), 3)

    def test_a_row_that_no_longer_says_the_same(self):
        self.world.line = 2  # as if something that the key doesn't have had changed
        result, fault = self.world.go(self.kept)
        name, = result["rows"]["sample"]
        self.assertIn(f"no longer holds, though its key is the same: {name}", fault)
        self.assertEqual((result["rows"]["stale"], result["rows"]["checked"]), ([name], {name: "differs"}))
        self.assertNotIn(name, result["rows"]["kept"])
        told, found = ci_proofs.rows_told([result])
        self.assertIn(f"o3-wrong: the stored result of {name} no longer holds", found)

    def test_what_the_verdict_says_and_asks(self):
        result, fault = self.world.go(self.kept)
        now = max(e["date"] for e in self.kept.values()) + 3 * 86400 + 5
        told, found = ci_proofs.rows_told([result], now)
        self.assertEqual((told, found), ("3 of 4 wrong variants taken from earlier runs, the oldest last run 3 days ago, in run 1. 1 more that could be taken ran again, and said the same.", []))
        result["rows"]["sample"] = []
        self.assertIn("none of those that could be ran", ci_proofs.rows_told([result])[1][0])
        steps = [f"o3 wrong one refused: {n}" for n in self.names]
        want = {"o3-wrong-1": steps[:2], "o3-wrong-2": steps[2:]}
        def has(*its): return {f"o3-wrong-{i + 1}": {"steps": {s: "accepted" for s in of}} for i, of in enumerate(its)}
        self.assertEqual(ci_proofs.pooled(want, has(steps[1:], steps[:1])), [])  # shared out otherwise
        self.assertEqual(ci_proofs.pooled(want, has(steps[:2], steps[3:])), [f"{steps[2]} (o3-wrong): missing"])
        self.assertIn("in both", ci_proofs.pooled(want, has(steps[:3], steps[2:]))[0])

    def test_the_verdict_names_each_run_that_rows_are_from(self):
        entry = lambda run: {"run": run, "date": time.time()}
        row = {"rows": {"kind": "o3-wrong", "taken": {"a": entry("3"), "b": entry("4")}, "ran": {"c": "x"}, "sample": ["c"], "stale": [], "checked": {}}}
        self.assertIn("The taken ones are from runs 3, 4.", ci_proofs.rows_told([row])[0])

    def test_the_shares_end_together(self):
        times = {"a": 100, "b": 90, "c": 10, "d": 5, "e": 1}
        groups = ci_proofs.split(list(times), 2, times.get)
        self.assertEqual(sorted(sum(times[n] for n in g) for g in groups), [101, 105])

    def test_what_is_said_of_a_row(self):
        one = ci_proofs.rows.judgement(["refused by mid contracts, at a/b.antt:3: x", "    the goal fails", "    | error: y"], ["error: y\n --> a/b.antt:3:1\nerror: z\n --> c.antt:9:1"])
        other = ci_proofs.rows.judgement(["refused by mid contracts, at c.antt:9: x"], ["error: z\n --> c.antt:9:1\nerror: y\n --> a/b.antt:3:1"])
        def entry(judged): return {"steps": {"s": "accepted"}, "judged": judged}
        self.assertTrue(ci_proofs.rows.same(entry(one), entry(other)))  # the two errors in either order
        for line in ("refused by mid theorem, at a/b.antt:3: x", "refused by mid contracts, at d.antt:1: x"):
            self.assertFalse(ci_proofs.rows.same(entry(one), entry(ci_proofs.rows.judgement([line], []))), line)
        darwin = ci_proofs.rows.judgement(["ok  a row: refused in one, two: the goal fails here (the premise is used)"], [])
        self.assertEqual(darwin["head"], ["ok a row: refused in one, two (the premise is used)"])

    def test_earlier_runs(self):
        def result(run, finished, kept, stale=(), rattle="R"):
            return {"job": "o3-wrong-1", "run": run, "finished": finished, "used": {"rattle": rattle},
                    "rows": {"kept": kept, "stale": list(stale), "seconds": {n: int(run) for n in kept}}}
        said = {"9": result("9", False, {"a": {"x": 9}}, stale=["b"]), "8": result("8", True, {"a": {"x": 8}}, rattle="S"),
                "7": result("7", True, {"a": {"x": 7}, "b": {"x": 7}}), "6": result("6", True, {"c": {"x": 6}})}
        def download(run, name, folder, repo): os.makedirs(folder, exist_ok=True); put(f"{folder}/o3-wrong-1.json", json.dumps(said[run]))
        with tempfile.TemporaryDirectory() as at, unittest.mock.patch.multiple(tools, runs_with=lambda *_: list(said), download=download, gh=lambda *_: '{"jobs": []}'), \
                unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "RATTLE": at + "/rattle", "RUN": "10"}), \
                unittest.mock.patch.multiple(ci_proofs, GROUPS={"o3-wrong": 1}, sum_of=lambda _: "R"), contextlib.redirect_stdout(io.StringIO()):
            found = ci_proofs.earlier_rows("o3-wrong", at + "/folder")
        # Not from a job that failed or another compiler, and not a row that a later run found stale.
        self.assertEqual(found["entries"], {"a": {"x": 7}})
        self.assertEqual(found["times"]["a"], 9)

    def test_a_row_stale_in_one_job_is_not_taken_from_an_older_run_of_another(self):
        def result(job, run, finished, kept, stale=()):
            return {"job": job, "run": run, "finished": finished, "used": {"rattle": "R"}, "rows": {"kept": kept, "stale": list(stale)}}
        said = {("o3-wrong-1", "11"): result("o3-wrong-1", "11", True, {}),
                ("o3-wrong-1", "10"): result("o3-wrong-1", "10", False, {}, stale=["b"]),
                ("o3-wrong-2", "11"): result("o3-wrong-2", "11", False, {}),
                ("o3-wrong-2", "9"): result("o3-wrong-2", "9", True, {"b": {"x": 9}, "c": {"x": 9}})}
        def download(run, name, folder, repo): job = name.removeprefix("result-"); os.makedirs(folder, exist_ok=True); put(f"{folder}/{job}.json", json.dumps(said[job, run]))
        runs = lambda name, repo: [run for job, run in said if "result-" + job == name]
        with tempfile.TemporaryDirectory() as at, unittest.mock.patch.multiple(tools, runs_with=runs, download=download, gh=lambda *_: '{"jobs": []}'), \
                unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "RATTLE": at + "/rattle", "RUN": "12"}), \
                unittest.mock.patch.multiple(ci_proofs, GROUPS={"o3-wrong": 2}, sum_of=lambda _: "R"), contextlib.redirect_stdout(io.StringIO()):
            found = ci_proofs.earlier_rows("o3-wrong", at + "/folder")
        self.assertEqual(found["entries"], {"c": {"x": 9}})

    def test_a_new_cut_of_the_jobs_is_in_no_rows_key(self):
        """What judges a row is in every row's key, and what only cuts the jobs or fetches earlier results is in none."""
        import rows
        text = text_of(ci_proofs.__file__)
        def codes(changed):
            with tempfile.TemporaryDirectory() as at:
                put(at + "/ci_proofs.py", changed)
                with unittest.mock.patch.object(ci_proofs, "__file__", at + "/ci_proofs.py"):
                    return [ci_proofs.Rows(kind, None).code()[0] for kind in ci_proofs.ROWS]
        def edited(name):
            """The file with one more line at the start of the body of this function or class."""
            node, = [n for n in ast.parse(text).body if getattr(n, "name", None) == name]
            lines, first = text.split("\n"), node.body[0]
            line = lines[first.lineno - 1]
            head, rest = line[:first.col_offset], line[first.col_offset:]
            indent = head if not head.strip() else "    "
            lines[first.lineno - 1:first.lineno] = [*[head.rstrip()] * bool(head.strip()), indent + "changed = 1", indent + rest]
            return "\n".join(lines)
        same = codes(text)
        # Judging and running: each makes every row's key new.
        for name in ("run_rows", "arm64_rows", "wrong", "script_rows", "darwin_run_rows", "one_by_one", "outcome", "measured", "out_of_memory",
                     "run", "run_in_copy", "unpack", "snapshot", "put_back", "Rows", "Recorder", "Result", "shared_out", "given"):
            self.assertTrue(all(old != new for old, new in zip(same, codes(edited(name)))), name)
        # The cut and the fetching: none.
        for name in ("group", "split", "jobs", "times", "timed", "guess", "size_of", "weight_of", "darwin_weight", "script_weight",
                     "script_wrong", "earlier", "earlier_rows", "earlier_library", "result_names"):
            self.assertEqual(codes(edited(name)), same, name)
        for old, new in (('"o3-wrong": 12', '"o3-wrong": 10'), ('LONG = ("proof_terms", "simplify")', 'LONG = ("proof_terms",)')):
            self.assertIn(old, text)
            self.assertEqual(codes(text.replace(old, new)), same, old)
        for path in ("rattle/tools/ci-proofs/times.json", "rattle/tools/ci-proofs/times.py"): self.assertTrue(rows.LEFT_OUT.search(path), path)
        self.assertFalse(rows.LEFT_OUT.search("rattle/tools/ci-proofs/ci_proofs.py"))

    def test_rows_of_a_job_that_the_cut_no_longer_has(self):
        said = {"job": "o3-wrong-14", "run": "5", "finished": True, "used": {"rattle": "R"}, "rows": {"kept": {"a": {"x": 5}}}}
        def download(run, name, folder, repo): os.makedirs(folder, exist_ok=True); put(f"{folder}/o3-wrong-14.json", json.dumps(said))
        def gh(_, path): return json.dumps({"jobs": []} if "/jobs" in path else {"artifacts": [{"name": "result-o3-wrong-14", "expired": False}]})
        with tempfile.TemporaryDirectory() as at, unittest.mock.patch.multiple(tools, gh=gh, download=download, runs_with=lambda name, _: ["5"] * (name == "result-o3-wrong-14")), \
                unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "RATTLE": at + "/rattle", "RUN": "10"}), \
                unittest.mock.patch.multiple(ci_proofs, GROUPS={"o3-wrong": 2}, sum_of=lambda _: "R"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ci_proofs.earlier_rows("o3-wrong", at + "/folder")["entries"], {"a": {"x": 5}})

    def test_the_library_is_taken_whole(self):
        key = "k" * 64
        steps = {s: "accepted" for s in ci_proofs.library_steps()}
        def said(run, **more): return {"job": "library", "run": run, "finished": True, "steps": steps,
                                       "whole": {"key": key, "run": run, "date": time.time(), "from_nothing": False}, **more}
        for its, found in ((said("5"), True), (said("5", finished=False), False), (said("5", steps={}), False),
                           (said("5", whole={"key": "other", "run": "5", "date": time.time()}), False),
                           (said("5", whole={"key": key, "run": "5", "date": 0}), False)):
            def download(run, name, folder, repo): os.makedirs(folder, exist_ok=True); put(folder + "/library.json", json.dumps(its))
            with unittest.mock.patch.multiple(tools, runs_with=lambda *_: ["5"], download=download, gh=lambda *_: '{"jobs": []}'), \
                    unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "RUN": "6", "REUSE": "yes"}), \
                    unittest.mock.patch.object(ci_proofs, "library_key", lambda: key), tempfile.TemporaryDirectory() as at, \
                    contextlib.redirect_stdout(io.StringIO()) as heard:
                result = ci_proofs.Result("library", at)
                ran = []
                with unittest.mock.patch.object(os, "wait4", lambda *_: (0, 0, types.SimpleNamespace(ru_maxrss=0, ru_utime=0, ru_stime=0))):
                    ci_proofs.run_library(result, at, words=["true"])
                self.assertEqual(result.has["whole"]["taken"], found, its)
                if found: self.assertIn("taken whole from run 5", heard.getvalue()); self.assertEqual(result.has["steps"], steps)

    def test_the_verdict_of_a_taken_library_says_nowhere_that_it_ran(self):
        def told(taken):
            with tempfile.TemporaryDirectory() as at:
                os.makedirs(at + "/results"); put(at + "/needs", "{}")
                put(at + "/results/library.json", json.dumps({"job": "library", "commands": [], "steps": {}, "used": {}, "finished": True,
                                                              "whole": {"run": "5", "taken": taken}}))
                with unittest.mock.patch.multiple(ci_proofs, faults=lambda *_: [], expected=lambda _: {}, other_scripts=lambda _: []), \
                        unittest.mock.patch.dict(os.environ, {"COMMIT": "c" * 40, "RUN": "6"}), contextlib.redirect_stdout(io.StringIO()) as heard, self.assertRaises(SystemExit):
                    ci_proofs.verdict(["library"], at + "/results", at + "/needs")
                return heard.getvalue()
        self.assertIn(ci_proofs.LIBRARY_RAN, told(False))
        said = told(True)
        self.assertNotIn(ci_proofs.LIBRARY_RAN, said)
        self.assertIn("as run 5 proved them from the same input, and not again here", said)

    def test_the_librarys_key_has_no_proof_of_the_compiler(self):
        files = set(tools.library_inputs())
        self.assertFalse([f for f in files if f.startswith("rattle/compiler/") and f.endswith(".antt") and not tools.is_read(f)])
        for path in ("rattle/compiler/backend/arm64/assembler/src/lib.rt", "rattle/tools/arm64-port/M4.2/gen-crates.sh",
                     "rattle/tools/release/build-native.sh", "rattle/tests/rattle-mac/darwin/main.rt",
                     "rattle/tools/rattle-mac/lay_std.py"):
            self.assertIn(path, files)


class DailyRows(unittest.TestCase):
    """A daily run and the reuse of rows together: the rows that one run stored are found on GitHub by `earlier_rows`, and taken by the next."""
    def test_rows_of_a_daily_run(self):
        sys.path.insert(0, ci_proofs.ARM64)
        with tempfile.TemporaryDirectory() as at:
            world = World(os.path.realpath(at))
            with unittest.mock.patch.object(ci_proofs, "DAILY", True):
                first, fault = world.go()
                self.assertIsNone(fault)
                red, pinned = {}, ci_proofs.sum_of(world.at + "/rattle")
                said = {"1": {"job": "o3-wrong-1", "run": "1", "finished": True, "used": {"rattle": pinned}, "rows": first["rows"]}}
                def download(run, name, folder, repo): os.makedirs(folder, exist_ok=True); put(f"{folder}/o3-wrong-1.json", json.dumps(said[run]))
                def found(runs):
                    """What the next job finds, where the daily checker is from run 1."""
                    with unittest.mock.patch.multiple(tools, runs_with=lambda *_: list(runs), download=download,
                                                      gh=lambda *_: json.dumps({"jobs": [{"name": "tool-tests", "conclusion": red.get("1", "success")}]})), \
                            unittest.mock.patch.object(ci_proofs.pin, "pin", lambda: {"daily": {"run": "1"}}), unittest.mock.patch.dict(ci_proofs.GROUPS, {"o3-wrong": 1}), \
                            unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": "o/r", "RATTLE": world.at + "/rattle", "RUN": "9"}), contextlib.redirect_stdout(io.StringIO()):
                        return ci_proofs.earlier_rows("o3-wrong", at + "/found")["entries"]
                entries = found(["1"])
                self.assertEqual(set(entries), {r[0] for r in World.ROWS})
                self.assertEqual(found([]), entries)  # the checker's own run, though GitHub's list no longer has it
                # An edit of the compiler leaves the checker's bytes, so only the rows that read the edited file run.
                world.write(world.repo + "/rattle/other/src/lib.rt", "changed\n")
                result, fault = world.go(json.loads(json.dumps(entries)))
                self.assertIsNone(fault)
                self.assertTrue({"a change in mid", "another in mid"} & set(result["rows"]["taken"]))
                self.assertFalse({"a change in other", "another in other"} & set(result["rows"]["taken"]))
                red["1"] = "failure"
                self.assertEqual(found(["1"]), {})
                red.clear()
                # Another checker gets none.
                world.write(world.at + "/rattle", "another compiler")
                self.assertEqual(found(["1"]), {})


class Environment(unittest.TestCase):
    def test_the_grounds_own_checks_leave_no_variable(self):
        """The ground job makes keys after them, and a job of rows has to make the same ones."""
        before = dict(os.environ)
        with unittest.mock.patch.object(ci_proofs.own_checks.one_step, "run", lambda *_: (0, "", None)), \
                contextlib.redirect_stdout(io.StringIO()):
            ci_proofs.own_checks.run_antt(types.SimpleNamespace(command=lambda *_: None, step=lambda *_: None), "a check", [], ".")
        self.assertEqual(dict(os.environ), before)


class RowsOfThisTree(unittest.TestCase):
    """The key of a row on the repository as it is."""
    @classmethod
    def setUpClass(cls):
        cls.tools = tempfile.TemporaryDirectory()
        cls.env = unittest.mock.patch.dict(os.environ, stand_in_tools(cls.tools.name))
        cls.env.start()
        cls.prove = ci_proofs.load("/none")
        cls.of = ci_proofs.Rows("arm64-wrong", cls.prove)
        cls.listing = ci_proofs.rows.listing(ci_proofs.REPO)

    @classmethod
    def tearDownClass(cls): cls.env.stop(); cls.tools.cleanup()

    def key(self, crate, changed=None):
        """A row's key, with one file of the listing changed, added or gone."""
        listing = self.listing | ({changed: "file another"} if changed else {})
        with unittest.mock.patch.object(ci_proofs.rows, "listing", lambda root: listing), \
                unittest.mock.patch.object(self.of, "value", lambda row: row):
            return self.of.key("word a row", self.of.closure(crate))

    def in_code(self): return {os.path.relpath(f, ci_proofs.REPO) for f in self.of.scripts()}

    def folders_read(self, crate):
        """Every folder that a command about the crate can read, with one file of each, from the tree as it is: the libraries
        of the logic, the crate and all below it, and what takes their places in over/."""
        rattle = ci_proofs.REPO + "/rattle"
        tops = [f.removesuffix("/src") for _, f in self.prove.libraries()[0] if not f.startswith("build/")]
        tops += [self.prove.CRATES[c][0] for c in [*self.prove.below(crate), crate]]
        inner = {self.prove.CRATES[c][0] for c in self.prove.CRATES}
        inner |= {f.removeprefix("rattle/") for f in ci_proofs.rows.crate_folders(self.listing)}  # a crate whether it's listed or not
        found = {}
        for top in tops:
            for at, folders, names in os.walk(os.path.normpath(f"{rattle}/{top}"), followlinks=True):
                folders[:] = [f for f in folders if os.path.relpath(f"{at}/{f}", rattle) not in inner]  # another crate's own
                its = [n for n in sorted(names) if n.endswith((".antt", ".rt", ".rs", ".bazel", ".json", ".lock"))]
                if its: found[os.path.relpath(os.path.realpath(f"{at}/{its[0]}"), ci_proofs.REPO)] = top
        return found

    def test_an_edit_in_every_folder_that_a_row_can_read_changes_its_key(self):
        for crate in ("arm64_darwin", "codegen", "runtime"):
            read, key = self.folders_read(crate), self.key(crate)
            keyed = {p for p, _ in self.of.read(self.of.closure(crate))} | self.in_code()  # `key` hashes exactly what `read` gives
            self.assertGreater(len(read), 100, crate)
            self.assertFalse([p for p in read if p not in keyed], crate)
            for path in sorted(set(read) - self.in_code())[::100]: self.assertNotEqual(self.key(crate, path), key, path)

    def test_the_files_that_were_missing(self):
        key = self.key("arm64_darwin")
        model = "rattle/compiler/backend/arm64/model/src/Decode.antt"
        semantics = min(p for p in self.listing if p.startswith("rattle/logic/semantics/") and p.endswith(".antt"))
        x86, user = (min(p for p in self.listing if p.startswith(f"x86-model/{d}/antt/")) for d in ("x86", "x86-user"))
        target = min(p for p in self.listing if p.startswith("rattle/compiler/backend/codegen/optimizing/x86/target/"))
        for path in (model, semantics, x86, user):
            self.assertIn(path, self.listing)
            self.assertNotEqual(self.key("arm64_darwin", path), key, path)
        # A crate of its own inside codegen's folder, which the script doesn't list: no command of a row names it.
        self.assertEqual(self.key("codegen", target), self.key("codegen"), target)
        self.assertIn(target, self.of.unneeded("codegen"), target)

    def test_another_crates_lemma_leaves_the_key(self):
        lemma = "rattle/compiler/backend/arm64/darwin/lemmas/Commands.antt"
        self.assertIn(lemma, self.listing)
        self.assertNotEqual(self.key("arm64_darwin", lemma), self.key("arm64_darwin"))
        self.assertEqual(self.key("assembler", lemma), self.key("assembler"))
        self.assertIn(lemma, self.of.unneeded("assembler"))
        self.assertNotIn(lemma, self.of.unneeded("arm64_darwin"))

    def test_a_crate_that_no_list_names_and_another_lists_script_leave_the_key(self):
        key = self.key("arm64_darwin")
        for path in ("rattle/compiler/cli/src/steps.rt", "rattle/compiler/cli/rattle/src/declared.rt", "rattle/compiler/backend/arm64/quick/prove.py"):
            self.assertIn(path, self.listing)
            self.assertEqual(self.key("arm64_darwin", path), key, path)
        of = ci_proofs.Rows("quick-wrong", self.prove)
        self.assertIn("rattle/compiler/backend/arm64/quick/left_out.tsv", {p for p, _ in of.read([])})

    def test_a_changed_statement_below_is_in_the_key(self):
        for path in ("rattle/compiler/backend/arm64/order/specs/Graph.antt", "rattle/compiler/backend/arm64/order/lemmas/Calls.antt"):
            self.assertIn(path, self.listing)
            self.assertNotEqual(self.key("arm64_darwin", path), self.key("arm64_darwin"), path)

    def test_what_a_row_is_run_without_is_not_in_its_key(self):
        for crate in ("arm64_darwin", "assembler"):
            gone = self.of.unneeded(crate)
            key = self.key(crate)
            self.assertFalse([p for p in gone[::200] if self.key(crate, p) != key], crate)

    def test_the_order_row_has_orders_files(self):
        """order/'s own script has AnTT read them, and no command of the compiler names the crate."""
        row = f"order {self.prove.WRONG_ORDER[0][0]}"
        def key(changed=None):
            listing = self.listing | ({changed: "file another"} if changed else {})
            with unittest.mock.patch.object(ci_proofs.rows, "listing", lambda root: listing):
                return self.of.key(row, sorted(map(list, self.of.declared(row))))
        first = key()
        for name in ("specs/Graph.antt", "lemmas/Calls.antt", "tests/check.py"):
            path = "rattle/compiler/backend/arm64/order/" + name
            self.assertIn(path, self.listing)
            self.assertNotEqual(key(path), first, name)

    def test_links_lead_to_keyed_files(self):
        real = os.path.realpath(ci_proofs.REPO)
        for path, what in self.listing.items():
            if not what.startswith("link "): continue
            to = os.path.relpath(os.path.realpath(f"{real}/{path}"), real)
            self.assertTrue(to in self.listing or any(p.startswith(to + "/") for p in self.listing), f"{path} -> {to}")


class TheoremsAndFollows(unittest.TestCase):
    def test_only_the_named_uses_pass(self):
        says = ci_proofs.load().names_follows
        its = "from Rattle.assembler.specs.Follows use "
        self.assertFalse(says(its + "Allows, Chip\n"))
        self.assertFalse(says(its + "Chip\n"))
        for line in (its + "Follows", "use Follows", its + "Allows", its + "Allows, Chip, Follows", its + "Chip, Allows", its + "Allows, Chip, HasCode",
                     "from Rattle.arm64_theory.specs.Lemmas.Follows use Allows, Chip", "  (follows : Follows chip)"):
            self.assertTrue(says(line + "\n"), line)


class Build(unittest.TestCase):
    def test_env_gets_its_options_before_its_variables(self):
        # After the first NAME=value, env takes an option for the program to run.
        text = text_of(f"{ci_proofs.HERE}/build.sh").replace("\\\n", " ")
        calls = [line.split() for line in text.splitlines() if line.split()[:1] == ["env"]]
        self.assertTrue(calls)
        for words in calls:
            given = False
            for word in words[1:]:
                if word == "cargo":
                    break
                given = given or "=" in word
                self.assertFalse(given and word.startswith("-"), " ".join(words))

# The tests that take minutes are started first, so that none of them is left to run alone at the end.
SLOW = ("test_o3_runs_what_its_script_runs", "test_the_jobs_run_what_check_sh_runs", "test_quick_runs_what_its_script_runs")


def every_test(tests):
    for it in tests: yield from every_test(it) if isinstance(it, unittest.TestSuite) else [it]


def side_by_side(at_once):
    """Each test in a process of its own, `at_once` at a time. What one says comes out in one piece, when it has ended."""
    names = [it.id().removeprefix("__main__.") for it in every_test(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))]
    names.sort(key=lambda name: name.split(".")[-1] not in SLOW)
    def one(name):
        start = time.monotonic()
        r = subprocess.run([sys.executable, "-B", os.path.realpath(__file__), name], capture_output=True, text=True)
        return name, r, time.monotonic() - start
    start, failed, skipped = time.monotonic(), [], 0
    with concurrent.futures.ThreadPoolExecutor(at_once) as pool:
        for done in concurrent.futures.as_completed([pool.submit(one, name) for name in names]):
            name, r, took = done.result()
            # A test that did not run at all, or a process that died without a word, must not count as one that passed.
            ran = re.search(r"^Ran 1 test in ", r.stderr, re.M)
            how = "ok" if r.returncode == 0 and ran else "FAILED"
            if how == "FAILED": failed.append(name)
            elif more := re.search(r"^OK \(skipped=(\d+)\)", r.stderr, re.M): skipped += int(more[1]); how = "skipped"
            print(f"{how} {name} ({took:.0f} s)\n{r.stdout}" + (r.stderr if how == "FAILED" else ""), end="", flush=True)
    print(f"Ran {len(names)} tests in {time.monotonic() - start:.0f} s, {at_once} at a time; {skipped} skipped")
    if failed: sys.exit("".join(f"FAILED: {name}\n" for name in sorted(failed)) + f"{len(failed)} of {len(names)} tests failed")
    print("OK")


if __name__ == "__main__":
    if sys.argv[1:2] == ["play"]: play(*sys.argv[2:])
    elif sys.argv[1:2] == ["shared"]: shared_of(*sys.argv[2:])
    elif sys.argv[1:]: unittest.main()
    # A Mac that is used for other things too gets two processes, and a runner all its processors.
    else: side_by_side(int(os.environ.get("TEST_JOBS") or (2 if sys.platform == "darwin" else os.cpu_count())))
