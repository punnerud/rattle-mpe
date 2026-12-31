# raw.rs: what a proof would have to say

A plan, not a proof. Nothing here is verified. `raw.rs` has 418 lines without comments, and holds the store's nodes
in mapped memory.

## The invariant

An arena is one mapping. A heap holds one; a `T` is a word, and a node's word holds its address.

1. **Bounds.** `base <= next <= end <= base + size`, `limit <= most`, `base .. base + size` is mapped, readable and
   writable and owned by the arena alone, and `base + size` is below 2^48 (an address fits in a word).
2. **Nodes.** The arena owns a finite set of made nodes, each with its parts (tag, flags, aux, top, weight, kids, mask,
   loose, list). Their regions are disjoint and below `next`. A FULL node is `p[-before] .. p[3 + n]`. A SHORT node
   begins 12 bytes before the last node's end: it owns `p+12 .. p+8(3+n)` only, and never reads what is before (its aux
   and top are 0 by the bits, and its link is the half word at `p+12`).
3. **Words.** A word with a node bit is the word that made some node of this arena, or of a lasting arena that outlives
   every reader. Its bits say which words the node has, so `read(t, k)` for the `k` that the callers choose is inside
   the node. Every kid of a node is such a word or a leaf.
4. **Reads back as made.** For a made node, `tag`, `aux`, `len`, `kid`, `mask`, `loose`, `listed` give the parts.
   This is what `level.rs` and the rest of the kernel need, and it is the premise of `level-proof/store`.
5. **Links and cells.** A link is 0 or a made node; a cell holds 0 or what `set_cell` put under the node's key. Cells
   are used only between `from` and `to`, and none at or above `clean` has been written.
6. **Lasting over task.** No lasting node has a task's node as a kid. The code already checks this with `assert!`.
7. **Epochs.** After `reset` or the arena's drop, no word made before is read again.

## Unsafe functions and what each asks

| function | asks | checked by |
|---|---|---|
| `reserve` | no node of the arena is read after `reset` or its drop | nothing |
| `store::new` (life.rs) | the same, of the heap | nothing |
| `store::join` (life.rs) | a heap that is no draft outlasts all use of the pool | nothing |

The promise of `reserve` is used by two *safe* functions, `reset` and `drop`, and by `read` and `write`, which follow
any word. So in a proof the obligation can't stay at `reserve`: `reset` needs it as a precondition, and every reader
needs the right to read. Inside the file the other `unsafe` blocks are `mmap`, `munmap` (twice), `madvise` (twice) and
the four accesses `read`, `write`, `read_half`, `write_half`. The driver's two callers (`driver/lib.rs`) carry the
promise up to the kernel's tasks, where nothing states it either.

## What Rattle gives, and what it doesn't

Given:

- Separation logic with raw pointers, by hand (`docs/BY_HAND.md`): `points`, `room`, `raw_bytes`, fractional and shared
  points, `Formula` in contracts, `requires*`/`ensures*`.
- Pages: `core::operations::map_pages`, `unmap_pages`, `remap_pages`, with proved rules, and `heap/specs/Mapping.antt`'s
  `mapping p size` (as `heap::mapping` uses them).
- Ghost fields (propositions) on a struct, models, and `std::cell::Seen` snapshots.

Missing, each found by reading, not tried:

- **A pointer from a number.** `read` is `((t.0 >> 16) as *const u64)`. The proof generator has "a cast from a number to a
  raw pointer" in its unsupported list (`compiler/proving/proof-terms/README.md`). The core operation is
  `with_addr(pointer, address)`, which needs a pointer of the arena at hand, and `T` carries none. So either every
  reader takes the arena (a change of signature through the whole kernel), or the logic gets exposed provenance.
- **The right to read lives nowhere.** `T` is `Copy` with no lifetime, so no `&` carries the arena's shared points. It
  needs a ghost token or invariant that every reader holds and `reset` takes back: a change to the signatures of `tag`,
  `aux`, `kid` and of their callers, or a `T<'a>` in all 19,000 lines.
- **Mapping at an address.** An arena grows in place by `mmap` with a hint and fails if the system moves it, and uses
  `madvise`. The core operations have neither. As foreign functions their contracts are axioms, and the verdict says so;
  on `map_pages` alone the arena can't grow in place.
- **A tree as a clause's value.** `level-proof` reads a `T` through three functions that it leaves unspecified, since a
  word alone doesn't say which tree it is. With the real store they depend on the heap's epoch.

## Size

A guess from the sizes of by-hand proofs in the library, not from work on this file: each of the roughly 25 functions that
touch memory needs a stepped proof of its MIR, at 10 to 30 lines of proof per line of code, plus the invariant and its
lemmas (nodes, disjointness, epochs): **6,000 to 12,000 lines of AnTT for 418 lines of code**, before `pool.rs` (nodes
shared between threads), `lib.rs` (hash-consing and the memo) and `hint.rs`. The changes to signatures that the two
points above ask for come first; without them the statement "a node reads back as made" can't be written for all
callers.
