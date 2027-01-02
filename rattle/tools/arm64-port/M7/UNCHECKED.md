# Theorems that aren't checked on ARM64

These crates have code and rest on a file that the port changes, and no `prove.py` checks their theorem for ARM64. The original's theorem
about the same crate is for x86-64, where our checks run it. The right column says what isn't known on ARM64 because of it. It is written
from each crate's own description. The work belongs to [M7.8](../../../docs/STATUS.md).

`ci_proofs.py unchecked` fails if such a crate isn't named here, or if one that is named has got its check.

## Premises that the checked theorems take

The theorems of the compiler's crates that are checked here, `mac_objects`' among them, take two kinds of premises. One is
about hidden fields of library types: the reader of a type's private fields, and proofs that it agrees with what the type owns.
The other is about imports: each says that its functions meet their contracts where the functions that it uses from other
crates meet theirs (`CrateIsProved contents imports exports`). Until 29 December 2026 only the first was named here. Both are about
the compiler, not about the program that it compiles.

[`verdict.py`](../../../compiler/backend/arm64/verdict.py) meets them for the crates below `mac_objects`, and for all crates that
the three ARM64 scripts prove (`mac_followed` and `chosen`, so `mac_quick`, `mac_optimized` and
`arm64_darwin` are among them), with the original's verdict over an empty program that depends on them.
**What that says is limited, as the original's is:** the verdict checks that every premise of every crate theorem below its root
is met; its own statement is about an empty `main`, it names no export, and the crate theorems keep their premises.
Modules left out stay left out.

It has two more roots, over the front end and then over the front end and the prover, with the driver, the crates of the
command line that rest on no file left out, and `link_versions`. They are the only ARM64 check of the theorems of `driver`,
`cli`, `prover` and `link_versions`, so those four are checked only where part `verdicts` of ci-proofs runs, as it does in every run with part `shared`. **That last
verdict assumes what the foreign functions of `antt` promise** (`--axiom antt`, the axiom that the original's `cli/rattle` has
in its build file). Neither of the two is a verdict over the compiler.

**The verdict over the prover has not been accepted yet.** Until 1 January 2027 the compiler refused its command. The
original takes `--axiom` for foreign code only with `--image`, and writes an x86-64 executable. Here `verdict --mir` also
takes it for x86_64-linux: the same check and the same list of axioms, with no code and no file of MIR.

Still not discharged: the premises for the compiler as a whole, `cli/rattle`. Its `backend/build` needs modules of
`specializing` that give an x86-64 executable and are left out here (`linked_exec`, `verdict_exec`, `whole`), `beside` speaks of
an x86-64 process on Linux, and the theory about `asm fn`s that `assembled` rests on is x86-64's.

## C of ours in a user's Mac program (29 December 2026)

Libraries that a program links (libSystem, and C of its own) are not ours and aren't meant here. What is left of ours:

- **A program that is Rattle only** (plain, `-O3`, `--dev`, threads or not): none.
- **A program that calls C, or that C calls:** none. The builds stop if `shim.c` or `threads.c` would be linked, and
  `entry.c` is gone: a program that links foreign objects starts at `_rattle_darwin_main`, written words that the link
  adds (`link --c-entry`, `c_entry` in `runtime/specs/Darwin.antt`). What is proved of such words ends at the runtime's start,
  at the chip's level only (`hands_start` in `darwin/lemmas/CEntry.antt`, about a list of words of its own, which no lemma
  ties to those that the link adds; it takes assumption 25 of `compiler/backend/arm64/darwin/README.md`, about
  `_NSGetEnviron`). **No end theorem speaks of such a program.**
