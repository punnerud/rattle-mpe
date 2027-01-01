#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
#
# stamp-version.sh RATTLE DATE COMMIT: makes `rattle --version` of a compiler built from the tree RATTLE name a
# release: DATE is 2026-12-31 or 2026.12.31, COMMIT the full hash. It rewrites one constant in
# compiler/cli/rattle/src/release.rt, the one place that holds it. Only for a release: the line is in the compiler's
# bytes, so a stamped build shares no cache entry that is keyed on the compiler with an unstamped one.
set -eu
[ $# = 3 ] || { echo "usage: $0 RATTLE DATE COMMIT" >&2; exit 2; }
file=$1/compiler/cli/rattle/src/release.rt
die() { echo "error: stamp-version.sh: $*" >&2; exit 1; }
printf '%s\n' "$2" | grep -qxE '20[0-9]{2}(-[0-9]{2}-[0-9]{2}|\.[0-9]{2}\.[0-9]{2})' || die "not a date: $2"
printf '%s\n' "$3" | grep -qxE '[0-9a-f]{40}' || die "not a commit's full hash: $3"
[ -f "$file" ] || die "no $file"
[ "$(grep -c '^pub const RELEASE: &str = ".*";$' "$file")" = 1 ] || die "$file has no one line for the release"
line="$(printf '%s' "$2" | tr - .), commit $(printf '%.12s' "$3")"
sed "s/^pub const RELEASE: &str = \".*\";\$/pub const RELEASE: \&str = \"$line\";/" "$file" > "$file.new"
grep -qxF "pub const RELEASE: &str = \"$line\";" "$file.new" || die "the line was not written"
mv "$file.new" "$file"
echo "Rattle MPE $line"
