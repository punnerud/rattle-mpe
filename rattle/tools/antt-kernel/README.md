# antt-kernel (experimental)

A trial of AnTT's kernel written in Rattle. **Nothing here is verified**, nothing checks a proof with it, and AnTT
does not use it.

It is translated from `antt/kernels/proved` (Copyright 2026 Anthropic PBC, Apache-2.0; see `antt/LICENSE` and
`antt/NOTICE.md`), in Rattle's [Rust dialect](../../tests/dialect/README.md): the files are `.rs` files, with the
same names, to be compared line by line. The Lean proof of the original says nothing about this copy.

## What is here

| | from | changed |
|---|---|---|
| `store/` | `store/src/` | `pool.rs`: a slot isn't `repr(packed)`, which Rattle lacks. The tests (below) |
| `kernel/{tag,machine,level,env,open_text}.rs` | `kernel/src/` | nothing |
| `kernel/{lib,knot}.rs` | the same | only the translated modules |
| `kernel/advice/mod.rs` | the same | only what those modules call. A refusal ends the process (below) |

Not translated: evaluation, conversion, checking, loading, the driver. `knot.rs` ties evaluation and conversion to
nearly all of the kernel, so they come together or not at all.

## Refusals

The original says no, or that it met a limit, by unwinding, and catches it at its door. A panic in Rattle aborts, so
`advice::stop` here exits the process with the kind (100 + kind, 200 + limit). The store's "full" and "no room" abort.
A kernel that goes on after a no would have `want`, `no!` and `stop` return a `Result`.

## Running it

With the released `rattle-mpe` 2026.12.30 (Homebrew), on an Apple silicon Mac:

    ./test.sh WORK                 # the store's tests, baseline generator
    ./test.sh WORK --native-o3     # the same at -O3 (as an ordinary program: `build -O3` has no --tests)
    rattle-mac bench/rattle.crates -o w-o3w --native-o3 --whole-program
    bench/rust.sh OUT              # the same workload over the original crates: OUT/w-mimalloc, OUT/w-system
    python3 -I bench/times.py 9 rust=OUT/w-mimalloc rattle=w-o3w

The tests are the original's. All that run on a Mac pass at both levels (12; the one for Linux's `ulimit` does not).
Three that caught a panic are `#[should_panic]`, so they no longer check what was left after it. The kernel modules
have no tests of their own; `bench/workload.rs` prints digests of its results, which are the same from rustc and from
Rattle (baseline, -O3, -O3 whole).

## Speed (30 December 2026, M3 Pro, a loaded machine with a fan limit)

Medians of 9 runs of the workload; both check overflow and bounds. Cycles and instructions vary less than time here.

| build | time, s | cycles, 1e9 | instructions, 1e9 |
|---|---|---|---|
| Rust, AnTT's release profile, mimalloc | 1.94 | 4.05 | 8.45 |
| the same, system allocator | 2.05 | 4.04 | 8.35 |
| Rattle -O3 | 3.22 | 6.47 | 18.0 |
| Rattle -O3 --whole-program | 2.87 | 5.91 | 16.9 |

Rattle's baseline generator took about 100 times as long as Rust (one run, 202 s). The allocator makes no
difference to Rust here: nodes lie in arenas of the store's own.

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
