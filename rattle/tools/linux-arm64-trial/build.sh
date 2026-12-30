#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# build.sh SEED OUT [KEPT]: on x86-64 Linux, builds the original's program tests from this checkout for aarch64-linux, and
# puts them in OUT/built, which run.sh runs on arm64 Linux. EXPERIMENTAL: nothing about arm64 Linux is verified.
#
# SEED is an older `rattle` for Linux, as for tools/ci-proofs/build.sh. AnTT writes the generated sources, and the seed
# compiles from this checkout the bootstrap compiler with the A64 assembler, which runs here and writes arm64 code, and
# `link_linux_arm64`. That compiler compiles the standard library and the programs. Nothing is proved.
#
# KEPT is a folder for parts of an earlier run, which the workflow caches under keys of cache-key.sh: KEPT/compiler (the
# bootstrap compiler and the generated sources) and KEPT/linker (`link_linux_arm64`). A part that is there is used as it
# is, and one that is not is built and put there. Nothing that comes from a cache is verified.
set -euo pipefail
[ $# = 2 ] || [ $# = 3 ] || { echo "usage: $0 SEED OUT [KEPT]" >&2; exit 2; }
seed=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
kept=
if [ $# = 3 ]; then mkdir -p "$3"; kept=$(realpath "$3"); fi
[ "$(uname -sm)" = "Linux x86_64" ] || { echo "error: this is for x86-64 Linux" >&2; exit 2; }
cd "$(dirname "$0")/../.."
[ ! -e build ] || { echo "error: rattle/build is there already, and nothing of an earlier build may be used" >&2; exit 2; }
source bootstrap/steps.sh

# steps.sh's `compile`, but with at most as many object steps at once as there are processors, as tools/ci-proofs does.
compile() {
  local crate job jobs=() layouts
  for crate in $(crates "$3"); do
    [ ${#jobs[@]} -lt "$(processors)" ] || { wait "${jobs[0]}"; jobs=("${jobs[@]:1}"); }
    source_step "$1" "$2" "$crate" object &
    jobs+=($!)
    layouts=$2/$(name "$crate")
    source_step "$1" "$2" "$crate" interface --codegen-output "$layouts.rtc"
    require_plain_files "$layouts.rtc"
    mv --no-target-directory "$layouts.rtc" "$layouts.codegen-interface"
  done
  for job in "${jobs[@]}"; do wait "$job"; done
}

say() { echo "$(date -u +%T) $*"; }
# The assembler that both programs are made of is the proved A64 one (bootstrap/steps.sh), which goes over this
# checkout's files, as for the Mac's build. It is proved for its words only; nothing about arm64 Linux is.
export RATTLE_TARGET=aarch64-macos-proved
python3 -I -c 'import pathlib, sys; sys.path.insert(0, "tools/arm64-port/M7-proved"); import enable; enable.enable(pathlib.Path.cwd())'
mkdir -p build/cross build/linker build/cargo/release
rattle=$PWD/build/cross/bootstrap
linker=$PWD/build/linker/link_linux_arm64
if [ -n "$kept" ] && [ -f "$kept/compiler/bootstrap" ]; then
  say "the compiler and the generated sources, from an earlier run"
  cp "$kept/compiler/bootstrap" "$rattle"
  cp -R "$kept/compiler/generated" build/compiler
  chmod +x "$rattle"
else
  say "AnTT"
  build_antt --config profile.release.lto=false --config profile.release.codegen-units=16
  generate_sources
  say "the compiler that writes arm64 code, by the seed"
  compile "$seed" build/cross compiler/cli/bootstrap
  link "$seed" build/cross bootstrap
  if [ -n "$kept" ]; then
    mkdir -p "$kept/compiler"
    cp -R build/compiler "$kept/compiler/generated"
    cp "$rattle" "$kept/compiler/bootstrap"
  fi
fi
if [ -n "$kept" ] && [ -f "$kept/linker/link_linux_arm64" ]; then
  say "link_linux_arm64, from an earlier run"
  cp "$kept/linker/link_linux_arm64" "$linker"
  chmod +x "$linker"
else
  say "link_linux_arm64, by the seed"
  compile "$seed" build/linker compiler/cli/link_linux_arm64
  link "$seed" build/linker link_linux_arm64
  if [ -n "$kept" ]; then
    mkdir -p "$kept/linker"
    cp "$linker" "$kept/linker/link_linux_arm64"
  fi
fi

say "the programs"
RATTLE=$rattle LINK=$linker python3 -I tools/linux-arm64-trial/tests.py "$out/work"
say "the files for pages of 4, 16 and 64 KiB"
python3 -I tools/linux-arm64-trial/check_pages.py "$out/work/built" | tail -5
cp tools/linux-arm64-trial/run.sh tools/linux-arm64-trial/boot.sh "$out/work/"
tar -czf "$out/built.tar.gz" -C "$out/work" built run.sh boot.sh

# The two programs that write arm64 code, for the job that builds the tests with Quick and O3.
tar -czf "$out/cross.tar.gz" -C "$PWD/build" cross/bootstrap linker/link_linux_arm64

say "the test of the atomics' order"
RATTLE=$rattle LINK=$linker python3 -I tools/linux-arm64-trial/ordering/build.py "$out/work" "$out/work/ordering"
tar -czf "$out/ordering.tar.gz" -C "$out/work" ordering

say "the compiler itself as a program for aarch64-linux"
# The crates that name their targets get aarch64-macos too, so that they can be compiled for arm64 (native.py).
for top in compiler/cli/bootstrap compiler/cli/link_linux_arm64; do bash tools/arm64-port/M4.2/gen-crates.sh "$PWD" "$top"; done |
  awk '!seen[$1]++' | while read -r line; do set -- $line; [ ! -f "${2:-}" ] || echo "$line"; done > "$out/sources.crates"
python3 -I tools/arm64-port/M4.2/add-a64-targets.py "$PWD" "$out/sources.crates" "$out/targets.txt"
RATTLE=$rattle LINK=$linker python3 -I tools/linux-arm64-trial/native.py "$PWD" "$out/native"
tar -czf "$out/native.tar.gz" -C "$out/native" rattle-compiler rattle-link lib objects.sum
# What the arm64 machine needs to compile all of it again.
# -h: some sources are links into third_party.
tar -chzf "$out/tree.tar.gz" BUILD.bazel compiler library bootstrap build/compiler tools/arm64-port/M4.2 tools/arm64-port/M7-proved tools/linux-arm64-trial
version=experimental-$(git rev-parse --short HEAD)
tools/linux-arm64-trial/package.sh "$out/native" "$version" "$out/install"
cp tools/linux-arm64-trial/test-install.sh "$out/install/"
say "done"
