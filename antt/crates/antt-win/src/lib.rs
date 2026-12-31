// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0

//! The part of `libc` that reserves memory, commits it, gives it back and asks for limits, with the same names and
//! shapes, on Windows. A crate that uses it writes `use antt_win as libc;` under `cfg(windows)`. EXPERIMENTAL.
//!
//! Windows has no mapping that is writable at once and costs nothing until it is touched. A `MAP_NORESERVE` mapping is
//! therefore reserved alone, and a vectored exception handler commits it, 64 KiB at a time, where it is first touched.
//! Only the program's own reads and writes are served so: a system call that is handed an untouched page fails.
#![cfg(windows)]
#![allow(unsafe_code, non_camel_case_types, non_snake_case)]
#![deny(unsafe_op_in_unsafe_fn, clippy::undocumented_unsafe_blocks)]

pub use std::ffi::{c_int, c_void};
use std::fs::File;
use std::io;
use std::os::windows::fs::{FileExt as _, MetadataExt as _, OpenOptionsExt as _};
use std::os::windows::io::AsRawHandle as _;
use std::path::Path;
use std::sync::Once;
use std::sync::atomic::AtomicUsize;
use std::sync::atomic::Ordering::{AcqRel, Acquire, Release};

pub type size_t = usize;

pub const PROT_NONE: c_int = 0;
pub const PROT_READ: c_int = 1;
pub const PROT_WRITE: c_int = 2;
pub const MAP_PRIVATE: c_int = 0x02;
pub const MAP_ANON: c_int = 0x20;
pub const MAP_ANONYMOUS: c_int = MAP_ANON;
pub const MAP_NORESERVE: c_int = 0x4000;
pub const MAP_FAILED: *mut c_void = usize::MAX as *mut c_void;
pub const MADV_DONTNEED: c_int = 4;
pub const MADV_FREE: c_int = 8;
pub const RLIMIT_AS: c_int = 9;
pub const RLIMIT_DATA: c_int = 2;
pub const RLIM_INFINITY: u64 = u64::MAX;
pub const _SC_PAGESIZE: c_int = 30;
/// `ERROR_NOT_ENOUGH_MEMORY`: what `GetLastError`, and so `std::io::Error::last_os_error`, says.
pub const ENOMEM: c_int = 8;

#[repr(C)]
pub struct rlimit {
    pub rlim_cur: u64,
    pub rlim_max: u64,
}

const MEM_COMMIT: u32 = 0x1000;
const MEM_RESERVE: u32 = 0x2000;
const MEM_DECOMMIT: u32 = 0x4000;
const MEM_RELEASE: u32 = 0x8000;
const PAGE_NOACCESS: u32 = 0x01;
const PAGE_READWRITE: u32 = 0x04;
const ACCESS_VIOLATION: u32 = 0xC000_0005;
const CONTINUE_EXECUTION: i32 = -1;
const CONTINUE_SEARCH: i32 = 0;
/// What is committed at once where a lazy mapping is touched.
const STEP: usize = 1 << 16;

#[repr(C)]
struct ExceptionRecord {
    code: u32,
    flags: u32,
    record: *mut ExceptionRecord,
    address: *mut c_void,
    parameters: u32,
    information: [usize; 15],
}

#[repr(C)]
struct ExceptionPointers {
    record: *mut ExceptionRecord,
    context: *mut c_void,
}

#[repr(C)]
struct SystemInfo {
    architecture: u32,
    page_size: u32,
    lowest: *mut c_void,
    highest: *mut c_void,
    processor_mask: usize,
    processors: u32,
    processor_type: u32,
    granularity: u32,
    level: u16,
    revision: u16,
}

