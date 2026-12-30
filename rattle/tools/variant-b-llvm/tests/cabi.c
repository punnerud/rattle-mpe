// variant B test: the C side of cabi.rt.
#include <stdint.h>

uint32_t rattle_top(uint32_t x);

uint32_t c_same(uint32_t a, uint32_t b) { return a == b; }
int64_t c_sum(int8_t a, uint16_t b, int32_t c, uint32_t d) { return (int64_t)a + b + c + d; }
uint32_t c_back(void) {
    volatile uint32_t one = 1;
    return rattle_top(one) == 0x80000001u;
}
