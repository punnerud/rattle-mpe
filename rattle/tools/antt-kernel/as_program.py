#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Writes a copy of the store whose tests are ordinary functions, and a program that runs one by name.

`rattle build -O3` has no `--tests`, so this is how the same tests run at -O3. usage: as_program.py OUT
"""
import pathlib
import re
import shutil
import sys

here = pathlib.Path(__file__).resolve().parent
out = pathlib.Path(sys.argv[1])
shutil.rmtree(out, ignore_errors=True)
shutil.copytree(here / "store", out / "store")
for name in ("raw", "life"):
    top = out / "store" / f"{name}.rs"
    text = top.read_text()
    assert "#[cfg(test)]\nmod tests;" in text
    top.write_text(text.replace("#[cfg(test)]\nmod tests;", "pub mod tests;"))
lib = out / "store" / "lib.rs"
text = lib.read_text()
for name in ("raw", "life"):
    assert re.search(rf"^mod {name};", text, re.M)
    text = re.sub(rf"^mod {name};", f"pub mod {name};", text, flags=re.M)
lib.write_text(text)
arms = []
for name in ("raw", "life"):
    path = out / "store" / name / "tests.rs"
    lines, kept, test, panics = path.read_text().split("\n"), [], False, False
    for line in lines:
        if line == "#[test]":
            test, panics = True, False
            continue
        if test and line == "#[should_panic]":
            panics = True
            continue
        if test and line.startswith("#["):
            continue
        if test and line.startswith("fn "):
            test = False
            function = line[3:].split("(")[0]
            arms.append(f'        "{function}" => store::{name}::tests::{function}(),')
            print(f"{function} {'panics' if panics else 'returns'}")
            line = "pub " + line
        kept.append(line)
    path.write_text("\n".join(kept))
(out / "main.rs").write_text(
    "extern crate antt_proved_store as store;\n\nfn main() -> u8 {\n"
    "    match std::env::args().nth(1).unwrap().as_str() {\n" + "\n".join(arms) +
    "\n        _ => return 1,\n    }\n    50\n}\n")
shutil.copy(here / "unwind" / "shim.c", out / "shim.c")
(out / "app.crates").write_text(
    "antt_unwind c:shim.c\nantt_proved_store store/lib.rs std antt_unwind\napp main.rs std antt_proved_store\n")