- **What the link adds for such a program** (`with_hosted_macos_runtime`, codegen). Its contract says, on arm64 macOS:
  the objects given are kept, in order, before the added ones, and the last added object defines `_hosted_main` with the
  written words (`RunsMain`, `hosted/specs/Entry.antt`: a frame, the pthread key, the first thread's record, the call of
  the crate's `main`, C's `exit`). Before it in that object are the key's word and `_lend`, `_take_back`,
  `_adopt_thread`, `_borrowed_size` and `_end_thread_here`, each with its written words (`AreEnterDefinitions`; how much
  room they reserve isn't said there). That object imports the drop of the thread locals, the crate's `main` and the
  C functions that `called_in_c` names, and nothing else. One of the added objects defines the runtime's start, and that
  start calls `_hosted_main` (`IsStartOf`, `runtime/specs/Made.antt`); `ids` and `holes` there are those of the statics
  that the start fills, and that they are those of the crates' copies is not known. **Not said:** what else the added
  objects define, and what the runtime's three import, among them `_run_thread`, `_enter`, `_call_c`, `_end_thread`,
  `_spawn` and the calls of libc; that the other definitions of the runtime are as `IsMacRuntime` has them (the moved
  `_spawn` and `exit_group` aren't); the limits of the tables' code. No theorem says what these words do when run, and
  nothing is said of C's code, and that `ld` resolves the symbols of our object and of C's as intended is
  assumed. That no other definition has one of these names is no part of this contract:
  the layout that the Mach-O writer makes first refuses a symbol defined twice (`IsLayoutOf`, `link/specs/Internal/
  Layout.antt`). Of the object that the Mach-O writer writes, `IsMachObject` (`macho/specs/Object.antt`) says: its flags
  are 0, so `ld` keeps each section in one piece; what no reference of an item's code names is in `__text` as the item
  has it; and a branch (`b`, `bl` or conditional) to an item of `__text` holds the distance, with no relocation there. So a
  call within our own code keeps its target. **It doesn't say** what the other references become: their relocations, the
  symbols, or the pointers in statics. The writer refuses, as a fault in the compiler, code whose references change a byte
  twice or are listed out of order: that no part of the compiler makes such code is checked at each build, not proved. With `link --panic-function`,
  `hosted::panic_in_c` replaces the runtime's panic routine after that function has returned: the contract doesn't speak
  of the objects so changed.
- **Where `ld` starts such a program** (`with_macos_c_entry`, codegen). Its contract says: the objects given are kept, and
  one more is added whose one definition, `_rattle_darwin_main`, is the words of `c_entry` (`runtime/specs/Darwin.antt`:
  they call `_NSGetEnviron` and go on to the runtime's start), with the imports of those two. **Not said:** that `cli`
  calls it when it should, what `hosted::panic_in_c` changes before it, that `ld` starts the program there, or what these
  words do when run (`darwin/lemmas/CEntry.antt` is about a list of words of its own, which no lemma ties to these).
- **Its threads** are started by the words of `pushed::spawn` (`runtime/src/macos_arm64/pushed.rt`). Proved: that they are
  the words of `pushed_spawn` (`runtime/specs/Darwin.antt`); what the thread that spawns does until it is back at its
  caller (`SpawnAsks.antt`, `SpawnFails.antt`), and what the new thread does to its end (`NewThread.antt`,
  `JoinedThread.antt`), each on premises about the calls of C (`darwin/README.md`). **Not proved:** that macOS meets
  them, and no theorem about a whole program uses these: `spawn_from_run` and the theorem about threads are about
  `spawn_itself` of a Rattle-only program.
- **A library** (`library.sh`, and `rattle-build` for cargo) is outside the claim of M7.6:
  `tools/rattle-mac/library/start.c`; a dylib also has an object from `rattle link --pin-object` (tested, not proved); with `--catch-panics` also `catch.c`,
  `catch.s` and a generated `stubs.s`. None is proved. **With `--catch-panics`, `catch.c`, `catch.s` and the generated
  stubs are our unproved code, and the lemmas of `panic.o` don't describe that build**: its object's panic routine and
  imports are changed. The Python package builds with it unless `catch_panics=False`. Unproved code of ours in it: that `rattle_library_init` finds the
  other Rattle libraries of the process and starts them (a dyld callback and a list, in `start.c`).
  The panic routine, and how a library's runtime is started, waited for, parked and finished, are written words
  (`panic.o`, `link --panic-object`), with lemmas (`darwin/lemmas/LibraryPanic.antt` and `LibraryStart.antt`). **What
  isn't stated of them:**
  - **Every lemma is of one thread's own steps.** Shared words may hold anything at each call that blocks. No theorem
    says that at most one thread makes the start thread, that a thread which reads a state other than "not started" also
    sees the error that was stored before it, or that a waiter is always woken. The words are written for that (`SWPAL`;
    `STR` of the error before `STLR` of the state; `DMB ISH` after the load; `__ulock_wait2` compares the value), and
    the tests run it, but nothing proves it.
  - **The claim is three lemmas, joined by hand.** `opens` ends before the `SWPAL`, `swaps` is that one access,
    `loses` and `wins` go on from the word after it. The joint takes for granted that nothing but this thread changes its
    registers and its frame between them. What other threads may do there: change the once word before the access
    (`swaps` is for whatever it holds) and the state and error words at any time (read only later). No lemma says that
    the thread which got 0 is the only one that did.
  - **A run of the wait needn't end.** `runs_rounds` says for every `n` that it has returned or made `n` rounds.
  - **What C's functions do is a premise**, `pthread_create`, `pthread_detach`, `__ulock_wait2`, `__ulock_wake`,
    `_NSGetArgc`, `_NSGetArgv`, `_NSGetEnviron`, `memcpy`, `dladdr`, `strnlen`, `strerror`, `writev` and
    `rattle_build_start` among them: each comes back as a function does.
  - **What is printed isn't stated**, by the panic nor by a start that fails; tests compare it.
  - **The entry of a failed or finished start is in pieces**: `reports` and `skips` end where `publishes` begins. They
    aren't one lemma.
  - **The GOT.** `panic` and `finish` hand `dladdr` their own address, which the object asks for through the GOT; that
    `ld` makes `ADRP` and `ADD` of it, as the lemmas have it, is tested (`check.sh`), not proved. The shared words are
    reached by `ADRP` and `ADD` as written.
  - That the built object has these words, except where the linker fills them in, is tested (`routine_words.py`), not
    proved. `darwin/threads.c` and `darwin/shim.c` are no longer in a library.
- **`build.sh --o3` and `--unproved-o3`** (LLVM) are outside the claim: `tools/variant-b-llvm/rt/rt.c`, `sys_darwin.c`, a
  generated `.sys.c` and `darwin/shim.c`, and LLVM itself. That route alone still links `shim.c`.
- The C files of `darwin/` stay in the tree: the runtime of the older encoder, which the compiler's own binary has, names
  them.

## Threads and Quick's and O3's code: no step of its own is missing

Read from the statements, not run. A pass's `Refinement` (`codegen/optimizing/run/specs/Run.antt`) is one sequential run, with
memory equal at calls. It is a middle step, not what is claimed of a function.

- The refinement is applied under the rights that MIR has so far. `held_at`
  (`codegen/common/interface/specs/Lowered.antt`) makes an address writable where `is_writable memory touched` holds, readable
  where `may_read` does, and otherwise unmapped, and `explains` in `codegen/common/refinement/lemmas/Following.antt` holds for
  any rights that include these.
- `touched` is what MIR has accessed since it last synchronized: at a call, an atomic, a fence, a thread local or a cast from an
  integer to a pointer. `is_writable` is the thread's own memory, or bytes that MIR has written since then, and `is_readable`
  adds those that it has accessed, read-only blocks and the image (`refinement/function/src/Operations.antt`).
- So the code may add a load only of a byte that MIR has accessed, and add and undo a store only where MIR has written. Another
  thread that conflicted would race, and a verified program has no race (`refinement/function/src/Simulation.antt`).
- The result for a function is `Simulation`, which is what `Implements` asks, for O3 and for Quick
  (`codegen/quick/stages/specs/Stages.antt`, `RunsDirectly`). The original's `ThreadsAreCorrect`
  (`refinement/threads/src/Theorem.antt`) takes `Implements` of each function and a safe source.
- On ARM64 the chain is `arm64_implements` and `follows` (`compiler/backend/arm64/theorems`), then
  `compiler/backend/arm64/order`. Its premise is what the linked objects hold, whichever generator wrote it.

For a whole Mac program on one thread the way is there for the baseline's build, for Quick's and for `-O3`'s
(`mac_program_follows`, `mac_quick_program_follows`, `mac_optimized_program_follows`).

With threads there is an end theorem for Quick's (`--dev`) build (`mac_quick_threads_follow`,
`build/mac/followed/lemmas/QuickThreaded.antt`), and it says two things of two programs. That no run has a race
(`never_races`), that the process follows the program (`InSource.follows`), and what the threads wrote and read, are said
of the program that the quick stage made, not of the source that was verified. Of the source it says what is seen: at
each moment at which something is shown of the process, some run of the verified source shows the same
(`shown_of_source`). It assumes protected places, as a plain build's theorem does.

With threads there is an end theorem for `-O3`'s build (`mac_optimized_threads_follow`,
`build/mac/followed/lemmas/ThreadedOptimized.antt`), and it says two things of two programs. That no run has a race
(`never_races`), that the process follows the program (`InSource.follows`), and what the threads wrote and read, are said
of the program that the passes made, not of the source that was verified. Of the source it says what is seen: at each
moment at which something is shown of the process, some run of the verified source shows the same (`shown_of_source`).
The build's line says "yes" of a program with threads by the theorem of its mode, and "in part", with the names, where the
objects' code refers to a call without a stand-in: each thread is followed up to its first call of one. The line and the
search for the names are unproved driver code.

## The atomic words and thread starts of a program that Quick builds

`M5-quick/compare-std.py --atomic` checks that each atomic function of `atomic.rt` has the word of its operation, which lemmas of
`compiler/backend/arm64` are about for one thread (named there). A `--dev` program without threads is covered by
`mac_quick_program_follows`, one with threads by `mac_quick_threads_follow` (above). Until 28 December 2026 `--prove-atomics` also matched an
object's words against the models of `M7-fetch-add`, `M7-rmw-sync` and `M7-arm-events`. Those are the words of the older encoder,
which can't link a Mac program any more, so the suites check their models only. What isn't checked for the words of today:

- the slices of a thread's start and of a callback that `M7-arm-events` read (`try_start`, `_spawn` of `threads.c`, the thunk), and
  its events for one built program; the compiler still writes such words. A program that calls C has had another `_spawn`
  since 29 December (above)
- the run of the words of `M7-rmw-sync`'s relay as a native test

## Passes on MIR. These come first, as they change every program

| Crate | What isn't known |
| --- | --- |

The specializer's build side is `specialized`, which is in part, below. The other passes are checked by `quick/prove.py`, as what a Mac's `-O3` build rests on. `inlined`, `recurred`, `pruned`,
`one_thread` and `rewrite_theory` are checked in part: their theorems that join a pass to an x86-64 executable are left out
(`compiler/backend/arm64/quick/left_out.tsv`). What the passes keep for a Mac program is said by `mac_objects`' theorem.

## The build

| Crate | What isn't known |
| --- | --- |
| `backend` | that the stages put together, from a program's MIR to its executable, give an executable of that program. Its statement is about an x86-64 process on Linux |
| `beside`, `assembled` | what a program with code from outside MIR, such as an `asm fn`, does |
| `objects` | only that its functions meet their contracts. It serves builds with no verdict, and the original says that no theorem covers the code it writes |

## Commands

| Crate | What isn't known |
| --- | --- |
| `rattle` | that the command's own functions meet their contracts when they run on ARM64. What is proved of a program is checked by AnTT, not by these |

## Theory

| Crate | What isn't known |
| --- | --- |
| `assembly_theory`, `x64_routines`, `x64_assembly` | nothing that an ARM64 program uses today: they are about `asm fn`s of x86-64, and a program with one is refused for ARM64. If ARM64 gets them, `x64_assembly` needs its theorem |
| `x64_performs`, `x86_processor`, `linux` | that what these say of x86-64's processor and of a process on Linux still holds with our `x64`, whose arithmetic on floats gives ARM64's NaN and not x86's. None of `prove.py`'s three lists for ARM64 reads them |

## Assumed of macOS: what a start orders (widened 27 December)

`pthread_create_starts` in `arm64/order/specs/Graph.antt`, which every theorem about threads rests on.

- **Old:** what the caller did before a granted `pthread_create` is ordered before everything that the new thread does.
- **New:** and before everything that the threads do that the new one starts, and so on (`Descends`). And no thread started itself
  through others (`IsFormed.starts_end`).
- **Assumed of macOS alone, for every granted call however the thread came to it.** The thread is handed over through locks in
  the kernel, and what a thread did before it releases a lock is ordered before what the one that acquires it does afterwards.
  libpthread itself relies on this: it writes the new thread's routine and argument with plain stores, and the new thread reads them
  with plain loads. Our `DMB ISH` before the call is no part of the reason: the edge is used of runs that may have jumped past it.
- **Why we believe it (it isn't proved):** `pthread_create` synchronizes with the new thread's start (POSIX.1-2017 XBD 4.12, C11 7.26.5.1), and C11's
  happens-before is transitive (5.1.2.4). A thread is created before it runs.
- **Not traced:** the acquire on the core that picks up the child, and whether the shipped macOS matches the published source.
- **Why it had to change:** a thread that started another with no access of its own before (one that jumped past the `DMB ISH` of
  a start) passed nothing on. So a run in which the first thread reads what only a grandchild stores, and starts the child that way
  because it read it, was allowed (`thin_air_refused` in `order/lemmas/Example.antt`). No run in turns has it.

## Assumed of the processor and of thread start: only finitely much is before anything (endless runs, 28 December)

`FinitelyBefore` in `arm64/order/lemmas/Stages.antt`, a premise of the theorems about endless runs with threads
(`Forever.endless_none_is_bad`, `EndlessRun.endless_theorem`). It takes the place of `Graph.FinitelyMuch`, which it implies
(`finitely_much`). A run that ends has it of itself (`finite_before`).

- **It says:** for every event there is a bound on the numbers of all that are before it, in any chain of: an earlier event of the
  same thread, the store that a load reads, and a step before a start that led to the thread, also through threads that did nothing.
- **It is stronger than before.** `FinitelyMuch` follows a start from the thread that made it and no further back (`Rests`).
- **Why:** a thread that jumped past the `DMB ISH` of a start can start a child that starts a grandchild with no access in between.
  What the first thread did is then not before the grandchild's events in `FinitelyMuch`'s sense, though `Ob` orders it so
  (`pthread_create_starts` takes `Descends`). Threads T1, T2, ... can each make a bad step, and before that load what a grandchild of
  the next one stored, through such an idle child that the next one starts after its bad step. Every event then has finitely much
  before it in the old sense, and no stage of the run that has a bad step has finitely many threads: the bad steps explain each
  other without end. The run is by reading, not written out in AnTT.
- **It is assumed.** True of every execution of a machine: all of those happened before the event, in time. Nothing proves it from
  Arm's model. It speaks of the graph and its starts alone, not of barriers or of our code.
- **Met by** a run that goes on for ever in which a thread starts a thread (`spins_before` in `order/lemmas/Endless.antt`).

## Assumed of the processor, too much until 28 December: a dependency by the other half of STP

`HasWordsDependencies` (`arm64/order/lemmas/ByWords.antt`) and `HasDependencies` (`Followed.antt`) ask the graph for a dependency wherever
the words carry a load to a plain store, also through the thread's own memory.

- **Assumed too much,** since 24 December (`628d2a10f`, `471c5c923`): that a load which reads a byte that some *step* of the thread stored
  got what *any access* of that step stored. `LDP` and `STP` have two. So `LDR x1,[x0]; STP x1,x2,[sp]; LDR x3,[sp,#8]; STR x3,[x4]` was
  given a dependency from the first load to the last store, by the half that stores X1, though X3 is what X2 was. Arm has none, and may
  do the last store first. No graph of such a run met the premise, so the theorems that take it, `mac_threads_follow` among them, said
  nothing of that run.
- **Now:** the access whose value is followed has the byte that the load reads (`ReadsOwn`, `Followed.Keeps`, `RunReadsOwn`). It asks less
  of the processor. `lemmas/Slots.antt` has the four words: a way by the step (`by_its_step`), none by the access
  (`not_by_its_access`), and still one with `LDR x3,[sp]`, which reads what X1 was (`same_slot`).
- **How `STP` is cut into accesses** (`Parts`) isn't computed from the word: whoever applies a theorem chooses it, run by run. A real run
  meets the premise with each register in an access of its own, and a coarser cut asks more of the graph than Arm gives.

## Assumed of the processor and of macOS: dependencies across a call (added 28 December)

`HasCrossingDependencies` in `arm64/order/lemmas/Crossing.antt`, asked of the graph beside `HasWordsDependencies`. The theorem about
threads takes it of each run as two premises, by who promises it: `HasProcessorCrossing` (what is decided and the store are both the
program's instructions: Arm's dependency-ordered-before) and `HasSystemCrossing` (the store is the kernel's, or what is decided is
what a call takes: macOS).

- **Old:** the graph has a dependency from a load to a later plain store of its thread where the words carry it there, and no call that
  maps or unmaps lies between the two (`ByWords`). Across such a call the program's barriers order them.
- **New:** also, where what the load gives decides the way that the thread takes, an address or a size, with no such call between the load
  and that, the graph has a dependency from the load to every store of the thread from there on: the program's and the kernel's own,
  plain or atomic. Nothing that a call computes carries a dependency, and a stored value none but as before.
- **Why it had to change:** a run that jumps into the stub of the mapping call, past its `DMB ISH`, had no order from the load that sent
  it there to what it stores afterwards. So a second thread could store the stub's address only because it saw that store, the kernel's
  own included, and the first thread could load it and jump there: no run in turns has it, and Arm forbids it. An address does the same
  as a branch: a load decides where a store goes, and the thread reads that place back and jumps by what it finds.
- **Why it's true of the processor:** Arm's `ctrl; [Exp & W]` and `addr; [Exp & M]; po; [Exp & W]` (`aarch64hwreqs.cat`, `dob`) hold for
  every store later in program order, whatever stands between.
- **Assumed of the kernel's own stores:** the exception entry is later in program order on the same thread, and a thread that moves to
  another core does so under the kernel's locks.
- **Assumed of a new page's zeros,** which may have been written beforehand on another core: nobody *sees* them at the new address before
  the way or the address is settled, since the page table's entry that shows them is written after that. Nothing is said of when the bytes
  were written.
- **Assumed of a size** that a call takes from a register, for which Arm has no rule: the kernel branches on it, or forms addresses from
  it, before it stores.
- **Nothing is assumed of the address of an access that touches no byte,** such as that of a `write` or an `mmap` with a size of 0:
  `Needs.by_address` and `Decides.an_address` ask that the access, as this run made it, has a size above 0. The proof that a run can't
  go another way compares the runs only up to such an address, which nothing that the graph asks of a step sees.
- **A compare-exchange** that finds another value may store nothing, and `Needs` doesn't follow that. Nothing more is assumed for it: the
  word after `CASAL` is `DMB ISHLD`, which orders every earlier load before all that is later.
- **A run that keeps its barriers stays allowed** (`fenced_call_allowed` in `order/lemmas/Example.antt`), and so do runs in turns, whose
  graphs have every dependency. That without the order it is refused is what `never_from_nothing` and `circle_with_one` there show.

## No run jumps past our barriers (`order/lemmas/Turned.antt`, `Forever.antt`): what it takes (28 December)

`Turned.none_is_bad` (runs that end) and `Forever.endless_none_is_bad` (runs that go on) say: if the words run in turns make no bad
step, a run that Arm allows makes none. `bad` isn't said there, and nothing uses the theorems yet: that `bad` means a jump past our
barriers is the glue's to show.

- **Assumed of the processor and of xnu:** `HasCrossingDependencies` (above), `HasWordsDependencies`, the model's rules, and for runs
  that go on `FinitelyBefore` (above). The kernel's barriers around calls are asked of no more than steps after no bad step.
- **Shown of our code since 29 December** (`darwin/lemmas/NeverBad.antt`, of the words of a build that passed the check of its
  text): no run makes the bad step, so a thread comes to the start of a thread over the `DMB ISH` and `BL` of `spawn`
  (`to_call`, `to_link`).
- **`quiet_runs` and `never` are asked of turns in the order of the starts** (`Starts`, `order/lemmas/Dropped.antt`), over pieces
  with one empty one more at each start, and two more premises say what starts a thread (`start_asked`, `all_started`). Before 28
  December they were asked of all turns, where a new thread loads before its parent has stored, so both theorems said nothing of a
  program that hands data to a new thread.
- **Tearing of `LDP` and `STP`:** nothing says that two registers are stored or loaded as one. The pieces of the run that is given are
  chosen by whoever applies the theorem, each single-copy atomic (`one_load`, `one_store`); the run that the proof builds cuts plain
  accesses into bytes, and that it is allowed is proved.
- **Runs that meet all the premises** (`order/lemmas/Witness.antt`, `WitnessCalls.antt`, `WitnessUnmap.antt`,
  `WitnessThreads.antt`, `WitnessEndless.antt`): one thread that spills a pair and copies a word of it, also with the
  `STP` cut per register; one thread that maps a page, stores to it and writes it out; one thread that maps a page,
  stores to it, loads it, swaps it with `CASAL` and `DMB ISHLD` behind, unmaps it and maps one again with the mapping
  call, which it stores to and loads; two threads, where the first stores a word and starts the second, which loads it;
  and the same two threads where the second loads it for ever, which meets all premises of `endless_none_is_bad`. One
  run makes a bad step and meets all but `never`. All are runs in turns, so with every dependency and nothing out of
  order. In those with two threads and the one that unmaps, `bad` has the shape that the glue asks (into a call's stub
  or its `BL` from elsewhere, with two threads also a protected routine) and no step of the run is bad; in the one with
  `write` `bad` is empty. **None of these runs hands a mapping to another thread**, to use or to unmap.
  `WitnessHandover.antt` has a whole graph, formed and allowed, of a run in which a second thread gets the page that the first
  unmapped; it shows nothing of the other premises, and `Mapped.new_page_on_arm64` has no graph of its own two threads. No endless
  run maps or unmaps, and in the endless one only one thread goes on. Wrong variants (`order/tests/check.py`): sizes asked of every
  word; each of the two examples with threads without the barrier in front of the call, the first also without the
  second thread's start; the endless one with slot 0 for every event of no thread; and the one that unmaps without the
  barrier in front of `munmap` or of the mapping call, or without `DMB ISHLD`.
- **`mprotect`, `read` and `write` aren't calls to these theorems:** `calls` holds of the steps that map and unmap alone, so
  `barred_before` and `barred_after` ask for no barrier around the three: `order` asks none there, and nothing is said of a jump
  past a barrier for them. No run with `read` or `mprotect` meets the premises. Their accesses are still in the graph: a plain
  load (`write`) or plain stores (`read`, `mprotect`) of the calling thread at the call's place in program order (`sends`, `fills`
  and `closes` in `Calls`; not the kernel's in `by_system`). So a thread that writes a buffer and one whose `write` reads it race
  unless a release and an acquire lie between. That the kernel's own copy is ordered so is assumed of macOS.
- **The slots of events of no thread in an endless run.** `FinitelyBefore` counts an earlier event of the same thread, and the
  first values are all of thread 0. With one slot for all of them, a run with infinitely many of them would have infinitely many
  before each. The example gives each its number as its slot. A graph with a first value for finitely many bytes needs neither.
- **A premise shut out every call but mapping (mended 28 December).** The kernel's sizes were asked of every word, and `to_create`,
  `to_write` and the other such words have the small kernel's. Now of page words alone (`PageSizes`; `Witness.calls_admitted`).

## The calls that threads make (`CallsReach`)

`arm64/darwin/lemmas/Reached.antt` (`calls_reach`) gives `CallsReach` for all nine words that stand for a call of libSystem
from an import: `mmap`, `mprotect`, `munmap`, `pthread_create`, `write`, `read`, `write$NOCANCEL` (the report of a panic),
the three of wait, wake and yield, and the mapping call, with their arguments and the room below SP (`Strict.antt`). It
also gives it for fifteen calls by name that touch no memory: `close`, `lseek`, `fsync`, `ftruncate`, `flock`, `dup2`,
`fchmod`, `fchown`, `fchdir`, `socket`, `listen`, `shutdown`, `kqueue`, `getpid` and `getuid`, with the room below SP and,
where the row has a test (`flock`, `fchmod`, `socket`), arguments that pass it. `__fcntl` has a word of its own, below.

**Calls by name that fill one buffer of the caller's: `getentropy`, `clock_gettime` and `pread`.** Its word stores all of the buffer, with any bytes,
whether the call succeeds or fails (the row asks nothing of the bytes then), and that store is an access of the calling
thread: a thread that reads or writes a byte of the buffer meanwhile is in a race. The trace has the call and what the
buffer then holds. A null pointer to `getentropy` is no buffer, as the row has it. `clock_gettime`'s buffer is its row's 16 bytes,
whatever the pointer. `pread`'s buffer is the `count` bytes at its pointer, all of which the word may change, and a success is a count of at
most `count`. A `getentropy` of more than 256 bytes, or a `clock_gettime` of a clock above 16, doesn't pass the
row's test, and nothing is said of it. `CallExample.antt` runs the first two. `order/lemmas/FilledByCall.antt` has two threads,
one that fills a byte by `getentropy` and one that loads it: no run in turns has a race where the load comes after a flag
that the first thread releases, and one has where it doesn't. It shows the premises of the theorem of the order (no race,
the barriers) for that code, not an ARM64 run of it, and its flag stands for a lock or a join.

**A call by name that only reads one buffer of the caller's: `pwrite`.** Its word loads the `count` bytes at its pointer,
as `write`'s does, and that load is an access of the calling thread: a thread that writes a byte of the buffer meanwhile
is in a race. It stores nothing. The trace has the call and those bytes, and a success is a count of at most `count`.
`CallExample.antt` runs one. No example with two threads has been made for a buffer that is only read.

**A call by name that reads two buffers of the caller's: `sendto`.** A word has at most one access, so in the model the call
is two words. The first loads the buffer, the second the address (nothing where the pointer is null). Each load is an access
of the calling thread: a thread that writes a byte of one of them meanwhile is in a race. The kernel holds both ranges from
the first word on. The call's two events are told at the first word, with the arguments and the bytes of both ranges.

- **A `sendto` that a run cuts between its two words.** The trace has it, but the bytes of the second range on it are
  claimed of nobody: they are some bytes (those in memory at that turn), and nothing says that the thread loaded them. Its
  reply on the trace is claimed of nobody too. A `sendto` whose thread has a next step is said from the run's loads alone
  (`said_of_loads`, `darwin/lemmas/Sourced.antt`).
- **Silent stretches and threads that aren't named.** That they ask for nothing speaks of the first buffer. A finished
  `sendto` with an empty first buffer also sends nothing of the second (`finished_silent`). A cut one with an empty first
  buffer and a non-empty address may be passed over.
- No order inside the kernel is claimed.

**A call by name that reads one buffer and fills another: `nanosleep`.** Two words in the model too. The first loads the
16 bytes of the time asked (x0), the second stores 16 bytes of time left (x1). The kernel holds both ranges from the first
word on, so no other thread reads or writes the range that it fills while the call is halfway. The bytes of the reply on
the trace are what the store writes. No order inside the kernel is claimed, and nothing is claimed of the reply of a call that
is cut between the two words.

- **A run that is cut between the two words of a `sendto` or a `nanosleep` has the reply on the trace already**: the request and
  the reply are said together, at the word where the call is said.
- **Where macOS leaves x1's 16 bytes unwritten** (a sleep that isn't interrupted), the model has them as a write of any 16
  bytes, among them the ones that were there. That is no weaker: the range is held for the whole call, so no other thread
  can tell.
