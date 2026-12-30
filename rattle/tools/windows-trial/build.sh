#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# build.sh SEED OUT [KEPT]: on x86-64 Linux, builds the trial programs beside this for x86_64-windows from this checkout, and
# puts the .exe files in OUT. EXPERIMENTAL: nothing about Windows is verified.
#
# SEED is an older `rattle` for Linux, as for tools/ci-proofs/build.sh. AnTT writes the generated sources, the seed
# compiles stage 1 (the bootstrap compiler) from this checkout, and stage 1 compiles `link_windows`, the standard
# library and the programs. Nothing is proved.
#
# KEPT is a folder for parts of an earlier run, which the workflow caches under keys of cache-key.sh: KEPT/stage1 (the
# bootstrap compiler and the generated sources) and KEPT/linker (`link_windows`). A part that is there is used as it is,
# and one that is not is built and put there. Nothing that comes from a cache is verified.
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
mkdir -p build/stage1 build/linker build/windows build/cargo/release
rattle=$PWD/build/stage1/bootstrap
linker=$PWD/build/linker/link_windows
if [ -n "$kept" ] && [ -f "$kept/stage1/bootstrap" ]; then
  say "stage 1 and the generated sources, from an earlier run"
  cp "$kept/stage1/bootstrap" "$rattle"
  cp -R "$kept/stage1/generated" build/compiler
  chmod +x "$rattle"
else
  say "AnTT"
  build_antt --config profile.release.lto=false --config profile.release.codegen-units=16
  generate_sources
  say "stage 1, by the seed"
  compile "$seed" build/stage1 compiler/cli/bootstrap
  link "$seed" build/stage1 bootstrap
  if [ -n "$kept" ]; then
    mkdir -p "$kept/stage1"
    cp -R build/compiler "$kept/stage1/generated"
    cp "$rattle" "$kept/stage1/bootstrap"
  fi
fi
if [ -n "$kept" ] && [ -f "$kept/linker/link_windows" ]; then
  say "link_windows, from an earlier run"
  cp "$kept/linker/link_windows" "$linker"
  chmod +x "$linker"
else
  say "link_windows, by stage 1"
  compile "$rattle" build/linker compiler/cli/link_windows
  link "$rattle" build/linker link_windows
  if [ -n "$kept" ]; then
    mkdir -p "$kept/linker"
    cp "$linker" "$kept/linker/link_windows"
  fi
fi

# The programs. Each library has the interfaces of those that it uses, directly or through another.
say "the library for x86_64-windows"
lib=$PWD/build/windows
libraries=core,os,access,global,alloc,heap,std
deps_of() {
  case $1 in
    core) ;;
    os | global) echo core ;;
    access) echo core os ;;
    alloc) echo core global ;;
    heap) echo core os access ;;
    std) echo core os access global alloc heap ;;
    app) echo core os access global alloc heap std ;;
  esac
}
# one CRATE ROOT STEM
one() {
  local dependency options=(--library-crates "$libraries" --crate-name "$1" --target x86_64-windows)
  for dependency in $(deps_of "$1"); do
    options+=(--interface "$lib/$dependency.interface" --codegen-interface "$lib/$dependency.rtc")
  done
  "$rattle" interface "${options[@]}" --output "$lib/$3.interface" --codegen-output "$lib/$3.rtc" "$2"
  "$rattle" object "${options[@]}" --baseline --output "$lib/$3.object" "$2"
}
for crate in core os access global alloc heap std; do
  one "$crate" "$PWD/library/$crate/src/lib.rt" "$crate"
done
# From their own folder, so that no path of this machine gets into a program.
cd tools/windows-trial
for source in *.rs *.rt; do
  program=${source%.*}
  say "$program.exe"
  one app "$source" "$program"
  "$linker" link --unproved --target x86_64-windows --library-crates "$libraries" --crate-name app \
    --output "$out/$program.exe" "$lib"/{access,alloc,core,global,heap,os,std}.object "$lib/$program.object"
done
cd ../..
say "the original's tests of the library"
python3 -B tools/windows-trial/tests.py --rattle "$rattle" --linker "$linker" --lib "$lib" --out "$out/tests"
cp tools/windows-trial/run-tests.py "$out/tests/"
say "done"
(cd "$out" && sha256sum ./*.exe)
