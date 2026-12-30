#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run-tests.py DIR: on Windows, runs the programs that tests.py built into DIR, and counts those that passed, failed
and were skipped. A test passes if the program ends with its status and writes exactly its output to standard output.
Some tests have an expectation of Windows' own (tests.py says which, and why); those that pass with it are counted
apart. For each of them it also builds the same source with this machine's `rustc`, and shows what that prints and
whether ours prints the same: an answer from outside.
EXPERIMENTAL: nothing about Windows is verified."""
import json, os, pathlib, subprocess, sys, tempfile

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
    if status == test["status"] and done.stdout == want:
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
            return text + "-- ours\n" + ours.stdout.decode(errors="replace") if "probe" in test else text
        done = run(folder, test, program)
    if done is None or ours is None:
        return f"== {name}: Rust's program or ours did not end"
    theirs = done.stdout.decode(errors="replace").splitlines()
    mine = ours.stdout.decode(errors="replace").splitlines()
    differ = [i for i in range(max(len(theirs), len(mine)))
              if i >= len(theirs) or i >= len(mine) or theirs[i] != mine[i]]
    status = (done.returncode % 2**32, ours.returncode % 2**32)
    text = f"== {name}: status of Rust {status[0]:#x}, of ours {status[1]:#x}; {len(theirs)} and {len(mine)} lines, "
    text += f"{len(differ)} differ\n"
    for i in differ[:6]:
        text += f"line {i + 1}\n  Rust {theirs[i:i + 1]}\n  ours {mine[i:i + 1]}\n"
    return text


folder = pathlib.Path(sys.argv[1]).resolve()
repeat = int(sys.argv[2]) if len(sys.argv) > 2 else 1
passed, own, failed, unstable, skipped, outside = [], [], [], [], [], []
tests = json.loads((folder / "tests.json").read_text())
probes = [test for test in tests if test.get("probe")]
tests = [test for test in tests if not test.get("probe")]
for test in tests:
    name = test["name"]
    if "skipped" in test:
        skipped.append(f"{name}: {test['skipped']}")
        continue
    if "not_built" in test:
        failed.append(f"{name}: not built: {test['not_built']}")
        continue
    runs = [run(folder, test) for _ in range(repeat)]
    if "reference" in test:
        outside.append(ask_rust(folder, test, runs[0]))
    whys = [judge(folder, test, done) for done in runs]
    faults = [why for why in whys if why]
    if not faults:
        if "windows" in test:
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
          f"unstable {len(unstable)}, skipped {len(skipped)}; each run {repeat} times (experimental, nothing is verified)",
          "", "failed:", *failed, "", "unstable:", *unstable, "", "passed with Windows' own expectation:", *own, "", "skipped:", *skipped]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(report))
print("\nBeside Rust on this machine, and other questions:")
print("\n".join(outside))
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(["```", *report, "```", ""]))
sys.exit(1 if failed or unstable else 0)