- **x1 = null.** The table has `nanosleep`'s x1 as a buffer that the call fills, never as null (`gives_struct`), so the
  model fills 16 bytes at address 0, where macOS writes nothing. A kernel call's bytes that are being filled have to be
  loaded as writable or mapped in every run of the original program (`IsSound.fills`,
  `compiler/backend/refinement/threads/src/Runs.antt`), and the theorems ask that of every run. Where address 0 is neither,
  a program that passes null doesn't meet that premise and nothing is concluded of it. No lemma that was found says that
  address 0 is never mapped (the comment at `user_end` in `darwin/specs/Dyld.antt` says that the first page of user space
  isn't), and what the source's semantics does with such a call wasn't traced further. `library/std/macos` always passes a
  non-null x1.

**A call with a buffer that the thread theorem doesn't follow: `recvfrom`.** As `std` passes it, it fills the buffer and the
address and reads and writes the address's size. Nothing is said of a thread that calls it by name. The theorem about
programs without threads covers it as before.

**`__fcntl`, by the command in X1.** One stand-in serves the seven calls that C makes through `fcntl`: `fcntl_getfd`,
`setfd`, `getfl`, `setfl`, `fullfsync` and `dupfd_cloexec` touch no memory, and `fcntl_getpath` (command 50) fills the 1024
bytes at X2, all of them, as `pread`'s buffer is filled. Which row is meant is read from X1's low half (`fcntl_row`,
`darwin/lemmas/CalledByRow.antt`), and what the call reads and writes is that row's, which `Behaves` assumes already. A
command with no row isn't followed, and the source's calls have rows. A program with three threads that duplicate, sync and
ask for the current directory ran in the plain, `-O3` and development builds, each without `--prove`. `fcntl_getfd`,
`setfd`, `getfl` and `setfl` were not among what it ran. A path that two threads touch during `F_GETPATH` is a race as any
buffer the kernel fills is; no wrong variant of that was tried for this call.

**Calls by name that read one buffer: `setsockopt`, `futimens`, `sigprocmask`, `__ioctl`, `bind` and `connect`.** Each has
one stand-in, and the row is read from the registers: `setsockopt`'s from the level and the option (fifteen rows, one for
each option of `std`), `ioctl`'s from the command (`TIOCGETA` fills 72 bytes, `FIONBIO` reads 4). The buffer is one word of
the model, a load or a store of the calling thread. What the row says of macOS is what `Behaves` assumes already. Not
followed: a call whose pointer is null where the row has a buffer of a fixed size (`setsockopt`, `ioctl`), and any option
or command without a row. A program with three threads that makes these calls, and `F_GETFD`, `F_SETFD`, `F_GETFL` and
`F_SETFL`, ran in the plain, `-O3` and development builds.

**Calls by name that fill one buffer: `fstat`, `pipe`, `socketpair` and `proc_pidpath`.** Each has one stand-in, whose
word is a store by the calling thread to all of the buffer: 144 bytes at X1, 8 at X0, 8 at X3, and as many bytes at X1 as
X2's low half says. `proc_pidpath`'s `int` is 0 where it failed, as `Behaves` has it (`zero_answer`): the word tells the thread of
a failure then, and also where the system would answer more than was asked (`is_failed`, `ByShape.antt`). What the row says of macOS is what `Behaves` assumes already. A null pointer is taken as any other address. A wrong variant of the order model has another thread load a filled
buffer without having waited for the call (`FilledByCall`); it is one example for all calls that fill, not one of each.
No program that calls these four was run for this.

**`fcopyfile_data`.** One stand-in for `fcopyfile`, whose word has no access to the program's memory. The stricter kernel takes
only the row's arguments (no state, `COPYFILE_DATA`) as a right call. No program that calls it was run for this.

**`sysconf`** is one function with two questions, so the clause of the calls by name in `CallsReach` and `FitsAt` is split
by which one is asked (`asks_start`). Asked with 58, as `available_parallelism` does, it is a row's call like the others.
Asked with 200, the start's question, its stand-in only returns, and the theorem says at it nothing more than at a yield:
not what the count is, nor that the call succeeds. The stricter kernel takes 200 or what the row allows as a right call.
`IsStarted.comes_back` speaks of `sysconf(200)` only where the thread has room for the call, which assumes less than
before.

**The sockets' `write_vectored`** (a `TcpStream`'s and a `UnixStream`'s, on a Mac) is one `sendto` since it no longer
needs `sendmsg`: several buffers are copied into one, up to 1 MiB, and the rest is a short count; with no memory for the
copy the first buffer goes alone. No theorem speaks of what it sends (it has no contract); `tests/rattle-mac/socket-vectored.sh`
tries it. In an unoptimized build a list of many small buffers is much slower than it was (1024 of 16 bytes: about 1.3 ms
a call, not 0.05 ms); with -O3 it isn't slower. These of std's functions still end in one of the six calls with a list of
buffers, so the theorem about programs with threads doesn't cover a program that uses them: `read_vectored` (of a file, a
pipe, standard input or a socket), `write_vectored` of a file or a pipe, `read_vectored_at`, `write_vectored_at`,
`send_message` and `receive_message`.

**`getattrlistbulk`.** Its stand-in has two words in the model, as `nanosleep`'s has: the first loads the 24 bytes of the
attribute list at X1, and the call's own stores all of the X3 bytes at X2, with any bytes. A null pointer has no access.
No program that calls it was run for this.

**`kevent`, both rows.** One stand-in for the function, with two words in the model; which row is meant is read from X2's
low half, the number of changes. With no change, the first word loads the 16 bytes of the time limit at X5, and the
call's own stores all of the room for events at X3, 32 bytes for each of X4's low half, with any bytes. With changes,
the first word loads the changes at X1 and the call's own has an access of no byte. A null time limit or a null list of
changes has no access. A null pointer to the events is taken as any other address. A success of the form that takes
events is a count of at most the room given, as the row has it (`events_shape`), as `pread`'s is of at most `count`.
`std`'s two calls (`std/src/sys/macos/signals.rt`: one change and no events, and no change with room for one event) are
both followed. No program that calls `kevent` was run for this.

