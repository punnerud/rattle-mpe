#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# linked-folder.sh WORK: a crate with a linked folder in its source folder. A change of a file behind the link has to
# build the crate again, and nothing else may; a link to a folder above its own ends. STORE, RATTLE_BIN and JOBS go to
# build.sh.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$here/../../tools/rattle-mac/build.sh
[ $# = 1 ] || { echo "usage: linked-folder.sh WORK" >&2; exit 2; }
mkdir -p "$1" && work=$(cd "$1" && pwd)
rm -rf "$work/app" "$work/elsewhere" "$work/linked-store"
mkdir -p "$work/app/src" "$work/elsewhere"
ln -s "$work/elsewhere" "$work/app/src/parts"
printf 'mod parts { pub mod num; }\nfn main() -> u8 { parts::num::value() }\n' > "$work/app/src/main.rt"
printf 'app src/main.rt std\n' > "$work/app/app.crates"
# answers VALUE STEPS: the file behind the link says VALUE; the program answers it, after STEPS build steps.
answers() {
  local got=0 log=$work/build.log
  printf 'pub fn value() -> u8 { %s }\n' "$1" > "$work/elsewhere/num.rt"
  "$build" "$work/app/app.crates" -o "$work/app/out" --jobs "${JOBS:-2}" --store "${STORE:-$work/linked-store}" > "$log" 2>&1 ||
    { cat "$log" >&2; exit 1; }
  "$work/app/out" || got=$?
  [ $got = "$1" ] || { echo "linked-folder: FAIL: the program answered $got, not $1 ($log)" >&2; exit 1; }
  [ -z "$2" ] || grep -q "ran $2 steps" "$log" || { echo "linked-folder: FAIL: not $2 steps ($log)" >&2; exit 1; }
}
answers 41 ''
answers 42 3
answers 42 0
ln -s .. "$work/elsewhere/loop"
answers 42 ''
echo "linked-folder: PASS"
