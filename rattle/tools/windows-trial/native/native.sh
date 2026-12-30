#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# native.sh KEPT OUT: on x86-64 Linux, builds the bootstrap compiler, `link_windows` and the command `rattle`
# (tools/driver) as Windows programs, from the stage 1 that build.sh kept in KEPT. OUT gets `rattle-compiler.exe`,
# `rattle-link.exe`, `rattle.exe`, `lib/` (the standard library), `sums.txt` (of every interface and object, as Linux
# writes them for x86_64-windows) and `tree/`, the sources that Windows compiles again. EXPERIMENTAL:
# nothing about Windows is verified, and no proof runs.
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 KEPT OUT" >&2; exit 2; }
kept=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
cd "$(dirname "$0")/../../.."
[ ! -e build ] || { echo "error: rattle/build is there already, and nothing of an earlier build may be used" >&2; exit 2; }
source bootstrap/steps.sh
source tools/windows-trial/compile.sh
say() { echo "$(date -u +%T) $*"; }

mkdir -p build/stage1 build/linker
cp "$kept/stage1/bootstrap" build/stage1/
cp -R "$kept/stage1/generated" build/compiler
chmod +x build/stage1/bootstrap
rattle=$PWD/build/stage1/bootstrap
linker=$PWD/build/linker/link_windows
if [ -f "$kept/linker/link_windows" ] && cmp -s build/compiler/cli/source-hash/src/lib.rt "$kept/linker/source-hash.rt"; then
  cp "$kept/linker/link_windows" "$linker"
  chmod +x "$linker"
else
  say "link_windows, by stage 1"
  compile "$rattle" build/linker compiler/cli/link_windows
  link "$rattle" build/linker link_windows
fi

# The sources alone, at the paths that both systems give the compiler.
mkdir -p "$out/tree"
find -L library compiler build/compiler -type f \( -name '*.rt' -o -name '*.rs' \) -print0 \
  | xargs -0 cp -L --parents -t "$out/tree"
for crate in $({ crates compiler/cli/bootstrap; crates compiler/cli/link_windows; } | awk '!seen[$0]++'); do
  echo "$(name "$crate") $(root "$crate")" $(for dependency in $(dependencies "$crate"); do name "$dependency"; done)
done > "$out/tree/crates.txt"
echo 'fn main() -> u8 { println!("Hello from Rattle"); 0 }' > "$out/tree/hello.rt"
echo "hello hello.rt core os access global alloc heap std" >> "$out/tree/crates.txt"
cp tools/driver/main.rs "$out/tree/rattle.rs"
echo "rattle rattle.rs core os access global alloc heap std" >> "$out/tree/crates.txt"
cp tools/windows-trial/native/native.py "$out/tree/"

say "the crates, for x86_64-windows"
(cd "$out/tree" && python3 -B native.py build "$rattle" "$out/linux")
(cd "$out/tree" && python3 -B native.py sums "$out/linux") > "$out/sums.txt"
(cd "$out/tree" && python3 -B native.py link "$linker" "$out/linux" bootstrap "$out/rattle-compiler.exe")
(cd "$out/tree" && python3 -B native.py link "$linker" "$out/linux" link_windows "$out/rattle-link.exe")
(cd "$out/tree" && python3 -B native.py link "$linker" "$out/linux" rattle "$out/rattle.exe")
mkdir "$out/lib"
for library in core os access global alloc heap std; do
  cp "$out/linux/$library".{interface,rtc,object} "$out/lib/"
done
rm -r "$out/linux"
say "done"
(cd "$out" && sha256sum ./*.exe)
