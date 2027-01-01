#!/bin/bash
# compare.sh COMPILERS SOURCES LIBRARY WORK
#
# COMPILERS has a folder for each tree (base, base-again and one for each fix) with its `rattle` and `link_windows`.
# SOURCES has the programs. WORK must not have been used before. Every tree builds in the folder WORK/now, which is
# then moved to WORK/tree-NAME, so that no path differs between two trees and nothing has to be removed.
#
# Fails unless:
#   - every program that must build does, and every one that must be refused is, for `msync`,
#   - base and base-again give the same bytes for everything (the control for nondeterminism),
#   - each fix gives the bytes of the base for x86_64-linux, aarch64-linux and x86_64-windows,
#   - each fix gives other bytes than the base for arm64-macos for its own test program (its compiler has the fix).
set -euo pipefail
compilers=$(realpath "$1") sources=$(realpath "$2") library=$(realpath "$3")
mkdir -p "$4"
work=$(realpath "$4")

trees="base base-again getrandom nanosleep remap"
programs="hello heap random_fill null_sleep remap_parts"
names=core,os,global,access,alloc,heap,std
failed=0
bad() { echo "BAD: $*"; failed=1; }

declare -A uses=([core]='' [os]=,core [global]=,core [access]=,core,os [alloc]=,core,global
  [heap]=,core,os,access,alloc [std]=,core,os,access,heap,global,alloc)

source_of() {
  case $1 in hello | heap) echo "src/$1.rs" ;; *) echo "src/$1.rt" ;; esac
}

# build SOURCE OUTPUT TARGET LEVEL: one `build`, for the targets that a rattle on Linux links itself.
build() {
  local options=() crates=() name
  [ "$4" = default ] || options+=("$4")
  for name in core os global access alloc heap std; do
    crates+=("$name=lib/$name/src/lib.rt${uses[$name]}")
  done
  bin/rattle build --unproved --target "$3" ${options[@]+"${options[@]}"} --crate-name app --output "$2" \
    --library-crates "$names" "${crates[@]}" "app=$1,core,os,std"
}

