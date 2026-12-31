// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! antt for the compiler, as a process of its own: the facade, and a loop that decodes.
//!
//! Standard input holds first the compiler's greeting, then frames: a stream's number, a length, and whole
//! calls. Each stream has a thread of its own, which makes its calls in order. Standard output holds the
//! server's greeting, then the answers, each behind [`MARK`] and its length.
//!
//! Anything wrong ends the process with a status that isn't 0, so that a check can't pass: a greeting of another
//! version, a frame cut short, a call that doesn't read, a handle that isn't there, or a panic.

mod decode;
mod wire;

extern crate antt_facade;

use std::collections::HashMap;
use std::io::Read;
use std::io::Write;
use std::process::exit;
use std::sync::Arc;
use std::sync::mpsc::Receiver;
use std::sync::mpsc::sync_channel;
use std::thread;

/// Starts both greetings.
const GREETING: &[u8] = b"antt-wire 1 ";
/// Starts each answer, so that a stray print isn't read as one.
const MARK: [u8; 4] = [0xa7, 0x77, 0x1e, 0x01];
/// No frame is longer: one call can carry a whole interface.
const LONGEST_FRAME: u32 = 1 << 31;
/// The stack of a stream's thread, since terms can be deep.
const STACK: usize = 256 << 20;

const BAD_CALL: i32 = 70;
const BAD_STREAM: i32 = 71;
const PANIC: i32 = 72;
const OTHER_VERSION: i32 = 73;

fn fail(status: i32, what: &str) -> ! {
    let _ = writeln!(std::io::stderr(), "antt-serve: {what}");
    exit(status)
}

/// Ends the process if its thread unwinds: a stream that is gone would leave the others waiting.
struct EndOnPanic;

impl Drop for EndOnPanic {
    fn drop(&mut self) {
        if thread::panicking() {
            exit(PANIC);
        }
    }
}

fn answer(bytes: &[u8]) {
    let mut out = std::io::stdout().lock();
    let mut rest = bytes;
    // Each answer is its length and its bytes, as `Writer` made it.
    while let Some((length, after)) = rest.split_first_chunk::<4>() {
        let (value, after) = after.split_at(u32::from_le_bytes(*length) as usize);
        let sent = out.write_all(&MARK).and_then(|()| out.write_all(length)).and_then(|()| out.write_all(value));
        if sent.is_err() {
            fail(BAD_STREAM, "the compiler reads no more");
        }
        rest = after;
    }
    if out.flush().is_err() {
        fail(BAD_STREAM, "the compiler reads no more");
    }
}

fn stream(frames: Receiver<Vec<u8>>, parts: Arc<wire::Shared>) {
    let _end = EndOnPanic;
    let mut state = decode::State::default();
    for frame in frames {
        let mut input = wire::Reader::new(&frame);
        while !input.is_empty() {
            let mut reply = wire::Writer::default();
            if decode::call(&mut input, &mut state, &parts, &mut reply).is_err() {
                fail(BAD_CALL, "a call that doesn't read");
            }
            if !reply.0.is_empty() {
                answer(&reply.0);
            }
        }
    }
}

fn greet(input: &mut impl Read) {
    let expected = [GREETING, decode::VERSION.as_bytes()].concat();
    let mut read = vec![0; expected.len()];
    if input.read_exact(&mut read).is_err() {
        fail(BAD_STREAM, "no greeting");
    }
    let mut out = std::io::stdout().lock();
    if out.write_all(&expected).and_then(|()| out.flush()).is_err() {
        fail(BAD_STREAM, "the compiler reads no more");
    }
    if read != expected {
        fail(OTHER_VERSION, "the compiler is of another version");
    }
}

/// The next frame's stream and calls, or `None` at a clean end.
fn frame(input: &mut impl Read) -> Option<(u32, Vec<u8>)> {
    let mut header = [0; 8];
    let mut got = 0;
    while got < header.len() {
        match input.read(&mut header[got..]) {
            Ok(0) if got == 0 => return None,
            Ok(0) => fail(BAD_STREAM, "a frame is cut short"),
            Ok(count) => got += count,
            Err(_) => fail(BAD_STREAM, "can't read"),
        }
    }
    let [a, b, c, d, e, f, g, h] = header;
    let length = u32::from_le_bytes([e, f, g, h]);
    if length > LONGEST_FRAME {
        fail(BAD_STREAM, "a frame is too long");
    }
    let mut calls = Vec::new();
    let read = input.take(u64::from(length)).read_to_end(&mut calls);
    if read.ok() != Some(length as usize) {
        fail(BAD_STREAM, "a frame is cut short");
    }
    Some((u32::from_le_bytes([a, b, c, d]), calls))
}

fn main() {
    let mut input = std::io::stdin().lock();
    greet(&mut input);
    let parts = Arc::new(wire::Shared::default());
    let mut streams = HashMap::new();
    let mut threads = Vec::new();
    while let Some((number, calls)) = frame(&mut input) {
        let sender = streams.entry(number).or_insert_with(|| {
            let (sender, frames) = sync_channel(16);
            let parts = parts.clone();
            let builder = thread::Builder::new().stack_size(STACK);
            match builder.spawn(move || stream(frames, parts)) {
                Ok(handle) => threads.push(handle),
                Err(_) => fail(BAD_STREAM, "can't start a thread"),
            }
            sender
        });
        if sender.send(calls).is_err() {
            fail(PANIC, "a stream is gone");
        }
    }
    drop(streams);
    for handle in threads {
        if handle.join().is_err() {
            fail(PANIC, "a stream panicked");
        }
    }
}
