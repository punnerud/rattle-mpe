#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Builds the workload with rustc over antt/kernels/proved, unchanged, with AnTT's release profile: OUT/w-mimalloc
# (AnTT's allocator) and OUT/w-system, and OUT/replay (replay.rs). usage: rust.sh OUT
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
antt=$(cd "$here/../../../../antt" && pwd)
out=${1:?usage: rust.sh OUT}
mkdir -p "$out/crate"
cp "$antt/rust-toolchain.toml" "$out/crate/"
cp "$antt/Cargo.lock" "$out/crate/"
cat > "$out/crate/Cargo.toml" <<END
[package]
name = "w"
version = "0.0.0"
edition = "2024"

[[bin]]
name = "w"
path = "$here/rust.rs"

[[bin]]
name = "replay"
path = "$here/replay.rs"

[dependencies]
antt-proved = { path = "$antt/kernels/proved" }
antt-proved-kernel = { path = "$antt/kernels/proved/kernel" }
antt-proved-store = { path = "$antt/kernels/proved/store" }
mimalloc = { version = "0.1.52", features = ["no_thp"], optional = true }

[features]
mimalloc = ["dep:mimalloc"]

# as antt/Cargo.toml
[profile.release]
lto = "fat"
codegen-units = 1
overflow-checks = true

[workspace]
END
export CARGO_TARGET_DIR=$out/target
cd "$out/crate"
nice -n 20 cargo build --release -j 2 --offline
rm -f "$out/w-system" && cp "$CARGO_TARGET_DIR/release/w" "$out/w-system"
nice -n 20 cargo build --release -j 2 --offline --features mimalloc
rm -f "$out/w-mimalloc" && cp "$CARGO_TARGET_DIR/release/w" "$out/w-mimalloc"
rm -f "$out/replay" && cp "$CARGO_TARGET_DIR/release/replay" "$out/replay"
