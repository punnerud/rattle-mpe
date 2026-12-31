// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! Written for the trial, and compiled both by rustc, over the proved kernel's own crates, and by Rattle, over the
//! translated ones. It builds shared terms, substitutes in them, reduces them through closures and compares levels.
//! Stdout has the digests, which must be the same from both; stderr has the time of each phase.
use antt_proved_kernel::advice::{self, Advice};
use antt_proved_kernel::env::{self, Env};
use antt_proved_kernel::machine::*;
use antt_proved_kernel::tag::*;
use antt_proved_kernel::{level, open_text};
use antt_proved_store as store;
use std::collections::HashMap;
use std::time::Instant;
use crate::V;
use store::{T, aux, kid, len, none, tag, word};

struct Dice(u64);

impl Dice {
    fn below(&mut self, n: usize) -> usize {
        self.0 = self
            .0
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (self.0 >> 33) as usize % n
    }
}

fn machine(lasting: bool) -> M {
    // SAFETY: a lasting heap is never reset, and no tree of the other is used after its reset or drop.
    let (h, memo) = unsafe { store::new(lasting, advice::CELLED, 1 << 36).v() };
    let mut adv = Advice::default();
    adv.most = u64::MAX;
    adv.until = u64::MAX;
    M { h, memo, adv }
}

#[inline(always)]
fn fold(h: u64, w: u64) -> u64 {
    (h ^ w).wrapping_mul(0x100000001b3)
}

/// Of the tree, whatever the addresses of its nodes.
fn digest(seen: &mut HashMap<u64, u64>, t: T) -> u64 {
    if len(t) == 0 {
        return fold(fold(0xcbf29ce484222325, tag(t) as u64), aux(t));
    }
    if let Some(&d) = seen.get(&word(t)) {
        return d;
    }
    let mut d = fold(fold(0xcbf29ce484222325, tag(t) as u64), aux(t));
    let mut i = 0;
    while i < len(t) {
        d = fold(d, digest(seen, kid(t, i)));
        i += 1;
    }
    seen.insert(word(t), d);
    d
}

fn digest_all(all: &Vec<T>) -> u64 {
    let mut seen = HashMap::new();
    let mut d = 0;
    for &t in all.iter() {
        d = fold(d, digest(&mut seen, t));
    }
    d
}

/// A LEVEL in normal form, of parameters below 5.
fn a_level(m: &mut M, d: &mut Dice) -> T {
    let mut kids = Vec::new();
    let mut constant = d.below(3) as u64;
    let mut p = 0;
    while p < 5 {
        if d.below(3) == 0 {
            let off = d.below(4) as u64;
            kids.push(mk0(m, PARAM, p).v());
            kids.push(mk0(m, NAT, off).v());
            constant = constant.max(off);
        }
        p += 1;
    }
    node(m, LEVEL, constant, &kids).v()
}

/// A LIST of five levels, to put in for the parameters.
fn levels(m: &mut M, d: &mut Dice) -> T {
    let mut kids = Vec::new();
    for _ in 0..5 {
        kids.push(a_level(m, d));
    }
    node(m, LIST, 0, &kids).v()
}

/// The nodes come in groups, as the terms of declarations do: most kids are of the same group, so that trees are
/// shared and stay tens of nodes deep, and one in 64 is any earlier node.
const GROUP: usize = 256;

fn recent(all: &Vec<T>, d: &mut Dice) -> T {
    let from = (all.len() - 1) / GROUP * GROUP;
    if d.below(64) == 0 {
        all[d.below(all.len())]
    } else {
        all[from + d.below(all.len() - from)]
    }
}

