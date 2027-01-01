#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# version.sh RATTLE [LINE]: `RATTLE --version` writes one line, `Rattle MPE RELEASE for TARGET`, where RELEASE is
# `development` or a release's date and commit, TARGET is this machine, nothing goes to standard error, and the
# line is LINE if one is given. Also that stamp-version.sh writes the one constant, and the same bytes twice.
set -eu
[ $# = 1 ] || [ $# = 2 ] || { echo "usage: $0 RATTLE [LINE]" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd -P)
die() { echo "error: version.sh: $*" >&2; exit 1; }
work=$(mktemp -d "${TMPDIR:-/tmp}/rattle-version.XXXXXX")
trap 'rm -rf "$work"' EXIT
case $(uname -s)-$(uname -m) in
  Darwin-arm64) target=aarch64-macos ;;
  Linux-x86_64) target=x86_64-linux ;;
  Linux-aarch64) target=aarch64-linux ;;
  *) die "no target known for this machine" ;;
esac

"$1" --version > "$work/out" 2> "$work/err" || die "--version ended with $?"
[ ! -s "$work/err" ] || die "--version wrote to standard error: $(cat "$work/err")"
[ "$(wc -l < "$work/out" | tr -d ' ')" = 1 ] || die "not one line: $(cat "$work/out")"
grep -qxE "Rattle MPE (development|20[0-9]{2}\.[0-9]{2}\.[0-9]{2}, commit [0-9a-f]{12}) for $target" "$work/out" ||
  die "unexpected line: $(cat "$work/out")"
[ $# = 1 ] || [ "$(cat "$work/out")" = "$2" ] || die "expected \"$2\", got \"$(cat "$work/out")\""
if "$1" --version more > /dev/null 2>&1; then die "--version with a second word was accepted"; fi

release=compiler/cli/rattle/src/release.rt
stamp=$here/../../tools/release/stamp-version.sh
commit=0123456789abcdef0123456789abcdef01234567
for copy in a b; do
  mkdir -p "$work/$copy/compiler/cli/rattle/src"
  cp "$here/../../$release" "$work/$copy/$release"
  sh "$stamp" "$work/$copy" 2026-01-02 $commit > /dev/null
done
cmp -s "$work/a/$release" "$work/b/$release" || die "two stamps of the same release differ"
grep -qxF 'pub const RELEASE: &str = "2026.01.02, commit 0123456789ab";' "$work/a/$release" || die "wrong stamp"
if sh "$stamp" "$work/a" today $commit > /dev/null 2>&1; then die "stamp-version.sh took a word for a date"; fi
if sh "$stamp" "$work/a" 2026-01-02 main > /dev/null 2>&1; then die "stamp-version.sh took a branch for a commit"; fi
echo "ok: $(cat "$work/out")"
