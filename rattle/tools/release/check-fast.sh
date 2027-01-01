#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
#
# check-fast.sh DIST BUILT_A BUILT_B [--tree RATTLE]: before a release gets the -O3-built compiler. DIST is the folder
# with the release's files (rattle-aarch64-macos, BUILDINFO, SHA256SUMS, the library bundle). BUILT_A and BUILT_B are
# mac-reproduce's artifacts built-fast-a and built-fast-b, of the same commit. It checks that
#   the two Macs made the same -O3 compiler, and each one's .sha256 file holds;
#   both built it from DIST's commit, with the very rattle that DIST releases;
#   it is signed, starts, and says the same --version as that rattle;
#   with --tree (the commit's rattle/ folder): a hello program built by it is byte for byte the one that the released
#   rattle builds. That compiles core..std once, 10-20 minutes.
# Then it copies the two files to add to the release into DIST: rattle-aarch64-macos-fast and its .sha256 file.
# DIST's other files are not touched, and nothing is published.
set -euo pipefail
usage() { sed -n '4,15p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
die() { echo "error: check-fast.sh: $*" >&2; exit 1; }
[ $# = 3 ] || { [ $# = 5 ] && [ "$4" = --tree ]; } || usage
dist=$(cd "$1" && pwd -P) a=$(cd "$2" && pwd -P) b=$(cd "$3" && pwd -P)
tree=; [ $# = 3 ] || tree=$(cd "$5" && pwd -P)
bin=rattle-aarch64-macos fast=rattle-aarch64-macos-fast
sum() { shasum -a 256 "$1" | cut -c 1-64; }
field() { sed -n "s/^$2 //p" "$1"; }

[ -f "$dist/$bin" ] && [ -f "$dist/BUILDINFO" ] && [ -f "$dist/SHA256SUMS" ] || die "$dist has no release files"
(cd "$dist" && shasum -a 256 -c SHA256SUMS) || die "$dist doesn't match its SHA256SUMS"
commit=$(field "$dist/BUILDINFO" commit) ordinary=$(sum "$dist/$bin")
[ -n "$commit" ] || die "DIST's BUILDINFO names no commit"
[ "$a" != "$b" ] || die "BUILT_A and BUILT_B are one folder"
for d in "$a" "$b"; do
  for f in $fast $fast.sha256 BUILDINFO-fast; do [ -f "$d/$f" ] || die "no $f in $d"; done
  [ "$(awk '{ print $2 }' "$d/$fast.sha256")" = $fast ] || die "$d/$fast.sha256 is not one line for $fast"
  (cd "$d" && shasum -a 256 -c $fast.sha256) || die "$d/$fast doesn't match its .sha256 file"
  [ "$(field "$d/BUILDINFO-fast" commit)" = "$commit" ] || die "$d was built from another commit than DIST ($commit)"
  [ "$(field "$d/BUILDINFO-fast" ordinary_sha256)" = "$ordinary" ] || die "$d was built by another rattle than DIST's"
  [ "$(field "$d/BUILDINFO-fast" fast_sha256)" = "$(sum "$d/$fast")" ] || die "$d/BUILDINFO-fast names another file"
done
cmp "$a/$fast" "$b/$fast" || die "the two Macs' -O3 compilers differ"

work=$(mktemp -d "${TMPDIR:-/tmp}/rattle-check-fast.XXXXXX")
trap 'rm -rf "$work"' EXIT
install -m 755 "$a/$fast" "$work/$fast"
install -m 755 "$dist/$bin" "$work/$bin"
codesign -v "$work/$fast" || die "codesign -v rejects $fast"
"$work/$fast" --help > /dev/null 2>&1 || die "$fast --help failed"
if "$work/$bin" --version > "$work/version" 2> /dev/null; then
  [ "$("$work/$fast" --version)" = "$(cat "$work/version")" ] || die "the two compilers' --version differ"
fi
if [ -n "$tree" ]; then
  mkdir -p "$work/hello/src" "$work/a" "$work/b"
  printf 'fn main() -> u8 {\n    println!("hello");\n    0\n}\n' > "$work/hello/src/main.rt"
  echo "hello hello/src/main.rt std" > "$work/hello.crates"
  lib=$dist/rattle-lib-aarch64-macos.tar.gz; [ -f "$lib" ] || lib=none
  # The same output name in both, since an ad hoc signature holds it.
  RATTLE_BIN="$work/$bin" RATTLE_LIB=$lib bash "$tree/tools/rattle-mac/build.sh" "$work/hello.crates" -o "$work/a/hello" \
    --store "$work/store-a" --jobs 2 > "$work/a.log" 2>&1 || { tail -20 "$work/a.log" >&2; die "$bin can't build hello"; }
  RATTLE_BIN="$work/$fast" RATTLE_LIB=none bash "$tree/tools/rattle-mac/build.sh" "$work/hello.crates" -o "$work/b/hello" \
    --store "$work/store-b" --jobs 2 > "$work/b.log" 2>&1 || { tail -20 "$work/b.log" >&2; die "$fast can't build hello"; }
  cmp "$work/a/hello" "$work/b/hello" || die "the two compilers build hello to different bytes"
  echo "the two compilers build hello to the same bytes"
fi

install -m 755 "$a/$fast" "$dist/$fast"
install -m 644 "$a/$fast.sha256" "$dist/$fast.sha256"
echo "ok: add $dist/$fast and $dist/$fast.sha256 to the release"
