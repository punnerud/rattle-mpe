// SPDX-License-Identifier: Apache-2.0
// riscv64 Linux. Experimental, not verified.
//
// MIR names x86-64 Linux's system calls, and std reads and writes their structures. mir2ll.py gives each
// call riscv64's number (targets.py). This file has the instruction, and the calls that riscv64 doesn't
// have or has with other structures: they are made here to behave as x86-64's. A call that answers with
// an error answers with -errno, as the kernel does.

#include <stddef.h>
#include <stdint.h>

int64_t rattle_os_syscall(int64_t n, int64_t a0, int64_t a1, int64_t a2, int64_t a3, int64_t a4, int64_t a5) {
#if defined(__riscv)
    register int64_t r0 __asm__("a0") = a0;
    register int64_t r1 __asm__("a1") = a1;
    register int64_t r2 __asm__("a2") = a2;
    register int64_t r3 __asm__("a3") = a3;
    register int64_t r4 __asm__("a4") = a4;
    register int64_t r5 __asm__("a5") = a5;
    register int64_t r7 __asm__("a7") = n;
    __asm__ volatile("ecall" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
#else
#error "sys_linux_riscv64.c is for riscv64"
#endif
}

// The kernel's numbers that are used here, checked against its headers where they are there.
enum {
    N_eventfd2 = 19, N_epoll_create1 = 20, N_epoll_ctl = 21, N_epoll_pwait = 22, N_dup3 = 24, N_fcntl = 25,
    N_inotify_init1 = 26, N_mknodat = 33, N_mkdirat = 34, N_unlinkat = 35, N_symlinkat = 36, N_linkat = 37,
    N_faccessat = 48, N_fchmodat = 53, N_fchownat = 54, N_openat = 56, N_pipe2 = 59, N_ppoll = 73,
    N_readlinkat = 78, N_newfstatat = 79, N_fstat = 80, N_clock_gettime = 113, N_getpgid = 155,
    N_renameat2 = 276, N_epoll_pwait2 = 441,
};
#if defined(__linux__) && __has_include(<asm/unistd.h>)
#include <asm/unistd.h>
#define SAME(name) _Static_assert(__NR_##name == N_##name, #name)
SAME(eventfd2); SAME(epoll_create1); SAME(epoll_ctl); SAME(epoll_pwait); SAME(dup3); SAME(fcntl);
SAME(inotify_init1); SAME(mknodat); SAME(mkdirat); SAME(unlinkat); SAME(symlinkat); SAME(linkat);
SAME(faccessat); SAME(fchmodat); SAME(fchownat); SAME(openat); SAME(pipe2); SAME(ppoll); SAME(readlinkat);
SAME(newfstatat); SAME(fstat); SAME(clock_gettime); SAME(getpgid); SAME(renameat2);
#endif

#define CALL(name, a, b, c, d, e, f) rattle_os_syscall(N_##name, a, b, c, d, e, f)
#define CWD (-100)          // AT_FDCWD
#define NOFOLLOW 0x100      // AT_SYMLINK_NOFOLLOW
#define REMOVEDIR 0x200     // AT_REMOVEDIR
#define EBADF_ 9
#define EINVAL_ 22

#define ANSWER(name) \
    int64_t rattle_riscv64_##name(int64_t a0, int64_t a1, int64_t a2, int64_t a3, int64_t a4, int64_t a5)

// ---- calls that riscv64 has only in their *at forms or with a flags word

ANSWER(open) { (void)a3, (void)a4, (void)a5; return CALL(openat, CWD, a0, a1, a2, 0, 0); }
ANSWER(access) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(faccessat, CWD, a0, a1, 0, 0, 0); }
ANSWER(readlink) { (void)a3, (void)a4, (void)a5; return CALL(readlinkat, CWD, a0, a1, a2, 0, 0); }
ANSWER(rename) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(renameat2, CWD, a0, CWD, a1, 0, 0); }
ANSWER(renameat) { (void)a4, (void)a5; return CALL(renameat2, a0, a1, a2, a3, 0, 0); }
ANSWER(unlink) { (void)a1, (void)a2, (void)a3, (void)a4, (void)a5; return CALL(unlinkat, CWD, a0, 0, 0, 0, 0); }
ANSWER(rmdir) { (void)a1, (void)a2, (void)a3, (void)a4, (void)a5; return CALL(unlinkat, CWD, a0, REMOVEDIR, 0, 0, 0); }
ANSWER(mkdir) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(mkdirat, CWD, a0, a1, 0, 0, 0); }
ANSWER(mknod) { (void)a3, (void)a4, (void)a5; return CALL(mknodat, CWD, a0, a1, a2, 0, 0); }
ANSWER(link) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(linkat, CWD, a0, CWD, a1, 0, 0); }
ANSWER(symlink) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(symlinkat, a0, CWD, a1, 0, 0, 0); }
ANSWER(chmod) { (void)a2, (void)a3, (void)a4, (void)a5; return CALL(fchmodat, CWD, a0, a1, 0, 0, 0); }
ANSWER(chown) { (void)a3, (void)a4, (void)a5; return CALL(fchownat, CWD, a0, a1, a2, 0, 0); }
ANSWER(lchown) { (void)a3, (void)a4, (void)a5; return CALL(fchownat, CWD, a0, a1, a2, NOFOLLOW, 0); }
ANSWER(pipe) { (void)a1, (void)a2, (void)a3, (void)a4, (void)a5; return CALL(pipe2, a0, 0, 0, 0, 0, 0); }
ANSWER(eventfd) { (void)a1, (void)a2, (void)a3, (void)a4, (void)a5; return CALL(eventfd2, a0, 0, 0, 0, 0, 0); }
ANSWER(inotify_init) {
    (void)a0, (void)a1, (void)a2, (void)a3, (void)a4, (void)a5;
    return CALL(inotify_init1, 0, 0, 0, 0, 0, 0);
}
ANSWER(getpgrp) {
    (void)a0, (void)a1, (void)a2, (void)a3, (void)a4, (void)a5;
    return CALL(getpgid, 0, 0, 0, 0, 0, 0);
}
ANSWER(dup2) {
    (void)a2, (void)a3, (void)a4, (void)a5;
    if ((uint32_t)a0 != (uint32_t)a1) return CALL(dup3, a0, a1, 0, 0, 0, 0);
    // dup3 refuses two equal descriptors, where dup2 only asks that it is open.
    return CALL(fcntl, a0, 1 /* F_GETFD */, 0, 0, 0, 0) < 0 ? -EBADF_ : (int64_t)(uint32_t)a1;
}

