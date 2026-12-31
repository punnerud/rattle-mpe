// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! How much stack a level of a deep term takes: a measure, run by hand or by `.github/workflows/windows-antt.yml`,
//! from which the size of the checker's stack is set. It holds nothing but that the terms are checked at all.
//! `cargo test -p antt-elab --lib stack_per_level -- --ignored --nocapture`, and with `--release`.

use super::deep::DATA;
use super::the_elaborators_own_work::PRELUDE;
use crate::session::{CheckOptions, Checked, Status, check_file_with};
use antt_terms::StackBudget;

/// The stack of the thread that measures: more than any budget that is tried.
const ROOM: usize = 2 << 30;
/// To what the least budget is found.
const GRAIN: usize = 64 << 10;

/// The options that the test of the term makes of its budget.
type Options = fn(StackBudget) -> CheckOptions;

/// Whether `text` is checked as `held` says when the kernel and the elaborator may use `bytes` of stack.
fn fits(text: &str, bytes: usize, options: Options, held: fn(&Checked) -> bool) -> bool {
    let text = text.to_string();
    let thread = std::thread::Builder::new().stack_size(ROOM);
    let checked = thread.spawn(move || {
        let budget = StackBudget::at_thread_entry(bytes);
        held(&check_file_with(&text, options(budget)))
    });
    checked.expect("a thread").join().expect("no panic")
}

/// The least budget, to [`GRAIN`], under which `text` is checked as `held` says.
fn least(text: &str, options: Options, held: fn(&Checked) -> bool) -> usize {
    let (mut low, mut high) = (2 * StackBudget::MARGIN, ROOM - 2 * StackBudget::MARGIN);
    assert!(fits(text, high, options, held), "not even {high} bytes are enough");
    if fits(text, low, options, held) {
        return low;
    }
    while high - low > GRAIN {
        let middle = low + (high - low) / 2;
        match fits(text, middle, options, held) {
            true => high = middle,
            false => low = middle,
        }
    }
    high
}

/// Prints the least budget of each depth, and between each two what a level takes.
fn measure(
    tag: &str,
    depths: &[usize],
    text: fn(usize) -> String,
    options: Options,
    held: fn(&Checked) -> bool,
) {
    let mut before: Option<(usize, usize)> = None;
    for &depth in depths {
        let need = least(&text(depth), options, held);
        let a_level = before.map(|(d, n)| need.saturating_sub(n) / (depth - d));
        println!(
            "STACK {tag} {} {} depth {depth} needs {need} bytes, a level {a_level:?}",
            std::env::consts::OS,
            if cfg!(debug_assertions) { "debug" } else { "release" },
        );
        before = Some((depth, need));
    }
}

/// The term of `the_elaborators_own_work`'s `idn (idn (… zero))`.
#[test]
#[ignore = "a measure, which takes minutes"]
fn stack_per_level_of_a_nested_term() {
    let text = |deep: usize| {
        let (open, close) = ("idn (".repeat(deep), ")".repeat(deep));
        format!(
            "{PRELUDE}idn : ℕ → ℕ\nidn n = n\n\nt : ℕ\nt = both (wait (rf _) (is 12)) ({open}zero{close})\n"
        )
    };
    let held = |c: &Checked| {
        let t = c.decls.iter().find(|d| d.name == "t");
        t.is_some_and(|t| t.status == Status::Admitted)
    };
    measure(
        "nested",
        &[1_000, 4_000, 16_000, 64_000],
        text,
        CheckOptions::on,
        held,
    );
}

/// The term of `deep`'s goal with a long numeral. Its goal is to be named as not shown, whatever its length.
#[test]
#[ignore = "a measure, which takes minutes"]
fn stack_per_level_of_a_long_numeral_in_a_goal() {
    let text = |deep: usize| format!("{DATA}c : P (suc {deep})\nc = ?\n");
    let held = |c: &Checked| {
        let c = c.decls.last().expect("c");
        let goal = c.goals.first().and_then(|g| g.goal.as_ref());
        goal.is_some_and(|it| it.glued == crate::elab::GOAL_NOT_SHOWN)
    };
    let options =
        |budget| CheckOptions::under(antt_terms::store::Limits::on(budget));
    measure("numeral", &[100_000, 300_000], text, options, held);
}

/// What `deep`'s test of the long numeral is told, on the thread and under the budget that it has: what the record
/// and the declaration say where the goal is not the one that is expected.
#[test]
#[ignore = "a measure, which takes minutes"]
fn stack_per_level_said_of_the_long_numeral() {
    const ROOM: usize = 192 << 20;
    super::clauses_depth::on_a_stack_of(ROOM, || {
        let limits = antt_terms::store::Limits::on(StackBudget::at_thread_entry(ROOM));
        let text = format!("{DATA}c : P (suc 300000)\nc = ?\n");
        let checked = check_file_with(&text, CheckOptions::under(limits));
        let c = checked.decls.last().expect("c");
        let goal = &c.goals[0];
        println!("STACK said goal {:.80?}", goal.goal.as_ref().map(|it| &it.glued));
        println!("STACK said note of the goal {:?}", goal.normal_note);
        println!("STACK said {:?}, errors {:.600?}", c.status, c.errors);
        println!("STACK said notes {:.600?}", c.notes);
    })
}
