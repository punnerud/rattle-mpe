// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The workload over the translated crates (rattle.crates).
extern crate antt_proved_kernel;
extern crate antt_proved_store;

/// The workload's calls into the crates end in `.v()`: here they can refuse, which none of them is to do.
trait V {
    type Out;
    fn v(self) -> Self::Out;
}

impl<X> V for antt_proved_store::May<X> {
    type Out = X;
    fn v(self) -> X {
        self.unwrap()
    }
}

mod workload;

fn main() {
    workload::run()
}