struct time_spec { int64_t seconds, nanoseconds; };

ANSWER(poll) {
    (void)a3, (void)a4, (void)a5;
    int32_t ms = (int32_t)a2;
    struct time_spec t = {ms / 1000, (int64_t)(ms % 1000) * 1000000};
    return CALL(ppoll, a0, a1, ms < 0 ? 0 : (int64_t)(uintptr_t)&t, 0, 8, 0);
}

ANSWER(time) {
    (void)a1, (void)a2, (void)a3, (void)a4, (void)a5;
    struct time_spec t;
    int64_t r = CALL(clock_gettime, 0 /* CLOCK_REALTIME */, (int64_t)(uintptr_t)&t, 0, 0, 0, 0);
    if (r < 0) return r;
    if (a0) __builtin_memcpy((void *)(uintptr_t)a0, &t.seconds, 8);
    return t.seconds;
}

// ---- struct stat: std reads x86-64's (144 bytes); riscv64 writes asm-generic's (128)

struct stat_riscv64 {
    uint64_t dev, ino;
    uint32_t mode, nlink, uid, gid;
    uint64_t rdev, pad1;
    int64_t size;
    int32_t blksize, pad2;
    int64_t blocks;
    int64_t times[6];
    uint32_t unused[2];
};
struct stat_x86_64 {
    uint64_t dev, ino, nlink;
    uint32_t mode, uid, gid, pad0;
    uint64_t rdev;
    int64_t size, blksize, blocks;
    int64_t times[6];
    int64_t unused[3];
};
_Static_assert(sizeof(struct stat_riscv64) == 128, "asm-generic's struct stat");
_Static_assert(sizeof(struct stat_x86_64) == 144, "x86-64's struct stat");

