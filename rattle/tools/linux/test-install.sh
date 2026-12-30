#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# test-install.sh ARCHIVE PROOFS_ARCHIVE VERSION WORK [URL]: tests install.sh with the two archives in the release's
# place: a folder, or with URL (http://127.0.0.1:PORT) a server on this machine that serves WORK/releases. Installs below
# WORK only. An older release for the upgrade is made from ARCHIVE, with a stand-in for its proof results.
# With CHECK=command, `sh -c "$CHECK"` runs after each good install, with the prefix's bin first on the PATH;
# CHECK_SMALL the same after an install without the proof results. With FAST=ARCHIVE and FAST_PROOFS=ARCHIVE, those of
# rattle-mpe-fast and rattle-mpe-fast-proofs, --fast is tried too, and CHECK runs with RATTLE_FAST=1 and then without.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
archive=$1 proofs=$2 version=$3 old=2000.01.01
mkdir -p "$4"
work=$(cd "$4" && pwd)
url=${5:-$work/releases}
sum() { if command -v sha256sum > /dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d ' ' -f 1; }
mkdir -p "$work/releases/test" "$work/releases/old" "$work/old-src"
cp "$archive" "$work/releases/test/rattle-mpe-$version-x86_64-linux.tar.gz"
cp "$proofs" "$work/releases/test/rattle-mpe-proofs-$version-x86_64-linux.tar.gz"
good=$(sum "$archive") good_proofs=$(sum "$proofs")
zero=0000000000000000000000000000000000000000000000000000000000000000

# script TAG SHA256 PROOFS_SHA256: install.sh with this release written in it, and the releases at $url.
script() {
  bash "$here/stamp-install.sh" "$version" "$1" "$2" "$3" "$here/install.sh" | sed "s|^RELEASES=.*|RELEASES=$url|" > "$work/install.sh"
}
fails=0
ok() { echo "ok: $1"; }
bad() { echo "FAILED: $1"; fails=$((fails + 1)); }
prefix=$work/prefix
run() { sh "$work/install.sh" --prefix "$prefix" "$@"; }
# checked WHAT [COMMAND]
checked() {
  command=${2-${CHECK:-}}
  if [ -z "$command" ]; then return 0; fi
  if (PATH=$prefix/bin:$PATH; export PATH; cd "$work" && sh -ec "$command"); then ok "$1: the check"; else bad "$1: the check"; fi
}
store=$prefix/share/rattle-mpe/$version/store

script test "$good" "$good_proofs"
run --help > /dev/null && ok help || bad help
sh -s -- --prefix "$prefix" < "$work/install.sh" && ok "install, piped" || bad "install, piped"
[ -x "$prefix/bin/rattle" ] && ok "the command is there" || bad "the command is there"
[ -f "$store/key-source" ] && ok "the proof results are there" || bad "the proof results are there"
checked install
echo kept > "$prefix/share/rattle-mpe/$version/marker"
run && ok "a second install over the first" || bad "a second install over the first"
[ ! -e "$prefix/share/rattle-mpe/$version/marker" ] && ok "it replaced the folder" || bad "it replaced the folder"
checked "second install"

# Without the proof results, and with them again.
run --without-proofs && ok "an install without the proofs" || bad "an install without the proofs"
[ ! -e "$store" ] && [ -x "$prefix/bin/rattle" ] && ok "no proof results" || bad "no proof results"
checked "install without the proofs" "${CHECK_SMALL:-}"
run && [ -f "$store/key-source" ] && ok "the next install adds them" || bad "the next install adds them"

# A wrong sha256 is refused, and what is installed stays whole.
echo kept > "$prefix/share/rattle-mpe/$version/marker"
script test "$zero" "$good_proofs"
if run; then bad "a wrong sha256 is refused"; else ok "a wrong sha256 is refused"; fi
script test "$good" "$zero"
if run; then bad "a wrong sha256 of the proofs is refused"; else ok "a wrong sha256 of the proofs is refused"; fi
[ -e "$prefix/share/rattle-mpe/$version/marker" ] && [ -x "$prefix/bin/rattle" ] && ok "the old version is whole" || bad "the old version is whole"
[ -z "$(ls -A "$prefix/share/rattle-mpe" | grep '^\.new' || true)" ] && ok "no rest of the download" || bad "no rest of the download"
rm "$prefix/share/rattle-mpe/$version/marker"
# So is a release that isn't there.
script gone "$good" "$good_proofs"
if run; then bad "a missing release is refused"; else ok "a missing release is refused"; fi
# A script that was cut short runs nothing.
script test "$good" "$good_proofs"
head -c "$(($(wc -c < "$work/install.sh") - 12))" "$work/install.sh" > "$work/cut.sh"
if [ -z "$(sh "$work/cut.sh" --prefix "$work/cut" 2>&1)" ] && [ ! -e "$work/cut" ]; then ok "a cut script does nothing"; else bad "a cut script does nothing"; fi

run --uninstall && ok uninstall || bad uninstall
[ ! -e "$prefix/bin/rattle" ] && [ ! -L "$prefix/bin/rattle" ] && [ ! -e "$prefix/share/rattle-mpe" ] && ok "nothing is left" || bad "nothing is left"

