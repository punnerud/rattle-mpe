// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
//! Written for the trial: gives recorded frames to the proved kernel and compares its answers with the recorded ones.
//! The same file is built by rustc over antt/kernels/proved and by Rattle over the translation.
//!
//! With OUT it compares nothing, and writes each file into that folder with its own answers instead.
//! usage: replay LIST [OUT], where each line of LIST names a file of records, little end first:
//! door u32, floor u64, length u32, frame, the exchange's bool u8, length u32, answer. The door's number above its lowest 20 bits says
//! which kernel of the process it is of.
//! The kernel picks a hand by the floor, so each recorded floor gets a small number of its own, far below the stack.
use std::collections::HashMap;
use std::io::Write;

fn number(b: &[u8], at: &mut usize) -> u32 {
    let n = u32::from_le_bytes([b[*at], b[*at + 1], b[*at + 2], b[*at + 3]]);
    *at += 4;
    n
}

fn replay(name: &str, b: &[u8], out: Option<&str>) -> bool {
    let mut written = Vec::new();
    let mut kernels = HashMap::new();
    let (mut doors, mut floors) = (HashMap::new(), HashMap::new());
    let (mut at, mut count, mut refused, mut answer) = (0, 0u64, 0u64, Vec::new());
    while at < b.len() {
        let from = at;
        let door = number(b, &mut at);
        let recorded = (number(b, &mut at), number(b, &mut at));
        let floors_seen = floors.len();
        let floor = *floors.entry(recorded).or_insert(floors_seen);
        let length = number(b, &mut at) as usize;
        let frame = &b[at..at + length];
        at += length;
        let whole = b[at] == 1;
        at += 1;
        let length = number(b, &mut at) as usize;
        let expected = &b[at..at + length];
        let start = at - 5;
        at += length;
        answer.clear();
        let got = doors
            .entry(door)
            .or_insert_with(|| kernels.entry(door >> 20).or_insert_with(antt_proved::Kernel::open).connect())
            .exchange(frame, floor, &mut answer);
        if out.is_some() {
            // (the record up to the bool, then this kernel's answer)
            written.extend_from_slice(&b[from..start]);
            written.push(u8::from(got));
            written.extend_from_slice(&(answer.len() as u32).to_le_bytes());
            written.extend_from_slice(&answer);
        } else if got != whole || answer != expected {
            println!("{name} DIFFERS at frame {count}: expected {whole} {expected:?}, got {got} {answer:?}");
            return false;
        }
        count += 1;
        refused += u64::from(answer.first() != Some(&0));
    }
    if let Some(out) = out {
        let file = name.rsplit('/').next().expect("a file name");
        std::fs::write(format!("{out}/{file}"), written).expect("the output");
    }
    println!("{name} same {count} {refused}");
    true
}

fn run() -> u64 {
    let list = std::env::args().nth(1).expect("a list of record files");
    let list = std::fs::read_to_string(list).expect("the list");
    let out = std::env::args().nth(2);
    let mut differ = 0;
    for name in list.lines() {
        eprintln!("file {name}");
        std::io::stdout().flush().expect("stdout");
        let b = std::fs::read(name).expect("a record file");
        differ += u64::from(!replay(name, &b, out.as_deref()));
    }
    println!("files that differ: {differ}");
    differ
}

fn main() {
    let thread = std::thread::Builder::new().stack_size(1 << 29);
    let differ = thread.spawn(run).expect("a thread").join().expect("the replay");
    std::process::exit(if differ == 0 { 0 } else { 1 });
}
