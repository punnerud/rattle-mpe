# Status of the Apple Silicon port

What works, what is proved and what is left, in detail. [The README](../../README.md#status) has the short version.
A box is ticked only when all of it is done.

**A limit for users, on the Mac and on Linux:** a program that uses a thread local needs a proof by hand of each
function that names it. No automatic proof covers that use (`a use of a thread local`), as in the original, whose own
example proves it by hand ([tests/programs/local](../tests/programs/local/proofs/Visit.antt)).

**x86-64 Linux, which the port must not break:** GitHub accepted the original's proofs on our sources on 30 December 2026, commit
`ebb62944d` ([1325 steps in 30 jobs, 0 faults](https://github.com/punnerud/rattle-mpe/actions/runs/52659533472)): the compiler's
crates, the 96 crates of its tests, the standard library, the original's own `reference/check.sh` and AnTT's own tests. 1145 of its
steps were taken from [the run before](https://github.com/punnerud/rattle-mpe/actions/runs/52638695756), so it is no check from
nothing. The modules that the original's build files list as unproved are left out here too. Our small linker for the first stage
refuses more than the original's does. Whether a real input meets that hasn't been checked.

**AnTT and the case of letters:** AnTT's module lookup was tested on a case-sensitive volume, as Linux has. On the disk that a Mac
usually has, AnTT takes a `use` or a `mod` that is wrongly cased and reads the one file that is there, and two files that differ only
in the case of letters can't both be there. It can't make a false statement accepted, since each module is checked from the text that
was read; the harm is that a Mac accepts a tree that Linux refuses, or misses that a checkout lost one of two case twins.
[`preflight.py`](../tools/ci-proofs/preflight.py) refuses both in our own tree. AnTT's own tests run on a Mac with their temporary
files on a case-sensitive volume.

**AnTT judges some modules again:** with the soundness fix for axioms of modules passed on whole (C104), some modules around such a
facade are judged again in a warm run, though nothing was edited. Their verdicts are compared with a run from nothing and are equal.
AnTT's `incremental_oracle` test names those modules and, for them alone, accepts that they are judged again. Warm runs of
`port/seplogic` and `rattle/reference` took the same time with and without the fix (0.05 s and 0.10 s). The time on the standard
library's proofs hasn't been measured.

**The `-O3`-built compiler (`rattle-aarch64-macos-fast`), not released yet.** [build-fast.sh](../tools/release/build-fast.sh)
compiles the compiler's own crates at `-O3`, with no C of ours, and checks that the result builds itself again to the same
bytes. It writes the same bytes as the ordinary compiler for every library and compiler crate and every test program.
Measured on an M3 Pro while other jobs ran (load 9 to 27): the standard library and a hello built from an empty store in
6 s instead of 95 to 99 s; proving a small program with the library already proved in 85 to 107 s instead of 208 to 608 s
(3 rounds), and 100 instead of 594 billion instructions; from an empty cache 4450 instead of 13700 billion instructions,
most of what is left being AnTT, which is the same program in both. Building one small program with the library already
built takes the same few seconds with either. It is built from the same sources as `rattle`, but its machine
code isn't proved; that it builds itself to the same bytes proves nothing about it. The ordinary compiler stays the default. In a release the fast one
is a file of its own with its own checksum (`rattle-aarch64-macos-fast.sha256`), after
[check-fast.sh](../tools/release/check-fast.sh). `install.sh --fast` puts it beside `rattle` as `rattle-fast`, and
`RATTLE_FAST=1` makes `rattle-mac` and `rattle-prove` use it.

Work in this order. Add a baseline comparison for each new Quick operation.

- [x] Build and run the native compiler and MIR proof driver on Apple Silicon.
- [x] Emit Quick integer leaf functions and fixed-offset loads and stores for
  8-, 16-, 32- and 64-bit values. Keep C callbacks reachable during specialization.
- [x] Compare Quick and baseline on small programs and a 17-crate assembler build.
- [x] Emit scaled indexed loads and stores, integer comparisons, conditional
  branches and loop back edges for supported Quick leaf functions.
- [x] Test Quick frames, recursion, direct and indirect calls, constant shifts,
  scalar floating point and a first subset of integer NEON operations.
- [x] Compare variable register shifts and signed and unsigned comparisons
  of byte and halfword values against baseline.
- [x] Check signed and unsigned 64-bit register products, overflow,
  division and remainder. Keep the separate high word in long division.
- [x] Test atomic loads, stores, swap, fetch-add and compare-exchange against
  baseline, including concurrent increments and release/acquire publication.
- [x] Check population counts, leading and trailing zeros, byte reversal and spin hints.
- [x] **M5**. Implement the [Quick ARM64 development backend](../tools/arm64-port/M5-quick/README.md#m5-checkpoint)
  and pass the local baseline comparisons without reported fallback.
  - [x] Test scaled stores, spill slots, conditional moves and long division.
  - [x] Emit jump tables, terminal symbol transfers and traps.
  - [x] Implement integer/float conversions, fused arithmetic and packed SIMD.
  - [x] Compare generated programs with baseline and inspect ARM64 instructions.
- [x] **Regression tests**. The [Quick matrix](https://github.com/punnerud/rattle-mpe/actions/runs/50853168833)
  passed on macOS 15 and 26. The workflow runs on relevant changes to main or by manual dispatch.
  Prioritize functional coverage. Keep clean and incremental build times,
  peak memory and executable size as secondary checks.
- [x] **Darwin**. [Compare proved and unproved builds](../tests/rattle-mac/darwin/check.sh)
  for files, processes, threads and sockets, including errors. Check
  [native call fragments](../tools/arm64-port/M7-darwin/README.md#native-mach-o-and-darwin-behavior)
  with AnTT and test register preservation and stack alignment.
- [x] **Libraries and FFI**. Build an [ARM64 static library](../tools/rattle-mac/README.md#standalone-arm64-static-library-for-c-and-rust)
  with `library.sh`, test external C and Rust consumers and document foreign-call assumptions.
  The wrapper supports [multiple Rattle crates](../tests/rattle-mac/library/multi/library.crates)
  in one archive. Direct library output from `rattle link` remains open. Libraries are tested from C, C++, Swift and
  `dlopen`, one and two at a time. The C that starts them, and by which `rattle_library_init` finds the other libraries,
  is our own and unproved.
  - [x] **Fixed: an export with a libSystem name took the runtime's calls.** A function exported with
    `#[unsafe(no_mangle)]` or `#[export_name]` under the name of a function that the Mac runtime calls (such as
    `getrlimit`, `write` or `mmap`) got the runtime's own calls: the program could die as it started. rustc keeps
    the two apart and runs the same program as written. The link now refuses such a name
    ([test](../tests/rattle-mac/export-names.sh)); other names, `malloc` among them, are still allowed. So does `build.sh`, for
    the names that only the runtime's C files (`shim.c`, `threads.c`) call: it compares their objects' undefined names
    with what the program defines. An allocator of the program's own (`malloc`, `free`) is allowed.
    An exported `memcpy` or `memmove` is refused too: the C files call them.
- [x] **M6**. Extend optimized ARM64 code generation and compare results with
  baseline before enabling it by default. The [native regression suite](../tools/arm64-port/M6-native/#regression-checkpoint)
  passed on 22 December. Baseline remains the default.
  The M6 experimental builds (`--m6-mir-arm64`, `--m6-native-arm64`) patched the compiler before it had `-O3` for ARM64. It has had it since 5d8158263, so the scripts no longer mean anything and are not checked. What is listed below is the record of them.
  - [x] Test [660 wrapping products](../tools/arm64-port/M6-boundary/README.md) and
    [prove the arithmetic](../tools/arm64-port/M6-proof/README.md) of the opt-in optimization.
  - [x] Reject unsupported native `-O3` output for `build`, `object` and `verdict`
    on macOS in [both flag orders and fallback modes](../tools/arm64-port/M5-quick/target.sh).
  - [x] Check [223 CLI routes](../tools/arm64-port/M6-native/modes.py) across
    the experimental native, MIR-only and guarded compilers, including
    rejected modes and fallback flags.
  - [x] Implement [native ARM64 O3](../tools/arm64-port/M6/OPTIMIZING.md) through
    Mach-O linking in the opt-in, unproved compiler. Unsupported
    functions retain baseline code.
    - [x] Build the unmodified 17-crate assembler as a [signed executable](../tools/arm64-port/M6-native/#direct-signed-mach-o-output).
      Rattle and Apple linking matched baseline. The selector replaced
      3 of 127 functions and [optimized parts of 84 more](../tools/arm64-port/M6-forward/).
    - [x] Link [per-crate O3 objects](../tools/arm64-port/M6-native/#separate-objects)
      and test [C callers and callbacks](../tools/arm64-port/M6-object-ffi/).
    - [x] Merge multiple crates into [one O3 object](../tools/arm64-port/M6-native/#separate-objects)
      and run it through both linkers. Reject duplicate crates.
    - [x] Run [direct O3 builds with C callbacks](../tools/arm64-port/M6-object-ffi/)
      and reject missing definitions with `--check-imports`.
    - [x] Remove [multiplication by one](../tools/arm64-port/M6-stride/)
      in byte indexing and [check address results and flags](../tools/arm64-port/M7-stride/).
    - [x] Use [shifts for strides of 2 to 128 bytes](../tools/arm64-port/M6-stride-power/)
      when the stride is a power of two. Check [the arithmetic and NZCV flags](../tools/arm64-port/M7-stride-power/).
    - [x] Select [integer leaves with one to six register arguments](../tools/arm64-port/M7-arguments/#mid-integer-argument-registers).
      Check 241 results against Rust and retain baseline for a seventh argument.
    - [x] Check [field packing with BFI](../tools/arm64-port/M7-field-pack/).
      Three extracted assembler functions shrank from 27 to 17 instructions.
  - [x] Extend native selection beyond integer and stack patterns with
    [scalar floating-point arithmetic](../tools/arm64-port/M6-scalar/).
    Eight leaves and two fallbacks matched baseline in 1,440 calls.
    See [coverage and limits](../tools/arm64-port/M6-native/#selection-coverage).
  - [x] Check [transitive callbacks and unused C imports](../tools/arm64-port/M6-object-ffi/#transitive-callbacks) with standard library dependencies.
  - [x] Check [zlib](../tools/arm64-port/M6-zlib/) at all eleven compression levels.
    Compare 88 streams byte for byte and decode each independently.
  - [x] Compare [execution time and code size](../tools/arm64-port/M6/OPTIMIZING.md#execution-and-size-comparison)
    on the assembler and two zlib programs. O3 stays opt-in. Assembler text roughly doubled.
- [ ] **M7**. Prove that the linked ARM64 program preserves the behavior of verified MIR.
  The [baseline validator](../tools/arm64-port/M7-validate/) checked all 78 linked
  functions from six test libraries in one signed image. They cover arithmetic, bitwise operations,
  comparisons and [min/max branches](../tools/arm64-port/M7-validate/Select.antt)
  at four unsigned widths. In the [two-call example](../tools/arm64-port/M7-two-calls/),
  the first call turns 40 into 41 and the second returns 42. The validator checked
  both [return addresses and the intermediate value on the stack](../tools/arm64-port/M7-validate-two/).
  The [typed check](../tools/arm64-port/M7-validate/#native-mir-check) matched the
  [retained proof files](../tools/arm64-port/M7-replay/), checked
  [branch relocations](../tools/arm64-port/M7-rto-call/) and reproduced the signed file.
  A [fresh verdict replay](../tools/arm64-port/M7-verdict-replay/) reproduced
  the exact MIR and all 76 generated proof modules in the six-library build.
  For supported direct calls, the validator exhibited a return and proved that
  [every successful MIR run](../tools/arm64-port/M7-unique-return/) returns
  the same byte without emitting events. The [startup proof](../tools/arm64-port/M7-validate/Final.antt)
  connects that byte to the Mac exit status under explicit loader, stack and Darwin assumptions.
  Stack exhaustion remains possible.
  The validator that compared functions of the signed executable with that MIR (`--validate-*`) is gone since 28 December 2026: it read the older encoder's code, which can't link programs any more. What checks a build now is the end theorem over the verdict's MIR and the driver's proved file.
  A [proved ARM64 baseline](../compiler/backend/arm64/README.md), adapted from
  [roscopeco/rattle](https://github.com/roscopeco/rattle), now sits beside the compiler. Its theorems cover what our
  baseline generator's specification asks for: such code does on ARM64 what its MIR says, as one thread sees it. What
  holds between threads is M7.4's, below; its memory model is our own rendering of Arm's rules, and is trusted. That the generator's own functions, the runtime's and the tables' meet their specifications is proved for ARM64 too. The
  compiler now writes its code with the encoder that they cover, and each routine of the runtime is proved to be made of words that the
  model has a meaning for. `codegen`, which puts whole programs together, has an accepted theorem for ARM64 too, about each function in an
  image of less than 2 GiB, programs with real calls and the default table space included. It is about the file of the linker for Linux. For a
  Mac, `mac_objects` says that the objects of a verified program hold its code and statics, by the baseline. From those objects to the
  file and the process goes `mac_program_follows` (M7.5), for programs that start no thread, and `mac_threads_follow` (M7.4) for
  those that do, each with its limits. **A program still isn't proved in full:** of the runtime's routines only what those theorems
  say is proved (M7.6). Both are in `compiler/backend/arm64/darwin/lemmas/MacFollows.antt`, with their premises about the program
  from the build. That the premises about `dyld` and macOS can hold together is shown for every built program (`ProcessMac.antt`);
  no lemma builds a program. In `mac_program_follows` the config's stack size is what this run's start stored; nothing ties it to the answers
  of `getrlimit` and `sysconf`. Running out of stack is an allowed end, so it doesn't promise that a program has enough.
  Of whole fair runs, a second theorem at the same premises (`built_fair_run_from_mac_launch`; programs without threads):
  a fair run reaches `main`, or ends in a named refusal of the start, or is still writing it; it isn't shown when a refusal
  can come. Of a run that reaches `main`, the source allows all that it shows, from `dyld`'s state on; what the start asked of
  the system for itself (the main stack) isn't counted as the source's. It says nothing of what `dyld` and library
  initializers do before the entry, of signals that kill or stop the process, of an unfair scheduler, of how long anything
  takes, or of whether a refusal's message is seen.
  `mac_threads_follow`, the theorem for programs with threads, has its premises about the program from the baseline build's
  verdict, and `ProcessMac.threads_theorem_applies` shows that those about `dyld` and macOS can hold together with it. What it
  doesn't say is under M7.4. The `-O3` and `--dev` builds have the theorem too (`mac_optimized_threads_follow` in
  `build/mac/followed/lemmas/ThreadedOptimized.antt`, `mac_quick_threads_follow` in `QuickThreaded.antt`): there the absence of
  races, and what follows about each thread, are said of the program that the passes or the quick stage made, and of the
  verified source only that some run of it shows what is seen. The build's line says which of the three takes a program with
  threads ("covered by the theorem", under M7.6).
  Quick has a proved encoder too, in a build with `--proved-quick`. A build without options has no Quick: its development builds use the
  baseline. Native O3, and the Quick that it falls back to, have the proved
  encoders with or without `--proved-quick`. `--compact`, `--quick-arm64` and the `--m6-arm64` still use
  the older encoder, which isn't proved, and a compiler built with one of those has it for the baseline too.
  **A known fault in the release of 23 December,** which has the older encoder: it writes no barrier after a compare-exchange that fails. By Arm's
  rules another thread may then see an earlier load as if it came after what follows the exchange, which Rattle's memory model doesn't allow for a
  sequentially consistent exchange. We tried the case on an M1 and an M3 Pro and never saw it, which doesn't show that it can't happen. The
  older encoder writes the barrier after every compare-exchange now, as the proved ones do. The release of 30 December has that.
  **What a reader can skip:** every crate's `lemmas/`, as in the original. The original's test of that (`compiler/lemmas_test.sh`) passes on our port, for ARM64
  and x86-64. Before this version it failed here. The statement about whole programs was written anew for this. The new one gives the old one, which is
  proved. That the old one gives the new one [isn't shown](../compiler/backend/arm64/README.md#definitions-to-read-under-lemmas-none).
  M7.1 to M7.3 are ticked, each with what it covers, and the other five areas have partial results. The general proof remains open.
  See the [proofs, remaining work and test commands](../tools/arm64-port/M7/README.md).
  - [x] **M7.1 — Instructions.** Define the semantics of every ARM64 instruction the
    backend emits and prove that its encoding implements those semantics. It says nothing of whole programs, which is what M7.2 to
    M7.8 are about. All three generators are done:
    - [x] **Baseline generator.** Each ARM64 word that it writes comes from a proved encoder.
      [One theorem](../tools/arm64-port/M7-follows/README.md) shows that the words for the integer, float, vector, memory and call
      forms keep the original's processor contract. The compiler uses that encoder, which is roscopeco's with our changes, unless
      it is built with an option that needs the older one.
      - **Checked from nothing on GitHub**, 24 December, commit `1b04eb2c5`:
        [1349 steps in 29 jobs, none reused](https://github.com/punnerud/rattle-mpe/actions/runs/51511820075), for ARM64 and x86-64.
        The proofs refused 32 wrong versions of the code and 6 of the processor model, a Mac refused 27 of the model, and 8 controls
        were accepted. GitHub shows that run as failed, for two faults in our lists and none in a proof: the second checker lacked
        two rows, and the plan lacked 21 of the versions that the Mac refused.
        **Only 14 of the 32 refusals show that the version is wrong**, as the proofs are now, and 12 in that run: 9 at the changed function's
        contract, 4 at a claim and 1 at what the word means. The other 18 show nothing, most of them because a lemma still spells the old
        word. We found that on 24 December, after the box was
        ticked, and rewrote the 18. On 25 December all 61 on the list were refused, and the 6 processor models, each for a reason that shows
        the mistake. Four more were accepted then, and 11 controls.
        **Those four were about order between threads**: a plain load (`LDUR`) in the place of an atomic one (`LDAR`), a barrier that ran
        when a compare-exchange succeeded instead of when it failed, a missing barrier there and a plain store (`STUR`) for `STLR`. For one
        thread they give the same values. Since then the processor's model lets a thread make an atomic access only with an instruction that
        orders it, and run a `CASAL` only if the next word is `DMB ISHLD`, so the proof refuses all four. GitHub refused all four
        without reuse on 25 December. That this is enough between threads is what M7.4's theorems are about.
      - **AnTT's second checker**, which has no elaborator, then read those proofs again with two kernels: 42 theorems, and none of
        them rests on an axiom. GitHub's [run 51534220886](https://github.com/punnerud/rattle-mpe/actions/runs/51534220886) on
        `50a023d8d` accepted all the proofs and stopped at two rows of our list, since M7.1 had changed what `runtime` and `hosted`
        state. We compared both statements with the earlier ones, premise by premise, read each definition that had changed under
        the other rows, and corrected the two. The whole check then passed on an M3 Pro, on the proofs from GitHub, and it refused
        the wrong ones that it has to refuse.
      - **Tests.** The original's series gives the recorded result in all 949 baseline rows: 902 pass, 28 are skipped and 19 fail.
      - **Size and speed.** Finished programs are 1.6 to 1.9 times as large as with the older encoder of the release of 23 December,
        and took 15 to 52 % more cycles in seven programs. The release of 30 December has it as it is: it was more important to get the repairs out.

      This box is about words with a meaning. Not in it: what the runtime's routines do with their words (M7.6), the order that other
      threads see (M7.4), that a linker's stub leads to its function (M7.7), and the runtime's C code. The model of the processor is
      trusted, and [compared with real chips](../compiler/backend/arm64/README.md#what-is-assumed).
      The theorems about Quick's and O3's crates have premises about hidden fields of library types, which M7.8's verdicts meet (below).
    - [x] **Quick.** Each ARM64 word that it writes comes from its own proved encoder, in a compiler built with `--proved-quick`. A
      function with a form that has no proved words gets the baseline's code.
      **The released compiler of 23 December has the older Quick, which isn't proved.** The one of 30 December is built with `--proved-quick`.
      - **Checked from nothing in one piece**, on an Apple M1, 24 December, commit `f82b3df69`, with an empty store: contracts for 96
        crates, and theorem and typing for the 41 with code that ours reaches. x86-64's proofs of the four crates of Quick that we
        changed were accepted too, with a store of earlier results.
      - **Checked on GitHub too**, on the same commit, in [run 51555847911](https://github.com/punnerud/rattle-mpe/actions/runs/51555847911):
        accepted, 678 steps in 25 jobs and no faults. None of Quick's own steps was reused. The baseline's part took 219 steps from
        the baseline's run above, and the compiler and AnTT came from there too. GitHub shows it as failed, as it does each run of
        only some parts.
      - **Wrong variants: all 43 are refused, and each refusal shows that the variant is wrong.** A control is accepted, as it should be. GitHub ran them
        without reuse in the check of 25 December, below. The first list, of 35, had 13 refusals that showed nothing, because a lemma still
        spelled the old text or a name in the proof was gone. We found that after the box was ticked, and rewrote them.
      - **AnTT's second checker** read the terms of the M1's check again with two kernels: 32 theorems, 23 of Quick's and 9 that it
        shares with O3. None of them rests on an axiom.
        It read the terms of GitHub's run too, on an M3 Pro, with the same result: both kernels accept all 32, and no statement differs.
      - **Tests.** With the compiler built from `98afe3731`, the original's series gives the recorded result in all 960 rows: 913 pass, 28 are skipped and 19 fail. Four of the 19
        fail for another reason than on record: three need more memory than macOS gives a program, and one, with over 2 GiB of code,
        wasn't compiled in 20 minutes. Two Macs at GitHub built the same compiler and library, byte for byte, as each other
        ([run 51550530888](https://github.com/punnerud/rattle-mpe/actions/runs/51550530888)).
      - **Size and speed: programs are somewhat larger and slower than with the released Quick, which isn't proved.** At `2e9e479d9` the code
        is 1.31 to 1.33 times as large. zlib's `compress` takes 1.16 to 1.20 times the cycles, where it took 9 to 21 times before. Millions of
        cycles on an Apple M1, the median of 15 rounds, with two proof jobs beside, so not on a quiet Mac
        ([measured](../compiler/backend/arm64/quick/quick-times.measured.json)):

        | Program | Proved Quick now | Proved Quick before | Released Quick | Now against the released one | Code, bytes | Code against the released one |
        | --- | --- | --- | --- | --- | --- | --- |
        | `compress`, level 1 | 80.1 | 629 | 69.4 | **1.16** | 267,104 | 1.31 |
        | `compress`, level 6 | 237 | 3,262 | 199 | **1.19** | 267,104 | 1.31 |
        | `compress`, level 9 | 386 | 6,779 | 321 | **1.20** | 267,104 | 1.31 |
        | `atomics` | 1,769 | 1,769 | 1,767 | **1.00** | 182,416 | 1.31 |
        | `decompress` | 39.8 | 311 | 35.8 | **1.11** | 204,128 | 1.33 |
        | `numbers` | 574 | 1,061 | 546 | **1.05** | 219,664 | 1.32 |
        | `trees` | 196 | 471 | 147 | **1.33** | 187,216 | 1.31 |

        Calls have changed since: they are real ARM64 calls now, with `BL` and `RET`. With them, at `7fece4dce`, `trees` takes 1.10 times
        the released Quick's cycles and level 9 of `compress` 1.21. This commit's own programs haven't been timed.
      - **Left to the baseline:** nothing in `compress` and `decompress`. In the other three programs it's `Chars::count`, since the proved words for
        counting bits don't leave the flags as x86 does, and Quick doesn't tell the encoder when no code reads them. In `numbers` it's also
        `Float::show`, which makes an integer of a float.

      Not in this box:
      - 47 modules of 8 crates aren't read for ARM64, 11 of them among `flat`'s 1318. Each is
        [named, with what stands in for it](../compiler/backend/arm64/README.md#what-quick-leaves-out).
      - The theorems of five crates (`flat_ir`, `static_loads`, `mir_library`, `specializer` and `flat`) have premises about hidden fields of
        library types. Only a verdict supplies those. M7.8's verdict over `mac_followed` and `chosen` does, and says no more than
        that they are met.
      - That folding reads of constant statics keeps what a program does, and that the finished program joins the right functions (M7.8).
      - The order that other threads see (M7.4). Of an atomic
        access it's shown here what it does for one thread. The processor's model is
        trusted, as for the baseline.
    - [x] **O3.** The original's O3 passes choose the instructions, and each ARM64 word that comes out of them is from a proved encoder: the
      words of an instruction do what the passes' own proofs take it to do. The pass that puts the function together is proved too: each
      branch, table entry and address reaches its place, and no flag that is read later is lost. This holds for native O3 (`object -O3` and
      `build -O3`) in a compiler built with `--proved-quick`. In `build.sh --o3` LLVM writes the code, and no proof here covers it.
      An instruction without proved words refuses its whole function, which then gets Quick's code, or the baseline's if Quick refuses it too.
      - **How much gets O3's code.** Of 599 to 654 functions in each of the programs below, one or two are Quick's and none the baseline's. Before, at
        `5f1f21c37`, the baseline had 57 % of the code of `compress`, which took nearly all of its time. **Larger code has more left over.** The
        compiler itself, built at `53b6d1b05` with `-O3`, has 53,909 functions. O3 left 2,721 of them to Quick and 982 to the baseline. Measured by
        their size in a Quick object of the same build, those found in it are 7.1 % and 3.0 % of the code. In `resolve` and its 25 crates that build
        said 580 times that a function was left over. With words for `BLSR` and `BLSI` and for a shift of memory where flags are read, at
        `64ac71da4`, it says so 86 times. What is left is mostly instructions that have no words at all, vector operations, `MOVSX` and `CDQ` first.
      - **Speed: O3's programs are now as fast as the released Quick's, or faster, in these five.** The released Quick isn't proved, and it
        optimizes less. We have no released O3 for native ARM64 to compare with. Cycles on an Apple M1 as a multiple of the released Quick's, the median
        of 40 rounds, with two proof jobs beside ([measured](../compiler/backend/arm64/performs/o3-times.measured.json)), at `2e9e479d9`. The programs
        were built without the proof check (`--unproved`):

        | Program | O3 now | 95 % interval | O3 at `5f1f21c37` | Code, bytes | Code against the released Quick |
        | --- | --- | --- | --- | --- | --- |
        | `compress`, level 1 | **0.995** | 0.984-1.008 | 1.04 | 370,208 | 1.81 |
        | `compress`, level 6 | **0.718** | 0.713-0.723 | 14.2 | 370,208 | 1.81 |
        | `compress`, level 9 | **0.733** | 0.725-0.736 | 19 | 370,208 | 1.81 |
        | `decompress` | **0.942** | 0.930-0.956 | 6.8 | 222,304 | 1.45 |
        | `trees` | **0.881** | 0.876-0.883 | 2.3 | 201,296 | 1.41 |
        | `numbers` | **0.989** | 0.987-0.990 | 4.8 | 234,752 | 1.41 |
        | `atomics` | **1.000** | 0.998-1.002 | 1.00 | 197,744 | 1.42 |

        At level 1 and in `atomics` no difference can be seen. The numbers for `5f1f21c37` are from 15 rounds in an earlier run, and level 9's
        is from another run, which file copying disturbed. Calls have changed since, as for Quick, and this commit's own programs haven't been timed.
      - **Checked from nothing on GitHub**, 24 December, commit `5f1f21c37`, which has the baseline, Quick and O3 together, for ARM64 and x86-64:
        [run 51574876837](https://github.com/punnerud/rattle-mpe/actions/runs/51574876837). All 2013 steps in 46 jobs were accepted,
        and none was reused. 637 of them are O3's: contracts, the theorem and typing of its 15 crates, and what the next two points say.
        Seven of the 15 have code. The other eight are lemmas that those rest on.
        28 of the steps compare the processor's model with a real processor. No Mac was free for them at first, so GitHub ran those again. The model
        agrees with GitHub's Mac and with an M3 Pro here (macOS 26.7.2) in all 13500 cases, and each refuses 27 wrong models. That is a test,
        not a proof. The verdict names the crates that are accepted in part, and what is left out of them.
        O3's and Quick's steps were also compared with an earlier run that had a store: 713 have a counterpart there, and it had taken 704 of
        those from its store. The other 337 were accepted on GitHub all the same, and only the comparison lacks them.
      - **Wrong variants: all 367 are refused, and each refusal shows that the variant is wrong.** Two controls are accepted, as they should be. GitHub ran
        them without reuse in the check of 25 December, below. The first list, of 239, had 88 refusals that showed nothing, because a lemma
        still spelled the old word. We found that after the box was ticked, and rewrote them. The latest addition is a
        compare-exchange without its barrier, which was accepted until the processor's model asked for the barrier.
      - **AnTT's second checker** read O3's theorems on GitHub too, with two kernels: 23 theorems, none of them on an axiom.
      - **Tests.** Of 921 of the original's tests with native O3, 900 pass and 21 fail. 19 of these fail with the baseline too. The other two,
        `ffi/reserve` and `ffi/chosen_reserve`, differ from the baseline: they recurse without end and have to run out of stack, and O3 makes
        that recursion a loop, so they never end. The pass that does it is the original's, for x86-64 too. The original doesn't run these
        two at O3, and we haven't on x86-64.

      Not in this box:
      - 13 modules of the original's proofs, all about x86's bytes, processor and linker stubs. No word that O3 writes rests on one, and
        [each is named, with what stands in for it](../compiler/backend/arm64/README.md#what-o3-leaves-out).
      - The theorems of the six crates `arm64_performs`, `o3_emit`, `to_mid`, `o3_passes`, `o3_pipeline` and `o3` have premises about hidden fields
        of library types, as Quick's have. M7.8's verdict meets them, as it does Quick's.
      - What the program means as a whole: that the passes on MIR keep it, and that the finished program joins the right functions (M7.7, M7.8).
        27 crates of the compiler have code, rest on a file of ours, and have a theorem that is checked for x86-64 only. They are
        [named here](../tools/arm64-port/M7/UNCHECKED.md), and the step that sends a refused function to Quick is in one of them.
        (Since then M7.7 added checks of the passes over MIR for ARM64, and 15 crates are left.)
      - The order that other threads see. O3's theorems are about one thread, and of an atomic access they show what it does for that thread.
        The processor's model asks for the barrier after a `CASAL`, so a compare-exchange without it is refused. It was accepted before the model
        asked. That the barrier is enough is M7.4's proof, under our rendering of Arm's rules. The processor's model is trusted, as for the baseline.
      - Loads, stores and arithmetic with memory haven't been compared with C on as many inputs as the rest.
      - O3 uses no vectors of 256 bits, as on an x86-64 processor without AVX2. A constant takes four words, for now.

      **The proof found a fault.** The wrapper of a shared generic function read the first slot of a table that another thread may be filling, with a
      plain load. On ARM64 a later slot could then be read as empty. It is `LDAR` now. A C program with those instructions saw it 36,234
      times in 1,018,310,656 reads with the plain load, and not once in 911,753,260 with the new one. No test had shown it. The original
      is right on x86-64, which keeps loads in order.

    [Encoder inventory](../tools/arm64-port/M7-inventory/) and [instruction proofs](../tools/arm64-port/M7-steps/README.md)
  - [x] **M7.2 — MIR lowering.** Prove that each MIR operation and control-flow edge
    preserves values, observable effects and traps when lowered to ARM64.
    **The tick is about each function's code**, for the baseline, and for Quick and native O3 in a compiler built with `--proved-quick`:
    it does what its MIR says, its panics and stack overflows included, as one thread sees it, where the runtime's routines that it calls do
    their part. **It isn't about a whole program:** a whole Mac image is M7.5, where `mac_program_follows` covers a Mac file, with limits named there, and where the one
    for Linux's file leaves out smaller programs with very many pointers in statics; no program has yet been shown to pass through the whole
    Quick or O3 composition, from its MIR to its process (M7.7, M7.8); the order that other threads see is M7.4's; macOS's routines and C are M7.6; and the compiler
    as a whole has no verdict on ARM64 (M7.8).
    For the baseline, `arm64_implements` says it of a program in memory that has what
    [our generator's specification](../compiler/backend/arm64/README.md#what-is-proved) asks, with an example program that meets every
    premise, and the generator's own functions are proved to write such code. For Quick (`flat`) and native O3 (`o3`, through every pass
    after the MIR that it's given), each function that they compile has `IsCompiled`, which says the same of a direct call. A function that
    they decline goes to the next generator. `codegen`'s theorem puts the code of any such backend into one image of less than 2 GiB, the
    ELF file of the linker for Linux, which the Mac compiler doesn't write. For a Mac, `mac_objects` says that the objects of a verified
    program hold its code and statics, by the baseline or, with `-O3`, of the program that the passes over MIR made of it, by O3,
    Quick or the baseline; not yet that `arm64_implements` applies to them (M7.6). Accepted on GitHub in [run 51808029649](https://github.com/punnerud/rattle-mpe/actions/runs/51808029649),
    with 0 faults. It takes the steps whose input didn't change from earlier runs, and GitHub marks such a run as failed on purpose:
    only a full check of one commit ends green.
  - [x] **M7.3 — Registers and calls.** Prove register allocation, spills, stack alignment,
    argument passing, register preservation and return behavior.
    **The tick is about calls between compiled functions**, of all three generators (Quick and native O3 in a `--proved-quick` build):
    arguments in registers and on the stack, the result, the return to the caller, the registers that a callee has to keep (X3, X5 and X12
    to X15) and a stack pointer, X4, that is aligned at each call; compiled code never writes SP. **The limits of M7.2 hold here too:** no
    whole Mac image (M7.5), no program shown through the whole Quick or O3 composition, from its MIR to its process (M7.7, M7.8), thread order and a thread's start in M7.4, and calls between
    C or macOS and Rattle, with what a call from C keeps in a new thread too, in M7.6.
    These are in the statements of each generator's functions. Registers and spilled values are part of each function's proof. For native
    O3 the search for registers isn't trusted: `check_alloc` checks what it finds, and the passes' theorem says that a function with its
    registers allocated refines the graph that they were given. [Two linked calls](../tools/arm64-port/M7-arguments/) exercise integer
    and mixed arguments across registers and the stack. Accepted on GitHub in [run 51808029649](https://github.com/punnerud/rattle-mpe/actions/runs/51808029649).
  - [x] **M7.4 — Memory and concurrency.** Prove loads, stores and bounds checks.
    Relate atomic operations and thread synchronization to the ARM64 memory model.
    **The tick is about** programs that `mac_threads_follow`, `mac_optimized_threads_follow` and `mac_quick_threads_follow` take: a
    verified program that `macho_image` wrote, with no C of its own, whose text passed the check of its barriers. Each thread is
    followed to its first call of libSystem that has no stand-in. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113) on `f730f1685` (3767 steps, no faults),
    with the wrong variants refused. Trusted: our rendering of Arm's rules, and what is assumed of macOS
    ([`UNCHECKED.md`](../tools/arm64-port/M7/UNCHECKED.md)). Not in it, and in M7.6 and M7.8: the calls without a stand-in, a thread's
    end and `join` (accepted since, not yet from nothing on GitHub), C.
    In [the proved baseline](../compiler/backend/arm64/README.md#what-is-assumed), each access that the proofs count
    as atomic is SWPAL, LDADDAL, CASAL, LDAR or STLR: the processor's model lets no other word make one, nor an update whose
    result goes to XZR. LLVM's O3 isn't covered. The order that those give is assumed as a part
    of the CPU model, which itself runs one thread. **That a thread sees the fixed words of a shared table in order** is covered by
    the theorem from a safe source below, under its premises: it takes every access of a run and has no premise about tables, and each
    load gets what turns of the threads give (`gets` and `written` of `InSource` in
    [`Sourced.antt`](../compiler/backend/arm64/darwin/lemmas/Sourced.antt); `runs_in_turns_from` in
    [`Safe.antt`](../compiler/backend/arm64/theorems/lemmas/Safe.antt) for runs in which no thread is started). The routines of the
    Mac runtime have no lock of their own: their atomic words are the three `STLR` with which a start hands its words over and the
    `SWPAL` that enters `main`. A lock in Rattle code is MIR code of the program, covered in the same way.
    Loads, stores and bounds checks of one thread are part of each generator's own theorem (M7.1 and M7.2).
    **Of a built Mac program** there is a theorem about threads: `mac_threads_follow` in
    [`MacFollows.antt`](../compiler/backend/arm64/darwin/lemmas/MacFollows.antt), accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750). What it
    says of output, of the report's word and of failed calls came after that run, and is accepted
    [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52231525913) too. It takes
    the baseline build's verdict and it assumes macOS. The `-O3` and `--dev` builds have their own,
    [`mac_optimized_threads_follow`](../compiler/backend/build/mac/followed/lemmas/ThreadedOptimized.antt) and
    [`mac_quick_threads_follow`](../compiler/backend/build/mac/followed/lemmas/QuickThreaded.antt), accepted
    [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113) on `f730f1685`. They go through the same proof (`mac_held_threads_follow`) and say less of the
    source: that no run has a race, and what each thread reads and writes, are said of the program that the passes or the
    quick stage made; of the verified source, only that some run of it shows what is seen (`shown_of_source`). That their
    premises about `dyld` and macOS can all hold is shown (`mac_optimized_threads_applies`, `mac_quick_threads_applies`);
    no lemma builds a program that meets the premises about the build. The build's line says "yes" or "in part" of a program with
    threads by these theorems (under M7.6).
    Its limits are those in [`UNCHECKED.md`](../tools/arm64-port/M7/UNCHECKED.md):
    the theorem assumes nothing of our own code about a run: that each run goes through the barriers around the runtime's calls
    and the start of a thread is proved of a build whose text passed the check; a thread is followed to the step before its first call of libSystem that has no stand-in (a failed call doesn't
    end that: `errno` is read through words that have stand-ins), so of `pthread_exit` it is followed to the step before its exit call, join reads memory written before
    that, and that the thread is gone isn't said; of the 95 names that a build covers, 82 are followed
    (`tests/rattle-mac/followed_names.py`), `getsockname`, `getpeername`, `accept`, the nine `getsockopt` options and `poll` among them since 30 December, `openat`, `mkdirat`, `unlinkat`, `fchmodat` and `fchownat` since later that day (two statements of the theorem about a safe program, `rest_is` and `finished_silent`, say nothing at a word of a path: `UNCHECKED.md`), `chdir` and `fstatat` since that evening, and `readlinkat` since 31 December. `sendto`, `nanosleep`, `fstatat` and `readlinkat` are more than one word of the model: a run cut between two of them has the reply on the trace already; of what is written, it says each followed thread's own calls of `write` and `read`
    (`thread_heard`, and its limits in `UNCHECKED.md`), nothing of the order between threads. Past a thread's last access (from its start, for a thread that has made none), `goes_to` takes each thread
    that the process has on to a step that the reader names, its calls of `close` and the like on the trace, and `ends_there` says that where it
    stands at `_exit`, C's `exit` or `pthread_exit` the model's process can end with that status, or lose that thread. `return_ends` draws the
    end from facts about the run alone (`StopsAtReturn`), but no concrete program has been shown to meet all of the
    theorem's premises with threads. A thread
    that is started after its parent's last access and never touches memory isn't followed, and nothing shows that a given
    run comes to its exit with the source's status (M7.8, `UNCHECKED.md`); and no
    lemma shows that a given process run gets to `main`, no run of a particular built program is shown to meet the premises
    inside the conclusion, and no run of one is shown with a page unmapped. A guard (`guard_turns`) shows that the premises
    of the finite part can be met: by each schedule of turns that meets its conditions, two of them over the runtime's words
    as data. For every program that the theorem takes, and for any chooser of threads, there are turns that meet them, with a
    named reason for each proposed thread that takes none (`ThreadsTurns.antt`; not computed for any program, and `main`'s
    first turn takes a premise on one word of the file). Where the chooser's turns go on for ever (a hypothesis about program and
    chooser), their one run meets the premises of the endless part too (`built_endless_meets`), given whether some turn of it
    starts a thread, takes a step or gives a thread its next access (excluded middle gives those, a hypothesis and no axiom).
    `words_are`, beside the theorem in `MacFollows.antt`, says that the words that the theorem speaks of (`word_at`) are the
    built program's. **Where a thread's run stops.** A thread is followed to its first call of libSystem that has no stand-in.
    Among those calls are opening files and `recvfrom`, and a thread may hold a lock there.
    If `main` makes such a call before it starts threads, no other thread is covered. Not covered either: that `join` does what
    `std`'s `join` says; a thread's end. The memory model is our own rendering of Arm's rules, and is trusted.
    Below it, [`order`](../compiler/backend/arm64/order/README.md) assumes of macOS's kernel, from reading XNU's source and
    not from Apple's promise, that the mapping call writes its address after it has mapped.
    **From a safe source to threads on ARM64.** [`order`](../compiler/backend/arm64/order/README.md) proves that each run that Arm's rules allow
    is one in which the threads take turns, if no such run has a race. For x86 the original proves that a safe source never races
    (`refinement/threads`), and its proofs take any processor. We reuse its invariant, and what it says of two plain accesses, of a
    plain one and an atomic one, and of unmapping. The parts:
    - [x] The compiler's own words meet what `order` asks of a program, by the few forms that its atomics have. Shown of the words that a
      generator writes (the three boxes on atomic words below), and of a whole built program whose file passed the check of its text:
      [`mac_held_threads_follow`](../compiler/backend/arm64/darwin/lemmas/MacHeldThreads.antt) takes the words and the calls of
      libSystem from the build (`words_are`, `words_given.to_system`) and asks of a run no barrier of ours
      ([`NeverBad.antt`](../compiler/backend/arm64/darwin/lemmas/NeverBad.antt)). `mac_threads_follow` (baseline),
      `mac_optimized_threads_follow` (`-O3`) and `mac_quick_threads_follow` (`--dev`) use it. Of a run it takes `HasUnfenced` (the
      graph has the run's accesses) and what Arm's processor and macOS order (`HasProcessorCrossing`, `HasSystemCrossing`).
      Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113).
    - [x] The original's invariant also says that no two threads' next accesses race, all along a run (`threads_never_race`), and that what
      one may read plainly stays whatever the others do. x86's final statements stay as they are.
    - [x] Our accesses, of which LDP has two, are actions of the original's instructions. Shown however a plain load or store is cut into
      pieces: each piece is allowed, and all of them together are the processor's one step (`piece_acts` and `last_retires` in
      [`Acting.antt`](../compiler/backend/arm64/theorems/lemmas/Acting.antt)). An atomic access is one action (`in_one_retires` in
      [`AtOnce.antt`](../compiler/backend/arm64/theorems/lemmas/AtOnce.antt)). A run's accesses are such pieces
      ([`Pieces.antt`](../compiler/backend/arm64/theorems/lemmas/Pieces.antt)).
    - [x] Each run in turns is a run of the original's process in which every store lands at once
      ([`InProcess.antt`](../compiler/backend/arm64/theorems/lemmas/InProcess.antt)). So a safe source gives the premise that no run in turns has a
      race (`never_race_in_turns` in [`Safe.antt`](../compiler/backend/arm64/theorems/lemmas/Safe.antt)), but for the gap below. It,
      `runs_in_turns` and `never_race_on_macos` start where the kernel fills nothing, as at a program's start: a start in the middle of
      `getsockname`, `getpeername`, `accept` or `getsockopt`, or of another call whose buffer the kernel fills, isn't covered, since memory would
      lack what an earlier word stored. Accepted
      [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802). All 45 wrong variants of these proofs are refused. 14 of them show that a wrong step is found out. The other 31
      weaken what a proof is given, and show only that it is used.
      Since that run the theorem has lost two premises (the next box, and the one on closed pages). That form is accepted
      [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902) too.
    - [x] **Atomics of different sizes need no premise.** `never_mixes` is gone from `source_theorem` and what it rests on: the two pairs
      of different sizes that MIR lets pass both read, and [`order`](../compiler/backend/arm64/order/README.md) counts no such pair as a
      race. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750).
    - [x] A program with threads that meets all premises of `never_race_in_turns` at once. All are met for one thread, by the Table program
      ([`Turns.antt`](../compiler/backend/arm64/darwin/lemmas/Turns.antt)). For threads that are started as the run goes, see "Thread starts" below:
      `guard_turns` meets every premise inside the finite part of the theorem about threads, and `TurnsMeet.antt` does so for turns of
      every built program that the theorem takes, which aren't computed. Computing a schedule for a
      program that starts its thread with `std` would take 753,688 turns of `main` to the start ([UNCHECKED](../tools/arm64-port/M7/UNCHECKED.md),
      29 December); no such schedule was made.
    - [x] **Calls of the system.** For `mmap`, `mprotect`, `munmap`, `pthread_create`, `write`, `read`, the waits, wakes and yield, the
      mapping call and the calls by name under M7.8, `calls_reach` in [`Reached.antt`](../compiler/backend/arm64/darwin/lemmas/Reached.antt) shows that the import's words reach
      the function with the same request (`to_system`), from the import's stubs and an assumption about macOS (`GuardedAlone`: `dyld` gives thirty
      functions addresses of their own). `built_calls_reach` in [`CallPlaces.antt`](../compiler/backend/arm64/darwin/lemmas/CallPlaces.antt)
      has it for all of them of a linked and loaded program, and `mac_threads_follow` gives it for the built program's words
      (`words_given.to_system`), and so do the theorems of the `-O3` and `--dev` builds. `order` asks for a barrier
      on both sides of each call that maps or unmaps pages, and the runtime's words have both: `mmap` and both `munmap` of
      `spawn_itself`, the mapping call of `map_pages` and the `munmap` of `unmap_pages`
      ([`ThreadBarriers.antt`](../compiler/backend/arm64/darwin/lemmas/ThreadBarriers.antt), which also gives the form `IsCalled` of
      `order` from the words as linked). `order`'s premise on a run (`IsCompiled.calls` in [`Fenced.antt`](../compiler/backend/arm64/order/lemmas/Fenced.antt)) is
      asked of each step, so the two `munmap` of `spawn_itself` may go to one stub. That no run jumps in between the `DMB ISH` and
      the `BL` is proved of a build whose text passed the check (the box two below), so the threads theorems ask no barrier of a
      run. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113). `order` asks no barrier around `mprotect`, `read` and `write`, which map and unmap
      nothing, so nothing is said of a jump past one there. Their buffers are accesses of the calling thread at the call's place in
      program order, so an acquire and a release order them like any other. What is left, assumptions about macOS first, is in
      [`UNCHECKED.md`](../tools/arm64-port/M7/UNCHECKED.md).
    - [x] **A start of a thread has its barrier.** `source_theorem` takes `barrier_at`, `is_form`, `to_call` and `to_link`
      ([`GatedRun.antt`](../compiler/backend/arm64/order/lemmas/GatedRun.antt)). For the words of a build that passed the check of its
      text, `mac_threads_follow` no longer asks any of them of a run: [`NeverBad.antt`](../compiler/backend/arm64/darwin/lemmas/NeverBad.antt)
      proves that no run jumps past the barrier. In their place it takes what Arm's processor and macOS order across a call
      (`HasProcessorCrossing`, `HasSystemCrossing` in [`Crossing.antt`](../compiler/backend/arm64/order/lemmas/Crossing.antt)).
      Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113).
    - [x] **A call that maps or unmaps has its barriers.** `HasEvents.is_fenced_before` and `is_fenced_after` are assumed of no
      run: for the words of a build that passed the check of its text,
      [`NeverBad.antt`](../compiler/backend/arm64/darwin/lemmas/NeverBad.antt) proves both (`barred_of_run`,
      `barred_of_endless`), and the theorem takes `HasUnfenced` of a run. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113).
    - [x] **Pages that a call has closed.** What memory holds there is what was there before, and the turns have what the words of the
      closing store. The theorems say nothing of the bytes out of use (`IsOut` in [`Landed.antt`](../compiler/backend/arm64/theorems/lemmas/Landed.antt):
      not loaded, not mapped, no thread has them), so no premise says what `mprotect` stores. No thread sees the difference: a new grant,
      which zeros such a byte, is the only way back to it. Instead `to_system` says that the way to a call maps no closed page and makes
      none of its bytes stable. So `ClosesKeep`, the premise about what `mprotect` stores, is gone. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750).
    - [x] **Pages that go from one thread to another by way of the kernel.** Shown for two threads, one that unmaps a page and one that maps it:
      no order of turns has a race, and the new owner loads 0 on ARM64 ([`Mapped.antt`](../compiler/backend/arm64/order/lemmas/Mapped.antt)).
      The theorem above takes a program that does this: the process's calls and the kernel's table are joined (`Tabled.antt`, `InProcess.antt`). Accepted
      [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802). That the new owner loads 0 in every run that Arm allows (`new_page_on_arm64`) is said of a graph of the
      run that is given, and no graph of those two threads is written out. A whole graph, formed and allowed, is shown of a run in which
      a second thread gets the page that the first gave back, and loads 0
      ([`WitnessHandover.antt`](../compiler/backend/arm64/order/lemmas/WitnessHandover.antt): another program than that
      lemma's, where the second thread is started by a
      call), and of one thread that maps, unmaps and maps again (`WitnessUnmap.antt`); each is one run, which takes turns. Both are accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113).
      It rests on two assumptions about macOS. The first: all mappings and unmappings in a process happen one at a time, each sees the table the one before
      left, and a page is given out only if it's free there. In xnu-12377.1.9 `vm_map_enter` and `vm_map_remove_guard` take
      `vm_map_lock(map)`. The second: an unmapping is done with the page before the table shows it as free, and a page given to a process reads as zero,
      whatever was there before. The program's own barriers aren't enough without that, and it isn't enough without them, which is shown (`Reused.antt`).
      The lock's acquire and release are what we found for it. We haven't followed every path there, and Apple promises none of it.
      The original likewise takes from Linux what its `mmap` and `munmap` do.
    - [x] The memory that the allocator hands from one thread to another without a call. The allocator is MIR code of the program, so
      the theorem from a safe source covers each handover as it covers all other code, under its premises: `source_theorem`
      (`gets` and `written` of `InSource` in [`Sourced.antt`](../compiler/backend/arm64/darwin/lemmas/Sourced.antt)), and
      `runs_in_turns_from` in [`Safe.antt`](../compiler/backend/arm64/theorems/lemmas/Safe.antt) where no thread is started. No premise
      tells one address from another. `mac_threads_follow` has it of a built program (baseline; the `-O3` and `--dev` theorems have it
      of the program that the passes or the quick stage made). The older
      [list](../compiler/backend/arm64/order/HANDOVERS.md) of the handovers, read off the source, isn't needed for this. Accepted
      [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902).
    - [x] What the assembler writes for each atomic instruction gives just the acquire, release or swap that the order proof uses
      ([`Ordering.antt`](../compiler/backend/arm64/theorems/lemmas/Ordering.antt)). Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802).
    - [x] **The barrier after a compare-exchange.** `DMB ISHLD` is the next word after every `CASAL` that the baseline, Quick and O3 write, and
      it always runs. The processor's model takes no step at a `CASAL` without it (`IsFollowed` in
      [`Chip.antt`](../compiler/backend/arm64/processor/specs/Chip.antt)), so each generator's own proof has to show it, and the theorem above gets the
      barrier in each run in turns from that (`keeps_barriers`). The theorem also asks that no place that stands for a call has that word in the
      image. `Chosen.antt` now picks the words so that this holds for every image (`isn't_barrier`). Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802).
    - [x] **The atomic words of Quick and O3** have their own emitter, `performs/src/syncing.rt`. Each instruction's words give just one acquire,
      release or swap ([`Ordered.antt`](../compiler/backend/arm64/performs/lemmas/Ordered.antt)). Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52051676027) (every proof job
      of that run found no earlier step to take).
    - [x] **From MIR to the words**, for the baseline, Quick and O3. Wherever a thread carries out an atomic operation or a fence of MIR, the word
      there is `LDAR`, `STLR`, `SWPAL`, `LDADDAL` or `CASAL`. It makes just that access, and a `CASAL` has its barrier as the next word
      ([`InCode.antt`](../compiler/backend/arm64/theorems/lemmas/InCode.antt), and for each generator
      [`Generated.antt`](../compiler/backend/arm64/theorems/lemmas/Generated.antt)). It follows from what each generator's own proof
      already promises, and holds with the steps that macOS adds. It says nothing of words that no thread runs. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802).
      Four of the 45 wrong variants above are about this: three are refused at the claim, and one only shows that the premise about the
      system is used. Two more, about `Chosen.antt` and macOS's own steps (`Silent.antt`), are refused at the claim too.
    - **An exception, by name: the older encoder.** Only builds of the compiler with the experimental options `--compact`, `--quick-arm64` or
      `--m6-...` have it ([`build-native.sh`](../tools/release/build-native.sh)). It writes the barrier after every compare-exchange,
      which a test checks, but nothing is proved about it.
    - Wrong variants, sorted by what their refusals show. Order between threads: 183 refused, of which 50 break the code or what a word means, 98
      show only that the proof uses a premise, and 35 show nothing. AnTT alone refused them, with stored results, on copies of the files. The
      wrong variants of the theorem about a process are the 45 above.
    - [x] **Thread starts.** [`order`](../compiler/backend/arm64/order/README.md#threads-that-a-program-starts) has it for the words that
      run: a run with an end that Arm's rules allow, in which threads are started as it goes, is one in turns, if the code with a gate for
      each new thread has no race (`threads_in_turns` in [`Spawned.antt`](../compiler/backend/arm64/order/lemmas/Spawned.antt)). A small
      run meets all that it takes ([`Handed.antt`](../compiler/backend/arm64/order/lemmas/Handed.antt)), and with its store after the call
      there is a race ([`Late.antt`](../compiler/backend/arm64/order/lemmas/Late.antt)). An earlier form of this, and of the theorem from a safe
      source below, was accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52051676027), and so was [the present one](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750).
      **From a safe source, on macOS** (`source_theorem` in [`Sourced.antt`](../compiler/backend/arm64/darwin/lemmas/Sourced.antt)):
      for a program whose calls start threads as it goes, and a run of its words with an end, there are turns of the words as they lie,
      without gates, that the process of the source follows and that have no data race. It takes `IsDarwin`, that each call that starts a
      thread asks for that start (`asked_for`) and that the registers of each started thread are ready (`starts_ready`). Where the turns begin it asks only where the program's first
      thread stands (`IsBegun`); before that it asked it of every thread, which no program whose new thread takes a step could meet. Of `source_theorem` alone, **no program is shown to meet every premise at
      once**; of a built program, `mac_threads_follow` has the premises about the program from the build. Premises that only the Mac's theorem has, because it has words apart from the process, and that are
      still left to whoever uses it: parts of `to_system`, `asked_for`, `all_started`, `starts_ready`, `as_origin`, and how
      the run is cut into accesses. Those about the run of the words and its starts are met by the small run
      ([`HandedStarts.antt`](../compiler/backend/arm64/darwin/lemmas/HandedStarts.antt)); those about the source program and its
      process aren't. That a thread's end and a join do what std's `join` specifies isn't proved (moved to M7.6). That what a thread wrote before an atomic
      store is found by the thread that reads that store, as `join` does with `is_done`, is `finds_later` and `gets_written` in
      [`Joined.antt`](../compiler/backend/arm64/order/lemmas/Joined.antt), about turns (accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902)).
      **A run without an end** (`endless_theorem` in [`EndlessRun.antt`](../compiler/backend/arm64/darwin/lemmas/EndlessRun.antt)): each
      finite part of what a server has done is allowed by its source. It assumes of an endless run that only finitely much has been done at any
      moment (`finitely`), which Arm's rules alone don't say. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902). Not claimed: that the whole endless run is one endless run of the
      source; the turns of a larger part needn't begin with those of a smaller one. Nothing is said of progress or of fairness.
      Assumed (`all_started`): no thread runs the program's words except the first and those that a granted `pthread_create` of the
      run started. `mac_threads_follow` and its two siblings put this to a built program (above), with the premises that are left in
      `UNCHECKED.md`. Until 28 December it assumed too much of the processor (a dependency by the other half of `STP`), and so said
      nothing of a run where Arm lets such a store go first; it asks less now. Not covered: a program whose own C code (or a C library it links) starts threads that call back into Rattle, gives
      libdispatch a callback into it, or installs a signal handler that runs Rattle code (a handler interrupts a thread at any step,
      which the thread model hasn't).
      **What it speaks of.** A thread is followed through the calls that have words: those of "Calls of the system" above, fifteen calls
      that touch no memory and four with one buffer of the caller's (under M7.8), and the calls
      that show nothing (such as `pthread_self`, `pthread_detach` and `__error`). Its run stops at any other call of libSystem. We read this
      off the words; no theorem states it, and no run of a particular built program is shown to meet the premises.
    [Indexed loads and stores](../tools/arm64-port/M7-addressing/) cover four addressing modes.
    [Exclusive access](../tools/arm64-port/M7-exclusive/) models one address and width.
    [Atomic increments](../tools/arm64-port/M7-fetch-add/) and
    [acquire/release visibility](../tools/arm64-port/M7-rmw-sync/) cover selected operations.
    **X18 to X29.** macOS keeps X18 for itself, and C's functions have to leave X19 to X29 as they were. O3 and Quick look at each word of their
    finished code and refuse a function with a word that may write one of them: O3's function then goes to Quick. Their theorems say that the code
    they hand out has no such word, and `arm64_leaving` that such a word decodes to nothing or to an instruction that leaves those registers alone.
    Of the baseline, `arm64_theory` says the same of each instruction's own words. These are accepted with the proof store, not from nothing, for
    the sources as for x86_64-linux. Before a Mach-O writer fills in a relocation, it asks that an instruction of the relocation's kind stands
    there, and refuses the program otherwise. `arm64_theory` says of each such filling that words by the rule stay by the rule, and of a
    definition's whole list of relocations, filled in one after another, that they do if every relocation fills in an instruction, lies
    inside the code and passed that look (`relocated_low`); they need not lie apart. Not covered: that this is what each writer's caller has,
    data words among the code, relocations that Apple's `ld` fills in, the ELF linker and relinking, routines written by hand, and C.
  - [x] **M7.5 — Linking.** Prove that [relocations](../tools/arm64-port/M7-relocations/README.md)
    and Mach-O layout preserve code and resolve targets correctly at the loaded address.
    **The tick is about** a file that `macho_image` writes and `dyld` loads, for the programs that `mac_program_follows` takes; what is outside
    is listed below. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750) on `e9beb3442`, with its wrong variants refused.
    Programs that link in C: M7.6 (moved there 27 December 2026).
    **What `macho_image` writes.** `write` ensures [`IsLinked`](../compiler/backend/macho/image/specs/Image.antt) of every file that it
    returns: `link`'s layout with 16 KiB pages, its relocations filled in, every branch reaching its target, and the file byte for
    byte. It has no count of pointers, and no size limit but 128 MiB of code, 4 KiB of thread locals and 4 GiB of file.
    **What the loaded program does.** `mac_program_follows`
    ([`MacFollows.antt`](../compiler/backend/arm64/darwin/lemmas/MacFollows.antt)) is proved, with no lemma open: a verified program that
    `macho_image` wrote and `dyld` loaded does only what its source allows.
    [`ProcessMac.antt`](../compiler/backend/arm64/darwin/lemmas/ProcessMac.antt) shows that what it assumes of `dyld` and macOS can
    all hold at once for every built program, and applies it, and the fair form, there (`theorem_applies`,
    `fair_theorem_applies`); no lemma builds a program that meets `built` and `verified`. Both take two premises beyond the
    theorem's: `are_bytes`, that the file's values are bytes, which `image::image` ensures of the file it makes, and `is_small`,
    that the file ends below 2^46 - 2^32 - 4096, which every process that the theorem takes gives
    (`ProcessExists.is_asked`).
    **The theorem's scope: no theorem of a whole program covers every program that the Mac compiler accepts.** Outside `mac_program_follows`:
    - programs that start threads (M7.4, M7.8);
    - programs with a static with the number of the input's or another space for tables than the default;
    - programs with more than 128 MiB of code, which our other writer takes with a note that no theorem covers the file (the
      original has no such bound), and verified programs with more than 4 KiB of thread locals, which are refused;
    - programs that link in C (M7.6).

    **With `-O3`** (the passes over MIR, then O3's, Quick's or the baseline's code; M7.7) the theorem is
    `mac_optimized_program_follows`, with a fair form
    ([`Follows.antt`](../compiler/backend/build/mac/followed/lemmas/Follows.antt)): a verified program that was built with the
    passes, written by `macho_image` and loaded does only what its source allows. It asks what `mac_program_follows` asks, of
    the objects of the passes' MIR, and says less in one point: that a run of the source which explains what was seen exists,
    not which. [`Together.antt`](../compiler/backend/build/mac/followed/lemmas/Together.antt) shows that the premises about
    the process can all hold at once. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52174450072).

    **What it covers:** a program on one thread, with no C of its own, written by `macho_image`, with the default table
    space and no static that holds a number of the input's. It says nothing about the program's getting to `main`: a run is
    either past it or still in our start, or gave up there. That a source run which explains what was seen exists is what
    it says of the source. Trusted: the front end, the thin driver code, `dyld`, macOS and the model of the CPU. The
    premises about the compiler's hidden fields are met by M7.8's verdict, which says no more than that. No lemma builds a program that meets `verified`
    and `optimized`: that is what the build's run says.

    **A dev build** (Quick's code, M7.7) has `mac_quick_program_follows`, with a fair form
    ([`Quick.antt`](../compiler/backend/build/mac/followed/lemmas/Quick.antt)): the theorem is that of the program that the
    objects hold, carried back to the source. It asks what `mac_optimized_program_follows` asks and covers the same, with
    the same limits. The check behind "covered: yes" reads the source's functions; that the program which the objects
    hold asks the system for nothing more is part of what the build's record says.
    [`QuickTogether.antt`](../compiler/backend/build/mac/followed/lemmas/QuickTogether.antt) shows that the premises about
    the process can all hold at once, for every verified program that the quick stage built with "covered: yes", with a
    kernel that answers a `write` and an `mmap`. No term of the build's record exists for a particular program: it comes
    from the compiler's contract on a real run (`UNCHECKED.md`).

    The contract of the command line tool's `image` covers from the objects that it is given to the exact bytes that are
    handed to `disk::write_executable` (the premise `written_is` and the linked file); it is checked on the x86-64 build.
    Trusted: the unconfined driver code that passes the build's objects on to it, writes the file and prints the line
    ([the driver](THREAT_MODEL.md)). That is more than the original trusts on Linux for a build that its verdict proves: there
    a contract says that the bytes written are built from the verdict's crates. The port has no such contract yet
    ([what stays trusted](../tools/arm64-port/M7/UNCHECKED.md#what-the-macs-cli-does-between-the-objects-and-the-writer-27-december)).
    An [offline branch layout test](../tools/arm64-port/M6-layout/) checks
    short and long jumps against exhaustive choices on small inputs.
    [Displacement proofs](../tools/arm64-port/M7-relax/) cover simultaneous edits.
    [Object layout](../tools/arm64-port/M7-rto-layout/) covers two text batches,
    including the function addresses after rebasing and binding.
    The [object format](../compiler/backend/object/)'s and the [linker](../compiler/backend/link/)'s own
    specifications now describe the ARM64 relocations, page sizes and reach. The linker's x86 theorem is accepted in full,
    and so are those of the baseline code generator, the runtime and programs that call C. The object format's
    theorem is accepted too. [What writes Mach-O files](../compiler/backend/macho/README.md) is a crate of its own,
    and its theorem is accepted: its functions meet their contracts, so no input file makes one panic or reach outside its memory. The theorems of
    `cli` and `rattle` rely on that. It doesn't say that the file holds the program, which is only compared with Apple's `ld`. The compilers released before this had an unproved writer. The contracts of all 210 crates of the compiler are accepted. The proved ARM64 baseline uses the same linker, object format and runtime. Of the theory about how the runtime is loaded and run, `runtime_theory`, 42 of 72 modules are checked for ARM64. They are lemmas for other theorems, and the crate has no function of its own. [The other 30](../compiler/backend/arm64/README.md#what-is-left-out) are about x86 and Linux's start and routines, and its main theorem is one of them. For the baseline, [`macho_image`](../compiler/backend/macho/image/README.md) writes
    signed executables from the linker's layout, with a proof of what the file holds. The compiler uses it only where it has nothing else to link in (M7.5). `rattle-prove` gives it no C objects, and a `println!` of `std` was written by `macho_image` in a trial on our Mac.
    The x86 theorems of `resolve` and of `adapters`, the code between C and Rattle, are accepted again after the port broke them.
    For the release of 2026-12-23 the 13 main x86-64 theorems, those of the 8 crates below them that the port changed, and ARM64's were checked from nothing, with the compiler's `typing` step after each. 175 more crates with a theorem, which the port hasn't changed but for the list of targets, weren't run again, nor were the 96 in test folders.
    **The first full check on GitHub** passed on 2026-12-24, from nothing: [865 steps in 17 jobs](https://github.com/punnerud/rattle-mpe/actions/runs/51455722352), of commit 30df9766d.
    It accepted the ARM64 theorems of 22 crates for the proved baseline and the x86-64 theorems of the 13 main crates, with the contracts they need and the `typing` step after each.
    It refused 17 wrong variants of the ARM64 baseline and six errors in the model of ARM64. It doesn't cover what the compiler itself writes for ARM64, nor the compiler that we ship.
    For ARM64, `assembler` (31 of 32 modules) and `x64_linking` (14 of 28) are accepted in part. `macho` had no theorem at that commit. The x86-64 theorems of the other crates weren't run.
    **The latest full check on GitHub** passed on 27 December, of commit e9beb3442: [3621 steps in 61 jobs, no faults](https://github.com/punnerud/rattle-mpe/actions/runs/52133686750), for the baseline, Quick and O3 on ARM64, the
    compiler's shared crates and the library's. It took no step from an earlier run. Some crates are accepted in part; the run's verdict lists their modules.
    **An earlier check** passed on 25 December, of commit f81e74d1e: [2797 steps in 55 jobs, no faults](https://github.com/punnerud/rattle-mpe/actions/runs/51739668030), for the baseline, Quick and O3 on
    ARM64, for the compiler's shared crates, and for the theorems of the library's crates. The compiler's code and the proofs here are that commit's.
    It is put together: 1959 steps are taken from [a run from nothing on commit 0f23a77e3](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802), which had proved them with the same input. All wrong
    variants and the second checks ran again. That earlier run isn't green, for two jobs: one wrong variant of O3's was itself written wrongly, and our list for the second checker had an old
    statement of one definition. Both are corrected. The release of 30 December came without a full run from nothing: its commit's
    proofs were accepted by a daily round, with stored results. A full run from nothing on one commit comes before the next release.

    | Wrong variants | Refused | Accepted |
    | --- | --- | --- |
    | Baseline, one thread | 78 | 0 |
    | Baseline, several threads | 45 | 0 |
    | Order between threads (`order/`) | 183 | 0 |
    | macOS (`darwin/`) | 51 | 0 |
    | Model of the processor | 6 | 0 |
    | O3 | 367 | 0 |
    | Quick | 43 | 0 |

    **Refused doesn't always mean that the mistake was found.** For O3 and Quick each refusal shows the mistake. For the baseline three show only that a premise is used. Those about several threads and order
    were read by hand on an earlier commit, and M7.4 above says how many show something: 50 of the 183, for instance. Those about macOS haven't been sorted like that.
    16 of the baseline's theorems now assume more than in the check before, or are worded differently, mostly because programs may read their arguments, call C and map memory. No conclusion lost a part.
    What they assume of macOS is assumed and not proved.
    It ran on Linux, so it says nothing of the compiler that we ship for the Mac. No proof reads std's own macOS layer.
    That check says nothing of the order between threads (M7.4).
    The original's `lemmas_test` fails on the port. No proof is wrong because of it, but some definitions under `lemmas/`, which that test lets a reader of the specs skip, are part of what our theorems say.
    **A known fault in `rattle-prove`, also in the release of 23 December:** after the proof it compiles the source files again. If one was changed while the proof ran, the
    program isn't the one that was proved. Don't edit the files while it runs. In the release of 30 December the verdict writes the program itself.
    AnTT's record of its Miri run is out of date: the unsafe code of the proved kernel got macOS's `mmap` numbers after it was made. Miri has to run again, and it stands in for `mmap`, so it won't check those numbers for Linux or for macOS.
  - [ ] **M7.6 — Darwin and FFI.** Specify the [Darwin calls](../tools/arm64-port/M7-darwin/README.md),
    error paths and foreign-call contracts. Prove the wrappers against those contracts
    and list the assumptions about external code and the OS.
    **A verified program that calls declared C functions, as far as it goes (28 December 2026).**
    - *Proved:* `mac_declared_program_follows` and `mac_declared_fair_program_follows`
      ([`MacDeclared.antt`](../compiler/backend/arm64/darwin/lemmas/MacDeclared.antt)): built for macOS and started by it, such a program of one
      thread does only what its source allows. The C functions take integers, `bool`s and references to them: `&T`,
      `&[T; N]`, `&[T]` and their `&mut` for an integer `T`, `&bool` and `&[bool; N]`, at most 8 words of C's in all, and
      return an integer, a `bool` or nothing; `usize` and `isize` are among the integers, `u128` and `i128` are not. A
      slice is two words to C, the address and then the length. C may write the bytes of a `&mut`. No struct, raw
      pointer, float or other reference is covered. The theorem's list of the functions' signatures has to be the
      program's (`are_signed`, a computation on a constant of the program's; 30 December).
      Accepted with stored results, not from nothing; with `&mut [u8]` (29 December) with the development compiler. The
      integers and `bool`s alone (without `usize`, `isize`, no answer and slices) were accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902), on `c2829d49f`.
      The box stays open: structs and raw pointers don't go to C yet.
    - *Assumed of each C function:* that it is as its signature says (`IsTrueOf`,
      [`Declared.antt`](../compiler/backend/arm64/darwin/specs/Declared.antt)): its answer and what it writes depend on the bits of its
      arguments, and for each slice on its length and on the bytes that it names, and not on its address. It reads those
      bytes and no other memory, writes the bytes of its `&mut [u8]`s and no others, keeps no pointer after it returns, sets no `errno`, doesn't call back, and comes back. And that the contract which the program's
      `--axiom` names holds of it. This is asked only of calls in which each `&mut [u8]` shares no byte with another
      slice, which no verified program can break, so a plain loop that copies meets it. `getpid`'s answer is such a function; the time and `rand` aren't.
    - *What the build does:* a verdict with axioms for macOS, then the program with an adapter for each declared function, by
      the baseline and `macho_image`. The line says "macOS calls covered by the theorem: yes (mac_declared_program_follows)",
      names the declared functions whose assumptions it rests on, and says the check of the calls that order memory.
      The theorem's premises about the build come from contracts: the adapters and the objects (`mac_declared_objects`),
      each declared name in the table that `dyld` fills (`is_stubbed`), none of them a name of the runtime's (`is_new`), no
      pointer to a declared function (`check_only_called`). A program that starts a thread, or with another
      `--table-space`, gets "no". With a slice, the builder also compares the program's declarations of
      `core::slice::RefSlice` and `MutSlice` with the compiler's, and says "no" if they differ; that they are equal gives the theorem the
      layout of the two words.
    - *Signatures:* MIR keeps only `NonNull` for a reference, so the build checks that the program has each function's
      signature from the source's types, and the theorem takes only a list that agrees with it
      ([`UNCHECKED.md`](../tools/arm64-port/M7/UNCHECKED.md) says what of this is trusted).
    - *Refused:* a declared function with the name of one that std calls in libSystem (`getpid` among them); another signature
      (`u128` and `i128` among them); a pointer to a C function (by the verdict); a name that libSystem lacks (at the link);
      `-O3`; `--native-object` and `--entry`.
    - *Run on this Mac* ([`declared-refused.sh`](../tests/rattle-mac/declared-refused.sh)): `getgid` answers as `id -g`;
      signatures of eight integers and of `bool`s; `usize`, `isize` and no result, with `labs` and functions of the
      test's own; eight different arguments in order, to a C function of the test's own that
      `dyld` puts in the place of libSystem's `getegid` (the build links libSystem alone); `&[u8]`, with libSystem's `strnlen`
      and with two slices and an integer between them, to a C function of the test's own. The adapters' words in those files
      are the ones that the theorem says ([`declared-words.sh`](../tests/rattle-mac/declared-words.sh)).
    - *The original's verdict with axioms on Linux*, which this work changed: its `assuming` test and that test's variants passed at
      commit `fbf7ffae3` ([`assuming-x86`](../../.github/workflows/assuming-x86.yml),
      [run 52202629819](https://github.com/punnerud/rattle-mpe/actions/runs/52202629819)). What came after that commit (the driver
      that writes the program, and what was merged with it) isn't in that run.
    - *Not run:* the prover's theorem (`prover_test`) isn't in the usual run; its contracts are checked.
    Moved here from M7.5:
    - [ ] **Programs that link in C.** `with_hosted_macos_runtime` in `codegen`, which adds the runtime to a Mac program that calls C, has no contract. Such a
      program is linked with C objects, by our other writer or Apple's `ld`, which have no theorem. The original's theorem about a
      program with foreign code is about its MIR alone and trusts the linker
      ([`THREAT_MODEL_DETAILS.md`](THREAT_MODEL_DETAILS.md#with-foreign-code)).
    Moved here from M7.4:
    - [ ] System calls other than those that have words. The theorem of threads follows each thread only up to its next call of
      libSystem, sleep, the clock and files among them.
    - [ ] A thread's end, and that a `join` does what std's `join` specifies. The followed process takes a thread's
      `pthread_exit`, one thread after another, and then `main`'s return (`threads_end_then_main_returns`). std's `join` is
      verified MIR; of a followed run that ends, `main`'s verified `ensures` holds (`threads_shown_ensures`), for the
      plain, `-O3` and `--dev` builds. That a `join` returns isn't claimed (`UNCHECKED.md`).
    - [ ] **Gap: C.** No program and no library links C of the runtime's: the builds stop if `shim.c` or `threads.c` would
      come in, and `entry.c` is gone (its work is done by written words, `link --c-entry`). A program that calls C starts its
      threads by written words too. Of all these words the theorem says that they are the ones specified, and of C's way in to
      a new thread that it gives back C's registers ([`BegunFromC`](../compiler/backend/arm64/darwin/lemmas/BegunFromC.antt)).
      Of `_spawn` of such a program it is proved what its words do from the routine's entry until the thread that spawns is
      back at its caller ([`SpawnAsks`](../compiler/backend/arm64/darwin/lemmas/SpawnAsks.antt),
      [`SpawnFails`](../compiler/backend/arm64/darwin/lemmas/SpawnFails.antt)): the answer is 0 with nothing mapped where
      `mmap` refuses, 0 with the mapping given back where the guard page, the attributes or `pthread_create` are refused,
      and 1 where `pthread_create` was asked, with attributes that ask for C's stack, to begin at the new thread's words
      with the address of the three words that they read; the caller's registers and SP are as they were, and of the
      program's memory only the routine's own frame and the new mapping are written. What C's library does in each call is a
      premise; those of the attribute functions are assumption 26 of
      [`arm64/darwin/README.md`](../compiler/backend/arm64/darwin/README.md). Of the new thread it is proved what it does
      from the word where libSystem starts it to its end ([`NewThread`](../compiler/backend/arm64/darwin/lemmas/NewThread.antt)):
      it reads the closure's entry, its argument and the mapping from the three words, calls the way in with the end of the
      new region, its limit, the entry and the argument in X0 to X3, and when the way in is back gives the whole region back
      with `munmap` and calls `pthread_exit` with 0. There `_run_thread` is a premise. `spawns_a_thread_that_joins`
      ([`JoinedThread`](../compiler/backend/arm64/darwin/lemmas/JoinedThread.antt)) has `thread_is_run`, which proves it from its
      instructions, in that premise's place, on premises about what it calls and about the new thread's memory
      ([`JoinedInstance`](../compiler/backend/arm64/darwin/lemmas/JoinedInstance.antt) shows that they hold together). Premises
      are also `pthread_self`,
      `pthread_detach`, `munmap` and `pthread_exit`. Each such premise asks only what a function that saves and restores
      registers and returns by `RET` gives: X19 to X29 as the processor reads them, and a return only to a place that isn't
      protected. That the return places of these words aren't protected in a linked image is a hypothesis, not shown. `spawns_a_thread_that_runs` says this and the above as one theorem:
      where the answer is 1 the thread that `pthread_create` was asked for finds `spawn`'s entry and argument and, if its
      calls come back as said, ends so. It rests on assumption 21 (it begins at the address it was given, with the argument in
      X0 and SP at a multiple of 16), 22 (`pthread_create`'s own ordering: it sees the three words) and 27 (its stack, of at
      least the size asked for, apart from the program's memory); that 224 bytes below its SP may be used follows from the
      size asked for. No lemma of these words needs our `DMB ISH` before `pthread_create` or the one at the new thread's
      start. That the new thread can use what the spawning thread could, may read the word before the closure's entry, and
      may move SP as its words do are premises of no numbered assumption
      ([listed](../compiler/backend/arm64/darwin/README.md#what-is-assumed)). [`SpawnInstance`](../compiler/backend/arm64/darwin/lemmas/SpawnInstance.antt) proves all these
      premises at once of a few words for each call, so they don't contradict each other; that macOS's functions meet them
      is assumed, and no image with all the words is built. Of
      `_rattle_darwin_main`, the entry that `--c-entry` defines, it is proved what its words do up to the runtime's start
      ([`CEntry`](../compiler/backend/arm64/darwin/lemmas/CEntry.antt)): the start gets the count, the arguments' list, the
      fourth argument, LR and SP as `dyld` left them, and in X2 the list of the environment that `_NSGetEnviron` leads to;
      what `_NSGetEnviron` does is a premise. The theorems about the start don't take over from there: they take X2 to hold
      the list that `dyld` passed. `hands_start` stands at the chip's level only (steps of the processor, not of a process), and no end theorem speaks of a
      program that starts through C's `main` yet. So of a program that links C nothing is proved from its
      entry to its end, and this box stays open. Writing the words down for the proof found
      that `_spawn` left the address of the three words in X3 over two calls of C, which may change it; libSystem on macOS 26
      happened not to. The words were moved, and `tests/rattle-mac/call_reads.py` now looks for such a read in the built
      programs. Libraries have C from `tools/rattle-mac/library`
      (`start.c`, and for some `catch.c` and `catch.s`), none proved. How a library's runtime is started, waited for,
      parked and finished, and what a panic does before and after that, are no C: `rattle link --panic-object` writes the
      words. [`LibraryPanic`](../compiler/backend/arm64/darwin/lemmas/LibraryPanic.antt) proves that the panic routine
      never comes back to its caller, ends at a trap, and until then writes only in its own frame and in what is C's.
      [`LibraryStart`](../compiler/backend/arm64/darwin/lemmas/LibraryStart.antt) proves the start's words path by path:
      the claim, a round of the wait (and, for every `n`, that the wait has returned the error or made `n` rounds), the
      store of the error before the state, the park and the start thread. **Each is of one thread's own steps: nothing is
      proved about several threads.** What the C functions do is a premise, and **what is printed isn't stated**: tests
      compare it. That `ld` turns the two `GOT` loads of a routine's own address (for `dladdr`) into `ADRP` and `ADD`
      is tested, not proved. `start.c` finds the other libraries of a process for `rattle_library_init`; it is unproved. A dylib
      also links an object from
      `rattle link --pin-object`, with one thread local, for which dyld never unloads it: tested, not proved. `build.sh --o3` is outside the
      claim: its runtime is C and its code is LLVM's. The released compiler itself still links `shim.c` and `threads.c`, and
      what `rattle-live` and `rattle-trace` build has C of their own (`tools/trace-back/traceable`). C that a program links in
      may have atomics, whose words its compiler chooses. With foreign code the original's theorem too is about MIR alone, and trusts the linker and all other code in
      the image ([`THREAT_MODEL_DETAILS.md`](THREAT_MODEL_DETAILS.md#with-foreign-code)).
    [Linked adapter proofs](../tools/arm64-port/M7-hosted/) cover nine
    integer arguments and mixed-width stack slots. [Import pruning](../tools/arm64-port/M7-crossings/)
    covers shared symbols and thread cleanup dependencies.
    [Startup calls](../tools/arm64-port/M7-startup-stubs/) follow 27 call sites
    through library stubs to the named imports. The system supplies the addresses.
    That proof and those about the start's C helper aren't checked today: clang's helper has another layout, and
    [M7-validate](../tools/arm64-port/M7-validate/) then assumes the full helper contract.
    No proof reads std's macOS system calls, which the compiler itself links: [what the proofs leave out](../compiler/backend/arm64/README.md#what-the-shipped-compiler-has-and-this-proof-doesnt).
    A [model of macOS](../compiler/backend/arm64/darwin/README.md) says what `dyld` and libSystem do, with its
    assumptions listed and numbered. The start code is proved from the file's entry point to `_exit`.
    Each call of macOS's table by name does what its MIR says,
    and so does `report`, which a panic of `core`'s makes. Assumed beyond the model: that libSystem's `read`, `write` and
    `write$NOCANCEL` answer with a count below 2^63 or -1 (`Assumed.antt`).
    **The theorem about a whole program that calls by name** (`named_program_follows_at_main`) is proved, under
    [premises that no theorem about a built program meets yet](../compiler/backend/arm64/darwin/lemmas/NamedProgram.antt):
    one thread. A panic with a message of `core`'s is covered, and a failed one is told as `EIO` whatever macOS
    answered.
    The build says whether that theorem's premise about calls is met ("macOS calls covered by the theorem"). The check is
    of every function of the program's MIR, those of `std` included: a program on `std` that starts no thread and makes
    no uncovered call gets "yes" (`println!` and `pread` do). One that starts a thread is asked of the theorem for threads of its
    way of building (M7.4), and gets "yes" where that theorem takes it (`threads_for`, the check of the file's text, at most 512
    functions of libSystem) and its code refers to no call without a stand-in. Where it does, the line says "in part", with the
    names: each thread is followed up to its first call of one of them, and if `main` calls one before it starts threads, no
    other thread is followed. Opening files and most socket calls are such names. The names come from the
    references in the objects' code, a function that is never run included, so "in part" can be said where "yes" would hold.
    The list of the names is compared with the theorem's by a test (`tests/rattle-mac/followed_names.py`); the line itself is
    printed by unproved driver code.
    It also gets "no" with a `--table-space` other than the default. The contract of the command line tool's `image` covers from its objects to the
    exact bytes handed to `disk::write_executable`; the unconfined driver code that passes the objects on, writes the
    file and prints the line is trusted, and no contract yet says that the file written is that of the theorem. With `-O3` the check is of the MIR that the
    passes made, and the "yes" names `mac_optimized_program_follows`, not `mac_program_follows`. What is assumed of
    `writev`, `readv`, `sendmsg`, `preadv`, `pwritev` and `recvmsg`:
    [`Listed.antt`](../compiler/backend/arm64/darwin/specs/Listed.antt), from the man pages and XNU
    `xnu-12377.121.6`. "Yes" says that the theorem's premise about calls
    is met. What the theorem named there takes beside that, and
    what it covers, is under M7.5 above; that macOS and `dyld` behave as assumed is not shown by any build.
    **What is proved of a whole program there is about programs made by hand in the proofs**, with an earlier runtime: their start code
    and routines aren't the ones that the compiler writes, and no program that the compiler builds today is one of them. So it is with
    `program_follows`, the theorems of the programs below, `getpid()`'s among them, and the theorems of `arm64/theorems` that rest on
    `Tabled.antt`. By `program_follows`, the process of such a linked program does only what its source allows,
    from the file's entry point on, if the source itself allows no fault. Its functions are what our baseline generator compiles, and it may end, call `read` and `write`,
    whose errors are told with Linux's numbers, map and unmap pages, and start threads, wait and wake. Any other system call, arguments, the
    environment and a thread local that is aligned to more than 4 KiB are outside. `threaded_program_follows` says it of a small program that is linked with the routines for pages and
    threads, and `threaded_program_runs` that a file, a process and a system exist that meet every premise. That program starts no
    thread itself. What the routine that starts one does is also proved by itself, for the thread that calls it and for the new one (`does_kept_spawn`).
    The theorems about a whole program have these limits:
    - **With threads these are no claim about a Mac.** The model lets threads see each other's stores in the order that x86 promises, and an ARM64
      processor promises less. The theorem about that is `mac_threads_follow` (M7.4).
    - **Of calls to C, only one is covered**, `getpid()`, in a program of its own.
    - **The compiler doesn't write its programs this way.** It writes the start and the routines from the runtime in Rattle
      (`runtime/src/macos_arm64.rt`), and links `shim.c` and `threads.c` only into a program that names one of their functions.
      The `_call_c` of these proofs has a reserve of 4112 bytes where the one written today has 4128, and the `spawn` of
      `SpawnCode.antt` is not the one written today either. Theorems that are to speak of built programs are M7.5's and M7.8's.
    - **How large a new thread's stack in libSystem is isn't said.** The proof assumes that it has room for the few calls that our routine makes there. C on a thread needs
      more. Next, our routine is to ask for a size with `pthread_attr_setstacksize`, so that the size is something we give and
      not something we assume.
    One program that calls C is proved too: `getpid()`, then its exit. The call takes no arguments and doesn't call back,
    and its words are written out in the proof. The words that the opt-in compiler links are others, and are refused there.
    **Declared C functions of integers, `bool`s and references to them** (`mac_declared_program_follows`): up to 8 words of C's and one result or none, `usize` and `isize` among the integers, called
    directly, by a program of one thread; each does what its axiom says. The build's premises follow from the build's record
    ([limits](../tools/arm64-port/M7/UNCHECKED.md)).
    Open: arguments to C **on the stack**, where the routine moves SP; **callbacks**, from C into
    the program; C functions that write the program's memory other than the bytes of a `&mut`, or read it other than
    the bytes of a reference; structs; `errno`; and
    other calls and errors.
    What we assume about foreign C is that each function does what its contract says (`HoldsForeign`), and with it that C
    has enough room below the stack pointer that it's called with. The original assumes the same. A guard page is below
    that room, but nothing proves that C stays above it.
    A program that C doesn't call spawns without thread attributes, so nothing has to be assumed of those.
    Open: a program that C may call still spawns by our C, `rattle_darwin_spawn_beside`, which uses them.
    `codegen`'s theorem ends at a file for Linux. For a Mac, the file and the process are what `mac_program_follows` and
    `mac_optimized_program_follows` speak of (M7.5), for programs on one thread with no C of their own. Open here: a program
    that links in C has no such theorem.
    **Which writer makes a Mac file.** Where the verdict itself writes the executable, `rattle-prove` gives it no object of
    its own to link in and no entry, and `macho_image`, the writer with a theorem, writes the file. `link_macho_executable`,
    our own linker, which has no theorem, writes it where another object or entry is given, where the program has more than
    128 MiB of machine code, and where an unverified program has more than 4 KiB of thread locals (a verified one is
    refused). A program that links in C is built by `--objects` or `--no-link` and a link with `--unproved`. Each executable
    says which of the two wrote it, and **the step through `link_macho_executable` isn't proved.**
    - [ ] **What a call from C keeps.** C calls our code at the program's start, in a new thread, through a callback and to
      drop a thread's locals. After each, x19 to x29, sp and the low halves of v8 to v15 have to be as before. No proof says so
      yet of a whole program: the runtime's contracts count the words of these routines and say that each has a meaning, not what they do.
      A fault showed the gap. None of the four saved v8 to v15, and every proof was accepted. The baseline never uses
      those registers, but the new Quick does, and `beside-c` then failed. They are saved now, and
      [`float-callbacks`](../tests/rattle-mac/float-callbacks/src/main.rt) tests it.
      - [x] The frame: its exact words, run on the processor's model, give those registers back if the frame's memory and
        x22 are untouched in between (`frame_gives_back` in `arm64/darwin/lemmas/Framed.antt`).
        Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113). From pull request 13.
      - [ ] The whole way in: what runs in between leaves both alone, for each of the four. A callback, the drop of a thread's
        locals and a new thread have it on premises (`enter_gives_back`, `from_c_gives_back`, `begin_gives_back`): the routines that
        they call come back with SP and the frame as they were. For the drop of a thread's locals and for a new thread that is
        proved of `_end_thread_here` and `_run_thread` themselves, from their own instructions (`from_c_ends_a_thread`,
        `from_c_runs_a_thread`). The premises are about what they call, that `pthread_setspecific` answers 0, and about memory,
        the key and the thread's record; a new thread's closure must also leave no call open. Where what they call is C, by our
        switch to C's stack, only C's own part is a premise (`comes_from_c`), and so it is where a thread frees its memory
        (`frees`). Of these lemmas only `thread_is_run` is instantiated, with words that stand for what it calls
        (`JoinedInstance`), and no lemma ties the place where `finds_it` finds `_end_thread_here`
        or `_run_thread` to the address that the lemmas about its callers use. The start of the encoder that doesn't push, and its new thread, don't
        have it yet. The other start leaves by `exit`, so it gives nothing back to C.
        `begin_gives_back` is from pull request 14; accepted with stored results on 29 December, not yet from nothing on GitHub.
  - [x] **M7.7 — Optimizations.** Prove that Quick and O3 rewrites, instruction selection
    and fallback paths preserve behavior.
    **The tick is about** `-O3` and `--dev` builds that `macho_image` wrote, with no C of their own, on one thread or with several, within
    the limits of the theorems below. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113) on `f730f1685` (3767 steps, no faults). **Two things are
    outside it:** `mac_objects`' theorem and those of the compiler's other crates still take premises about hidden fields of the
    compiler's own types, as in M7.2 and M7.3, and putting them together for ARM64 is M7.8's; and some crates are checked in part, as
    [`UNCHECKED.md`](../tools/arm64-port/M7/UNCHECKED.md) lists.
    **For `-O3`, on one thread:** `mac_optimized_program_follows`, accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52174450072) on
    `24fa2afea`. **It says** that a verified program which was built with `-O3`, written by `macho_image` and loaded by
    `dyld` does only what the source allows: no trap, no service asked of macOS that the source has no reason for, and each
    state that can be seen is explained by some run of the source. **It assumes** what `mac_program_follows` assumes of
    `dyld`, macOS and the CPU's model, a program on one thread with no C of its own, the default table space and no static
    that holds a number of the input's; the front end and the thin driver code are trusted. It says nothing about the
    program's getting to `main`. More under M7.5 above.
    **For `--dev` (Quick), on one thread:** `mac_quick_program_follows` and its fair form, accepted
    [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52323249902) on `c2829d49f`. They ask and cover
    what `-O3`'s theorem does. More under M7.5 above.
    **That `--dev`'s theorem about the process has premises that can all hold** is shown for every such build that says "covered:
    yes" ([`quick_holds_together`](../compiler/backend/build/mac/followed/lemmas/QuickTogether.antt), accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113)).
    **With threads:** [`mac_optimized_threads_follow`](../compiler/backend/build/mac/followed/lemmas/ThreadedOptimized.antt) and
    [`mac_quick_threads_follow`](../compiler/backend/build/mac/followed/lemmas/QuickThreaded.antt), with
    `mac_optimized_threads_applies` and `mac_quick_threads_applies` for their premises about `dyld` and macOS; accepted
    [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52501471113). That no run has a race, and what the threads read and write, are said of the program
    that the passes or the quick stage made; of the verified source, only that some run of it shows what is seen. Their limits are
    M7.4's, and the build's line says "yes" or "in part" by them (under M7.6).
    **Rewrites.** A verdict for a Mac with `-O3` runs the original's passes over MIR, and `mac_objects`' theorem says that the
    program that they made may stand in for the verified one, both with macOS's calls, and that the objects hold it. It says
    so where the verified program is safe, as a verified one is. What it says of the passes is over the machine with
    threads; what it says of the code that a generator wrote for a function is about one thread that runs it, which is the
    form that the original's theorem about threads takes of each function.
    **Instruction selection.** Each function that Quick or O3 compiles has its generator's theorem, as in M7.2.
    **Fallback.** Each function gets O3's, Quick's or the baseline's code, in that order. A build that fails is made again with
    fewer optimizations, as for Linux. The statement about the objects holds for whichever try succeeded; which one that was is
    only printed. No small program is known to make a try fail, so a test does it with `RATTLE_TEST_ONLY_FAILED_TRIES=1`, `2`
    or `3`, which counts that many of the first tries as failed and says so in a note. It only takes optimizations away.
    The case `o3` of [`prove.sh`](../tests/rattle-mac/prove.sh) checks that the program that is then made has its verdict and
    runs as before, and that `--no-fallback`, or no try left, gives no program; CI's `arm64-darwin` runs it.
    **The program's run.** `mac_optimized_program_follows` (under M7.5 above) says it of the whole `-O3` build's program, and
    the case `o3` also checks what the build says of that: "yes" with the theorem's name, after failed tries too, and "no"
    with a thread or with another writer. Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52174450072).
    Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52051676027) on `8fcff14c9`, by the
    full check. What came after it was accepted with a store of earlier results.
    **Premises about the compiler's own types and imports.** The theorems of the compiler's crates, `mac_objects`' own among
    them, have premises about hidden fields of library types (how the private fields of a `Vec` or a `HashMap` are read, and
    proofs that this agrees with what the type owns) and about their imports. They are about the compiler, so they are the same
    for every program that it builds. [M7.8](#m78-verdict) says which of them are met on ARM64.
    **Quick's own build of a program.** `rattle-prove --dev` makes a Mac program with the specializer and `flat`.
    `specializing` and `specialized` below it (both in part: what composes the pass with an x86-64 executable is left out),
    and `mac_quick`, which gives the build its objects, are checked for ARM64. From the build's objects to
    the run of the program goes `mac_quick_program_follows` (above); a program on one thread that it covers says "covered: yes" with
    that theorem's name. The three crates are accepted
    [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52231525913). Such a build takes no foreign code.
    `backend` isn't checked for ARM64. The `-O3` verdict doesn't use `specialized`; its specialized copies are
    `mir_optimizer`'s.
    What other threads see of Quick's and O3's code: the two theorems above. Not in them: the premises about the compiler's hidden
    fields, which M7.8's verdict meets beside them, and the runtime's routines in C (M7.6).
    An earlier experiment, an [ARM64 target](../tools/arm64-port/M7-o3-target/) for the original's O3 passes, reuses their proofs
    up to the checked register allocation for integer sums, comparisons and branches, and proves two small functions down to
    their ARM64 words. The compiler doesn't use it.
    Extend the [arithmetic proofs](../tools/arm64-port/M6-proof/README.md)
    to the emitted instructions. [Assembler examples](../tools/arm64-port/M6-lookup/#finding-field-insertion-in-the-original-assembler)
    show how to find a candidate in Clang output and check the corresponding
    [bit insertion](../tools/arm64-port/M7-insert/) or [bit clear](../tools/arm64-port/M7-bic/) rule in AnTT.
  - [ ] **M7.8 — End-to-end proof.** Compose these results from the exact MIR accepted
    by the verifier to the linked bytes and their execution. State the trusted assumptions
    and identify which backends the theorem covers.
    [Two small programs made by hand](../compiler/backend/arm64/darwin/README.md) are proved whole, with our baseline generator
    and roscopeco's encoder:
    from the bytes of the Mach-O file, through loading and start, to the exit status that their MIR gives.
    Of programs that the compiler builds, `mac_program_follows` and `mac_optimized_program_follows` take those that
    `macho_image` wrote, within their scope (M7.5); of programs with threads see below.
    The proof is about every file that our linker and `macho_image` make of them. The encoder that the compiler uses isn't in it,
    and neither are programs that call the system for anything but their end.
    `specializing` and `specialized`, which make a Mac's `--dev` build, are checked for ARM64 in part, and `backend` not at
    all (M7.7). `mac_objects` and `mac_quick` say what their objects hold, also where one generator hands over to the next,
    and of statics and thread locals; that the process of a `--dev` build does what its source allows isn't shown.
    Folding reads of constant statics is one of the passes that `mac_objects`' theorem covers for a Mac's `-O3` build. What the
    original proves of it for an executable [isn't shown for ARM64](../compiler/backend/arm64/README.md#what-isnt-shown).
    In all, [15 crates](../tools/arm64-port/M7/UNCHECKED.md) have a theorem that is checked for x86-64 only. Of the passes over
    MIR, `specialized`, `inlined`, `recurred`, `pruned`, `one_thread` and `rewrite_theory` are checked in part.
    <a id="m78-verdict"></a>The theorems of the compiler's crates, `mac_objects`' among them, take premises about hidden fields
    of library types and, until 29 December unnamed here, about their imports (`CrateIsProved`). The original meets both on Linux
    with a verdict over the compiler. On ARM64 [`verdict.py`](../compiler/backend/arm64/verdict.py) does so for the crates below
    `mac_objects` (58) and below `mac_followed` and `chosen`, which have every crate that the three ARM64 scripts prove
    (`mac_quick`, `mac_optimized` and `arm64_darwin` among them). The root is an empty program that depends on them.
    **The verdict checks that every premise of every crate theorem below its root is met. That is all it says:** its own statement
    is about the empty `main`, it names no export, and the crate theorems keep their premises, as the original's do. Crates that
    are checked in part stay so. It was run with a store of earlier results and a development compiler, not from nothing on GitHub
    (part `verdicts` of [ci-proofs](../tools/ci-proofs/README.md#the-part-verdicts) does that, and hasn't run).
    **Not met: those of the compiler as a whole**, `cli/rattle`. Its `backend/build` needs the modules of `specializing` that give
    an x86-64 executable and are left out here, and the front end, prover and driver crates are in no ARM64 script. The
    original makes its verdict in its filegroup `//compiler:verdicts` (`//compiler/cli/rattle:rattle`); `rattle_verdict_test` is
    tagged manual and the original's public repository has no CI configuration, so whether its own CI runs it isn't known.
    The compiler's theorems
    are also about the sources as for `x86_64-linux`, while the compiler for Macs is
    built [for `aarch64-macos`](../compiler/backend/arm64/README.md#what-the-shipped-compiler-has-and-this-proof-doesnt).
    Moved here from M7.4:
    - [ ] What a program with threads writes, and its exit status. `mac_threads_follow` ties the output of each followed
      thread to the real run: the trace has the calls of `write` and `read` that the thread made, in its order, none missing
      or added, with the run's registers, the bytes that the call read, and the count or error that it got (`thread_heard`;
      every load reads what it read in the real run). That macOS returned that count and moved exactly those bytes is assumed
      of the word. A panic of `core`'s writes its message with `write$NOCANCEL`, which has a stand-in: the message is on the
      trace and the thread is followed past it, as it is past a failed call. It isn't counted as output of `write` and `read`.
      **A thread is also followed through fifteen calls that touch no memory:** `close`, `lseek`, `fsync`, `ftruncate`,
      `flock`, `dup2`, `fchmod`, `fchown`, `fchdir`, `socket`, `listen`, `shutdown`, `kqueue`, `getpid` and `getuid`. Each is
      on the trace with its arguments and result, except one that a thread makes after its last access to memory. That macOS
      returns that result and writes nothing is assumed of the word, and that `dyld` gives these functions addresses of their
      own is assumed of macOS (`UNCHECKED.md`).
      **And through four calls with one buffer of the caller's:** `getentropy`, `clock_gettime` and `pread`, which fill
      it, and `pwrite`, which reads it; the trace has the buffer's bytes. An empty buffer of `getentropy`, `pread` or
      `pwrite` is followed only where the pointer is an empty slice's (and for `getentropy`, null).
      **And through `sendto`,** which reads two buffers: two words in the model, both loads of the calling thread. Of a
      call that a run cuts between them, the second buffer's bytes and the reply on the trace are claimed of nobody
      (`UNCHECKED.md`). Accepted locally; not yet from nothing on GitHub.
      **And through `nanosleep`,** two words in the model: the first loads the time asked, the second stores the time left,
      and no other thread reads or writes that range between them. A program that passes a null pointer for the time left
      isn't covered by this sentence (`UNCHECKED.md`); `std` never does. Accepted locally; not yet from nothing on GitHub.
      **And through `fcntl`, `setsockopt`, `futimens`, `sigprocmask`, `ioctl`, `bind` and `connect`,** the row read from
      the registers, the one buffer a word of the calling thread (`UNCHECKED.md`). Accepted locally; not yet from nothing on
      GitHub.
      **What still cuts a run:** a thread is followed to the step before its first call of libSystem that has no stand-in,
      among them opening files, `recvfrom` and the other calls that read or write memory,
      and `pthread_exit` at its end; if `main`
      makes such a call before it starts threads, no other thread is covered.
      **The ends:** from any point of every thread's run, a thread at `_exit`, or `main`'s at `exit`, has the followed
      process end with the run's status, and a thread at `pthread_exit` is taken out; where the process has ended with a
      status, `main`'s verified `ensures` holds of it and of the calls shown, so what a `join` gave `main`'s proof holds of
      the run. A program whose `main` has no `ensures` gets nothing from that, nothing says that a `join` returns, and the
      exit call's stack room is a premise about the run (`UNCHECKED.md`). Accepted locally; not yet from nothing on GitHub.
      Open: the order in which different threads' calls reach the kernel.
      Accepted [from nothing on GitHub](https://github.com/punnerud/rattle-mpe/actions/runs/52231525913).

### Before calling the Apple Silicon port complete

- [ ] **Upstream tests**. Run the [original suites](../tests) on Apple Silicon.
  Publish pass, fail and skip counts by suite. Explain each Linux-only exclusion.
  Over all variants, 3,727 rows pass, 52 fail, 102 are skipped and 165 haven't run, each with a
  [count and reason](../tools/arm64-port/upstream-tests/COUNTS.md).
  Of the 953 native program and crate tests, 902 pass with the baseline compiler and 902 with the dev compiler.
  19 fail and 28 are skipped with each, nearly all because they need Linux or more than 2 GiB of memory.
  The interpreter has six of libSystem's functions, enough for all 726 upstream programs that it can run with macOS's std.
  A program that calls any other stops with that function's name.
  Of 921 of those tests with native `-O3`, 900 pass and 21 fail, 19 of them with the baseline too.
- [x] **Everyday development**. [60 local checks](../tests/rattle-mac/development/)
  covered clean, incremental and watch builds, dependency and contract edits,
  compiler changes, diagnostics and rejected proofs.
  A [live session](../tools/arm64-port/M6-incremental/) reran one four-function
  MIR batch after an edit in a 1,024-function fixture. A separate
  [single-body experiment](../tools/arm64-port/M6-patch/) reproduced
  clean MIR byte for byte after an edit and rollback.
  [Contract edits](../tools/arm64-port/M7-proof-edit/) test proof reuse by crate.
- [ ] **Darwin and FFI**. Run the proved and unproved comparisons in CI. Cover process
  exit, socket data transfer and thread cleanup. Check both consumers of a multi-crate archive in CI.
- [ ] **Compatibility**. Check the oldest supported macOS and M1 hardware, plus current
  SDKs. Verify architecture, deployment target, linked libraries and code signatures.
  Known difference: the language's pages are 4 KiB and macOS's are 16 KiB, so `unmap_pages` leaves a page mapped
  that is [only partly in its range](MACOS-STD.md#differences-from-linux). Until 2026-12-23 it unmapped such a page
  whole, with memory that the program still used. A page size that belongs to the target comes after M7.
  So a program's own unmapping of a size that isn't whole 16 KiB pages leaves its last page mapped. std's heap did that
  until 2026-12-31: it mapped each thread's heap with its own size, about 2 KiB, and nothing of it was given back, so a
  program lost 16 KiB for each thread that ended. The mapping is now 16 KiB on every target, and the contracts of the
  heap's `mapping::map` and `mapping::unmap` ask for whole pages of 16 KiB. No theorem says that a program's memory is
  given back. Two sizes that the heap gives to `unmap_pages` are not covered by that contract: a segment's mapping
  (whole pages there hold by the numbers, not by the proof, since the model knows addresses only in steps of 4 KiB) and a
  large block's. On x86-64 this changes one constant in the bytes of a program that uses the heap, so they are not the
  original's there.
- [ ] **Releases**. Reproduce the compiler from a clean bootstrap. Test the exact release
  and [Homebrew package](https://github.com/punnerud/homebrew-rattle) on a clean Mac,
  then upgrade from the previous version and rebuild a project with an existing cache.
- [ ] **Programs of 2 GiB or more**. Not started; it comes after M7. macOS can't start one, so the
  compiler refuses it. Several files of less than 2 GiB each are the choice for the largest programs.
  One file of almost 4 GiB may be possible with our own linker, a higher load address and the code
  between two halves of the data. That is [an idea](../tests/rattle-mac/large-programs.md#if-larger-programs-are-wanted), and nothing of it is built.

[Mac release plan and completion criteria](ARM64-MACOS.md#when-is-the-mac-port-complete)
