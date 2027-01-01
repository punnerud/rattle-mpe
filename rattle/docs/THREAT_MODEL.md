# Threat model

Given a correct trusted base, Rattle is designed so that you can trust a program without reading its proofs, even if their author is careless or looking for a shortcut. Proofs can't contain holes or add their own axioms, and specifications can't depend on `proofs/`.

You still need to review the contracts and specifications, including any `lemmas/` that they import. We don't defend against hostile source code, dependencies or build files, or against an attacker on the build machine. This page is a summary, and [the details](THREAT_MODEL_DETAILS.md) have the full assumptions and longer lists of known issues.

## What a verified build guarantees

Assuming that the trusted base is correct, every run of a verified executable:

- Has no undefined behavior, for any input and any thread schedule.
- Meets `main`'s contract, including never panicking if the contract says so.
- Terminates if `main` is total, no thread is starved, and Linux answers the runtime's calls. A system call may block, so a total program does no IO.

A verified program can still abort by running out of a resource, such as stack, heap or threads, and the backend's theorem allows a stack overflow at any call. This means that a program that overflows its stack immediately satisfies any contract, so you still need to run it to know that it makes progress.

We make no claims about time, memory usage or side channels, and a contract about IO describes a program's system calls rather than what ends up on disk. Rattle makes no guarantees for a program that's built without proofs, where even safe code can corrupt memory.

## What is trusted

- **AnTT**: We trust AnTT's kernel, elaborator and cache, along with our interface to them. Its kernel and elaborator are new, and no person has read the kernel line by line.
- **The front end**: Proofs are about MIR, so a bug in lowering source to MIR or in reading a contract means that we verify the wrong program or statement.
- **The definitions**: We trust the semantics of MIR, the program logic's definitions and the statements of our theorems, including [the backend's](../compiler/backend/refinement/README.md). We also trust the standard library's contracts, which are what rule out heap overflows, use after free, and double frees.
- **The machine model**: We trust our models of x86 and Linux, whose Lean version is tested (often on an emulated processor) but not proven to match real systems.
- **The driver**: We trust the code that invokes AnTT, acts on its answer and writes the executable.
- **The** `rattle` **executable**: The backend's source is verified, but the executable that you run is not, so we also trust [its bootstrap](../bootstrap/README.md) and the AnTT and musl libraries it links.
- **The build**: We trust Bazel, our build rules, their caches and SHA-256. If you tell Bazel to take prechecked proofs, you also trust whatever produced them.

The borrow checker and proof generator are not trusted, since AnTT checks their output.

### The machine

We assume an x86-64-v3 processor that our model covers and a kernel that behaves as Linux 6.18 intends. Nothing checks these assumptions at run time, and a program can break some of them itself. The main ones are:

- No debugger is attached, and no other process modifies the program's memory, registers or executable.
- The program never opens a special file, such as its own memory in `/proc`, even through a symlink.
- File descriptors 0, 1 and 2 are open at startup.
- Resource limits leave enough room to start, and no seccomp filter blocks a call that the runtime needs.
- The process only receives certain signals, such as `SIGKILL` and the ones that it subscribes to.

