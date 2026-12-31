# `over`

Files that stand in for the compiler's at the same path, in the tree that `../prove.py` lays out. The default build compiles them too: `tools/arm64-port/M7-proved/enable.py`, run by `tools/release/build-native.sh`, copies them over the compiler's own, so what is proved of them is proved of what is compiled. Only the builds with the older encoder (`--quick-arm64`, `--compact`, `--m6-arm64`) leave them out. Some are the original's own, in place of files that our compiler has changed. `../README.md` lists those.

From [roscopeco/rattle](https://github.com/roscopeco/rattle), `rattle/compiler/backend/arm64/over`, commit
`da0d20e225849c26dda5ea91d905639adae91786`, Apache-2.0. [`../README.md`](../README.md) says what we changed and what is proved.

`compiler/backend/codegen` is from there too: `Theorem.antt`, `Program.antt` and `Copies.antt` say `HasCodeOf` where the original says what a
process of x86's Linux does. `HasCodeOf` has a condition that theirs didn't need: an image of at most `MAX_OFFSET`.

## The x86-64 executables, left out

This compiler's assembler can't write code for `x86_64-linux`, so no step of a Mac's compiler gives an x86-64 executable.
What only gave one is left out by `absent` and by files here, and the functions that called it say so in an error. **When one
compiler builds for Mac and Linux, all of this comes back:** `backend/build`'s `build` and `executable_from` with `optimize.rt`,
`rewrites.rt`, its specs, lemmas and proofs; `specializing`'s `linked_exec`, `verdict_exec` and `whole`; `cli/rattle`'s
`executable` and `write_built`, with the `ensures` that ties the written file to the verdict's crates; and the dependencies
that the `BUILD.bazel` files here leave out.
