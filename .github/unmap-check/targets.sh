#!/bin/bash
# targets.sh COMPILER BASE_LIBRARY FIRST_LIBRARY HEAD_LIBRARY OUT: a hello world that uses the heap, for each target,
# with the library of the base, of the first commit and of all commits. The first commit alone must fail for aarch64-linux and
# Windows. For x86_64-linux the whole change must give the bytes of the base, as `build` does by default and with -O3.
set -u
rattle=$1 base=$2 first=$3 head=$4 out=$5
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$out"
failed=0
bad() { echo "BAD: $*"; failed=1; }
build() {  # LIBRARY OUTPUT OPTION...
  local lib=$1 output=$2; shift 2
  local crates=() deps
  for it in core: os:,core global:,core access:,core,os alloc:,core,global heap:,core,os,access,alloc \
      std:,core,os,access,heap,global,alloc; do
    crates+=("${it%%:*}=$lib/${it%%:*}/src/lib.rt${it#*:}")
  done
  "$rattle" build --unproved "$@" --crate-name app --output "$output" --library-crates core,os,global,access,alloc,heap,std \
    "${crates[@]}" "app=$here/hello.rs,core,std" > "$output.log" 2>&1
}
for target in aarch64-linux x86_64-windows; do
  for name in base first head; do
    lib=${!name}
    if [ "$target" = x86_64-windows ]; then
      bash "$here/windows.sh" "$rattle" "$lib" "$here/hello.rs" "$out/$name-$target" > "$out/$name-$target.log" 2>&1
      status=$? missing=host.windows.rt
    else
      build "$lib" "$out/$name-$target" --target "$target"
      status=$? missing=host.aarch64-linux.rt
    fi
    echo "$target, $name: $status"
    if [ "$name" = first ]; then
      { [ "$status" != 0 ] && grep -q "$missing, which this target needs" "$out/$name-$target.log"; } || bad "$target, $name: not refused for $missing"
    else
      [ "$status" = 0 ] || { bad "$target, $name"; head -20 "$out/$name-$target.log"; }
    fi
  done
done
for level in default -O3 --baseline; do
  for name in base head; do
    options=(--target x86_64-linux)
    [ "$level" = default ] || options+=("$level")
    build "${!name}" "$out/$name$level" "${options[@]}" || bad "x86_64-linux, $name, $level"
    [ "$("$out/$name$level")" = "hello 3" ] || bad "x86_64-linux, $name, $level: output"
  done
  if cmp -s "$out/base$level" "$out/head$level"; then same=identical; else same=different; fi
  echo "x86_64-linux $level: $same"
  # --baseline inlines nothing, so the call of `whole` may show in the bytes there.
  [ "$level" = --baseline ] || [ "$same" = identical ] || bad "x86_64-linux $level differs"
done
exit $failed
