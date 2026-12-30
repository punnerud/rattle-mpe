// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The rules of the proved kernel, in the Rust that Charon and Aeneas translate (docs/kernel/proved.md).
//! Changed for Rattle: only terms, levels, closures and substitution; an experiment, not verified (../README.md).
#![forbid(unsafe_code)]
// Clippy's advice here is a slice or a method of std. The proof is written over the vectors and the plain operations.
#![allow(
    clippy::implicit_saturating_sub,
    clippy::len_zero,
    clippy::manual_checked_ops,
    clippy::manual_clear,
    clippy::manual_is_multiple_of,
    clippy::manual_range_contains,
    clippy::manual_range_patterns,
    clippy::ptr_arg,
    clippy::vec_init_then_push
)]

extern crate antt_proved_store as store;

/// Refuses, with one of the kinds of tag.rs.
macro_rules! no {
    ($kind:expr) => {{
        crate::advice::refuse($kind);
        panic!()
    }};
}

pub mod prelude {
    pub use crate::env::*;
    pub use crate::machine::*;
    pub use crate::tag::*;
    pub use crate::{advice, knot};
    pub use store::{
        T, aux, closed, has_params, kid, lasting, len, loose, marks, mask, none, same, tag, top,
        weight,
    };
}

// Changed for Rattle: only the translated modules.
pub mod advice;

pub mod knot;

pub mod tag;

pub mod machine;

pub mod level;

pub mod env;

pub mod open_text;
