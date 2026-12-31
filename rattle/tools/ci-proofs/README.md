# The full check of the proofs, on many machines

`.github/workflows/ci-proofs.yml` does before a release what `check.sh OUT --slow` and `recheck.py OUT --wrong` do on a Mac,
and proves the compiler's own crates for x86-64. It splits the work over jobs on GitHub's x86-64 Linux machines.

**The `arm64` part has passed once on Linux** ([times](#times-and-memory)). `x86`, `recheck` and `hardware` haven't been run yet.

It is started by hand, from the Actions page or with

    gh workflow run ci-proofs.yml --ref BRANCH -f commit=SHA -f parts=all

The commit has to have this folder and be on that branch. Without one, it is the branch's head. **Before a release, add
`-f from_nothing=true`.** A run from nothing also starts by itself once a week, on main. Also before a release, run `prover_test`, the theorem of the
prover, which the usual run doesn't have (`parts=x86-all` does).

## What does the checking

- **A `rattle` for x86-64 Linux, built from the commit that is checked**, in this run or in an earlier one from the very same input. `build.sh` runs `bootstrap.sh`'s steps up
  to stage 2: a seed compiles stage 1 from the commit's sources, and stage 1 compiles stage 2. AnTT and its checker,
  `antt-core`, are built from the commit too, by Cargo.
- **The seed is a binary of ours**, from the release `stage2-x86_64-linux-2026-12-19`. Its sha256 is in the workflow. It checks no
  proof, but a seed that compiles wrongly on purpose could make a compiler that accepts too much. Without a seed AnTT
  would compile stage 1, which took 4 hours on a Mac, so it may not fit in a job's 6 hours.
- **A pass doesn't test the compiler that we ship for the Mac.** That one is built from the same sources, but for another
  processor and with another assembler. A fault that shows only in it can't be seen here.
- The proofs themselves are the same as on the Mac: every step has `--target x86_64-linux` there too. What the theorems are about, and
  what they don't show, is in [arm64/README.md](../../compiler/backend/arm64/README.md).

## The jobs

| Job | What it does | Starts from |
| --- | --- | --- |
| `plan` | Lists the steps, and runs `plan.sh`, but for the tools' tests, which are in `tool-tests`. Run `plan.sh PARTS` on a commit yourself before you start a run on it. Sees that the jobs together run `check.sh --slow`'s commands | |
| `tool-tests` | `test_ci_proofs.py`, the tests of these tools, beside the builds. The verdict needs it, and no later run takes a step from a run where it isn't green | `plan` |
| `build` | The compiler, AnTT, `antt-core` and the three sources that the build computes | the seed |
| `arm64-ground` | The logic in four layers, and the interfaces and contracts of all crates in `prove.py`. Then AnTT reads the crates of [macOS's table of functions](../../logic/macos/calls/README.md), which the compiler doesn't use yet. A theorem there says that what crates assume of each call is what is proved of the table | `build` |
| `arm64-theorems` 1 and 2 | A theorem for each crate in `THEOREMS` | `arm64-ground` |
| `arm64-wrong` 1 to 14 | The wrong encodings, wrong last theorems and other wrong variants, with their controls. `order/`'s own are among them, run by its own script. Its litmus tests need an ARM64 Mac, so only `check.sh` runs them | `arm64-ground` |
| `darwin-wrong` 1 to 7 | Part `darwin`: the wrong variants of `arm64_darwin`, by their own script, `darwin/tests/wrong.py`. A run on a work branch [takes a row from an earlier run](#the-rows-of-wrong-variants) where its key is the same | `arm64-ground` |
| `arm64-model` | `--slow`'s part: the proofs refuse the six errors in the model | `build` |
| `x86-ground` | As above, for the crates below `rattle`, `link` and `resolve`, with upstream's assembler | `build` |
| `x86-theorems` 1 to 4 | The theorems of the crates in `X86` | `x86-ground` |
| `x86-original` | The original's own checks that are no steps of a proof: `reference/check.sh`, `lemmas_test`, `trusted_test` and the AnTT libraries that no logic step reads | `build` |
| `antt-tests` | AnTT's own `cargo test`, on which everything here rests, but for the tests marked `#[ignore]` | |
| `x86-all` 1 to 12 | The theorems of the compiler's other crates, only if this part is named | `x86-ground` |
| `x86-tests` 1 to 8 | The theorems of the compiler's own tests, only if this part is named. **It hasn't been run yet** | `x86-ground` |
| `x86-library` 1 to 3 | [The theorems of the standard library for x86-64 Linux](#the-part-x86-library), only if this part is named. **It hasn't been run yet** | `x86-ground` |
| `o3-ground`, `o3-theorems`, `o3-wrong` 1 to 12, `o3-recheck` | What `performs/prove.py OUT --wrong` does, and `recheck.py --of performs`, only if the part `o3` is named | `build`, then `o3-ground` |
| `quick-ground`, `quick-theorems` 1 to 3, `quick-wrong` 1 to 8, `quick-recheck` | What `quick/prove.py OUT --wrong` does, and `recheck.py --of quick`, only if the part `quick` is named | `build`, then `quick-ground` |
| `verdicts-ground`, `verdicts-builds` | [The original's verdict over crates of the compiler](#the-part-verdicts) as checked for ARM64, first over `mac_objects` with the wrong variants, then over the two builds above it, only if the part `verdicts` is named | `build`, then `verdicts-ground` |
| `x86-long` 1 and 2 | The theorems of [the two crates of `shared` that take longest](#how-the-jobs-are-cut), after the logic and the contracts below them | `build` |
| `recheck` | `recheck.py --wrong`: both kernels read all terms again | `arm64-ground`, `arm64-theorems` |
| `hardware` | The model against a Mac's processor, and the memory that AnTT gets from macOS: its numbers for `mmap` and its own tests of them. It checks no proof, and Linux can't do it | |
| `verdict` | Fails unless every step has its result | all |

With `all`, at most 20 jobs run at once, as GitHub allows a free account, and one of them on macOS. Only one run goes at a time, and the weekly one beside it.

The jobs call `prove.py`'s own functions. So an edit to its crates, theorems or wrong variants comes along, and `plan`
fails if `prove.py` gets a step that no job runs.

`check.sh` also proves the library for both targets, with `targets.py --prove`. Here the part `library` does that for aarch64-macos. `plan` only sees that
`targets.tsv` names every crate with a theorem that depends on the target.

**The jobs `x86-original` and `antt-tests` haven't been run on Linux yet.** `own_checks.py` runs both, and `original.tsv` says what is left out.
`lemmas_test` sees that no spec names a module of `lemmas/`, which a reader of the specs may skip. It finds crates by their build files, so
`lemmas.py` gives it one tree for x86-64 and one for ARM64, and fails if it would pass over a crate.

## How the jobs are cut

GitHub runs 20 of a free account's jobs at once, and a job that waits for a machine starts in about the order in which it became ready. So a
round ends early if the longest chains start early and no job is much longer than the rest.

- **[times.json](times.json) has what each theorem and each wrong variant took in a run.** The jobs are cut by it, the longest first.
  `times.py FOLDER` takes a run's results into it: `gh run download RUN -p 'result-*' -D FOLDER`. Take an accepted run. A name that it lacks has
  a guess. It decides only the order and which job runs what, so a wrong or missing time can't keep anything from running. The times in it
  now are those of run 52133686750, with those of the wrong variants from run 52381535864.
  The file is in the key of every row of wrong variants, so after a new one no row is taken from an earlier run, once.
- **A function of `prove.py` that runs its wrong variants one after another gives each variant as a row of its own** (`LISTS` in
  `ci_proofs.py`), so that they can be in different jobs. So does `order/`'s script, which took 51 minutes as one row in run 52381535864: it
  takes the names of the variants to try. `wrong_steps` changes many functions at once, and is still whole.
- **The wrong variants are in as many jobs as keep each at about 30 minutes.** In that run the four kinds took 876 minutes, so more jobs
  only help while the kinds don't all run at once: `max-parallel` leaves machines for the jobs that wait for a ground. What the variants
  share is what their ground job proved: each copies it, and makes again only the crates from a changed one up.
- **An upload that fails is tried once more after a minute,** for the tools, what a job hands on and its result.
- **The two longest theorems of `shared`, `proof_terms` and `simplify`, have a job each, `x86-long`.** It doesn't wait for `x86-ground`,
  which took 44 minutes: it makes the logic and the contracts below its crate itself, which `x86-ground` also does, and notes only its
  theorem and typing. So a crate's theorem is still in one job.

## The part `o3`

`arm64/performs/prove.py` proves what the optimizer writes on ARM64. `o3` runs it: the contracts below, the theorems of its `GOALS`, and
every wrong variant in `WRONG`, spread over 10 jobs. `-f parts=o3` runs only that, and `-f parts='all o3'` adds it to the full check.
A commit without that script has no such part, and `plan` says so. If a commit has it and `o3` wasn't asked for, the verdict says that it
wasn't checked. **It hasn't been run yet.** The tests see that the jobs run the script's own commands, with a stand-in for the compiler.

A wrong variant that is accepted, or refused for another reason than its claim, is a fault by its own name, and the others in its job are
still tried. Some change only the order in which threads see something, and the theorems say nothing of that. The scripts list those, and ask that they are
accepted. The verdict names them. The whole text of each refusal that the scripts keep is in the job's result, in the folder `said`.

## The part `quick`

`arm64/quick/prove.py` proves the encoder of Quick on ARM64, and `quick` runs it as `o3` runs its script: the contracts of every crate below,
the theorems of the crates that have code and that a file of ours reaches, and every wrong variant in `WRONG`. `flat` has a job to itself. A
variant that breaks `flat`'s code goes through its whole theorem, so those are spread over the 8 jobs. `quick` has a
ground of its own, as its logic has one layer more. **It hasn't been run yet.** The tests compare the commands with the script's, with a
stand-in for the compiler, and not their order: a job proves theorems after all contracts, and the script crate by crate.

## The part `verdicts`

The theorems of the compiler's crates, as checked for ARM64, take premises about hidden fields of library types and about what
they import. [`arm64/verdict.py`](../../compiler/backend/arm64/verdict.py) meets them as the original does, with a verdict over the
compiler: its root is an empty program that depends on `mac_objects`, or on `mac_followed` (which brings `mac_quick`,
`mac_optimized` and `arm64_darwin`) and `chosen`. **The verdict's own statement is about that empty `main`.** It checks that every premise of
every crate theorem below the root is met, and states nothing of the compiler's functions; their theorems keep their premises.
The compiler's commands (`cli/rattle`) aren't a root: `specializing`'s modules that write a Linux executable are left out on
ARM64, so `backend/build` doesn't compile over this tree.

Two more jobs take the front end and the prover. `verdicts-front-ground` proves what the front end needs that `verdicts-ground`
didn't, and gives a verdict over it. `verdicts-prover` adds the prover, the driver, `cli` and `antt`, and gives a verdict over all of
that. It assumes the foreign contracts of `antt` (`--axiom antt`), as the original's `cli/rattle` does. These two are no verdict
over the compiler either. The crates that the build computes (`compiler_source`, `logic_hashes`) are read from `GENERATED`.

A job runs every step from nothing and takes no step from another run. `verdicts-builds` starts from what `verdicts-ground`
proved, so no theorem is made twice.

**What it takes**, on an M3 Pro with two threads, one step at a time, with a store that had part of the steps: 24 minutes for
`mac_objects` and about 37 for the two builds, of which the verdicts themselves are 15 s (2.9 GB) and under a minute (5.1 GB). The
wrong variants take under 3 minutes more. The largest theorem, `simplify`'s, took 7.5 GB. From nothing, by the single steps'
times in the store's log, each job's part is about 1.5 to 2 hours there. **The jobs haven't run on GitHub**, so their times there
aren't known; each may take 350 minutes.

## The parts of a round, and the part `shared`

We prove macOS only. A round is `all o3 quick shared library`, and `verdicts` can be added to it. The parts `x86`, `x86-all`, `x86-tests` and `x86-library` are a run of their own,
`x86 x86-all x86-tests x86-library`, which holds up no round. Its verdict says that it is no full check.

`shared` has the theorem of each crate that the Mac compiler is built from, that no script of ARM64 checks, and that has no change
of ours below it. `ci_proofs.py shared` lists them from the build files and prove.py's lists. Its jobs are `x86-long-*` and `x86-shared-*`, as they
run the original's files with the target x86_64-linux, like every step of the ARM64 parts. The crates that UNCHECKED.md names
are in no part.

`library` proves the theorems of the standard library for aarch64-macos: [below](#the-librarys-proofs-for-macos).

## The part `x86-all`

`all` proves the crates in `X86`, and `check.sh` those that ARM64 changes. The compiler has many more. `x86-all` has the x86-64 theorem
of each crate under `compiler/` that isn't in `X86`: 194 now. **It hasn't been run yet.** Start it with `-f parts=x86-all`. Its verdict
says `full: no`, since it is no full check.

- **The list comes from the build files**: every `theorem_test` outside folders of tests, and the crates below that are proved without one.
- The summary names what is left: the library, whose theorems aren't checked here and of which `core`, `alloc`
  and `std` have unproved modules, and the number of `theorem_test`s in folders of tests, now 96. Those are about test programs.
- One that is refused doesn't stop the others in its job.
- A step fails if a crate has an attribute, such as `unproved`, that it doesn't pass on.
- The split into 12 is a guess from the sizes of the files. `flat` and `simplify` have a job each. Upstream reserves 16 GB for
  `simplify` and 19 GB for `proof_terms`, and the machines have 16. So those may be ended.

**`typing` comes after each theorem**, in all parts. It checks the types of the theorem's MIR and how its statics and thread locals
start, and a library isn't proved without it. Upstream's `theorem_test` waits for it too. A run from before 469960107 didn't have it.

## The part `x86-library`

The original proves its standard library for x86-64 Linux, with a `theorem_test` for each crate (`bazel test //library/...`). `x86-library` does
that for the library as it is here, which isn't the original's file for file: `theorem` and `typing` of each crate that `targets.py --library`
lists, which adds `redundant`, ours. Start it with `-f parts=x86-library`. Its verdict says `full: no`.

- **Each crate gets the original's own words**, as `bazel/proofs.bzl` and `rattle-prove` give them: `--max-type-depth` from `needs_type_depth`,
  `--sliced`, and `--unproved-module` for each module that its `BUILD.bazel` lists as unproved.
- **Left out:** those modules, in `core`, `alloc` and `std`, which the original leaves unproved too. The verdict names them. The library's tests
  aren't proved, and no program's verdict is built.
- It starts from `x86-ground`, which has the logic and the interfaces and contracts of the crates that the compiler uses. A job makes those of
  the others (`arena`, `bump` and `redundant`) itself. So a fault of `x86-ground`, in a crate of the compiler, also keeps this part from running.
- Its steps are [taken from earlier runs](#what-is-reused) as those of the other parts are. Their names are `x86 library CRATE theorem`, as part
  `x86` also proves `heap`, without those words.
- The jobs are cut by [times.json](times.json), and by a guess from the files' sizes until a run is in it.
- **Memory and time.** `core`'s and `std`'s theorems are large, so each gets one thread (`THEOREM_THREADS` has neither). On an M3 Pro, with a
  compiler for the Mac built with -O3, those took 8.5 GB and 380 s, and 8.1 GB and 446 s, and no other step over 1.7 GB. All ten crates, one after
  another, took 20 minutes. On GitHub's machines neither is measured.

## Before a push

`python3 rattle/tools/ci-proofs/preflight.py` takes some seconds and needs no compiler. It is also the first step of `plan`. It only compares references:

- **results.** A script that measures writes a `*.measured.json` with `preflight.py note`: the commit, git's id of each file and folder that it read, the compiler's sha256 and the
  log's name. With the same ids in HEAD the result holds, and otherwise it is old. A text that uses a result links to that file,
- **lists.** The text of each wrong variant is in its file, and what has to refuse it exists. The lists of theorems name crates that are proved. The encoder's entry points are those
  that `enable.py` was written for. `targets.tsv` and `UNCHECKED.md` are right,
- **what the original checks.** [original.tsv](original.tsv) names every kind of test and proof in the original's build files, how many there are, and which part of ours runs them,
  or that nothing does and why. `original.py` counts them again. A test that is new, gone or of a kind that the list doesn't have is an error, until the list says what becomes of it.

It says nothing about whether a proof holds. No result has such a file yet.

The `verdict_test`s are proofs about whole programs. On ARM64 the same is a later goal, M7.8 in the project's README.

## What is reused

| Run | The tools | Proof steps |
| --- | --- | --- |
| `from_nothing`, and the weekly one | built again, and compared with the kept ones | all run |
| `put_together` | as below, and then the pinned checker takes the compiler's place | from runs from nothing, if the whole input is the same |
| `daily` | as below, and then the daily checker takes the compiler's place | as the last two rows, by the daily checker's bytes |
| Others of a commit on main | from an earlier run, if the input is the same | all run |
| Others, of a work branch | from an earlier run, if the input is the same | from an earlier run, if the whole input is the same |

Nothing here has run on GitHub yet, only in the tests below.

**The tools.** `build` makes a key of everything that they are made from: each file with its mode, the seed's sha256, and the version of the
runner's image. The build script and the flags are among those files, and so is the version of Rust. If one of our runs has kept tools with that key,
they are used, and the job says `build reused from run N, same input`. If only AnTT, or AnTT with the image, has the same input, that part is
reused and the compiler is built. A crate of the compiler isn't kept by itself: each file that a compiler writes has the hash of its sources in it,
so they all change with any of them.

`tools.py` has the list of files. The build runs in a folder with those and nothing else, so it can't read one that the key doesn't have.
AnTT's and the image's keys are parts of that list, and for those only the comparison would show a file that is missing.
A run from nothing fails if the same key gives other bytes. For that, `build.sh` sets `SOURCE_DATE_EPOCH`: a crate of `antt-core` in C had the time of the build in it.

**Proof steps.** A ground or theorem job notes the key of each accepted step, as `rattle-store` makes it, with the sums of what the step wrote.
The key covers the compiler, which has AnTT in it, the options, the logic, the interfaces and contracts, and the crate's own files. The next run looks at the newest finished
job with the same compiler and takes those with the same key whose files still have their sums, if they were run by the same `one_step.py`. A job that failed gives
nothing. A step is found by its crate and taken by its key, not by the job's name: a job that shares crates with others (`x86-shared` and `x86-long`
count as one kind) also reads the jobs of its kind that recent runs had, so a new cut of the jobs costs nothing. So

- **a branch that changes the compiler's own code gains nothing here**, because its compiler is another one,
- the wrong models, `recheck` and `hardware` always run ([one exception](#put-together-from-steps-proved-from-nothing) for `hardware`). The wrong variants are
  taken [row by row](#the-rows-of-wrong-variants),
- such a run says `ACCEPTED, N OF M STEPS REUSED from runs ...` and `full: no`, never that it was a full check. The verdict refuses reused
  steps in any other run.

### The rows of wrong variants

The jobs `arm64-wrong`, `darwin-wrong`, `o3-wrong` and `quick-wrong` were more than half of a run's machine hours. A row is one wrong
variant, or one of `prove.py`'s functions that try several. It is taken from an earlier run, under the same rules as a proof step (a finished
job of our own, the same compiler, no run from nothing), if its key is the same. The key (`rows.py`) has

- a version number, the runner image's name and version, the sums of `rattle`, `antt` and `antt-core`, and the `RATTLE_` and `ANTT_` variables,
- the code that runs and judges it: `refused.py`, `parts.py`, `layers.py`, `rows.py`, `rattle-store.py`, `one_step.py`, and of `ci_proofs.py`
  and the scripts each function and each name that a function reaches, without comments, `main` and the rows' own tables. Of `ci_proofs.py`
  what only cuts the jobs or fetches earlier results is left out too (`CUT`), so a new cut runs no row again. What judges a row,
  makes its copy and unpacks its ground stays in,
- the row: its edits, what is expected, and its kind,
- every tracked file of the repository, unchanged, except three kinds: those that `rows.py`'s `LEFT_OUT` names (docs, the tests of the whole
  project, the other tools, the scripts that no job of rows loads, `statements.tsv`, `definitions.tsv`, `times.json`), the files of crates
  that none of the row's commands names, not even as one below, and for a list other than `quick-wrong` the folder `arm64/quick/`. A crate
  is one that the scripts list, or any folder with a `src/lib.rt` or `src/main.rt`. The scripts, and the tables of `variants.py`, count by
  their code, as above. Nothing lists what a row reads, so a file outside every crate that nobody thought of is in the key.

A crate below a row's counts with all its files, its proofs too. A command reads the outputs of the crates below, which the ground job
makes from their sources. A sum of their statements alone would need a reader of those outputs that knows which bodies another module
may unfold (AnTT's `abbrev` and `unfoldable`), and there is none here.

What is out of the key is away while the row runs, so no result can rest on it. The jobs of wrong variants, and the ground jobs that they
start from, run in a copy of the repository without the files of `LEFT_OUT` (`ci_proofs.py run` makes it, beside the output folder; a
ground job, which stores no row, gets the scripts of `ci-proofs` too, and a job of rows loses `arm64/quick/` unless it is Quick's), and
during each command of a row the files of the other crates are moved aside. A command that needs one of them fails. Only the commands are
held to this: what the scripts themselves read of another crate, to choose a command's words, isn't checked.

The changed text is that text, the row and the code, so an equal key means the very same check. **Never stored:** a row that failed or shows
nothing, one that changes a file of a crate which none of its commands read, a row of a job that didn't run in a copy, and any row of a job
that left the tree changed. A missing or unreadable entry means that the row runs, and so does one that last ran more than 30 days ago.

**The check on this.** About 1 in 20 of the rows that could be taken, and at least one of each list, run all the same, chosen from the
run's number. If verdict, claim or place differ from what was stored, the job fails and names the row, and later runs don't take it. The
verdict says how many rows were taken, how old the oldest is and from which run, and a run with one is no full check.

**What stopped the others.** Each stored row has a short sum of each part of its key and of the files of each folder. The verdict says
for each list how many rows were taken and what stopped the rest, the most frequent first: the changed folders with the first files of
each, the files that every key has, the checker, the code, the row itself, or that there was no earlier result.

**The jobs' shares.** The ground job reads the earlier results, and gives each job its rows by what each took last time, a row that will
be taken counting as next to nothing. A job checks each key itself, so the shares decide only who does what. The verdict asks that each
row is in some job of its list.

### The library's proofs

`library` builds its own compiler and proves from nothing. Where an earlier run did that with the very same input, its whole result is
taken, and the log says from which run. The input is `tools.py`'s `library_inputs`: the compiler's sources, ARM64's too, but no proof of the
compiler, AnTT, the logic, the library, the program, the scripts, the seed and the image. `mac-library.sh` takes every other file out of the
two copies that it works in, the one that the compiler is built in and the one that `rattle-prove` reads, and reads nothing else of the
checkout, so a step can't rest on a file that isn't in the key.

**What the run says about it.** The summary counts the steps that were taken and those that ran, with the runs and commits that first proved the taken ones, and
whether those were from nothing. Its list has each taken step with its key, and for each other step the inputs that have changed since the earlier run. A taken step is
"accepted with the store". An entry from before origins or inputs were noted says so, and nothing is guessed for it.

**Where it is kept.** In the runs' artifacts, and not in GitHub's cache of 10 GB: the tools for 90 days, and what the jobs
hand on for 14. When it has expired, it is made again, and that costs only time.

**Who can write it.** Only a run of this workflow that was started by hand or by the clock, in this repository. No pull request starts one, and an artifact of
another workflow or of a fork is passed over. `plan` stops if the commit isn't on the branch that the run was started on. But whoever can push a branch here can also change what its run keeps, so a release needs `from_nothing`.

**Within a run** nothing has changed: a job stops if `RATTLE_STORE` or `COPY_LAYERS` is set, and starts only from archives that other jobs of
the same run handed on. For the tools and the ground, the archive is refused if it doesn't have the sha256 that its job gave. For
the theorems, which only `recheck` reads, the verdict compares the sums. Each result names the commit, the run, the compiler's sha256 and the
archives that it used, and the verdict refuses one that doesn't fit.

*Re-run failed jobs* keeps the results of the same run's other jobs. That is the same commit, so it is allowed.

The ground jobs run three steps at once, with two threads each. One at a time, `x86-ground` had used 98 minutes in run 51432363109 when it
was ended. **No run has been measured with three yet.**

One thing differs from `check.sh`. There a wrong variant's `theorem` step finds the cache of the right one, and here it
has none.

## Put together from steps proved from nothing

`put_together` gives the answer for a commit without running every step. Its verdict says `ACCEPTED, PUT TOGETHER FROM STEPS PROVED FROM
NOTHING`, with how many steps ran now and which runs the others are from. It never says that the check was from nothing.

**Which steps count.** One that a run with `from_nothing` ran. Such a run takes no step from another, so all that the step read was made there
too. Each entry in a job's result has the run and the commit that first ran the step, whether that run was from nothing, the sum of
`one_step.py`, and the sum of each file of the check that the step read. A step is taken if

- it counts, and its key is the same, comments too,
- it was run by the same `one_step.py`, which runs a step with a fixed list of environment variables and reads its exit code,
- each file that it wrote still has its sha256.

All else runs, and the verdict fails if a step was taken that doesn't count, or read a file that no step of the run made or took. What such a run itself runs
doesn't count for the next one. The lists of the logic's sums, `hashes-*`, are made by no step. The verdict works them out itself from the commit's sources, and compares. Only runs that were started on main are looked at, and the one that `pin.json` names: a branch's run is
made by the branch's own workflow. A Mac's store is never read.

**The test on a Mac.** `hardware` compares the ARM64 model with a Mac's processor. It rests on the model, the test, AnTT and the logic, and not on the
compiler. `hardware.py` makes a key of those, at this commit and at the one of `pin.json`. If they are the same, and the pin's run has a whole result, no Mac is
asked for: the verdict takes that result, and its first line names the run. If not, the test runs. The key doesn't have the Mac or its C compiler. A
run that isn't put together always runs the test.

**The pinned checker.** The key has the compiler's bytes, and those change with each edit of its sources. So the check is done by one fixed compiler, with AnTT and
`antt-core`, whose sums are in `pin.json`. The commit's own compiler is built in the same run, but it checks nothing. **So a pass says that the pinned compiler
accepts the new sources. Whether the new one accepts them is said by the next full run.** The sources that the build computes are the new ones.

The run that made the pin has to be green. One exception: jobs with wrong variants, `*-wrong`, and the second checks, `*recheck`, may be red, since nothing is taken from those and they always run again. `pin.json` then
names each of them in `red` with the reason, `pin.py guard` compares that with how the run ended, and the verdict prints it. No step is taken from a job that failed or didn't end.

The pin has to move, after a run with `from_nothing`,

- when AnTT, the logic, the bootstrap, or code of the compiler that a check's answer may rest on changes. `plan` finds this with `pin.py guard`, and stops. Not
  counted are the backend's crates that no proving step rests on, the files of `cli` that only build programs, and the Mac's runtime. A file that it doesn't know counts, and so does one that a counted link leads to,
- when the pinned checker can't read the new sources,
- before each release, where the release's own compiler does the checking.

To move it, set `run`, `commit` and the three sums in `pin.json` to those of that run, and leave out `seed_step`. That is for a run that didn't note how it ran its steps, as the first pin's.
We compared the two by reading: the same command, folder and exit code, but it gave the steps the runner's whole environment. The verdict says this while it is so.

**The scripts.** Each job lists the `.py` files of the repository that it opened, with their sums. The verdict compares them with the commit's, and names those below
`compiler/` that the jobs with wrong variants loaded. `recheck.py` runs in a process of its own, so it isn't in the list.

**What isn't in the key**, and why: `prove.py` and `ci_proofs.py`, as the command they give is in it, and the list of steps and the verdict are made anew; `--threads`; the limit on
memory and the runner's image, which can only make a step fail.

**Where it is kept.** As the other artifacts. A run on main that takes a step hands it on again, and keeps the checker for 90 days more. What the jobs hand on is
kept for 14 days, so after two weeks without such a run a new one from nothing is needed.

This hasn't run on GitHub yet, only in the tests below.

## A daily run

`-f daily=true` is for rounds that change the compiler. It is the ordinary mode with one difference: what checks is not the commit's own
compiler but the one that `pin.json` names under `daily`, with its AnTT and `antt-core`. A step's key has the checker's bytes, which in the
ordinary mode change with every edit of the compiler. Here they don't, so an edit of `cli` or `codegen` runs only the steps that read the
edited files. Steps are taken from any run of ours with the same checker, of any branch, as in the ordinary mode.

**What a pass says:** `ACCEPTED BY THE PINNED COMPILER (daily): ... accepts these sources`. The terms are checked by the same AnTT as in
any run. **It doesn't say that the commit's own compiler accepts anything.** A change in what the compiler asks of a proof, such as a
mended check, isn't seen until a run that checks with the new compiler: the weekly run from nothing, and the one before a release. The
verdict names each file that a check's answer may rest on and that differs from the checker's commit. It is never `full: yes`.

- The commit's own compiler is still built. No step but the part `library` uses it, and `library` builds and uses its own, as always.
- `plan` stops the run if AnTT, `x86-model`, the bootstrap, `bazel/`, `compiler/antt-facade` or a `.antt` file of the logic's libraries in
  `compiler_logic` and `stated_logic` has changed since the daily checker's commit. A compiler holds those libraries to the hashes that it was
  built with, so it would refuse them. The other libraries, such as `logic/darwin` and `logic/macos`, are inputs in the steps' keys.
  Two things below `bootstrap/` stop nothing, as neither is a part of the checker: `notices.sh`, and the small linker's proofs in
  `proof/`, which no daily step checks and which the verdict names if they differ.
- If the daily checker can't read the new sources, a step is refused. Then start an ordinary run.
- **The daily checker** comes from a run that checked with its own compiler (ordinary or from nothing, never daily or put together) with
  all four grounds green, and no other job red but those with wrong variants and second checks, each named in `red` as below. `guard` asks
  GitHub. To move it, set `run`, `commit` and the three sums of `daily` to those of that run. The checker is kept for 90 days, and each daily
  run keeps it again.
- **With -O3** (`"o3": true` in `daily`) it is the accepted run's compiler built once more by itself with `-O3`, as
  `bootstrap.sh`'s stage 4 is, which makes it several times as fast. No theorem covers that binary, and the verdict says so. The workflow
  `daily-checker.yml`, started by hand, builds it from `daily.commit` (`o3-checker.sh`), checks that the stage before `-O3` has the sum that
  `daily.rattle` had. Then it proves `arm64_darwin` and all below from nothing with the `-O3` checker and with that stage, which gets the
  same build id (`o3-twin.py`), and fails unless both wrote the same files, byte for byte. Only then does it keep the checker as
  `pin-<sum>`. Then set `daily.rattle` to the sum that it gives and add `"o3": true`; `commit`, `run`,
  `antt` and `antt_core` stay. Keys have the checker's bytes, so the first daily run after that runs every step. To go back, undo that edit.
- Wrong variants and the library are taken as in the ordinary mode. A row's key has the files that it can read and the checker's bytes, so here
  too an edit of the compiler runs the rows that can read the edited file.

## When it is a pass

Only `verdict` says so. It makes the list of steps again from the commit, and it fails if

- a step is missing, was refused, or comes from another job than it should,
- a job failed, was cancelled or was skipped, or left no result or an unfinished one,
- a result is of another commit, run or compiler,
- a step was taken from an earlier run, where this one may take none,
- a crate with modules left out is only called `accepted`, or one without is called accepted in part.

`prove.py` leaves modules out of some crates, and a module that the compiler isn't given is neither checked nor missed. So
`arm64-ground` lists them before it proves anything, and fails if the list isn't that of `arm64/left_out.tsv`. The steps of such a
crate say `accepted in part: N of M modules`, and the verdict names the crates in its first line and the modules below. For
x86-64 nothing may be left out.

**`macho`'s theorem says that its functions meet their contracts and never panic.** `cli` and `rattle` call it, and their theorems rest on that.
It doesn't say that the written file holds the program. `compiler/backend/macho/check.py --wrong` sees that wrong variants of four of its
modules are refused, and isn't run here. `plan` fails if a crate in `X86` has no theorem. One below them without a theorem has to be in
`UNPROVED`, and then the verdict's first line names it. There is none now.

### Green isn't the same as full

A run with no fault ends green, whatever ran. What it was is said apart from that, in three places: the first line of the summary, the
name of the job `answer` (`ACCEPTED, N of M steps reused, no full check from nothing (full: no)`), and the outputs `said` and `full` of the
job `verdict`. **`full: yes` means every part, no fault and no step of an earlier run, and a release asks for that and not for green:**

    gh run view RUN --json jobs -q '.jobs[].name' | grep '(full: yes)'

The summary also has a table with the time and the peak memory of every command.

## Times and memory

From [run 51417091617](https://github.com/punnerud/rattle-mpe/actions/runs/51417091617), only `arm64`, of 44d7773c3. It took 71 minutes, and
its verdict accepted all 168 steps.

| Job | Minutes | Peak of a step |
| --- | --- | --- |
| `build` | 32.4, of which AnTT 7.6 and the image with AnTT in it 15.8 | not measured |
| `arm64-ground` | 16.9 | 3.0 GB |
| `arm64-model` | 11.0 | 3.0 GB |
| `arm64-theorems` 1 to 4 | 20.6, 6.4, 3.5, 4.2 | 2.2 GB |
| `arm64-wrong` 1 to 4 | 5.3, 5.7, 6.0, 3.6 | 1.1 GB |

The slowest steps:

| Step | Seconds | CPU seconds | Peak |
| --- | --- | --- | --- |
| `x64_backend` theorem, one thread | 946 | 946 | 2.2 GB |
| `layout` theorem, one thread | 175 | 175 | 1.7 GB |
| `core` contracts | 131 | 393 | 3.0 GB |
| `std` contracts | 118 | 338 | 3.0 GB |
| `recipes` theorem | 79 | 240 | 1.5 GB |

`x64_backend`'s theorem was most of the last wait, so theorems for ARM64 now get 4 threads too. In the two jobs looked at, most of
2 minutes went to removing programs from the machine to make room. That is gone, since 101 GB were free afterwards and a job's
outputs are a few GB. How much is free without it isn't known until the next run prints it. Neither change is measured yet.

## What may go wrong

- **Memory.** The machines have 16 GB. A job runs one step at a time, with 4 threads. In the parts about x86-64, the theorem of a crate
  that upstream's `BUILD.bazel` calls `large`, or gives `proof_megabytes`, gets the number in `ci_proofs.py`'s
  `THEOREM_THREADS` (3 or 4 for those that take over 10 minutes), else one, since a large theorem takes more memory with each.
  (Upstream's 19000 MB for `proof_terms` is one reservation for all its steps; with one thread its theorem took 8.8 GB.)
  Each step prints its peak. A step that memory runs out for is run once more with one thread, from nothing, which the log
  says, and if that fails too the job fails with a message that names memory. The threads are in no step's key, since the
  sources and the kernel's check are the same with any: on `access` the outputs with 1 and 3 threads were the same bytes. `cli`'s theorem took at least 2.0 GB
  on a Mac with one thread, and its contracts 2.2 GB, sampled every ten seconds. What `rattle`'s theorem takes isn't measured yet.
- **A theorem isn't split.** `--only` proves some of a crate's functions, but no step joins such results into the
  crate's theorem.
- **No Mac is free.** Then `hardware` fails. Run the failed jobs again. A run that is put together needs a Mac only if the model or its test has changed.

## The library's proofs for macOS

`mac-library.sh` builds a compiler on Linux that writes ARM64 code for macOS, and proves the standard library with
`--target aarch64-macos`. The part `library` runs it, from nothing, and the verdict needs it: every crate that `targets.py --library` lists, which are
those that `check.sh` proves. The workflow `arm64-darwin` proves some of them on a Mac, those that its program uses. std is proved
with `std/linux-calls`, so **std's own macOS layer isn't read by it**. It passed once on its own, in
[run 51431138686](https://github.com/punnerud/rattle-mpe/actions/runs/51431138686): 65 minutes with the build, and a peak of 8.4 GB.


**A Mac can't go on from those proofs.** The idea was that `arm64-darwin.yml` would take them over as a cache. In that run the Mac's
compiler had the same sources, and every crate was found, but the next step ended with `another build of antt wrote it`. AnTT puts
the linker's id of its own program in what it writes, and refuses another's. So `arm64-darwin.yml` proves the library on the Mac again.

## A trial before a round

`rows_to_try.py RESULTS` lists the wrong variants of O3 and Quick that didn't count in the last run, or whose text, whose edited files
or whose lemma of refusal have changed since. `RESULTS` holds what that run left: `logs/*.log` of the jobs with wrong variants, and
`all/*/*.json`. With `--run OUT` it tries them, changed ones first, and stops under 5 GB of free disk; `--all` adds the rest.
The arm64 variants aren't in it. A trial may use a store: the check is the run on GitHub, which tries every row.

## What is tested

`python3 test_ci_proofs.py` needs no compiler, and takes many minutes. It runs each test in a process of its own, two at a time on
a Mac and as many as there are processors elsewhere; `TEST_JOBS` sets another number. A stand-in answers in the compiler's place, so it checks no
proof. It sees that

- `prove.py OUT --slow` and the jobs run the same commands, word for word. Only the control with a changed comment runs
  more often, once for each group,
- the verdict refuses a missing, a refused and an unfinished step, a job that failed, was skipped or was cancelled, and results
  of another commit, run or compiler,
- it refuses `accepted` for a crate with modules left out, and `arm64-ground` stops if the list differs from the recorded one,
- an archive with another sum is refused,
- a second ground job takes all steps of the first, and runs again one whose key or files have changed, and a compiler with another sum gets none,
- to put a check together, a step runs again when a source, a proof, a lemma or its comment, an interface, the contracts or a file beside them, the logic,
  an option, a `RATTLE_` or `ANTT_` variable or `one_step.py` changes, and when its entry has an unknown origin, is of a run that wasn't from nothing, or has a damaged file,
- a wrong source or proof is then refused, though the right one is there to take,
- the pin has to move for AnTT, the logic and the crates that a check rests on, and for a file that isn't known,
- the tools' key changes with a file, its mode, the target of a link and the runner's image, and not with a proof,
- tools from another workflow, a fork or a pull request are passed over, and so are damaged ones,
- a daily run stops for AnTT, the bootstrap and the logic that the compiler holds, refuses a checker from a run that didn't accept it, and says in its first line that the pinned compiler accepts,
- a job that gets a damaged archive from this run fetches it again, at most twice, and stops if it is still damaged,
- `statements.tsv` has a row for every theorem of `prove.py`,
- a row of wrong variants runs again when a source below it, the row, the judge, the compiler or the image changes, when it failed, and when its
  entry is old, missing or damaged, and is taken when something else changes,
- [UNCHECKED.md](../arm64-port/M7/UNCHECKED.md) names each crate of the compiler that has code, rests on a file of ours, and has no
  theorem in the lists of the three scripts on ARM64. A name that no longer belongs there is a fault too.

They can't see that a row is out of date. Its hashes are of the statement as AnTT has elaborated it and of the definitions that
it unfolds, so only the terms can tell, and `recheck` is the first job that compares them. If a change touches what a crate
promises, or a definition that its statement rests on, expect a row to change. Read the new statement, or the definition that
`recheck.py` names, before the hash goes into the list (`--write --moved`).
