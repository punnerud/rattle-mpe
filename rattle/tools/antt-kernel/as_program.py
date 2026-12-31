#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""Writes a copy of the crates whose tests are ordinary functions, and a program that runs one by name.

`rattle build -O3` has no `--tests`, so this is how the same tests run at both levels. usage: as_program.py OUT
"""
import pathlib
import re
import shutil
import sys

here = pathlib.Path(__file__).resolve().parent
out = pathlib.Path(sys.argv[1])
shutil.rmtree(out, ignore_errors=True)
for crate in ("store", "wide", "kernel", "driver"):
    shutil.copytree(here / crate, out / crate)


def edit(path, old, new):
    text = (out / path).read_text()
    assert old in text, (path, old)
    (out / path).write_text(text.replace(old, new))


# the test modules, and what only they use, are built as anything else
for name in ("raw", "life"):
    edit(f"store/{name}.rs", "#[cfg(test)]\nmod tests;", "pub mod tests;")
    edit("store/lib.rs", f"mod {name};", f"pub mod {name};")
edit("store/pool.rs", "#[cfg(test)]\n", "")
edit("driver/lib.rs", "#[cfg(test)]\nmod tests;", "pub mod tests;")
edit("driver/share.rs", "#[cfg(test)]\n", "")

arms = []
for crate, file, module in (("store", "store/raw/tests.rs", "raw::tests"), ("store", "store/life/tests.rs", "life::tests"),
                            ("antt_proved", "driver/tests.rs", "tests")):
    path = out / file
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
            arms.append(f'        "{function}" => {crate}::{module}::{function}(),')
            print(f"{function} {'panics' if panics else 'returns'}")
            line = "pub " + line
        kept.append(line)
    path.write_text("\n".join(kept))
(out / "main.rs").write_text(
    "extern crate antt_proved;\nextern crate antt_proved_store as store;\n\nfn main() -> u8 {\n"
    "    match std::env::args().nth(1).unwrap().as_str() {\n" + "\n".join(arms) +
    "\n        _ => return 1,\n    }\n    50\n}\n")
(out / "app.crates").write_text(
    "antt_proved_store store/lib.rs std\n"
    "antt_proved_wide wide/lib.rs std\n"
    "antt_proved_kernel kernel/lib.rs std antt_proved_store antt_proved_wide\n"
    "antt_proved driver/lib.rs std antt_proved_store antt_proved_wide antt_proved_kernel\n"
    "app main.rs std antt_proved_store antt_proved\n")