**`getsockname`, `getpeername`, `accept`, `getsockopt` and `poll`.** With these (`getsockopt` is nine names, one per
option), 74 of the 95 names that a build covers were followed by the theorem about programs with threads, and 21 were not (`tests/rattle-mac/followed_names.py`). Each stand-in has three
words in the model: the first loads the 4 bytes of the address's size at X2, the second stores the 128 bytes at X1, with any
bytes (nothing where X1 is null), and the call's own stores the 4 bytes of the size, with any bytes. That macOS writes no byte beyond the 128 and the
4, and reads nothing but the size, is assumed (item 28 of `darwin/README.md`, which also says why the order of the
accesses isn't); no source of Apple's says it. The row accepts only where the size given is 128, as `std` gives it, so a call with another size
is a wrong call: a program with threads is followed only up to it. No program that calls one of them was run for this.
The stored bytes of the second word are known to the proof only through `IsAt`, the invariant of a call that is under way.
`poll`'s stand-in has two words, one that loads its array and its own, which stores it. A `poll` of no entries isn't
covered (the row's test asks for one, as the row lends no array of none; `std` polls one entry), and that macOS touches
nothing but the array is assumed (item 29 of `darwin/README.md`).

**The calls with a path.** `openat` was the first whose path is read by the stand-in: 4097 words, one that takes the call
and one for each byte up to the zero, or 4096. `mkdirat`, `unlinkat`, `fchmodat`, `fchownat` and `chdir` are done the same
way, `chdir` with its path at X0. With them, 80 of the 95 names that a build covers were followed by the theorem about
programs with threads. No program that calls `chdir` was built with `--prove` for this.

**`fstatat`** is the 81st, and 14 names are not followed. It reads a path and fills 144 bytes, and a word has at most one
access, so its stand-in has one word more than the others: after the words that count the path, one loads the whole path,
and the request and the reply are said there; the call's own word only stores the 144 bytes. They are the bytes of the reply
that is on the trace since the word before (`held_loads_whole`, `goes_halfway`, `last_byte`,
`theorems/lemmas/InProcess.antt`). So **a run that is cut between these two words has the reply on the trace already**, with
bytes that no word has stored yet. The path stays held until the call returns: a write by another thread to a byte of it in
that time is a data race in the model (`sends_are_pinned`), so the theorem about a safe program's runs has none. A part
word's buffer is now said at the word's own index (`run_call`, `said_of_two`, `said_of_loads`); of every other call a word
that says anything is the first (`said_is_first`), so what they say of those is what they said.
**`readlinkat`** is the 82nd, and 13 names are not followed. Its stand-in is `fstatat`'s, with a fill of as many bytes as
the call asks, and its result is a whole register. What is said above of the reply that is on the trace before a byte is
stored, and of the path that stays held, is true of it too. `std::fs::read_link` and, at a link, `canonicalize` call it.
For the four after `openat`, one program whose thread calls each of them by its name in `std::os::macos` was built with
`--prove` on 30 December: at `-O3` and `--baseline` the build said "covered by the theorem: yes", and it ran. The same
with `std::fs::create_dir` and `remove_file` was covered "in part", up to the first call of `fstatat`. There is no kernel
like the one below for the four, and `guarded_alone.py` has asked the M3 alone about their names. That macOS reads no byte of the path after its first zero, and writes nothing of the
program's, is assumed (item 30 of `darwin/README.md`); it was read in Apple's published kernel and not run. A write by
another thread to a byte of the path up to the zero during the call is a data race in the model, so the theorem about a
safe program's runs has none; this is how a path that changes between the scan and the call is ruled out. One program
was built and run for this, on 30 December: a thread that opens `/dev/null` by `File::open` and drops it
(`__openat` is among its imports). With `--prove`, by a compiler of this tree, at `-O3` and `--baseline`, the verdict
held and the build said "covered by the theorem: yes". No AnTT term applies a theorem about threads to that program:
what is particular to it is checked by the build and the verdict, and `CallsReach`, `FitsAt` and `IsLowPath` are not
premises of the end theorems but proved inside them for every built program.
That what is assumed of macOS about `openat` can be true is shown by the kernel of `darwin/lemmas/Behaved.antt`, which
meets `Behaves`: on a memory that holds "/dev/null" and its zero it serves the call, reads those ten bytes, fills nothing,
and may give a descriptor or `ENOENT` (`openat_reads_the_path`, `openat_opens`, `openat_finds_no_file`). The row asks for
`O_NOCTTY`, as for every `open`.

**The calls with two paths** (`renameatx_np`, `renameat`, `linkat` and `symlinkat`) and **`sysconf`** are followed too, which
leaves 8 of the 95 names: `utimensat`, `recvfrom`, `writev`, `readv`, `sendmsg`, `preadv`, `pwritev` and `recvmsg`. Each
two-path call's stand-in reads both paths, one word for each byte, and the kernel holds both while it has the call. The
stand-in has 8195 words: for each path a word that sets a pair of counting registers and one for each of 4096 bytes (X116
and X117 for the first, X118 and X119 for the second), then a word that loads the first path whole, where the request and
the reply are said, and the call's own, which loads the second whole. A word has at most one access, so the two can't be
loaded by one. So **a run that is cut between these two words has the reply on the trace already**, with a request whose
second path no word has loaded whole yet. Both paths are held from their first word to the call's own. The scan lemmas are
stated once for a path's segment of words (`segment_pair`, `segment_register`, `segment_index` in `order/lemmas/Calls.antt`)
and the calls with one path go through the same ones. Both paths may be one buffer: the example in
`darwin/lemmas/Behaved.antt` renames "/dev/null" to itself, reads it twice, fills nothing, and may succeed or give `ENOENT`
(`renameat_reads_both_paths`, `renameat_succeeds`, `renameat_finds_no_file`); it is of `renameat` alone. That
macOS reads of the program's memory nothing but the two paths, each up to its first zero, and writes nothing, is assumed (item
30 of `darwin/README.md`, which says what was tried on a Mac). That the five have addresses of their own in libSystem is item 31.

**What the theorem about a safe program doesn't say at a word of a path.** Two of its statements about a step at a word of
a call with more than one, `rest_is` and `finished_silent` (`InSource`, `darwin/lemmas/Sourced.antt`), ask something of
the word. `finished_silent` asks that it isn't one of a path (`scans_path (part_call word) ≡ false`). `rest_is` asks
`loads_later`: that it isn't a word that counts a path, which holds of the word that loads the first of two paths whole,
where `rest_is` says that the second path's bytes are what the call's own word loads. Of a step at one of the other words
of a path it is then not said that the bytes of a later buffer are what the next step loads, nor, where the step asks for
nothing, that its call sends nothing. None of these calls is `write` or `read`, so what the theorem says is on the trace
is as before. Whoever applies the statements supplies the premise; it holds at every step of a program that reads no path.

**What is left out, and of which theorem.** A call of 0 bytes whose pointer is neither null nor 1, the address of an empty
slice: `getentropy`, `pread` and `pwrite`. (An empty Rust slice is followed, and for `getentropy` `NULL` too.) Their rows lend no
such buffer, so they find no transfer there, and `Behaves` assumes nothing of it (`is_covered`). The same for a `sendto` whose
buffer is of 0 bytes with a pointer other than 1, or whose address is of 0 bytes with a pointer that is neither null nor 1
(`lends_sendto`, `darwin/lemmas/NamedServing.antt`). And for a `bind` or a `connect` whose address is of 0 bytes with a
pointer that is neither null nor 1 (`lends_bind`, `lends_connect`); `std` never makes one (`Socket::bind` and `try_connect`
refuse an address of 0 bytes). And for a `proc_pidpath` of no bytes at a pointer other than 1 (`lends_proc_pidpath`).
And for a `readlinkat` into no bytes at a pointer other than 1 (`lends_readlinkat`), which no program makes: every
buffer of a source program may be lent (`IsReading.lends`, `runtime/theory/lemmas/SystemCalls.antt`). And for a `getattrlistbulk` with a
buffer of no bytes at a pointer that is neither null nor 1 (`lends_getattrlistbulk`): a program with threads is followed only
up to a call of `getattrlistbulk` with an empty buffer at another address than 1 or null. And for a `kevent` that is
given no change but a pointer to a list of changes that isn't null, or room for no event (`lends_kevent_changes`,
`lends_kevent_events`): a program with threads is followed only up to such a call, which `std` never makes. A `kevent`
with no change and room for no event, used as a sleep, is one of them.

- **The theorem about programs with threads** follows a run of a program that makes such a call up to the call, and says
  nothing of what comes after it.
- **The theorem about programs without threads** covers it as before: it speaks of a call only where the row finds the
  transfer (`does_covered_row`).
- **The line "covered by the theorem: yes"** is given only to a program that asks for no thread (`only_covered`, where
  `spawns` is `false`), so it speaks of the second theorem alone and promises nothing that the first leaves out. It
  couldn't see such a call: the pointer and the size are known only when the program runs.

What it takes, and what the theorem about threads has of it from
the build:

- **Assumed of macOS (`dyld` and libSystem): `GuardedAlone`** (`arm64/darwin/specs/Spoken.antt`). `dyld` gives sixty-four functions
  that the proofs need to have alone (`mmap`, `mprotect`, `munmap`, `pthread_create`, `write`, `read`, `__ulock_wait2`,
  `__ulock_wake`, `sched_yield`, `_kernelrpc_mach_vm_map_trap`, `write$NOCANCEL`, the fifteen calls by name above, `getentropy`, `clock_gettime`, `pread`, `pwrite`, `sendto`, `nanosleep`, `__fcntl`, `setsockopt`, `futimens`, `sigprocmask`, `__ioctl`, `bind`, `connect`, `fstat`, `pipe`, `socketpair`, `proc_pidpath`, `fcopyfile`, `getattrlistbulk`, `kevent`, `getsockname`, `getpeername`, `accept`, `getsockopt`, `poll`, `__openat`, `mkdirat`, `unlinkat`, `fchmodat`, `fchownat`, `chdir`, `fstatat`, `readlinkat`, `renameatx_np`, `renameat`, `linkat`, `symlinkat` and `sysconf`) and our `mapping_place` addresses of their own, apart from
  those of the other functions that the proofs ask about. Not of every name: macOS exports `__mprotect` at `mprotect`'s
  address. `arm64/darwin/tests/guarded_alone.py` asks a Mac's `dlsym`, in the `hardware` job. It passed on macOS 26 (M3 and
  M1, ten names; `write$NOCANCEL`, the eleventh, on the M3 with macOS 26.7.2 alone; macOS 26.7.1 on the M1, with its Python 3.9).
  The fifteen calls by name were asked by `dlsym` on 28 December, on macOS 26.7.2 (M3) and 26.7.1 (M1): none shares its
  address with a name that the proofs ask about. `getsockname`, `getpeername` and `accept` were asked on 30 December, on
  macOS 26 on the M3 and the M1, with every name that the proofs ask about: none shares its address. (`accept` has the
  address of `__accept`, which isn't asked about. `__openat`, `mkdirat`, `unlinkat`, `fchmodat`, `fchownat`, `chdir` and `fstatat` were asked on 30 December on the M3 alone. `renameatx_np`, `renameat`, `linkat` and `symlinkat` were asked on 31
  December, with every name, on the M3 and the M1: none shares its address.) (The six from `setsockopt` to `connect`, and `fstat`, `pipe`, `socketpair`, `proc_pidpath` and `fcopyfile`, were asked on 29
  December, on macOS 26 on the M3 alone.) `getentropy`, `clock_gettime`, `pread` and `pwrite` were asked on 29 December, on macOS 26.7.2 (M3) and
  26.7.1 (M1), with the same answer. (`close$NOCANCEL` and `fsync$NOCANCEL` have addresses in common with
  `__close_nocancel` and `__fsync_nocancel`, which aren't asked about.) **macOS 13 and 14 haven't been tried.** The script passed on macOS 15.8.3, on GitHub's `macos-15` runner (job `hardware` of run 53148061201, commit 555d1fc3c): 87 of 87 names found, none of the 64 guarded names sharing its address. The last five of the list are item 31 of `darwin/README.md`. A library put in front of
  libSystem (`DYLD_INSERT_LIBRARIES`) isn't covered. `mapping_place` is a place of the model's own, which no Mac can be asked
  about.
- **Assumed of macOS, by the theorem about threads alone: `ExitAlone`** (`arm64/darwin/specs/Spoken.antt`). The places
  that the image protects with threads are libSystem's functions of every name that the proofs ask about but `exit`, which
  the start jumps to through a register, and `exit`'s address is assumed to be no other such name's. A theorem without
  threads doesn't take it. `guarded_alone.py` asks it: it passed on 28 December on macOS 26.7.2 (M3) and 26.7.1 (M1),
  86 of 86 names found, and on 1 January on macOS 15.8.3 (the run above), 87 of 87. macOS 13 and 14 haven't been tried.
- **Assumed of macOS: the kernel is asked for nothing at the first instruction of `OSAtomicAdd32`** (`IsNowhere.shows_nothing`
  with `adds_zero`, `arm64/darwin/specs/MacAssumed.antt`; `MacQuiet`, which only the theorem about threads takes). On macOS
  26.7.2 the function is `LDADDL`, `ADD`, `RET`: no `SVC`. That is what this macOS does and no promise; `guarded_alone.py`
  reads its instructions up to the `RET`, so that an update that puts an `SVC` or a branch there is seen.
- `StandApart` follows from it (`BuiltApart.stand_apart`). `outside` and `computes_none` are proved for the images of
  `MacLayouts`; `computes_none` only for a program with no C of its own.
- `ImportStub` of each word: `BuiltStubs.antt` proves it of a linked program for the four of a thread's start and end.
  `NamedLinked.named_stub` gives it for the stub of any C function of a linked program, and `CallPlaces.linked_calls_reach`
  applies it to all nine, which the theorem about threads takes for a built program's words (`words_given.to_system`).
- `strict_is_sound`: the source's safety for a second kernel, which answers a wrong call with something no sound thread gets.
  `IsDarwin`, `HasThreads`, `IsReporting`, `IsAssumedBeyond`, `Behaves` and `IsStarted` are proved to hold of it
  (`Strict.antt`). `IsStartWith` isn't shown for it.

## The theorem of threads (`source_theorem`)

No program meets all its premises. Some are only ours (the original has no separate words model, so it takes none of them),
and are still left to the reader: `to_system` (the stubs above), how a run is cut into accesses and what is known of it,
`asked : FromRun`, `all_started` and `starts_as`. `FromRun`'s control-flow fields and `starts_as` don't follow from
a run alone: that takes an induction along the turns, which isn't designed. A theorem of threads says nothing of memory's bytes
out of use, the pages that `mprotect` has closed among them (`IsOut`), so none takes a premise about what a closing stores.

Assumed (`all_started`): no thread runs the program's words except the first and those that a granted `pthread_create` of the
run started. Not covered: a program whose own C code (or a C library it links) starts threads that call back into Rattle, gives
libdispatch a callback into it, or installs a signal handler that runs Rattle code (a handler interrupts a thread at any step,
which the thread model hasn't).

Assumed (`starts_ready`): the registers that each thread number begins with have SP aligned to 16 with libSystem's room
below. It is assumed for every thread number, started or not. For a started thread it is macOS's: `pthread_create` with
default attributes, as the runtime calls it, starts the thread with SP aligned and that room below, at the child that
`asked_for` names. For a number that never starts it is met by whoever chooses `start`. `HasThreads.begins` and
`new_stack_has_room` say the same of the kernel's children, but nothing ties `start k` to one: only its PC and X0 are asked
(`asked_for`). Making the theorem ask it of started threads alone means that the looser kernel's answer to
`pthread_create`, which is now given at any registers (`Starting.starting_fits_at`), is given from a step of the run.

**What the theorem says of the run's output** (`InSource.thread_heard`, `unnamed_silent` and `others_silent` in
`arm64/darwin/lemmas/Sourced.antt`). For each thread that the source has a number for, the trace of that number has, in the
thread's order, the calls of `write` and `read` that the thread made in the run: the file, address and size of the registers at the
call, the bytes that the call's own loads read, and the run's answer. A thread without a number asks for no byte. That every
load of those calls read what the turns have there follows from the premises that were there (`no_race`); nothing is added.
`arm64/darwin/lemmas/Written.antt` shows what that promise computes to on a schedule of two threads that write, one in part;
that the theorem's premises can be met by a built program is `guard_turns`', which is not instantiated on that file.

- **Assumed of the word:** that macOS returned that count, and read exactly those bytes (and, of `read`, stored the bytes
  that the process received).
- A call that has begun but isn't finished when the run ends is no step that ran: it isn't counted and isn't on the trace,
  though the system may have written some of its bytes. Of the steps that ran, only calls of length 0 after a thread's last
  turn are left out.
- Not said: the order in which the calls of different threads reach the kernel (below); of a program
  with threads that calls `writev` and the like, nothing (they have no word of this kind). A panic's report has one (below):
  its message is on the trace, under its own name, and isn't counted as output of `write`.
- What is shown of the run's accesses is that every load reads what it read in the real run. The ABA case (a byte written
  twice with the same value between), Arm's order among atomic operations and the kernel's real order between threads are
  not shown.

**The ends of a program with threads and of its threads** (`Sourced.antt`: `exit_status`, `main_return_status`,
`pthread_exit_leaves`, `threads_end_then_main_returns`). From any point of every thread's run, a thread at its call of
`_exit`, or `main`'s thread at C's `exit`, has the process of the source go there and end with the status in X0's low byte,
and a thread at `pthread_exit` is taken out, after which others can end and `main` can return.

- **It says that the source has such a run**, not that macOS ends the process or the thread so: that is the kernel's row
  for each call, as for a program without threads. Nothing is said that another thread got further than the point taken,
  or ended.
- **A premise about the run: the call has the stack room that libSystem needs** (`may_call ... sp`, `MayCall`). The
  theorem about programs without threads has this from the step of the real process that it follows. Here there is a run
  of the words, not a process. `HasThreads.new_stack_has_room` gives the room at the SP that a new thread begins with, and
  nothing says that the run's SP at the call is that one.
