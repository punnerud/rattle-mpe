# macOS for the arm64 proofs

A model of macOS as far as a linked program needs it: the executable file, what `dyld` leaves in memory, and
libSystem. It stands where upstream has the model of Linux.

| File | Contents | Trusted |
|---|---|---|
| `specs/MachO.antt` | `parse`: segments, entry point and pointers, read from the file's bytes | yes |
| `specs/Opcodes.antt` | `opcodes_at`: the pointers of a file that lists them in the older format, `LC_DYLD_INFO_ONLY` | yes |
| `specs/Dyld.antt` | `IsLoaded file process`: the process at the entry point | yes |
| `specs/System.antt` | `IsDarwin`: when a service is due, and what a call changes | yes |
| `specs/Freed.antt` | `freed_on_darwin`: which pages of a range macOS is asked to unmap | yes |
| `specs/Threads.antt` | `HasThreads`: waiting, waking, giving up time, unmapping, and starting a thread. `lemmas/ThreadExample.antt` has a kernel that keeps it | yes |
| `specs/StartCalls.antt` | `IsStarted`: `getrlimit`, `sysconf`, `signal` and C's `exit`, which only a program's start calls. `lemmas/StartExample.antt` has one kernel that keeps it, `IsDarwin` and `HasThreads` together | yes |
| `lemmas/Library.antt`, `Stub.antt` | A routine's way from compiled code to libSystem, through the linker's code for the import, and back | proved |
| `lemmas/Sleeping.antt` | `runs_wait`, `runs_yield`, `runs_wake`: the routines `wait` and `wake`, word by word | proved |
| `lemmas/Answering.antt` | `does_wait`, `does_wake` and `does_unmap`: they keep what the thread model asks of them | proved |
| `lemmas/Unmapping.antt` | `runs_unmap` and `runs_unmap_nothing`: `unmap_pages`, and which pages it leaves | proved |
| `lemmas/Lifting.antt` | `lifted`: what is proved of threads that keep a promise holds of the plain process | proved |
| `lemmas/Promise.antt` | `does_kept_wait`, `does_kept_wake` and `does_kept_unmap`, where room below SP is no premise, and `follows_if_kept` | proved |
| `lemmas/Unread.antt` | `runs_beside_it`: a function may have a distance that is the number of `MOV SP, X12`, since no thread runs it | proved |
| `lemmas/System.antt` | `is_darwin`: a kernel that is as `IsDarwin` says | proved |
| `lemmas/Example.antt` | Small code beside a libSystem, where every premise of `IsDarwin` holds | proved |
| `specs/Writing.antt` | What `parse` finds in a file for which `IsWritten plan body file` holds. That record is [`macho_image`'s](../../macho/image/README.md), which writes such files | no |
| `lemmas/Parsing.antt` | `parses`: `parse` finds the plan in those bytes | proved |
| `lemmas/Linked.antt` | `linked_image`: a program is an `Image` once macOS has loaded a file with `IsLinked objects names file`, which `macho_image`'s `write` ensures | proved |
| `lemmas/Complete.antt` | Any plain program has such a file and a process that loads it | proved |
| `lemmas/Opcodes.antt` | `reads_back`: the pointer that `dyld` writes is what the program then loads. `negative_addend`: also if the addend is negative | proved |
| `lemmas/Binding.antt` | `is_bound`: the table holds the addresses of the imports, in their order | proved |
| `lemmas/Words.antt` | The words of the start code | no |
| `lemmas/Start.antt` | `start_runs`: start code in arm64 words that writes the settings, run on the processor's model | proved |
| `lemmas/Entering.antt` | `enters` and `leaves`: the rest of that code, up to `main` and from there to `_exit` | proved |
| `lemmas/Filling.antt`, `Listed.antt` | The loop that fills in the pointers of constants, and that the linker's list is what it needs | proved |
| `lemmas/Calling.antt` | `is_entry` and `has_ended`: how the two meet the contract of `main` | proved |
| `lemmas/Starts.antt` | `begins` and `ends_at_exit`: the same where the linker puts it, with memory that is `Started` | proved |
| `lemmas/Program.antt`, `Slots.antt` | A program with a compiled `main`, the function that it may call, and the runtime's items | proved |
| `lemmas/Witness.antt` | `is_whole_program`: such a program, from any file that `write` makes of it to the end of its process | proved |
| `lemmas/Main.antt` | `fn main() -> u8 { 42 }`, and that its code is what the generator's specification asks for | proved |
| `lemmas/Labelled.antt` | A function's code with labels, from the original's own way to join pieces | proved |
| `lemmas/Sum.antt`, `SumCode.antt` | The same for a `main` with a loop and a call, and that it keeps a contract | proved |
| `lemmas/Returning.antt` | A `main` whose steps can be computed keeps a contract that gives its status | proved |
| `lemmas/Arriving.antt` | The code of such a `main` gets to its return after finitely many moves | proved |
| `lemmas/Opening.antt`, `Opened.antt` | The start code of any program, and what it does | proved |
| `lemmas/Placed.antt`, `Hosted.antt`, `Begun.antt` | Memory as that code leaves it, the program as the original's theorems take it, and how its `main` begins | proved |
| `lemmas/Library.antt`, `Stub.antt` | What any routine that calls libSystem does before and after the call, and how a call reaches it through the linker's stub | proved |
| `lemmas/Transferring.antt`, `Leaving.antt` | The words of `read` and `write` in 19 instructions, and of `exit_group` in two, run on the processor's model | proved |
| `lemmas/Served.antt` | `does_read`, `does_write` and `does_leave`: these words do what the original asks of a routine for the system call | proved |
| `lemmas/Near.antt` | The stub that a routine has at its end, which finds the import table by a distance of 32 bits | proved |
| `lemmas/Routed.antt` | `has_transfer` and `has_exit`: a linked program with the code of these routines has what `Transferring` and `Leaving` ask for | proved |
| `lemmas/Lifting.antt` | A processor whose registers keep a promise, and what a run of it says of the plain one | proved |
| `lemmas/Kept.antt` | `follows_with_promise`: the original's theorem about threads, where every routine may count on such a promise | proved |
| `lemmas/Mapping.antt`, `Granted.antt`, `Remapping.antt` | `does_kept_map` and `does_kept_remap`: the words of `map_pages` and `remap_pages` do what the original asks of them | proved |
| `lemmas/Spawns.antt`, `Spawned.antt` | `does_kept_spawn`: the words of `spawn`, for the thread that calls it and for the new one, do what the thread model asks of them | proved |
| `lemmas/SpawnHosted.antt` | `has_spawn`: a linked program with that routine has all that `does_kept_spawn` asks of the link | proved |
| `lemmas/ToldThreads.antt` | `threads_told`: what `HasThreads` promises holds too once failures have Linux's numbers | proved |
| `lemmas/Threading.antt` | `serves_threads`: a linked program with the six routines for pages and threads has what the original asks of each | proved |
| `lemmas/Serving.antt` | `has_stubs`: a linked program with these routines has all the stubs that the original's theorem asks for | proved |
| `lemmas/Quiet.antt` | `keeps_to`: a check that a program's MIR asks the system for no more than this | proved |
| `lemmas/Correct.antt` | `program_follows`: the process of any program that calls no more than `read`, `write` and `exit_group`, and may map pages and use threads, follows its source | proved |
| `lemmas/Whole.antt` | `a_whole_program` and `sum_ends_with_55`: the two programs. `add_checked_implements`: the second meets every premise of `arm64_implements`. `there_is_one` and `there_is_a_sum`: each has a file and a process | proved |
| `lemmas/Reading.antt` | Safety, step by step, of a `main` that loops, calls and loads from a static | proved |
| `lemmas/Table.antt`, `TableCode.antt` | A `main` with a loop over a static table and a call, that it's safe, and its code | proved |
| `lemmas/Tabled.antt` | What is common to the linked programs of the next rows, for any such `main` | proved |
| `lemmas/Joined.antt`, `ThreadedWhole.antt` | The six routines linked beside any such program, and `threaded_program_follows`, `threaded_program_runs` and `threaded_ends_with_42` | proved |
| `lemmas/TableWhole.antt` | `table_program_follows`: that program, linked, meets every premise of `program_follows`. `table_program_runs`: it has a file and a process | proved |
| `lemmas/Speaking.antt` | Safety, step by step, of a `main` that makes system calls, whatever they answer | proved |
| `lemmas/Saying.antt`, `SayingCode.antt` | A `main` that writes a static and exits, that it's safe, and its code | proved |
| `lemmas/SayingWhole.antt` | `saying_program_follows` and `saying_program_runs`: the same of that program | proved |
| `lemmas/Hearing.antt`, `HearingCode.antt` | A `main` that reads into a static and exits, that it's safe, and its code | proved |
| `lemmas/HearingWhole.antt` | `hearing_program_follows` and `hearing_program_runs`: the same of that program | proved |
| `lemmas/HandedWhole.antt` | `handed_program_follows` and `handed_program_runs`: a program to which MIR gives the arguments and the environment, in a process with one of each | proved |
| `lemmas/Adapting.antt`, `Adapted.antt` | `adapter_runs`: the adapter, `_call_c` and the stub, run on the processor's model, do what MIR says of a call of C | proved |
| `lemmas/Asking.antt`, `AskingProgram.antt`, `AskingCode.antt`, `AdapterCode.antt` | A `main` that calls `getpid` through `extern "C"`, that it's safe, its code, and the adapter's | proved |
| `lemmas/AskingWhole.antt` | `asking_program_follows` and `asking_program_runs`: the same of that program | proved |
| `lemmas/Copying.antt` | `copying_is_not_covered`: the check that no word writes SP refuses a `_call_c` that copies arguments to the stack | proved |
| `lemmas/Stepping.antt`, `Entered.antt`, `CalledFromC.antt`, `EnteredCode.antt`, `Within.antt`, `EnteredWhole.antt` | `enter_gives_back`: `_enter`, the way in from C, gives C its SP and registers back, if `_lend`, `_take_back` and the code that C asked for come back | proved, on those premises |
| `lemmas/Framed.antt` | `frame_gives_back`: the frame of the ways in from C gives C its SP and registers back, if what runs in between leaves it alone and comes back with its address in X22 | proved, on those premises |
| `lemmas/EndedFromC.antt` | `from_c_gives_back`: the same of `from_c`, by which a thread's locals are dropped, if `_end_thread_here` comes back with SP and the frame as they were. `end_keeps`: it does where it may not write the frame | proved, on those premises |
| `lemmas/EndingThread.antt` | `thread_is_ended`: `_end_thread_here`, run from hosted's own instructions for it, comes back with SP and the frame as they were, if each routine that it calls does, `pthread_setspecific` answers 0, and the premises on memory, the key and the thread's record hold. `from_c_ends_a_thread`: `from_c_gives_back` with that in place of its premise. Nothing instantiates either yet | proved, on those premises |
| `lemmas/BegunFromC.antt` | `begin_gives_back`: the same of the second part of `pushed_spawn`, by which a new thread begins, if `_run_thread` comes back with SP and the frame as they were. `run_keeps`: it does where it may not write the frame and calls no C | proved, on those premises |
| `lemmas/RunningThread.antt` | `thread_is_run`: `_run_thread`, run from hosted's own instructions for it, comes back with SP and the frame as they were, if each routine that it calls does and the closure leaves no call open. `from_c_runs_a_thread`: `begin_gives_back` with that in place of its premise. `spawns_a_thread_that_joins` uses `thread_is_run`, and `holds_together` meets its premises with stand-in words; nothing instantiates `from_c_runs_a_thread` | proved, on those premises |
| `lemmas/OnOurStack.antt` | The rules that both of these use: a routine that writes one stretch of its stack and calls others from there | proved, on premises about each call |
| `lemmas/SpawnAsks.antt`, `SpawnFails.antt` | `spawns`: the words of `spawn` of a program that C may call, for the thread that calls it, from the routine's entry back to its caller | proved |
| `lemmas/NewThread.antt` | `spawns_a_thread_that_runs`: that, and what the new thread does from where libSystem starts it to its end. `SpawnInstance.antt` shows that its premises hold together | proved |
| `lemmas/SpawnInstance.antt` | `holds_together`: a few words for each call of C's library meet every premise of `spawns_a_thread_that_runs`, on the processor's own steps. No image with all the words is built | proved |
| `lemmas/JoinedThread.antt` | `spawns_a_thread_that_joins`: the same with `_run_thread` proved in place of the premise about it | proved |
| `lemmas/JoinedInstance.antt` | `holds_together`: the premises of `spawns_a_thread_that_joins` hold together, with words that stand for C's library and for what `_run_thread` calls. No image with all the words is built | proved |
| `lemmas/CEntry.antt` | `hands_start`: the words of `_rattle_darwin_main`, up to the runtime's start, if `_NSGetEnviron` comes back as a function does. No instance is shown | proved |
| `lemmas/LinkedCEntry.antt` | `has_c_entry`: the object that `with_macos_c_entry` adds, loaded in a linked program, has the words that `hands_start` is about, with a `BL` to where `_NSGetEnviron` was put and a `B` to the start. That `ld` loads the object so is assumed | proved |
| `lemmas/SwitchedToC.antt` | `comes_from_c`: a routine by which our code calls C on C's stack comes back with SP and our registers as they were, if C keeps SP, X19 and the bytes that the routine saved. `opens` and `closes` follow its words, and `has_switch` finds them in a linked program | proved, on that premise about C |
| `lemmas/AskingC.antt` | `ending_calls_do`, `running_calls_do`: what `_end_thread_here` and `_run_thread` ask of those routines, from what C itself does (`CEnds`, `CRuns`). `ending_rests_on_c` and `running_frees` put `frees` in too (`FreesHere`) | proved, on premises about C and the closure |
| `lemmas/UnmappedHere.antt` | `unmaps_here`: `UnmapPages`, run from its words on any thread, comes back with SP and our registers as they were, if C's `munmap` does what its caller needs. `has_unmap` finds the words in a linked program | proved, on that premise about C |
| `lemmas/SizedHere.antt` | `sizes_here`: `_borrowed_size`, from hosted's own instructions, answers the length of a spare pair. `frees`: all that a thread asks of both routines to free its memory (`FreesDo`) | proved, on premises about `munmap` and memory |
| `lemmas/LibraryPanic.antt` | `explains`, `panics`: the written words of a library's panic routine come back as a function does, or never, at the trap, and write only in their frame and C's memory, if `dladdr`, `strnlen` and `writev` come back as functions do. What is printed isn't stated. `LibraryPanicInstance.antt` shows that the premises hold together | proved |
| `lemmas/LibraryStart.antt` | The written words that start a library's runtime, wait for it, park its main thread and finish: `opens`, `swaps`, `loses`, `wins`, `runs_rounds`, `runs_main`, `parks_enters`, `parks_round`, `reports`, `skips`, `publishes`. Each is of one thread's own steps, with C's functions as premises. `LibraryStartInstance.antt` shows that the premises hold together | proved |
| `lemmas/Checked.antt` | `panics_is_outside`: a program that writes a message before it aborts is outside the theorem if it has no routine for `write`, because the check refuses it | proved |

The routine of `SpawnCode.antt` (177 words, with its stubs inside) is not what the compiler writes today: 128 words
whose calls go to stubs that are items of their own. So `has_spawn` and what rests on it (`SpawnLinked.antt`) speak of
no program that is built today.

"No" means that nothing false can follow from a mistake there: `parses` is what ties it to `MachO.antt`.

## The start code of the first two programs

68 words of arm64. It fills in the pointers of constants, writes the settings, puts SP in X12 and the address of
`_exit` in X13, gives `main` a stack, and calls it. Then it goes to `_exit`, with what `main` returned in X0. It never writes
SP: `ends_at_exit` says that SP is then what `main` left it, and no longer that it is what `dyld` gave.

- The linker lists the pointers between `PointersStart` and `PointersEnd`, and leaves the constants that hold them
  among the variables. The first 25 words are upstream's loop over that list. `begins` says that memory is then as
  `Started` asks, with every pointer in its place. Both programs have a constant that points to `add`, and
  `has_pointer` says that it holds `add`'s address when `main` begins.
- **Those constants stay writable.** The model shows it (`rights_of`), and nothing protects a program against a stray
  write to one. An `mprotect` after the loop would, and it isn't there yet.
- Compiled code has its stack pointer in X4 and never touches SP. So `main`'s stack is 60 KiB of the program's own
  zeroed memory, with a page for thread locals after it, and libSystem has all of `dyld`'s stack below SP.
- `main` has to keep X13, so nothing is read from memory after it. X12 isn't used any more.
- Both programs have 256 MiB of tables, as every Mac program that `rattle` builds unless it is told otherwise. No arm64
  branch reaches across that. So each program also has code with two `Branch26` that have no stub: a call of `main` and
  a jump to `Overflow`. `write` takes them because each reaches its target in the finished layout (`each_lands`). The
  linker's rule for Linux, that a branch could cross the whole image, would refuse both programs. `far_branch_is_refused`
  in `link` says that one branch out of reach is enough for a refusal.
  Seven wrong versions of the linker's rule were tried, among them one that looks at the first branch only and one that
  lets a branch reach twice as far. A proof in `link` or `object` failed for each. Two more, no check at all and a check
  whose answer isn't used, were refused only because a name was missing, so they show nothing. They were changed by
  hand and aren't in `tests/wrong.py`.
- The linker needs nothing new for libSystem: its table is at `LocalsEnd`, and import number k is 8 * k bytes on.
  `import_is_bound` says so for any program that `write` makes a file of.

`a_whole_program` says of every file that `write` makes of the program, and every process that loads it:

- From the entry point the code runs to `main`, under the rights that macOS gave (`runs`).
- From there it does what MIR does, until MIR's `main` returns (`main_runs`, field `follows`).
- If that returns the `u8` n, the code runs on to `_exit`, and the service that is due there ends the process with
  status n (field `ends`), if SP is where `main` found it.
- Memory then has all that MIR takes from the image: constants, with their pointers, and settings (`has_image`).
- Such a return and such a kernel exist, so the last point isn't about nothing (`has_an_end`). That takes one thing
  more: that `dyld` gives each function of libSystem an address of its own (`AreDistinct`).

`Sum.antt` has a second program. Its `main` adds the numbers from 10 down to 1 in a loop that calls `add`.

- `sum_is_correct`: it keeps the contract that it returns 55 and calls nothing outside the program.
- `sum_ends_with_55`: from `main`'s first instruction, the simulation takes finitely many moves to a point from which
  the code runs on to the service that ends the process with status 55, if SP is where `main` found it.
- `sum_is_promised`: whatever contract without inputs is proved of it, 55 is a status that the contract allows.

**Why these two take something of SP.** They follow one thread's code beside MIR, and there a call of the runtime may return
with any SP. The start code used to put SP back after `main`, but no instruction that a proof runs may write SP now. The
theorem about threads has SP at every step, so `threaded_ends_with_42` below says what status the process of a program ends
with and takes nothing of SP. It is the one to quote for that.

`sum_ends_with_55` has one way out: a call may find that the stack is full, and then the process stops with a trap. MIR
allows that for any call, so no proof about MIR excludes it. The theorem is also about MIR and the code side by side,
which is what `Reaches` means: it isn't yet one run of the processor from the entry point to the end.

## Any program that calls no more than `read`, `write` and `exit_group`, with or without threads

**This and the programs that are proved whole here are made by hand in the proofs, with an earlier runtime.** Their start code
and routines aren't the ones that the compiler writes today (`runtime/src/macos_arm64.rt`), and no program that it builds is
one of them. Where "any program" is said below, it means any with that start and those routines.

`program_follows` (`lemmas/Correct.antt`) isn't about one program. It takes any source and objects with `Suits`, any file
that `write` makes of them, any process that loads it and any kernel with `IsDarwin`. If MIR allows no fault (`IsSafe`),
the process does only what the source allows: every state that its threads reach follows a state of the source
(`FollowsSource`), from the entry point on.

**A program that spawns has the start with 4128**, which is what the compiler writes for `main`'s limit (a program
without threads keeps 4112 here). Its threads keep 16 bytes below their stacks, where a call to C notes something, so
`main`'s stack starts 16 bytes above the pages that the start gives it, and those have to be at least 4144 bytes.

