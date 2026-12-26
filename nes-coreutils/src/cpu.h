/* The NES's CPU (Ricoh 2A03): a 6502 without decimal mode.
 *
 * The includer supplies the bus:
 *   RD(a), WR(a, v)   any address          OP(a)   an instruction byte
 *   ZP(a)             zero page, an lvalue  ST(a)   the stack page, an lvalue
 *
 * Documented opcodes only. Cycles are counted, page crossings included.
 * Dummy reads are not made, so a program must not reach a port that reacts to
 * being read through an indexed or read-modify-write instruction.
 */
#include <stdint.h>

struct cpu {
    uint16_t pc;
    uint8_t a, x, y, s, p;
    uint64_t ins, cyc;
};

enum { CPU_LIMIT, CPU_LOOP, CPU_ILLEGAL };

static int cpu_run(struct cpu *st, uint64_t limit)
{
    uint16_t pc = st->pc, ea;
    uint8_t a = st->a, x = st->x, y = st->y, s = st->s, v, w;
    uint8_t di = st->p & 0x0C;                  /* D and I are kept, never used */
    uint8_t neg = st->p, nz = !(st->p & 2);     /* N is bit 7 of neg, Z is nz == 0 */
    unsigned c = st->p & 1, ov = st->p >> 6 & 1, t;
    uint64_t ins = st->ins, cyc = st->cyc;
    int why = CPU_LIMIT;

    limit += limit ? ins : 0;                   /* 0: no limit */

#define NZ(r)    (neg = nz = (r))
#define GETP()   ((neg & 0x80) | ov << 6 | 0x30 | di | (nz ? 0 : 2) | c)
#define SETP(q)  do { t = (q); neg = t; ov = t >> 6 & 1; di = t & 0x0C; \
                      nz = !(t & 2); c = t & 1; } while (0)
#define PUSH(q)  do { ST(s) = (q); s--; } while (0)
#define PULL(q)  do { s++; (q) = ST(s); } while (0)

    /* addressing modes: leave the address in ea */
#define IMM  ea = pc++;
#define ZPG  ea = OP(pc); pc++;
#define ZPX  ea = (uint8_t)(OP(pc) + x); pc++;
#define ZPY  ea = (uint8_t)(OP(pc) + y); pc++;
#define ABS  ea = OP(pc); pc++; ea |= OP(pc) << 8; pc++;
#define IDX(r) ABS t = (ea & 255) + r; ea += r;
#define ABX  IDX(x)
#define ABY  IDX(y)
#define IZX  w = OP(pc) + x; pc++; ea = ZP(w); w++; ea |= ZP(w) << 8;
#define IZY  w = OP(pc); pc++; ea = ZP(w); w++; ea |= ZP(w) << 8; \
             t = (ea & 255) + y; ea += y;
#define CROSS cyc += t >> 8;                    /* a read pays for the carry */

#define CASE(code, n) case code: cyc += n;
    /* the eight-way ALU column: a read, then WHAT on v */
#define ALU(base, WHAT) \
    CASE(base + 0x09, 2) IMM v = OP(ea); WHAT; break; \
    CASE(base + 0x05, 3) ZPG v = ZP(ea); WHAT; break; \
    CASE(base + 0x15, 4) ZPX v = ZP(ea); WHAT; break; \
    CASE(base + 0x0D, 4) ABS v = RD(ea); WHAT; break; \
    CASE(base + 0x1D, 4) ABX CROSS v = RD(ea); WHAT; break; \
    CASE(base + 0x19, 4) ABY CROSS v = RD(ea); WHAT; break; \
    CASE(base + 0x01, 6) IZX v = RD(ea); WHAT; break; \
    CASE(base + 0x11, 5) IZY CROSS v = RD(ea); WHAT; break;
#define ADD  t = a + v + c; ov = (~(a ^ v) & (a ^ t)) >> 7 & 1; c = t >> 8; a = t; NZ(a)
#define CMP(r) c = r >= v; NZ((uint8_t)(r - v))
    /* shifts, INC and DEC on memory */
#define RMW(base, WHAT) \
    CASE(base + 0x06, 5) ZPG v = ZP(ea); WHAT; ZP(ea) = v; NZ(v); break; \
    CASE(base + 0x16, 6) ZPX v = ZP(ea); WHAT; ZP(ea) = v; NZ(v); break; \
    CASE(base + 0x0E, 6) ABS v = RD(ea); WHAT; WR(ea, v); NZ(v); break; \
    CASE(base + 0x1E, 7) ABX v = RD(ea); WHAT; WR(ea, v); NZ(v); break;
#define ASL  c = v >> 7; v <<= 1
#define LSR  c = v & 1; v >>= 1
#define ROL  t = v << 1 | c; c = v >> 7; v = t
#define ROR  t = v >> 1 | c << 7; c = v & 1; v = t
#define ACC(code, WHAT) CASE(code, 2) v = a; WHAT; a = v; NZ(a); break;
#define BRA(code, cond) CASE(code, 2) v = OP(pc); pc++; if (cond) { \
        ea = pc + (int8_t)v; cyc += 1 + ((ea ^ pc) >> 8 != 0); pc = ea; \
        if (v == 0xFE) { why = CPU_LOOP; goto out; } } break;
