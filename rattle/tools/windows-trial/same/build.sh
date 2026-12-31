#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# build.sh RATTLE OUT: the library and hello, files and threads as objects for x86_64-linux and x86_64-windows at each of
# LEVELS ("quick o3"), into OUT/LEVEL/linux and OUT/LEVEL/windows, and what measure.py finds in them, into OUT/measured.md.
# RATTLE is this checkout's whole compiler; with LEVELS=baseline, its bootstrap compiler will do. With LINKER, the
# `link_windows` of the same build, each program is also linked, with a map, and held against its objects and Linux's by
# check.py, and flips.py changes FLIPS (default 100) copies of each kind. EXPERIMENTAL.
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 RATTLE OUT" >&2; exit 2; }
rattle=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
# as RATTLE and OUT, from where the caller stands, before the `cd`
linker=${LINKER:+$(realpath "$LINKER")}
cd "$here/../../.."
source tools/windows-trial/libraries.sh
hello=$out/hello.rt
printf '#![dialect(Rust)]\n\nfn main() {\n    println!("Hello, world!");\n}\n' > "$hello"
: > "$out/measured.md"
failed=
for level in ${LEVELS:-quick o3}; do
  for target in linux windows; do
    export TARGET=x86_64-$target
    folder=$out/$level/$target
    mkdir -p "$folder"
    say "$level, $TARGET"
    build_libraries "$folder" "$level"
    one "$folder" "$level" app "$hello" hello
    one "$folder" "$level" app "$PWD/tools/windows-trial/files.rt" files
    one "$folder" "$level" app "$PWD/tools/windows-trial/threads.rt" threads
  done
  python3 -B "$here/measure.py" "$out/$level" "$level" hello files threads | tee -a "$out/measured.md"
  [ -n "$linker" ] || continue
  for program in hello files threads; do
    say "$level, $program.exe and the check"
    folder=$out/$level
    exe=$folder/$program.exe
    windows=("$folder"/windows/{access,alloc,core,global,heap,os,std}.object "$folder/windows/$program.object")
    linux=("$folder"/linux/{access,alloc,core,global,heap,os,std}.object "$folder/linux/$program.object")
    RATTLE_LINK_MAP=$folder/$program.map "$linker" link --unproved --target x86_64-windows --library-crates "$libraries" \
      --crate-name app --output "$exe" "${windows[@]}"
    inputs=(--exe "$exe" --map "$folder/$program.map" --windows "${windows[@]}" --linux "${linux[@]}")
    printf '\n#### %s, %s: the check of the .exe\n\n' "$program" "$level" >> "$out/measured.md"
    python3 -B "$here/check.py" "${inputs[@]}" --not-covered "$folder/$program.not-covered" | tee -a "$out/measured.md" \
      || failed="$failed check:$level/$program"
    python3 -B "$here/flips.py" "${inputs[@]}" --count "${FLIPS:-100}" | tee -a "$out/measured.md" \
      || failed="$failed flips:$level/$program"
  done
done
[ -z "$failed" ] || { echo "error: failed:$failed" >&2; exit 1; }
