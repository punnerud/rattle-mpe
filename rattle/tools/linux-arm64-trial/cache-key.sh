#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# cache-key.sh compiler|linker: a sum over the tracked files that build.sh reads for that part. Left out: tests, tools
# and texts, and for the compiler the linker's own crates, which it is not built from.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../../.."
out='^(\.github/|rattle/tools/|rattle/tests/)|\.md$|(^|/)NOTICE$'
case ${1:-} in
  compiler) out="$out|^rattle/compiler/backend/linux_arm64/|^rattle/compiler/cli/link_linux_arm64/" ;;
  linker) ;;
  *) echo "usage: $0 compiler|linker" >&2; exit 2 ;;
esac
{
  git ls-files -s | awk -F '\t' -v out="$out" '$2 !~ out'
  git ls-files -s rattle/tools/linux-arm64-trial/build.sh rattle/tools/arm64-port/M7-proved/enable.py
} | sha256sum | cut -c 1-64
