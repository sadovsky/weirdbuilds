"""Drive the ROM in PyBoy and read its state back."""
import io
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
ROM = os.path.join(ROOT, "build", "snowflake.gb")
SYM = os.path.join(ROOT, "build", "snowflake.sym")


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


def patched(auto=True, mask=1, delay=1, stay=True):
    """The ROM with its Config bytes changed, as bytes."""
    s = symbols()
    rom = bytearray(open(ROM, "rb").read())
    rom[s["CfgAuto"]] = int(auto)
    rom[s["CfgMask"]] = mask & 255
    rom[s["CfgMask"] + 1] = mask >> 8
    rom[s["CfgDelay"]] = delay
    rom[s["CfgStay"]] = int(stay)
    return bytes(rom)


class Machine:
    def __init__(self, cgb=False, rom=None, **config):
        from pyboy import PyBoy
        self.sym = symbols()
        data = rom if rom is not None else patched(**config)
        self.pb = PyBoy(io.BytesIO(data), window="null", cgb=cgb,
                        sound_emulated=False, log_level="ERROR")
        self.pb.set_emulation_speed(0)
        self.frames = 0

    def tick(self, n=1, render=False):
        for _ in range(n):
            self.pb.tick(1, render)
        self.frames += n

    def byte(self, name):
        return self.pb.memory[self.sym[name]]

    def mem(self, addr, n):
        return bytes(self.pb.memory[addr:addr + n])

    def until(self, test, limit=3000):
        start = self.frames
        while not test():
            self.tick()
            if self.frames - start > limit:
                raise TimeoutError("the ROM did not get there")

    def generation(self, g):
        """Run until generation g is completely on screen."""
        self.until(lambda: self.byte("hWorstLY") >= 144)    # past the boot ROM
        self.until(lambda: self.byte("hDrawn") == g and self.byte("hGen") == g)

    def press(self, button, frames=3, wait=3):
        self.pb.button_press(button)
        self.tick(frames)
        self.pb.button_release(button)
        self.tick(wait)

    def cells(self):
        return self.mem(self.sym["wCells"], 64 * 64)

    def image(self):
        self.tick(2, render=True)
        return self.pb.screen.image.convert("RGB")

    def close(self):
        self.pb.stop(save=False)
