#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Runs the builds of the workload in turns, and prints the medians. usage: times.py RUNS NAME=BINARY..."""
import re
import statistics
import subprocess
import sys

runs = int(sys.argv[1])
builds = [a.split("=", 1) for a in sys.argv[2:]]
seen, digests = {name: [] for name, _ in builds}, {}
for i in range(runs):
    for name, binary in builds[i % len(builds):] + builds[:i % len(builds)]:
        done = subprocess.run(["/usr/bin/time", "-l", "nice", "-n", "20", binary], capture_output=True, text=True, check=True)
        digests[name] = done.stdout
        row = {k: int(v) / 1000 for k, v in re.findall(r"^time (\w+) (\d+)$", done.stderr, re.M)}
        for key, label in (("instructions", "instructions retired"), ("cycles", "cycles elapsed"), ("rss", "maximum resident set size"),
                           ("user", None)):
            found = re.search(rf"(\d+)\s+{label}", done.stderr) if label else re.search(r"([\d.]+) user", done.stderr)
            row[key] = float(found.group(1)) / {"instructions": 1e9, "cycles": 1e9, "rss": 1e6, "user": 1}[key]
        seen[name].append(row)
if len(set(digests.values())) != 1:
    sys.exit("the digests differ")
print("digests: the same from all builds")
keys = ["terms", "subst", "reduce", "levels", "all", "user", "instructions", "cycles", "rss"]
print("median of", runs, "(ms; user s; 1e9; MB)")
print(f"{'build':14}" + "".join(f"{k:>13}" for k in keys))
for name, _ in builds:
    print(f"{name:14}" + "".join(f"{statistics.median(r[k] for r in seen[name]):13.2f}" for k in keys))
print("lowest and highest cycles:", {n: (round(min(r['cycles'] for r in v), 2), round(max(r['cycles'] for r in v), 2)) for n, v in seen.items()})
