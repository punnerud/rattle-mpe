# Rattle MPE on Linux

A **research preview** for x86-64 Ubuntu and Debian, and other x86-64 Linux by the script below. It is a port of
[Anthropic's Rattle](https://github.com/anthropics/rattle): a Rust-like language whose contracts are checked by the AnTT
prover before the program is built.

You need an x86-64 processor with **AVX2** (Intel from 2013, AMD from 2015; in a virtual machine, pass the host's
processor through), and about 3.2 GB of disk with the standard library's proof results, or 0.3 GB without them. On a
processor without AVX2 the commands say so and stop. There is no build for ARM Linux.

## Install

There are two packages:

- `rattle-mpe`: the compiler, the standard library, the prover's sources and the commands. It is all you need.
- `rattle-mpe-proofs`: the results of proving the standard library, about 3 GB unpacked. With it your first `--prove`
  takes about a minute; without it, that run proves the library on your machine first (about 45 minutes on 4
  processors, once, with 16 GB of memory and 7 GB of disk).

Take `rattle-mpe_VERSION_amd64.deb` and `rattle-mpe-proofs_VERSION_amd64.deb` from the
[releases](https://github.com/punnerud/rattle-mpe/releases), compare each sha256 with the one beside it, and install them
with apt:

```sh
sha256sum -c rattle-mpe_VERSION_amd64.deb.sha256 rattle-mpe-proofs_VERSION_amd64.deb.sha256
sudo apt install ./rattle-mpe_VERSION_amd64.deb ./rattle-mpe-proofs_VERSION_amd64.deb
```

For the small install, give apt the first file only. `rattle-mpe` recommends `rattle-mpe-proofs` of the same version,
and the proofs depend on it. (Debian's `r-cran-rattle` is something else.) The files are in `/usr/lib/rattle-mpe` and
the commands `rattle`, `rattle-linux` and `rattle-prove` in `/usr/bin`. The packages run no script of their own as root.

Without apt or without root, the script installs into `~/.local`. Read it before you run it, as with any script from the
net: `curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | less`.

```sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh -s -- --without-proofs     # the small install
```

It fetches one archive per package from the project's GitHub release over https, checks each against the sha256 written
in the script, and never uses sudo or edits your shell's start files. `sh -s -- --help` lists `--version`, `--prefix`,
`--without-proofs` and `--uninstall`. `--prove` also needs `bash`, `perl` and `awk`, which the script looks for.

## The compiler built at `-O3`, optional

`rattle-mpe-fast` is the same source as the package's compiler, compiled by itself at `-O3`. It writes the same output and
is faster. It is not covered by the original's proof of the compiler's own binary (nor is the package's compiler), and its
crates aren't verified. `rattle-mpe-fast-proofs` has the standard library's proof results as it made them; without them
the first `--prove` with it proves the library on your machine. With apt, give the two files to `apt install` as above;
with the script, add `--fast`. Then `RATTLE_FAST=1` makes `rattle`, `rattle-linux` and `rattle-prove` use it:

```sh
curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh -s -- --fast
RATTLE_FAST=1 rattle-linux app.crates --prove -o next
```

Proof results are kept under the compiler that made them, so switching back and forth proves nothing again once each has
its own.

## A first program

```sh
echo 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
rattle-linux hello.rt -o hello
./hello
```

This checks no contract and no proof. **Without `--prove`, nobody checks what the language asks you to prove**, and even
safe code can corrupt memory.

With `--prove`, a `main` that prints needs `#[unconfined]` on the line above it, since `println!` may do any IO:

```sh
printf '%s\n' '#[unconfined]' 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
rattle-linux hello.rt --prove -o hello
```

## A proved program

The package has an example with a contract: a library's function takes only numbers below 42, and the program calls it.

```sh
cp -r /usr/lib/rattle-mpe/rattle/tools/linux/example . && cd example     # by the script: ~/.local/share/rattle-mpe/VERSION/rattle/...
printf '%s\n' 'mylib mylib std' 'app app std mylib' > app.crates
rattle-linux app.crates --prove -o next
./next; echo $?                                                          # 42
sed -i 's/next(41)/next(42)/' app/src/main.rt
rattle-linux app.crates --prove -o next                                  # refused: the call breaks the contract
```

A `.crates` file has a line for each crate, dependencies first: name, root file or folder, and dependencies. The last is
the program. A crate's folder holds `src/`, and `proofs/`, `specs/` and `lemmas/` beside it. The language is described
in [the guide](https://github.com/punnerud/rattle-mpe/blob/main/rattle/docs/GUIDE.md).

## The standard library's proof results, in `rattle-mpe-proofs`

The package holds the results of proving the standard library, made by our release workflow with the same compiler,
sources and target, and **`--prove` trusts them by default: your machine does not check them again**. A result is taken only under the same key, a hash of the compiler, the step's options and the sources. If
any of these differs, the crate is proved on your machine instead, into `~/.cache/rattle-prove`.

To trust none of them and prove everything yourself:

```sh
rattle-linux app.crates --prove --without-shipped-proofs -o next     # about 45 minutes on 4 processors; give it 16 GB of memory
```

## Which compiler this is

`/usr/share/doc/rattle-mpe/BUILDINFO` names the commit, the compiler's sha256 and whether everything was built in one
run. The compiler is built from that commit by an older `rattle` of ours (the seed, also named there): it is stage 2 of
the self-hosting chain. **It was not built by the original's `bootstrap.sh` from nothing**, and it is not the final,
optimized stage of that chain. The compiler itself is not verified: it links AnTT and was built without checking proofs.

## What is proved, and what is not

For a program built with `--prove`, each crate and the library crates it uses meet their contracts, and their MIR (the
compiler's intermediate form) has no undefined behaviour; the original's backend theorem carries that to the executable
for programs without foreign code. You trust AnTT, the front end that turns source into MIR, the model of the x86
processor and of Linux's system calls, and the shipped results above.
[The threat model](https://github.com/punnerud/rattle-mpe/blob/main/rattle/docs/THREAT_MODEL.md) lists the trusted base
and known holes. A proved program can still stop by running out of stack or heap.

Parts of the library are **not proved**. A module named `*-unproved` is proved only as far as other code uses it: in
`core` (`any-outline`, `mem`, `object`, `slice-disjoint`), `alloc` (`alloc`, `object`, `vec`) and `std` (`error`,
`object`, `rc-object-counts`, `string`, `sync-arc-object-counts`).

**This project's own proof work is on ARM64 and macOS, not on x86-64.** The x86-64 side is the original's, as our
changes to the shared compiler and library leave it. What was run for this package:

- run again: the proofs of the standard library's crates (in the release's workflow), and the example above, which is
  proved, run and refused in clean containers;
- **not** run again for this package: the compiler's and the backend's own proofs, the original's bootstrap and its
  independent recheck of the backend's proofs, and the original's test suite.

`rattle-linux` builds programs of Rattle crates only. Calls to Rust or C need the steps of `rattle --help`.

## Remove

```sh
sudo apt remove rattle-mpe          # rattle-mpe-proofs goes with it
```

To remove only the proof results: `sudo apt remove rattle-mpe-proofs`.

or, after the script, `curl -fsSL https://punnerud.github.io/rattle-mpe/install.sh | sh -s -- --uninstall`. Your proof
cache stays in `~/.cache/rattle-prove`; delete the folder to free it.

## License

Apache-2.0. `LICENSE`, `NOTICE` and the notices of everything linked into the compiler are in
`/usr/share/doc/rattle-mpe/`.
