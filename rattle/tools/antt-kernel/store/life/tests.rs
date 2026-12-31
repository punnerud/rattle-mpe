// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The proof leaves out raw.rs, and that equal trees are one word. Both are tested here against plain data.
//! Changed for Rattle: `Full` is a value, and `unwrap` says where none is expected; the test under Linux's `ulimit` is
//! left out (it needs `std::process::Command`).

use crate::*;
use std::collections::{BTreeSet, HashMap};

const STEPS: usize = if cfg!(miri) { 60 } else { 100_000 };

#[test]
fn random_trees_read_back() {
    let mut seed = 1u64;
    let mut below = move |n: usize| {
        seed = seed
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (seed >> 33) as usize % n
    };
    // SAFETY: it is never reset, and it is dropped after the last read.
    let (mut lasting_heap, _) = unsafe { new(true, 0, 1 << 37).unwrap() };
    // SAFETY: each round ends by forgetting its trees.
    let (mut task_heap, mut memo) = unsafe { new(false, 1 << CLO | 1 << 20, 1 << 37).unwrap() };
    let mut all = vec![(none(), BTreeSet::<usize>::new(), 0, false)];
    for round in 0..4 {
        let kept = all.len();
        reset(&mut task_heap, &mut memo, usize::MAX);
        let h = if round == 0 {
            &mut lasting_heap
        } else {
            &mut task_heap
        };
        let (mut made, mut cells) = (Vec::new(), HashMap::new());
        for step in 0..STEPS {
            let t = [BVAR, FVAR, PARAM, NAT, NAT, CLO, 20, 21, 96, 97][below(10)];
            let a = if t == NAT {
                (below(9) as u64) << below(61)
            } else {
                below(if step % 3 == 0 { 200 } else { 3 }) as u64
            };
            let n = if matches!(t, BVAR | PARAM | NAT) {
                0
            } else {
                1 + below(4)
            };
            let (mut kids, mut free, mut names, mut params) = (
                vec![],
                BTreeSet::new(),
                if t == FVAR { a + 1 } else { 0 },
                t == PARAM,
            );
            free.extend((t == BVAR).then_some(a as usize));
            for j in 0..n {
                let reach = all.len().min(1 << below(18));
                let k = &all[all.len() - 1 - below(reach)];
                kids.push(k.0);
                (names, params) = (names.max(k.2), params | k.3);
                if t != CLO || j > 0 {
                    free.extend(
                        k.1.iter()
                            .filter_map(|i| i.checked_sub((t == 97 || t == 96 && j > 0) as usize)),
                    );
                }
            }
            let x = mk(h, t, a, &kids).unwrap();
            assert_eq!(
                (top(x), has_params(x), closed(x), loose(x)),
                (
                    names,
                    params,
                    free.is_empty(),
                    free.last().map_or(0, |i| i + 1)
                )
            );
            assert!(free.range(..64).all(|i| mask(x) >> i & 1 == 1));
            assert!(
                listed(x) == 0
                    || free.is_subset(&(0..listed(x)).map(|k| listed_at(x, k)).collect())
            );
            all.push((x, free, names, params));
            made.push((x, t, a, kids));
            for _ in 0..3 {
                let (kind, cx, at) = (
                    below(2) as u8,
                    all[below(2)].0,
                    all[all.len() - 1 - below(all.len().min(9))].0,
                );
                let was = cells
                    .insert((kind, word(cx), word(at)), word(x))
                    .unwrap_or(word(none()));
                assert_eq!(
                    [
                        word(cell(&memo, kind, cx, at)),
                        word(get(&memo, kind, cx, cx, at, cx))
                    ],
                    [was; 2]
                );
                set_cell(&mut memo, kind, cx, at, x).unwrap();
                put(&mut memo, kind, cx, cx, at, cx, x).unwrap();
            }
            if step % (STEPS / 3) == STEPS / 4 {
                forget(&mut memo);
                cells.clear();
            }
        }
        for (x, t, a, kids) in made {
            assert_eq!((tag(x), aux(x), len(x)), (t, a, kids.len()));
            assert!(
                kids.iter().enumerate().all(|(i, &k)| same(kid(x, i), k))
                    && same(x, mk(h, t, a, &kids).unwrap())
            );
        }
        all.truncate(if round == 0 { usize::MAX } else { kept });
    }
}

/// A heap that shares the pool's nodes.
fn joined(pool: &Pool, draft: bool) -> (Heap, Memo) {
    // SAFETY: the tests keep each heap to their end, and read no tree of a draft after its round.
    unsafe {
        let (mut h, memo) = new(true, 0, 1 << 30).unwrap();
        join(&mut h, pool, draft);
        (h, memo)
    }
}

