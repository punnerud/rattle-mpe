#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run-tests.py DIR [REPEAT] [--show]: on Windows, runs the programs that tests.py built into DIR, and counts those that passed, failed
and were skipped. A test passes if the program ends with its status and writes exactly its output to standard output.
Some tests have an expectation of Windows' own (tests.py says which, and why); those that pass with it are counted
apart. For each of them it also builds the same source with this machine's `rustc`, and shows what that prints and
whether ours prints the same: an answer from outside.
With --show, a test that fails also has all that ours printed shown, and Rust is asked about it too.
EXPERIMENTAL: nothing about Windows is verified."""
import difflib, json, os, pathlib, subprocess, sys, tempfile

def run(folder, test, program=None):
    """One run of a test's program in an empty folder; None if it did not end in two minutes."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        stdin = (folder / test["input"]).read_bytes() if "input" in test else b""
        try:
            return subprocess.run([str(program or folder / test["exe"]), *(test["arguments"] or [scratch])], cwd=scratch,
                                  input=stdin, capture_output=True, timeout=120, env=os.environ | test["variables"])
        except subprocess.TimeoutExpired:
            return None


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
    if status == test["status"] and got == want:
        return None
    why = f"status {status:#x}, not {test['status']:#x}" if status != test["status"] else "other output"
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


show = "--show" in sys.argv
words = [word for word in sys.argv[1:] if word != "--show"]
folder = pathlib.Path(words[0]).resolve()
repeat = int(words[1]) if len(words) > 1 else 1
passed, own, failed, unbuilt, unstable, skipped, outside = [], [], [], [], [], [], []
tests = json.loads((folder / "tests.json").read_text())
probes = [test for test in tests if test.get("probe")]
tests = [test for test in tests if not test.get("probe")]
for test in tests:
    name = test["name"]
    if "skipped" in test:
        skipped.append(f"{name}: {test['skipped']}")
        continue
    if "not_built" in test:
        unbuilt.append(f"{name}: {test['not_built']}")
        continue
    runs = [run(folder, test) for _ in range(repeat)]
    if "reference" in test:
        outside.append(ask_rust(folder, test, runs[0]))
    whys = [judge(folder, test, done) for done in runs]
    faults = [why for why in whys if why]
    if show and faults:
        if "reference" not in test and "source" in test:
            outside.append(ask_rust(folder, test | {"reference": test["source"]}, runs[0]))
        if runs[0] is not None:
            lines = runs[0].stdout.decode(errors="replace").splitlines()
            outside.append("\n".join([f"== {name}: all that ours printed, {len(lines)} lines", *lines[:400]]))
    if not faults:
        want = (folder / test["output"]).read_bytes() if "output" in test else b""
        if "windows" in test and ("may_differ" not in test or any(done.stdout != want for done in runs)):
            own.append(f"{name}: {test['windows']}")
        else:
            passed.append(name)
    elif len(faults) < len(whys):
        unstable.append(f"{name}: failed {len(faults)} of {repeat} runs: {faults[0]}")
    else:
        failed.append(f"{name}: {faults[0]}")

for test in probes:
    if "not_built" in test:
        outside.append(f"== {test['name']}: ours is not built: {test['not_built']}")
    else:
        outside.append(ask_rust(folder, test, run(folder, test)))

# The one test that has been seen to answer both ways, many times.
for test in tests:
    if test["name"] == "tests/library/io:descriptors" and "exe" in test:
        faults = [why for why in (judge(folder, test, run(folder, test)) for _ in range(200)) if why]
        outside.append(f"== {test['name']}, 200 runs: {len(faults)} failed" + (f": {faults[0]}" if faults else ""))

report = [f"passed {len(passed)}, passed with Windows' own expectation {len(own)}, failed {len(failed)}, "
          f"not built {len(unbuilt)}, unstable {len(unstable)}, skipped {len(skipped)}; each run {repeat} times (experimental, nothing is verified)",
          "", "failed:", *failed, "", "not built:", *unbuilt, "", "unstable:", *unstable, "", "passed with Windows' own expectation:", *own, "", "skipped:", *skipped]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(report))
print("\nBeside Rust on this machine, and other questions:")
print("\n".join(outside))
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(["```", *report, "```", ""]))
sys.exit(1 if failed or unbuilt or unstable else 0)
