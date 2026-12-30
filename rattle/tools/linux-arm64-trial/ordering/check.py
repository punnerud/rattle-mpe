#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""check.py FOLDER [ROUNDS REPEATS]: on arm64 Linux, races FOLDER/litmus-{lse,loops,weak-loops} and judges them.

The method and the program are parasxos/rattle-arm64's (litmus.py). A witness is an outcome that no interleaving of the
two threads explains. The program has tests of the ordered operations, which may show none, and the same shapes with
plain loads and stores (`*_plain`): the broken form, which has to show some, or else this machine couldn't have shown
a fault. `weak-loops` is our loops with LDXR and STXR and no DMB; what it shows is only reported. A test, not a proof.
"""
import os
import subprocess
import sys

sys.dont_write_bytecode = True
# python3 -I leaves the script's folder off the path.
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import litmus

# The plain shapes that reordered on every machine parasxos tried.
MUST = ["message_plain", "stores_plain", "replace_plain", "buffer_plain", "record_plain"]


def race(program, rounds, repeats):
    totals = {name: [0, 0] for name in litmus.NAMES}
    for repeat in range(repeats):
        done = subprocess.run([program, str(rounds), str(repeat * 100 + 1)], capture_output=True, text=True,
                              timeout=1800, check=True)
        for name, result in litmus.judge(done.stdout).items():
            totals[name][0] += result["pairs"]
            totals[name][1] += sum(it["count"] for it in result["witnesses"].values())
    return totals


def main():
    folder = sys.argv[1]
    rounds, repeats = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (5000, 4)
    failures = []
    for form in ("lse", "loops", "weak-loops"):
        print(f"== {form}", flush=True)
        try:
            totals = race(f"{folder}/litmus-{form}", rounds, repeats)
        except (subprocess.SubprocessError, ValueError) as error:
            print(f"the program failed: {error}")
            if form != "weak-loops":
                failures.append(f"{form}: the program failed")
            continue
        for name, (pairs, witnesses) in totals.items():
            print(f"{name:16} {pairs:10} races {witnesses:9} witnesses")
            if form != "weak-loops" and not name.endswith("_plain") and witnesses:
                failures.append(f"{form}: {name} showed {witnesses} witnesses")
        if form != "weak-loops":
            shown = [name for name in MUST if totals[name][1]]
            print(f"broken form: {len(shown)} of {len(MUST)} shapes showed witnesses")
            if len(shown) < 3:
                failures.append(f"{form}: the plain shapes showed too little, so a 0 above says nothing")
        else:
            seen = [name for name, (_, count) in totals.items() if count and not name.endswith("_plain")]
            print("ordered tests that the weakened loops broke:", ", ".join(seen) or "none")
    for failure in failures:
        print("FAILED", failure)
    print("ordering test", "failed" if failures else "passed", "(a test, not a proof)")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
