"""The same ROMs on a different 6502: the Python one from ../sed-6502.

It shares no code with nesrun, so the output and the exact number of
instructions agreeing means neither the core nor the ports are fooling us.
"""
import os
import random
import re
import subprocess
import sys

import pytest
from asm import OPS, assemble
from conftest import ROOT, SAMPLES, TOOLS

sys.path.append(os.path.join(ROOT, "..", "sed-6502", "tools"))
ref6502 = pytest.importorskip("ref6502")


class Nes(ref6502.CPU):
    def __init__(self, image, data):
        super().__init__(apple1=False)
        self.m[0xC000:] = image[16:]
        self.pc = self.m[0xFFFC] | self.m[0xFFFD] << 8
        self.data, self.at, self.out, self.status, self.count = data, 0, bytearray(), None, 0

    def rd(self, a):
        if a == 0x4020:
            self.at += 1
            return self.data[self.at - 1]
        if a == 0x4021:
            return (self.at < len(self.data)) << 7
        return super().rd(a)

    def wr(self, a, v):
        if a == 0x4020:
            self.out.append(v)
        elif a == 0x4022:
            self.status = v
        else:
            super().wr(a, v)

    def run(self):
        try:
            while True:
                self.count += 1
                self.step()
        except ref6502.Halt as why:
            assert str(why) == "jump to self"
        return self


@pytest.mark.parametrize("tool", TOOLS)
@pytest.mark.parametrize("name", ["empty", "every byte between blanks", "utf-8", "source code"])
def test_same_output_and_instruction_count(nesrun, roms, tool, name):
    with open(roms[tool], "rb") as f:
        ref = Nes(f.read(), SAMPLES[name]).run()
    r = subprocess.run([nesrun, "-t", roms[tool]], input=SAMPLES[name], capture_output=True)
    assert (r.returncode, r.stdout) == (ref.status, bytes(ref.out))
    assert int(re.search(rb"(\d+) instructions", r.stderr)[1]) == ref.count


def test_both_know_the_same_opcodes():
    ours = {c: (n, m) for n, modes in OPS.items() for m, c in modes.items()}
    ours[0] = ref6502.OP[0]                  # BRK: a matter of taste
    assert ours == ref6502.OP


def test_decimal_of_any_64_bit_number():
    image, names, _ = assemble(os.path.join(ROOT, "src", "wc.s"))
    r = random.Random(6502)
    numbers = [0, 9, 10, 99, 2**16, 2**32, 10**19, 2**64 - 1]
    for n in numbers + [r.getrandbits(r.randint(1, 64)) for _ in range(12)]:
        cpu = Nes(image, b"")
        cpu.m[names["lines"]:names["lines"] + 8] = n.to_bytes(8, "little")
        cpu.x, cpu.pc = names["lines"], names["digits"]
        cpu.push(0xFE)                       # return to a JMP * at $FF00
        cpu.push(0xFF)
        cpu.m[0xFF00:0xFF03] = b"\x4c\x00\xff"
        cpu.run()
        length = cpu.m[names["len"]]
        text = bytes(cpu.m[names["buf"]:names["buf"] + length])[::-1]
        assert text == str(n).encode()
