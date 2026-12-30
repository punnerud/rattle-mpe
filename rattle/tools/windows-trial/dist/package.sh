#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# package.sh BUILT OUT: on Linux, after native.sh, puts rattle-windows-x64-experimental.zip and its sum into OUT, from
# the programs and the library's files in BUILT. EXPERIMENTAL: nothing about Windows is verified. Nothing is published.
set -euo pipefail
[ $# = 2 ] || { echo "usage: $0 BUILT OUT" >&2; exit 2; }
built=$(realpath "$1"); mkdir -p "$2"; out=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
top=$(cd "$here/../../../.." && pwd)
name=rattle-windows-x64-experimental
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
root=$stage/$name
mkdir -p "$root/libexec" "$root/lib" "$root/notices"
cp "$built/rattle.exe" "$root/"
cp "$built/rattle-compiler.exe" "$built/rattle-link.exe" "$root/libexec/"
cp "$built"/lib/* "$root/lib/"
cp "$here/README.txt" "$here/install.ps1" "$root/"
cp "$top/LICENSE" "$top/NOTICE" "$root/"
cp "$top/rattle/LICENSE" "$root/notices/LICENSE.rattle"
cp "$top/rattle/NOTICE" "$root/notices/NOTICE.rattle"
for file in COPYRIGHT LICENSE-APACHE LICENSE-MIT; do
  cp "$top/rattle/library/third_party/rust/$file" "$root/notices/rust-$file"
done
echo "$(git -C "$top" show -s --format=%cs)-$(git -C "$top" rev-parse --short HEAD)" > "$root/VERSION"
(cd "$stage" && zip -qrX "$out/$name.zip" "$name")
(cd "$out" && sha256sum "$name.zip" > "$name.zip.sha256" && cat "$name.zip.sha256")
# The installer beside the zip holds the zip's sum (the one inside it can't). The release's address is written by hand.
sum=$(cut -d' ' -f1 "$out/$name.zip.sha256")
sed "s/^\$ReleaseSha256 = ''/\$ReleaseSha256 = '$sum'/" "$here/install.ps1" > "$out/install.ps1"
grep -q "^\$ReleaseSha256 = '$sum'" "$out/install.ps1"
