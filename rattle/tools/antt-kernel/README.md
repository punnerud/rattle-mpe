# antt-kernel (experimental)

A trial of AnTT's kernel written in Rattle. **Nothing here is verified**, nothing checks a proof with it, and AnTT
does not use it.

It is translated from `antt/kernels/proved` (Copyright 2026 Anthropic PBC, Apache-2.0; see `antt/LICENSE` and
`antt/NOTICE.md`), in Rattle's [Rust dialect](../../tests/dialect/README.md): the files are `.rs` files, with the
same names, to be compared line by line. The Lean proof of the original says nothing about this copy.

## What is here

All of the proved kernel and its driver: 19,653 lines of Rust without the tests, of which **50 lines of the original
are changed or gone**. This table is what a reader must trust beyond the original.

| file | from | change |
|---|---|---|
| `kernel/`, `store/`, `driver/`, `wide/` | `kernel/src/`, `store/src/`, `src/`, `wide/src/` | only those below |
| `store/pool.rs` | the same | a slot isn't `repr(packed)`, which Rattle lacks |
| `store/raw.rs`, `store/hint.rs`, `store/lib.rs` | the same | `Full` and `NoRoom` leave by `catch::unwind`, not `resume_unwind` |
| `kernel/advice/mod.rs` | the same | `stop` leaves by `catch::unwind` |
| `kernel/advice/door.rs` | the same | a page is made by `array::from_fn`: no `Box<[X; N]>` from a `Vec` in Rattle |
| `kernel/wire.rs` | the same | a number that doesn't fit in 64 bits is refused by a check; the original panics on overflow and its door catches it |
| `kernel/bind.rs` | the same | the same for one `assert!` |
| `driver/lib.rs` | `src/lib.rs` | `within` is over `catch::within`; `Kernel::open` no longer tries whether overflow panics (it does, always, in Rattle) |
| `wide/lib.rs` | the same | `BigUint` is `wide/big.rs` |
| `wide/big.rs`, `store/catch.rs`, `unwind/shim.c` | written for the trial | plain big numbers; `catch_unwind` over `setjmp`/`longjmp` |
| `store/*/tests.rs` | the same | they catch `Full` with `catch::within`; the one that caught a panic is `#[should_panic]`; the one for Linux's `ulimit` is gone |

## Refusals

The original says no, or that it met a limit, by unwinding, and catches it at its door. A panic in Rattle aborts, so
here `unwind/shim.c` jumps with `longjmp`. This is a stand-in for the trial and can't be the form with contracts: it
is C and leaves Rattle's rules. That form returns a `Result`.

- No `drop` of a frame that is jumped over runs. Memory leaks, and a lock that such a frame held stays held, where
  Rust's unwinding frees it (and poisons it). So nothing may be used after a refusal that a jumped-over frame owned or
  lent. The replay below goes on with the same kernel after each refusal; that it gives the same answers is a test,
  not an argument. Three places where it can matter, none reached by the tests here: a limit met inside
  `admit::commit` or `admit::shelve` leaves the session's table and a loader locked, so the next use of them hangs
  (Rust marks the table torn and answers with the limit of memory); one met in `pool::share` leaves a shard locked;
  and a refusal that leaves a whole exchange keeps the hand's loader and heap shares counted as in use.
- The shim leans on the insides of Rattle 2026.12.30 on arm64 macOS: while a call into C runs, a flag is set in the
  word at `x20`, and a jump over a C frame has to clear it or the program panics.
- **A panic that the original catches stops this program.** Two places that hostile bytes reach are made explicit (above).
  Any other panic is a crash, not a refusal.

## Running it

With the released `rattle-mpe` 2026.12.30 (Homebrew), on an Apple silicon Mac:

    ./test.sh WORK                 # the store's tests, baseline generator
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

The store's tests that run on a Mac pass at both levels (12). The kernel modules have no tests of their own.

## What was checked

All 2,293 fixtures were run through the proved kernel of the Rust build, and what it was sent was replayed. The
Rattle build (-O3, whole program) gives **the same answer to every one of 2.12 million frames, byte for byte**: yes,
no or limit, the kind, the cost and what was read. So does a second Rust build from the recorded files.

- The kernel says yes to all of 1,012 `accept` fixtures (and to 104 more that `antt-core` then turns away for their
  axioms), and refuses 978 `reject` fixtures. The other 199 `reject` fixtures are stopped by the front end and never
  get a refusal from any kernel.
- **Bent frames**, which no front end sends: 2,000 recorded files with one frame bent (a byte up, down, flipped,
  replaced or swapped, the end cut, a frame sent twice; `bench/bend.py`, seeded). 1,850 are refused by the kernel
  (465 with a kind, 21 kinds; 1,385 as no frame); all 2,000 get the Rust build's answers. 119 of them are refused in
  Rust only because it catches a panic (118 overflows in the wire's number reader, one `assert!` in `bind.rs`); those
  two places are the explicit refusals in the table. Other panics that hostile bytes may reach are not ruled out.
- 1,835 of the bent files go on to a yes on the same kernel after a refusal, and a list with each `reject` file
  between two `accept` files gives the same answers in one process.

## Speed (30 December 2026)

On a quiet MacBook Air M1; both builds check overflow and bounds.

| | Rust, AnTT's release profile, mimalloc | Rattle -O3 --whole-program | Rattle / Rust |
|---|---|---|---|
| replay of 287 fixtures' frames (median of 5): time, s | 3.88 | 5.61 | 1.45 |
| the same: cycles, 1e9 | 12.2 | 17.7 | 1.45 |
| workload (`bench/workload.rs`, median of 9): time, ms | 875 | 1279 | 1.46 |
| the same: cycles, 1e9 | 2.82 | 4.10 | 1.45 |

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