/// Terms as a kernel reads them: open, with no closure and no free variable.
fn terms(m: &mut M, d: &mut Dice, n: usize) -> Vec<T> {
    let mut all = Vec::new();
    for i in 0..8 {
        all.push(mk0(m, BVAR, i).v());
    }
    all.push(mk0(m, NIL, 0).v());
    while all.len() < n {
        let t = match d.below(16) {
            0 => mk0(m, BVAR, d.below(8) as u64).v(),
            1 => mk0(m, NAT, d.below(50) as u64).v(),
            2 => {
                let a = recent(&all, d);
                mk1(m, LAM, 0, a).v()
            }
            3 | 4 => {
                let (a, b) = (recent(&all, d), recent(&all, d));
                mk2(m, PI, 0, a, b).v()
            }
            5 | 6 => {
                let (f, a) = (recent(&all, d), recent(&all, d));
                mk2(m, APP, 0, f, a).v()
            }
            // a redex
            7..=10 => {
                let (b, a) = (recent(&all, d), recent(&all, d));
                let f = mk1(m, LAM, 0, b).v();
                mk2(m, APP, 0, f, a).v()
            }
            11 => {
                let (a, b) = (recent(&all, d), recent(&all, d));
                mk2(m, CONS, 0, a, b).v()
            }
            12 => {
                let (a, b) = (recent(&all, d), recent(&all, d));
                let pair = mk2(m, CONS, 0, a, b).v();
                mk1(m, PROJ, d.below(2) as u64, pair).v()
            }
            13 => {
                let l = a_level(m, d);
                let ls = mk1(m, LIST, 0, l).v();
                mk1(m, UNIV, 0, ls).v()
            }
            14 => {
                let (l, k) = (a_level(m, d), a_level(m, d));
                let ls = mk2(m, LIST, 0, l, k).v();
                mk1(m, DEF, d.below(100) as u64, ls).v()
            }
            _ => {
                let (a, b, c) = (recent(&all, d), recent(&all, d), recent(&all, d));
                mk3(m, APP, 0, a, b, c).v()
            }
        };
        all.push(t);
    }
    all
}

/// Substitutions and shifts, as under the binders of a declaration's types.
fn substitute(m: &mut M, d: &mut Dice, all: &Vec<T>, lv: T, n: usize) -> Vec<T> {
    let mut out = Vec::new();
    for _ in 0..n {
        let t = all[all.len() - 1 - d.below(all.len() / 2)];
        let mut s = open_text::shift(m, d.below(3)).v();
        let many = 1 + d.below(4);
        for _ in 0..many {
            let a = all[d.below(all.len() / 8)];
            s = open_text::cons(m, a, s).v();
        }
        let first = open_text::subst(m, lv, t, s).v();
        let under = open_text::lifted(m, s).v();
        let second = open_text::subst(m, none(), first, under).v();
        let third = open_text::up(m, second, 1 + d.below(3)).v();
        out.push(third);
    }
    out
}

/// The weak head form of a value, by beta and the projections of a pair; `fuel` bounds the steps.
fn head(m: &mut M, mut v: T, fuel: &mut u64) -> T {
    loop {
        v = env::expose(m, v).v();
        if *fuel == 0 {
            return v;
        }
        let former = env::former(v);
        if former == APP && len(v) == 2 {
            let f = env::part(m, v, 0).v();
            let f = head(m, f, fuel);
            if env::former(f) == LAM {
                *fuel = fuel.saturating_sub(1);
                advice::tick(&mut m.adv, 1).v();
                let a = env::part(m, v, 1).v();
                v = env::inst(m, f, 0, a).v();
                continue;
            }
        } else if former == PROJ {
            let p = env::part(m, v, 0).v();
            let p = head(m, p, fuel);
            if env::former(p) == CONS {
                *fuel = fuel.saturating_sub(1);
                v = env::part(m, p, aux(v) as usize).v();
                continue;
            }
        }
        return v;
    }
}

/// The normal form down to `depth`, with a free variable for each binder.
fn normal(m: &mut M, v: T, depth: u64, fuel: &mut u64) -> T {
    let v = head(m, v, fuel);
    let k = env::former(v);
    if depth == 0 || *fuel == 0 {
        return v;
    }
    if k == LAM || k == PI {
        let ty = mk0(m, NIL, 0).v();
        let x = fvar(m, depth, ty).v();
        let body = env::inst(m, v, if k == PI { 1 } else { 0 }, x).v();
        let body = normal(m, body, depth - 1, fuel);
        if k == LAM {
            return mk1(m, LAM, 0, body).v();
        }
        let dom = env::part(m, v, 0).v();
        let dom = normal(m, dom, depth - 1, fuel);
        return mk2(m, PI, 0, dom, body).v();
    }
    if k == APP || k == CONS {
        let mut kids = buffer(m);
        let mut i = 0;
        while i < len(env::text(v)) {
            let a = env::part(m, v, i).v();
            kids.push(normal(m, a, depth - 1, fuel));
            i += 1;
        }
        return finish(m, k, 0, kids).v();
    }
    v
}

