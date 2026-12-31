// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Written for the trial, not in the original, which unwinds: why a function did not finish, as a value. Whoever
//! gets one passes it up with `?` until the door (../driver/lib.rs), so that no yes follows a refusal.

#[derive(Clone, Copy, Debug)]
pub enum Stop {
    /// a kind of tag.rs
    No(u8),
    /// as wire.md numbers them
    Limit(u8),
    /// a heap is at its limit
    Full,
    /// the process is out of address space
    NoRoom,
    /// where the original panics on bytes it does not like, and catches the panic
    Broke,
}

pub type May<X = ()> = Result<X, Stop>;