- **No concrete run is shown to meet the premises of these lemmas.** A run to the end of a built program is hundreds of
  thousands of steps.

**What `join` gives** (`ShownEnsures.antt`; `MacFollows.threads_shown_ensures`, and `threads_shown_ensures` of
`build/mac/followed` for the `-O3` and `--dev` builds). std's `join` is std's own MIR, a wait on a flag by
`__ulock_wait2` and `__ulock_wake`, verified against its contract; it isn't `pthread_join`. What is concluded of a run is
**`main`'s own verified `ensures`**, of the exit status and the calls shown, where the source shows the run as ended with a
status. A program whose `main` has no `ensures` gets nothing from it, and a contract of `join` reaches the run only as far
as `main`'s proof used it. **Nothing says that a `join` ever returns.** A process that is killed isn't spoken of.

**The order of different threads' calls at the kernel isn't claimed.** What could be said: if a call of one thread happens
before (a release and an acquire of the run) an access that comes before another thread's call, the first call's events come
before the second's on the followed process's trace. Calls that nothing orders, and calls after a thread's last access,
would have no order. That the kernel performs the calls in that order would stay an assumption about macOS.

`StartsAsAsked` is asked only of turns in which each thread runs after the call that starts it (`Starts`, as `no_race` is). Until
2026-12-26 it was asked of every `Allowed` turns, and those let a thread run before its start. What holds of every turns holds of
the gated ones (`starts_gated`), so no program that met the old premise is lost.

## From `dyld` to the source on a Mac

`arm64/darwin/lemmas/Composed.antt`. `start_runs`: every run of a process that has just loaded the file has got to `main`
having shown nothing, or is still in the start, or has ended there, having shown at most a beginning of one of three fixed
texts on file 2. `every_run_from_dyld`: with `named_program_follows_at_main` on top, from `main` on the process does what the
source's `main` says. Both accepted with the proof store, not from nothing.

- **No program meets the premises on the built program**, so `every_run_from_dyld` isn't shown to speak of any.
- **The instance shows the start's premises only** (`arm64/darwin/lemmas/Imaging.antt` meets `StartPremises`): the image
  is made by hand, with the start, a stub for each of the seven functions that it calls, and no program. Its `main` is
  an address where no program lies, no static holds a pointer, and macOS's functions are the example kernel's. It says
  nothing about what `every_run_from_dyld` asks of a built program. Its start is byte for byte the one that
  `runtime::macos_arm64::named_object` writes with the default sizes, seen once by a claim added for one run, not kept.
