# Rattle MPE for arm64 Linux: experimental, not verified

A trial build of [Rattle MPE](https://github.com/punnerud/rattle-mpe) for 64-bit ARM Linux. **Nothing about it is
verified**: no part of this build is proved, and it checks no contract and no proof of your program. Without proofs,
even safe code can corrupt memory. Don't rely on it for anything.

It needs an arm64 processor with LSE atomics (ARMv8.1): a Raspberry Pi 5 or newer, AWS Graviton2 or newer, or Ampere.
A Raspberry Pi 4 can't run it.

```sh
echo 'fn main() -> u8 { println!("Hello, world!"); 0 }' > hello.rt
rattle build hello.rt -o hello
./hello
```

`rattle build FILE [-o OUT]` compiles one file with the standard library to a static program. `--prove` isn't there
yet. To remove it: `install-linux-arm64 --uninstall`.
