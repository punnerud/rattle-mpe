// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Strategy, limits and bookkeeping. The proof assumes nothing of what these functions answer, so they are any safe Rust.
//! They make, keep and hand back no tree, and what one answers depends on its arguments alone, unless it takes `&mut Advice`.
//!
//! Changed for Rattle: only what the translated modules call is here. A panic aborts in Rattle, so `stop` does not
//! unwind: it ends the process, with the kind of the refusal in the exit status.
use crate::prelude::*;

#[derive(Default)]
pub struct Advice {
    /// the work of this task, its limit, and the work at which the innermost trial is cut short
    pub spent: u64,
    pub most: u64,
    pub until: u64,
    /// the lowest address of the stack that may be used
    pub floor: usize,
}

/// What unwinds.
#[derive(Debug)]
pub enum Stop {
    No(u8),
    /// as wire.md numbers them
    Limit(u8),
}

pub const KINDS: &[&str] = &[
    "AnnotationMismatch",
    "BoundaryMismatch",
    "CannotInfer",
    "CofibrationNotEntailed",
    "ConstructorArity",
    "DuplicateDefinition",
    "ExpectedCofibration",
    "ExpectedComposite",
    "ExpectedDataType",
    "ExpectedDimension",
    "ExpectedFunction",
    "ExpectedPath",
    "ExpectedRecord",
    "ExpectedType",
    "ExpectedVType",
    "ExtBoundaryScope",
    "FieldMismatch",
    "IllSorted",
    "IndexMismatch",
    "InvalidLiteral",
    "InvalidRecordType",
    "InvalidSeal",
    "InvalidSignature",
    "LevelArity",
    "LevelScope",
    "LevelTooLarge",
    "NotKan",
    "TypeMismatch",
    "UnboundVariable",
    "UnknownData",
    "UnknownDefinition",
    "UnknownField",
    "Internal",
];

/// The mark of a value in which a variable of 𝕀 or 𝔽 occurs.
pub const ATOMS: u8 = 1;

/// Exit status 100 + the kind for a no, 200 + the number for a limit.
#[cold]
pub fn stop(why: Stop) -> ! {
    match why {
        Stop::No(kind) => {
            eprintln!("no: {}", KINDS[kind as usize]);
            std::process::exit(100 + kind as i32)
        }
        Stop::Limit(kind) => {
            eprintln!("limit: {}", kind);
            std::process::exit(200 + kind as i32)
        }
    }
}

#[cold]
pub fn refuse(kind: u8) {
    stop(Stop::No(kind))
}

#[inline]
fn stack_address() -> usize {
    let here = 0u8;
    // (address: of the stack, for its floor)
    std::ptr::from_ref(&here).addr()
}

#[inline(always)]
pub fn stack(a: &Advice) {
    if stack_address() < a.floor {
        stop(Stop::Limit(1))
    }
}

/// Counts work. True if a trial is cut short: evaluation then stops where it stands, and nothing is remembered as final.
#[inline(always)]
pub fn tick(a: &mut Advice, work: u64) -> bool {
    a.spent = a.spent.wrapping_add(work);
    if a.spent > a.most {
        stop(Stop::Limit(2))
    }
    a.spent > a.until
}

/// Counts the work of closing a text over very many variables.
pub fn wide_closure(a: &mut Advice, t: T) {
    tick(
        a,
        if store::listed(t) == 0 {
            loose(t)
        } else {
            store::listed(t)
        } as u64
            / 16,
    );
}

#[inline(always)]
pub fn cut(a: &Advice) -> bool {
    a.spent > a.until
}

#[inline(always)]
pub fn put_off(t: T) -> bool {
    weight(t) > 96 && !(UNIV..=ELIM).contains(&tag(t))
        || tag(t) == CASES
        || tag(t) == APP && tag(kid(t, 0)) == CASES
}

/// A closed text is its own value. Else that is a node of the task, which has cells.
#[inline(always)]
pub fn stays(t: T) -> bool {
    !lasting(t) || tag(t) >= BINDERS && tag(t) != LET
}

#[inline(always)]
pub fn variable_marks(ty: T) -> u8 {
    if matches!(tag(ty), DIMT | COFT) {
        ATOMS
    } else {
        0
    }
}

/// The tags whose nodes have cells of their own: all but those that never compute.
/// Changed for Rattle: the list is `MOVES` of advice/eval.rs, which isn't translated.
pub const CELLED: u128 = {
    let moves: [u8; 27] = [
        CLO, WCLO, APP, THE, PROJ, OUTS, EAPP, SPLIT, COE, HCOM, VTY, VIN, VPROJ, FCOM, BOX, CAP, CON1,
    UNCON, FHCOM, LCOE, DEF, DATA1, PCON1, ELIM1, FCOE, TCOE, LET,
    ];
    let (mut all, mut t) = (0, 0);
    while t < moves.len() {
        all |= 1u128 << moves[t];
        t += 1;
    }
    all
};
