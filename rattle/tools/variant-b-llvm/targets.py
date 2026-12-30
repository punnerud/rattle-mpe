#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""What differs between the targets of variant B, in one table. mir2ll.py and build.sh ask it.

    targets.py NAME     prints "TRIPLE SYS CPU CFLAGS..." of a target, for build.sh ("-" for none)

riscv64 is experimental, not verified, as is everything that variant B makes."""
import sys


class Target:
    def __init__(self, triple, sys_c, cpu=None, cflags=(), extend_i32="", calls="x86_64", pointer_bytes=8):
        self.triple = triple
        self.sys_c = sys_c            # the file in rt/ that answers rattle_os_syscall, or None
        self.cpu = cpu                # target-cpu of every function, or None
        self.cflags = list(cflags)    # for clang, beside -target and -O
        self.extend_i32 = extend_i32  # how a 32-bit integer crosses the C ABI, if it has to be extended
        self.calls = calls            # whose system call numbers the runtime takes
        # How many bytes LLVM's pointer is. MIR's is always 8, and so is every pointer's place in memory:
        # where LLVM's is 4, mir2ll.py writes it zero-extended (usize stays 64 bits).
        self.pointer_bytes = pointer_bytes

    def extension(self, llvm_type, signed):
        """The attribute of a scalar that crosses the C ABI."""
        if llvm_type in ("i1", "i8", "i16"):
            return "signext" if signed else "zeroext"
        # The RISC-V ABI sign-extends every 32-bit value to 64 bits, unsigned ones too.
        return self.extend_i32 if llvm_type == "i32" else ""


TARGETS = {
    "macos-arm64": Target("arm64-apple-macosx13.0.0", "sys_darwin.c", "apple-m1"),
    "linux-x86_64": Target("x86_64-unknown-linux-gnu", "sys_linux_x86_64.c", "x86-64"),
    # MIR's atomics assume one-instruction (LSE) atomics, not LL/SC loops (logic/semantics README).
    "linux-arm64": Target("aarch64-unknown-linux-gnu", None, "generic",
                          ("-march=armv8.1-a", "-mno-outline-atomics")),
    "linux-riscv64": Target("riscv64-unknown-linux-gnu", "sys_linux_riscv64.c", None,
                            ("-march=rv64gc", "-mabi=lp64d", "-mcmodel=medany", "-fno-pie"), "signext", "riscv64"),
    # No operating system and no runtime: functions that need neither, called from C (tests/riscv32).
    "bare-riscv32": Target("riscv32-unknown-none-elf", None, None,
                           ("-march=rv32imc", "-mabi=ilp32", "-ffreestanding"), calls=None, pointer_bytes=4),
    "windows-x86_64": Target("x86_64-pc-windows-msvc", "sys_windows.c", "x86-64"),
    "windows-arm64": Target("aarch64-pc-windows-msvc", "sys_windows.c", "generic"),
}


def of_triple(triple):
    """The table's target for a triple; one that isn't listed needs nothing of its own."""
    for t in TARGETS.values():
        if t.triple == triple:
            return t
    return Target(triple, None)


# ---- riscv64 Linux's system calls

# The kernel's numbers (scripts/syscall.tbl, ABIs common, 64, riscv, rlimit and memfd_secret) of the calls
# that calls.rt names. The C that mir2ll.py writes checks each one against the cross compiler's headers.
RISCV64_NUMBERS = dict((name, int(n)) for name, n in (w.split(":") for w in """
setxattr:5 lsetxattr:6 fsetxattr:7 getxattr:8 lgetxattr:9 fgetxattr:10 listxattr:11 llistxattr:12 flistxattr:13
removexattr:14 lremovexattr:15 fremovexattr:16 getcwd:17 eventfd2:19 epoll_create1:20 epoll_ctl:21
epoll_pwait:22 dup:23 dup3:24 fcntl:25 inotify_init1:26 inotify_add_watch:27 inotify_rm_watch:28 ioctl:29
ioprio_get:31 flock:32 mknodat:33 mkdirat:34 unlinkat:35 symlinkat:36 linkat:37 statfs:43 fstatfs:44 truncate:45
ftruncate:46 fallocate:47 faccessat:48 chdir:49 fchdir:50 chroot:51 fchmod:52 fchmodat:53 fchownat:54 fchown:55
openat:56 close:57 pipe2:59 quotactl:60 getdents64:61 lseek:62 read:63 write:64 readv:65 writev:66 pread64:67
pwrite64:68 preadv:69 pwritev:70 sendfile:71 pselect6:72 ppoll:73 signalfd4:74 splice:76 tee:77 readlinkat:78
newfstatat:79 fstat:80 sync:81 fsync:82 fdatasync:83 sync_file_range:84 timerfd_create:85 timerfd_settime:86
timerfd_gettime:87 utimensat:88 capget:90 capset:91 exit_group:94 nanosleep:101 clock_settime:112
clock_gettime:113 clock_getres:114 clock_nanosleep:115 syslog:116 sched_getscheduler:120 sched_getparam:121
sched_getaffinity:123 sched_get_priority_max:125 sched_get_priority_min:126 sched_rr_get_interval:127
rt_sigprocmask:135 setpriority:140 getpriority:141 getresuid:148 getresgid:150 times:153 getpgid:155 getsid:156
setsid:157 getgroups:158 uname:160 sethostname:161 setdomainname:162 getrusage:165 umask:166 prctl:167
getcpu:168 gettimeofday:169 settimeofday:170 adjtimex:171 getpid:172 getppid:173 getuid:174 geteuid:175
getgid:176 getegid:177 gettid:178 mq_open:180 mq_unlink:181 mq_timedsend:182 mq_timedreceive:183
mq_getsetattr:185 msgget:186 msgctl:187 msgrcv:188 msgsnd:189 semctl:191 semtimedop:192 semop:193 socket:198
socketpair:199 bind:200 listen:201 accept:202 connect:203 getsockname:204 getpeername:205 sendto:206
recvfrom:207 setsockopt:208 getsockopt:209 shutdown:210 sendmsg:211 recvmsg:212 readahead:213 keyctl:219
fadvise64:223 accept4:242 prlimit64:261 name_to_handle_at:264 clock_adjtime:266 syncfs:267 kcmp:272
sched_getattr:275 renameat2:276 getrandom:278 memfd_create:279 copy_file_range:285 preadv2:286 pwritev2:287
statx:291 pidfd_open:434 close_range:436 openat2:437 faccessat2:439 epoll_pwait2:441 quotactl_fd:443
landlock_create_ruleset:444 landlock_add_rule:445 landlock_restrict_self:446 cachestat:451 fchmodat2:452
statmount:457 listmount:458 lsm_get_self_attr:459 lsm_list_modules:461 setxattrat:463 getxattrat:464
listxattrat:465 removexattrat:466 file_getattr:468 file_setattr:469
""".split()))

# Calls that rt/sys_linux_riscv64.c answers: riscv64 doesn't have them, or has them with other structures.
RISCV64_RUNTIME = frozenset("""
access chmod chown dup2 epoll_create epoll_ctl epoll_pwait epoll_pwait2 epoll_wait eventfd fstat getpgrp
inotify_init lchown link lstat mkdir mknod newfstatat open pipe poll readlink rename renameat rmdir stat
symlink time unlink""".split())

# Calls of calls.rt that a riscv64 program may not make yet: a build that reaches one fails.
RISCV64_REFUSED = {
    "getdents": "riscv64 has only getdents64, whose records differ",
    "select": "riscv64 has only pselect6, and this runtime doesn't translate it",
    "utime": "riscv64 has only utimensat, and this runtime doesn't translate it",
    "utimes": "riscv64 has only utimensat, and this runtime doesn't translate it",
    "futimesat": "riscv64 has only utimensat, and this runtime doesn't translate it",
    "semctl_stat": "x86-64's struct semid64_ds is not riscv64's",
}


def kernel_name(name):
    """The kernel's call behind a name of calls.rt, which may add a word on what it is for (ioctl_tcgets)."""
    words = name.split("_")
    for n in range(len(words), 0, -1):
        k = "_".join(words[:n])
        if k in RISCV64_NUMBERS or k in RISCV64_RUNTIME or k in RISCV64_REFUSED:
            return k
    return None


if __name__ == "__main__":
    t = TARGETS.get(sys.argv[1]) if len(sys.argv) == 2 else None
    if t is None:
        sys.exit("targets.py: unknown target; known: " + " ".join(TARGETS))
    print(t.triple, t.sys_c or "-", t.cpu or "-", " ".join(t.cflags))
