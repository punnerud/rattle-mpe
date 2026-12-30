#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# cache-key.sh stage1|linker: a sum over the tracked files that the Linux build reads for that part, as build.sh
# builds it. Left out: what only Windows programs read (`.windows.rt` and std/src/os/windows), tests, tools and texts,
# and for stage 1 the Windows linker's own crates, which it is not built from.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/../../.."
out='^(\.github/|rattle/tools/|rattle/tests/)|\.windows\.rt$|/os/windows(\.rt$|/)|\.md$|(^|/)NOTICE$'
case ${1:-} in
  stage1) out="$out|^rattle/compiler/backend/(windows|pe)/|^rattle/compiler/cli/link_windows/" ;;
  linker) ;;
  *) echo "usage: $0 stage1|linker" >&2; exit 2 ;;
esac
{
  git ls-files -s | awk -F '\t' -v out="$out" '$2 !~ out'
  git ls-files -s rattle/tools/windows-trial/{build,compile,linker}.sh
} | sha256sum | cut -c 1-64
