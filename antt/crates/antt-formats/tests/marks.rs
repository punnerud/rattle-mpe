// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The marks of a row hold the level count of its `module` line from bit `LEVELS_AT` on. A count that
//! does not fit is refused, as a forged interface line could carry one: `1 << 32` must not read as 0
//! levels, nor `1 << 24` lose its bit to the shift.

use antt_formats::parts::index::{LEVELS_AT, RECORD, marks_of};
use serde_json::{Value, json};

/// A record row whose `module` line (`u32::MAX`) has `levels` levels, as the writer of the interface line spells it.
fn row(levels: Value) -> Value {
    json!({"kind": "record", "kernel": {}, "module": [[u32::MAX, levels, 0]]})
}

#[test]
fn a_level_count_that_fits_is_kept() {
    let most = u64::from(u32::MAX >> LEVELS_AT);
    assert_eq!(marks_of(&row(json!(0))), Ok(RECORD));
    assert_eq!(marks_of(&row(json!(3))), Ok(RECORD | 3 << LEVELS_AT));
    assert_eq!(marks_of(&row(json!(most))), Ok(RECORD | (most as u32) << LEVELS_AT));
}

#[test]
fn a_level_count_that_does_not_fit_is_refused() {
    let past = u64::from(u32::MAX >> LEVELS_AT) + 1;
    for count in [json!(past), json!(past + 5), json!(1u64 << 32), json!((1u64 << 32) + 7), json!(u64::MAX)] {
        assert!(marks_of(&row(count.clone())).is_err(), "{count}");
    }
    for no_number in [json!("3"), json!(-1), json!(1.5), json!(true)] {
        assert!(marks_of(&row(no_number.clone())).is_err(), "{no_number}");
    }
}

#[test]
fn a_row_with_no_level_count_has_none() {
    assert_eq!(marks_of(&json!({"kind": "record", "kernel": {}, "module": []})), Ok(RECORD));
    assert_eq!(marks_of(&json!({"kind": "record", "kernel": {}, "module": [[u32::MAX]]})), Ok(RECORD));
    // (a module that is not the line's own has no level count to read)
    assert_eq!(marks_of(&json!({"kind": "record", "kernel": {}, "module": [[7, 1u64 << 40, 0]]})), Ok(RECORD));
}
