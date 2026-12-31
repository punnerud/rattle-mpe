#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# facade-tests.sh WORK: compiler/antt-facade's rust_tests, which only Bazel declares, with Cargo, in a workspace that
# is laid out as tools/release/build-native.sh lays out the image's. Arguments after WORK go to `cargo test`.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rattle=$(cd "$here/../../.." && pwd)
mkdir -p "$1"
work=$(cd "$1" && pwd)
shift
cp -R "$rattle/../antt" "$work/antt"
cp -R "$rattle/compiler/antt-facade" "$work/facade"
cp "$rattle/../antt/Cargo.lock" "$work/"
# bootstrap/image's manifest has the facade's package; its program is not built here.
awk '/^\[\[bin\]\]/ { skip = 1; next } /^\[/ { skip = 0 } !skip' "$rattle/bootstrap/image/Cargo.toml" > "$work/Cargo.toml"
for test in "$work"/facade/tests/*.rs; do
  name=$(basename "$test" .rs)
  printf '\n[[test]]\nname = "%s"\npath = "facade/tests/%s.rs"\n' "$name" "$name" >> "$work/Cargo.toml"
done
# As antt/Cargo.toml has it for tests: AnTT recurses as deep as its terms, and unoptimized frames overflow.
printf '\n[profile.dev]\nopt-level = 1\ndebug = 0\n' >> "$work/Cargo.toml"
# From antt/, whose rust-toolchain.toml chooses the toolchain.
cd "$work/antt"
cargo test --manifest-path ../Cargo.toml --no-fail-fast "$@"
