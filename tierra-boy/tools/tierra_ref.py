#!/usr/bin/env python3
"""Tierra Boy reference implementation.

This is the specification the Game Boy ROM is checked against: same soup
layout, same creature records, same PRNG, same slicer and reaper order.
`Tierra.vm_bytes()`, `.soup`, `.table` and `.queue` are byte-for-byte what
the ROM holds in WRAM after the same number of instructions.

The rules are reimplemented from Tom Ray's published descriptions of
Tierra; no code comes from the original Tierra sources.  Where this
differs from Ray's system (small soup, bounded searches, countdown
mutation timers, 4-entry stack ...) the README lists the differences.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm_tierra import MNEMONICS, assemble_file  # noqa: E402

# ---------------------------------------------------------------- constants
SOUP_SIZE = 4096
ADDR_MASK = 0x0FFF
MAX_CREATURES = 96
REC = 32                 # bytes per creature record
SLICE = 24               # instructions per time slice (fixed)
SEARCH_LIMIT = 256       # template search distance, each direction
MAX_TEMPLATE = 8
MIN_SIZE = 12
MAX_SIZE = 255
RESERVE = 819            # reaper keeps >= 20% of the soup free
LAZY = 128               # slices without a divide before a creature is reaped
DEFAULT_SEED = 0xACE1

OP_MASK = 0x1F           # soup byte: bits 0-4 opcode
CLASS_MASK = 0x60        #            bits 5-6 size class of owner (0 = free)
MUT_FLAG = 0x80          #            bit 7  written by a mutation

# creature record offsets
C_FLAGS, C_QPOS, C_START, C_LEN, C_MOVED, C_DSTART, C_DLEN, C_ERR = 0, 1, 2, 4, 5, 6, 8, 9
C_IP, C_AX, C_BX, C_CX, C_DX, C_SP, C_GEN, C_STACK, C_IDLE = 10, 12, 14, 16, 18, 20, 21, 22, 30
# (sizes are 12..255, so LEN and DLEN are one byte each; MOVED counts the
# instructions copied into the current daughter block)

# mutation rates: (cosmic mask, copy mask, flaw mask); countdown reload is
# (rand & mask) + 1, so the mean interval is about (mask + 1) / 2.
RATES = [
    (0x0000, 0x0000, 0x0000),   # 0 off
    (0xFFFF, 0x3FFF, 0xFFFF),   # 1 low
    (0x3FFF, 0x07FF, 0x7FFF),   # 2 "Ray" default
    (0x07FF, 0x00FF, 0x0FFF),   # 3 high
]
RATE_NAMES = ["off", "low", "ray", "high"]
BIT_TABLE = [1, 2, 4, 8, 16, 1, 4, 16]

HERE = os.path.dirname(os.path.abspath(__file__))
ANCESTOR = assemble_file(os.path.join(HERE, "..", "src", "ancestor.tierra"))
assert len(ANCESTOR) == 80


def size_class(n):
    """1 = ancestor-like (72..88), 2 = parasite-like (<60), 3 = other."""
    if n < 60:
        return 2
    if 72 <= n <= 88:
        return 1
    return 3


class Tierra:
    def __init__(self, seed=DEFAULT_SEED, rate=0, inject=True):
        self.soup = bytearray(SOUP_SIZE)
        self.table = bytearray(MAX_CREATURES * REC)
        self.queue = bytearray(256)
        self.rng = (seed & 0xFFFF) or DEFAULT_SEED
        self.cosmic = self.copy = self.flaw = 0
        self.mask_cosmic = self.mask_copy = self.mask_flaw = 0
        self.mut_on = 0
        self.cur = 0
        self.slice = SLICE
        self.npop = 0
        self.free = SOUP_SIZE
        self.qhead = self.qtail = 0
        self.total = 0
        # not part of the compared state: bookkeeping for analysis
        self.births = 0
        self.deaths = 0
        self.set_rate(rate)
        if inject:
            self.inject(ANCESTOR)

    # ------------------------------------------------------------ helpers
    def rand(self):
        x = self.rng
        x ^= (x << 7) & 0xFFFF
        x ^= x >> 9
        x ^= (x << 8) & 0xFFFF
        self.rng = x
        return x

    def set_rate(self, rate):
        self.mut_on = rate
        self.mask_cosmic, self.mask_copy, self.mask_flaw = RATES[rate]
        if rate:
            self.cosmic = ((self.rand() & self.mask_cosmic) + 1) & 0xFFFF
            self.copy = ((self.rand() & self.mask_copy) + 1) & 0xFFFF
            self.flaw = ((self.rand() & self.mask_flaw) + 1) & 0xFFFF

    def g16(self, off):
        return self.table[off] | (self.table[off + 1] << 8)

    def s16(self, off, v):
        self.table[off] = v & 0xFF
        self.table[off + 1] = (v >> 8) & 0xFF

    def vm_bytes(self):
        """The 26-byte VM variable block, laid out as in the ROM (wVM)."""
        def w(v):
            return bytes((v & 0xFF, (v >> 8) & 0xFF))
        return (w(self.rng) + w(self.cosmic) + w(self.copy) + w(self.flaw)
                + w(self.mask_cosmic) + w(self.mask_copy) + w(self.mask_flaw)
                + bytes((self.mut_on, self.cur, self.slice, self.npop))
                + w(self.free) + bytes((self.qhead, self.qtail))
                + self.total.to_bytes(4, "little"))

    # ----------------------------------------------------- memory manager
    def _mark(self, start, n, cls):
        soup = self.soup
        bits = cls << 5
        for a in range(start, start + n):
            soup[a] = (soup[a] & ~CLASS_MASK & 0xFF) | bits

    def _first_fit(self, size):
        soup = self.soup
        run = 0
        for a in range(SOUP_SIZE):
            if soup[a] & CLASS_MASK:
                run = 0
            else:
                run += 1
                if run == size:
                    return a - size + 1
        return None

    def _kill(self, v):
        b = v * REC
        t = self.table
        n = t[b + C_LEN]
        self._mark(self.g16(b + C_START), n, 0)
        self.free += n
        n = t[b + C_DLEN]
        if n:
            self._mark(self.g16(b + C_DSTART), n, 0)
            self.free += n
        t[b + C_FLAGS] = 0
        # remove from the reaper queue, keeping the order of the others:
        # everything above the victim slides down one place.
        q = self.queue
        pos = t[b + C_QPOS]
        while pos != self.qhead:
            up = (pos - 1) & 0xFF
            o = q[up]
            q[pos] = o
            t[o * REC + C_QPOS] = pos
            pos = up
        self.qhead = (self.qhead + 1) & 0xFF
        self.npop -= 1
        self.deaths += 1

    def _reap(self, me):
        """Kill the creature at the top of the reaper queue (never `me`)."""
        if self.npop == 0:
            return False
        v = self.queue[self.qhead]
        if v == me:
            if self.npop < 2:
                return False
            v = self.queue[(self.qhead + 1) & 0xFF]
        self._kill(v)
        return True

    def _alloc(self, size, me):
        while True:
            if self.free >= size + RESERVE:
                a = self._first_fit(size)
                if a is not None:
                    self._mark(a, size, size_class(size))
                    self.free -= size
                    return a
            if not self._reap(me):
                return None

    def _new_creature(self, start, n, gen, me):
        t = self.table
        if self.npop >= MAX_CREATURES:
            self._reap(me)
        slot = 0
        while t[slot * REC]:
            slot += 1
        b = slot * REC
        t[b:b + REC] = bytes(REC)
        t[b + C_FLAGS] = 1
        t[b + C_QPOS] = self.qtail
        self.queue[self.qtail] = slot
        self.qtail = (self.qtail + 1) & 0xFF
        self.s16(b + C_START, start)
        t[b + C_LEN] = n
        self.s16(b + C_IP, start)
        t[b + C_GEN] = gen
        self.npop += 1
        self.births += 1
        return slot

    def inject(self, genome=ANCESTOR):
        """Drop a fresh creature into the soup (boot, and the Start button)."""
        a = self._alloc(len(genome), 0xFF)
        if a is None:
            return None
        cls = size_class(len(genome)) << 5
        for i, op in enumerate(genome):
            self.soup[a + i] = (op & OP_MASK) | cls
        first = self.npop == 0
        slot = self._new_creature(a, len(genome), 0, 0xFF)
        if first:
            self.cur = slot
            self.slice = SLICE
        return slot

    # ------------------------------------------------------- interpreter
    def _error(self, b):
        t = self.table
        if t[b + C_ERR] != 255:
            t[b + C_ERR] += 1
        pos = t[b + C_QPOS]
        if pos != self.qhead:          # move one place up the reaper queue
            q = self.queue
            up = (pos - 1) & 0xFF
            other = q[up]
            q[up] = q[pos]
            q[pos] = other
            t[b + C_QPOS] = up
            t[other * REC + C_QPOS] = pos

    def _search(self, ip, tpl, fwd, bwd):
        """Return the address just after the nearest complementary
        template, or None.  Forward wins ties."""
        soup = self.soup
        L = len(tpl)
        kf = None
        if fwd:
            base = ip + L + 1
            for k in range(SEARCH_LIMIT):
                p = base + k
                for i in range(L):
                    if soup[(p + i) & ADDR_MASK] & OP_MASK != tpl[i]:
                        break
                else:
                    kf = k
                    break
        if bwd:
            lim = SEARCH_LIMIT if kf is None else kf
            base = ip - L
            for k in range(lim):
                p = base - k
                for i in range(L):
                    if soup[(p + i) & ADDR_MASK] & OP_MASK != tpl[i]:
                        break
                else:
                    return (p + L) & ADDR_MASK
        if kf is None:
            return None
        return (ip + L + 1 + kf + L) & ADDR_MASK

    def _push(self, b, v):
        t = self.table
        sp = (t[b + C_SP] + 1) & 3
        t[b + C_SP] = sp
        self.s16(b + C_STACK + 2 * sp, v)

    def _pop(self, b):
        t = self.table
        sp = t[b + C_SP]
        v = self.g16(b + C_STACK + 2 * sp)
        t[b + C_SP] = (sp - 1) & 3
        return v

    def _flawed(self, delta):
        if self.mut_on:
            self.flaw = (self.flaw - 1) & 0xFFFF
            if self.flaw == 0:
                delta += 1 if self.rand() & 1 else -1
                self.flaw = ((self.rand() & self.mask_flaw) + 1) & 0xFFFF
        return delta

    def step(self):
        """Execute exactly one Tierra instruction."""
        if self.npop == 0:
            return
        t = self.table
        soup = self.soup
        if self.slice == 0:
            # slicer: next living creature in slot order.  A creature that
            # has been given LAZY slices without dividing is reaped here
            # (Tierra's "lazy tolerance").
            c = self.cur
            while True:
                c += 1
                if c == MAX_CREATURES:
                    c = 0
                o = c * REC
                if t[o]:
                    t[o + C_IDLE] += 1
                    if t[o + C_IDLE] < LAZY:
                        break
                    self._kill(c)
                    if self.npop == 0:
                        return
            self.cur = c
            self.slice = SLICE
        b = self.cur * REC
        g16, s16 = self.g16, self.s16
        ip = g16(b + C_IP)
        op = soup[ip] & OP_MASK
        nip = ip + 1

        if op < 2:                                   # nop0 nop1
            pass
        elif op == 2:                                # not0
            t[b + C_CX] ^= 1
        elif op == 3:                                # shl
            s16(b + C_CX, g16(b + C_CX) << 1)
        elif op == 4:                                # zero
            s16(b + C_CX, 0)
        elif op == 5:                                # ifz
            if g16(b + C_CX):
                nip = ip + 2
        elif op == 6:                                # sub_ab
            s16(b + C_CX, g16(b + C_AX) - g16(b + C_BX))
        elif op == 7:                                # sub_ac
            s16(b + C_AX, g16(b + C_AX) - g16(b + C_CX))
        elif op == 8:                                # inc_a
            s16(b + C_AX, g16(b + C_AX) + self._flawed(1))
        elif op == 9:                                # inc_b
            s16(b + C_BX, g16(b + C_BX) + self._flawed(1))
        elif op == 10:                               # dec_c
            s16(b + C_CX, g16(b + C_CX) + self._flawed(-1))
        elif op == 11:                               # inc_c
            s16(b + C_CX, g16(b + C_CX) + self._flawed(1))
        elif op < 16:                                # push_ax..dx
            self._push(b, g16(b + C_AX + 2 * (op - 12)))
        elif op < 20:                                # pop_ax..dx
            s16(b + C_AX + 2 * (op - 16), self._pop(b))
        elif op == 23:                               # ret
            nip = self._pop(b)
        elif op == 24:                               # mov_cd
            s16(b + C_DX, g16(b + C_CX))
        elif op == 25:                               # mov_ab
            s16(b + C_BX, g16(b + C_AX))
        elif op == 26:                               # mov_iab
            dst = g16(b + C_AX) & ADDR_MASK
            s = g16(b + C_START)
            d = g16(b + C_DSTART)
            own = s <= dst < s + t[b + C_LEN]
            dau = d <= dst < d + t[b + C_DLEN]
            if own or dau:
                if dau and t[b + C_MOVED] != 255:
                    t[b + C_MOVED] += 1
                v = soup[g16(b + C_BX) & ADDR_MASK] & OP_MASK
                if self.mut_on:
                    self.copy = (self.copy - 1) & 0xFFFF
                    if self.copy == 0:
                        v = (v ^ BIT_TABLE[self.rand() & 7]) | MUT_FLAG
                        self.copy = ((self.rand() & self.mask_copy) + 1) & 0xFFFF
                soup[dst] = (soup[dst] & CLASS_MASK) | v
            else:
                self._error(b)
        elif op == 30:                               # mal
            size = g16(b + C_CX)
            if size < MIN_SIZE or size > MAX_SIZE:
                self._error(b)
            else:
                n = t[b + C_DLEN]
                if n:                                # drop an unused daughter
                    self._mark(g16(b + C_DSTART), n, 0)
                    self.free += n
                    t[b + C_DLEN] = 0
                a = self._alloc(size, self.cur)
                if a is None:
                    self._error(b)
                else:
                    s16(b + C_DSTART, a)
                    t[b + C_DLEN] = size
                    t[b + C_MOVED] = 0
                    s16(b + C_AX, a)
        elif op == 31:                               # divide
            n = t[b + C_DLEN]
            if n == 0 or t[b + C_MOVED] < n - (n >> 2):
                # no daughter, or less than 3/4 of it was written
                self._error(b)
            else:
                gen = t[b + C_GEN]
                self._new_creature(g16(b + C_DSTART), n, gen + (gen != 255), self.cur)
                t[b + C_DLEN] = 0
                t[b + C_IDLE] = 0
        else:                                        # template instructions
            tpl = []
            while len(tpl) < MAX_TEMPLATE:
                x = soup[(ip + 1 + len(tpl)) & ADDR_MASK] & OP_MASK
                if x > 1:
                    break
                tpl.append(x ^ 1)
            L = len(tpl)
            nip = ip + L + 1
            if op in (20, 21, 22):                   # jmp jmpb call
                if L == 0:
                    target = g16(b + C_AX) & ADDR_MASK
                else:
                    target = self._search(ip, tpl, op != 21, True)
                if target is None:
                    self._error(b)
                else:
                    if op == 22:
                        self._push(b, nip & ADDR_MASK)
                    nip = target
            else:                                    # adr adrb adrf
                target = None
                if L:
                    target = self._search(ip, tpl, op != 28, op != 29)
                if target is None:
                    self._error(b)
                else:
                    s16(b + C_AX, target)
                    s16(b + C_CX, L)

        s16(b + C_IP, nip & ADDR_MASK)
        self.slice -= 1
        self.total = (self.total + 1) & 0xFFFFFFFF
        if self.mut_on:
            self.cosmic = (self.cosmic - 1) & 0xFFFF
            if self.cosmic == 0:
                a = self.rand() & ADDR_MASK
                soup[a] = (soup[a] ^ BIT_TABLE[self.rand() & 7]) | MUT_FLAG
                self.cosmic = ((self.rand() & self.mask_cosmic) + 1) & 0xFFFF

    def run(self, n):
        step = self.step
        for _ in range(n):
            step()

    # ------------------------------------------------------------ queries
    def creatures(self):
        """List of dicts for the living creatures, in slot order."""
        out = []
        for i in range(MAX_CREATURES):
            b = i * REC
            if self.table[b]:
                s, n = self.g16(b + C_START), self.table[b + C_LEN]
                out.append(dict(slot=i, start=s, len=n, ip=self.g16(b + C_IP),
                                errors=self.table[b + C_ERR], gen=self.table[b + C_GEN],
                                genome=bytes(x & OP_MASK for x in self.soup[s:s + n])))
        return out

    def census(self):
        """(free, ancestor-like, parasite-like, other) creature counts."""
        c = [0, 0, 0, 0]
        for cr in self.creatures():
            c[size_class(cr["len"])] += 1
        return c

    def load(self, soup, table, queue, vm):
        """Adopt a state dumped from the ROM (WRAM or SRAM save)."""
        self.soup[:] = soup
        self.table[:] = table
        self.queue[:] = queue
        w = lambda o: vm[o] | (vm[o + 1] << 8)  # noqa: E731
        self.rng, self.cosmic, self.copy, self.flaw = w(0), w(2), w(4), w(6)
        self.mask_cosmic, self.mask_copy, self.mask_flaw = w(8), w(10), w(12)
        self.mut_on, self.cur, self.slice, self.npop = vm[14], vm[15], vm[16], vm[17]
        self.free, self.qhead, self.qtail = w(18), vm[20], vm[21]
        self.total = int.from_bytes(vm[22:26], "little")


def replication_test(genome, hosts=0, steps=60000):
    """Run `genome` alone (hosts=0) or next to `hosts` ancestors with
    mutations off; return how many daughters with the same genome exist at
    the end.  Used to tell a real parasite (0 alone, >0 with a host) from a
    small self-replicator or from junk."""
    t = Tierra(rate=0, inject=False)
    for _ in range(hosts):
        t.inject(ANCESTOR)
    t.inject(genome)
    for _ in range(hosts):
        t.inject(ANCESTOR)
    t.run(steps)
    return sum(1 for c in t.creatures() if c["genome"] == bytes(genome)) - 1


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=lambda s: int(s, 0), default=DEFAULT_SEED)
    ap.add_argument("--rate", type=int, default=2, choices=[0, 1, 2, 3])
    ap.add_argument("--steps", type=int, default=1_000_000)
    ap.add_argument("--report", type=int, default=100_000)
    a = ap.parse_args()
    t = Tierra(seed=a.seed, rate=a.rate)
    done = 0
    while done < a.steps:
        n = min(a.report, a.steps - done)
        t.run(n)
        done += n
        c = t.census()
        sizes = sorted({cr["len"] for cr in t.creatures()})
        print(f"{done:>9} instr  pop {t.npop:>2}  ancestor-like {c[1]:>2}  "
              f"parasite-like {c[2]:>2}  other {c[3]:>2}  free {t.free:>4}  sizes {sizes}")


if __name__ == "__main__":
    main()