# The compiler built at -O3, in a release that has one; without one --fast is refused and nothing changes.
script test "$good" "$good_proofs"
if run --fast; then bad "--fast on a release without it is refused"; else ok "--fast on a release without it is refused"; fi
if [ -n "${FAST:-}" ]; then
  cp "$FAST" "$work/releases/test/rattle-mpe-fast-$version-x86_64-linux.tar.gz"
  cp "$FAST_PROOFS" "$work/releases/test/rattle-mpe-fast-proofs-$version-x86_64-linux.tar.gz"
  FAST_SHA256=$(sum "$FAST") FAST_PROOFS_SHA256=$(sum "$FAST_PROOFS") \
    bash "$here/stamp-install.sh" "$version" test "$good" "$good_proofs" "$here/install.sh" |
    sed "s|^RELEASES=.*|RELEASES=$url|" > "$work/install.sh"
  folder=$prefix/share/rattle-mpe/$version
  run --fast && ok "an install with --fast" || bad "an install with --fast"
  [ -x "$folder/compiler/rattle-fast" ] && ok "the -O3 compiler is there" || bad "the -O3 compiler is there"
  RATTLE_FAST=1 "$prefix/bin/rattle" --help > /dev/null && ok "RATTLE_FAST=1 runs it" || bad "RATTLE_FAST=1 runs it"
  RATTLE_FAST=1; export RATTLE_FAST
  checked "with RATTLE_FAST=1"
  unset RATTLE_FAST
  checked "and switched back"
  run --fast --without-proofs && [ -x "$folder/compiler/rattle-fast" ] && [ ! -e "$folder/store" ] &&
    ok "--fast --without-proofs takes no proof results" || bad "--fast --without-proofs takes no proof results"
  run && [ ! -e "$folder/compiler/rattle-fast" ] && ok "an install without --fast removes it" ||
    bad "an install without --fast removes it"
  if RATTLE_FAST=1 "$prefix/bin/rattle" --help > /dev/null 2>&1; then bad "RATTLE_FAST=1 without it is refused"; else ok "RATTLE_FAST=1 without it is refused"; fi
  run --uninstall > /dev/null || bad "uninstall after --fast"
fi

# From an older version number: install it, then let a script with the newer release install over it.
tar -xzf "$archive" -C "$work/old-src"
mv "$work/old-src/rattle-mpe-$version" "$work/old-src/rattle-mpe-$old"
tar -czf "$work/releases/old/rattle-mpe-$old-x86_64-linux.tar.gz" -C "$work/old-src" "rattle-mpe-$old"
rm -rf "$work/old-src"
mkdir -p "$work/old-src/rattle-mpe-$old/store"
echo old > "$work/old-src/rattle-mpe-$old/store/key-source"
tar -czf "$work/releases/old/rattle-mpe-proofs-$old-x86_64-linux.tar.gz" -C "$work/old-src" "rattle-mpe-$old"
bash "$here/stamp-install.sh" "$old" old "$(sum "$work/releases/old/rattle-mpe-$old-x86_64-linux.tar.gz")" \
  "$(sum "$work/releases/old/rattle-mpe-proofs-$old-x86_64-linux.tar.gz")" "$here/install.sh" |
  sed "s|^RELEASES=.*|RELEASES=$url|" > "$work/install.sh"
run > /dev/null && [ "$(readlink "$prefix/bin/rattle")" = "../share/rattle-mpe/$old/bin/rattle" ] && ok "an older version" || bad "an older version"
bash "$here/stamp-install.sh" "$version" test "$good" "$good_proofs" "$work/install.sh" > "$work/newer.sh"
mv "$work/newer.sh" "$work/install.sh"
run && ok "an upgrade from it" || bad "an upgrade from it"
[ "$(readlink "$prefix/bin/rattle")" = "../share/rattle-mpe/$version/bin/rattle" ] && [ -f "$store/key-source" ] &&
  ok "the commands are the new version's" || bad "the commands are the new version's"
checked upgrade
run --uninstall --version "$old" && [ ! -e "$prefix/share/rattle-mpe/$old" ] && [ -x "$prefix/bin/rattle" ] &&
  ok "the older version is removed alone" || bad "the older version is removed alone"
run --uninstall > /dev/null && [ ! -e "$prefix/share/rattle-mpe" ] && ok "and then all" || bad "and then all"

# Another program called rattle stays, unless --force.
mkdir -p "$prefix/bin"
echo other > "$prefix/bin/rattle"
if run; then bad "another rattle is kept"; else ok "another rattle is kept"; fi
[ "$(cat "$prefix/bin/rattle")" = other ] && ok "and is unchanged" || bad "and is unchanged"
run --force && [ -L "$prefix/bin/rattle" ] && ok "--force replaces it" || bad "--force replaces it"
run --uninstall > /dev/null || bad "uninstall after --force"

[ "$fails" = 0 ] || { echo "$fails check(s) failed"; exit 1; }
echo "install.sh: all checks passed"