- **A run may stay in the start for ever**, as far as these theorems know. The original's theorem on x86-64 says more
  (`threads/src/Theorem.antt`: `FollowsSource` from the loader's state, by `Prepares`).
- Requests are counted from `main`: the start's own `mmap` of the main stack isn't taken for the source's.
- Until 2026-12-26 Darwin's spec named `BRK #1` as the trap of an overflow, a word that no built program holds, so no
  built program could meet a premise that asks for it. It now names `BRK #0`, the word of the runtime's overflow routine
  (`overflow_word` in `lemmas/System.antt`); `tests/rattle-mac/overflow_trap.py` runs a built program into it. That
  Darwin ends a process by SIGTRAP at this word is assumed; the test is evidence, not a proof.
- `IsDarwin` says nothing of `BRK #1`, which the default build writes for a function without code (`trap()` in
  `codegen/src/output.rt`, with `over/`'s `trap_bytes`): a run that reaches one is outside the theorem. Codegen omits such a
  function only if it is listed as `thunkless` (`codegen/src/compare.rt`); that no verified program calls one is claimed
  there and in `output.rt`, not shown here. A program has no `breakpoint()` to call: the function of that name in
  `runtime/src/lib.rt` is private, and makes the x86-64 `_overflow`.
- `every_run_from_dyld` speaks of one thread. `threads_chain_from_dyld` (`AtMainThreads.antt`) joins the run from `dyld` with
  the theorem of threads at the `main` that it got to. It takes that theorem's premises, which no program meets, and
  `prepared` over the looser host.

| Premise | Who is to meet it | State |
| --- | --- | --- |
| `is_start` (the start's words) | the runtime crate, of what its Rust makes | not applied to a program |
| the premises `loaded_start`, `linking`, `pointers`, `image_is_there`, settings and bounds writable, `enters`, `code_is_fixed` | our linker | met by the instance only |
| the premises `loaded`, `counts`, `counts_writable`, `writable_is_read`, `sizes_fit` | the loading of the file | met by the instance only |
| the premise `prepared` | our compiler and linker | proved for `MacLayouts`' layouts (`Bridged.built_run_from_dyld`), whose premises no program meets yet |
| the premises `built`, `routines`, `traps`, `keeps`, `room`, `of_macos`, `safe` | as `NamedProgram.antt`'s table | as there |
| the premise `page_routines` (the words of the five routines of pages, waiting and waking, and their calls of libSystem) | `IsMacRuntime.map`, `.unmap`, `.remap`, `.wait`, `.wake` and the link (`NamedLinkedPages.antt`) | proved of a linked program; not yet put into `NamedMade.antt` |
| the premise `has_threads` | macOS | assumed |
| the premise `guards` (`guard = 16384`), `frees` (`freed = freed_on_darwin`) | the host that describes a built program (`MacLayouts.antt`) | `frees` is its definition; `guard` is 0 there for a program without threads, to be changed |
| the premise `page_room` (`HasRoom`) | how `may_call` is chosen | a choice |
| the premises `may`, `may_room` | how `may_call` is chosen, from the room that `dyld` gives | a choice |
| the first process (`IsFresh`) | `dyld` | assumed; that nothing is mapped is how a run is read |
| the premises `is_darwin`, `darwin` | macOS: libSystem's functions that the program calls take and give back what `specs/System.antt`'s rows say, keep SP and the saved registers, and no other word of the program enters the system | assumed |
| the premise `is_started` | macOS: `signal`, `getrlimit`, `sysconf` and `_exit` behave as `specs/StartCalls.antt` says | assumed |
| the premise `closes_pages` | macOS: `mprotect` with no rights closes the pages that it names | assumed |
| the premise `behaves` | macOS: each row's function does what `specs/Behaves.antt` says of it | assumed |
| the premise `assumed` | macOS: what `read`, `write` and a report answer is as `specs/Assumed.antt` says | assumed |

## The theorem about threads at `main` on a Mac

`arm64/darwin/lemmas/AtMainThreads.antt`. `threads_chain_from_dyld`: a run from `dyld`, and, where it gets to `main`, what
`source_theorem` says of the threads from that very `main`. What it takes of where the threads start is made from the start,
so it's no premise. Accepted with the proof store, not from nothing.

- **It says nothing of a run whose `main` has a page above `source.config.stack_size`** (the thread stack size that the
  start has written), and the reader has to show that the run's page isn't above it (`fits`). The same holds of
  `every_run_from_dyld`. Until 2026-12-26 `prepared` and `page <= stack_size` were asked of every state that is
  `AtMainNow`; such a state may hold any page up to 2^40, so no program with a smaller stack could meet them. Found by
  reading, not shown in AnTT. The end form, which isn't in yet, takes the config from the run's own answers.
- **No program meets its premises**, so it isn't shown to speak of any.
- It speaks of runs of the words that take turns, not of every run of a Mac, as `source_theorem` does.

| Premise | Who is to meet it | State |
| --- | --- | --- |
| the start's premises (`is_start`, `loaded_start`, `StartPremises`) | as the table above | as there |
| the premises `source`, `layouts` | our compiler and linker | |
| the premises `built`, `overflows`, `panics`, `exit`, `reports`, `has`, `imports` (the linked program; `linked_but` and `stubs` are had from them) | our compiler and linker | no program is known to meet them |
| the premise `safe` | the user's proof | |
| the premise `prepared` (at the run's own `main`, given `fits`) | our compiler and linker | proved for `MacLayouts`' layouts: `built_threads_from_dyld` and `built_run_from_dyld` (`Bridged.antt`) take premises on the built program instead, which no program meets yet |
| the premise `fits` | the reader, of the run's own `main` | NOT met |
| the premises `word_at`, `is_image`, `none_outside`, `asks`, `calls` | the linker's image and `Chosen.antt` | not applied to a built program |
| the premise `to_system` | `Reached.calls_reach`, from the program's import stubs | not applied; see `CallsReach` above |
| `rows` of the run of threads | the Mac host's table (`mac_rows`) | shown. Until 27 December it asked for Linux's row of `write`, false of the Mac host, so the theorem about a built program with threads said nothing of any run |
| the premises `start`, `parts`, `is_wide`, `ram`, `size` and the run `g`, `r`, `is_run`, `has`, `formed`, `allowed` | the run itself, under Arm's model | the theorem is of every one |
| the premises `start_is`, `same_ram`, `free_is_gone` | whoever takes a run: which run of the words is meant (from `main`'s registers and the process's memory) | met by choosing the run |
| the premises `is_known`, `is_dependency` | the graph of a finite run | no general lemma |
| the premises `checked`, `unfenced` (`HasUnfenced`) and `asked_for` | the image check, and the run | `checked` follows from the writer's own check (`write_guarded`'s contract). `FromRun` is gone: its barriers and the way to a thread's start are proved of a file that passed. `asked_for` says that the run's new thread has the PC and X0 that the call asked for |
| the two premises on dependencies across a call (`HasProcessorCrossing`, `HasSystemCrossing`) | the processor and macOS | assumed, see above |
| the premise `is_clear` | whoever takes a run: the memory above its limit is zero | met by choosing the run |
| the premise `all_started` | macOS: only `pthread_create` starts a thread that runs our words | assumed in effect |
| the premise `starts_ready` | macOS's default attributes for started threads, the chooser of `start` for the others | assumed |

## What the Mac's cli does between the objects and the writer (27 December)

`image::image` (`cli/src/image.rt`) takes the program's objects, puts beside them one object with the stubs of
`runtime::stubs::linked`, and has `macho_image::write` make the file. Its contract gives what the theorem about a Mac program
takes as premises: the writer got the objects that `image` was given and these stubs (`written_is`), the file is linked from
them (`linked_file`), and its values are bytes. The file in the contract is the value that is handed to
`disk::write_executable`, with no conversion after it. This is checked on the x86-64 build: no script checks `cli` for
aarch64-macos (`image.rt` has no `cfg`).

Still trusted, read and not proved:

- **The objects reach `image` as `mac_objects` gave them.** `proved::write_mach_program`, `steps::write_mach_program` and
  `write_mach_image` are `#[unconfined]` and have no contract: an object that one of them dropped or added would not be
  refused.
- **What is written is that file.** `write_mach_image` hands it to `disk::write_executable` for the named file, which writes
  a partial file and renames it. That the bytes reach the disk, and that the file that is started is still that one, is
  trusted.
- **The line "covered by the theorem: yes".** `note_written` prints it after that write has succeeded, from the `covered`
  that `mac_objects` set for the same crates, `main`, limits and settings (an `-O3` build's comes from the same check, of the passes' MIR). `mac_objects` has a
  contract for the value; that this value and this file go with the line, and that its reader has the same file, is trusted.

**For a build that the verdict proves, the original does more on Linux, and the port has no counterpart yet.** There the
command line tool's `executable` ensures that its bytes are built from the verdict's crates, and `write_built` requires that
before it writes them (`cli/rattle/src/proved.rt`). On a Mac, `proved::write_mach_program` and `declared.rt` have no contract:
`mac_objects`, `mac_quick` and `mac_optimized` ensure what the objects hold, `image` ensures what file is made of the objects
that it gets, and nothing that is checked joins the two or says that the file written is that file, for any of the three
levels, with threads or with C. A verdict over the compiler's crates doesn't show this. It is like the original only for its
unverified link (`link_inputs`, which is `#[unconfined]`), and [the threat model](../../../docs/THREAT_MODEL.md) trusts that
code ("The driver").

The covered line also says "no" for a static with the number of the
input's and for a space for tables other than the default: the theorem of the start is of those programs only.

## The start of a Mac program

This isn't a crate without a theorem but a case that the theorem of the start leaves out: a program with thread-locals in its own Mach-O
sections isn't covered. Nothing is said of the thread register at `main`, nor of what `dyld` gives the main thread's variables.

## Calls by name on a Mac

The theorem about a whole program that calls by name (`named_program_follows_at_main`, `arm64/darwin/lemmas/NamedProgram.antt`)
is proved for one thread, under premises that no theorem about a built program meets yet: the table at its head says who
is to meet each. That the runtime's `report` is the 37 words that are proved (`NamedReport.antt`), and the one call
that the link fills in, is shown (`report_agrees`, `report_code` and `has_report` of `NamedWords.antt`), as for a call by
name (`words_agree`, `by_name_code`, `has_named`); that the built file has them there is the link's theorem.
The premise that no run asks for another call or starts a thread (`keeps`) is met for a program that the build says
"macOS calls covered by the theorem: yes" of (`check_covered`, `NamedCovered.antt`). The check is of every function of the program's MIR, those
of `std` included, also functions that `main` can't reach. A program on `std` that starts no thread and makes no
uncovered call gets "yes". That says only that the calls are covered, not that the theorem applies to the built file:
its other premises aren't met yet. A program may ask for pages (`map_pages`, `unmap_pages`, `remap_pages`),
and may wait and wake: the runtime's five routines for these are served (`NamedPages.antt`), and `NamedLinkedPages.antt`
shows that a linked program's words and calls are as they ask.

**Since this, the theorem assumes `HasThreads`** (`specs/Threads.antt`, the text as it was), which is what says that
macOS answers these calls; before, it assumed nothing of them, and the start alone assumes the narrower `ClosesPages`. Of
its fields these are used: `serves_map`, `serves_mapping`, `is_mapped` (`task_self_trap` and the mapping call),
`serves_unmap` (`munmap`), `serves_wait`, `serves_wake_one`, `serves_wake_all`, `serves_yield`, `returns` and
`keeps_stack`. `serves_create`, `is_created` and `begins`, of a new thread, aren't used; `new_stack_has_room`,
`serves_close` and `serves_exit` aren't needed by these five routines either. It is also new that the theorem asks of the
host `guard = 16384` and `freed = freed_on_darwin`, and room on the stack for libSystem (`HasRoom`).

Proved, for the routines that call by name: `report` (`NamedReport.antt`), where libSystem
answers as `IsReportServed` says; `read`, `write` and `exit` whole (`NamedMoves.antt`, `NamedExit.antt` of `arm64/darwin/lemmas`), where libSystem behaves
as `IsDarwin` says and answers as `IsAssumedBeyond` does; and a covered row's call (`NamedRows.antt`), where it behaves
as `Behaves` says and there is room for its function. The theorem of the Darwin wrappers
(`program_follows`) is about a start and routines that the compiler doesn't build. So are the theorems of the programs that
are linked with them in `arm64/darwin/lemmas` (`*Whole.antt`) and those of `arm64/theorems` that rest on `Tabled.antt`: they
speak of programs made by hand, with an earlier runtime, and no program that the compiler builds today is one of them.

`named_program_follows_at_main` takes what is assumed of macOS over its host's kernel, and no theorem gives such a host. The
assumptions are false of macOS for a host that tells failures with Linux's numbers, as `program_follows`'s does (EAGAIN
is 35 on macOS and 11 there). `IsReporting` also needs a host that tells every failed report as `EIO`. Until such a host
is defined, the theorem says nothing about a Mac for a program whose calls can fail.

Left out too:

- Which error a failed `report` had: MIR is told `EIO` for every one.

## What is assumed of `pread` and `pread$NOCANCEL`

- `_pread` has one meaning: its row (`Behaves`), at every count and offset where the row finds its transfer.
- `_pread$NOCANCEL` is assumed for one request alone, with count 0 and offset 0 (`reads_nothing` in `IsDarwin`): it does
  what a `read` with no room of that descriptor does, which MIR's trace calls a `read` (`logic/darwin`, `Pread.antt`).
  This was assumed of `_pread` there, word for word; nothing is assumed of it at other counts or offsets. It is
  libSystem's name for `pread` where the call is no cancellation point, exported and documented nowhere, as
  `write$NOCANCEL` is. `logic/darwin/tests/run.py` asks a Mac: 0 on a file, and -1 on a bad file number (EBADF) and on a
  pipe (ESPIPE). macOS 26.7.2 (M3) and 26.7.1 (M1) answered so; no other release was tried. Only the runtime's empty
  `read` of a program on Linux's table calls it.

## What is assumed of the calls on a list of buffers

`Listed.antt` (the field `listed` of `Behaves`) says what `writev`, `readv`, `sendmsg`, `preadv`, `pwritev` and
`recvmsg` may read and store and what
they return: Linux's description of the list and of the header, with macOS's flags. Sources: `write(2)`, `read(2)`,
`send(2)`, `recv(2)` of macOS 26.7 and XNU at tag `xnu-12377.121.6` (`bsd/kern/sys_generic.c`, `bsd/kern/uipc_syscalls.c`,
`bsd/kern/kern_subr.c`); the Mac that the probes ran on has a later XNU whose source isn't published.
Nothing is said of which bytes go out, of the count beyond what `std`'s contract says, or of a buffer that another
thread changes during the call, of the offset of `preadv` and `pwritev`, or of the values that `recvmsg` stores.

**One assumption is more than a silence: `recvmsg`'s header.** XNU copies all 48 bytes of it back after a success
(`recvmsg_nocancel`), so it stores the pointers and counts too, with the values that it read. `Listed.antt` leaves
that out: it assumes that storing unchanged values can't be seen. The kernel's read of them is in the model, so a
thread that writes them during the call races.

Limits, as for `write`:

- A write to a closed pipe or socket raises `SIGPIPE`. The start ignores it, so the call answers `EPIPE`. A foreign host
  that runs Rattle code without our start isn't covered.
- A write past the file size limit raises `SIGXFSZ`, which nothing ignores: the model has such a call as one that never
  answers.

## What macOS does that no row says

macOS guards some descriptors that its own libraries open. `close` on one, or `dup2` onto one, stops the program. The rows of both
say only what a call that comes back gives.

## `mmap` at an address other than 0 (widened on 28 December 2026)

The row of `mmap` (`logic/darwin/src/Mmap.antt`) asked for address 0. It now also takes another address, a multiple of 16 KiB
that doesn't overflow with the size, with the same flags (`MAP_PRIVATE | MAP_ANON`, no `MAP_FIXED`). This is **more assumed of
xnu**: that such an address is a hint only, and that the call gives pages that were nobody's, or fails. Nothing is assumed of where
they are. The start asks for the main stack at 1 TiB and checks that the answer is above the program; with address 0 macOS often
answered below a library's image, and the library didn't start.

Measured on 28 December on an M3 Pro (macOS 26.7.2) and an M1 (26.7.1): a hint inside a mapping that is there leaves it as it
was, and the new pages are others (`tests/rattle-mac/library/several/hint.c`). 1 TiB was given as asked. A hint from 63 to 448
GiB, which macOS keeps for the GPU, gave 448 GiB. A call at 1 TiB took as long as one at 0, about 0.5 and 1 microsecond.

## What has been accepted by hand on ARM64

No script checks these, so they stay in the tables above. On 25 December 2026 their theorems were accepted on the ARM64 tree
(`over/`), with the proof store (not from nothing), after `beside` was taken out of the dependencies for the trial: its source
names what an x86-64 executable is.

- `driver`, `prover`, `link_versions`: whole.

`quick/prove.py` checks `specializing` and `mac_quick`, and `specialized` below them in part: what composes the pass with
an x86-64 executable is left out, and so are `specializing`'s modules that give one (`NOT_CHECKED` in `prove.py`). What
`mac_quick` says of a dev build's objects is in `build/mac/quick/specs/Program.antt`, and what that means for the
program's run in `build/mac/followed/lemmas/Quick.antt`.

The modules left out of `specialized` (`lemmas/Items/Running`, `lemmas/Items/Theorem`, `lemmas/Linking`,
`lemmas/Theorem`, `specs/Driver`) and of `specializing` (`lemmas/Executable`, `specs/Internal/Executable`) all say what
an x86-64 Linux executable is: its runtime, its linker's stubs, its processor, `beside`. An end theorem for Quick on a
Mac needs none of them: it starts from `HeldFast` and `IsHeldBy` (`build/specializing/specs/Internal/Joined.antt`), which says what
the objects hold and is checked for ARM64.

**No term of the build's record exists for a particular program.** `mac_quick_program_follows` takes
`IsQuickMacProgramOf` of the build's objects, and nothing runs the compiler inside AnTT: no concrete `IsMacBuilt` or
`IsQuickMacProgramOf` is written down anywhere. It comes from the compiler's own contract on a real run of the compiled
compiler. What AnTT shows (`build/mac/followed/lemmas/QuickTogether.antt`) is that the other premises can all hold at
once for every verified program with such a record. It takes the verdict (`verified`), the record with "covered: yes"
(`quick`), and of the written file that the linker's theorem gives it (`written_is`, `linked_file`), that its values are
bytes (`are_bytes`) and that it ends below 2^46 - 2^32 - 4096 (`is_small`). The kernel that it uses answers a `write` and
an `mmap` with a success (`ProcessKernel.antt`: `write_is_answered`, `mmap_is_answered`). Those are answers of single
calls, not a run of a built program's words.
The real program that was built and covered, on 28 December by the compiler of c60146111: one thread that pushes 262144
numbers into a `Vec` (2 MiB, so the runtime calls `mmap`), writes a line to file 1 with `io::write` and another with
`println!`, and ends with 42. Built plain, with `-O3` and with `--dev` it wrote the same lines and ended the same, and
each build said "covered: yes", the `--dev` one with `mac_quick_program_follows`. That run is not a proof of anything
in AnTT.

## Programs outside the start's theorem

An earlier form of the start's theorem (`Joining.antt`) is stated with `IsStart [] []`: no table is made by the start.
`mac_program_follows` goes through `Composed.antt` and `Bridged.antt`, which take the ids and holes of the build, so a
program with a static that holds `&dyn Trait` is inside it (the build says "yes"). Disassembled
starts with no table: `println!` and a file write (built with proofs), a local `&dyn` and `thread::spawn` with `join`
(built without proofs).

## What the generators' note says

`verdict -O3` for macOS prints how many functions came from O3, from Quick and from the baseline. The function that prints
is `#[unconfined]`: it takes the three numbers and returns nothing, so neither the objects nor the verdict depend on it.

## What a macOS verdict says that isn't macOS

A verdict for `aarch64-macos` reads `IsVerified x86_64 limits macos_calls linux_loader code main guarantee`. Only the table of
calls is macOS's in it.

| Part | What isn't known |
| --- | --- |
| Page size | `x86_64` has 4096 bytes and a Mac 16384, so the statement allows unmapping or remapping a part aligned to 4096, which macOS doesn't do as stated |
| Past a mapping | nothing promises a fault: an access past a mapping's end, or in an unmapped part, is a fault of the MIR, which a verified program is proved never to make, and the theorem says nothing of what the machine does there. A part that a program unmaps is so no guard page on a Mac, and the statement never said that it was |
| Target | the fix is an `aarch64_macos` target through the backend's proofs, which rewrite the target to `x86_64` in many places (237 by roscopeco's count). Not done |
| Loader | nothing `linux_loader` says is false of macOS's data, but the claim it makes about the start is proved for Linux's start. On a Mac a reader has to trust the start, which this verdict doesn't cover: a `macos_loader` of its own isn't written |
| Executable | the theorem is about MIR. The executable comes from the runtime and, per function, from the baseline generator or, with `-O3`, from O3, Quick or the baseline |

## The end form: the config comes from the run (`Bridged.built_run_from_mac_launch`, `built_threads_from_mac_launch`)

- The config's stack size is what this run's start stored. Nothing ties it to the answers of `getrlimit` and `sysconf`.
- It is from 16384 to 2^40. It isn't said to be a multiple of the page: the start doesn't round, and nothing is assumed of macOS
  for that.
- Running out of stack is an allowed end of the source, so the theorems don't promise that a program has enough stack.
- `built_threads_from_mac_launch`: its `darwin`, `behaves` and `assumed` speak of the kernel that may also give what a run
  of threads takes (the start's extra answers and forks), not of macOS's answers alone. All three follow from the same three
  asked of macOS's own kernel (`darwin/lemmas/Assuming.antt`), for a program in which the functions that they speak of lie apart
  from the places where an answer is added; that they do, as distinct names bound by `dyld` would, is no part of the
  theorem. Nor do they for a program that calls `read` or `write` by name, whose rows' functions are the very
  places where an answer is added: for such a program `behaves` of the larger kernel is not yet shown to follow from
  macOS's own (by reading it does, since the added answers are bounded). Until 27 December the added answers to `read` and `write` could be any count, which `assumed` rules out, and `assumed` is
  asked of every program, so the theorem said nothing of any program (`darwin/lemmas/LooserFalse.antt`); the form without
  threads was not affected. The counts are bounded now (`IsBounded`).
- `IsDarwin` says of `read` and `write` which request it is for any arguments (`Read.asks` and `Write.asks`, a count below 2^31,
  aren't asked). By reading, none of that is false of macOS, since a failure (-1) is allowed: a larger count fails there.

## libSystem's stack (`mac_program_follows`, 27 December)

Assumed of Apple's code, through the choice `may_call := threads_may_call process.stack stack_of`: each function of libSystem
that the runtime or the program calls (`runtime_names` and what the rows of `macos_calls` name) needs at most 64 KiB of stack
below SP, on the main stack or on the stack of the thread that calls it. No instruction of a program writes SP, so the room is
the same at every call. Not measured on a Mac.

`stack_of` says which range holds the stack that an SP is on. It is a parameter of the theorem that its reader chooses, and
nothing proves it of a run: meant is the range that macOS gave the thread (`pthread_get_stackaddr_np`,
`pthread_get_stacksize_np`), and an empty range for an SP on no thread's stack. A wrong choice makes a premise false of
macOS, and then the theorem says nothing. The empty range everywhere makes the clauses speak of the main stack only, which
goes only with a kernel that gives no new thread. With the main stack alone, as it was until 27 December, the premise
`new_stack_has_room` said that every new thread's stack is inside the main one, which is false of macOS.

Assumed of `dyld` (`MacAssumed.file_off_stack`, `mac_program_follows`): the main stack that it gives holds no byte of a page
that it maps from the file. That includes the page after the program, which `dyld` fills with libSystem's addresses: the
argument of the record is the file's items, pointers, cache and thread locals, **and that page** (since 27 December; the
approved text had the page left out, and then nothing said that the start's pushes don't hit the table).

`mac_program_follows` has a premise on where `dyld` put the program (27 December): its end, and the page after it, are at
or below 2^46 (`program_is_low`, beside `loaded`; before, a field of `MacAssumed`). Seen on macOS 26.7.2, not proved of
macOS.

## What `mac_program_follows`'s conclusion doesn't say (27 December)

In one sentence, the hole that is left: a program whose own code does nothing but what the start does when it gives up
(or comes back to where it began) is not told apart from a start that hasn't finished, so for such a run the theorem says
nothing about the source.

- **That the start gets to `main`.** A run may be in the start for ever, inside the `write` of a refusal (the fair form).
- **That a run which hasn't got to `main` is away from `main`'s instructions.** The two outcomes for such a run
  (`still_starting`, `gave_up_starting`; in the fair form `ran_out` and `refusing`) say that every state of it is one that
  the start's judgement goes on from, to `main`'s first instruction or to giving up (`Early.InStart`), with nothing shown
  but a beginning of one of three fixed texts. The judgement says what every run from a state does, not where its
  instructions are. So a program whose `main` behaves as a refusing start does also meets them: one that, whatever the
  kernel answers, comes in finitely many steps to the runtime's trap having shown at most such a text, or back to a state
  that looks like `main`'s first instruction (a `main` that is `b .` is one). A `main` that runs silently in a loop of its
  own isn't one (`lemmas/Looping.antt`). To exclude the rest takes three steps: (a) facts of the linker that `main`'s entry
  is outside the start's code, its stubs and the trap of an overflow; (b) that condition in the judgement (`Early.Judged`),
  proved of the start; (c) the condition carried to the outcomes. On the list after M7.5.
- **That the thread stack size is any particular number.** It is what this run's start stored, from 16384 to 2^40, tied
  neither to `getrlimit` and `sysconf`'s answers in the statement nor to the source's configured size, and running out of
  stack is an allowed end.
- **Which error a failed `report` had.** The runs are of the kernel `as_reported address_of macos`, which tells `EIO` for
  every failure of `report`.
- **Anything about a Mac's page or data layout.** The source is verified for `x86_64`: 64-bit pointers, little endian, and
  pages of 4096 bytes where a Mac has 16384 (see "What a macOS verdict says that isn't macOS").
- **That the file on disk is the program of the statement.** The contract of `image::image` covers from the objects that it is given to
  the exact bytes that are handed to `disk::write_executable` (`written_is`, see "What the Mac's cli does"). Trusted: the
  unconfined driver code that passes the build's objects on to it, writes the file and prints the line, and that what is on
  disk and started is that file. For a build that the verdict proves, the original trusts less on Linux (see the same
  section).

## Assumed of macOS's kernel: the mapping call's address comes after its mapping (27 December)

`in_the_call` (`order/specs/Graph.antt`) orders, besides two neighbouring steps of one call, the mapping call's update of the table and
its write of the address two steps later. It is from reading XNU's source (`main` on 2026-12-27; the shipping kernel may differ), not
Apple's promise: `_kernelrpc_mach_vm_map_trap` (`osfmk/ipc/mach_kernelrpc.c`) copies the address out only after
`mach_vm_map_external` succeeded; `vm_map_enter` (`osfmk/vm/vm_map.c`) inserts the entry between `vm_map_lock` and `vm_map_unlock`;
the exclusive lock (`osfmk/kern/lock_rw.c`) is taken with acquire and given back with release; `vm_fault_internal`
(`osfmk/vm/vm_fault.c`) takes it as a reader before it looks the address up. The release alone doesn't order the `copyout` after the
insertion. But a CPU that has read the address and uses the page faults and takes the lock after the mapper's acquire, so after its
unlock: the address can't be used before the mapping is seen. **That rests on a newly mapped page having no old translation on any
CPU.** Not read: arm64's expansion of those memory orders, and the fast paths before `vm_fault`.

## What the theorem about threads (`MacFollows.mac_threads_follow`) doesn't say (27 December)

- **The theorem assumes nothing of our own code about a run (29 December).** Two things that it took of each run, in both
  halves, are proved of the words of a build that passed the check of its text (`darwin/lemmas/NeverBad.antt`, "no run makes a
  bad step"): the way to a start of a thread (`to_call`, `to_link`), and the barriers around the calls that map and unmap
  (`is_fenced_before`, `is_fenced_after` of `HasEvents` in `order/lemmas/OfRun.antt`: between each access of a thread and such a
  call of the same thread, earlier or later, a full barrier, unless the access is the call's own). Of a run the theorem takes
  `HasUnfenced`, all the rest of `HasEvents`. The calls meant are the places of the model's words that map and unmap, which are
  calls of our code; what libSystem, `dyld` or the kernel map by themselves is no step of the run.
- **What it assumes instead, of the processor and macOS:** `HasProcessorCrossing` and `HasSystemCrossing` of each run (above),
  besides `HasUnfenced` and the words' dependencies; and `is_clear`: the memory at the start has nothing where the model's
  memory ends. That is said of the first state only, at addresses from 2^47 up, which the premises leave to whoever takes the
  theorem.
- **The writer checks the linked image, and the theorem about threads rests on the answer.** `macho_image`
  reads every word of the text, every definition, reference and static's pointer, and `write_guarded` is proved to answer
  yes only where `IsChecked` holds (`macho/image/specs/Guarded.antt`). The stubs of libSystem's functions are one run of
  48 bytes apart (36 of stub, 12 of the linker's padding), and each is the runtime's words. No direct branch, far form, reference or definition of a function of
  the program enters a protected place (a byte of that run, a `BL` to `pthread_create`, `mmap`, `munmap` or the mapping
  call with `DMB ISH` before it, or the `DMB ISH` before the `BL` to `pthread_create`) but by a `BL` to a stub's start,
  barred for those four. Each barred call that maps or unmaps memory has `DMB ISH` after it, there is at most one call
  of `pthread_create` with the `ADR` of `begin` before its barrier, and the far forms stay in the
  text, and no direct branch leaves it. The recipes (data in the text) are asked nothing: no direct branch goes into
  one, and the word before one leaves, is padding or is no instruction (below 0x04000000 or from 0xFE000000 on; that such a
  word has no meaning in the model is proved on branch m7-no-decode). Code that is no recipe is whole words. `-O3` puts a
  table of bytes for some matches into a function, which decodes as a branch out of the text: a program that has one is
  refused (p-file, large-io and empty-receive in the trial of 28 Dec) until the tables are written otherwise. Behind each barred call that maps or unmaps, after its `DMB ISH`, and at `begin`, a `CASAL` has `DMB ISHLD` after
  it; no other word is asked that. It says nothing of where `BR`, `BLR` and `RET` go. A verified build prints the answer as "calls that order memory: checked" (or why
  not) after the covered line; an unverified build says nothing of it. **A program with declared C functions isn't
  covered by the check**: its adapters take the address of a stub, so its line says that. `mac_threads_follow` asks that
  the answer is yes (`guards ≡ true`) and that the file has stubs for at most 512 names (`few_stubs`), which `cli`'s
  `image` gives.
- A thread is followed to the step before its first call of libSystem that has no stand-in. The others go on. A failed
  call doesn't end that: the routine's two calls that read `errno`, `__error` and `OSAtomicAdd32`, have stand-ins
  (`silent_gave`), so a run goes on past it. Of `pthread_exit` that means: a thread is followed to the step before its exit call, and
  join reads memory written before that. That the thread is gone isn't said.
- **The stand-in for `OSAtomicAdd32` stores nothing.** The runtime adds nothing, so what macOS stores is the value that
  was there, into the thread's own `errno`. In the model the error is a register of the thread and no byte of memory, and
  the cell behind it is libSystem's: no allocation of the program, and no other thread's `errno`. So the store that is left
  out changes no value that a load of the program could read. Of the answer only the low half is taken (`gets_number`):
  the function returns an `int`.
- **`never_race_on_macos` asks one thing more since `9fecf55c5`** (its statement's text didn't change, a definition under it did):
  `HasMoveRows` also asks for the kernel's row where a word is `to_report`. macOS's table has it (`mac_rows`), so nothing is
  lost for the programs that we build.
- **Three theorems start where the kernel fills nothing** (`IsSame.unfilled`; their statements' texts didn't change, a
  definition under them did): `never_race_in_turns`, `runs_in_turns` and `never_race_on_macos`. It holds at a program's start
  (`Safe.unfilled_at_start`). A start in the middle of `getsockname`, `getpeername` or `accept`, or of another call whose
  buffer the kernel fills, isn't covered: memory would lack what an earlier word of such a call stored.
- **The report of a panic has a word** (`to_report`): a thread goes on past `write$NOCANCEL` to descriptor 2, with the
  bytes of the message on the trace and, after a failed call, EIO there while the registers hold -1. What the word rests
  on is what `write`'s word rests on: that the count or -1 comes back and no other memory changes, and that the count is
  at most the size asked, which is assumed of the answer in the word. That libSystem's `write$NOCANCEL` is such a call is
  seen on macOS 26.7.2 and no promise; its row is Linux's `report` (`IsReporting`, `specs/Reporting.antt`). That the
  descriptor is 2 comes from the safety of the source under the stricter kernel (`Strict.right_for`), as the room does.
  The end theorem about threads takes no premise for it that it didn't take before.
- Among the calls without a stand-in are opening files and `recvfrom`, and a thread may
  hold a lock at one. If `main` makes such a call before it starts threads, no other thread is covered.
- **A call by name that a thread makes after its last access to memory is on the trace only of `goes_to`'s process**
  (`InSource`, `darwin/lemmas/Sourced.antt`). `thread_heard` still leaves it out. `goes_to` says that each thread that the
  process has can go on to a later step that the reader names, with its calls' two events each, in the thread's own order,
  and that the source shows the process then. Beside the step that the reader names it asks one thing: none of the steps
  counted after the thread's last turn starts a thread (the turn of such a step is only an empty piece, which the turns
  needn't take). **So a thread that is started after its parent's last access and never touches memory itself isn't
  followed** (the process of the theorem may not have it), and neither is anything that its parent does from that start on.
  A thread that has had no turn is among those that `goes_to` takes: from its first step, with the registers that it was
  started with, as far as its steps make no access. Such a thread is now asked for the one thing too: no step before the
  named one starts a thread. Each thread stands in that process at the run's registers at the step named, where the word
  there isn't one of the model's calls. Nothing new is said of the order between threads.
- **A run that stops at `main`'s return** (`StopsAtReturn`, `darwin/lemmas/Sourced.antt`) says what a reader has to show so
  that `goes_to` and `ends_there` say something, of the run and of the cut alone, and `return_ends` draws from it that the
  model's process can end with `main`'s status. It is about the run and doesn't stand in for the theorem's other premises.
  **No concrete program has been shown to meet all of `InSource`'s premises with threads**: no graph, run, events,
  dependencies, kernel and source of one such program are written out and checked together. So that the premises don't
  contradict each other for a threaded program is not shown (M7.8, and owed for M7.4).
- **How the process ends** (`InSource.ends_there`): where a thread stands, after `goes_to`, at `_exit`, at C's `exit`
  (which the start calls when `main` returns) or at `pthread_exit`, the model's process has a step that ends it with
  X0's low byte, which the source shows, or that takes the thread out. That the reader must show of the run: the registers
  there and, for the first two, the room. That the source's own thread has ended at `pthread_exit` isn't said (what the
  source shows has no threads). That the real kernel does what the model's process does is the kernel's row
  (`IsDarwin.serves`, `IsStarted.serves_leave`, `HasThreads.serves_exit`), as before.
- Programs with threads from `-O3` and `--dev` have their own theorems ("Threads and Quick's and O3's code" above), which say
  less of the source. Not covered by any of the three: that `join` does what `std`'s `join` says.
- The memory model is our own rendering of Arm's rules, and is trusted.
- `words_are`, beside the theorem in `MacFollows.antt`, says that the words that it speaks of (`word_at`) are the built
  program's.
- What is written is said thread by thread ("What the theorem says of the run's output", above): `InSource.heard` says
  what the turns ask, `thread_heard` that those are the run's own calls. Not said there: the order between threads, and
  that the system returned the count or error and moved exactly those bytes (assumed of the word). A request records the
  whole buffer that was asked for: after a partial write only the first bytes, as many as the count, were written, and after
  a failed one none. For `read` the reply holds all the bytes asked for, as the word stores them, not only as many as the
  count.
- Of the exit status only what `ends_there` says above: no theorem shows that a given run comes to `_exit` or `exit`
  with the status that the source returns (M7.8).
- No lemma shows that a given process run gets to `main` (the tests do), no run of a particular built program is
  shown to meet the premises inside the conclusion (but see the guard below), and no run of one is shown with a page unmapped.

## The guard: the premises inside the theorem about threads can be met (27 December)

The theorem has three times had a premise inside its conclusion that no real run could meet, so it said nothing of those runs.
The guard is against that.

What it shows:

- **Any schedule of turns is a run of the words** (`arm64/order/lemmas/ByTurns.antt`): a graph, a run, events, formed and
  allowed.
- **`guard_turns` (`arm64/darwin/lemmas/AtMainThreads.antt`) meets every premise of the finite part**, at the first state at
  `main` and of the words that the theorem gives there, for each schedule that meets the conditions below. `there_is_ram`
  shows a memory as asked. The first thread's stack is shown to be one a thread can begin on.
- **The conditions aren't empty for the runtime's words.** `Guarded.antt`: `spawn` maps, writes and starts a thread, both
  take steps, and `unmap_pages` calls `munmap`. `GuardedMapping.antt`: the three steps of the mapping call and a step after
  its barrier. Without the barrier after the mapping call, or before `pthread_create`, they're refused.

The conditions, left to whoever gives a schedule:

1. `Turns`: each word that a turn is at is known, an ordered access is below the limit, only started threads take turns, and
   each start gives a new number.
2. `IsCompiled`: whoever is at a call that touches memory came to it over the call's barrier.
3. The memory is zero from the limit on (`is_clear`). That a thread comes to `pthread_create` over the barrier and BL is no
   condition any more: it's shown of a file that passed the image check.
4. Stacks that a thread can begin on for the threads, and a limit above the table.

What it doesn't show:

- **The two schedules are over the runtime's words as data**, not over the words of a built program, and their registers,
  memory and kernel's answers are chosen. They aren't schedules of a built program; what is shown of built programs
  is the last bullet. The empty schedule says nothing.
- The stubs' words and addresses in them are chosen, and the BLs are filled in by hand.
- **Why no such schedule of a program that starts its thread with `std` is computed (measured 29 December).** In
  `tools/arm64-port/M7-built-example/thread.rt` (`main` calls `std::thread::spawn` and joins), built by the baseline
  generator, `main`'s thread takes 753,688 steps over 13,916 words from the first word of the text to the call of
  `pthread_create` (some 293,000 of them before the first call of macOS that maps memory), and the new thread 103,841 to its end (`count.py` there, which runs the file's words in a small emulator of its own:
  a measurement, no proof). `guard_turns` wants the registers and memory of every turn, so a schedule would have to be
  run in AnTT for that many steps; that wasn't tried, and `ByTurns`' states as they are written aren't made for it. A
  program can't start a thread without `std`'s heap: only `core`, `alloc`, `os` and `std` may declare the intrinsics.
  Ways that remain, none tried: a proved fast runner with checkpoints; lemmas for the heap's and `std`'s routines; or a
  schedule that begins at a later state than `main`'s, which `guard_turns` doesn't take.
- **The verdict of a program isn't an AnTT file.** The `verdict` step builds its theorem inside the compiler and checks
  it there, and `IsMacProgramOf` is what `mac_objects`' contract says of the value that it returned. So `verified` and
  `built` can't be had as closed terms of one program; `ThreadsEnd.threads_theorem_applies` takes them and closes the
  rest of the premises outside the conclusion with `ProcessMac`'s kernel.
- `guard_turns` takes `HasRoom` from `MayCall` as a premise, as the theorem's own proof does (`Bridged.antt`).
- **It covers finite runs only** (the endless part's premises: below). Nothing about which runs a real Mac has.
- **Every program that the theorem about threads takes has such turns** (`darwin/lemmas/TurnsMeet.antt`,
  `ThreadsTurns.antt`): where a run has got to `main`, for any chooser of threads and any `n` there are at most `n` turns
  where each proposed thread takes its turn unless one of the reasons of `Why` holds (not started; at `to_stop`; at a call
  that no kernel serves and the program has no byte at; a thread number that's used; its last turn was a `pthread_create`,
  or it was started, without an access of the starter since), and the theorem applies to the run of those turns. The turns
  aren't computed for any program, so nothing says which of the reasons come up. That `main` itself gets a turn takes a
  premise on one word of the file (no stand-in, and it decodes), which isn't proved of every program: for the built
  example `count.py` reads the word (`f81f8085`, a `STUR`, and no stub's first word), a check of one file by a script, not
  a proof. The last reason is a gap of the model of turns, not of the program: such a thread isn't followed.
- **And where the chooser's turns go on for ever** (`built_endless_meets`; `order/lemmas/EndlessTurns.antt`), their one
  run meets every premise of the theorem's endless part, and the theorem applies to it. **A hypothesis about program and
  chooser:** for every number some choice comes after which more turns than that have been taken (`goes`). It isn't proved
  of any program or chooser. Where from some choice on no proposal is taken, there is only the finite run above. **Three
  more hypotheses about that schedule:** whether some turn starts thread `k`, whether some turn takes step `n` of thread
  `t`, and whether some turn gives `t` its next access. They can't be computed for an arbitrary program (whether a thread
  is ever started is a halting question); excluded middle gives them (`built_endless_classical`), which stays a hypothesis
  here too: no axiom is used, and neither this theorem nor the original's proofs rest on `Prim.Axiom.lem`. The endless graph
  has an event at every number, so it has no end also where the turns make no access; those of no thread are first values,
  and each has its number as its slot. In a turn without an access the numbers of its loads and stores are such first
  values too (0, of bytes that nothing accesses, as in the finite run), and the theorem says nothing more of them; so the
  graph may have no end while the run makes only finitely many accesses.
- `LDAR`, `STLR` and the updates aren't asked to be aligned.

## The premises of `mac_program_follows` about the process can hold (27 December)

For each built program that has a linked file there is a process that `dyld` could have left, a macOS and a first state
of which all of the theorem's premises about them hold at once (`darwin/lemmas/ProcessMac.antt`, which hands them to the
theorem). So those premises don't make the theorem empty. Two things are asked of the file: its values are bytes, and it
ends below 2^46 - 2^32 - 4096, which every process that the theorem takes gives anyway (`ProcessExists.is_asked`). The
macOS there is a kernel that is made up to meet the assumptions, so this says nothing on whether the real macOS is like
that. And no lemma builds hello: that a program with `built` and `verified` exists is what the build's own checked run
says, not a theorem.

## The theorem of an `-O3` build (`mac_optimized_program_follows`, 27 December)

The build says "macOS calls covered by the theorem: yes (mac_optimized_program_follows)" where the check of the calls, of
the statics and of the table space passes for the MIR that the passes made, and `macho_image` wrote the file. That the
command line hands the writer these objects and the stubs of libSystem is trusted, as for a plain build. The theorem says
that a run of the source which explains what was seen exists, not which run. It is accepted from nothing on our Mac (`82d1a0668`); no
lemma builds a program that meets `verified` and `optimized` (`Together.antt` takes them as given).

## Declared C functions of integers, bools and references to them (`mac_declared_program_follows`, 29 December)

A verified program may declare C functions of integers and `bool`s (`usize` and `isize` among the integers; none of
`u128` or `i128`), of `&T`, `&[T; N]`, `&[T]` and their `&mut` for an integer `T`, and of `&bool` and `&[bool; N]`; at
most 8 words of C's in all (a slice is two: its address, then its length; any other reference one: its address), with one
result or none. It calls them directly, and is built with their contracts as `--axiom`s. The build's record
(`mac_objects`' `IsDeclaredBuilt`), the image step's check that each name has a stub (`image_declared`) and
`OfBuild.are_built` give the theorem what it takes of the build. Limits:

- The program has one thread.
- Assumed of each C function: what its contract says, that it computes a value of its arguments (`IsTrueOf`), and that
  two names at one address answer alike (`AreApart`). A contract that is false voids the theorem. So does a
  declaration of another width than the C function's own: `usize` for a C `int` takes 64 bits of an answer of which C
  gives only the low 32.
- A reference: the answer, and what is written, may depend on the slices' lengths (numbers of elements) and on the bytes
  that the references name when C is called, not on their addresses. C must read no other memory of the program's, write
  the bytes of its `&mut` and no others, and not keep a pointer after it returns. What it writes is a function `output` of
  the same two, with one byte for each byte of each `&mut`: a byte that `output` doesn't have is 0, so a function that
  leaves some bytes as they were has `output` give them their old values. The contract of a C function that does otherwise
  can still be given as an axiom; the theorem is then of nothing that such a function does. The bytes are those of MIR's
  memory, so a wider integer's are in the target's order (little-endian).
- What C answers and writes is assumed only of ranges that are aligned and apart (`Declared.is_allowed`): the address of
  each range that isn't empty is a multiple of the element's size, and no `&mut` shares a byte with another reference (an
  empty one shares none). The tree of the function faults on other arguments, so whoever proves that the tree keeps the
  contract (the premise `Axioms`) shows that they don't come, from the ownership that the signature gives:
  `bytes_are_apart` (`logic/sep/src/Statements/Pointers.antt`), and `IsPlace.aligned`
  (`logic/ownership/src/Values.antt`), which the ownership of each element carries. No example of such a proof for a tree
  of a declared function is accepted by AnTT yet, so both steps are read from the logic, not proved.
- `&mut bool`, `&mut [bool]`, `&mut [bool; N]` and `&[bool]` are refused, and so is every reference to a `char`: C could
  write a value that is neither. (`&[bool]` only reads; it is left out because it wasn't asked for.)
- **The theorem's `declared` list has the program's signatures** (30 December). MIR keeps only `NonNull` for a
  reference and the adapter is the same for every element and count, so the signature is read from the constant that
  `foreign` writes for each such function (`Crossing`: after the function's id a version, the number of parameters, each
  parameter with `mut`, element and slice or count, and the result; `foreign/specs/Signature.antt`). The premise
  `are_signed (all_code (map code_of crates)).statics declared ≡ true` compares it with the whole list by computation
  (`Declared.are_signed`), and the builder's "covered" says yes only if each function has such a constant, of a covered
  kind, whose words are its adapter's (`mac_objects`' `signatures.rt`, with a contract). `Crossing::new` has a contract
  that the bytes, and the words of `reference_words`, are those of the source's types. Still trusted:
  - the front end puts that constant, of this function's source types, in the program's MIR (no contract of the lowering
    says which bytes it declares), and `crates` in the theorem are the front end's. The prover keeps the constant in the
    theorem's MIR (`select.rt`), where no contract names it, and refuses a program whose constant doesn't start with the
    function's id and the signature of its own `Crossing::new` (`verdict/assuming.rt`); no contract says either;
  - that the codes of the two sides mean the same types: `foreign/specs/Signature.antt` (from the source's types) and
    `Declared.shape_of` (from the list) are read side by side. `Signed.antt` computes the premise for statics written
    there by hand. That a built program meets the builder's check is tested (`declared-refused.sh`), and no lemma says
    that the builder's "yes" gives the theorem's premise for a list.
- Of the memory below SP, which is C's own stack while it runs, the model says that it is as it was when C comes back,
  also in the step of a function that writes. Real C leaves bytes of its frames there. No step of the theorem's reads
  them, but the sentence about the chip is stronger than what hardware does.
- That the premise can be met: `DeclaredHolds.antt` has functions that write (a `&mut [u8]` turned around,
  `reverse_is_true`; a plain copy from a `&[u8]` to a `&mut [u8]`, `copy_is_true`; one that adds 1 to a `&mut u32`,
  `next_is_true`), one that reads a `&[u16]` (`halves_is_true`) and one that needs the alignment (`past_is_true`). They
  are functions of the model, not C that AnTT has read.
- The layout of `&[T]` and `&mut [T]` comes from the builder's contract (`SliceLayout.SliceIsLaid`,
  `mac_declared_objects`): it compares the program's declarations of `RefSlice` and `MutSlice` with the compiler's. No
  program of a user's reaches the "no" of that comparison, since both are `core`'s own, so no test runs it.
- That the command line tells the builder which functions take a reference (`sliced`) and writes their words is trusted.
- Not covered: callbacks, structs, raw pointers and floats, C that writes the program's memory other than a `&mut`'s bytes
  or reads it other than a reference's, `errno`, other signatures, a C function's
  address taken as a `fn` pointer (the build refuses it), and a name that std or the runtime itself calls (refused).
- No lemma writes out a program that meets `verified` and `built`. The joint witness (`ProcessDeclared.antt`, for
  `getgid`) takes both as given.
- A premise of the printed theorem changed (28 December), so that a C function's address is at no protected place
  (`MacDeclared.declared_code`). It was `declared_built : AreBuilt (definitions_of written) declared`, with each
  adapter's code anywhere in `written`, the stubs of libSystem's functions included. It is now
  `declared_built : AreBuilt (definitions_of objects) (definitions_of written) declared`: the adapter's code is in the
  compiler's own `objects`, its routine and stub in `written` as before. `OfBuild.are_built` gives it from the
  builder's record, which already said this of the adapters.
- That the command line hands the builder the program's units and declarations, and the image step its names, is
  trusted, as for other builds.

## What changed in the end theorems' statements since the round before (29 December)

Read from the statements by comparing the two versions (9fdfb014c and f730f1685); not a proof of anything.

- **Declared C functions, signatures (30 December):** `mac_declared_program_follows` and its fair form have a new
  premise, `signed : are_signed (all_code (map code_of crates)).statics declared ≡ true`. Before it, whoever used the
  theorem could give a reference of a fixed number of elements another element, number or `mut` than the program's.
- **Declared C functions, references (29 December):** `mac_declared_program_follows`' premise about slices was
  `slices_laid : any_takes_slice declared ≡ true → SliceIsLaid declarations` and is
  `slices_laid : any_takes_pointer declared ≡ true → SliceIsLaid declarations`. It now asks for the layouts also of a
  program whose functions take only a `&T` or an array. Every program covered before has byte slices as its only
  references, where the two conditions are the same, and the builder's record gives the premise as before.
  `SliceIsLaid` is now one statement for every element type. `IsTrueOf` changed with the kinds: it asks C of aligned and
  apart ranges, which is the same as before for byte slices.
- **Programs on one thread:** no end theorem asks more of the reader. `pread` is covered. The record of a build also says that
  `main` is a function of the built program (`has_main`), and Quick's that each body's code is its own (`bodies`); both are
  in the compiler's contracts.
- **Threads, less to assume:** the barriers and the way to a thread's start were premises on the run and are now proved of a
  file that passed the image check. The writer's contract gives that check's answer (`macho/image/src/lib.rt`).
- **Threads, more to assume:** that `exit`'s address is its own (`ExitAlone`), at most 512 names of macOS, that dependencies hold
  across a call, and, in a run without end, that only finitely much is before any event (`FinitelyBefore`, which is stronger
  than the `FinitelyMuch` it replaces).
- **`-O3` and `--dev` with threads** have theorems of their own. Races and following are said of the compiled program, and of
  the verified source only what can be seen from outside.
- **Weaker: O3's theorem about its bytes** (`relocated_behaves`) asks that the code's own words may be jumped to
  (`OwnWordsLand`), and says what a return, a call or a jump through a register does only where the target isn't protected.
  Where nothing is protected this changes nothing; with threads the image check gives it.
- The model of the processor lets an instruction run alone only if BR, BLR and RET go to no protected place (`Transfers`).
  That is more to prove, not something assumed.
- **`endless_theorem` by itself** still takes three premises about our code (`HasEvents`, `to_call`, `to_link`). The theorem
  about threads meets them; whoever uses `endless_theorem` alone has to.

## `spawn` beside C: that one image holds all the words (30 December)

Not shown. `SpawnInstance.holds_together` meets every premise of `spawns_a_thread_that_runs` but the ones about the image,
which stay hypotheses: the words of `spawn`, of the stand-ins and of the way in, and what each `BL`, `ADRP` and `ADD` of them
leads to. Each is at an address of its own, and `is_call_to` and `points_in` give such a word for any target in reach. A
lemma that one memory holds them all would have to write the words out, about 250 of them.

## What `IsDarwin` asks of X19 to X29 beyond a 64-bit processor (30 December)

Argued, not proved. `IsDarwin` is asked with raw equality of X19 to X29. Every answer that keeps the low 64 bits has one that
reads the same and that it allows (`darwin/lemmas/RealAnswers.antt`). That a run can't tell the two apart isn't proved over
all instruction cases, nor that no run holds a value of 2^64 or more there.

## A program that links C: its start (30 December)

`hands_start` stands at the chip's level only (steps of the processor, not of a process), and no end theorem speaks of a
program that starts through C's `main` yet. (`darwin/lemmas/CEntry.antt`.)
