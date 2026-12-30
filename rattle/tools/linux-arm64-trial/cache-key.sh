#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# cache-key.sh compiler|full|linker: a sum over the tracked files that build.sh reads for that part. Left out: tests, tools
# and texts, and for the two compilers the linker's own crates, which they are not built from.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../../.."
out='^(\.github/|rattle/tools/|rattle/tests/)|\.md$|(^|/)NOTICE$'
script=build.sh
case ${1:-} in
  full) script=full.sh; out="$out|^rattle/compiler/backend/linux_arm64/|^rattle/compiler/cli/link_linux_arm64/" ;;
  compiler) out="$out|^rattle/compiler/backend/linux_arm64/|^rattle/compiler/cli/link_linux_arm64/" ;;
  linker) ;;
  *) echo "usage: $0 compiler|full|linker" >&2; exit 2 ;;
esac
{
  git ls-files -s | awk -F '\t' -v out="$out" '$2 !~ out'
  git ls-files -s rattle/tools/linux-arm64-trial/$script rattle/tools/arm64-port/M7-proved/enable.py
} | sha256sum | cut -c 1-64
