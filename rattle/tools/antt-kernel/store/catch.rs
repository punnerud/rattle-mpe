// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
//! Written for the trial, not in the original: `catch_unwind` and `resume_unwind` over ../unwind/shim.c, since a
//! panic aborts in Rattle. No `drop` of a frame that is jumped over runs.

unsafe extern "C" {
    fn antt_guard(run: extern "C" fn(*mut u8), data: *mut u8) -> i32;
    fn antt_unwind(code: i32);
}

pub const NO: i32 = 1000;
pub const LIMIT: i32 = 2000;
pub const FULL: i32 = 3000;
pub const NO_ROOM: i32 = 3001;
/// where the original panics on bytes it does not like, and catches the panic
pub const BROKE: i32 = 3002;

#[cold]
#[allow(unsafe_code)]
pub fn unwind(code: i32) -> ! {
    // SAFETY: the shim jumps to the guard, or traps if there is none; nothing on the way is used again.
    unsafe { antt_unwind(code) };
    std::process::abort()
}

extern "C" fn run(data: *mut u8) {
    // SAFETY: `data` is the `&mut dyn FnMut()` that `within` lends for the length of the call.
    let work = unsafe { &mut *(data as *mut &mut dyn FnMut()) };
    work()
}

/// What `work` returned, or the code it was left with.
#[allow(unsafe_code)]
pub fn within<X>(work: impl FnOnce() -> X) -> Result<X, i32> {
    let (mut work, mut out) = (Some(work), None);
    let mut call = || out = Some((work.take().unwrap())());
    let mut erased: &mut dyn FnMut() = &mut call;
    // SAFETY: see `run`.
    let code = unsafe { antt_guard(run, &mut erased as *mut &mut dyn FnMut() as *mut u8) };
    if code != 0 { Err(code) } else { Ok(out.take().unwrap()) }
}
