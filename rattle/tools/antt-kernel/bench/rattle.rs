// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The workload over the translated crates (rattle.crates).
extern crate antt_proved_kernel;
extern crate antt_proved_store;

mod workload;

fn main() {
    workload::run()
}