#define IMP(code, WHAT) CASE(code, 2) WHAT; break;

    do {
        ins++;
        v = OP(pc);                             /* the bus macros may repeat (a) */
        pc++;
        switch (v) {
        ALU(0x00, NZ(a |= v))
        ALU(0x20, NZ(a &= v))
        ALU(0x40, NZ(a ^= v))
        ALU(0x60, ADD)
        ALU(0xA0, NZ(a = v))
        ALU(0xC0, CMP(a))
        ALU(0xE0, v = ~v; ADD)
        RMW(0x00, ASL) RMW(0x20, ROL) RMW(0x40, LSR) RMW(0x60, ROR)
        RMW(0xC0, v--) RMW(0xE0, v++)
        ACC(0x0A, ASL) ACC(0x2A, ROL) ACC(0x4A, LSR) ACC(0x6A, ROR)

        CASE(0x85, 3) ZPG ZP(ea) = a; break;
        CASE(0x95, 4) ZPX ZP(ea) = a; break;
        CASE(0x8D, 4) ABS WR(ea, a); break;
        CASE(0x9D, 5) ABX WR(ea, a); break;
        CASE(0x99, 5) ABY WR(ea, a); break;
        CASE(0x81, 6) IZX WR(ea, a); break;
        CASE(0x91, 6) IZY WR(ea, a); break;
        CASE(0x86, 3) ZPG ZP(ea) = x; break;
        CASE(0x96, 4) ZPY ZP(ea) = x; break;
        CASE(0x8E, 4) ABS WR(ea, x); break;
        CASE(0x84, 3) ZPG ZP(ea) = y; break;
        CASE(0x94, 4) ZPX ZP(ea) = y; break;
        CASE(0x8C, 4) ABS WR(ea, y); break;

        CASE(0xA2, 2) IMM x = OP(ea); NZ(x); break;
        CASE(0xA6, 3) ZPG x = ZP(ea); NZ(x); break;
        CASE(0xB6, 4) ZPY x = ZP(ea); NZ(x); break;
        CASE(0xAE, 4) ABS x = RD(ea); NZ(x); break;
        CASE(0xBE, 4) ABY CROSS x = RD(ea); NZ(x); break;
        CASE(0xA0, 2) IMM y = OP(ea); NZ(y); break;
        CASE(0xA4, 3) ZPG y = ZP(ea); NZ(y); break;
        CASE(0xB4, 4) ZPX y = ZP(ea); NZ(y); break;
        CASE(0xAC, 4) ABS y = RD(ea); NZ(y); break;
        CASE(0xBC, 4) ABX CROSS y = RD(ea); NZ(y); break;

        CASE(0xE0, 2) IMM v = OP(ea); CMP(x); break;
        CASE(0xE4, 3) ZPG v = ZP(ea); CMP(x); break;
        CASE(0xEC, 4) ABS v = RD(ea); CMP(x); break;
        CASE(0xC0, 2) IMM v = OP(ea); CMP(y); break;
        CASE(0xC4, 3) ZPG v = ZP(ea); CMP(y); break;
        CASE(0xCC, 4) ABS v = RD(ea); CMP(y); break;
        CASE(0x24, 3) ZPG v = ZP(ea); neg = v; ov = v >> 6 & 1; nz = a & v; break;
        CASE(0x2C, 4) ABS v = RD(ea); neg = v; ov = v >> 6 & 1; nz = a & v; break;

        BRA(0x10, !(neg & 0x80)) BRA(0x30, neg & 0x80)
        BRA(0x50, !ov)           BRA(0x70, ov)
        BRA(0x90, !c)            BRA(0xB0, c)
        BRA(0xD0, nz)            BRA(0xF0, !nz)

        IMP(0x18, c = 0)     IMP(0x38, c = 1)     IMP(0xB8, ov = 0)
        IMP(0x58, di &= ~4)  IMP(0x78, di |= 4)
        IMP(0xD8, di &= ~8)  IMP(0xF8, di |= 8)   IMP(0xEA, (void)0)
        IMP(0xAA, NZ(x = a)) IMP(0x8A, NZ(a = x)) IMP(0xBA, NZ(x = s))
        IMP(0xA8, NZ(y = a)) IMP(0x98, NZ(a = y)) IMP(0x9A, s = x)
        IMP(0xE8, NZ(++x))   IMP(0xCA, NZ(--x))
        IMP(0xC8, NZ(++y))   IMP(0x88, NZ(--y))

        CASE(0x48, 3) PUSH(a); break;
        CASE(0x08, 3) PUSH(GETP()); break;
        CASE(0x68, 4) PULL(a); NZ(a); break;
        CASE(0x28, 4) PULL(v); SETP(v); break;

        CASE(0x4C, 3) ABS if (ea == (uint16_t)(pc - 3)) { pc = ea; why = CPU_LOOP; goto out; }
                      pc = ea; break;
        CASE(0x6C, 5) ABS v = RD(ea); ea = (ea & 0xFF00) | (uint8_t)(ea + 1);
                      pc = v | RD(ea) << 8; break;
        CASE(0x20, 6) v = OP(pc); pc++; PUSH(pc >> 8); PUSH(pc & 255);
                      pc = v | OP(pc) << 8; break;      /* high byte comes last */
        CASE(0x60, 6) PULL(v); PULL(w); pc = (v | w << 8) + 1; break;
        CASE(0x40, 6) PULL(v); SETP(v); PULL(v); PULL(w); pc = v | w << 8; break;
        CASE(0x00, 7) pc++; PUSH(pc >> 8); PUSH(pc & 255); PUSH(GETP()); di |= 4;
                      pc = RD(0xFFFE); pc |= RD(0xFFFF) << 8; break;

        default: pc--; ins--; why = CPU_ILLEGAL; goto out;
        }
    } while (ins != limit);
out:
    st->pc = pc; st->a = a; st->x = x; st->y = y; st->s = s;
    st->p = GETP(); st->ins = ins; st->cyc = cyc;
    return why;
}
