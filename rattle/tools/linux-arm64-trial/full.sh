#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# full.sh SEED OUT: on x86-64 Linux, builds the whole compiler from this checkout with the A64 assembler in it, as
# OUT/rattle: it runs here and writes arm64 code, and has the steps that build.sh's bootstrap compiler lacks, `bodies`
# and `object -O3`, which the tests with Quick and O3 need. EXPERIMENTAL: nothing about arm64 Linux is verified.
#
# It is tools/ci-proofs/build.sh up to stage 2, with the assembler put in between the stages: stage 1, by SEED, writes
# x86-64 code as ever, and compiles the changed sources to stage 2.
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 SEED OUT" >&2; exit 2; }
seed=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "error: this is for x86-64 Linux" >&2; exit 2; }
cd "$(dirname "$0")/../.."
[ ! -e build ] || { echo "error: rattle/build is there already, and nothing of an earlier build may be used" >&2; exit 2; }
source bootstrap/steps.sh

# steps.sh's `compile`, but with at most as many object steps at once as there are processors, as tools/ci-proofs does.
compile() {
  local crate job jobs=() layouts
  for crate in $(crates "$3"); do
    [ ${#jobs[@]} -lt "$(processors)" ] || { wait "${jobs[0]}"; jobs=("${jobs[@]:1}"); }
    source_step "$1" "$2" "$crate" "${4:-object}" &
    jobs+=($!)
    layouts=$2/$(name "$crate")
    source_step "$1" "$2" "$crate" interface --codegen-output "$layouts.rtc"
    require_plain_files "$layouts.rtc"
    mv --no-target-directory "$layouts.rtc" "$layouts.codegen-interface"
  done
  for job in "${jobs[@]}"; do wait "$job"; done
}

say() { echo "$(date -u +%T) $*"; }
mkdir -p build/stage1 build/stage2 build/cargo/release
say "AnTT"
build_antt --config profile.release.lto=false --config profile.release.codegen-units=16
generate_sources
say "stage 1, by the seed"
compile "$seed" build/stage1 compiler/cli/bootstrap
link "$seed" build/stage1 bootstrap
say "the A64 assembler into the sources"
python3 -I -c 'import pathlib, sys; sys.path.insert(0, "tools/arm64-port/M7-proved"); import enable; enable.enable(pathlib.Path.cwd())'
export RATTLE_TARGET=aarch64-macos-proved
generate_sources
say "stage 2, by stage 1"
compile_with_prover build/stage1/bootstrap build/stage2
say "the image"
build_image
link build/stage1/bootstrap build/stage2 rattle --image "$image"
install build/stage2/rattle "$out"
"$out/rattle" --help > /dev/null
say "done"
