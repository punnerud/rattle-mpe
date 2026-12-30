#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# stamp-install.sh VERSION TAG SHA256 PROOFS_SHA256 [INSTALL_SH]: writes a release into install.sh's block of releases,
# and makes it the latest. SHA256 is that of the rattle-mpe archive, PROOFS_SHA256 that of the rattle-mpe-proofs one.
# With FAST_SHA256 in the environment, the release also has rattle-mpe-fast, the compiler built at -O3, with that sum,
# and with FAST_PROOFS_SHA256 rattle-mpe-fast-proofs, its results.
# The releases that are there stay. Prints the new script; INSTALL_SH (default: beside this) is read.
set -euo pipefail
[ $# = 4 ] || [ $# = 5 ] || { echo "usage: $0 VERSION TAG SHA256 PROOFS_SHA256 [INSTALL_SH]" >&2; exit 2; }
[[ $1 =~ ^[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[0-9]+)?$ ]] || { echo "not a version: $1" >&2; exit 2; }
[[ $2 =~ ^[A-Za-z0-9._-]+$ ]] || { echo "not a tag: $2" >&2; exit 2; }
for sum in "$3" "$4"; do [[ $sum =~ ^[0-9a-f]{64}$ ]] || { echo "not a sha256: $sum" >&2; exit 2; }; done
script=${5:-$(dirname "$0")/install.sh}
fast=
if [ -n "${FAST_SHA256:-}" ]; then
  [[ $FAST_SHA256 =~ ^[0-9a-f]{64}$ ]] || { echo "not a sha256: $FAST_SHA256" >&2; exit 2; }
  fast=" fast_sha256=$FAST_SHA256"
  if [ -n "${FAST_PROOFS_SHA256:-}" ]; then
    [[ $FAST_PROOFS_SHA256 =~ ^[0-9a-f]{64}$ ]] || { echo "not a sha256: $FAST_PROOFS_SHA256" >&2; exit 2; }
    fast+=" fast_proofs_sha256=$FAST_PROOFS_SHA256"
  fi
fi
line="    $1) tag=$2 sha256=$3 proofs_sha256=$4$fast ;;"
awk -v version="$1" -v line="$line" '
  /^# BEGIN releases/ { inside = 1 }
  /^# END releases/ { inside = 0 }
  inside && /^LATEST=/ { print "LATEST=" version; next }
  inside && /^  case \$1 in$/ { print; print line; next }
  inside && $1 == version ")" { next }
  { print }' "$script"
