// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Threads that count with each atomic operation at each size, and check the sums: a lost or a doubled update
//! changes one. On arm64 the operations are LDADDAL, SWPAL and CASAL, or the link's loops where the processor has
//! no LSE. It shows nothing about the order of memory.

use std::sync::atomic::{AtomicU8, AtomicU16, AtomicU32, AtomicU64, Ordering::SeqCst};
use std::thread;

const THREADS: u64 = 4;
const ROUNDS: u64 = 200_000;

fn count_u8() {
    let added = AtomicU8::new(0);
    let subtracted = AtomicU8::new(0);
    let compared = AtomicU8::new(0);
    let swapped = AtomicU8::new(0);
    let (mut put, mut taken): (u8, u8) = (0, 0);
    thread::scope(|scope| {
        let mut handles = Vec::new();
        for thread in 0..THREADS {
            let (added, subtracted, compared, swapped) = (&added, &subtracted, &compared, &swapped);
            handles.push(scope.spawn(move || {
                let (mut put, mut taken): (u8, u8) = (0, 0);
                for round in 0..ROUNDS {
                    added.fetch_add(3, SeqCst);
                    subtracted.fetch_sub(5, SeqCst);
                    let mut seen = compared.load(SeqCst);
                    while let Err(other) = compared.compare_exchange(seen, seen.wrapping_add(7), SeqCst, SeqCst) {
                        seen = other;
                    }
                    let value = (round * THREADS + thread) as u8;
                    put = put.wrapping_add(value);
                    taken = taken.wrapping_add(swapped.swap(value, SeqCst));
                }
                (put, taken)
            }));
        }
        for handle in handles {
            let (its_put, its_taken) = handle.join().unwrap();
            put = put.wrapping_add(its_put);
            taken = taken.wrapping_add(its_taken);
        }
    });
    let all = (THREADS * ROUNDS) as u8;
    println!("u8 add {}", added.load(SeqCst) == all.wrapping_mul(3));
    println!("u8 subtract {}", subtracted.load(SeqCst) == 0u8.wrapping_sub(all.wrapping_mul(5)));
    println!("u8 compare and swap {}", compared.load(SeqCst) == all.wrapping_mul(7));
    println!("u8 swap {}", put == taken.wrapping_add(swapped.load(SeqCst)));
}

fn count_u16() {
    let added = AtomicU16::new(0);
    let subtracted = AtomicU16::new(0);
    let compared = AtomicU16::new(0);
    let swapped = AtomicU16::new(0);
    let (mut put, mut taken): (u16, u16) = (0, 0);
    thread::scope(|scope| {
        let mut handles = Vec::new();
        for thread in 0..THREADS {
            let (added, subtracted, compared, swapped) = (&added, &subtracted, &compared, &swapped);
            handles.push(scope.spawn(move || {
                let (mut put, mut taken): (u16, u16) = (0, 0);
                for round in 0..ROUNDS {
                    added.fetch_add(3, SeqCst);
                    subtracted.fetch_sub(5, SeqCst);
                    let mut seen = compared.load(SeqCst);
                    while let Err(other) = compared.compare_exchange(seen, seen.wrapping_add(7), SeqCst, SeqCst) {
                        seen = other;
                    }
                    let value = (round * THREADS + thread) as u16;
                    put = put.wrapping_add(value);
                    taken = taken.wrapping_add(swapped.swap(value, SeqCst));
                }
                (put, taken)
            }));
        }
        for handle in handles {
            let (its_put, its_taken) = handle.join().unwrap();
            put = put.wrapping_add(its_put);
            taken = taken.wrapping_add(its_taken);
        }
    });
    let all = (THREADS * ROUNDS) as u16;
    println!("u16 add {}", added.load(SeqCst) == all.wrapping_mul(3));
    println!("u16 subtract {}", subtracted.load(SeqCst) == 0u16.wrapping_sub(all.wrapping_mul(5)));
    println!("u16 compare and swap {}", compared.load(SeqCst) == all.wrapping_mul(7));
    println!("u16 swap {}", put == taken.wrapping_add(swapped.load(SeqCst)));
}

