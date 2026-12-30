#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run-tests.py DIR [REPEAT] [--show]: on Windows, runs the programs that tests.py built into DIR, and counts those that passed, failed
and were skipped. A test passes if the program ends with its status and writes exactly its output to standard output.
Some tests have an expectation of Windows' own (tests.py says which, and why); those that pass with it are counted
apart. For each of them it also builds the same source with this machine's `rustc`, and shows what that prints and
whether ours prints the same: an answer from outside.
With --show, a test that fails also has all that ours printed shown, and Rust is asked about it too.

--through RUNNER runs each program as `RUNNER program.exe arguments`, for a first look in Wine on a Mac or Linux:
`--jobs N` at once, `--results FILE` for each test's answer and time. Rust is not asked then, and only the low eight
bits of a status are compared, which is what such a runner can pass on. wine-silent.txt beside this script names the
tests where Wine is known to answer otherwise than Windows: they are counted apart. What passes there has NOT been
tested on Windows.
EXPERIMENTAL: nothing about Windows is verified."""
import concurrent.futures, difflib, json, os, pathlib, signal, subprocess, sys, tempfile, time

through = None  # the runner of --through


def run_in_files(command, scratch, stdin, environment, seconds):
    """A run with files for all three streams, as `bazel test` gives them (`program < input > output`): a test may
    read its input at an offset, which a pipe doesn't have; and a runner's background processes would keep a pipe open."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as streams:
        streams = pathlib.Path(streams)
        (streams / "in").write_bytes(stdin)
        with open(streams / "in", "rb") as given, open(streams / "out", "wb") as out, open(streams / "err", "wb") as err:
            process = subprocess.Popen(command, cwd=scratch, stdin=given, stdout=out, stderr=err, env=environment,
                                       start_new_session=True)
            try:
                status = process.wait(timeout=seconds)
            except subprocess.TimeoutExpired:
                # On Windows there is no group to kill; the program itself is.
                os.killpg(process.pid, signal.SIGKILL) if hasattr(os, "killpg") else process.kill()
                process.wait()
                return None
        return subprocess.CompletedProcess(process.args, status, (streams / "out").read_bytes(),
                                           (streams / "err").read_bytes())

