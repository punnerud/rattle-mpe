#!/bin/bash
# build.sh OUT TARGET OPT CRATE.mir...: lowers the program's MIR (the last file is the program's crate)
# to LLVM IR with mir2ll.py, and compiles and links it with the runtime in rt/.
#   TARGET: one of targets.py's: macos-arm64 (native, linked here), linux-riscv64 (experimental, not verified;
#           linked where a cross gcc is), linux-x86_64 or windows-x86_64 (objects only: link there)
#   OPT:    O0, O1, O2 or O3, given to clang
# Writes OUT.ll, OUT.sys.c, OUT.report.json, OUT.o, and OUT (the executable, macOS only).
# MIR2LL_FLAGS adds flags to mir2ll.py (such as --proved). Pass --verdict
# and the program's verified MIR in place of the per-crate MIR files.
# LINK_OBJECTS adds objects or C files to the macOS or riscv64 link (paths without spaces).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$1 target=$2 opt=$3; shift 3
if [ -z "${LLVM:-}" ]; then
  if [ -x /opt/homebrew/opt/llvm/bin/clang ]; then LLVM=/opt/homebrew/opt/llvm/bin
  else LLVM=$(dirname "$(command -v clang)"); fi
fi
# The target's triple, runtime file, processor and clang flags: targets.py.
row=$(python3 "$here/targets.py" "$target") || exit 2
read -r triple sys cpu flags <<< "$row"
cpu_args=()
[ "$cpu" = - ] || cpu_args=(--cpu "$cpu")
python3 "$here/mir2ll.py" --target "$triple" ${cpu_args[@]+"${cpu_args[@]}"} -o "$out.ll" --sys-c "$out.sys.c" --report "$out.report.json" ${MIR2LL_FLAGS:-} "$@"
read -r -a target_flags <<< "$flags"
cflags=(-target "$triple" -"$opt" -fno-strict-aliasing ${target_flags[@]+"${target_flags[@]}"})
"$LLVM/clang" "${cflags[@]}" -c "$out.ll" -o "$out.o" -Wno-override-module
if [ "$target" = macos-arm64 ]; then
  # The runtime's objects don't depend on the program: made once per change of their sources, in
  # RT_CACHE (default the work folder's cache/rt-macos-arm64), keyed by the sources' hash.
  rt=$here/rt
  shim=$here/../../compiler/backend/runtime/darwin/shim.c
  key=$(cat "$rt/rt.c" "$rt/$sys" "$shim" | shasum -a 256 | cut -c1-16)
  cache=${RT_CACHE:-$(dirname "$out")/cache/rt-macos-arm64}/$key
  if [ ! -f "$cache/shim.o" ]; then
    tmp=$cache.tmp.$$; mkdir -p "$tmp"
    clang -arch arm64 -mmacosx-version-min=13.0 -O2 -c "$rt/rt.c" -o "$tmp/rt.o"
    clang -arch arm64 -mmacosx-version-min=13.0 -O2 -c "$rt/$sys" -o "$tmp/sys.o"
    clang -arch arm64 -mmacosx-version-min=13.0 -O2 -w -c "$shim" -o "$tmp/shim.o"
    mkdir -p "$(dirname "$cache")"; mv "$tmp" "$cache" 2>/dev/null || rm -rf "$tmp"
  fi
  clang -arch arm64 -mmacosx-version-min=13.0 -O2 -c "$out.sys.c" -o "$out.wrap.o"
  large=$(CC=clang "$here/../rattle-mac/large-link.sh" "$out.o" ${LINK_OBJECTS:-})
  clang -arch arm64 -mmacosx-version-min=13.0 ${large:+"$large"} "$out.o" "$cache/rt.o" "$cache/sys.o" "$out.wrap.o" "$cache/shim.o" \
    ${LINK_OBJECTS:-} -o "$out"
fi
if [ "$target" = linux-riscv64 ]; then
  # Linked with a cross gcc (CROSS_CC, default riscv64-linux-gnu-gcc), statically, so that qemu-riscv64
  # needs nothing beside the file. Where there is none, only the objects that need no C library are made.
  cross=${CROSS_CC:-riscv64-linux-gnu-gcc}
  rt=$here/rt
  if command -v "$cross" > /dev/null; then
    "$cross" -O2 -static -pthread "$out.o" "$rt/rt.c" "$rt/$sys" "$out.sys.c" ${LINK_OBJECTS:-} -o "$out"
  else
    "$LLVM/clang" "${cflags[@]}" -ffreestanding -c "$rt/$sys" -o "$out.rt-sys.o"
    "$LLVM/clang" "${cflags[@]}" -ffreestanding -c "$out.sys.c" -o "$out.wrap.o"
    echo "build.sh: no $cross here: $out.o and the system call objects are made, nothing is linked" >&2
  fi
fi