**On macOS a spawn may also be refused because the system wouldn't close the guard**, the pages below the new thread's
stack. A refused spawn is one that was refused a thread or memory, and here "a thread" includes this.

**For a program with threads this isn't yet a claim about a Mac.** `program_follows` takes one now (`Uses.threads`), but
its machine has the memory order of x86, and an ARM64 processor allows more (see [What is assumed](#what-is-assumed)).
Such a program needs one premise more, `HasThreads`: what macOS promises of the functions that the six routines call.
`ThreadedWhole.antt` has a program with the six routines that meets every premise, but its `main` starts no thread.
What the memory order of ARM64 allows a program that does start threads is in `lemmas/Sourced.antt`
([see order](../order/README.md#from-a-safe-source-on-macos)): it takes that a new thread of the run begins as
`pthread_create` was asked to begin it (assumption 21 below). No program is yet shown to meet every
premise of it at once. It doesn't yet cover a real program's started thread, which calls
`pthread_self` before its function: the theorem follows a thread only up to such a call. What the
ends of such a run give (a thread's end, the exit status, `main`'s `ensures`) is at the end of `lemmas/Sourced.antt` and in
`lemmas/ShownEnsures.antt`. `lemmas/Loosest.antt` has a theorem with less to
show of the kernel, only for a program that neither starts a thread nor makes the mapping call, which `map_pages` makes
for a large block: every other program is to look in `Sourced.antt`.

- **`Suits`** says that the baseline compiled the program (`HoldsCode`, `HoldsStatics`), that this start code, two traps
  and the routines for its system calls are linked with it, and that a yes-or-no check of the MIR passes.
- **Foreign functions** may be in the program if each has code that is shown to do what MIR says of it
  (`HoldsForeign`), wherever libSystem is. That code may call the C functions in the list `called`. The model has only
  those that compute from their arguments, and from the bytes that these name, a number and what to write into the places
  that they are handed (`Computes`): they come back, call nothing of the program's, change no other byte of its memory and
  may change `errno`. A declared function takes integers, `bool`s, references to integers (`&T`,
  `&[T; N]`, `&[T]` and their `&mut`), `&bool` and `&[bool; N]` (`Declared.antt`); nothing is assumed about a call where
  a range is misaligned or a `&mut` shares a byte with another reference. **Only one call has such
  a proof**, `getpid()` in the example `AskingWhole.antt`, so no other program that calls C is covered.
- **The check** is `keeps_to` (`Quiet.antt`), with the calls that the program has routines for (`Uses`). It refuses a
  function with any other system call in it, and one with a mapping, a thread, a wait or a wake unless the program is
  linked with the six routines for those. A program has all six or none. A bare `abort` always passes, since the
  backend has a trap for it.
- **Panics with a message** are of two kinds. `std`'s `panic!` prints with an ordinary `write`, on Linux too, so it
  passes with that routine. **The theorem says nothing yet about a program that can reach one of `core`'s panics with a
  message**: they make MIR's system call `report`, which the check never lets through. The original covers those
  through its own event, `report`, which it allows only where the claim says `may_panic`. The runtime for macOS sends a
  report as a plain `write` to descriptor 2 (`runtime/darwin/threads.c`), so covering it needs more than a line here.
- **`HasNames`** says which import is which: `_exit`, `sigaction`, then `read` and `write` if they are used, and
  `__error` and `OSAtomicAdd32` if either is. With threads, `thread_names` follow from the seventh on. `pread` comes
  after those, with `read`. A C function's address is among the first 32.
- **A failure is told with Linux's number for the error**, since that is what `std` compares it with. libSystem gives -1
  and puts its own number in `errno`. The routine then asks `__error` where that is and `OSAtomicAdd32` what is there, and
  looks it up in a table of its own (`LastError.antt`), which is the one of `std`. A number that isn't in it is told as
  `EIO`, as `std` does. macOS may fail with any number in the model, as it does. What changes is only how the result shows
  in MIR's trace (`as_told` in `specs/Told.antt`), so two of macOS's errors that Linux has as one are told as one. This is
  of the program that names Linux's calls. What is assumed is of macOS's own kernel, and what the routines take of the told
  one is proved from it.
- **SP stays where `dyld` put it, and that is no premise about the program.** To run an instruction takes that it doesn't
  write SP (`KeepsSp`, a part of `MayRun` in `../processor/specs/Chip.antt`). The proof of each step gives it, and the theorem
  shows that each instruction a thread runs may run, so every routine finds SP as it was (`step_keeps_sp` in `Promise.antt`,
  `Kept.antt`). Nothing is asked of a word that no thread runs, such as a distance in the code. So it doesn't matter how
  large the program or its tables are, or that a distance is the same number as an instruction that writes SP.
  **Outside, until there is a rule for moving SP and putting it back**: the routines that do so. They are the one that
  calls C with arguments on the stack, the ones that C calls (callbacks and a library's functions), and `enter` of a thread
  that runs on a stack of its own. A program that is linked with one and runs it has no proof here.
- Every program here has 256 MiB of tables, as `rattle` gives a program unless it is told otherwise.
- **`gives_room` is a premise**: libSystem's functions have the room that they need where SP is a multiple of 16 with
  64 KiB of the process's stack below it. `IsLoaded` says that `dyld` leaves SP so, and `has_room_first` uses it.
- **The start code** is another one (`Opening.antt`, 108 words). It records where the arguments and the environment lie
  (`Noting.antt`), fills in the pointers and the settings, asks to ignore SIGPIPE, and looks at the answer: if that
  failed, it stops with a trap. `main`'s stack ends 64 KiB below the SP that `dyld` gives. If that isn't above the
  program, it stops with a trap as well. So `main` uses the main thread's own stack, and libSystem has what is above and
  below it.
- **`stack_is_given`**: macOS lets the process read and write that stack.
- The source's target is still `x86_64`, and its system calls are Linux's (`linux_calls`), which such a program doesn't
  make. The backend's theorems have no other.
- **`GivesInputs` says what the program is given.** Either MIR's configuration has no inputs, or it has the arguments
  and the environment of this process, byte for byte, and then MIR sees them in the three read-only statics that it has
  for them on Linux too. Two things are asked in the second case: that the loaded program's statics don't clash
  (as the original's theorem asks), and that the stack is above the program. macOS puts it there, but where it didn't,
  the process would give up before `main`, and for a program with inputs we haven't proved what MIR says of that.
- The tables that statics point into are built by the start before `main`, on `main`'s own stack, and the pointers are
  filled in then. The start code has no guard page: the compiled code compares with a limit before it uses its stack.

`Table.antt` has a third program, which shows that the premises can be met. Its `main` adds the entries of a static
table in a loop that calls `add`, and returns 42. It makes no system call.

- `table_program_follows` is about any file that `write` makes of it, any process that loads it and any kernel with
  `IsDarwin`. `suits_there` gives `Suits`, and `is_safe` gives `IsSafe`.
- `table_program_runs` names a file, a process and a kernel, and has no premise.
- The status 42 is stated for the same `main` linked with the six routines, below. `tests/programs.py` runs the file and
  sees it.

`ThreadedWhole.antt` is the third program linked with the six routines for threads and pages (`Joined.antt`).

- `threaded_program_follows` takes any kernel with both `IsDarwin` and `HasThreads`.
- `threaded_program_runs` names a file, a process and a kernel (`ThreadSystem.antt`), and has no premise. So the premises
  don't contradict each other. Its `main` calls none of the six, so it says nothing of a thread that starts.
- `threaded_ends_with_42`: whatever steps the process and the kernel take, if it has ended with a status, that is 42. Its one
  premise about the kernel is that the process follows the source, which `threaded_program_follows` gives for any kernel with
  `IsDarwin` and `HasThreads`. It has no premise about SP. **It doesn't say that the process gets to its end**: it may run out of stack, as the source allows.

`Saying.antt` has a fourth, which does make them: `write(1, &TABLE, 3)`, then `exit_group(42)`. `saying_program_follows` and
`saying_program_runs` (`SayingWhole.antt`) say the same of it as the two above, and the second has no premise either. Its
kernel may give `write` any answer that `IsDarwin` allows, a failure too, and the program is safe with each. It throws
the answer away, so it shows nothing of what a program can read from it.

`Hearing.antt` has a fifth: `read(0, &raw mut TABLE, 3)` into a `static mut`, then `exit_group(42)`.
`hearing_program_follows` and `hearing_program_runs` (`HearingWhole.antt`) say the same of it. Whatever comes is put in the
static, and the program is safe with any bytes and any answer. It doesn't look at them, so it shows nothing of a program
that computes with what it has read.

`HandedWhole.antt` is for `gives_these`: the program of `Sum.antt`, whose MIR is given one argument, `p`, and one variable,
`A=1`. `handed_program_follows` is about any process with those two whose stack is above the program, and
`handed_program_runs` about one that there is, without a premise. **The program doesn't look at what it's given**, so this
shows that the premises hold together, and nothing of a program that reads its arguments. That no placement of the three
statics is a fault, and that they leave nothing to clean up, is the original's own test (`starts_fresh` in
`refinement/behavior/tests`, and `starts_defined` beside it).

`AskingWhole.antt` has a sixth, the first that calls C: `getpid()` through `extern "C"`, then the status 146.
`asking_program_follows` says the same of it, in any process where `dyld` gives `getpid` an address outside the program that
isn't one of the two functions that find a failure's number (`AreApart`). `asking_program_runs` has no premise.

- **What it takes for granted of `getpid`**: it returns, with a number of 32 bits that is the same each time, needs at most
  64 KiB below SP, and keeps the registers that Apple's convention says (`specs/Called.antt`). The code of C isn't looked at.
- **Covered**: functions like that one, without arguments, which don't change the program's memory and don't call back.
- **Open**: arguments, on the stack and in registers, callbacks, functions that read or write the program's memory, `errno`,
  and results that change from call to call.
- **Each routine goes back by `RET X16`**, with the address that it takes from the program's own stack, and so does
  `_call_c`. The jumps to libSystem's functions, and between a routine and its stub, stay `BR`.
- **The adapter's and `_call_c`'s words are written out in these files.** `_call_c` has 45 words here, with a reserve of 4112 bytes where the one written today has 4128. The one that the
  opt-in compiler with the proved encoder links has 58, with a loop for arguments on the stack that moves SP. The check of
  the linked words refuses it (`copying_is_not_covered`), so no theorem here is about a program that calls C as that
  compiler links it. The compiler that ships by default has another call sequence, and nothing here is about that.
- **Not claimed**: that `_call_c` clears its note, the word that says that C is running. `IsBack` leaves that place out.
  It belongs to callbacks, where the note is read.
- **Its wrong variants**: `tests/wrong.py` has 19, all refused, and 19 of those refusals count: each comes at the contract
  that was changed, at a claim about what the code does, or at what a word means. A lemma that spells the old word,
  a missing name, or types that no longer fit show nothing.

`Checked.antt` shows what stays outside. A function that checks something, writes a message with `write` and aborts is refused
(`panics_is_refused`), and a program with it can't have `Suits` without a routine for `write`, because of the field
`keeps` alone (`panics_is_outside`). With one it passes the check (`panics_is_taken`). The same function without the
message is accepted either way (`stops_is_taken`).

What an ARM64 entry beside `x86_64` in `logic/semantics/language/src/Target.antt` would touch: the numbers of the system
calls and `linux_calls`, the size of a page (4 KiB there, 16 KiB here), the memory order of `RattleMachine`, and
each premise that says `is_for_x86` (`FitsBackend`). None of that matters to a program without system
calls, mappings and threads, so it is left for the steps that need it.

## The way in from C

C reaches the program's code through `_enter`: when it calls back, and when it calls a function of a Rattle library.
`enter_gives_back` (`EnteredWhole.antt`) follows all its 74 words on the processor's model. C gets back SP, X19 to X30 and
V8 to V15, and finds in X0, X1 and V0 to V3 what the code left for it.

- **The words are the runtime's.** `is_what_is_written` says that they are what `enter` in `runtime/specs/Darwin.antt`
  writes, and `has_enter` that a linked program has them, with a `BL` to each of the two routines that the linker chose.
- **X21 and X22 don't matter.** The program's code may use them as it likes. `_enter` finds its frame again by the word at the
  SP that the code got, and the frame has all of C's registers, these two as well.
- **Premises about our own code**: `_lend`, the program's code and `_take_back` each come to the word after the call to it. They
  may ask the kernel on the way (`Way`), and what the thread may read and write can be something else afterwards, as when
  `_lend` maps a stack. After each of them the thread still has the block, the frame and the 4096 bytes below the block (`IsReady`).
  **None of this is proved from the two routines' own words.** `hosted` proves which instructions each of them is
  (`Lends` and `TakesBack` in `abi/ffi/hosted/specs/Entry.antt`), but not what those do.
- **That they leave SP and `_enter`'s frame alone is no premise where they run with rights that leave the frame out**
  (`code_keeps`, `lend_keeps`, `take_back_keeps`, by `Within.antt`): no step of theirs writes SP or what they may not write.
  This covers only a stretch that asks the kernel for nothing. `_lend` asks it when it maps a stack, and so may the program's
  code, so for those it is still a premise.
- **What it assumes about C** is 23 [below](#what-is-assumed).
- **Its wrong variants**: `tests/wrong.py` has 7, all refused. 5 of those refusals count: registers that come back from the wrong
  place, SP off by 16 at the return, V14 and V15 left out, the block kept in X21 while the code runs, and X22 stored in the
  block's place. The other 2 let the code write the word at its SP, or C's registers in the frame, and show only that these premises are used.
- **Not said**: what the code does with the arguments, and that a panic ends the program before C is reached.

### The frame, a thread's end and a new thread

The runtime's specification has one frame for what C wants back: the 11 words of `open_c_frame` and the 12 of `close_c_frame`.
`_enter` and `from_c` have it, and so has the first function of each thread in a program that C may call (`pushed_spawn`). With
the encoder that doesn't push, the start (`head` and `tail`) and `spawn` have it too. The start of the other encoder has none: it
leaves by `exit`, so it never returns to C.

- **The frame** (`Framed.antt`): `opens_with` and `closes_with` say that the two parts add these words to any routine with room for
  them. `frame_gives_back` runs them on the processor's model, wherever they lie. C gets back SP, X19 to X30 and V8 to V15, and
  finds X0 and memory as they were when the frame was closed.
- **Its premise is what runs in between** (`IsUntouched`): it comes to the closing part with the frame's 224 bytes as they were and
  the frame's address in X22. The thread may still use the frame, and SP may go back to it.
- **A thread's end** (`EndedFromC.antt`): `from_c`, by which C drops the locals of a thread. `from_c_gives_back` follows all its 33
  words. `is_what_from_c_writes` says that they are what the runtime's specification has, and `has_from_c` that a linked program has
  them, with a `BL` to the `_end_thread_here` that the linker chose. `from_c` finds the frame by SP, so X22 is no premise here.
- **What `from_c` asks of `_end_thread_here`** (`HasEnded`): it comes back to the word after the call, with SP and the frame as they
  were, and the thread may still use the frame and the 8 bytes below it. `end_keeps` gives SP and the frame for a stretch that runs
  with rights that leave the frame out and calls no C.
- **`_end_thread_here` has that from its own instructions** (`EndingThread.antt`). `hosted` proves that its code is `EndsThread`
  (`abi/ffi/hosted/specs/Entry.antt`), and `thread_is_ended` follows that whichever way it goes: C ended a thread of
  ours, a call is still open before the destructors or after them, or the record is freed, with a pair of spare stacks or without.
  Its own words write only the 64 bytes below the way back. `from_c_ends_a_thread` puts it in `from_c_gives_back`, and `finds_it`
  takes `EndsThread` from `hosted`'s contract for a linked program. It gives it wherever that code is loaded, and no lemma ties
  that place to the address of `_end_thread_here` that `from_c_ends_a_thread` uses. Nothing instantiates `thread_is_ended` or
  `from_c_ends_a_thread` yet, so no accepted example shows that their premises can all hold.
- **Its premises are about the routines that it calls**, each where it's called (`CallsDo`): `_c_pthread_setspecific`, twice, and
  `_call_drop_locals`, which call C on C's stack, `_borrowed_size`, and `UnmapPages`, up to three times. Each comes back to the word after its call, with SP and
  R12 as they were, and leaves `from_c`'s frame and the way back alone. `pthread_setspecific` answers 0. Where it doesn't, the code goes
  to `Overflow`, which isn't followed here. `_borrowed_size` finds the pair's size and `UnmapPages` keeps R13 and R14. All four are
  ours. The first two are proved from their own words, with only C's part as a premise (see the switch, below), and
  so are the other two (`frees`, below).
- **Premises about memory there**: the program is in memory and readable, off the stack that these words use. The key is made. The record's 48 bytes can be
  read, off that stack too, unless it is marked as pushed. `Knows` is what the caller of the lemma wants known of memory at each step.
  It may say nothing of that stack.
  `WritesApart` and the two places for SP are premises here as in `Within.antt` and for `from_c`.
- **Smaller premises**: SP is a multiple of 16 when C calls, as Apple's convention has it. C calls from no protected
  place (`Lands`), as for `_enter`. The thread may use the frame, and for
  `from_c` also the 8 bytes below it, or 72 bytes below it where `_end_thread_here` is proved (`from_c_ends_a_thread`). The frame isn't in the first 4096 bytes. SP may make the two moves of the frame, and for
  `from_c` the two by 4080 bytes as well.
- **No assumption about macOS or the processor is new.** What C must leave alone is inside the premises above.
- **The wrong variants of both**: `tests/wrong.py` has 10, all refused. 7 change a word of the frame or of `from_c`. The other 3 let what runs in
  between write the frame or change X22, and show only that these premises are used.
- **The wrong variants of `_end_thread_here`**: 7, all refused. 3 change the code, in `variants.py`: it leaves 1 in the key, its frame
  closes 8 bytes short, or it saves R15 over the way back. The other 4, in `tests/wrong.py`, weaken what is asked of the calls
  and of the key, and show only that these premises are used.
- **A new thread** (`BegunFromC.antt`): the second part of `pushed_spawn`, which C calls on the pthread's stack. `begin_gives_back`
  follows its 45 words. `second_part` and `same_words` say that they are what the runtime's specification has, and `has_begin` that
  a linked program has them, with the three addresses and the `BL` to `_run_thread` that the linker chose. `IsHanded` says what
  `_run_thread` gets: our stack in X4 with the way back on it, the limit, the entry, the argument and where the locals go.
- **Premises about `_run_thread`** (`HasRunThread`): it comes back to the word after the call, with SP and the frame as they were,
  and the thread may still use the frame. `run_keeps` gives SP and the frame for a stretch that runs with rights that leave the frame
  out and calls no C.
- **`_run_thread` has that from its own instructions** (`RunningThread.antt`). `hosted` proves that its code is `RunsThread`
  (`abi/ffi/hosted/specs/Entry.antt`), and `thread_is_run` follows that from its first word to its return: it saves the closure, asks
  C for the ends of C's stack, puts the record on our stack, runs the closure, gives the key 0 again and goes back. The record may
  have got a pair of spare stacks by then or not. Its own words write only the 128 bytes below the way back.
  `from_c_runs_a_thread` puts it in `begin_gives_back`, and `finds_it` takes `RunsThread` from `hosted`'s contract for a linked program.
- **Its premises are about what it calls**, each where it's called (`CallsDo`). Each comes back to the word after its call, with SP as
  it was, and leaves the frame and the way back alone.
  - `_c_pthread_self`, twice, `_c_pthread_get_stackaddr_np`, `_c_pthread_get_stacksize_np` and `_c_pthread_setspecific`, twice, call C on
    C's stack. They leave alone what `_run_thread` has written, and R12, up to the closure also RBX, R14 and R15. C's stack isn't
    longer than its end is high. `pthread_setspecific` answers 0. Where it doesn't, the code goes to `Overflow`, which isn't followed here.
  - The closure, by the word before its entry. It gets its argument, the locals, the limit and the record, whose words are all said
    (`HasRecord`). It may call C and change every register but SP. **It leaves no call open.** Where it leaves one, the code goes to
    `pthread_exit`, which isn't followed here.
  - `_borrowed_size` and `UnmapPages`, as for a thread's end. The record has 0 as its size, and `UnmapPages` is called with it all the same.
  - The five that call C are proved from their own words, with only C's part as a premise (see the switch, below), and so are
    `_borrowed_size` and `UnmapPages` (`frees`). **Nothing here proves the closure's part.**
- **Premises about memory there**: as for a thread's end. The thread may write the last 360 bytes of our stack: 136 for the routine's words and its
  calls, and 224 below them for the switch. Neither the program nor the
  key lies there or in the frame, and the two are apart. `Knows` may say nothing of either when the thread begins, and later nothing of
  the 8 bytes that a call writes.
- **Smaller premises there**: our stack and the frame are apart, the thread may write the last 8 bytes of our stack, and it may read
  the 8 bytes before the closure's entry. The first part, which runs in the thread that spawns, isn't covered. Nor is it proved that
  the locals' place, which `IsHanded` states as the routine computes it, is aligned.
- **Its wrong variants**: 8, all refused. 6 change a word. The other 2 let `_run_thread` write the frame, or our stack lie where the
  frame is, and show only that these premises are used.
- **The wrong variants of `_run_thread`**: 7, all refused. 3 change the code, in `variants.py`: its record has no mark, it goes back
  8 bytes short, or it saves the closure's entry over the way back. The other 4, in `tests/wrong.py`, weaken what is asked of the
  closure, of our stack and of C's, and show only that these premises are used.
- **The switch to C and back** (`SwitchedToC.antt`): the 30 words of `calling_pushed`, which each `_c_*` routine and `_call_drop_locals`
  have. `is_what_calling_writes` says that they are what the runtime's specification has, and `has_switch` that a linked program has
  them, with a `BL` to C's function or to the linker's stub for it. The routine saves twelve registers and V0 to V7 in the 224 bytes
  below X4, has X4 in X19 meanwhile, and hands the arguments over. `comes_from_c` is about any caller: RBX, RBP, RDX, RSI, RDI, R8, R9
  and R12 to R15 come back as they were, RAX has C's answer, and what is the caller's in memory is as it was.
- **Its premise is about C alone** (`CDoes`): called at that address, with SP where it was and the way back in X30, C comes back there
  with SP and X19 as they were. It leaves alone the 224 bytes, the way back to our code and what is the caller's. What it
  answers and does to the memory that `Knows` speaks of is a premise too. V0 to V7 come back as well, but `comes_from_c` doesn't say so.
- **Both routines of a thread have their calls of C from that** (`AskingC.antt`): `CEnds` and `CRuns` say of `pthread_self`,
  `pthread_get_stackaddr_np`, `pthread_get_stacksize_np`, `pthread_setspecific` and `drop_locals` what was said of our routines. For
  that, the stack that a thread's end and a new thread may use is 224 bytes longer than their own words need.
  So `thread_is_run` and `from_c_runs_a_thread` ask for 360 bytes of our stack (136 without the switch), and
  `from_c_ends_a_thread` for 520 bytes from 296 below the top. A build has more than that below a stack's limit: its
  words are built with at least 4112 bytes there (`is_built` in `JoinedThread.antt`).
  No whole program has been put through it.
- **The wrong variants of the switch**: 8, all refused. 5 change a word: C gets our second argument first, two pairs of registers are
  saved in one place, X17 has our stack, R14 and R15 come back from another place, or the way back stays on our stack. The other 3
  let C change X19, the first bytes saved or the way back, and show only that these premises are used.
- **A thread frees its memory with only `munmap` as a premise about code** (`frees`). `UnmapPages` is the 40 words that `Unmapping.antt` has
  too, there with the kernel's part from the model of a whole program. Here they run on any thread, and `munmap` is asked for the whole
  pages of 16 KiB in the region, or not called if the size is 0. `CFrees` says what it does to each of the three regions. `_borrowed_size` is
  `SaysBorrowedSize` (`abi/ffi/hosted/specs/Entry.antt`), which `hosted` proves of its code. `ending_rests_on_c` and `running_frees` (`AskingC.antt`) put this into both routines of a thread.
- **Premises about memory there** (`HasSpares`, `CFrees`): the settings still have the default size of a stack that a spare pair was made
  with, each of the pair is `borrowed_size` long, it has 1 MiB below it and lies below 2^47, and the end of ours says where C's starts. A
  record on a stack has 0 as its size. The settings and the pair may be read by the thread as it is once the key has 0 (`Keeps`). Its
  rights to its own stack wouldn't do: with those alone it may read neither. That `adapters` makes a pair so isn't proved here.
- **The wrong variants of these**: 6, all refused. 2 change the code, in `variants.py`: the size is taken from another register, or rounded
  to 8 KiB. 2 change what the size is said to be. The other 2 let `munmap` write the way back, or C's spare stack start without 1 MiB below it,
  and show only that these premises are used.
- **Not said**: with the encoder that doesn't push, what runs between the frame's two parts in the start and in a new thread. For
  these only the frame itself is proved, and no theorem finds its words in a linked program.

## `read`, `write` and `exit_group`

`Served.antt` proves a routine for each, of any program: it makes the one request that MIR's call asks for, with the same
bytes, and gives back its result. `Routed.antt` finds the words in a linked program, and `Serving.antt` gives them to the
theorem above.

- **What isn't covered**: every other system call, and C but for what `AskingWhole.antt` lists. A program
  with one of those is refused by the check, although the compiler builds it.
- The compiler doesn't write these routines. It makes these calls through the runtime in Rattle
  (`runtime/src/macos_arm64.rt`), with routines of its own.
- **`read` is two routines behind one test** (`asking_words` in `Routed.antt`, 190 words). With room it calls `read`. With none it
  calls `pread$NOCANCEL` with the count as the offset, both 0, and has a table of its own where the two errors for a file without a position
  are 0. See "A read with no room" below.
- The two calls after a failure are steps of the processor here (`darwin_chip` in `specs/Chip.antt`), since they ask the
  kernel for nothing and MIR allows no second request. Such a step is possible only outside the program's image.

## A start that refuses

If SIGPIPE can't be ignored, `RATTLE_STACK_BYTES` isn't a number, or macOS refuses the program its stack, the program
writes a line about it to file 2 and ends before `main`, out of stack. That differs from the original's model of how a
process starts (`Prepares` in `refinement/threads/src/Start.antt`), where a start that gives up sends nothing. The
message is kept. No theorem yet says what such a run has shown: `lemmas/Joining.antt`'s `from_start` says that it
ended as `overflowed` or hasn't ended, and nothing about its trace.

## The end theorem isn't empty

`mac_program_follows` takes assumptions of `dyld` and macOS. For each built program that has a linked file there is a
process, a macOS and a first state of which all of them hold at once (`lemmas/ProcessMac.antt`). The macOS there is a
kernel that is made up to meet them: it says nothing on whether the real macOS is like that. And no lemma builds hello:
that a program with `built` and `verified` exists is what the build's own checked run says.

## What the theorems leave open

- `macho_image` writes the file, and `cli` doesn't use it yet. Its README lists what ordinary programs still need.
- `linked_image` has a premise: if the program has a thread local, then none is aligned to more than 4 KiB
  (`HasSmallLocals`). The original's proofs count each thread's copy of them in Linux's pages of 4 KiB, and in a file with pages
  of 16 KiB there may be no room for the larger alignment. `write` accepts such a program, and then nothing here is about it.
- The first two programs are without variables, thread locals and arguments, and neither `main` reads the constant.
  `Starts.antt` is about any program with that start code and no thread locals.
- **That the strings lie one after another is assumed** (10 below), not checked. The start code could compare each pointer
  with the end of the string before it, and give up before `main` where they differ, as it does without room for a stack.
  Then it would be a refusal and no assumption, also for the restricted process of 10, where the assumption is false. What it takes is a loop inside the scan's loop, and MIR's first memory for
  a process that gives up, whose strings then lie anywhere: `IsLaunched` has their places and their bytes in one record.
- That the first program returns 42 isn't stated by itself. Of the second, the status is stated.
- A plan holds one table of 1 to 2048 imports, names below 1 KiB, a file below 4 GiB and no alignment past
  16 KiB. `Complete.antt` also wants no thread locals, and at most 1 GiB before the zeroed
  memory.
- An alignment above 16 KiB can't be promised, since `dyld` slides by whole pages. So `write` refuses a
  program that asks for one (`IsLinked`'s `is_aligned`). `parse` doesn't read a section's alignment, and `IsLoaded` promises none beyond a page.
- A written file is an executable, with no relocations left. The linker's own have no addend, only a place, a kind and
  a target. A pointer in a constant does have one.
- The signature's bytes are free in `IsWritten`, so nothing is proved about them. A wrong signature makes macOS refuse
  to start the program. It can't make it do something else.
- `arm64_loading`'s `linked_implements` takes `HasProgram`, which is about a process of x86's Linux. On macOS
  `linked_image` stands in its place, and `image_implements` does the rest.
- A program linked with C that has `_Thread_local` isn't covered: nothing here says what `dyld`'s call through a
  `__thread_vars` descriptor gives or keeps, and `parse` refuses such a file. `shim.c` has one (`current`), so a program
  linked with it isn't covered. A program that calls no C of its own can be linked without `shim.c` once `std` uses macOS's
  calls by name (M7.6). Rattle's own thread locals don't go through `dyld`.
- A program whose start fills tables isn't covered. A table comes from a static that holds a `dyn` pointer or a pointer
  to an instance of a generic function, as `static SHOWN: &(dyn Display + Sync) = &7u32;` or
  `static TWICE: fn(u64) -> u64 = double::<u64>;`. The start of such a program calls `_table_0` and so on.
- Not covered: a stack limit under 128 KiB (`ulimit -s`). `IsLoaded` promises 64 KiB and 208 bytes below SP at the
  start, and macOS gives the process a stack of the limit's size, which the arguments and the environment take from too.
  With a limit of 64 KiB, `main` of a C program had about 59 KiB below it, and writing further down ended it with
  SIGSEGV. A Rattle program that was tried ran at 32 KiB all the same, since what it called used less, but nothing says
  that it has to. A program that `macho_image` writes asks for 16 MiB in `LC_MAIN` (assumption 9), and `hello` ran under
  `ulimit -s 512` (27 December).

### A trial: calls by name from one routine

`specs/ByName.antt` gives a row for `close`, `openat` and `fstat`, and `lemmas/Named.antt` proves one routine for a row,
up to the call of the row's function. The runtime doesn't emit it. What it takes for granted is `Behaves`:

- **`close`, `__openat` and `fstat`** take their arguments in X0 to X3 and do what `bsd/syscalls.master` and the calls'
  own code in Apple's published kernel say. `__openat` is libSystem's name for the call itself: exported, listed in the
  SDK's `libsystem_kernel.tbd` and documented nowhere, as `__ulock_wait` and `write$NOCANCEL` are. `openat` takes the
  mode on the stack, where no routine may write. `runtime/darwin/tests/test_named.c` tries all three.
- **A success is below 2^31 for an `int` function and below 2^63 for a `long` one**, and -1 is the only other answer
  (`Answered` in `specs/ByName.antt`). That is assumed of macOS. The C types are `int`, `ssize_t` and `off_t`, which are
  signed, and the manual's RETURN VALUES say a success is a count, a descriptor, an offset or 0, and a failure -1.
  `lseek` is the row where this may be false: on a device that can't seek, the manual calls the offset undefined, so
  another negative number isn't ruled out there. `sysconf` answers -1 without setting `errno` for what has no limit; the
  table lets a program ask only for the number of processors. A function that never fails (`getuid`) answers below 2^32.
  The upper half of X0 after an `int` is the function's to choose (AAPCS64): no row says anything of it.
- A failure is -1 in W0, and `__error` points to macOS's number for it. No row renumbers it, so what reads Linux's
  numbers of errors would have to change.
- That the other registers and memory come back as the calling convention and the row say (`RowReturns`).

`specs/Reporting.antt` says what covering `core`'s panics with a message takes for granted: a call of
`write$NOCANCEL` with descriptor 2, which the runtime's `report` makes, is MIR's event `report`, and the trace has `EIO`
for a failed report whatever macOS answered, so that it doesn't tell which error it was (a count stays that count). The
theorem about calls by name uses it. `Quiet.antt`, for the hosted theorem, still refuses such a program.

### The routines that call libSystem

The six routines of the opt-in compiler for pages and threads are proved for each call, and `program_follows` uses them
for a program that has them. What that takes for granted:

- **`__ulock_wait2` and `__ulock_wake`** do as `UlockWait.antt` and `UlockWake.antt` in `logic/darwin` say. They
  aren't public: that text is from XNU's published source, and a later macOS may change them. The public calls that do
  the same need macOS 14.4, and macOS 13 is supported.
- **`_kernelrpc_mach_vm_map_trap` and `task_self_trap`** do as `MachVmMap.antt` there says. `map_pages` uses the first
  for its mask: a mapping of 2 MiB or more starts at a multiple of 2 MiB, which `mmap` can't be asked for (the words of
  `order` assume this too, and count an answer that the mask forbids as a refusal: `asked` in `Calls`). The two calls are a
  lower level than `mach_vm_map`. Apple's header declares them with no version, and they are in the published XNU of macOS 11
  to 15 and 26. The trial has passed on macOS 26.7.1 and 26.7.2. Without either name no program would start.
  - The rule asks more of the caller than that text does (`MayMap`): the 8 bytes for the start are mapped, readable,
    no other thread's to write, and hold 0.
  - The call has one step before its request and one after it. The last writes the start, with the rights that the
    thread had before. So those 8 bytes lie outside the new pages.
  - Both functions change nothing else of the program's memory. `task_self_trap` gives the same name each time.
  - The kernel's own copy of a refused call's bytes isn't described: after a refusal the routine doesn't read them.
- **C gives SP back, and a new thread's stack has room** (`keeps_stack` and `new_stack_has_room` in `HasThreads`), and
  each function needs at most a number of bytes below SP, 64 KiB or less (`has_numbers`). That SP has this room at each
  routine is no longer taken for granted: threads keep it (`Promise.antt`), and the theorem about
  threads that do is carried over to the plain process (`Lifting.antt`).
- **How large the new thread's stack in libSystem is isn't said.** `does_kept_spawn` says that the thread's region for MIR's stack
  is as large as the thread model asks for the number that the program gave, and that a page below it is closed. Of
  libSystem's own stack for that thread it takes only `new_stack_has_room`: that the few calls which the routine makes there have
  room. C that a thread calls needs more, and no theorem here covers such a program.
- **Where libSystem's stacks are** (`KeepsStacks`): `pthread_create` gives a new thread a stack where the program has
  nothing mapped, and `mmap` gives none of it away while the thread lives. This is asked of each step of the run that macOS
  makes. Of every step that the model allows it would be false, since the model's `mmap` may give any free pages
  (`may_give_the_stack`). That SP stays there is proved (`Apart.antt`). For the first thread it covers at most 64 KiB below
  SP, where `main`'s stack ends. No theorem about a program takes it: it is what makes "C changes none of the program's memory"
  fair to assume. `tests/rattle-mac/spawns/stacks.c` compares SP with what is mapped while a program runs, which is a
  measurement and no proof.
- **A new thread sees what was stored before it was started.** That happens in libSystem and the kernel, so it is assumed
  (assumption 22). POSIX says it outright: `pthread_create` is on the list of functions that synchronize memory (XBD 4.12). Two
  barriers here are ours: a `DMB ISH` right before the call of `pthread_create`, which the theorem about threads uses for what
  the caller does after the call, and another as the new thread's first word, which it no longer needs. Both are in the
  routine's words (`lemmas/ThreadBarriers.antt`). The
  routine is that of the encoder that the proofs are about (`WRITES_A64` is false in `../over`'s assembler). A program that
  C calls, or that calls C, starts its threads by the words of `pushed_spawn`: they have the barrier before
  `pthread_create`, with attributes for the size of C's stack. No theorem about what they do covers them, only
  `BegunFromC.antt` on the new thread's way in. A program of the encoder that writes
  A64 starts its threads by `../../runtime/darwin/threads.c`, without a theorem. In `order`, `pthread_create_starts` is
  assumption 22 below.
  The three words that the spawning thread leaves are stored by `STLR`. With the barrier, `STR` would do as well, but the
  original's thread model asks for each as an atomic write, and on ARM64 the proof takes only an ordered access for that (`Orders`).
- **These premises don't contradict each other**: `ThreadExample.antt` has one kernel that is as `IsDarwin` and `HasThreads`
  say, with a thread that starts another, maps pages in both ways, waits and wakes. That macOS is like it stays an assumption.
- **The import's address is in the image** (`slot_is_fixed`), as bytes that never change. The original's image doesn't
  have those bytes yet.
- **`munmap` of 0 bytes fails and changes nothing.** `unmap_pages` asks for that when no page of 16 KiB lies whole in
  what the program gave. Apple's manual lists it under `EINVAL`, and `logic/darwin/tests/run.py` tries it.
- **A page that is unmapped by one thread and mapped by another** is passed between them in the kernel's order. That
  is assumed, and so is that the call's own work lies between the two barriers for every other thread. When `munmap`
  fails at once there is no order of the kernel's to rely on, so `unmap_pages` has a `DMB ISH` before the call and
  one after it. The thread model's store buffers are x86's, so what the barrier gives on ARM64 isn't joined to it yet.

`unmap_pages` has no premise about the program's address or size. The thread model has what a system frees of a range as
a parameter (`freed` in `Host`). Linux's is the whole range. macOS's (`freed_on_darwin`) is the kernel's pages that lie
whole in it: nothing outside the range (`freed_is_inside`), and no such page is left out (`leaves_none`). The rest stays
mapped, and nothing is promised of what it holds.

## What is assumed

The processor's model, foreign C code and AnTT are trusted elsewhere. This folder adds one instruction to the
processor's model, `add_stack`: `ADD` of a constant where a register is SP, so `MOV` to and from it. It is decoded
last, so no other word changes its meaning, and `tests/run.py` compares it with a real processor.

The model has plain loads and stores where threads need atomic ones, and gives them the memory order of x86. So
nothing here is about memory that threads share on ARM64: for a program with threads, `program_follows` is a theorem about
this model only. The programs here have one thread. Of macOS this folder assumes the
following.

**The file** (`MachO.antt`)

1. A file that `parse` takes is read by the kernel and `dyld` as `parse` reads it. `tests/compare.py` compares
   it with Apple's tools on a few programs.
   That takes in the list of pointers in both formats that `dyld` knows: the chained one, which `macho_image` and `ld` write, and
   the older `LC_DYLD_INFO_ONLY`, which [`macho`'s `write`](../../macho/README.md) writes. `Opcodes.antt` has the meaning of each opcode from
   Apple's published source of `dyld-1378`, and refuses every opcode that `write` doesn't use. If Apple drops the older format, `write` has to change.
2. The commands that `parse` skips (symbols, exports, function starts, versions, the signature) change neither
   memory nor the entry point.
3. Nothing of the program runs before its entry point. `parse` refuses initializers, thread locals and
   interposing sections.
4. **The signature is trusted.** Nothing here says what its bytes have to be. An unsigned file, or one with a
   wrong signature, doesn't start, and then nothing is claimed.

**The process at the entry point** (`Dyld.antt`)

5. All segments move by one slide, a multiple of 16 KiB. They stay below 2^47 less a page.
6. Each segment has its bytes of the file, then zeros. `dyld` then writes each listed pointer once: the address
   of a libSystem function, or an address in the image. It changes nothing else in the segments.
7. The rights are those the file asks for, and a segment with `SG_READ_ONLY` is read-only once `dyld` is done.
8. libSystem's functions lie outside the image, at multiples of 4. Nobody interposes them.
9. The main thread's stack is apart from the image, may be written, and is as large as the file asks. SP is in
   it, at a multiple of 16, and has at least that size less 2 MiB below it: the arguments and the environment are
   above SP, and `execve` takes at most 1 MiB of them. `write` asks for 16 MiB. `tests/run.py` fills the environment
   and writes to every word of the 8 MiB that `main` may use.
10. The entry point gets `argc`, `argv` and `envp` in X0 to X2. Both lists end in a null pointer, `envp` starts
    where `argv` ends, and the strings end in a zero. **The strings lie one right after another**: the arguments in their
    order, then the environment, all of it above the lists and in the stack. **At least a word lies between SP and `argv`**:
    the kernel puts `argc` there. Apple's documents promise neither. Both were read in `exec_copyout_strings`, in
    `bsd/kern/kern_exec.c` of XNU 12377.121.6, the newest that Apple has published. The macOS 26.7.2 that the tests ran on
    has 12377.161.15. There a test found the first with six shapes of them, up to 2000 arguments and 500 variables. MIR has
    them as one array of bytes, as on Linux, so it has to be so.
    **It isn't so for a restricted process with a variable whose name begins with `DYLD_`.** `dyld` takes those out of `envp`
    and leaves their strings (`pruneEnvVars` in `dyld/DyldProcessConfig.cpp` of dyld 1378). A program signed with the hardened
    runtime is such a process, and a test on macOS 26.7.2 saw the gap. **No theorem here covers that start.**
    The control register of floats, FPCR, is 0, here and in a new thread, and libSystem leaves it so: rounding to
    nearest even, subnormals kept, and no default NaN. `../model` has no such register, and its floats assume this.
    `../model/tests/compare.py` reads it in a process and in a new thread.

**libSystem** (`System.antt`)

11. Eleven functions do what their row in `service_for` says: `_exit`, `mmap`, `munmap`, `read`, `pread$NOCANCEL`, `write`,
    `sched_yield`, `os_sync_wait_on_address`, `os_sync_wake_by_address_any` and `_all`, and `sigaction`. What each
    one's arguments ask for, and what it may give, is in [`logic/darwin`](../../../../logic/darwin/README.md), which
    numbers its own assumptions.
12. A call returns to X30, and keeps SP, X19 to X29 and the low halves of V8 to V15.
13. It may write below SP, in `errno`, and in libSystem's own memory. The kernel's interface can't say this, so
    it's a rule for programs: SP must have 64 KiB below it that the program doesn't use, in no stack of MIR's.
    At the entry point it has them (`has_stack`), and 64 KiB is taken to be enough.
14. A failed call gives -1. `sigaction` may fail too, so the code before `main` has to look at what it gives, and end the
    process if SIGPIPE isn't ignored. After a failed `read`, `pread$NOCANCEL` or `write` the thread's `errno` is the number of the failure, above
    0 and below 2^31. The model has it beside the registers, as a part of the thread's state.
    **The words for `read` and `write` in a program with threads assume more** (`../order/lemmas/Calls.antt`): the two give -1 with
    `errno` 1 to 4095, or a count no greater than asked and below 2^63. `Replying.antt` shows that these are the answers that
    Linux's rows for the two calls allow.
15. A word of zeros ends the process as a panic does, and `BRK #0` as an overflow does: the runtime's own overflow routine holds that word.
16. `os_sync_wait_on_address` needs macOS 14.4.
17. `__error` gives the place of the thread's `errno` and leaves it as it is. `OSAtomicAdd32` adds to a number in memory and
    gives the sum: with 0 it only reads. Both keep what 12 says, change none of the program's memory and are outside its
    image. `OSAtomicAdd32` is declared deprecated since macOS 10.12, but it is exported, and old programs need it. Only
    `add_symbol` and the import of that name would change with another function.
18. **Nothing else of the thread changes `errno` between the failure and the reading.** The routine makes no call in between.
    A signal handler may run there. Which there can be:
    - **At the start there is none**: `execve` resets each handler, and what is ignored stays so.
    - **The start code and the runtime install none.** `sigaction` in the model takes nothing but `SIG_IGN` for SIGPIPE.
      A panic and an overflow end the process by the signal's default action, and a guard page does too.
    - **A program that the theorems cover can't install one.** `keeps_to` refuses the system call `rt_sigaction`, and
      the C functions that the model lets a program call (`Computes`) only compute a number and write buffers. `std` has nothing for it
      either: `std::signal` reads signals from a descriptor.
    - **Foreign code can**, also with a function that is written in Rattle, by calling C's `signal` or `sigaction`. Then
      the handler has to put `errno` back, as POSIX asks of handlers. That is an assumption about foreign code.
    - `rattle-build` installs one in a Rust program that calls Rattle, to say what a SIGILL or SIGTRAP means. It puts
      `errno` back, which a test of it alone has shown and nothing proves.

19. A new thread's stack has room for the functions that `IsDarwin` describes (`new_stack_has_room`). This is asked of every
    kernel here, also for a program that starts no thread: it restricts the kernel's `Forks`, whatever the program does. So
    `may_call` has to hold on the threads' stacks too (`MacAssumed.threads_may_call`), not on the main stack alone.

**For programs with threads** (`HasThreads` in `Threads.antt`, a premise beside `IsDarwin`)

20. `pthread_create` with no attributes, `pthread_exit`, `mprotect`, `mmap`, `munmap`, `sched_yield`, `__ulock_wait2`, `__ulock_wake`
    and `_kernelrpc_mach_vm_map_trap` do what `Threads.antt` says, by their texts in [`logic/darwin`](../../../../logic/darwin/README.md).
    `pthread_self`, `pthread_detach` and `task_self_trap` are steps of the processor that ask the kernel for nothing (`Chip.antt`).
21. A new thread begins at the routine that it was given, with the argument in X0 and SP at a multiple of 16, whether it was
    created with or without attributes. The theorem about a
    program's threads in turns (`Sourced.antt`) takes of the run's calls that each asks for what the thread of its number begins
    with (`asked_for` in `FromRun`), and of each start a stack with room (`StartsAreReady`). A thread whose gate isn't opened by
    such a call never runs.
22. **What a thread did before a granted `pthread_create`, with or without attributes, is ordered before everything that the new
    thread does**, and before what
    the threads do that the new one starts, and so on. No thread started itself through others. Sources: POSIX.1-2017, XBD 4.12
    "Memory Synchronization", C11 7.26.5.1 of `thrd_create`, and 5.1.2.4, which makes happens-before transitive. Nothing is claimed of the caller's own
    accesses after the call, of a refused call, or of a thread's end: who waits for that learns of it from a word in memory, and
    only the barriers order that. For programs with races this says more than C11 does. It is still held of macOS, for every
    granted call however the thread came to it: the thread is handed over through locks in the kernel, and what
    a thread did before it releases a lock is ordered before what the one that acquires it does afterwards. libpthread itself
    relies on this: it writes the new thread's routine and argument with plain stores, and the new thread reads them with plain loads. Our own `DMB ISH`
    before the call is no part of the reason, since the edge is also used of runs that may have jumped past it. The rule is `pthread_create_starts` in [`Graph`](../order/specs/Graph.antt).

**For code that C calls** (`HasRun` in `CalledFromC.antt`, a premise of `enter_gives_back`)

23. C that the program's code calls in turn leaves two places alone: the 8 bytes at the SP that the code got from `_enter`, and
    the 272 bytes at the end of `_enter`'s block, with C's registers and what `_lend` wrote. `program_follows` doesn't use
    this: it says nothing of a program that C calls back.
24. **A count is at most the room that was given.** With threads, the stand-in's word of a call by name whose row counts a
    buffer never tells the thread of a success above that buffer's size, so a run in which macOS answers more isn't among
    those that the theorem speaks of. `Behaves` says no such bound (its `resumes` gives the C type of the answer alone):
    it is assumed, and its source is the call's row in macOS's table (`logic/macos/calls/src/Calls.antt`), where the
    buffer is marked `true`, which `allows_count` reads (`logic/linux/calls/src/Translation.antt`):

    | Call | Bound of a success | Row (line of `Calls.antt`) |
    |---|---|---|
    | `pread` | X2 | 134, `fills 2` |
    | `pwrite` | X2 | 135, `reads 2` |
    | `sendto` | X2 | 218, `reads 2` |
    | `proc_pidpath` | X2's low half; a larger answer is told as a failure | 251, `fills 2` |
    | `kevent` without changes | X4's low half, the events | 195 and 196, `Kind.output (Extent.items 4 32) true` |

    `read` and `write` are in 14. No other call by name that is followed bounds its answer by a buffer
    (`getattrlistbulk`'s row counts no buffer). Apart from these counts, a stand-in tells an answer outside the C type
    as 0 (`count_of`, `../order/lemmas/ByShape.antt`): 0 alone, below 2^31 or below 2^32, as the row's `Result` also has
    it. **One limit isn't the row's**: below 2^63 for a `long` (`lseek`, and a counted answer where 2^63 bytes or more
    were asked). The row's `Result.wide` allows any word (`limit_of` gives none). That macOS answers below 2^63 is the
    assumption under "A success is below 2^31 for an `int` function and below 2^63 for a `long` one" above, with its
    doubt about `lseek` on a device that can't seek.

28. **A call that fills two buffers writes only those two.** For `getsockname`, `getpeername`, `accept` and `getsockopt` it is assumed
    that macOS writes nothing of the program's but the 128 bytes of the address or the value, where its pointer isn't
    null, and the 4 of the size, and reads nothing of it but the size (at X1 and X2; for `getsockopt` at X3 and X4). The 128 is the row's `Extent.fixed 128` (lines 212 to 214 of `Calls.antt`, and `gets` for `getsockopt`), and
    the row accepts a call only where the size says 128. No source of Apple's says this.

    **The order of those accesses isn't assumed**, although the stand-in's words come in one: the size is loaded, the
    address stored, the size stored. A macOS that does them in another order reaches the same outcomes. Every byte stored is
    any byte, so after both stores each byte of the two buffers may hold anything, whichever came last, also where the
    two overlap, which the row allows. The loaded size decides nothing: the room is 128 on every accepted call. And another
    thread that touches either buffer during the call races with it in either order, since no barrier and no dependency
    stands between the three words, so no program that the theorem speaks of sees the middle.

29. **`poll` touches only its array.** It is assumed that macOS reads and writes nothing of the program's but the
    `8 × nfds` bytes at X0 (the row's `Extent.items 1 8`, line 190 of `Calls.antt`). The stand-in loads them all in one
    word and stores them all in the call's own, with any bytes, so which of them macOS writes (the given events) and in
    what order isn't assumed, as in 28. No source of Apple's says this.

    A `poll` of no entries isn't covered: the table's row lends no array of none, whatever the pointer is, so the
    row's test (`Calls.antt`) asks for at least one entry, and nothing is assumed or said of such a call. `std` calls
    `poll` with one entry alone (`becomes_writable` in `library/third_party/rust/std/src/net/socket.rt`).

30. **`openat`, `mkdirat`, `unlinkat`, `fchmodat`, `fchownat`, `chdir`, `fstatat`, `readlinkat`, `renameatx_np`, `renameat`,
    `linkat` and `symlinkat` read no byte of a path after its first zero.** For the last four, which have two paths, see the
    end of this item. It is
    assumed of each of the first eight that of the program's memory macOS reads
    nothing but the path at X1 (X0 for `chdir`), from its first byte up to and including the first zero, and writes nothing. Where Apple's
    published kernel does this: `bsd/vfs/vfs_lookup.c` (`namei` copies the path in with `copyinstr`), `osfmk/arm64/copyio.c`
    (`copyinstr`) and `osfmk/arm64/machine_routines_asm.s` (`_bcopyinstr` loads a byte, stores it in the kernel's buffer and
    stops after the zero). No order of the accesses is assumed. **A real kernel may read the path once or more, at any time
    before the call returns.** The call holds those bytes until it returns, so no thread of a safe program writes them
    meanwhile and every such read finds what the model's word loaded. (`fstatat`'s 144 bytes at X2 are what the row fills;
    that macOS writes no byte beyond them is what the row says, as of each buffer that a row fills. `readlinkat` fills the
    array at X2, of as many bytes as X3 says, in the same way. A `readlinkat` into no bytes at a pointer other than 1 isn't
    covered, so nothing is assumed of macOS there; no program makes one.) (A remark, which nothing rests on: macOS also copies no
    more than 1024 bytes, `MAXPATHLEN`, unless the process has asked for long paths.)

    **The model's kernel is given more than macOS looks at.** The stand-in reads the path up to its zero, or 4096 bytes where
    there is none within them (the row's bound), one word for each byte, and keeps the bytes unwritten from its first word to
    the call's own (`theorems/lemmas/Holding.antt`, `holds_still`). The call's answer then depends on no more than the model
    lets it, and the row allows every error below 4095, `ENAMETOOLONG` (63) among them; a scan stores nothing; and that the
    bytes after the 1024th aren't written by another thread during the call asks more of a program, never less (`std`
    borrows the path for the call).

    **A path that can't be read, or has no zero within 4096 bytes.** For each call whose row has a path, `Behaves`
    says of this what it says of every call: at which registers the thread is at the function, which service that is, and
    that a thread that is resumed has the registers that the row says (`RowReturns`). It says nothing of memory. The
    service that the model then gets is a transfer of nothing, and the model's kernel has no answer for it. No program
    that the theorem speaks of gets there: the row finds its transfer at every call that a source program can make, and
    the theorem shows that no thread is at a path where it doesn't. So of macOS only this much is assumed here, that a
    return from such a call is an ordinary return. Tried on 31 December on the M3 Pro (macOS 26.7.2) and the M1
    (26.7.1), with `openat`, `fstatat`, `readlinkat`, `mkdirat`, `unlinkat`, `fchmodat`, `fchownat` and `chdir`: a path
    in a page that may not be read and one that runs into such a page give -1 and `EFAULT`, one with no zero gives -1 and
    `ENAMETOOLONG`, and in all of them the program's memory is as it was.

    **Where the path is.** A path that runs to 2^47 or beyond is ruled out in two places: a path outside what the program
    owns by the call's own condition (the source of a safe program can't name one), and a path inside what is loaded or
    mapped by `IsLowPath`, which is proved from `loaded_low` and `room_low`. What macOS does with a pointer above 2^47
    (`EFAULT`) isn't modelled: the row doesn't cover it.

    **The calls with two paths.** Of `renameatx_np`, `renameat` and `linkat` it is assumed that of the program's memory macOS
    reads nothing but the two paths at X1 and X3, each from its first byte up to and including its first zero, and writes
    nothing. The same is assumed of `symlinkat` with its paths at X0 (what the link is to say) and X2. The two are only
    read, so they may overlap or be one buffer. What is said above of one path is meant of both: each is read in the model
    up to its zero, or 4096 bytes, and both are held until the call returns (`two_paths_word`,
    `../order/lemmas/ByShape.antt`). The stand-in reads the first path and then the second, one word for each byte, so 8195
    words. No order of the accesses is assumed, between the two paths either, and **a real kernel may read either path once
    or more, at any time before the call returns**: the call holds both until then. The trial on a Mac and the reading of
    Apple's source above are of one path; for these four they are these. Where Apple's published kernel does this:
    `bsd/vfs/vfs_syscalls.c` (`renameat_internal` and `linkat_internal` look both paths up by `namei`, as above;
    `symlinkat_internal` copies its first string with `copyinstr`, of at most 1024 bytes, and looks the second up), read on
    31 December and not run. Tried on 31 December on the M3 Pro (macOS 26.7.2) and the M1 (26.7.1): for each of the four,
    with the first or the second path in a page that may not be read, or running into one, the call gives -1 and `EFAULT`,
    and with no zero -1 and `ENAMETOOLONG`, and the program's memory is as it was.

31. **`renameatx_np`, `renameat`, `linkat`, `symlinkat` and `sysconf` have addresses of their own** in libSystem, apart from
    those of the other functions that the proofs ask about. It is a part of `GuardedAlone` (`specs/Spoken.antt`), as it is
    for the other names of `guarded_texts`. `tests/guarded_alone.py` asks a Mac's `dlsym` about all of them. It passed on
    macOS 15.8.3 (GitHub's `macos-15` runner, job `hardware` of run 53148061201, commit 555d1fc3c): 87 of 87 names found,
    and none of the 64 guarded names shares its address.

**For a program that links foreign objects** (only `lemmas/CEntry.antt` takes this)

25. `_NSGetEnviron` of libSystem gives the address of the word that holds the current environment's list, comes back as a C
    function does, and changes nothing that the program can see. The words of `_rattle_darwin_main` (`c_entry` in
    `../../runtime/specs/Darwin.antt`) call it after the constructors of the foreign objects and give what it holds to the
    start in X2.

`hands_start` stands at the chip's level only (steps of the processor, not of a process), and no end theorem speaks of a
program that starts through C's `main` yet.

**For `_spawn` of a program that C may call** (`lemmas/SpawnFails.antt`)

26. `pthread_attr_init`, `pthread_attr_setstacksize` and `pthread_attr_destroy` follow C's convention, write nothing of
    the program's but the 64 bytes of attributes that they're given, and answer 0 or an error number. What they make of
    the attributes is in `specs/Attributes.antt`.
27. **The stack that `pthread_create` gives a new thread** is of at least the size asked for, may be read and written by that
    thread, and is apart from all memory that the program has mapped or holds, the image and the runtime's words in it among
    that. The new thread starts with SP at its top (less
    what 21 says). This is of libSystem and the kernel. No theorem about `spawn_itself` takes it (`lemmas/NewThread.antt` does).

**Premises that no number covers** (`lemmas/NewThread.antt`, `spawns_a_thread_that_runs`; `lemmas/JoinedThread.antt`):

- **The new thread can read and write what the spawning thread could at the call** (`hands_over`): the threads of a process
  share one memory. The rights in these lemmas are a set for each thread, and nothing joins two of them. What would settle it
  is a model of the pages that all threads share, as the one that the theorem about threads uses (`Threads.antt`), under the
  lemmas about the routine's words.
- **The word before the closure's entry may be read** by the new thread (`may_look`): it is in the program's image, which
  every thread may read. The same model, with the image's pages in it, would settle it.
- **The moves of SP by the new thread's words are ones that the processor's model allows** (`may`, `may_move`), within the top
  224 bytes of its stack. An instance of `may_move` for the threads' stacks would settle it.
- **`_run_thread` comes back as a function does** (`run_thread_runs`). `spawns_a_thread_that_joins`
  (`lemmas/JoinedThread.antt`) has `thread_is_run` (`RunningThread.antt`) in this premise's place, with premises about what
  `_run_thread` calls and these:
  - **The new thread's memory is the spawning thread's at the call in the places that nobody writes** (`SharedAt`, beside
    `hands_over`): the image's bytes, the key's word and what the calls of `_run_thread` speak of (`Looked`), with the rights
    to read the first two. It is one saying about `pthread_create`: the whole of it is that the memory is the same outside
    what C may write and what other threads have written since to places they own, and the model has no turns of threads to
    say "since" with. That the bytes stand, that the key is made and that the calls know in the new thread's memory what they
    knew at the start (`knows_looks`) follow from the spawning thread's memory at the start (`StandsAtStart`) and from no
    write of ours.
  - **The new thread's stack holds neither the image nor the key's word** in the 224 bytes of the frame (`SharedAt`): the
    stack is libSystem's, and assumption 27 has it apart from what the program has mapped. The model states that only for
    the pages that `spawn` maps.
  - **What the new thread calls leaves a byte at each address**, and `pthread_create` gives such a memory. It is asked of
    the calls' own premises, over the way of `KeepingBytes.antt`; of the processor's own steps it is proved.
  - **The words of `spawn` are built with at least what the tables need below each stack's limit** (`is_built`,
    `reserved 4112 ≤ reserve`), as every build's are. So the 360 bytes of the new region that `_run_thread` takes lie above
    the closed page, however small a stack is asked for. The floor of `code_reserve` alone, 256 bytes, would not be enough:
    it rounds what it is given up to 240 bytes and 16 more.
  - **What the calls of `_run_thread` know** (`Knows`) is given for each place that the thread's own stack may end at, so
    that it can name the thread's record.

  **These premises hold together** (`lemmas/JoinedInstance.antt`, `holds_together`): the words of `SpawnInstance.antt` for
  C's library, and short words for what `_run_thread` calls, the closure among them, with `_run_thread` its own code. It is
  for every setting of the stack size, a byte and the default among them, and for a closure that leaves no spare stacks as
  for one that leaves a pair (`left`): then `_borrowed_size` and each `UnmapPages` of the pair are called and answer. That
  one image holds all these words at once isn't shown.

**What a premise about a call asks beyond a 64-bit processor.** `Returns` (`specs/System.antt`) asks that X19 to X29 come
back as the same numbers, and the model's register file holds any natural number, so a function that saves and restores
them gives that only for a caller that held less than 2^64. No instruction can tell the difference:
`lemmas/RealAnswers.antt` gives, for every answer that keeps the low 64 bits, one that `Returns` allows and that reads the same
in every register. It does matter to whoever would prove `Returns` of words that stand for such a function: those can't
meet it for every register file.

**What a premise about a call asks, and of which words.** A call of C's library is assumed to come back to X30's low 64
bits, with SP as it was, and with X19 to X29 as the processor reads them (their low 64 bits): a routine that saves and
restores a register gives back no more. It is assumed only where the return place isn't protected, since the model's `RET`
runs to no protected place. So the theorems ask that no return place of the routine's calls is protected (`returns_at`).
Of the linked images of programs it is proved that their own aligned words other than `BL` aren't
(`OwnWordsLand`), but no theorem links these words into an image, so that they have `returns_at` there isn't shown.
Of X21, X22, X28 and X29, which no word writes, `_spawn`'s theorem says that they come back modulo 2^64.

**The premises hold together** (`lemmas/SpawnInstance.antt`, `holds_together`). A few words in the image stand for each
call of C's library, and `_run_thread` is a `RET`; every premise is proved of those words on the processor's own steps, for
every register file and whatever places the image protects beside the return places. `pthread_attr_destroy`'s words save
X19, use it and take it back. It asks three things that are worth naming:

- **4232 ≤ X19 ≤ 2^42 − 8** at `spawn`'s entry. This is an address, where `spawn` keeps its words, and no size of a stack: what
  std asks for a thread's stack doesn't enter. The theorem asks 128 ≤ X19 and X19 + 16 < 2^47. The two other bounds are of
  the stand-ins: theirs have 8 bytes of their own at 4096, and their `mmap` answers 2^42.
- **`spawn`'s entry is below 2^47** (the theorem asks only that it is 8 or more). It is the address of the closure's code in
  the loaded program, and macOS on ARM64 has no user address as high as 2^47.
- **The processor allows SP to move** (`may_move`). The stand-ins' instance allows every move. The theorem asks for three, down
  224 bytes from the new thread's SP, there and back, which `_run_thread`'s way in makes: they are a part of the premise about
  `pthread_create` (`may` of `IsGivenThread`), which no numbered assumption says, and nothing of them is asked of the
  program's own code.

It doesn't show that an image with all these words exists: where each word lies and where each `BL`, `ADRP` and `ADD` leads stay
hypotheses. No two of them are about one address, and `is_call_to` and `points_in` give such a word for any target in reach;
that one memory holds them all at once is not shown. And the words aren't C's library:
they close no page and map nothing, so it shows that the premises don't contradict each other, not that macOS meets them.
Writing it found three premises that could not be met, one for each of X30, the other registers a call keeps, and the
SP with which `_run_thread` is entered; they ask less now.

**A read with no room** is a `pread$NOCANCEL` of 0 bytes at offset 0 here, since macOS's `read` of 0 bytes throws a datagram away that
waits in a socket, and Linux's leaves it. MIR's trace has it as the `read` that the program asked for (`reads_nothing` in
`service_for`), so for such a call this assumes that `pread$NOCANCEL` does what an empty `read` may do. It fails where a file has no
position, with `ESPIPE` for a pipe or a socket and `ENXIO` for a terminal, and Linux's `read` gives 0 there. So those two are told as 0
(`empty_number`), and every other failure is told as for any call: a bad file number still gives -9. That these are the two, and that
no datagram is lost, comes from a test on macOS 26.7.2, and Apple's manual doesn't promise it. The model says nothing of
datagrams, so no theorem tells the two functions apart. One answer differs: an empty read of a kqueue gives 0 here, where Darwin's
`read` gives `ENXIO`.

Not described: other thread functions than these, signals, what `errno` is after any other call, and any call that isn't
named above.

**Functions that are called by name** (`Behaves.antt`). No theorem assumes this yet. For each row of macOS's table
(`logic/macos/calls`) that a program calls: a thread at libSystem's function, with room below SP, whose registers the
row allows, asks for what the row says, and comes back with the result that the row says. It is assumed that libSystem
doesn't look at the upper half of the register of an argument that is 32 bits wide: MIR says nothing of it, the routine
passes it as it is, and Apple's arm64 convention leaves those bits unspecified. `logic/macos/calls/tests/rowtest.py`
tries it on a Mac, which shows the answers and `errno`s of one system only. Its `errno` after a success,
and the registers that macOS's convention lets a function change, may hold anything. A call that the row refuses isn't
covered: nothing is assumed of it. Nor of the vectored calls and the messages, whose list of
buffers a row's kinds don't describe. `read` and `write` are not among
them, since `IsDarwin` speaks of them. `lemmas/Behaving.antt` proves that one row at most allows a call of one
function, and `lemmas/Behaved.antt` that one kernel is as `IsDarwin` says and as this says of all the rows, so that the
two don't contradict each other. That kernel shows nothing about macOS.

**Whole calls by name.** `lemmas/NamedRows.antt` proves that MIR's call of a
row that `Behaves` covers does what MIR says of it, by the routine that calls by name, where there is room for the
row's function. `lemmas/NamedMoves.antt` and `NamedExit.antt` prove the same of `read`, `write` and `exit`, where
libSystem is as `IsDarwin` says. They and `report` take one assumption more, of `specs/Assumed.antt`: **`read`, `write`
and `report`'s `write$NOCANCEL` each answer with a `long`, a success below 2^63 or the word -1** (`read_answers`,
`write_answers` and `IsReporting`), and `report` that what libSystem is asked is MIR's `report`
(`specs/Reporting.antt`; the trace has `EIO` for a failed report whatever macOS answered). A program with threads, a
vectored call or a message isn't covered.

**Every assumption about macOS is about macOS's own kernel**, with its results and error numbers as it has them
(`MacAssumed`: a failed `read` of a pipe that doesn't block gives 35, EAGAIN). A program that calls by name gets that
number, as minus it, and its trace has it. The one thing that is told otherwise is a failed report, which Rattle's own
report routine gives MIR as `EIO`: the host of the theorem is `as_reported` of macOS's kernel (`Reporting.antt`), and
`lemmas/Reported.antt` proves that what is assumed of macOS holds of it too, as far as the theorem needs. An assumption
of this shape about the kernel as Linux numbers it (`as_told`) would be false of macOS (`lemmas/Clash.antt`).

`lemmas/NamedProgram.antt` proves the theorem about a whole program that makes these calls
(`named_program_follows_at_main`): the process does what the MIR says. It has the premises in a table at its head, and no
theorem about a built program meets all of them yet. `core`, which every program links whole, calls `report` in its
panics, which `lemmas/NamedReport.antt` proves for the 37 words of the runtime's routine. `tests/witness` is the program
that is to meet them all; `tests/witness/run.sh` builds it with no verdict and runs it.

`named_program_follows_at_main` takes what is assumed of macOS over its host's kernel, and no theorem gives such a host. The
assumptions are false of macOS for a host that tells failures with Linux's numbers, as `program_follows`'s does (EAGAIN
is 35 on macOS and 11 there). `IsReporting` also needs a host that tells every failed report as `EIO`. Until such a host
is defined, the theorem says nothing about a Mac for a program whose calls can fail.

## Checking

`../check.sh OUT` checks this crate last, after the crates that it rests on, and `prove.py` there names its theorems.

`tests/wrong.py OUT` makes wrong changes here and in `macho_image`, once `check.sh OUT` has passed. Each has to be
refused at its own step.
A change that can't even be read counts as a surprise, and each line ends with the checker's first error.
It also lets `grind` look for a contradiction in the premises, and in one case where there is one.
`tests/threads.py OUT` does the same for a change to `refinement/threads`: a process may now start with a stack, as on
macOS, while Linux's claims one (`IsStartWith`, `threads_are_correct_with`). `starts_inside` in `Kept.antt` shows it of the process
that `program_follows` is about.
It also has 18 changes to what `threads_never_race` says: that a step leaves the other threads' pictures as they are, that no two
threads race along a run, and that two atomics on a common byte are on the same bytes unless the source mixes sizes and both of them read.

The changes to `runtime/theory`, `runtime/specs` and `refinement/threads` are in files that x86 uses too. They were checked
for x86-64 on an M1 on 24 December 2026, with everything else that has changed since `main`: contracts, theorem and typing of all 77
crates that have a theorem and that a change reaches, `rattle` among them. The run used stored results, so it wasn't from nothing, and AnTT's
second checker hasn't read it. 39 of the crates were checked at `63fd5984a`, and the others at `f48b8d648`, after
a change to a proof of `runtime_theory` that doesn't reach the 39.

`tests/programs.py OUT` lets `write` make the files of the five programs from the objects that the theorems are about,
which the prover computes in about a quarter of an hour. It runs the files and asks `codesign` about the signature.
With names after OUT and FOLDER, it does so for these programs alone.

`saying` has been run so with the routines that read `errno`, on macOS 26.7.2, by itself and once. `codesign` had nothing to
say, and the program wrote the bytes 7, 14, 21 and ended with 42. Two copies, with one byte changed in the signature or in
the code, were killed. Each ran with a limit of 20 seconds and `ulimit -v 450000000`.
`tests/programs/failing.c` has been run once too, with the same limits. It calls the routine for `write` where the call
fails: a file that isn't open gives -9, and a full pipe -11, where macOS's own number is 35. That time it was built by
itself, from words that were then found in the file of `saying`, all but the three distances that the linker fills in.
`hearing` has been run so too, once, with the start code that looks at the arguments: it took 3 bytes from a pipe, left the
other 2 there and ended with 42. Its two changed copies were killed. `failing.c` was then linked with the file's own routines, and
all 14 of its cases went as expected: three failures of `read`, and eight reads with no room, among them one from a file
that isn't open (-9), one from a folder (-21) and one where a datagram waits, which is still there afterwards. `main`, `sum`,
`table` and `saying` haven't been made again since the start code began to look at the arguments.

`tests/opcodes.py FILE...` compares what `Opcodes.antt` reads from executables of `macho`'s `write` with what `dyld_info -fixups` prints. Then it gives one
of them lists of opcodes that have to be refused. With `--wrong` it changes the meaning of an opcode in the model, which has to show. It isn't
part of `check.sh`, since it needs files that `write` has linked.

`tests/compare.py` compares `parse` with `otool` and `dyld_info`. `tests/run.py` writes files as `Writing.antt`
says, and runs them. Five of them have the start code of `Words.antt` before a `main` written by hand, which looks at what
it was given, fills the registers that it needn't keep, uses its stack down to the limit, or follows two
pointers that the loop filled in. Eight more trials have the start code of `Opening.antt`, and three of its scan: a `main`
reads what the start code recorded, with one variable, with an empty argument and an empty variable, and with 2004
arguments beside 1000 variables of a kilobyte. All 22 went as expected on macOS 26.7.2, each with a limit of 20 seconds and
of 450,000,000 KiB of addresses.

## Origins

`MachO.antt`, `Dyld.antt` and `System.antt` are based on `refinement/darwin` of eugenebokhan/rattle at ddc716f99.
The structure of `IsDarwin` and `is_darwin` is that of upstream's `IsLinux`.
`Image.antt`, the layout in `macho_image`'s `Writing.antt` and the signature in `run.py` follow roscopeco/rattle at da0d20e22, and the program of
`Program.antt` is after that of its `arm64_witness`. `Word.antt` is after `runtime/theory/lemmas/Words.antt` of
upstream. `Filling.antt` is after the loop in its `Start.antt`. Each file says so.
