#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Written for the trial: builds the store with its #[test] functions and runs each in a process of its own, as
# bazel's rattle_test does (tests/runner/README.md), with the released rattle-mpe and its library bundle.
# With --native-o3 the tests are built as an ordinary program (as_program.py), since `rattle build -O3` has no --tests.
# usage: test.sh WORK [--native-o3]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=${1:?usage: test.sh WORK}
mkdir -p "$work"
prefix=${RATTLE_PREFIX:-/opt/homebrew/opt/rattle-macos}
rattle=$prefix/bin/rattle
bundle=$prefix/share/rattle/rattle-lib-aarch64-macos
run() { # binary list
  failed=0
  while read -r id name ends; do
    status=0
    nice -n 20 "$1" "$id" > "$work/out.log" 2>&1 || status=$?
    # A test that returns ends with status 50; a panic is SIGILL (132).
    want=50; [ "${ends:-}" != panics ] || want=132
    if [ "$status" = "$want" ]; then echo "ok   $name"; else echo "FAIL $name (status $status)"; head -5 "$work/out.log"; failed=1; fi
  done < "$2"
  return $failed
}
if [ "${2:-}" = --native-o3 ]; then
  python3 -I "$here/as_program.py" "$work/program" | awk '{print $1, $1, $2}' > "$work/tests.list"
  nice -n 20 "$prefix/bin/rattle-mac" "$work/program/app.crates" -o "$work/tests" --jobs 2 --native-o3 > "$work/build.log" 2>&1 ||
    { tail -30 "$work/build.log"; exit 1; }
  run "$work/tests" "$work/tests.list"
  exit
fi
harness=$here/../../bazel/harness/plain.rt
flags=(--library-crates core,os,access,heap,global,alloc,std --target aarch64-macos)
deps=() objs=()
for name in core os access global alloc heap std; do
  deps+=(--interface "$bundle"/crates/"$name"/*/"$name".interface)
  deps+=(--codegen-interface "$bundle"/crates/"$name"/*/"$name".codegen-interface)
  objs+=("$bundle"/crates/"$name"/*/"$name".object)
done
crate=antt_proved_store
root=$here/store/lib.rs
for step in interface codegen-interface object; do
  extra=(); [ $step != object ] || extra=(--baseline)
  nice -n 20 "$rattle" $step "${flags[@]}" --crate-name $crate --tests ${extra[@]+"${extra[@]}"} \
    --output "$work/$crate.$step" "${deps[@]}" "$root"
done
under=("${deps[@]}")
nice -n 20 cc -c -O2 "$here/unwind/shim.c" -o "$work/unwind.o"
deps+=(--interface "$work/$crate.interface" --codegen-interface "$work/$crate.codegen-interface")
nice -n 20 "$rattle" object "${flags[@]}" --crate-name harness --baseline --output "$work/harness.object" "${deps[@]}" "$harness"
nice -n 20 "$rattle" link "${flags[@]}" --crate-name harness --unproved --output "$work/tests" --executable \
  --native-object "$bundle"/mac-*/shim.o --native-object "$bundle"/mac-*/threads.o --native-object "$work/unwind.o" \
  "${objs[@]}" "$work/$crate.object" "$work/harness.object"
nice -n 20 "$rattle" test-list "${flags[@]}" --crate-name $crate --output "$work/tests.list" "${under[@]}" "$root"
run "$work/tests" "$work/tests.list"
