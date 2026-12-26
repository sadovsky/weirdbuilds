"""Run by test_rom.py in a process of its own: pal_and_mash.py core. A PAL console, then 40 s of mashing."""
import random
import sys
from harness import Machine, ROM, SYM, D

core = sys.argv[1]
rom = bytearray(ROM)
rom[0x7FD9] = 2                                             # Europe: the emulator becomes a 50 Hz console
m = Machine(bytes(rom), core)
assert 49 < m.fps < 51, m.fps
m.run(100)
skips = m.mem(2)[SYM["skips"]]
a, t = m.word("lines"), m.samples()
m.run(500)
rows, due = m.word("lines") - a, (m.samples() - t) / (D + 3)
assert abs(rows - due) < 2 and m.mem(2)[SYM["skips"]] == skips, (rows, due)
shown = m.mem(2)[SYM["qhead"]] - m.mem(2)[SYM["qtail"]] & 255
assert shown <= 2, "lines pile up"
rng = random.Random(1)
for _ in range(400):
    m.run(rng.randrange(1, 6), *rng.sample(["A", "B", "X", "Y", "L", "R", "START", "SELECT", "UP", "DOWN", "LEFT", "RIGHT"], rng.randrange(3)))
a = m.word("lines")
m.run(100)
assert m.word("lines") - a > 110, "stopped"
assert abs(m.sound().astype(int)).max() <= 7168
print("ok")
