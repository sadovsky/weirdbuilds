#!/usr/bin/env python3
"""Measure the speed of 6502.sed: startup, per-instruction cost, whole programs."""
import os
import resource
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import ref6502  # noqa: E402
from vectors import ENV, ROOT, SED  # noqa: E402

CMD = [SED, "-nEf", os.path.join(ROOT, "6502.sed")]


def seconds(text, best_of=5):
    """Best user+system time of one run."""
    best = 1e9
    for _ in range(best_of):
        a = resource.getrusage(resource.RUSAGE_CHILDREN)
        subprocess.run(CMD, input=text, text=True, env=ENV, stdout=subprocess.DEVNULL)
        b = resource.getrusage(resource.RUSAGE_CHILDREN)
        best = min(best, b.ru_utime + b.ru_stime - a.ru_utime - a.ru_stime)
    return best


def loop(body, copies=8, turns=4):
    """`body` 8 times over, 255 times 4 times over, then a halt."""
    code = [0xA0, turns, 0xA2, 0xFF] + body * copies + [0xCA, 0xD0]
    code += [(3 - len(code)) & 255, 0x88, 0xD0]
    code += [(1 - len(code)) & 255, 0xF0, 0xFE]
    return "0400: " + " ".join(f"{b:02X}" for b in code) + "\n0400R\n"


print(f"startup {seconds('') * 1000:.0f} ms")
empty = seconds(loop([]))
for name, body in (("NOP", "EA"), ("LDA #", "A9 12"), ("LDA zp", "A5 12"),
                   ("LDA abs", "AD 00 04"), ("LDA abs,X", "BD 00 04"),
                   ("LDA (zp),Y", "B1 12"), ("STA zp", "85 12"), ("ADC #", "69 01"),
                   ("AND #", "29 0F"), ("CMP #", "C9 01"), ("INC zp", "E6 12"),
                   ("PHA", "48"), ("ROL A", "2A")):
    t = seconds(loop([int(b, 16) for b in body.split()]), 3) - empty
    print(f"  {name:11}{t / 255 / 8 / 4 * 1e6:6.0f} us")

if len(sys.argv) > 1:                       # e.g. build/wozmon.woz, with typed lines
    image = "".join(open(f).read() for f in sys.argv[1:])
    for keys in ("300.307\n", "FF00.FF7F\n"):
        mem, pc = ref6502.load(sys.argv[1])
        cpu = ref6502.CPU(mem, keys.replace("\n", "\r"))
        cpu.pc = mem[0xFFFC] | mem[0xFFFD] << 8
        n = 0
        try:
            while True:
                cpu.step()
                n += 1
        except ref6502.Halt:
            pass
        t0 = seconds(image)
        t = seconds(image + "R\n" + keys)
        print(f"{keys.strip():10} {n:6} instructions "
              f"{(t - t0) * 1000:6.0f} ms  {n / (t - t0):8.0f}/s   (load {t0 * 1000:.0f} ms)")