fn count_u32() {
    let added = AtomicU32::new(0);
    let subtracted = AtomicU32::new(0);
    let compared = AtomicU32::new(0);
    let swapped = AtomicU32::new(0);
    let (mut put, mut taken): (u32, u32) = (0, 0);
    thread::scope(|scope| {
        let mut handles = Vec::new();
        for thread in 0..THREADS {
            let (added, subtracted, compared, swapped) = (&added, &subtracted, &compared, &swapped);
            handles.push(scope.spawn(move || {
                let (mut put, mut taken): (u32, u32) = (0, 0);
                for round in 0..ROUNDS {
                    added.fetch_add(3, SeqCst);
                    subtracted.fetch_sub(5, SeqCst);
                    let mut seen = compared.load(SeqCst);
                    while let Err(other) = compared.compare_exchange(seen, seen.wrapping_add(7), SeqCst, SeqCst) {
                        seen = other;
                    }
                    let value = (round * THREADS + thread) as u32;
                    put = put.wrapping_add(value);
                    taken = taken.wrapping_add(swapped.swap(value, SeqCst));
                }
                (put, taken)
            }));
        }
        for handle in handles {
            let (its_put, its_taken) = handle.join().unwrap();
            put = put.wrapping_add(its_put);
            taken = taken.wrapping_add(its_taken);
        }
    });
    let all = (THREADS * ROUNDS) as u32;
    println!("u32 add {}", added.load(SeqCst) == all.wrapping_mul(3));
    println!("u32 subtract {}", subtracted.load(SeqCst) == 0u32.wrapping_sub(all.wrapping_mul(5)));
    println!("u32 compare and swap {}", compared.load(SeqCst) == all.wrapping_mul(7));
    println!("u32 swap {}", put == taken.wrapping_add(swapped.load(SeqCst)));
}

fn count_u64() {
    let added = AtomicU64::new(0);
    let subtracted = AtomicU64::new(0);
    let compared = AtomicU64::new(0);
    let swapped = AtomicU64::new(0);
    let (mut put, mut taken): (u64, u64) = (0, 0);
    thread::scope(|scope| {
        let mut handles = Vec::new();
        for thread in 0..THREADS {
            let (added, subtracted, compared, swapped) = (&added, &subtracted, &compared, &swapped);
            handles.push(scope.spawn(move || {
                let (mut put, mut taken): (u64, u64) = (0, 0);
                for round in 0..ROUNDS {
                    added.fetch_add(3, SeqCst);
                    subtracted.fetch_sub(5, SeqCst);
                    let mut seen = compared.load(SeqCst);
                    while let Err(other) = compared.compare_exchange(seen, seen.wrapping_add(7), SeqCst, SeqCst) {
                        seen = other;
                    }
                    let value = (round * THREADS + thread) as u64;
                    put = put.wrapping_add(value);
                    taken = taken.wrapping_add(swapped.swap(value, SeqCst));
                }
                (put, taken)
            }));
        }
        for handle in handles {
            let (its_put, its_taken) = handle.join().unwrap();
            put = put.wrapping_add(its_put);
            taken = taken.wrapping_add(its_taken);
        }
    });
    let all = (THREADS * ROUNDS) as u64;
    println!("u64 add {}", added.load(SeqCst) == all.wrapping_mul(3));
    println!("u64 subtract {}", subtracted.load(SeqCst) == 0u64.wrapping_sub(all.wrapping_mul(5)));
    println!("u64 compare and swap {}", compared.load(SeqCst) == all.wrapping_mul(7));
    println!("u64 swap {}", put == taken.wrapping_add(swapped.load(SeqCst)));
}

fn main() {
    count_u8();
    count_u16();
    count_u32();
    count_u64();
}