#[link(name = "kernel32")]
unsafe extern "system" {
    fn VirtualAlloc(at: *mut c_void, len: usize, how: u32, protect: u32) -> *mut c_void;
    fn VirtualFree(at: *mut c_void, len: usize, how: u32) -> i32;
    fn AddVectoredExceptionHandler(
        first: u32,
        handler: unsafe extern "system" fn(*mut ExceptionPointers) -> i32,
    ) -> *mut c_void;
    fn GetSystemInfo(info: *mut SystemInfo);
    fn GetStdHandle(which: u32) -> *mut c_void;
    fn WriteFile(
        file: *mut c_void,
        from: *const u8,
        len: u32,
        written: *mut u32,
        overlapped: *mut c_void,
    ) -> i32;
    fn GetCurrentProcess() -> *mut c_void;
    fn TerminateProcess(process: *mut c_void, status: u32) -> i32;
    fn CreateJobObjectW(attributes: *mut c_void, name: *const u16) -> *mut c_void;
    fn SetInformationJobObject(
        job: *mut c_void,
        class: c_int,
        from: *const c_void,
        len: u32,
    ) -> i32;
    fn AssignProcessToJobObject(job: *mut c_void, process: *mut c_void) -> i32;
    fn K32GetProcessMemoryInfo(process: *mut c_void, into: *mut MemoryCounters, len: u32) -> i32;
    fn GetFileInformationByHandleEx(
        file: *mut c_void,
        class: c_int,
        into: *mut c_void,
        len: u32,
    ) -> i32;
}

/// `PROCESS_MEMORY_COUNTERS_EX`
#[repr(C)]
struct MemoryCounters {
    len: u32,
    faults: u32,
    sizes: [usize; 8],
    private: usize,
}

/// The bytes that this process has committed: what it counts for against the system's commit limit, apart from the
/// files it maps.
pub fn committed() -> usize {
    let mut it = MemoryCounters {
        len: size_of::<MemoryCounters>() as u32,
        faults: 0,
        sizes: [0; 8],
        private: 0,
    };
    // SAFETY: the process's own handle, and a struct of the size that is said.
    let done = unsafe { K32GetProcessMemoryInfo(GetCurrentProcess(), &mut it, it.len) };
    assert!(done != 0, "the system did not say what is committed");
    it.private
}

/// `JOBOBJECT_EXTENDED_LIMIT_INFORMATION`
#[repr(C)]
#[derive(Default)]
struct JobLimits {
    process_time: i64,
    job_time: i64,
    flags: u32,
    least_working_set: usize,
    most_working_set: usize,
    active_processes: u32,
    affinity: usize,
    priority: u32,
    scheduling: u32,
    io: [u64; 6],
    process_memory: usize,
    job_memory: usize,
    most_process_memory_used: usize,
    most_job_memory_used: usize,
}

/// For the tests of what follows a refusal: from now on the system refuses this process, and each that it starts, to
/// commit more than `bytes`. It cannot be taken back.
///
/// # Errors
/// If the system will not make or join the job object that holds the limit.
pub fn limit_committed(bytes: usize) -> io::Result<()> {
    // SAFETY: the pseudo-handle of this process.
    unsafe { limit_process(GetCurrentProcess(), bytes) }
}

/// The same, of a child that already runs: it gets no more from now on.
///
/// # Errors
/// If the system will not make the job object, or the child cannot join it, as one that has ended cannot.
pub fn limit_committed_of_child(child: &std::process::Child, bytes: usize) -> io::Result<()> {
    use std::os::windows::io::AsRawHandle;
    // SAFETY: the handle of a child, which `std` holds open and with every right.
    unsafe { limit_process(child.as_raw_handle().cast(), bytes) }
}

/// # Safety
/// `process` is a handle of a process, with the right to set its quota and to end it.
unsafe fn limit_process(process: *mut c_void, bytes: usize) -> io::Result<()> {
    /// `JobObjectExtendedLimitInformation`
    const EXTENDED: c_int = 9;
    /// `JOB_OBJECT_LIMIT_PROCESS_MEMORY`
    const PROCESS_MEMORY: u32 = 0x100;
    let limits = JobLimits {
        flags: PROCESS_MEMORY,
        process_memory: bytes,
        ..JobLimits::default()
    };
    // SAFETY: a job with no name and the usual security.
    let job = unsafe { CreateJobObjectW(std::ptr::null_mut(), std::ptr::null()) };
    // SAFETY: a struct of the class's shape and size; the handle is kept open till the process ends.
    let done = !job.is_null()
        && unsafe {
            SetInformationJobObject(
                job,
                EXTENDED,
                (&raw const limits).cast(),
                size_of::<JobLimits>() as u32,
            ) != 0
                && AssignProcessToJobObject(job, process) != 0
        };
    if done {
        Ok(())
    } else {
        Err(io::Error::last_os_error())
    }
}

/// Committed for nothing when the handler is added, and given back where a commit is refused. A thread's stack is
/// committed as it grows, so with no room left the next call would end the process with a stack overflow, and not with
/// the status below.
static SPARE: AtomicUsize = AtomicUsize::new(0);
const SPARE_BYTES: usize = 1 << 20;

