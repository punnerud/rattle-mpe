#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""enable.py WORK: has the compiler that is built in WORK/tree speak to antt-serve instead of linking antt.

build-native.sh runs it for --antt-process. It changes only the work folder's copy: the client takes the
facade's place, and lib.rt declares the two modules that the client uses. Without the option nothing here is read.
"""

import subprocess
import sys
from pathlib import Path

tree = Path(sys.argv[1]).resolve() / "tree"
wire = tree / "rattle" / "compiler" / "antt-wire"
source = tree / "rattle" / "compiler" / "antt" / "src"

subprocess.run([sys.executable, "-B", str(wire / "generate.py"), "check"], check=True)
subprocess.run([sys.executable, "-B", str(wire / "generate_client.py"), "check"], check=True)

(source / "facade.rt").write_text((source / "client.rt").read_text())
lib = source / "lib.rt"
text = lib.read_text()
if text.count("\nmod facade;\n") != 1:
    raise SystemExit("antt's lib.rt doesn't declare `mod facade;` once")
lib.write_text(text.replace("\nmod facade;\n", "\nmod conn;\nmod facade;\nmod wire;\n"))
