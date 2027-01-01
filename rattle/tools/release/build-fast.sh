#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# build-fast.sh --native DIR --cache DIR [--jobs N]: makes rattle-aarch64-macos-fast from a finished build-native.sh.
# DIR of --native is that build's --work, DIR of --cache its --cache.
#
# The rattle of DIR/dist (A) compiles the compiler's crates with `object -O3` and links them with `--c-entry` and the
# same Rust library, with no shim.o and threads.o (B). B does the same again (C). B and C have to be the same bytes,
# every crate has to be at -O3, and C of ours in the file stops the build. B goes to DIR/dist, as three files of its
# own: rattle-aarch64-macos-fast, its checksum in rattle-aarch64-macos-fast.sha256, and BUILDINFO-fast, which says how
# it was made. BUILDINFO and SHA256SUMS stay as build-native.sh wrote them: a release is the same with and without it.
#
# It is built from the same sources as A, but its machine code isn't proved. That it builds itself to the same bytes
# proves nothing about it. It is for those who want a faster compiler; A stays the ordinary one.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
native= cache= jobs=3
while [ $# -gt 0 ]; do
  case $1 in
    --native) native=$2; shift 2 ;;
    --cache) cache=$2; shift 2 ;;
    --jobs) jobs=$2; shift 2 ;;
    *) sed -n '4,13p' "$0" >&2; exit 2 ;;
  esac
done
[ -n "$native" ] && [ -n "$cache" ] || { sed -n '4,13p' "$0" >&2; exit 2; }
native=$(cd "$native" && pwd -P) cache=$(cd "$cache" && pwd -P)
die() { echo "error: build-fast.sh: $*" >&2; exit 1; }
tree=$native/tree/rattle dist=$native/dist fast=$native/fast
a=$dist/rattle-aarch64-macos
[ -x "$a" ] && [ -f "$dist/BUILDINFO" ] || die "no finished build-native.sh in $native"
grep -qx 'proved_generator_and_encoder 1' "$dist/BUILDINFO" || die "the older encoder's code calls into shim.c"
image=$cache/image/$(sed -n 's/^image_key //p' "$dist/BUILDINFO")/librattle_image.a
[ -f "$image" ] || die "no $image"
mkdir -p "$fast/parts"
ln -sfn "$image" "$fast/parts/librattle_image.a"

level() { # COMPILER NAME: the compiler's crates at -O3 by COMPILER, into $fast/NAME
  (cd "$tree" && python3 -B "$tree/tools/self-optimized/build.py" --crates "$native/tree.crates" --rattle "$1" \
    --parts "$fast/parts" --work "$fast/$2" --level o3 --no-own-c --jobs "$jobs") > "$fast/$2.log" 2>&1 ||
    { tail -20 "$fast/$2.log" >&2; die "the -O3 build $2 failed ($fast/$2.log)"; }
  grep -q '^baseline instead of o3: 0 crates' "$fast/$2.log" || die "not every crate is at -O3 ($fast/$2.log)"
}
level "$a" b
level "$fast/b/rattle-o3" c
cmp "$fast/b/rattle-o3" "$fast/c/rattle-o3" || die "the -O3 compiler doesn't build itself to the same bytes"
b=$fast/b/rattle-o3
codesign -v "$b" || die "codesign -v rejects $b"
"$b" --help > /dev/null 2>&1 || die "$b --help failed"
route=$(python3 -B "$tree/tools/rattle-mac/c_halves.py" route "$native/out/shim.o" "$native/out/threads.o" "$b") ||
  die "c_halves.py could not read $b"
case $route in *shim.c* | *threads.c*) die "the file has C of ours: $route" ;; esac

if "$a" --version > /dev/null 2>&1; then
  [ "$("$a" --version)" = "$("$b" --version)" ] || die "the two compilers' --version differ"
fi

name=rattle-aarch64-macos-fast
install -m 755 "$b" "$dist/$name"
(cd "$dist" && shasum -a 256 "$name" > "$name.sha256")
{ grep '^commit ' "$dist/BUILDINFO"
  echo "ordinary_sha256 $(shasum -a 256 "$a" | cut -c 1-64)"
  echo "fast_sha256 $(shasum -a 256 "$b" | cut -c 1-64)"
  echo "fast_made the compiler's crates at object -O3, by the rattle of this build and then by itself, to the same bytes"
  echo "fast_proved no: built from the same sources as rattle, but its machine code isn't proved"
} > "$dist/BUILDINFO-fast"
cat "$dist/BUILDINFO-fast" "$dist/$name.sha256"
