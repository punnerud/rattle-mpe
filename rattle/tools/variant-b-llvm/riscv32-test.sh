#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# riscv32-test.sh WORK: tests/riscv32/sum/src/main.rt, a checksum with `core` only, as rv32imc code with the ilp32 ABI,
# linked with tests/riscv32/main.c and nothing else, and run under qemu-riscv32 where there is one.
# Experimental, not verified. WORK is what libmir.sh filled for x86_64-linux (the default); COMPILER is that
# compiler; LLVM is clang's folder. Prints the size of the code in bytes.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(cd "$1" && pwd)
: "${COMPILER:?set COMPILER to a Rattle compiler}"
LLVM=${LLVM:-/usr/lib/llvm-20/bin}
out=$work/riscv32
mkdir -p "$out"
"$COMPILER" mir --library-crates core,os,access,heap,global,alloc,std --crate-name sum --target x86_64-linux \
  --interface "$work/iface/core.interface" --codegen-interface "$work/iface/core.codegen-interface" \
  --output "$out/sum.mir" "$here/tests/riscv32/sum/src/main.rt"
read -r triple _ _ flags <<< "$(python3 "$here/targets.py" bare-riscv32)"
read -r -a target_flags <<< "$flags"
MIRDEC_CACHE=${MIRDEC_CACHE:-$work/cache} python3 "$here/mir2ll.py" --target "$triple" --strict \
  -o "$out/sum.ll" "$work/lib/core.mir" "$out/sum.mir"
cflags=(-target "$triple" "${target_flags[@]}" -O2 -ffunction-sections -fno-strict-aliasing)
"$LLVM/clang" "${cflags[@]}" -c "$out/sum.ll" -o "$out/sum.o" -Wno-override-module
"$LLVM/clang" "${cflags[@]}" -fno-builtin -c "$here/tests/riscv32/main.c" -o "$out/main.o"
echo "riscv32: bytes of code (hexadecimal) in sum.o:"
"$LLVM/llvm-nm" --print-size --size-sort "$out/sum.o"
"$LLVM/llvm-size" -A "$out/sum.o" | grep '\.text'
if ! command -v "$LLVM/ld.lld" > /dev/null; then
  echo "riscv32: no $LLVM/ld.lld: the objects are made, nothing is linked or run" >&2
  exit 0
fi
"$LLVM/ld.lld" -static --gc-sections -e _start "$out/main.o" "$out/sum.o" -o "$out/sum"
echo "riscv32: sections of the linked program:"
"$LLVM/llvm-size" -A "$out/sum"
if ! command -v qemu-riscv32 > /dev/null; then
  echo "riscv32: no qemu-riscv32 here: linked, not run" >&2
  exit 0
fi
status=0
qemu-riscv32 "$out/sum" || status=$?
echo "riscv32: exit $status (wanted 42)"
[ "$status" = 42 ]
