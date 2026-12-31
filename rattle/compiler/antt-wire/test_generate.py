#!/usr/bin/env python3
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
"""functions.txt says what facade.rt declares, and the generated files are made from it."""

import subprocess
import sys
import unittest
from pathlib import Path

import generate


class Wire(unittest.TestCase):
    def setUp(self):
        self.facade = generate.FACADE.read_text()
        self.list = generate.LIST.read_text()

    def body(self, text):
        return [line for line in text.splitlines() if line and not line.startswith("#")]

    def test_list_is_the_facade(self):
        self.assertEqual(self.body(self.list), self.body(generate.listed(*generate.read_facade(self.facade))))

    def test_generated_files_are_current(self):
        subprocess.run([sys.executable, str(Path(generate.__file__)), "check"], check=True)

    def test_the_client_is_current(self):
        client = Path(generate.__file__).with_name("generate_client.py")
        subprocess.run([sys.executable, "-B", str(client), "check"], check=True)

    # The comparison has to fail when the two differ.
    def differs(self, old, new):
        changed = self.facade.replace(old, new, 1)
        self.assertNotEqual(changed, self.facade, old)
        try:
            read = generate.listed(*generate.read_facade(changed))
        except SystemExit:
            return
        self.assertNotEqual(self.body(self.list), self.body(read))

    def test_a_missing_function_is_seen(self):
        start = self.facade.index('    #[rust_name = "Path::push"]')
        end = self.facade.index("    pub type Term;")
        self.differs(self.facade[start:end], "")

    def test_a_changed_argument_is_seen(self):
        self.differs("push_name(path: &mut Path, name: &str)", "push_name(path: &mut Path, name: &[u8])")

    def test_swapped_arguments_are_seen(self):
        self.differs("from: Path, to: Path", "to: Path, from: Path")

    def test_a_changed_rust_name_is_seen(self):
        self.differs('"Packer::lambda"', '"Packer::pi"')

    def test_a_changed_result_is_seen(self):
        self.differs("-> u64", "-> u32")

    def test_a_new_function_is_seen(self):
        self.differs("    pub type Term;", "    pub safe fn more()\n        total_if { ⊤ };\n\n    pub type Term;")


if __name__ == "__main__":
    unittest.main()
