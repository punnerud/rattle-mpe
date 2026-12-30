#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# package.sh NATIVE VERSION OUT: from native.py's folder, OUT/rattle-linux-arm64-experimental.tar.gz and beside it an
# install-linux-arm64 with that archive's sum. EXPERIMENTAL: nothing about arm64 Linux is verified.
set -euo pipefail
[ $# = 3 ] || { echo "usage: $0 NATIVE VERSION OUT" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd)
native=$(cd "$1" && pwd); mkdir -p "$3"; out=$(cd "$3" && pwd)
top=rattle-linux-arm64-experimental
folder=$(mktemp -d)/$top
mkdir -p "$folder/bin" "$folder/libexec"
install -m 755 "$here/dist/rattle" "$folder/bin/rattle"
install -m 755 "$native/rattle-compiler" "$native/rattle-link" "$folder/libexec/"
cp -R "$native/lib" "$folder/lib"
cp "$here/dist/README.md" "$here/../../LICENSE" "$here/../../NOTICE" "$folder/"
echo "$2" > "$folder/VERSION"
tar -C "$(dirname "$folder")" --owner=0 --group=0 --sort=name -cf - "$top" | gzip -n -9 > "$out/$top.tar.gz"
sum=$(sha256sum "$out/$top.tar.gz" | cut -d ' ' -f 1)
sed "s/^SHA256=\$/SHA256=$sum/" "$here/dist/install-linux-arm64" > "$out/install-linux-arm64"
chmod 755 "$out/install-linux-arm64"
echo "$sum  $top.tar.gz"
