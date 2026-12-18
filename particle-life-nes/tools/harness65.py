"""Cycle-counting test harness on py65 (a 6502 CPU emulator).

It runs the real PRG with stubbed PPU/APU/controller registers and fires an
NMI every 29,780.5 CPU cycles. It is used for what a CPU-only model can
answer exactly: how many cycles each piece of code takes, and what is in RAM.
It does NOT render anything; picture tests use the cynes emulator instead
(tools/nesrun.py).

Stubs:  $2002 reads $80 (vblank) so the boot wait falls through
        $2006/$2007 writes are logged into a fake VRAM (nametable, palette)
        $4014 write (OAM DMA) costs 513 cycles (+1 on an odd cycle) and copies the shadow
        $4016 standard controller shift register
"""
import os
import sys

from py65.devices.mpu6502 import MPU

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib

FRAME2 = 59561          # two NTSC frames = 59,561 CPU cycles (29,780.5 each)


class Mem(list):
    """64 KB of memory; I/O is intercepted only in $2000-$401F (RAM stays fast)."""

    def bind(self, h):
        self.h = h

    def __getitem__(self, a):
        if 0x2000 <= a < 0x4020:
            return self.h.io_read(a)
        return list.__getitem__(self, a)

    def __setitem__(self, a, v):
        if 0x2000 <= a < 0x4020:
            self.h.io_write(a, v)
        elif a < 0x8000:
            list.__setitem__(self, a, v)


class Harness:
    def __init__(self):
        self.sym = romlib.symbols()
        mem = Mem([0] * 0x10000)
        prg = romlib.prg_bytes()
        for i, b in enumerate(prg):
            list.__setitem__(mem, 0x8000 + i, b)
        mem.bind(self)
        self.mem = mem
        self.vram = {}
        self.vaddr = 0
        self.vlatch = 0
        self.ppuctrl = 0
        self.oam = [0] * 256
        self.pad = 0
        self.pad_shift = 0
        self.strobe = 0
        self.dma_count = 0
        self.frames = 0
        self.nmi_cycles = []        # duration of each NMI handler
        self.watch = {}             # pc -> callback(harness)
        self.mpu = MPU(memory=mem, pc=None)
        self.next_nmi2 = FRAME2     # in half-cycles... kept as cycles*2
        self._in_nmi_start = None

    # ---- I/O stubs --------------------------------------------------------
    def io_read(self, a):
        if a < 0x4000:
            a = 0x2000 + (a & 7)
        if a == 0x2002:
            self.vlatch = 0
            return 0x80
        if a == 0x4016:
            if self.strobe:
                return 0x40 | (self.pad >> 7)
            bit = (self.pad_shift >> 7) & 1
            self.pad_shift = ((self.pad_shift << 1) | 1) & 0xFF
            return 0x40 | bit
        return 0

    def io_write(self, a, v):
        if a < 0x4000:
            a = 0x2000 + (a & 7)
        if a == 0x2000:
            self.ppuctrl = v
        elif a == 0x2006:
            if self.vlatch == 0:
                self.vaddr = (self.vaddr & 0x00FF) | ((v & 0x3F) << 8)
            else:
                self.vaddr = (self.vaddr & 0xFF00) | v
            self.vlatch ^= 1
        elif a == 0x2007:
            self.vram[self.vaddr] = v
            self.vaddr = (self.vaddr + (32 if self.ppuctrl & 4 else 1)) & 0x3FFF
        elif a == 0x4014:
            base = v << 8
            self.oam = [list.__getitem__(self.mem, base + i) for i in range(256)]
            self.mpu.processorCycles += 513 + (self.mpu.processorCycles & 1)
            self.dma_count += 1
        elif a == 0x4016:
            self.strobe = v & 1
            if self.strobe:
                self.pad_shift = self.pad

    # ---- running ------------------------------------------------------------
    @property
    def cycles(self):
        return self.mpu.processorCycles

    def peek(self, a):
        return list.__getitem__(self.mem, a)

    def poke(self, a, v):
        list.__setitem__(self.mem, a, v & 0xFF)

    def peek16(self, a):
        return self.peek(a) | (self.peek(a + 1) << 8)

    def ram(self, a, n):
        return bytes(list.__getitem__(self.mem, slice(a, a + n)))

    def step(self):
        mpu = self.mpu
        if mpu.processorCycles * 2 >= self.next_nmi2:
            self.next_nmi2 += FRAME2
            self.frames += 1
            if self.ppuctrl & 0x80:
                self._in_nmi_start = mpu.processorCycles
                self._nmi_sp = mpu.sp
                mpu.nmi()
        cb = self.watch.get(mpu.pc)
        if cb is not None:
            cb(self)
        if self._in_nmi_start is not None and self.peek(mpu.pc) == 0x40 \
                and mpu.sp == self._nmi_sp - 3:
            # RTI of the NMI handler: 6 more cycles
            self.nmi_cycles.append(mpu.processorCycles + 6 - self._in_nmi_start)
            self._in_nmi_start = None
        mpu.step()

    def run_until_pc(self, pc, max_cycles=10_000_000):
        end = self.cycles + max_cycles
        while self.mpu.pc != pc:
            self.step()
            if self.cycles > end:
                raise RuntimeError("pc $%04X not reached" % pc)

    def run_frames(self, n):
        target = self.frames + n
        while self.frames < target:
            self.step()

    def run_ticks(self, n):
        """Run until the main loop has finished n more ticks (parked at tick_end)."""
        te = self.sym["tick_end"]
        for _ in range(n):
            if self.mpu.pc == te:
                self.step()
            self.run_until_pc(te)

    def tick_count(self):
        return self.peek16(self.sym["tick_count"])
