// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Windows refuses to commit more while the program works: whatever it was doing then, it ends with no verdict.

use super::*;
use std::process::{Command, Stdio};

/// The same check as in `honest::a_long_comparison_that_holds_is_made_in_the_second_run`, under limits on what the
/// program commits that go from too little to plenty, set as it runs. A run that ends with 0 has said that it passed;
/// no other has.
#[test]
fn a_refused_commit_leaves_no_verdict() {
    let nat = "\"Prim.Native.Nat.ℕ\"";
    let text = format!(
        "data U : Type 0 where\n  z : U\n  s : U → U\n\n\
         un : {nat} → U\nun = λ n. elim {nat} {{0}} (λ _. U) z (λ _ h. s h) n\n\n\
         un2 : {nat} → U\nun2 = λ n. elim {nat} {{0}} (λ _. U) z (λ _ h. s (s h)) n\n\n\
         double : U → U\ndouble = λ n. elim U {{0}} (λ _. U) z (λ _ h. s (s h)) n\n\n\
         exp : U → U\nexp = λ n. elim U {{0}} (λ _. U) (s z) (λ _ h. double h) n\n\n\
         t : (P : U → Type 0) → P (exp (un2 (\\nat 10000))) → P (exp (un (\\nat 20000)))\nt = λ P k. k\n"
    );
    let dir = Scratch::new("commit");
    let file = dir.put("t.core.antt", text);
    let mut ends = Vec::new();
    for limit in [4usize, 8, 16, 32, 64, 128, 256, 8192] {
        let child = Command::new(env!("CARGO_BIN_EXE_antt-core"))
            .args(["--allow-native-ext", "nat", &file])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .expect("antt-core starts");
        let limited = antt_win::limit_committed_of_child(&child, limit << 20);
        let out = child.wait_with_output().expect("antt-core ends");
        let status = out.status.code().expect("a status");
        let said = String::from_utf8_lossy(&[out.stdout, out.stderr].concat()).into_owned();
        println!("a limit of {limit} MiB ({limited:?}): status {status}\n{said}");
        let passed = said.lines().any(|line| line == "passed");
        assert_eq!(status == 0, passed, "{limit} MiB:\n{said}");
        // (antt's own statuses for no verdict, or the system's for a program that it ends)
        assert!(
            matches!(status, 0 | 2 | 3) || status < 0,
            "{limit} MiB:\n{said}"
        );
        ends.push(status);
    }
    assert_eq!(ends.last(), Some(&0), "with plenty it passes");
    assert!(ends[0] != 0, "4 MiB were enough");
    assert!(ends.contains(&3), "no limit ended with 3: {ends:?}");
}
