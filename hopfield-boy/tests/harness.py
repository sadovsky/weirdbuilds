"""Drive the ROM in PyBoy and read its state back."""
import io
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
ROM = os.path.join(ROOT, "build", "hopfield.gb")
SYM = os.path.join(ROOT, "build", "hopfield.sym")
DRAW, RECALL, SETTLED = 0, 1, 2


def build():
    subprocess.run(["make", "-s", "-C", ROOT], check=True)


def symbols():
    syms = {}
    with open(SYM) as f:
        for line in f:
            part = line.split(";")[0].split()
            if len(part) == 2:
                syms[part[1]] = int(part[0].split(":")[1], 16)
    return syms


def packed(x):
    return bytes(int("".join(str(int(v)) for v in x[i:i + 8]), 2) for i in range(0, 144, 8))


def patched(auto=True, drawing=None, speed=1):
    """The ROM with its Config bytes changed, as bytes."""
    s = symbols()
    rom = bytearray(open(ROM, "rb").read())
    rom[s["CfgAuto"]] = int(auto)
    rom[s["CfgSpeed"]] = speed
    if drawing is not None:
        rom[s["CfgBits"]:s["CfgBits"] + 18] = packed(drawing)
    return bytes(rom)


class Machine:
    def __init__(self, cgb=False, **config):
        from pyboy import PyBoy
        self.sym = symbols()
        self.pb = PyBoy(io.BytesIO(patched(**config)), window="null", cgb=cgb,
                        sound_emulated=False, log_level="ERROR")
        self.pb.set_emulation_speed(0)
        self.frames = 0

    def tick(self, n=1, render=False):
        for _ in range(n):
            self.pb.tick(1, render)
        self.frames += n

    def byte(self, name):
        return self.pb.memory[self.sym[name]]

    def mem(self, name, n):
        a = self.sym[name]
        return bytes(self.pb.memory[a:a + n]) if n else b""

    def until(self, test, limit=6000):
        start = self.frames
        while not test():
            self.tick()
            if self.frames - start > limit:
                raise TimeoutError("the ROM did not get there")

    def booted(self):
        self.until(lambda: 144 <= self.byte("hWorstLY") < 154 and self.byte("hClock") > 2)

    def settled(self):
        self.booted()
        self.until(lambda: self.byte("hMode") == SETTLED)

    def press(self, button, frames=3, wait=3):
        self.pb.button_press(button)
        self.tick(frames)
        self.pb.button_release(button)
        self.tick(wait)

    def neurons(self):
        return list(self.mem("wX", 144))

    def fields(self):
        lo, hi = self.mem("wFieldLo", 144), self.mem("wFieldHi", 144)
        return [int.from_bytes(bytes(p), "little", signed=True) for p in zip(lo, hi)]

    def energy(self):
        return int.from_bytes(self.mem("hEnergy", 2), "little", signed=True)

    def trace(self):
        return list(self.mem("wTrace", self.byte("hSteps")))

    def again(self, drawing, cgb=False):
        """Remember another drawing.  Starts the program over as the boot ROM
        does, but without running the boot ROM, which takes six seconds."""
        for i, b in enumerate(packed(drawing)):
            self.pb.memory[0, self.sym["CfgBits"] + i] = b
        self.pb.register_file.A = 0x11 if cgb else 0x01
        self.pb.register_file.PC = self.sym["Start"]
        self.tick()
        self.settled()

    def image(self):
        self.tick(2, render=True)
        return self.pb.screen.image.convert("RGB")

    def close(self):
        self.pb.stop(save=False)
