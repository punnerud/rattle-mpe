// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! What the kernels and the arenas take for granted of the memory that `antt-win` hands out: a yes on Windows rests on
//! it, and no proof or Miri run covers it.
#![cfg(windows)]
#![allow(unsafe_code)]

use antt_appendvec::AppendVec;
use antt_terms::level::Level;
use antt_terms::syntax::{ArenaCapacity, Terms, Tm};
use antt_win::*;
use std::process::Command;

const MIB: usize = 1 << 20;

/// A mapping of `len` bytes as `flags` and `protect` ask, at `hint` if the system will.
fn mapped(hint: usize, len: usize, protect: c_int, flags: c_int) -> *mut u8 {
    let hint = std::ptr::without_provenance_mut(hint);
    // SAFETY: a fresh anonymous mapping.
    let at = unsafe { mmap(hint, len, protect, MAP_PRIVATE | MAP_ANON | flags, -1, 0) };
    assert!(at != MAP_FAILED, "{}", std::io::Error::last_os_error());
    at.cast()
}

fn lazy(hint: usize, len: usize) -> *mut u8 {
    mapped(hint, len, PROT_READ | PROT_WRITE, MAP_NORESERVE)
}

fn unmap(at: *mut u8, len: usize) {
    // SAFETY: a whole mapping of the caller's, which it does not touch again.
    assert_eq!(unsafe { munmap(at.cast(), len) }, 0);
}

/// # Safety
/// `at` is the start of `len` bytes of a mapping that the caller alone holds.
unsafe fn bytes<'a>(at: *mut u8, len: usize) -> &'a mut [u8] {
    // SAFETY: the caller's.
    unsafe { std::slice::from_raw_parts_mut(at, len) }
}

#[test]
fn pages_that_were_given_back_read_as_zero_and_no_others() {
    let len = 4 * MIB;
    for how in [MADV_FREE, MADV_DONTNEED] {
        let at = lazy(0, len);
        // SAFETY: its own mapping.
        let all = unsafe { bytes(at, len) };
        all.fill(0xAB);
        // SAFETY: its own pages, which may be set to zero.
        assert_eq!(unsafe { madvise(at.add(MIB).cast(), 2 * MIB, how) }, 0);
        assert!(all[..MIB].iter().all(|&b| b == 0xAB), "before: {how}");
        assert!(
            all[MIB..3 * MIB].iter().all(|&b| b == 0),
            "given back: {how}"
        );
        assert!(all[3 * MIB..].iter().all(|&b| b == 0xAB), "after: {how}");
        // and they serve again
        all[MIB..3 * MIB].fill(0xCD);
        assert!(all[MIB..3 * MIB].iter().all(|&b| b == 0xCD));
        unmap(at, len);
    }
}

#[test]
fn no_two_mappings_overlap_and_a_taken_address_is_not_taken_again() {
    let len = MIB;
    let mut held: Vec<(*mut u8, u8)> = Vec::new();
    for k in 0..200u8 {
        let at = match k % 3 {
            0 => lazy(0, len),
            1 => mapped(0, len, PROT_READ | PROT_WRITE, 0),
            _ => {
                let at = mapped(0, len, PROT_NONE, 0);
                // SAFETY: its own reservation.
                assert_eq!(
                    unsafe { mprotect(at.cast(), len, PROT_READ | PROT_WRITE) },
                    0
                );
                at
            }
        };
        // SAFETY: its own mapping, new.
        let all = unsafe { bytes(at, len) };
        assert!(all.iter().all(|&b| b == 0), "a new mapping is not zero");
        all.fill(k);
        // (some go again, and others may come where they were)
        if k % 5 == 4 {
            unmap(at, len);
        } else {
            held.push((at, k));
        }
    }
    for &(at, k) in &held {
        // (the hint is where another lies: the system must give another place)
        let other = lazy(at.addr(), len);
        let apart = other.addr().abs_diff(at.addr()) >= len;
        assert!(apart, "{other:p} overlaps {at:p}");
        // SAFETY: its own mapping.
        unsafe { bytes(other, len) }.fill(!k);
        unmap(other, len);
    }
    for &(at, k) in &held {
        // SAFETY: its own mapping.
        assert!(unsafe { bytes(at, len) }.iter().all(|&b| b == k), "{at:p}");
        unmap(at, len);
    }
}

