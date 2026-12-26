/* cpu.h on a bare 64 KB of memory, for tests/vectors.py to call. */
#include <stdint.h>

static uint8_t m[65536];
#define RD(a)    m[(uint16_t)(a)]
#define OP(a)    m[(uint16_t)(a)]
#define WR(a, v) (m[(uint16_t)(a)] = (v))
#define ZP(a)    m[(uint8_t)(a)]
#define ST(a)    m[0x100 | (uint8_t)(a)]
#include "../src/cpu.h"

uint8_t *memory(void) { return m; }

int step(struct cpu *c) { return cpu_run(c, 1); }
