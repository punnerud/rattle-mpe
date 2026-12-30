# Rattle MPE for arm64 Linux: experimental, not verified

A trial build of [Rattle MPE](https://github.com/punnerud/rattle-mpe) for 64-bit ARM Linux. **Nothing about it is
verified**: no part of this build is proved, and it checks no contract and no proof of your program. Without proofs,
even safe code can corrupt memory. Don't rely on it for anything.

It is made for 64-bit arm64 processors, with a 64-bit system. It is tried on GitHub's arm64 machines (Neoverse N2), and
some of the tests in QEMU set to the processor of a Raspberry Pi 5 (Cortex-A76) and of a Pi 4 (Cortex-A72). **No
Raspberry Pi has run it**, and no test here shows that loads and stores keep their order on a processor without LSE. On the Neoverse N2, two threads that raced
millions of times saw no outcome that no order of their steps explains, with the LSE instructions and with the loops
for processors without them: a test, not a proof.

```sh
echo 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
rattle build hello.rt -o hello
./hello
```

`rattle build FILE [-o OUT]` compiles one file with the standard library to a static program. Several crates are
listed in a `.crates` file, a line each, dependencies first and the program last: `NAME ROOT DEPENDENCIES...`, where
ROOT is a root file or a crate's folder, relative to the list. Then `rattle build app.crates`. `--prove` isn't there
yet. To remove it: `install-linux-arm64 --uninstall`.