/// Ends the process where a page of a lazy mapping can't be committed: a fault there has no caller to answer. It
/// says why, and ends with a status that is no success. Nothing is allocated, and no handler or destructor runs.
fn end_for_want_of_memory() {
    const WHY: &[u8] =
        b"antt: Windows cannot commit more memory (the commit limit or a limit on the process \
is reached): stopped with no verdict\n";
    /// `STD_ERROR_HANDLE`
    const ERROR_OUTPUT: u32 = -12i32 as u32;
    let mut written = 0;
    let spare = SPARE.swap(0, AcqRel);
    if spare != 0 {
        // SAFETY: a mapping that only this function knows, taken out of `SPARE` just now.
        unsafe { VirtualFree(std::ptr::with_exposed_provenance_mut(spare), 0, MEM_RELEASE) };
    }
    // SAFETY: a static text of the length that is said, and then the process ends.
    unsafe {
        WriteFile(
            GetStdHandle(ERROR_OUTPUT),
            WHY.as_ptr(),
            WHY.len() as u32,
            &mut written,
            std::ptr::null_mut(),
        );
        TerminateProcess(GetCurrentProcess(), 3);
    }
}

/// The lazy mappings. A slot is taken by its length and shows itself by its start; 0 and 0 is a free one. The handler
/// reads them, so there is no lock and nothing is allocated.
struct Slot {
    start: AtomicUsize,
    len: AtomicUsize,
}

static LAZY: [Slot; 65536] = [const {
    Slot {
        start: AtomicUsize::new(0),
        len: AtomicUsize::new(0),
    }
}; 65536];

/// One more than the highest slot that was ever taken: nothing beyond it is walked.
static TAKEN: AtomicUsize = AtomicUsize::new(0);

fn taken() -> &'static [Slot] {
    &LAZY[..TAKEN.load(Acquire)]
}

/// The start and length of the lazy mapping that holds `address`.
fn lazy_around(address: usize) -> Option<(usize, usize)> {
    taken().iter().find_map(|slot| {
        let start = slot.start.load(Acquire);
        let len = slot.len.load(Acquire);
        (start != 0 && address.wrapping_sub(start) < len).then_some((start, len))
    })
}

unsafe extern "system" fn on_fault(pointers: *mut ExceptionPointers) -> i32 {
    // SAFETY: the system hands a handler a valid record.
    let record = unsafe { &*(*pointers).record };
    if record.code != ACCESS_VIOLATION || record.parameters < 2 {
        return CONTINUE_SEARCH;
    }
    let address = record.information[1];
    let Some((start, len)) = lazy_around(address) else {
        return CONTINUE_SEARCH;
    };
    let from = start + (address - start) / STEP * STEP;
    let bytes = STEP.min(start + len - from);
    // SAFETY: committing pages of a reservation changes no committed page's content, whoever else does so too.
    let done = unsafe { VirtualAlloc(from as *mut c_void, bytes, MEM_COMMIT, PAGE_READWRITE) };
    if done.is_null() {
        end_for_want_of_memory();
        CONTINUE_SEARCH
    } else {
        CONTINUE_EXECUTION
    }
}

fn remember(start: usize, len: usize) -> bool {
    static HANDLER: Once = Once::new();
    HANDLER.call_once(|| {
        // SAFETY: a fresh region, which aliases nothing. With none to be had the handler does without.
        let spare = unsafe {
            VirtualAlloc(
                std::ptr::null_mut(),
                SPARE_BYTES,
                MEM_RESERVE | MEM_COMMIT,
                PAGE_READWRITE,
            )
        };
        SPARE.store(spare.expose_provenance(), Release);
        // SAFETY: the handler lives as long as the program, and touches `LAZY` alone.
        let added = unsafe { AddVectoredExceptionHandler(1, on_fault) };
        assert!(!added.is_null(), "no exception handler could be added");
    });
    for (k, slot) in LAZY.iter().enumerate() {
        if slot.len.compare_exchange(0, len, AcqRel, Acquire).is_ok() {
            slot.start.store(start, Release);
            TAKEN.fetch_max(k + 1, AcqRel);
            return true;
        }
    }
    false
}

fn forget(start: usize) {
    if let Some(slot) = taken()
        .iter()
        .find(|slot| slot.start.load(Acquire) == start)
    {
        slot.start.store(0, Release);
        slot.len.store(0, Release);
    }
}

