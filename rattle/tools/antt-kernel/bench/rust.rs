// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The workload over the proved kernel's own crates (rust.sh). The feature `mimalloc` gives it AnTT's allocator.
#[cfg(feature = "mimalloc")]
#[global_allocator]
static GLOBAL: mimalloc::MiMalloc = mimalloc::MiMalloc;

/// The workload's calls end in `.v()`, which over the original crates does nothing (rattle.rs).
trait V: Sized {
    fn v(self) -> Self {
        self
    }
}

impl<X> V for X {}

mod workload;

fn main() {
    workload::run()
}
