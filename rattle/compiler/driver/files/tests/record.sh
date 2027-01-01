#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# What a step keeps of each file that it read is the bytes, and it compares those. A digest worked out byte by byte,
# over every input and twice, once cost each build 7 ms and one with -O3 28 ms. No time is measured here, so this
# looks at the source. That an edit is still noticed is `//tests/prover:edited_test`.
source=$1
[ -r "$source" ] || { echo "no $source"; exit 1; }
grep -qF 'static READ: Mutex<Option<BTreeMap<String, Result<Option<Vec<u8>>, ()>>>>' "$source" || {
  echo "$source no longer keeps the bytes of what it read; measure a build before you change this test"
  exit 1
}
if grep -nE 'wrapping_|rotate_(left|right)|[Hh]ash|for [a-z_]+ in bytes|bytes\.iter\(\)' "$source"; then
  echo "$source works through the bytes of each input one by one, which every build pays for twice"
  exit 1
fi