The model is known to miss some rare executions, and our theorems say nothing about those. We test its Lean version and assume that the AnTT version is equivalent. See [the details](THREAT_MODEL_DETAILS.md#the-machine) and `x86-model/x86-user/docs/CLAIM.md` for the rest.

### Assumed of macOS (the ARM64 port)

The theorems about ARM64 programs with threads ([what isn't checked](../tools/arm64-port/M7/UNCHECKED.md)) assume this of `pthread_create` in the trusted model (`pthread_create_starts` in `compiler/backend/arm64/order/specs/Graph.antt`). It isn't a rule of Arm's. It was widened on 27 December 2026.

- **Old:** what the caller did before a granted call is ordered before everything that the new thread does.
- **New:** it is ordered before everything that the new thread does, and everything that the threads do that the new one starts, and so on. Also, no thread has started itself through any number of others (`starts_end`).
- "Did" means every read and write of memory, also ordinary ones. A thread here is one start, not a `pthread_t` value, which macOS may use again.
- **It's assumed of macOS alone, for every granted call however the thread came to it.** macOS hands the new thread over through locks in the kernel, and what a thread did before it releases a lock is ordered before what the one that acquires it does afterwards. libpthread itself relies on this: it writes the new thread's routine and argument with plain stores, and the new thread reads them with plain loads. The runtime's `DMB ISH` before the call is no part of the reason, since the proofs use this of runs that may have jumped past it.
- **Why we believe it (it isn't proved):** C11 and POSIX say that starting a thread synchronizes with the start of the new one, and C11's happens-before is transitive. So what comes before a start also comes before the starts that the new thread makes, whatever it does in between. A thread runs only after another has started it, so going back from a thread to the one that started it, and on, always ends.

The old text didn't say this of a thread that loads and stores nothing before it starts another. That let the model have runs that no machine has: a thread reads a value that only a later thread writes, and that later thread is started only because the value was read.

### Assumed of the processor and macOS: dependencies across a call (the ARM64 port)

A premise about the run that the model is asked of (`HasCrossingDependencies` in `compiler/backend/arm64/order/lemmas/Crossing.antt`). No theorem takes it yet.

- **Old:** a dependency from a load to a later store was recorded only where no call that maps or unmaps lies between them, since the program has a barrier on each side of such a call.
- **New:** also, where what the load gives decides a branch, an address or a size, with no such call between the load and that, the load comes before every later store of the thread, the kernel's own included.
- **Why:** a run may have jumped past the barriers, and the model then let a thread read a value that another thread writes only because of what the first did later. [What isn't checked](../tools/arm64-port/M7/UNCHECKED.md) has the reasons and what is assumed of the kernel.

## With foreign code

Each foreign function's contract becomes an axiom, and one false axiom voids every guarantee, including memory safety. Verifying a program prints these axioms and writes them to `NAME.verdict.axioms`, which is where to look after an up-to-date rebuild. You should read them carefully since [a clause can assume more than it appears to](THREAT_MODEL_DETAILS.md#with-foreign-code). These programs are only verified down to MIR, so we also trust the backend's handling of them, the linker, libc and everything else in the executable.

One case goes further, on arm64 macOS: a program of one thread whose C functions take at most 8 integers or `bool`s and return one, and are only called directly, has a theorem about its process (`mac_declared_program_follows`). There the linker and the executable's other code are covered as in the Mac theorem without C; what each C function does is still only its axiom.

## With axioms in proofs

A crate can opt into axioms such as excluded middle and choice, and verifying a program prints all of them. We expect AnTT to be consistent with those two, but this has not been proven. Our logic, standard library and compiler don't opt into any.

## Known holes

- **Stale AnTT caches**: AnTT has accepted false statements because of stale files, for example when an allowed axiom changed and files checked before that were still in use. Its soundness record says which of these faults are still open. After changing or moving anything in a library, delete any old file and all checked files, including each step's `.cache` folder, and rebuild every step. We have used an earlier fault of this kind to verify a false contract by running the prover's steps by hand. The ways that we found are now refused or show up in the printed axioms, but there may be others, and we know of none under Bazel.
- **Custom axioms in AnTT**: If AnTT infers part of one of your own axioms or the definitions beneath it, such as with a tactic, an instance, an implicit argument or an `unfold`, the axiom's meaning can depend on how its libraries are built and ordered, and its printed type may not show this. We have used a contrived axiom like this to verify a false contract, including under Bazel. Write those parts out explicitly, and list your libraries in the same order everywhere.
- **Editing during a build**: A `rattle` step reads each file again before it answers. If one has changed, there is no answer: the step names the file, removes its output and ends with status 4. A pipe can be read only once, so a step takes one only as a descriptor that it was given, as `/dev/stdin` or `<(..)`. At any other path a pipe could have taken a file's place, and there is no answer either. Bazel does not guarantee this: it only keeps the result of a changed action out of a remote cache, so a build can still describe the earlier text, and a file that a step reads through a link or from outside its inputs is not checked.
- **Misleading contracts**: A contract can say less than it appears to, without any warning. For example, `Some N` in a pattern binds a new variable and matches any `Some`. See [the known cases](THREAT_MODEL_DETAILS.md#contracts-that-mislead).
- **Unlinked libraries**: A library may have unproved modules, and some checks only run on a whole program, so a library that builds can still have a false contract. Only rely on its contracts from a verified program.

The details list [several smaller holes](THREAT_MODEL_DETAILS.md#known-holes). [AnTT's overview](../../antt/docs/overview.md) covers the known holes in the proof checker.

## Known bugs in the front end

The front end's correctness is best effort, and it [silently miscompiles some programs](THREAT_MODEL_DETAILS.md#known-bugs-in-the-front-end), for example by picking a different method than you would expect. These programs can still be verified, since the proof describes the MIR that the front end produced rather than the source as you read it.

## Testing

We have compared the front end against an independent compiler, fuzzed the backend against the MIR interpreter, and had AI agents [attack and audit](THREAT_MODEL_DETAILS.md#how-it-has-been-tested) nearly all of this folder. The audit, which didn't cover AnTT or the machine model, found no miscompilations in the verified backend for programs without foreign code, but it found dozens of bugs in the front end, foreign code support and contracts. Some are still open and unlisted, and since every search has found something, you should expect more.
