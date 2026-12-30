#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""run-tests.py DIR: on Windows, runs the programs that tests.py built into DIR, and counts those that passed, failed
and were skipped. A test passes if the program ends with its status and writes exactly its output to standard output.
EXPERIMENTAL: nothing about Windows is verified."""
import json, os, pathlib, subprocess, sys, tempfile

folder = pathlib.Path(sys.argv[1]).resolve()
passed, failed, skipped = [], [], []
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
    status = done.returncode % 2**32
    want = (folder / test["output"]).read_bytes() if "output" in test else b""
    if status == test["status"] and done.stdout == want:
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

report = [f"passed {len(passed)}, failed {len(failed)}, skipped {len(skipped)} (experimental, nothing is verified)",
          "", "failed:", *failed, "", "skipped:", *skipped]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(report))
if "GITHUB_STEP_SUMMARY" in os.environ:
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write("\n".join(["```", *report, "```", ""]))
sys.exit(1 if failed else 0)
