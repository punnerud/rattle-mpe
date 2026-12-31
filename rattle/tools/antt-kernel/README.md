# antt-kernel (experimental)

A trial of AnTT's kernel written in Rattle. **Nothing here is verified**, nothing checks a proof with it, and AnTT
does not use it.

It is translated from `antt/kernels/proved` (Copyright 2026 Anthropic PBC, Apache-2.0; see `antt/LICENSE` and
`antt/NOTICE.md`), in Rattle's [Rust dialect](../../tests/dialect/README.md): the files are `.rs` files, with the
same names, to be compared line by line. The Lean proof of the original says nothing about this copy.

## What is here

All of the proved kernel and its driver: 19,619 lines of Rust without the tests. A refusal is a value here, where
the original unwinds, so many lines differ from the original: **4,105 only in one of five mechanical kinds, and 195
otherwise** (245 lines are added). `bench/changes.py` prints both per file, and with `-v` every line of the second
sort: it takes the five kinds out of both texts and compares what is left.

The mechanical kinds. The first four say nothing of what the code does (rustc's and Rattle's type checks force them:
a call that can refuse can't be used as its value without `?`); the fifth changes a crash into a refusal:

| kind | where |
|---|---|
| `?` after a call that can refuse | every file of `store/` and `kernel/` that refuses, and `driver/` |
| `May<X>` for `X` in a return type (`May` for none) | the same |
| `Ok(..)` around the value, `Ok(())` at the end, the `;` that the line before then takes | the same |
| `use store::May;`, or `May, Stop` in a list of imports | the same |
| `sure!(..)` for `assert!(..)`, `broken!()` for `panic!()`: 139 and 7 places | `kernel/` (see Refusals) |

Everything else that differs:

| kind | files | change |
|---|---|---|
| a place that refuses | `store/{raw,hint,pool}.rs`, `kernel/advice/`, `kernel/{wire,bind,lib,machine}.rs` | `stop(..)`, `refuse(..)`, `full()`, `no_room()` and `unwrap_or_else(.. stop ..)` are `return Err(..)` or `ok_or(..)?` |
| the mechanism | `store/stop.rs` (new), `store/{lib,raw,hint}.rs`, `kernel/advice/mod.rs`, `kernel/{lib,knot}.rs` | one `Stop` for `Stop`, `Full` and `NoRoom`; `stop`, `refuse`, `full`, `no_room` are gone; `no!` returns; a knot call returns `May` |
| a closure that can refuse is a loop | `kernel/advice/{code,cof,data}.rs` | `all`, `for_each`, `map`, `retain`, `entry().or_insert_with` in the same order; `Cof::has_all` is one such loop; `any`'s closure returns `May` |
| the door | `driver/lib.rs`, `driver/census.rs` | `Said` is made from a `Stop`; the locks, `hand`, `machine` and `loader` return `May`; `census` returns `May<Census>` (the original's unwinds out of it) |
| the grammar and the books | `driver/grammar.rs`, `driver/books.rs` | a fault is `Stop::No(kind)` and not the bare kind, since a limit met in the walk is an error of the same function; `Info::unless` passes a limit on |
| Rattle lacks it | `store/pool.rs` | a slot isn't `repr(packed)` |
| | `kernel/advice/door.rs` | a page is made by `array::from_fn`: no `Box<[X; N]>` from a `Vec` |
| | `driver/lib.rs` | `Kernel::open` doesn't try whether overflow panics (it does, always) |
| | `wide/lib.rs`, `wide/big.rs` | `BigUint` is written for the trial |
| the original panics and catches it | `kernel/wire.rs`, `kernel/data.rs` | a number that doesn't fit in 64 bits, and a constructor number past the declaration's last, are refused (`Stop::Broke`) |
| for the tests | `store/pool.rs`, `driver/share.rs` | under `cfg(test)` only: a shard that finds no address space, and the count of heaps |

## Refusals

The original says no, or that it met a limit, by unwinding, and catches it at its door. A panic in Rattle aborts, so
here every function that can refuse returns `May<X> = Result<X, Stop>` (829 of 1,357 functions of the store and the
kernel: every allocation can meet a limit, and work is counted everywhere). The frames that a refusal passes drop
what they own, as the original's unwinding does. One difference is left: Rust poisons a `Mutex` whose guard is
unwound past, and `?` doesn't. The door ignores the poison everywhere but on the session's table, where it also keeps
its own flag `torn`, so the answers are the same.

A first form of the trial left by `longjmp` through a C shim, and left three things held. Each has a test now that
meets a limit there (`./test.sh`):

- inside `admit::commit` the table and a loader stayed locked: `a_limit_inside_commit_leaves_no_lock_held`;
- inside `pool::share` a shard stayed locked: `a_limit_inside_share_leaves_no_shard_locked`;
- a refusal that left a whole exchange kept the hand's shares and loader: the end of the first test, and
  `a_refusal_that_leaves_an_exchange_gives_back_its_hand`.

### Where the original panics and this refuses

The original's door catches a panic and answers "broke" (for `BindSort` and `BindOp`, "invalid signature"). A panic in
Rattle ends the process, so these panics are refusals here (`Stop::Broke`) with the same answer. **In the code they
look like differences from the original, and they aren't differences in what is answered:**

| the original panics | here |
|---|---|
| an `assert!` in a function that can refuse (139 places in `kernel/`) | `sure!` |
| a `_ => panic!()` arm in such a function (7 places) | `broken!()` |
| `kernel/wire.rs`: "attempt to multiply with overflow" on a number that doesn't fit in 64 bits | `grown` checks |
| `kernel/data.rs` `point`: a constructor number past the declaration's last (panics in the store's `kid`) | `sure!` before `kid` |

Of 10,000 bent files (seed 20261231) the original panics on 278: 274 on the overflow, 3 on an `assert!` in
`kernel/bind.rs`, 1 on the constructor number. The `assert!`s and arms in functions that can't refuse, and in the
store, are left. **This does not show that no panic is reachable**: an index out of range or an overflowing sum
anywhere else still ends the process. The bent frames found none here, which rules out no others.

Why `Result` and not a flag that each loop looks at: after a refusal, the code of the original relies on not going
on (`want(tag(it) == LIST, ..)` and then `kid(it, 1)`). A flag asks each such place to return early and each loop to
look, and nothing forces either. With `Result` the types force it, and a contract can say "a yes only from `Ok`" one
function at a time.

## Running it

With the released `rattle-mpe` 2026.12.30 (Homebrew), on an Apple silicon Mac:

    ./test.sh WORK                 # the store's tests and the driver's two, baseline generator
    ./test.sh WORK --native-o3     # the same at -O3 (as an ordinary program: `build -O3` has no --tests)
    rattle-mac bench/replay.crates -o replay --native-o3 --whole-program
    bench/rust.sh OUT              # the original crates: OUT/replay, OUT/w-mimalloc, OUT/w-system
    OUT/replay LIST FOLDER         # LIST names record files (bench/replay.rs): write the Rust kernel's answers
    ./replay LIST2                 # LIST2 names those files: compare
    python3 -I bench/bend.py LIST FOLDER 2000    # record files with one frame bent each
    rattle-mac bench/rattle.crates -o w-o3w --native-o3 --whole-program
    python3 -I bench/times.py 9 rust=OUT/w-mimalloc rattle=w-o3w

The record files were made by a copy of `antt/` whose proved door writes each frame and answer to a file
(`antt-core --kernel proved -j 1` over `antt/fixtures/accept` and `reject`). That copy isn't in this tree.

The store's tests that run on a Mac and the two of the driver pass at both levels (15). The kernel modules have no tests
of their own.

## What was checked

All 2,293 fixtures were run through the proved kernel of the Rust build, and what it was sent was replayed. The
Rattle build (-O3, whole program) gives **the same answer to every one of 2.12 million frames, byte for byte**: yes,
no or limit, the kind, the cost and what was read. So does a second Rust build from the recorded files.

- The kernel says yes to all of 1,012 `accept` fixtures (and to 104 more that `antt-core` then turns away for their
  axioms), and refuses 978 `reject` fixtures. The other 199 `reject` fixtures are stopped by the front end and never
  get a refusal from any kernel.
- **Bent frames**, which no front end sends: recorded files with one frame bent (a byte up, down, flipped, replaced
  or swapped, the end cut, a frame sent twice; `bench/bend.py`, seeded). 10,000 files of 9.25 million frames (seed
  20261231, 31 December) get the Rust build's answers from the Rattle -O3 build, byte for byte, with no panic;
  9,539 of them hold a refusal. The original panics on 278 of them (see Refusals).
- Of an earlier set of 2,000 bent files, 1,835 go on to a yes on the same kernel after a refusal, and a list with each `reject` file
  between two `accept` files gives the same answers in one process.

## Speed

Both builds check overflow and bounds. "Before" is the first form of the trial (longjmp), "now" has the Results.

**With the Results (31 December, a loaded M3 Pro with a fan limit: read the instructions, not the times).**

| | Rust, mimalloc | Rattle -O3 before | Rattle -O3 now | before / Rust | now / Rust |
|---|---|---|---|---|---|
| replay of 287 record files (5 runs): instructions, 1e9 | 46.3 | 77.3 | 80.2 | 1.67 | 1.73 |
| the same: cycles, 1e9 (median; very noisy) | 17.5 | 30.3 | 32.2 | 1.73 | 1.84 |
| workload (median of 9): instructions, 1e9 | 8.34 | 16.84 | 17.16 | 2.02 | 2.06 |
| the same: cycles, 1e9 | 2.70 | 4.44 | 4.23 | 1.64 | 1.57 |

So the Results cost 2 to 4 % more instructions, and no difference in time that this machine can show.

**Before the Results (30 December, a quiet MacBook Air M1).**

| | Rust, AnTT's release profile, mimalloc | Rattle -O3 --whole-program | Rattle / Rust |
|---|---|---|---|
| replay of 287 fixtures' frames (median of 5): time, s | 3.88 | 5.61 | 1.45 |
| the same: cycles, 1e9 | 12.2 | 17.7 | 1.45 |
| workload (`bench/workload.rs`, median of 9): time, ms | 875 | 1279 | 1.46 |
| the same: cycles, 1e9 | 2.82 | 4.10 | 1.45 |

**Where the rest comes from** (samples of the replay, top of stack, without waiting and I/O): Rattle's shares are
kernel 40 %, store outside interning 27 %, interning 17 %, grammar walk 9 %; rustc's are 35, 17, 19 and 8 %, with 12 %
in the allocator, `memset` and the like. Rustc inlines across these lines, so the groups are only roughly the same
code, and the weight is spread: no one function carries the difference. Two things to look at in the compiler, neither
tried: `grammar::Walk::tagged` stays a call in `walk` (it shows alone in the samples; rustc's build has no such
symbol), and the store's small functions (`is`, `hint::add`, `by_index`, `pool::share`'s closure) show as calls of
their own.