# build_windows SOURCE OUTPUT LEVEL OBJECTS: each crate's object into the new folder OBJECTS, then link_windows, which
# writes the PE executable. A dev build makes no code for Windows, so the levels are --baseline and -O3.
build_windows() {
  local source=$1 output=$2 level=$3 objects=$4 name root interfaces=() codegen=() bodies=()
  mkdir -p "$objects" || return 1
  for name in core os global access alloc heap std app; do
    root=lib/$name/src/lib.rt
    [ "$name" != app ] || root=$source
    local common=(--crate-name "$name" --library-crates "$names" --target x86_64-windows)
    local below=(${interfaces[@]+"${interfaces[@]}"} ${codegen[@]+"${codegen[@]}"})
    bin/rattle interface "${common[@]}" ${below[@]+"${below[@]}"} --output "$objects/$name.interface" "$root" || return 1
    bin/rattle codegen-interface "${common[@]}" ${below[@]+"${below[@]}"} --output "$objects/$name.codegen-interface" "$root" || return 1
    if [ "$level" = -O3 ]; then
      bin/rattle bodies "${common[@]}" ${below[@]+"${below[@]}"} --output "$objects/$name.bodies" "$root" || return 1
      bin/rattle object -O3 "${common[@]}" ${below[@]+"${below[@]}"} --output "$objects/$name.object" \
        "$objects/$name.bodies" ${bodies[@]+"${bodies[@]}"} || return 1
      bodies+=("$objects/$name.bodies")
    else
      bin/rattle object --baseline "${common[@]}" ${below[@]+"${below[@]}"} --output "$objects/$name.object" "$root" || return 1
    fi
    interfaces+=(--interface "$objects/$name.interface")
    codegen+=(--codegen-interface "$objects/$name.codegen-interface")
  done
  bin/link_windows link --unproved --target x86_64-windows --library-crates "$names" --crate-name app \
    --output "$output" "$objects"/*.object
}

# The programs that can't be built: remap_parts calls C's msync.
refused() {
  [ "$1" = remap_parts ] && { [ "$2" = x86_64-linux ] || [ "$2" = x86_64-windows ]; }
}

# mv would put one run inside an earlier one, and compare what is left of it.
for tree in $trees; do
  if [ -e "$work/tree-$tree" ] || [ -e "$work/now" ]; then echo "$work has been used before"; exit 2; fi
done

for tree in $trees; do
  echo "===== $tree"
  mkdir "$work/now"
  mkdir "$work/now/bin" "$work/now/out" "$work/now/log"
  cp "$compilers/$tree/rattle" "$compilers/$tree/link_windows" "$work/now/bin/"
  chmod +x "$work/now/bin/rattle" "$work/now/bin/link_windows"
  cp -RL "$library" "$work/now/lib"
  cp -R "$sources" "$work/now/src"
  cd "$work/now"
  for target in x86_64-linux aarch64-linux x86_64-windows arm64-macos; do
    if [ "$target" = x86_64-windows ]; then levels="--baseline -O3"; else levels="default -O3"; fi
    for program in $programs; do
      for level in $levels; do
        it=$target.$program.${level#"${level%%[!-]*}"}
        status=0
        if [ "$target" = x86_64-windows ]; then
          build_windows "$(source_of "$program")" "out/$it" "$level" "objects/$it" > "log/$it" 2>&1 || status=$?
        else
          build "$(source_of "$program")" "out/$it" "$target" "$level" > "log/$it" 2>&1 || status=$?
        fi
        if refused "$program" "$target"; then
          { [ "$status" != 0 ] && grep -q msync "log/$it"; } || { bad "$tree: $it was not refused for msync"; cat "log/$it"; }
          grep '^error' "log/$it" > "out/$it.refused" || true
        elif [ "$status" != 0 ] || [ ! -s "out/$it" ]; then
          bad "$tree: $it did not build"
          head -20 "log/$it"
        fi
      done
    done
  done
  cd "$work"
  mv "$work/now" "$work/tree-$tree"
done

base=$work/tree-base/out

echo "===== the x86_64-linux programs of the base"
for level in default O3; do
  for program in hello heap random_fill null_sleep; do
    it=$base/x86_64-linux.$program.$level
    status=0; said=$("$it") || status=$?
    case $program in hello) want=hello ;; heap) want="heap 200000 1048576" ;; *) want= ;; esac
    { [ "$status" = 0 ] && [ "$said" = "$want" ]; } || bad "$program, $level: status $status, said '$said'"
  done
done

echo "===== compilers"
(cd "$compilers" && sha256sum */rattle */link_windows)
if cmp -s "$compilers/base/rattle" "$compilers/base-again/rattle"; then
  echo "base and base-again: the same rattle"
else
  echo "note: the two builds of the base gave different compilers; their outputs are compared below"
fi
for tree in getrandom nanosleep remap; do
  ! cmp -s "$compilers/base/rattle" "$compilers/$tree/rattle" || bad "$tree: its compiler is the base's"
done

echo "===== outputs"
total=$(ls "$base" | wc -l)
# 4 targets, 5 programs, 2 levels; a refused one leaves its error message in place of a program.
[ "$total" = 40 ] || bad "the base has $total outputs, not 40"
for tree in $trees; do
  [ "$(ls "$work/tree-$tree/out")" = "$(ls "$base")" ] || bad "$tree: other outputs than the base has"
done
for file in $(ls "$base"); do
  cmp -s "$base/$file" "$work/tree-base-again/out/$file" || bad "nondeterminism: base and base-again differ in $file"
  line="$(sha256sum "$base/$file" | cut -c1-16)  $file"
  for tree in getrandom nanosleep remap; do
    if cmp -s "$base/$file" "$work/tree-$tree/out/$file"; then
      line="$line  $tree:same"
    else
      line="$line  $tree:DIFFERS"
      case $file in arm64-macos.*) ;; *) bad "$tree changes $file" ;; esac
    fi
  done
  echo "$line"
done

echo "===== each compiler has its fix"
for pair in getrandom:random_fill nanosleep:null_sleep remap:remap_parts; do
  tree=${pair%:*}
  for level in default O3; do
    it=arm64-macos.${pair#*:}.$level
    if [ ! -s "$base/$it" ] || [ ! -s "$work/tree-$tree/out/$it" ]; then
      bad "$tree: there is no $it to compare"
    elif cmp -s "$base/$it" "$work/tree-$tree/out/$it"; then
      bad "$tree: $it is the same as the base's"
    else
      echo "$tree: $it differs"
    fi
  done
done

if [ "$failed" = 0 ]; then echo "All as it should be."; else echo "Something is not as it should be: see the BAD lines."; fi
exit "$failed"
