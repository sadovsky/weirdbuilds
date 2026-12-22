#!/usr/bin/env python3
"""Reference 6502 in plain Python: the 151 documented NMOS opcodes, no cycles.

It prints register lines in the same format as 6502.sed, so whole programs can
be compared instruction by instruction. It is itself checked against the
hardware-derived SingleStepTests vectors (tests/test_vectors.py).
"""
import sys

OP = {}


def _table():
    for base, name in ((0x00, "ORA"), (0x20, "AND"), (0x40, "EOR"), (0x60, "ADC"),
                       (0x80, "STA"), (0xA0, "LDA"), (0xC0, "CMP"), (0xE0, "SBC")):
        for off, mode in ((1, "izx"), (5, "zp"), (9, "imm"), (13, "abs"),
                          (17, "izy"), (21, "zpx"), (25, "aby"), (29, "abx")):
            OP[base + off] = (name, mode)
    del OP[0x89]
    for base, name in ((0x00, "ASL"), (0x20, "ROL"), (0x40, "LSR"), (0x60, "ROR"),
                       (0xC0, "DEC"), (0xE0, "INC")):
        for off, mode in ((6, "zp"), (14, "abs"), (22, "zpx"), (30, "abx")):
            OP[base + off] = (name, mode)
        if base < 0x80:
            OP[base + 10] = (name, "acc")
    for spec in """A2 LDX imm,A6 LDX zp,AE LDX abs,B6 LDX zpy,BE LDX aby,A0 LDY imm,
        A4 LDY zp,AC LDY abs,B4 LDY zpx,BC LDY abx,86 STX zp,8E STX abs,96 STX zpy,
        84 STY zp,8C STY abs,94 STY zpx,E0 CPX imm,E4 CPX zp,EC CPX abs,C0 CPY imm,
        C4 CPY zp,CC CPY abs,24 BIT zp,2C BIT abs,4C JMP abs,6C JMP ind,20 JSR abs,
        10 BPL rel,30 BMI rel,50 BVC rel,70 BVS rel,90 BCC rel,B0 BCS rel,D0 BNE rel,
        F0 BEQ rel,00 BRK imm""".split(","):
        code, name, mode = spec.split()
        OP[int(code, 16)] = (name, mode)
    for spec in ("18CLC 38SEC 58CLI 78SEI B8CLV D8CLD F8SED EANOP AATAX 8ATXA A8TAY "
                 "98TYA BATSX 9ATXS E8INX C8INY CADEX 88DEY 48PHA 68PLA 08PHP 28PLP "
                 "60RTS 40RTI").split():
        OP[int(spec[:2], 16)] = (spec[2:], "imp")


_table()
assert len(OP) == 151
BRANCH = dict(BPL=("n", 0), BMI=("n", 1), BVC=("v", 0), BVS=("v", 1),
              BCC=("c", 0), BCS=("c", 1), BNE=("z", 0), BEQ=("z", 1))


class Halt(Exception):
    pass