/// Anonymous private mappings only, as the callers make them.
///
/// # Safety
/// As `mmap(2)`'s.
pub unsafe fn mmap(
    hint: *mut c_void,
    len: usize,
    protect: c_int,
    flags: c_int,
    _fd: c_int,
    _offset: i64,
) -> *mut c_void {
    let lazy = protect != PROT_NONE && flags & MAP_NORESERVE != 0;
    let (how, access) = if protect == PROT_NONE || lazy {
        (MEM_RESERVE, PAGE_NOACCESS)
    } else {
        (MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE)
    };
    // SAFETY: a fresh region, which aliases nothing.
    let mut at = unsafe { VirtualAlloc(hint, len, how, access) };
    if at.is_null() && !hint.is_null() {
        // SAFETY: the same, wherever the system likes.
        at = unsafe { VirtualAlloc(std::ptr::null_mut(), len, how, access) };
    }
    if at.is_null() {
        return MAP_FAILED;
    }
    // With no slot left the whole mapping is committed at once, if the system has so much.
    if lazy && !remember(at.addr(), len) {
        // SAFETY: the region was reserved just now.
        if unsafe { VirtualAlloc(at, len, MEM_COMMIT, PAGE_READWRITE) }.is_null() {
            // SAFETY: nobody else knows of it.
            unsafe { VirtualFree(at, 0, MEM_RELEASE) };
            return MAP_FAILED;
        }
    }
    at
}

/// Makes pages of a mapping readable and writable, which is all that the callers ask for.
///
/// # Safety
/// As `mprotect(2)`'s.
pub unsafe fn mprotect(at: *mut c_void, len: usize, _protect: c_int) -> c_int {
    // SAFETY: the caller's pages.
    let done = unsafe { VirtualAlloc(at, len, MEM_COMMIT, PAGE_READWRITE) };
    if done.is_null() { -1 } else { 0 }
}

/// Unmaps a whole mapping, which is all that the callers do.
///
/// # Safety
/// As `munmap(2)`'s, and `at` is where a mapping begins.
pub unsafe fn munmap(at: *mut c_void, _len: usize) -> c_int {
    forget(at.addr());
    // SAFETY: the caller's mapping.
    if unsafe { VirtualFree(at, 0, MEM_RELEASE) } == 0 {
        -1
    } else {
        0
    }
}

/// `MADV_FREE` or `MADV_DONTNEED`, on a lazy mapping: the pages are given back, and read as zero when they are touched again.
///
/// # Safety
/// The caller holds the pages alone and may set them to zero.
pub unsafe fn madvise(at: *mut c_void, len: usize, how: c_int) -> c_int {
    if !matches!(how, MADV_FREE | MADV_DONTNEED) || lazy_around(at.addr()).is_none() {
        return -1;
    }
    // SAFETY: the caller's pages, inside one reservation.
    if unsafe { VirtualFree(at, len, MEM_DECOMMIT) } == 0 {
        -1
    } else {
        0
    }
}

/// Windows limits neither: both are infinite.
///
/// # Safety
/// `limit` may be written to.
pub unsafe fn getrlimit(_resource: c_int, limit: *mut rlimit) -> c_int {
    // SAFETY: the caller's.
    unsafe {
        limit.write(rlimit {
            rlim_cur: RLIM_INFINITY,
            rlim_max: RLIM_INFINITY,
        });
    }
    0
}

/// The page size, which is all that the callers ask for.
///
/// # Safety
/// None; `unsafe` as `libc`'s is.
pub unsafe fn sysconf(_name: c_int) -> i64 {
    // SAFETY: the struct holds plain numbers, for which zero is a value.
    let mut info: SystemInfo = unsafe { std::mem::zeroed() };
    // SAFETY: it writes to `info` alone.
    unsafe { GetSystemInfo(&mut info) };
    i64::from(info.page_size)
}

/// `std::os::unix::fs::FileExt::read_exact_at`, under its name. Unlike there, the file's position moves: a caller
/// that reads by places must not also read in order from the same open file.
pub trait ReadExactAt {
    /// Fills `to` from the byte `at` on.
    ///
    /// # Errors
    /// Those of reading, and `UnexpectedEof` if the file ends before `to` is full.
    fn read_exact_at(&self, to: &mut [u8], at: u64) -> io::Result<()>;
}

