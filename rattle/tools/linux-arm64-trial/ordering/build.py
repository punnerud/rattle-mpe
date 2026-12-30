#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# build.py WORK OUT: after tests.py, builds litmus.py's program for aarch64-linux from the libraries in WORK, once for
# each way to do the locked instructions, and puts them with check.py in OUT. $RATTLE and $LINK as for tests.py.
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import tests

work, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
os.makedirs(out, exist_ok=True)
subprocess.run([sys.executable, f"{HERE}/litmus.py", out], check=True)
builder = tests.Builder(work)
os.environ["REUSE"] = "1"
below = builder.below("tools/linux-arm64-trial/ordering", ["//library/std"])
builder.crate("litmus!", "litmus", f"{out}/litmus.rt", below)
objects = [f"{builder.made[d][0]}/it.object" for d in [*below, "litmus!"]]
for form, words in (("lse", []), ("loops", ["--test-atomics=loops"]), ("weak-loops", ["--test-atomics=weak-loops"])):
    builder.run([builder.link, *words, "link", "--unproved", "--target", "aarch64-linux", "--library-crates",
                 tests.LIBRARY, "--crate-name", "litmus", "--output", f"{out}/litmus-{form}", *objects], work)
for name in ("check.py", "litmus.py"):
    shutil.copy(f"{HERE}/{name}", out)
