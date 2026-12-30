#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# linker.sh OUT: in a tree where tools/ci-proofs/build.sh has run, builds `link_windows` into OUT by that build's stage 1,
# from the same generated sources. A compiler's files name the hash of its sources, and each program reads only files
# that name its own, so this is the linker that reads what that build's whole `rattle` writes. EXPERIMENTAL.
set -euo pipefail
[ $# = 1 ] || { echo "usage: $0 OUT" >&2; exit 2; }
mkdir -p "$1"; out=$(realpath "$1")
cd "$(dirname "$0")/../.."
source bootstrap/steps.sh
source tools/windows-trial/compile.sh
mkdir -p build/linker
compile build/stage1/bootstrap build/linker compiler/cli/link_windows
link build/stage1/bootstrap build/linker link_windows
cp build/linker/link_windows "$out/"
