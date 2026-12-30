# SPDX-License-Identifier: Apache-2.0
# The standard library for x86_64-windows, for build.sh and levels.sh. Sourced, from rattle/, with `rattle` set to the
# compiler.

say() { echo "$(date -u +%T) $*"; }

libraries=core,os,access,global,alloc,heap,std
# Each library has the interfaces of those that it uses, directly or through another.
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

# one FOLDER LEVEL CRATE ROOT STEM: STEM.interface, .rtc and .object in FOLDER. The level is baseline, or quick (a dev
# build) or o3, which leave STEM.rtb and .rtg there too. TARGET is another target than x86_64-windows, for same/.
one() {
  local dependency options=(--library-crates "$libraries" --crate-name "$3" --target "${TARGET:-x86_64-windows}") deps=() below=() exported=()
  for dependency in $(deps_of "$3"); do
    deps+=(--interface "$1/$dependency.interface" --codegen-interface "$1/$dependency.rtc")
    below+=("$1/$dependency.rtb")
    exported+=("$1/$dependency.rtg")
  done
  "$rattle" interface "${options[@]}" ${deps[@]+"${deps[@]}"} --output "$1/$5.interface" --codegen-output "$1/$5.rtc" "$4"
  if [ "$2" = baseline ]; then
    "$rattle" object "${options[@]}" ${deps[@]+"${deps[@]}"} --baseline --output "$1/$5.object" "$4"
  else
    "$rattle" bodies "${options[@]}" ${deps[@]+"${deps[@]}"} --export-output "$1/$5.rtg" --output "$1/$5.rtb" "$4"
    if [ "$2" = quick ]; then
      # A dev build takes the bodies that the crates below export; core has none below.
      "$rattle" object "${options[@]}" --output "$1/$5.object" "$1/$5.rtb" ${exported[@]+"${exported[@]}"}
    else
      "$rattle" object "${options[@]}" -O3 --output "$1/$5.object" "$1/$5.rtb" ${below[@]+"${below[@]}"}
    fi
  fi
}

# build_libraries FOLDER LEVEL
build_libraries() {
  local crate
  for crate in core os access global alloc heap std; do
    say "  $crate"
    one "$1" "$2" "$crate" "$PWD/library/$crate/src/lib.rt" "$crate"
  done
}
