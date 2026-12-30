# setup-rattle: Rattle MPE in GitHub Actions

Installs a released Rattle MPE on the runner, checks each download against a sum written in [releases.txt](releases.txt),
puts it in the PATH, and keeps what the release can reuse between runs.

```yaml
on: push
jobs:
  build:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@v4
      - uses: punnerud/rattle-mpe/rattle/tools/setup-rattle@main
        with: { prove: 'true' }
      - run: rattle-ci --prove app.crates app
      - run: ./app
```

`rattle-ci [--prove] INPUT OUTPUT` builds a `.rt` or `.crates` file, the same on the four systems. In a step on Windows,
give it `shell: bash`. The release's own commands are in the PATH too, but only what `rattle-ci` builds is kept.

| Input | Default | |
|---|---|---|
| `version` | `2026.12.30` (the newest) | a version of releases.txt |
| `prove` | `false` | `true` if the job runs `rattle-ci --prove` |
| `directory` | `.` | the project. All its crates have to be in this folder |
| `cache` | `true` | `false`: nothing is kept, every run is new. Use it for what you release |
| `cache-name` | the job's id | jobs with the same name share what is kept |

## The four systems

| Runner | Release | `--prove` | Kept between runs, besides the download |
|---|---|---|---|
| `ubuntu-24.04` | x86-64 Linux | yes | with `--prove`: the proof of each of your crates. Without: nothing |
| `macos-15` (ARM64) | Apple silicon | yes, slow | each crate's build; with `--prove`, the proofs |
| `ubuntu-24.04-arm` | ARM64 Linux, experimental | no | nothing |
| `windows-2025` | Windows, experimental | no, not with this action | nothing |

The ARM64 Linux release checks no contract and no proof. The Windows release can check them with `rattle --prove`
through WSL (it needs WSL 2 with the Linux package in it), but this action doesn't set that up and refuses `prove` on
Windows. All four releases of 2026.12.30 are previews with known faults; read [their notes](https://github.com/punnerud/rattle-mpe/releases) first.

## What isn't reused yet

This action changes nothing in the compiler, so it has only what the released tools can do:

- **A changed crate is proved again, all of it**, and so is every crate that depends on it. There is no reuse of
  single functions or goals.
- **The verdict over the whole program and the link run every time.**
- **An unproved build on Linux or Windows keeps nothing.** Every crate of yours is compiled each time (the standard
  library comes compiled with the release).
- **On a Mac the first `--prove` proves the standard library**: over an hour on an M3 Pro, about 7 GB. GitHub's
  `macos-15` machine has 7 GB of memory, and we haven't shown that it gets through. x86-64 Linux doesn't have this:
  the package brings the library's proofs (about 500 MB to download, 3 GB unpacked).
- Nothing is shared between systems.
- The Mac's build scripts and library sources are fetched from the release's commit on every run.

## Why a kept result can't be wrong for your sources

The name of the cache (version, system, `cache-name`, a hash of your sources; else the newest of the same beginning)
only chooses which folder of old results to start from. It doesn't decide what is used:

1. `rattle-prove` computes a key for each crate from the compiler's sha256, the options of every step, the bytes of
   the crate's files, and the keys of the crates below it. It takes a kept result only if the key written beside it is
   that one. Otherwise it proves the crate again. The Mac's build store does the same for builds.
2. The verdict is made anew each time. The compiler writes into each kept proof the sum of every file that it read,
   and the verdict stops if one of them has changed.
3. The released tools have two gaps, and `rattle-ci` closes both: if one of your crates has `include_str!`, a
   `path = "..."` attribute or a linked folder, it drops all that was kept unless every file in the crates' folders is
   unchanged. Without that:
   - A crate given by a root file outside `src/` can read a file that isn't in `rattle-prove`'s key. The old proof is
     then taken, and the verdict refuses it ("is out of date") until it is deleted.
   - The Mac's build store doesn't look into a linked folder, so an unproved build there gives the old program.

So an old cache can only save time or be ignored. What this rests on: your crates and what they include are inside
their folders; and **the cache itself is trusted**. A kept result is a file that says "proved", not a proof that is
checked again. Whoever can write your repository's Actions cache can forge one. GitHub lets a pull request from a fork
read the default branch's cache, not write it. For a release, set `cache: false`.

The workflow [setup-rattle.yml](../../../.github/workflows/setup-rattle.yml) tries this on the four systems: a build,
then with its cache the same sources, a changed source, a changed included file and a broken contract.