#[test]
fn what_grows_keeps_what_it_held() {
    // a reservation that is made writable step by step, as the arena's tables are
    let steps = 64;
    let at = mapped(0, steps * MIB, PROT_NONE, 0);
    for k in 0..steps {
        // SAFETY: inside the reservation.
        let next = unsafe { at.add(k * MIB) };
        // SAFETY: its own pages.
        assert_eq!(
            unsafe { mprotect(next.cast(), MIB, PROT_READ | PROT_WRITE) },
            0
        );
        // SAFETY: the writable part.
        let all = unsafe { bytes(at, (k + 1) * MIB) };
        all[k * MIB..].fill(k as u8);
        assert!((0..=k).all(|i| all[i * MIB] == i as u8 && all[(i + 1) * MIB - 1] == i as u8));
    }
    unmap(at, steps * MIB);
    // a mapping beside another, as a heap of the machine widens: at the address that is asked, if it is free
    let first = (1 << 45) + (7 << 35);
    let low = lazy(first, MIB);
    assert_eq!(low.addr(), first, "a free address is given");
    // SAFETY: its own mapping.
    unsafe { bytes(low, MIB) }.fill(1);
    let high = lazy(first + MIB, MIB);
    assert_eq!(high.addr(), first + MIB);
    // SAFETY: the two lie side by side and are this test's.
    let both = unsafe { bytes(low, 2 * MIB) };
    both[MIB..].fill(2);
    assert!(both[..MIB].iter().all(|&b| b == 1) && both[MIB..].iter().all(|&b| b == 2));
    unmap(high, MIB);
    unmap(low, MIB);
    // and a table of the arena itself, across many of its commits
    let n = 2 * MIB;
    let (_vec, mut writer) = AppendVec::<u64>::with_capacity(2 * n).expect("a table");
    for i in 0..n {
        writer.push(i as u64).expect("room");
    }
    assert!(
        writer
            .slice(0, n)
            .iter()
            .enumerate()
            .all(|(i, &v)| v == i as u64)
    );
}

/// Runs the test `name` of this program again, in a process of its own, in which it may limit what is committed.
fn again(name: &str) -> (Option<i32>, String) {
    let out = Command::new(std::env::current_exe().expect("this program"))
        .args(["--exact", name, "--nocapture", "--test-threads=1"])
        .env("ANTT_WIN_CHILD", name)
        .output()
        .expect("it runs");
    let said = [out.stdout, out.stderr].concat();
    (
        out.status.code(),
        String::from_utf8_lossy(&said).into_owned(),
    )
}

fn is_again(name: &str) -> bool {
    std::env::var("ANTT_WIN_CHILD").is_ok_and(|it| it == name)
}

#[test]
fn a_page_that_cannot_be_committed_ends_the_process_with_3() {
    let name = "a_page_that_cannot_be_committed_ends_the_process_with_3";
    if is_again(name) {
        let len = 1 << 30;
        let at = lazy(0, len);
        limit_committed(committed() + 64 * MIB).expect("a limit");
        // SAFETY: its own mapping.
        unsafe { bytes(at, len) }.fill(1);
        println!("all of it was committed");
        return;
    }
    let (status, said) = again(name);
    assert_eq!(status, Some(3), "{said}");
    assert!(said.contains("stopped with no verdict"), "{said}");
}

#[test]
fn a_table_that_cannot_grow_in_the_middle_of_work_is_a_limit() {
    let name = "a_table_that_cannot_grow_in_the_middle_of_work_is_a_limit";
    if is_again(name) {
        let ts = Terms::with_capacity(ArenaCapacity::LARGE).expect("a session");
        let node = Tm::Type(ts.level(Level::constant(0)));
        // (nodes go into the arena's table and nowhere else, so the refusal is that table's and not the heap's)
        ts.add(node);
        limit_committed(committed() + 24 * MIB).expect("a limit");
        let met = antt_terms::store::catch_resource_limit(|| {
            for _ in 0..50_000_000 {
                ts.add(node);
            }
        });
        let met = met.expect_err("50 million nodes went in under a limit of 24 MiB more");
        println!("met: {met:?}");
        std::process::exit(3);
    }
    let (status, said) = again(name);
    assert_eq!(status, Some(3), "{said}");
    assert!(said.contains("met: ") && said.contains("Commit"), "{said}");
}