#[test]
fn a_draft_shares_what_lasts_and_adds_nothing_to_it() {
    let pool = Pool::open().unwrap();
    let ((mut h, _), (mut draft, mut memo)) = (joined(&pool, false), joined(&pool, true));
    let chain = |h: &mut Heap, n| (0..n).fold(none(), |t, k| mk(h, 20, k % 2, &[t, none()]).unwrap());
    for round in 1..4 {
        let lasting = chain(&mut h, 5 * round);
        reset(&mut draft, &mut memo, usize::MAX);
        let [shared, longer] = [0, 2].map(|more| chain(&mut draft, 5 * round + more));
        assert!(same(shared, lasting) && same(kid(kid(longer, 0), 0), lasting));
        assert!(owns(&draft, longer) && !owns(&draft, lasting));
        let again = mk(&mut draft, 20, aux(longer), &[kid(longer, 0), none()]).unwrap();
        let next = chain(&mut h, 5 * round + 1);
        assert!(same(again, longer) && owns(&h, next));
    }
}

#[test]
fn threads_make_equal_trees_as_one_word() {
    let pool = &Pool::open().unwrap();
    let all = std::thread::scope(|s| {
        let work = |k| {
            let (mut h, _) = joined(pool, k == 3);
            let mut words = || {
                let mut made = vec![mk(&mut h, BVAR, 0, &[]).unwrap()];
                for i in 0..STEPS {
                    made.push(mk(&mut h, 20, i as u64 % 2, &[made[i / 2], made[i / 7]]).unwrap());
                }
                Vec::from_iter(made.into_iter().map(word))
            };
            let (first, second) = (words(), words());
            assert!(k == 3 || first == second);
            (first, h)
        };
        [0, 1, 2, 3]
            .map(|k| s.spawn(move || work(k)))
            .map(|it| it.join().expect("no panic"))
    });
    assert!(all[0].0 == all[1].0 && all[0].0 == all[2].0);
}

#[test]
#[should_panic]
fn a_lasting_heap_is_not_reset() {
    // SAFETY: no tree is kept.
    let (mut h, mut memo) = unsafe { new(true, 0, 1 << 20).unwrap() };
    reset(&mut h, &mut memo, 0);
}

#[test]
fn the_limit_unwinds() {
    // SAFETY: no tree is kept.
    let (mut h, mut memo) = unsafe { new(false, !0, 1 << 37).unwrap() };
    reset(&mut h, &mut memo, 1 << 12);
    let end = (0..1 << 12).try_fold(none(), |t, _| mk(&mut h, 20, 0, &[t]));
    assert!(matches!(end, Err(Stop::Full)) && used(&h) <= 1 << 12);
}

/// Its pages past the first 16 MiB went back to the system.
#[test]
#[cfg_attr(miri, ignore = "it takes too long")]
fn a_heap_that_gave_memory_back_holds_new_trees() {
    // SAFETY: no tree is read after a reset.
    let (mut h, mut memo) = unsafe { new(false, !0, 1 << 37).unwrap() };
    for round in 0..4 {
        let top = (0..1 << 20).fold(none(), |t, k| mk(&mut h, 20, k ^ round, &[t, t]).unwrap());
        assert!(used(&h) > 1 << 25);
        let end = (0..1 << 20).rev().fold(top, |t, k| {
            assert!(aux(t) == k ^ round && same(kid(t, 0), kid(t, 1)));
            kid(t, 0)
        });
        assert!(same(end, none()));
        reset(&mut h, &mut memo, usize::MAX);
        assert!(used(&h) == 0);
    }
}

/// Written for the trial: a limit met in `pool::share`, where the trial's `longjmp` left the shard locked. The `?` that
/// leaves it frees the shard, so the same node is made after it (else this does not end).
#[test]
fn a_limit_inside_share_leaves_no_shard_locked() {
    use std::sync::atomic::Ordering::Relaxed;
    let pool = Pool::open().unwrap();
    let (mut h, _) = joined(&pool, false);
    crate::pool::NO_ADDRESSES.store(true, Relaxed);
    let refused = mk(&mut h, 20, 7, &[none()]);
    crate::pool::NO_ADDRESSES.store(false, Relaxed);
    assert!(matches!(refused, Err(Stop::NoRoom)));
    let made = mk(&mut h, 20, 7, &[none()]).unwrap();
    assert!(aux(made) == 7 && same(made, mk(&mut h, 20, 7, &[none()]).unwrap()));
}
