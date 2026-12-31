// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What a session commits, which Windows counts against its commit limit whether it is touched or not. One test, so
//! that nothing beside it commits meanwhile.
#![cfg(windows)]

use antt_appendvec::AtomicIndex;
use antt_terms::syntax::{ArenaCapacity, Terms};
use antt_win::committed;

fn mib(bytes: usize) -> f64 {
    bytes as f64 / f64::from(1u32 << 20)
}

#[test]
fn a_session_commits_little() {
    let large = ArenaCapacity::LARGE;
    // (four slots an entry; the literal table has sixteen entries for each of `interned`)
    let whole = [1, 16, 1]
        .map(|k| AtomicIndex::slots_for((4 * k * large.interned).next_power_of_two()) * 8);
    println!(
        "the three indexes, when committed whole as they were: {:.0} MiB",
        mib(whole.iter().sum())
    );
    let before = committed();
    let mut open = Vec::new();
    for n in 1..=8 {
        let ts = Terms::with_capacity(large).expect("a session");
        // entries past the first tier of the name index, so that a second is committed
        for k in 0..if n == 1 { 20_000 } else { 100 } {
            ts.name(&format!("a-name-{k}"));
        }
        open.push(ts);
        let more = committed().saturating_sub(before);
        println!(
            "sessions of 2^29 nodes open: {n}, committed for them: {:.1} MiB",
            mib(more)
        );
        assert!(more < n * (32 << 20), "{more} bytes for {n} sessions");
    }
    let before = committed();
    let kernel = antt_proved::Kernel::open();
    println!(
        "the proved kernel, opened: {:.1} MiB",
        mib(committed().saturating_sub(before))
    );
    drop(kernel);
}
