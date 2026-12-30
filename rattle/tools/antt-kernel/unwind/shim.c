// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Written for the trial: the stand-in for catch_unwind, since a panic aborts in Rattle. `antt_guard` runs `run` and
// gives 0, or the code of an `antt_unwind` under it. No destructor of a frame in between runs.
//
// It leans on the insides of Rattle 2026.12.30 on arm64 macOS: around a call into C, the word at x20 says that a C
// frame is running; a jump over a C frame must clear it, or the outer call panics on return.
#include <setjmp.h>

static _Thread_local jmp_buf *top;

int antt_guard(void (*run)(void *), void *data) {
    jmp_buf here;
    jmp_buf *const outer = top;
    top = &here;
    int code = _setjmp(here);
    if (code == 0) run(data);
    top = outer;
    return code;
}

__attribute__((used)) static void jump(int code) {
    if (!top) __builtin_trap();
    _longjmp(*top, code);
}

__attribute__((naked)) void antt_unwind(int code) {
    __asm__("str xzr, [x20]\n\tb _jump");
}