**Compile time.** The Results cost little there too, counted in instructions of `rattle build -O3 --whole-program`:
the replay program 3,056e9 before and 3,353e9 now (+10 %), the workload 615e9 and 647e9 (+5 %). Times on this machine
differ by a factor of five with its load, so none is given.

Rattle -O3 without `--whole-program` takes 1403 ms and 4.48e9 cycles on the workload; Rust with the system allocator
866 ms (the allocator makes no difference: nodes lie in arenas of the store's own). An earlier run on a loaded M3 Pro
with a fan limit gave the same ratios (1.48 and 1.66).

The baseline generator takes 52 s for the workload, 60 times Rust's time (100 times on the loaded M3). It inlines
nothing, so each step of an iterator, each index and each `wrapping_add` is a call, with values copied by a helper
(`rattle_copy`, 12 % of the samples; most of the rest is in small functions of `core`). A loop of `fold` over a slice
takes about 460 instructions an element at baseline, 8 at -O3 and 6 from rustc.

## Properties that contracts would state

None is written. Candidates, in the order in which they would be needed:

- `raw.rs`: every read and write of a node lies inside its arena; `base <= next <= end`; a node reads back as made; a
  link or a cell holds only what was put; no lasting node lies over a task's node; after `reset` no old tree is used.
- `lib.rs`: `mk` gives a tree with that tag, aux and kids; `same` only of equal trees; equal trees of one heap with
  the same marks are one word; a memo row gives back only what was put under its key.
- `level.rs`: `normal` gives a normal form (parameters in order, constant at least each offset) that denotes the input
  level under the substitution; `at_most` holds only if it holds for all values of the parameters.
- `env.rs`: a closure or value denotes the same term as the text in its environment.
- `open_text.rs`: `subst` denotes the substitution of its text; a memo row of it claims the same.
- Refusals: a no or a limit can never be followed by a yes.
