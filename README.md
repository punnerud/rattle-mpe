<p align="center">
  <img src="rattle/docs/assets/rattle-mpe.webp" width="390" alt="Rattle MPE">
</p>

<p align="center">
  <a href="https://punnerud.github.io/rattle-mpe/"><b>Try Rattle programs in your browser</b></a><br>
  <sub>(WebAssembly: experimental, not verified)</sub>
</p>

# Rattle MPE

**Install it ready-built, and compile your first program right away.** The compiler and the standard library are already built, so there is no long build first.

**Mac** (Apple silicon) · [your first program](#on-your-mac)

```sh
brew install punnerud/rattle/rattle-macos
```

**Linux** (x86-64), without `sudo` · [your first program](#on-linux)

```sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh
```

**Rattle MPE is an independent project that builds on [Anthropic’s Rattle](https://github.com/anthropics/rattle)**. It runs natively on macOS
with Apple Silicon (M1 and newer) and on x86-64 Linux.
A longer-term plan is [RMPE](rattle/docs/RMPE.md): programs that their users can change, with changes that can be shared and combined.

Rattle is a Rust-like language that lets you state what a function should do and prove that it does it.
On a Mac and on Linux you can build a program, check its proofs and run it natively. On a Mac the [full compiler rebuilds itself byte for byte](rattle/tools/release/CHECK-FIXPOINT.md#local-result),
including all 210 crates and the signed executable.

| System | Install | Proofs |
|---|---|---|
| **Mac**, ARM64 | [Ready](#on-your-mac) | [Most](#status) |
| **Linux**, x86-64 | [Ready](#on-linux) | [Yes](https://github.com/punnerud/rattle-mpe/actions/runs/52659533472) |
| **WebAssembly** | [Try it](https://punnerud.github.io/rattle-mpe/#try) | None |
| **Linux**, ARM64 | Not yet | None |
| **Windows**, x86-64 | Not yet | None |

The proofs are the original's: on Linux accepted on our sources, and on the Mac extended to ARM64 and macOS, which isn't finished.
You need macOS 13 on an M1 or newer, or an x86-64 processor with AVX2. [WebAssembly](rattle/tools/rattle-wasm/README.md) is experimental,
and ARM64 Linux and Windows are being tried. Each compiler builds for its own system; one that builds for both Mac and Linux is planned next.

**Three compilers in one.** Pick one for each build, from the same source:

| Compiler | Mac | Linux |
|---|---|---|
| **Baseline** | default | `--baseline` |
| **Quick** | `--quick` | default |
| **O3** | `--native-o3` | `-O3` |

**Baseline** is the one for proved builds on a Mac (`--prove`), **Quick** builds fast while you develop, and **O3** makes
[fast programs](rattle/docs/BENCHMARKS.md). On a Mac: `rattle-mac app.crates --native-o3 -o app`. Quick and O3 are experimental there, and don't
take `--prove` yet. On Linux they are options of `rattle build`.

**[Watch the introduction](https://youtu.be/7-bFxudJDDI)** (17 minutes): the language, changing programs while they run, and what isn't proved yet.

## Try it

### On your Mac

You’ll need macOS 13 or later and Xcode Command Line Tools.
Install the compiler, standard library and build command with [Homebrew](https://github.com/punnerud/homebrew-rattle).

```sh
brew install punnerud/rattle/rattle-macos
echo 'fn main() -> u8 { println!("Hello from Rattle"); 0 }' > hello.rt
rattle-mac hello.rt -o hello
./hello
```

The [Homebrew package](https://github.com/punnerud/homebrew-rattle#run-your-first-program)
brings the prebuilt compiler and standard library of 30 December. Single-file builds use Rattle’s own linker.
Homebrew installs Bash and Python for project builds and proofs. No checkout is needed.
For everyday builds, use the default baseline compiler. Quick targets shorter
build times. [Native ARM64 O3](rattle/tools/arm64-port/M6-native/) targets faster
programs. Both are experimental on macOS, and both are in the prebuilt compiler, as `--quick` and `--native-o3` for a `.crates` project.
Since 30 December the prebuilt compiler writes its code with our proved ARM64 encoder. The baseline's programs are larger and slower for it
([how much](https://github.com/punnerud/rattle-mpe/releases/tag/rattle-native-aarch64-macos-2026-12-30)). The proof checker has known faults, which are repaired in the next release.

**[Build your first program](rattle/tools/release/GETTING-STARTED.md)** · [Release notes](https://github.com/punnerud/rattle-mpe/releases/tag/rattle-native-aarch64-macos-2026-12-30) · [How the port works](rattle/docs/ARM64-MACOS.md)

### On Linux

You’ll need an x86-64 processor with AVX2 (most from 2015 on). There is no build for ARM Linux.
This installs in `~/.local`, without `sudo` ([read the script first](https://punnerud.github.io/rattle-mpe/install.sh)):

```sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh
echo 'fn main() -> u8 { println!("Hello from Rattle"); 0 }' > hello.rt
~/.local/bin/rattle-linux hello.rt -o hello
./hello
```

It brings the finished proofs of the standard library, about 3 GB on disk. `sh -s -- --without-proofs` leaves them out (0.3 GB).
For Ubuntu and Debian there are also [`.deb` packages](https://github.com/punnerud/rattle-mpe/releases/tag/linux-2026-12-30)
([how to use them](rattle/tools/release/LINUX.md)). An `apt` repository comes later.
From the next Linux release, `install.sh --fast` also installs the compiler compiled by itself at `-O3`: the same source,
faster, and not covered by the original's proof of the compiler's own binary ([how](rattle/tools/release/LINUX.md#the-compiler-built-at--o3-optional)).

**What’s verified?** Rattle checks proofs against its intermediate representation (MIR). The experimental
[ARM64 validator](rattle/tools/arm64-port/M7-validate/) also checks the instructions in the signed executable, for the functions that it supports.
The finished theorems about ARM64 can be [checked again on a Mac](rattle/compiler/backend/arm64/README.md#checking-it) by AnTT's kernel that is itself proved.

**Extra tools.** All four are experimental, and none is covered as a whole by a proof.

- **[Hot swap](hotswap/README.md#try-a-live-upgrade).** Change a program's code while it runs, move its data over one session at a
  time, and roll back. AnTT checks the [model of moving the data](hotswap/README.md#the-theorems), not the code that does the swap.
- **[Trace back to code](rattle/tools/trace-back/README.md).** Mark something on a running program's page, get the code behind it,
  change it and swap it in. For programs written with the `traceable` crate. The Homebrew package has this and hot swap as
  [`rattle-trace` and `rattle-live`](rattle/tools/trace-back/README.md#write-your-own-program).
- **[Python](rattle/tools/python/README.md).** Call a Rattle file from Python with typed arguments. A panic becomes a Python exception.
  Risky calls can run in a separate process, or twice with the answers compared. `rattle-native` proves nothing unless you ask for it.
- **[WebAssembly](rattle/tools/rattle-wasm/README.md).** Build a program that runs under Node or [in your browser](https://punnerud.github.io/rattle-mpe/).
  Not verified, and without threads and sockets. The generator comes from [RattleForge](https://github.com/raysaeed/RattleForge).

[`show-asm`](rattle/tools/show-asm/README.md) prints a function's source, MIR and ARM64 assembly. It's a viewing aid that checks nothing.

**[Notice flipped bits](rattle/library/redundant/README.md)** · Run a computation two or three times with the
[`redundant`](rattle/library/redundant/README.md) library and compare the answers. The page lists what it can't catch.

[Compare Apple Silicon ports](rattle/docs/MACOS-PORTS.md#apple-silicon-comparison) · Side-by-side table of installation, code generation, libraries and proof coverage.

**Contributions are welcome**, as an [issue](https://github.com/punnerud/rattle-mpe/issues) or a pull request. Best of all is finished code with a test.

## Status

The port builds and runs programs, and is still experimental. Every ARM64 instruction that the baseline compiler in this
repository writes now comes from a proved encoder, and so does every one that Quick and native O3 write in a build with `--proved-quick`.
In our tests O3's programs are [as fast as the released Quick's, or faster](rattle/docs/STATUS.md). The proved Quick's are up to a third slower,
and both are larger. **That isn't yet a proof of every finished program**: for a program with one thread that links in no C there is
one for each way to build it (the baseline, `-O3` and `--dev`), from the source to the running process ([limits](rattle/docs/STATUS.md)); for the others it is what the rest of M7 is for. O3's instructions are proved for one thread. The processor's model asks for the memory
barrier after a compare-exchange, so code without it is refused. A program with
threads has a theorem for each of the three ways too, which follows each thread up to its first call of macOS that isn't covered
yet ([limits](rattle/docs/STATUS.md)).

- [x] Native compiler and proof driver, Quick development builds (M5), optimized O3 builds (M6, opt-in)
- [x] Files, processes, threads, sockets, C and Rust calls, static libraries
- [ ] **M7**. Prove that the linked ARM64 program does what the verified MIR says
  - [x] **M7.1** Instructions and their encoding
    - [x] Baseline generator
    - [x] Quick
    - [x] O3
  - [x] **M7.2** From MIR to code: each function's code, not yet a whole program ([what the tick covers](rattle/docs/STATUS.md))
  - [x] **M7.3** Registers and calls between compiled functions; calls to and from C are M7.6
  - [x] **M7.4** Memory and threads: each thread up to its first macOS call that isn't covered yet ([what the tick covers](rattle/docs/STATUS.md))
  - [x] **M7.5** Linking: the file that the compiler writes itself, and how macOS loads it ([what the tick covers](rattle/docs/STATUS.md)); linking in C is M7.6
  - [ ] **M7.6** macOS and C, linking in C included
  - [x] **M7.7** Quick and O3 optimizations: `-O3` and Quick's `--dev` have theorems of whole programs, on one thread and with several ([what they say and
    assume](rattle/docs/STATUS.md))
  - [ ] **M7.8** The whole chain, in one theorem
- [ ] Upstream's test suites, the oldest supported macOS, and releases tested on a clean Mac
  - [ ] `rattle/tests`: run by hand on a Mac, with some failures and some left out ([counts](rattle/tools/arm64-port/upstream-tests/COUNTS.md)). The compiler has changed since
  - [ ] `//compiler:runs`, and the tests of the library, the examples and the tools: not run
  - [ ] AnTT's own `cargo test`: some of its packages run by hand on a Mac. Four tests and a part of a fifth can only run on Linux, and no run there is recorded
  - [ ] The memory and allocator tests of `rattle/bootstrap/image`: not run

The whole check of today's proofs passed on GitHub for the first time on 2026-12-24, from nothing: [865 steps in 17 jobs](https://github.com/punnerud/rattle-mpe/actions/runs/51455722352). It doesn't cover what the compiler itself writes for ARM64.
The latest check, of 2026-12-25, covers the baseline, Quick and O3 generators too: [2797 steps, all as they should be](https://github.com/punnerud/rattle-mpe/actions/runs/51739668030). It takes 1959 of them from [an earlier run from nothing](https://github.com/punnerud/rattle-mpe/actions/runs/51708214802), and says nothing of the compiler that we ship ([details](rattle/docs/STATUS.md)).

**[Detailed status](rattle/docs/STATUS.md)**: what is proved for each point, what is left, and the test counts.

### Compared with the original

**On proofs, the original is still ahead.** Anthropic's Rattle proves the way from source to a running program on x86-64 Linux.
This port keeps that: GitHub checked [the original's proofs for x86-64 Linux on our sources](https://github.com/punnerud/rattle-mpe/actions/runs/52659533472) on 30 December.
We have that on a Mac for programs that the baseline, Quick or O3 builds, within limits that [the status](rattle/docs/STATUS.md) names, with a compiler that isn't the shipped one. The first goal is to match the original.

| What is proved | The original, on x86-64 Linux | Rattle MPE, on ARM64 macOS |
|---|---|---|
| Your code meets its contracts | Yes | Yes, with the same checker |
| The machine code does what the source says | Yes | Programs that the baseline, Quick or O3 builds, with limits |
| Quick and O3 | Yes | Whole programs too, with one thread or several, with the same limits |
| Threads | Yes, with x86's order of memory | Yes, with ARM64's weaker order, each thread up to its first call of macOS that isn't covered yet |
| Calls to the system | Yes, straight to Linux's kernel | Partly. They go through Apple's library, which is one more step to describe, and some of the calls aren't covered yet |
| Programs that call C | [No, an open question](rattle/docs/UPSTREAM.md) | Partly. A program with one thread may call C functions that it declares, with integers, `bool`s and byte slices. What the C does is assumed, and linking in C isn't covered |

**We think that proofs should reach further than that**, and that is where this project is heading: threads under ARM64's weaker
order of memory, programs that call C, and more than one system from the same compiler. Neither project proves
the kernel or the processor: both are trusted, on Linux and on macOS alike. What we have to trust is
[listed](rattle/compiler/backend/arm64/README.md#what-is-assumed), and a box is ticked only when nothing in it is missing.

## Read more

| Document | What it covers |
|---|---|
| [Your first program](rattle/tools/release/GETTING-STARTED.md) | Installing, building and proving on a Mac |
| [The language guide](rattle/docs/GUIDE.md) | Writing Rattle and its contracts |
| [How the port works](rattle/docs/ARM64-MACOS.md) | Design and plan of the Mac port |
| [Benchmarks](rattle/docs/BENCHMARKS.md) | Speed against Rust and Blood on Apple silicon, losses included |
| [The threat model](rattle/docs/THREAT_MODEL.md) | What the proofs trust, and known holes |
| [RMPE](rattle/docs/RMPE.md) | A plan for programs that their users can change |
| [The original README](rattle/docs/UPSTREAM.md) | Anthropic's Rattle: goals, demos, open questions and acknowledgments |

> [!WARNING]
> This is a research preview. Neither Rattle nor this port is security audited, so don't use it for deployment, or to verify
> untrusted or malicious code.

**Is Rattle MPE useful to you?** A star on GitHub helps others find it. Thank you!

## License

Copyright 2026 Anthropic PBC

The code is under the [Apache License 2.0](LICENSE), except where a folder's `NOTICE` or license file says otherwise. [`NOTICE`](NOTICE) lists the notices for the work of others.

## The name

MPE stands for Morten Punnerud-Engelstad, who started this project and maintains it.