class CPU:
    def __init__(self, mem=None, keys="", apple1=True):
        self.m = bytearray(65536) if mem is None else bytearray(mem)
        self.pc = self.a = self.x = self.y = 0
        self.s = 0xFD
        self.c = self.n = self.z = self.v = self.d = 0
        self.i = 1
        self.apple1 = apple1
        self.keys = [ord(c) for c in keys]
        self.ddr = 0
        self.screen = []

    # bus -------------------------------------------------------------
    def rd(self, a):
        if self.apple1 and a & 0xFF1C == 0xD010:
            r = a & 3
            if r == 0:
                return (self.keys.pop(0) | 0x80) if self.keys else 0
            if r == 1:
                if not self.keys:
                    raise Halt("out of input")
                return 0xA7
            return 0
        return self.m[a]

    def wr(self, a, v):
        if self.apple1 and a & 0xFF1C == 0xD010:
            r = a & 3
            if r == 3:
                self.ddr = v >> 2 & 1
            if r == 2 and self.ddr:
                self.screen.append(chr(v & 0x7F))
            return
        self.m[a] = v

    # state -----------------------------------------------------------
    def getp(self):
        return (self.n << 7 | self.v << 6 | 0x30 | self.d << 3 | self.i << 2
                | self.z << 1 | self.c)

    def setp(self, p):
        self.n, self.v, self.d = p >> 7 & 1, p >> 6 & 1, p >> 3 & 1
        self.i, self.z, self.c = p >> 2 & 1, p >> 1 & 1, p & 1

    def line(self):
        return (f"p{self.pc:04X}c{self.c}a{self.a:02X}x{self.x:02X}y{self.y:02X}"
                f"s{self.s:02X}n{self.n}z{self.z}v{self.v}d{self.d}i{self.i}")

    def nz(self, v):
        self.n, self.z = v >> 7, int(v == 0)
        return v

    def push(self, v):
        self.m[0x100 | self.s] = v
        self.s = (self.s - 1) & 255

    def pull(self):
        self.s = (self.s + 1) & 255
        return self.m[0x100 | self.s]

    # execution ---------------------------------------------------------
    def ea(self, mode):
        m, pc = self.m, self.pc
        lo = m[(pc + 1) & 0xFFFF]
        if mode == "zp":
            self.pc = (pc + 2) & 0xFFFF
            return lo
        if mode == "imm" or mode == "rel":
            self.pc = (pc + 2) & 0xFFFF
            return (pc + 1) & 0xFFFF
        if mode == "zpx" or mode == "zpy":
            self.pc = (pc + 2) & 0xFFFF
            return (lo + (self.x if mode == "zpx" else self.y)) & 255
        if mode == "izx":
            self.pc = (pc + 2) & 0xFFFF
            p = (lo + self.x) & 255
            return m[p] | m[(p + 1) & 255] << 8
        if mode == "izy":
            self.pc = (pc + 2) & 0xFFFF
            return ((m[lo] | m[(lo + 1) & 255] << 8) + self.y) & 0xFFFF
        w = lo | m[(pc + 2) & 0xFFFF] << 8
        self.pc = (pc + 3) & 0xFFFF
        if mode == "abs":
            return w
        if mode == "abx":
            return (w + self.x) & 0xFFFF
        if mode == "aby":
            return (w + self.y) & 0xFFFF
        return m[w] | m[(w & 0xFF00) | ((w + 1) & 255)] << 8        # ind

    def step(self):
        start = self.pc
        code = self.m[start]
        if code not in OP:
            raise Halt(f"illegal opcode {code:02X}")
        name, mode = OP[code]
        if mode in ("imp", "acc"):
            self.pc = (start + 1) & 0xFFFF
            a = None
        else:
            a = self.ea(mode)
        if name in BRANCH:
            flag, want = BRANCH[name]
            if getattr(self, flag) == want:
                off = self.m[a]
                self.pc = (self.pc + off - (off & 0x80) * 2) & 0xFFFF
                if off == 0xFE:
                    raise Halt("branch to self")
        else:
            getattr(self, "op_" + name)(a)
        if name == "JMP" and self.pc == start:
            raise Halt("jump to self")

    def adc(self, v):
        a, c = self.a, self.c
        t = a + v + c
        if self.d:
            self.z = int(t & 255 == 0)
            lo = (a & 15) + (v & 15) + c
            if lo > 9:
                lo = ((lo + 6) & 15) + 16
            t = (a & 0xF0) + (v & 0xF0) + lo
            self.n = t >> 7 & 1
            self.v = (~(a ^ v) & (a ^ t)) >> 7 & 1
            if t >= 0xA0:
                t += 0x60
            self.c = int(t >= 0x100)
            self.a = t & 255
        else:
            self.v = (~(a ^ v) & (a ^ t)) >> 7 & 1
            self.c = t >> 8
            self.a = self.nz(t & 255)

    def op_ADC(self, a):
        self.adc(self.rd(a))

    def op_SBC(self, a):
        v = self.rd(a)
        if not self.d:
            return self.adc(v ^ 255)
        a0, c0 = self.a, self.c
        self.d = 0
        self.adc(v ^ 255)
        self.d = 1
        lo = (a0 & 15) - (v & 15) + c0 - 1
        if lo < 0:
            lo = ((lo - 6) & 15) - 16
        t = (a0 & 0xF0) - (v & 0xF0) + lo
        if t < 0:
            t -= 0x60
        self.a = t & 255

    def op_AND(self, a): self.a = self.nz(self.a & self.rd(a))
    def op_ORA(self, a): self.a = self.nz(self.a | self.rd(a))
    def op_EOR(self, a): self.a = self.nz(self.a ^ self.rd(a))
    def op_LDA(self, a): self.a = self.nz(self.rd(a))
    def op_LDX(self, a): self.x = self.nz(self.rd(a))
    def op_LDY(self, a): self.y = self.nz(self.rd(a))
    def op_STA(self, a): self.wr(a, self.a)
    def op_STX(self, a): self.wr(a, self.x)
    def op_STY(self, a): self.wr(a, self.y)

    def cmp(self, r, a):
        t = r - self.rd(a)
        self.c = int(t >= 0)
        self.nz(t & 255)

    def op_CMP(self, a): self.cmp(self.a, a)
    def op_CPX(self, a): self.cmp(self.x, a)
    def op_CPY(self, a): self.cmp(self.y, a)

    def op_BIT(self, a):
        v = self.rd(a)
        self.n, self.v, self.z = v >> 7, v >> 6 & 1, int(self.a & v == 0)

    def rmw(self, a, f):
        if a is None:
            self.a = self.nz(f(self.a))
        else:
            self.wr(a, self.nz(f(self.rd(a))))

    def _asl(self, v, c=0):
        self.c = v >> 7
        return (v << 1 | c) & 255

    def _lsr(self, v, c=0):
        self.c = v & 1
        return v >> 1 | c << 7

    def op_ASL(self, a): self.rmw(a, self._asl)
    def op_LSR(self, a): self.rmw(a, self._lsr)
    def op_ROL(self, a): self.rmw(a, lambda v: self._asl(v, self.c))
    def op_ROR(self, a): self.rmw(a, lambda v: self._lsr(v, self.c))
    def op_INC(self, a): self.rmw(a, lambda v: (v + 1) & 255)
    def op_DEC(self, a): self.rmw(a, lambda v: (v - 1) & 255)

    def op_INX(self, a): self.x = self.nz((self.x + 1) & 255)
    def op_INY(self, a): self.y = self.nz((self.y + 1) & 255)
    def op_DEX(self, a): self.x = self.nz((self.x - 1) & 255)
    def op_DEY(self, a): self.y = self.nz((self.y - 1) & 255)
    def op_TAX(self, a): self.x = self.nz(self.a)
    def op_TAY(self, a): self.y = self.nz(self.a)
    def op_TXA(self, a): self.a = self.nz(self.x)
    def op_TYA(self, a): self.a = self.nz(self.y)
    def op_TSX(self, a): self.x = self.nz(self.s)
    def op_TXS(self, a): self.s = self.x
    def op_CLC(self, a): self.c = 0
    def op_SEC(self, a): self.c = 1
    def op_CLI(self, a): self.i = 0
    def op_SEI(self, a): self.i = 1
    def op_CLV(self, a): self.v = 0
    def op_CLD(self, a): self.d = 0
    def op_SED(self, a): self.d = 1
    def op_NOP(self, a): pass
    def op_PHA(self, a): self.push(self.a)
    def op_PLA(self, a): self.a = self.nz(self.pull())
    def op_PHP(self, a): self.push(self.getp())
    def op_PLP(self, a): self.setp(self.pull())
    def op_JMP(self, a): self.pc = a

    def op_JSR(self, a):
        # the high operand byte is fetched after the pushes, as on the chip
        back = (self.pc - 1) & 0xFFFF
        lo = self.m[(back - 1) & 0xFFFF]
        self.push(back >> 8)
        self.push(back & 255)
        self.pc = lo | self.m[back] << 8

    def op_RTS(self, a):
        lo = self.pull()
        self.pc = ((lo | self.pull() << 8) + 1) & 0xFFFF

    def op_RTI(self, a):
        self.setp(self.pull())
        lo = self.pull()
        self.pc = lo | self.pull() << 8

    def op_BRK(self, a):
        self.push(self.pc >> 8)
        self.push(self.pc & 255)
        self.push(self.getp())
        self.i = 1
        self.pc = self.m[0xFFFE] | self.m[0xFFFF] << 8


def load(path, mem=None):
    """Read a Wozmon-format image. Returns (memory, start address or None)."""
    mem = bytearray(65536) if mem is None else mem
    addr, start = 0, None
    for line in open(path):
        line = line.strip()
        head, colon, rest = line.partition(":")
        if colon:
            if head:
                addr = int(head, 16)
            for b in rest.split():
                mem[addr] = int(b, 16)
                addr = (addr + 1) & 0xFFFF
        elif line.endswith("R") and len(line) == 5:
            start = int(line[:4], 16)
        elif line == "R" or line.startswith("R "):
            start = mem[0xFFFC] | mem[0xFFFD] << 8
    return mem, start


if __name__ == "__main__":
    keys = sys.stdin.read().upper().replace("\n", "\r") if not sys.stdin.isatty() else ""
    memory = None
    for path in sys.argv[1:]:
        memory, pc0 = load(path, memory)
    cpu = CPU(memory, keys)
    cpu.pc = pc0 or 0
    n = 0
    try:
        while True:
            cpu.step()
            n += 1
    except Halt as why:
        print("".join(cpu.screen).replace("\r", "\n"))
        print(f"{why}: {cpu.line()} after {n} instructions", file=sys.stderr)
