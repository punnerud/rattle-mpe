#!/bin/bash
# windows.sh COMPILER LIBRARY SOURCE OUT: compiles a program that uses the heap, and the crates below it, for
# x86_64-windows. A rattle on Linux can't link a Windows program by `build`, so this makes each crate's object.
set -eu
rattle=$1 lib=$2 source=$3 out=$4
mkdir -p "$out"
names=core,os,global,access,alloc,heap,std
interfaces=() codegen=()
for name in core os global access alloc heap std app; do
  root=$lib/$name/src/lib.rt
  [ "$name" = app ] && root=$source
  common=(--crate-name "$name" --library-crates "$names" --target x86_64-windows)
  "$rattle" interface "${common[@]}" ${interfaces[@]+"${interfaces[@]}"} ${codegen[@]+"${codegen[@]}"} --output "$out/$name.rti" "$root"
  "$rattle" codegen-interface "${common[@]}" ${interfaces[@]+"${interfaces[@]}"} ${codegen[@]+"${codegen[@]}"} --output "$out/$name.rtc" "$root"
  "$rattle" object --baseline "${common[@]}" ${interfaces[@]+"${interfaces[@]}"} ${codegen[@]+"${codegen[@]}"} --output "$out/$name.rto" "$root"
  interfaces+=(--interface "$out/$name.rti")
  codegen+=(--codegen-interface "$out/$name.rtc")
done
