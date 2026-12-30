#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# levels.sh RATTLE LINKER OUT: the original's tests of the library for x86_64-windows again, as dev builds (the Quick
# generator) and at O3, into OUT/quick and OUT/o3. EXPERIMENTAL: nothing about Windows is verified.
#
# RATTLE is this checkout's whole compiler (tools/ci-proofs/build.sh makes it) and LINKER the `link_windows` of the same
# build (linker.sh). As in a build for Linux, both levels link the standard library's crates built at O3.
# With LEVELS ("quick", "o3") only those are built, and with TESTS_LIST, a file as quick.txt, only the tests it names.
set -euo pipefail
[ $# = 3 ] || { echo "usage: $0 RATTLE LINKER OUT" >&2; exit 2; }
rattle=$(realpath "$1"); linker=$(realpath "$2"); mkdir -p "$3"; out=$(realpath "$3")
cd "$(dirname "$0")/../.."
source tools/windows-trial/libraries.sh
lib=$PWD/build/windows-o3
mkdir -p "$lib"
build_libraries "$lib" o3
# Both levels are built even if the first fails.
failed=
for level in ${LEVELS:-quick o3}; do
  say "the tests, $level"
  python3 -B tools/windows-trial/tests.py --rattle "$rattle" --linker "$linker" --lib "$lib" --level "$level" --out "$out/$level" ${TESTS_LIST:+--list "$TESTS_LIST"} \
    || failed="$failed $level"
  cp tools/windows-trial/run-tests.py "$out/$level/"
done
[ -z "$failed" ] || { echo "error: the tests did not build:$failed" >&2; exit 1; }
say "done"
