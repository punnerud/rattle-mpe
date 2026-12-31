// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Written for the trial, not in the original: a limit met where the trial's `longjmp` left something held. A test
//! that finds a lock held does not end, so test.sh gives each a time limit.

use super::*;
use crate::share::{Share, taken};

/// The bytes of one frame: the two limits, and then parts.
fn frame() -> Vec<u8> {
    let mut out = Vec::new();
    books::put(&mut out, &[1 << 30, 1 << 30]);
    out
}

/// A part on trust (wire.md): the definition `id`, whose type is the universe and whose body applies the definitions
/// `1..=uses` to one another, or is the universe. Kind 4: its body is still to come.
fn definition(out: &mut Vec<u8>, id: u64, kind: u64, uses: u64, first: bool) {
    let (mut nodes, mut count) = (Vec::new(), 1);
    // (the universe, at the level 0, which the door's first part tells)
    books::put(&mut nodes, &[4, 0]);
    if first {
        books::put(&mut nodes, &[0, 0]);
    }
    let body = spine(&mut nodes, &mut count, uses);
    books::put(out, &[17, id, count]);
    out.extend(nodes);
    books::put(out, &[0, id.min(100), kind, 0]);
    if kind == 0 {
        books::put(out, &[body]);
    }
}

/// Appends the nodes of `uses (… (2 1))`, and gives the number of the last; 0, the universe, if `uses` is 0. The
/// argument is what nests, since the loader flattens a head that nests, at a cost that grows with its square.
fn spine(nodes: &mut Vec<u8>, count: &mut u64, uses: u64) -> u64 {
    let mut all = 0;
    for k in 1..=uses {
        books::put(nodes, &[1, k, 0]);
        *count += 1;
        if k > 1 {
            books::put(nodes, &[7, 1, *count - all]);
            *count += 1;
        }
        all = *count - 1;
    }
    all
}

/// The body that the late definition 1000 gets.
fn gift(out: &mut Vec<u8>, uses: u64) {
    let (mut nodes, mut count) = (Vec::new(), 0);
    let body = spine(&mut nodes, &mut count, uses);
    books::put(out, &[20, 1000, count]);
    out.extend(nodes);
    books::put(out, &[body]);
}

fn exchange(door: &mut Door, frame: &[u8], floor: usize) -> (bool, Vec<u8>) {
    let mut answer = Vec::new();
    let open = door.exchange(frame, floor, &mut answer);
    (open, answer)
}

/// So many definitions, each naming all before it, so that a gift which names the last has to write all their lists of
/// names again: 650 kB, where `admit::commit` was promised 256 kB.
const MANY: u64 = 400;

/// The `?` that leaves `admit::commit` frees the loader and the table, so the next part gets the answer that Rust's
/// door gives for a torn table, the limit of memory, and does not wait for a lock.
#[test]
fn a_limit_inside_commit_leaves_no_lock_held() {
    // (with so many heaps counted, each new one is given 1 MiB)
    for _ in 0..1 << 23 {
        std::mem::forget(Share::take());
    }
    let kernel = Kernel::open();
    let mut door = kernel.connect();
    let mut late = frame();
    definition(&mut late, 1000, 4, 0, true);
    for id in 1..=MANY {
        definition(&mut late, id, 0, id - 1, false);
    }
    let (open, answer) = exchange(&mut door, &late, 0);
    assert!(open && answer[0] == 0);
    let mut given = frame();
    gift(&mut given, MANY);
    let (open, answer) = exchange(&mut door, &given, 0);
    // the limit of a heap, met in `commit`
    assert!(open && answer[0] == 3 && answer[1] == 0);
    let shared = kernel.0.as_ref().expect("a kernel");
    assert!(shared.table.try_lock().expect("the table is free").torn);
    for it in shared.loaders.lock().expect("loaders").iter() {
        assert!(it.try_lock().is_ok());
    }
    let mut next = frame();
    definition(&mut next, 2000, 0, 0, true);
    let (open, answer) = exchange(&mut kernel.connect(), &next, 0);
    assert!(open && answer[0] == 3 && answer[1] == 7);

    // And a limit that leaves a whole exchange: with no idle hand a new one is made, which finds the table torn.
    shared.hands.lock().expect("hands").clear();
    let before = taken();
    let (open, answer) = exchange(&mut kernel.connect(), &next, 0);
    assert!(open && answer[0] == 3 && answer[1] == 7);
    assert!(taken() == before, "shares of the hand that was begun");
    assert!(shared.loaders.lock().expect("loaders").len() == 1);
}

/// A refusal that leaves a whole exchange gives the hand's shares back, and its loader to the next hand.
#[test]
fn a_refusal_that_leaves_an_exchange_gives_back_its_hand() {
    let kernel = Kernel::open();
    let shared = kernel.0.as_ref().expect("a kernel");
    let none = taken();
    let mut good = frame();
    definition(&mut good, 1000, 4, 0, true);
    let (open, answer) = exchange(&mut kernel.connect(), &good, 0);
    assert!(open && answer[0] == 0);
    // (a hand's two heaps, and a loader's)
    assert!(taken() == none + 3);
    // a number that does not fit in 64 bits, where the original panics and its door catches it
    let broke = [255, 255, 255, 255, 255, 255, 255, 255, 255, 127];
    let (open, _) = exchange(&mut kernel.connect(), &broke, 0);
    assert!(!open);
    assert!(taken() == none + 1, "the hand's two heaps");
    let mut next = frame();
    definition(&mut next, 1001, 4, 0, true);
    let (open, answer) = exchange(&mut kernel.connect(), &next, 0);
    assert!(open && answer[0] == 0);
    let loaders = shared.loaders.lock().expect("loaders");
    assert!(loaders.len() == 1, "the loader of the dropped hand is used again");
}
