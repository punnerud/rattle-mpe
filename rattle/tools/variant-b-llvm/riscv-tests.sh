#!/bin/bash
# riscv-tests.sh WORK: the study's programs for riscv64 Linux (experimental, not verified). Each program of
# tests/expected.tsv is lowered, compiled and linked, run under qemu-riscv64, and its exit status and
# standard output are compared with the table's. COMPILER is a Rattle compiler; WORK keeps the library's MIR.
# Without a cross gcc and qemu (on a Mac) the programs are only compiled to objects, and the rows say so.
# Exits 1 if any program fails to compile or, where it can run, answers otherwise.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
mkdir -p "$1" || exit 2
work=$(cd "$1" && pwd)
: "${COMPILER:?set COMPILER to a Rattle compiler}"
export COMPILER
[ -f "$work/lib/std.mir" ] || "$here/libmir.sh" "$work" || exit 2
qemu=$(command -v "${QEMU:-qemu-riscv64}" || true)
cross=$(command -v "${CROSS_CC:-riscv64-linux-gnu-gcc}" || true)
failed=0
printf 'program\tresult\n' > "$work/results.tsv"
row() { printf '%s\t%s\n' "$1" "$2" | tee -a "$work/results.tsv"; }

while IFS=$'\t' read -r name status stdout; do
  d=$work/tests/$name
  mkdir -p "$d/run"
  rm -rf "$d/run"/* "$d/vb/prog"
  {
    echo "core $repo/library/core/src/lib.rt"
    echo "os $repo/library/os/src/lib.rt core"
    echo "access $repo/library/access/src/lib.rt core os"
    echo "global $repo/library/global/src/lib.rt core"
    echo "alloc $repo/library/alloc/src/lib.rt core global"
    echo "heap $repo/library/heap/src/lib.rt core access os"
    echo "std $repo/library/std/src/lib.rt core access alloc global heap os"
    echo "$name $here/tests/$name.rt core std"
  } > "$d/crates"
  extra=
  # The C side of a test goes to the link.
  [ -f "$here/tests/$name.c" ] && extra=$here/tests/$name.c
  if ! WORK=$work MIR_TARGET=x86_64-linux BUILD_TARGET=linux-riscv64 LADDER_DIR=$d MIR2LL_FLAGS=--strict \
       LINK_OBJECTS=$extra "$here/ladder-hook.sh" "$d/crates" "$d/program" > "$d/build.log" 2>&1; then
    row "$name" "BUILD-FAIL $(tail -n 3 "$d/build.log" | tr '\n\t' '  ')"
    failed=1
    continue
  fi
  if [ -z "$cross" ] || [ -z "$qemu" ]; then
    row "$name" "compiled, not run"
    continue
  fi
  (cd "$d/run" && exec timeout 60 "$qemu" "$d/program" < /dev/null > ../stdout 2> ../stderr)
  got=$?
  printed=$(cat "$d/stdout")
  if [ "$got" = "$status" ] && [ "$printed" = "$stdout" ]; then
    row "$name" PASS
  else
    row "$name" "FAIL status $got (wanted $status), stdout '$printed', stderr: $(tail -n 3 "$d/stderr" | tr '\n\t' '  ')"
    failed=1
  fi
done < <(tail -n +2 "$here/tests/expected.tsv")
exit $failed
