#!/bin/bash
# libmir.sh WORK: the library's interfaces and MIR for ladder-hook.sh, in WORK/iface and WORK/lib.
# COMPILER is a Rattle compiler; MIR_TARGET is what its `mir` step is told (default x86_64-linux, the only
# Linux target that the compiler has: see README.md, "riscv64 Linux").
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
mkdir -p "$1/iface" "$1/lib"
work=$(cd "$1" && pwd)
: "${COMPILER:?set COMPILER to a Rattle compiler}"
target=${MIR_TARGET:-x86_64-linux}

crate() { # NAME [DEPENDENCY...], as tools/rattle-mac/crates.py's LIBRARY has them
  local name=$1 d
  shift
  local args=()
  for d in "$@"; do
    args+=(--interface "$work/iface/$d.interface" --codegen-interface "$work/iface/$d.codegen-interface")
  done
  local common=(--library-crates core,os,access,heap,global,alloc,std --crate-name "$name" --target "$target")
  local root=$repo/library/$name/src/lib.rt
  echo "libmir: $name" >&2
  "$COMPILER" interface "${common[@]}" --output "$work/iface/$name.interface" \
    --codegen-output "$work/iface/$name.rtc" ${args[@]+"${args[@]}"} "$root"
  ln -sf "$name.rtc" "$work/iface/$name.codegen-interface"
  "$COMPILER" mir "${common[@]}" --output "$work/lib/$name.mir" ${args[@]+"${args[@]}"} "$root"
}

crate core
crate os core
crate access core os
crate global core
crate alloc core global
crate heap core access os
crate std core access alloc global heap os