def run(folder, test, program=None):
    """One run of a test's program in an empty folder; None if it did not end in two minutes."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        stdin = (folder / test["input"]).read_bytes() if "input" in test else b""
        if through:
            # The folder as a Windows program names it: the runner's drive Z: is the root.
            named = "Z:" + os.path.realpath(scratch).replace("/", "\\")
            # Little of this shell's environment: a program sees it, and may print it.
            clean = {name: os.environ[name] for name in ("PATH", "HOME", "TMPDIR", "LANG") if name in os.environ}
            return run_in_files([through, str(folder / test["exe"]), *(test["arguments"] or [named])], scratch, stdin,
                                clean | test["variables"], 60)
        return run_in_files([str(program or folder / test["exe"]), *(test["arguments"] or [scratch])], scratch, stdin,
                            os.environ | test["variables"], 120)


def judge(folder, test, done):
    """None if the run is as expected, and else why not."""
    if done is None:
        return "not ended after two minutes"
    status = done.returncode % 2**32
    want = (folder / test["output"]).read_bytes() if "output" in test else b""
    got = done.stdout
    if "may_differ" in test:
        expected_line, other_line = (line.encode() + b"\n" for line in test["may_differ"])
        got = got.replace(other_line, expected_line)
    wanted = test["status"]
    if through:
        status, wanted = status % 256, wanted % 256
    if status == wanted and got == want:
        return None
    why = f"status {status:#x}, not {wanted:#x}" if status != wanted else "other output"
    if done.stdout != want:
        got, expected = done.stdout.split(b"\n"), want.split(b"\n")
        line = next((i for i, (a, b) in enumerate(zip(got, expected)) if a != b), min(len(got), len(expected)))
        why += f"; output differs at line {line + 1}: got {got[line:line + 1]}, expected {expected[line:line + 1]}"
    errors = done.stderr.decode(errors="replace").strip().splitlines()
    if errors:
        why += f"; standard error: {errors[-1][:200]}"
    return why


def ask_rust(folder, test, ours):
    """Builds the test's source with `rustc`, runs it as ours was run, and says where ours differs."""
    name = test["name"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        program = pathlib.Path(scratch) / "reference.exe"
        built = subprocess.run(["rustc", "--edition", "2024", "--crate-name", "reference", "-o", str(program),
                                str(folder / test["reference"])], cwd=scratch, capture_output=True, timeout=300)
        if built.returncode:
            text = f"== {name}: rustc does not build it\n{built.stderr.decode(errors='replace')[-800:]}"
            return text + f"-- ours, status {ours.returncode % 2**32:#x}\n" + ours.stdout.decode(errors="replace")
        done = run(folder, test, program)
    if done is None or ours is None:
        return f"== {name}: Rust's program or ours did not end"
    theirs = done.stdout.decode(errors="replace").splitlines()
    mine = ours.stdout.decode(errors="replace").splitlines()
    status = (done.returncode % 2**32, ours.returncode % 2**32)
    difference = list(difflib.unified_diff(theirs, mine, "Rust", "ours", lineterm="", n=1))
    text = f"== {name}: status of Rust {status[0]:#x}, of ours {status[1]:#x}; {len(theirs)} and {len(mine)} lines, "
    text += f"{'the same' if not difference else 'different'}\n" + "".join(line[:600] + "\n" for line in difference[:120])
    return text


words = sys.argv[1:]


def option(name):
    """The word after `name`, both taken from `words`; None if it isn't there."""
    if name not in words:
        return None
    at = words.index(name)
    value = words[at + 1]
    del words[at:at + 2]
    return value


show = "--show" in words
words = [word for word in words if word != "--show"]
through = option("--through")
jobs = int(option("--jobs") or 1)
results = option("--results")
folder = pathlib.Path(words[0]).resolve()
repeat = int(words[1]) if len(words) > 1 else 1
passed, own, failed, unbuilt, unstable, skipped, outside = [], [], [], [], [], [], []
tests = json.loads((folder / "tests.json").read_text())
probes = [test for test in tests if test.get("probe")]
tests = [test for test in tests if not test.get("probe")]
def timed(test):
    """The runs of a test and the seconds that they took; no runs for a test that has no program."""
    if "exe" not in test:
        return [], 0.0
    start = time.monotonic()
    runs = [run(folder, test) for _ in range(repeat)]
    return runs, time.monotonic() - start


answers, unsaid = [], []
silent = set()
if through and (pathlib.Path(__file__).parent / "wine-silent.txt").is_file():
    lines = (pathlib.Path(__file__).parent / "wine-silent.txt").read_text().splitlines()
    silent = {line.strip() for line in lines if line.strip() and not line.startswith("#")}
with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
    for test, (runs, seconds) in zip(tests, pool.map(timed, tests)):
        name = test["name"]
        if "skipped" in test:
            skipped.append(f"{name}: {test['skipped']}")
            continue
        if "not_built" in test:
            unbuilt.append(f"{name}: {test['not_built']}")
            continue
        if "reference" in test and not through:
            outside.append(ask_rust(folder, test, runs[0]))
        whys = [judge(folder, test, done) for done in runs]
        faults = [why for why in whys if why]
        if show and faults:
            if "reference" not in test and "source" in test and not through:
                outside.append(ask_rust(folder, test | {"reference": test["source"]}, runs[0]))
            if runs[0] is not None:
                lines = runs[0].stdout.decode(errors="replace").splitlines()
                outside.append("\n".join([f"== {name}: all that ours printed, {len(lines)} lines", *lines[:400]]))
        verdict = "passed"
        if name in silent:
            unsaid.append(f"{name}: {faults[0] if faults else 'as expected'}")
            verdict = "silent"
        elif not faults:
            want = (folder / test["output"]).read_bytes() if "output" in test else b""
            if "windows" in test and ("may_differ" not in test or any(done.stdout != want for done in runs)):
                own.append(f"{name}: {test['windows']}")
                verdict = "own"
            else:
                passed.append(name)
        elif len(faults) < len(whys):
            unstable.append(f"{name}: failed {len(faults)} of {repeat} runs: {faults[0]}")
            verdict = "unstable"
        else:
            failed.append(f"{name}: {faults[0]}")
            verdict = "failed"
        answers.append({"name": name, "verdict": verdict, "why": faults[0] if faults else None,
                        "seconds": round(seconds / repeat, 2)})
        if results:
            pathlib.Path(results).write_text(json.dumps(answers, indent=1) + "\n")

for test in [] if through else probes:
    if "not_built" in test:
        outside.append(f"== {test['name']}: ours is not built: {test['not_built']}")
    else:
        outside.append(ask_rust(folder, test, run(folder, test)))

# The one test that has been seen to answer both ways, many times.
for test in tests:
    if test["name"] == "tests/library/io:descriptors" and "exe" in test and not through:
        faults = [why for why in (judge(folder, test, run(folder, test)) for _ in range(200)) if why]
        outside.append(f"== {test['name']}, 200 runs: {len(faults)} failed" + (f": {faults[0]}" if faults else ""))

report = [f"passed {len(passed)}, passed with Windows' own expectation {len(own)}, failed {len(failed)}, "
          f"not built {len(unbuilt)}, unstable {len(unstable)}, skipped {len(skipped)}; each run {repeat} times (experimental, nothing is verified)" + (f"; run through {through}, which is not Windows" if through else ""),
          "", "failed:", *failed, "", "not built:", *unbuilt, "", "unstable:", *unstable, "", "passed with Windows' own expectation:", *own, "", "skipped:", *skipped]
if unsaid:
    report += ["", f"{len(unsaid)} that this runner says nothing about (wine-silent.txt):", *unsaid]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(report))
print("\nBeside Rust on this machine, and other questions:")
print("\n".join(outside))
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(["```", *report, "```", ""]))
sys.exit(1 if failed or unbuilt or unstable else 0)