/// Terms in environments that give each index a value, reduced.
fn reduce(m: &mut M, d: &mut Dice, all: &Vec<T>, lv: T, n: usize) -> Vec<T> {
    let mut out = Vec::new();
    let nil = mk0(m, NIL, 0).v();
    for _ in 0..n {
        let mut e: Env = env::empty(m, lv);
        for i in 0..8 {
            let x = if d.below(2) == 0 {
                fvar(m, 1000 + i, nil).v()
            } else {
                let t = all[d.below(all.len() / 8)];
                let mut inner = env::empty(m, lv);
                for k in 0..8 {
                    let y = fvar(m, 2000 + k, nil).v();
                    env::bind(&mut inner, y);
                }
                let value = env::later(m, &inner, t).v();
                env::leave(m, inner);
                value
            };
            env::bind(&mut e, x);
        }
        let t = all[all.len() - 1 - d.below(all.len() / 2)];
        let v = env::later(m, &e, t).v();
        env::leave(m, e);
        let mut fuel = 300;
        out.push(normal(m, v, 6, &mut fuel));
    }
    out
}

/// Levels put into levels, joined and compared.
fn compare_levels(m: &mut M, d: &mut Dice, n: usize, seen: &mut u64) -> Vec<T> {
    let mut pool = Vec::new();
    for _ in 0..64 {
        let l = a_level(m, d);
        let ls = mk1(m, LIST, 0, l).v();
        pool.push(mk1(m, UNIV, 0, ls).v());
    }
    let lv = levels(m, d);
    let mut out = Vec::new();
    for _ in 0..n {
        let (u, v) = (pool[d.below(pool.len())], pool[d.below(pool.len())]);
        let w = level::max(m, u, v).v();
        let w = if d.below(8) == 0 {
            level::succ(m, w).v()
        } else {
            w
        };
        let put = level::put_in(m, lv, kid(w, 0)).v();
        let fits = level::fits(u, w) as u64 + 2 * level::equal(kid(u, 0), kid(v, 0)) as u64;
        *seen = fold(*seen, fits);
        let next = mk1(m, UNIV, 0, put).v();
        if d.below(16) == 0 && level::fits(next, pool[0]) {
            pool[d.below(64)] = next;
        }
        if d.below(64) == 0 {
            out.push(next);
        }
    }
    out
}

fn report(name: &str, since: Instant) {
    eprintln!("time {} {}", name, since.elapsed().as_micros());
}

fn work(rounds: usize, scale: usize) {
    let mut d = Dice(1);
    let mut lasting = machine(true);
    let mut task = machine(false);
    let all_from = Instant::now();

    let since = Instant::now();
    let all = terms(&mut lasting, &mut d, 200_000 * scale);
    let lv = levels(&mut lasting, &mut d);
    report("terms", since);
    println!("terms {:016x} bytes {}", digest_all(&all), store::used(&lasting.h));

    let (mut subst_us, mut reduce_us, mut level_us) = (0, 0, 0);
    let (mut s, mut r, mut l, mut seen) = (0, 0, 0, 0);
    let (mut s_bytes, mut r_bytes) = (0, 0);
    let mut digest_us = 0;
    for _ in 0..rounds {
        store::reset(&mut task.h, &mut task.memo, usize::MAX);
        let since = Instant::now();
        let out = substitute(&mut task, &mut d, &all, lv, 1_000 * scale);
        subst_us += since.elapsed().as_micros();
        s_bytes += store::used(&task.h);
        let since = Instant::now();
        s = fold(s, digest_all(&out));
        digest_us += since.elapsed().as_micros();

        store::reset(&mut task.h, &mut task.memo, usize::MAX);
        let since = Instant::now();
        let out = reduce(&mut task, &mut d, &all, lv, 30_000 * scale);
        reduce_us += since.elapsed().as_micros();
        r_bytes += store::used(&task.h);
        let since = Instant::now();
        r = fold(r, digest_all(&out));
        digest_us += since.elapsed().as_micros();

        store::reset(&mut task.h, &mut task.memo, usize::MAX);
        let since = Instant::now();
        let out = compare_levels(&mut task, &mut d, 3_000_000 * scale, &mut seen);
        level_us += since.elapsed().as_micros();
        l = fold(l, digest_all(&out));
    }
    eprintln!("time subst {}", subst_us);
    eprintln!("time reduce {}", reduce_us);
    eprintln!("time levels {}", level_us);
    eprintln!("time digest {}", digest_us);
    report("all", all_from);
    println!("subst {s:016x} bytes {s_bytes}");
    println!("reduce {r:016x} bytes {r_bytes}");
    println!("levels {l:016x} {seen:016x}");
    println!("steps {} {}", lasting.adv.spent, task.adv.spent);
}

pub fn run() {
    let mut args = std::env::args().skip(1);
    let rounds: usize = args.next().map_or(2, |a| a.parse().unwrap());
    let scale: usize = args.next().map_or(1, |a| a.parse().unwrap());
    let deep = std::thread::Builder::new().stack_size(1 << 29);
    deep.spawn(move || work(rounds, scale))
        .expect("a thread")
        .join()
        .expect("no panic");
}