static int64_t stat_out(int64_t answer, const struct stat_riscv64 *s, int64_t to) {
    if (answer < 0) return answer;
    struct stat_x86_64 x = {
        .dev = s->dev, .ino = s->ino, .nlink = s->nlink, .mode = s->mode, .uid = s->uid, .gid = s->gid,
        .rdev = s->rdev, .size = s->size, .blksize = s->blksize, .blocks = s->blocks,
    };
    for (int i = 0; i < 6; i++) x.times[i] = s->times[i];
    __builtin_memcpy((void *)(uintptr_t)to, &x, sizeof x);
    return answer;
}

static int64_t stat_at(int64_t directory, int64_t path, int64_t to, int64_t flags) {
    struct stat_riscv64 s;
    return stat_out(CALL(newfstatat, directory, path, (int64_t)(uintptr_t)&s, flags, 0, 0), &s, to);
}

ANSWER(stat) { (void)a2, (void)a3, (void)a4, (void)a5; return stat_at(CWD, a0, a1, 0); }
ANSWER(lstat) { (void)a2, (void)a3, (void)a4, (void)a5; return stat_at(CWD, a0, a1, NOFOLLOW); }
ANSWER(newfstatat) { (void)a4, (void)a5; return stat_at(a0, a1, a2, a3); }
ANSWER(fstat) {
    (void)a2, (void)a3, (void)a4, (void)a5;
    struct stat_riscv64 s;
    return stat_out(CALL(fstat, a0, (int64_t)(uintptr_t)&s, 0, 0, 0, 0), &s, a1);
}

// ---- epoll: x86-64 packs struct epoll_event into 12 bytes; riscv64's takes 16

struct event_riscv64 { uint32_t events, pad; uint64_t data; };
struct event_x86_64 { uint32_t events; uint64_t data; } __attribute__((packed));
_Static_assert(sizeof(struct event_riscv64) == 16, "riscv64's struct epoll_event");
_Static_assert(sizeof(struct event_x86_64) == 12, "x86-64's struct epoll_event");

ANSWER(epoll_create) {
    (void)a1, (void)a2, (void)a3, (void)a4, (void)a5;
    return (int32_t)a0 <= 0 ? -EINVAL_ : CALL(epoll_create1, 0, 0, 0, 0, 0, 0);
}

ANSWER(epoll_ctl) {
    (void)a4, (void)a5;
    struct event_riscv64 e = {0, 0, 0};
    if ((int32_t)a1 != 2 /* EPOLL_CTL_DEL */ && a3) {
        struct event_x86_64 from;
        __builtin_memcpy(&from, (const void *)(uintptr_t)a3, sizeof from);
        e.events = from.events, e.data = from.data;
        a3 = (int64_t)(uintptr_t)&e;
    } else {
        a3 = 0;
    }
    return CALL(epoll_ctl, a0, a1, a2, a3, 0, 0);
}

// At most this many events at a time: a wait may answer with fewer than it was asked for.
#define EVENTS 128

static int64_t wait_events(int64_t number, int64_t a0, int64_t a1, int64_t a2, int64_t a3, int64_t a4, int64_t a5) {
    struct event_riscv64 got[EVENTS];
    int32_t most = (int32_t)a2;
    if (most > EVENTS) most = EVENTS;
    int64_t n = rattle_os_syscall(number, a0, (int64_t)(uintptr_t)got, most, a3, a4, a5);
    for (int64_t i = 0; i < n; i++) {
        struct event_x86_64 to = {got[i].events, got[i].data};
        __builtin_memcpy((char *)(uintptr_t)a1 + i * sizeof to, &to, sizeof to);
    }
    return n;
}

ANSWER(epoll_wait) { (void)a4, (void)a5; return wait_events(N_epoll_pwait, a0, a1, a2, a3, 0, 8); }
ANSWER(epoll_pwait) { return wait_events(N_epoll_pwait, a0, a1, a2, a3, a4, a5); }
ANSWER(epoll_pwait2) { return wait_events(N_epoll_pwait2, a0, a1, a2, a3, a4, a5); }
