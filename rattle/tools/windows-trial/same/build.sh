#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# build.sh RATTLE OUT: the library and hello, files and threads as objects for x86_64-linux and x86_64-windows at each of
# LEVELS ("quick o3"), into OUT/LEVEL/linux and OUT/LEVEL/windows, and what measure.py finds in them, into OUT/measured.md.
# RATTLE is this checkout's whole compiler; with LEVELS=baseline, its bootstrap compiler will do. EXPERIMENTAL.
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 RATTLE OUT" >&2; exit 2; }
rattle=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../../.."
source tools/windows-trial/libraries.sh
hello=$out/hello.rt
printf '#![dialect(Rust)]\n\nfn main() {\n    println!("Hello, world!");\n}\n' > "$hello"
: > "$out/measured.md"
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
done