impl ReadExactAt for File {
    fn read_exact_at(&self, mut to: &mut [u8], mut at: u64) -> io::Result<()> {
        while !to.is_empty() {
            match self.seek_read(to, at) {
                Ok(0) => return Err(io::ErrorKind::UnexpectedEof.into()),
                Ok(n) => {
                    to = &mut to[n..];
                    at += n as u64;
                }
                Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
                Err(e) => return Err(e),
            }
        }
        Ok(())
    }
}

/// Opens a directory, which `File::open` does not do on Windows, so that it can be held and asked for its identity.
///
/// # Errors
/// Those of opening.
pub fn open_directory(path: &Path) -> io::Result<File> {
    /// `FILE_FLAG_BACKUP_SEMANTICS`, without which a directory is not opened.
    const BACKUP_SEMANTICS: u32 = 0x0200_0000;
    std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(BACKUP_SEMANTICS)
        .open(path)
}

/// What tells one file or directory from another: its volume, its 128-bit number there, and when it was made. The
/// last is for file systems whose numbers are taken again.
#[derive(PartialEq, Eq, Debug)]
pub struct Identity {
    volume: u64,
    number: [u8; 16],
    made: u64,
}

/// Where `st_dev` and `st_ino` serve elsewhere.
///
/// # Errors
/// If the file system can't say (then two files are never to be taken for one).
pub fn identity(file: &File) -> io::Result<Identity> {
    /// `FileIdInfo`
    const ID_INFORMATION: c_int = 18;
    #[repr(C)]
    struct IdInformation {
        volume: u64,
        number: [u8; 16],
    }
    let mut it = IdInformation {
        volume: 0,
        number: [0; 16],
    };
    // SAFETY: an open handle, and a struct of the class's shape and size for the answer.
    let done = unsafe {
        GetFileInformationByHandleEx(
            file.as_raw_handle(),
            ID_INFORMATION,
            (&raw mut it).cast(),
            size_of::<IdInformation>() as u32,
        )
    };
    if done == 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(Identity {
        volume: it.volume,
        number: it.number,
        made: file.metadata()?.creation_time(),
    })
}

/// `std::os::unix::fs::symlink`, for the tests. Windows has one kind of link to a file and another to a folder, so
/// what lies at `original` decides, and a link to nothing is a file's. A relative `original` is written with
/// backslashes, which the system needs in a link. Only an administrator, or developer mode, may make one.
///
/// # Errors
/// Those of making the link.
pub fn symlink<P: AsRef<Path>, Q: AsRef<Path>>(original: P, link: Q) -> io::Result<()> {
    let link = link.as_ref();
    let original = original
        .as_ref()
        .to_str()
        .ok_or_else(|| io::Error::from(io::ErrorKind::InvalidInput))?;
    let original = std::path::PathBuf::from(original.replace('/', "\\"));
    let there = link
        .parent()
        .map_or_else(|| original.clone(), |it| it.join(&original));
    if there.is_dir() {
        std::os::windows::fs::symlink_dir(&original, link)
    } else {
        std::os::windows::fs::symlink_file(&original, link)
    }
}

/// `mmap`, `munmap` and `madvise` under their C names, for code that declares them `extern "C"` itself (the proved
/// kernel's store). An address is a `usize` there.
///
/// What differs from Linux: a mapping that grew by mappings beside it is several to Windows, and `munmap` releases the
/// one that begins at the address; the rest stays until the process ends.
mod c_names {
    use std::ffi::{c_int, c_void};

    #[unsafe(export_name = "mmap")]
    unsafe extern "C" fn mmap(
        at: usize,
        len: usize,
        protect: c_int,
        flags: c_int,
        fd: c_int,
        offset: i64,
    ) -> usize {
        let hint = std::ptr::with_exposed_provenance_mut::<c_void>(at);
        // SAFETY: the caller's, as for `mmap(2)`.
        unsafe { super::mmap(hint, len, protect, flags, fd, offset) }.expose_provenance()
    }

    #[unsafe(export_name = "munmap")]
    unsafe extern "C" fn munmap(at: usize, len: usize) -> c_int {
        // SAFETY: the caller's.
        unsafe { super::munmap(std::ptr::with_exposed_provenance_mut(at), len) }
    }

    #[unsafe(export_name = "madvise")]
    unsafe extern "C" fn madvise(at: usize, len: usize, how: c_int) -> c_int {
        // SAFETY: the caller's.
        unsafe { super::madvise(std::ptr::with_exposed_provenance_mut(at), len, how) }
    }
}
