#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Written for the trial: builds the store's and the driver's #[test] functions as an ordinary program (as_program.py)
# and runs each in a process of its own, with the released rattle-mpe. A test that finds a lock held does not end,
# so each has a time limit.
# usage: test.sh WORK [--native-o3]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=${1:?usage: test.sh WORK}
mkdir -p "$work"
prefix=${RATTLE_PREFIX:-/opt/homebrew/opt/rattle-macos}
python3 -I "$here/as_program.py" "$work/program" > "$work/tests.list"
nice -n 20 "$prefix/bin/rattle-mac" "$work/program/app.crates" -o "$work/tests" --jobs 2 ${2:+"$2"} > "$work/build.log" 2>&1 ||
  { tail -30 "$work/build.log"; exit 1; }
failed=0
while read -r name ends; do
  status=0
  nice -n 20 perl -e 'alarm 600; exec @ARGV' "$work/tests" "$name" > "$work/out.log" 2>&1 || status=$?
  # A test that returns ends with status 50; a panic is SIGILL (132); the time limit is SIGALRM (142).
  want=50; [ "$ends" != panics ] || want=132
  if [ "$status" = "$want" ]; then echo "ok   $name"; else echo "FAIL $name (status $status)"; head -5 "$work/out.log"; failed=1; fi
done < "$work/tests.list"
exit $failed
