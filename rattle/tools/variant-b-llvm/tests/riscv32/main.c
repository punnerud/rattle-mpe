// SPDX-License-Identifier: Apache-2.0
// Calls sum's export on a 32-bit RISC-V, with no C library: computes the same sum here and compares.
// The system calls are Linux's, for qemu-riscv32. Exits 42 if all answers agree.
#include <stddef.h>
#include <stdint.h>

extern uint32_t rattle_checksum(uint32_t seed, uint32_t length);

void *memset(void *p, int c, size_t n) {
    unsigned char *q = p;
    while (n--) *q++ = (unsigned char)c;
    return p;
}

static long sys3(long number, long a, long b, long c) {
    register long a0 __asm__("a0") = a, a1 __asm__("a1") = b, a2 __asm__("a2") = c, a7 __asm__("a7") = number;
    __asm__ volatile("ecall" : "+r"(a0) : "r"(a1), "r"(a2), "r"(a7) : "memory");
    return a0;
}

static uint32_t expected(uint32_t seed, uint32_t length) {
    uint32_t x = seed, a = 1, b = 0, n = length < 256 ? length : 256;
    for (uint32_t i = 0; i < n; i++) {
        x = x * 1664525u + 1013904223u;
        a = (a + (x >> 24)) % 65521;
        b = (b + a) % 65521;
    }
    return (a ^ b) % 65521;
}

__attribute__((noreturn)) static void finish(int status) {
    sys3(93, status, 0, 0);
    for (;;) {}
}

void _start(void) {
    static const uint32_t cases[][2] = {{0, 0}, {1, 1}, {7, 63}, {12345, 255}, {0xffffffffu, 256}, {42, 100000}};
    for (unsigned i = 0; i < sizeof cases / sizeof cases[0]; i++) {
        volatile uint32_t seed = cases[i][0], length = cases[i][1];
        if (rattle_checksum(seed, length) != expected(cases[i][0], cases[i][1])) finish(1 + (int)i);
    }
    sys3(64, 1, (long)"ok\n", 3);
    finish(42);
}
