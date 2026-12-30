#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run-tests.py DIR: on Windows, runs the programs that tests.py built into DIR, and counts those that passed, failed
and were skipped. A test passes if the program ends with its status and writes exactly its output to standard output.
Some tests have an expectation of Windows' own (tests.py says which, and why); those that pass with it are counted
apart. For each of them it also builds the same source with this machine's `rustc`, and shows what that prints and
whether ours prints the same: an answer from outside.
EXPERIMENTAL: nothing about Windows is verified."""
import json, os, pathlib, subprocess, sys, tempfile

folder = pathlib.Path(sys.argv[1]).resolve()


def ask_rust(folder, test, ours):
    """Builds the test's source with `rustc`, runs it as ours was run, and says what it did and whether ours agrees."""
    name = test["name"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        program = pathlib.Path(scratch) / "reference.exe"
        built = subprocess.run(["rustc", "--edition", "2024", "--crate-name", "reference", "-o", str(program),
                                str(folder / test["reference"])], cwd=scratch, capture_output=True, timeout=300)
        if built.returncode:
            return f"== {name}: rustc does not build it\n{built.stderr.decode(errors='replace')[-1500:]}"
        stdin = (folder / test["input"]).read_bytes() if "input" in test else b""
        try:
            done = subprocess.run([str(program), *(test["arguments"] or [scratch])], cwd=scratch, input=stdin,
                                  capture_output=True, timeout=120, env=os.environ | test["variables"])
        except subprocess.TimeoutExpired:
            return f"== {name}: Rust's program did not end"
    same = done.stdout == ours.stdout and done.returncode % 2**32 == ours.returncode % 2**32
    text = f"== {name}: status {done.returncode % 2**32:#x}; ours is {'the same' if same else 'different'}\n"
    text += "-- Rust\n" + done.stdout.decode(errors="replace")
    if not same:
        text += f"-- ours, status {ours.returncode % 2**32:#x}\n" + ours.stdout.decode(errors="replace")
    return text


passed, own, failed, skipped, outside = [], [], [], [], []
for test in json.loads((folder / "tests.json").read_text()):
    name = test["name"]
    if "skipped" in test:
        skipped.append(f"{name}: {test['skipped']}")
        continue
    if "not_built" in test:
        failed.append(f"{name}: not built: {test['not_built']}")
        continue
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        stdin = open(folder / test["input"], "rb") if "input" in test else subprocess.DEVNULL
        try:
            done = subprocess.run([str(folder / test["exe"]), *(test["arguments"] or [scratch])], cwd=scratch,
                                  stdin=stdin, capture_output=True, timeout=120, env=os.environ | test["variables"])
        except subprocess.TimeoutExpired:
            failed.append(f"{name}: not ended after two minutes")
            continue
        finally:
            if "input" in test:
                stdin.close()
    if "reference" in test:
        outside.append(ask_rust(folder, test, done))
    status = done.returncode % 2**32
    want = (folder / test["output"]).read_bytes() if "output" in test else b""
    if status == test["status"] and done.stdout == want:
        if "windows" in test:
            own.append(f"{name}: {test['windows']}")
        else:
            passed.append(name)
        continue
    why = f"status {status:#x}, not {test['status']:#x}" if status != test["status"] else "other output"
    if done.stdout != want:
        got, expected = done.stdout.split(b"\n"), want.split(b"\n")
        line = next((i for i, (a, b) in enumerate(zip(got, expected)) if a != b), min(len(got), len(expected)))
        why += f"; output differs at line {line + 1}: got {got[line:line + 1]}, expected {expected[line:line + 1]}"
    errors = done.stderr.decode(errors="replace").strip().splitlines()
    if errors:
        why += f"; standard error: {errors[-1][:200]}"
    failed.append(f"{name}: {why}")

report = [f"passed {len(passed)}, passed with Windows' own expectation {len(own)}, failed {len(failed)}, "
          f"skipped {len(skipped)} (experimental, nothing is verified)",
          "", "failed:", *failed, "", "passed with Windows' own expectation:", *own, "", "skipped:", *skipped]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(report))
print("\nWhat Rust on this machine prints for the tests with an expectation of Windows' own:")
print("\n".join(outside))
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(["```", *report, "```", ""]))
sys.exit(1 if failed else 0)
