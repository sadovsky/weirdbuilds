"""Drive the ROM in PyBoy and read its state back."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
ROM = os.path.join(ROOT, "build", "tierra.gbc")
SYM = os.path.join(ROOT, "build", "tierra.sym")

from pyboy import PyBoy  # noqa: E402


def build():
    subprocess.run(["make", "-s", "-C", ROOT], check=True)


def symbols():
    syms = {}
    with open(SYM) as f:
        for line in f:
            line = line.split(";")[0].strip()
            if not line:
                continue
            addr, name = line.split()
            syms[name] = int(addr.split(":")[1], 16)
    return syms


class Machine:
    """A ROM instance with the Config block patched.

    auto=True skips the title screen.  limit=N makes the ROM stop (paused,
    hDone=1) after exactly N Tierra instructions.
    """

    def __init__(self, cgb=True, auto=True, seed=0xACE1, rate=0, limit=None,
                 turbo=False, static=False, ram_file=None):
        build()
        self.sym = symbols()
        rom = bytearray(open(ROM, "rb").read())
        s = self.sym
        rom[s["CfgAuto"]] = int(auto)
        rom[s["CfgSeed"]:s["CfgSeed"] + 2] = struct.pack("<H", seed)
        rom[s["CfgRate"]] = rate
        rom[s["CfgLimitOn"]] = int(limit is not None)
        rom[s["CfgLimit"]:s["CfgLimit"] + 4] = struct.pack("<I", limit or 0)
        rom[s["CfgTurbo"]] = int(turbo)
        rom[s["CfgStatic"]] = int(static)
        self.dir = tempfile.mkdtemp(prefix="tierra-boy-")
        self.path = os.path.join(self.dir, "tierra.gbc")
        with open(self.path, "wb") as f:
            f.write(rom)
        self.cgb = cgb
        self.pb = PyBoy(self.path, window="null", cgb=cgb, sound_emulated=False,
                        ram_file=ram_file, log_level="ERROR")
        self.pb.set_emulation_speed(0)
        self.frames = 0

    # ---------------------------------------------------------- running
    def tick(self, n=1, render=False):
        for _ in range(n):
            self.pb.tick(1, render)
        self.frames += n

    def run_until_done(self, max_frames=200_000):
        m, done = self.pb.memory, self.sym["hDone"]
        start = self.frames
        while not m[done]:
            self.tick(1)
            if self.frames - start > max_frames:
                raise TimeoutError("ROM did not reach its instruction limit")
        return self.frames - start

    def step(self, n=1):
        """Run exactly n more instructions (the ROM must be stopped)."""
        m, s = self.pb.memory, self.sym
        total = self.total()
        for i, b in enumerate(struct.pack("<I", (total + n) & 0xFFFFFFFF)):
            m[s["wLimit"] + i] = b
        m[s["wLimitOn"]] = 1
        m[s["hDone"]] = 0
        m[s["hPaused"]] = 0
        self.run_until_done(2000)

    def press(self, button, frames=3, wait=3):
        self.pb.button_press(button)
        self.tick(frames)
        self.pb.button_release(button)
        self.tick(wait)

    # ------------------------------------------------------------ state
    def mem(self, name, n):
        a = self.sym[name]
        return bytes(self.pb.memory[a:a + n])

    def poke(self, name, data, offset=0):
        a = self.sym[name] + offset
        for i, b in enumerate(data):
            self.pb.memory[a + i] = b
        if name == "wSoup":
            # the ROM remembers jmp targets; soup edits from outside must
            # drop them (the ROM does this itself for its own writes)
            self.poke("sJCKey", bytes(64))
            self.poke("sNCKey", bytes(64))

    def load_state(self, ref):
        """Copy a reference Tierra's whole state into the (stopped) ROM."""
        self.poke("wSoup", ref.soup)
        self.poke("wTable", ref.table)
        self.poke("wQueue", ref.queue)
        self.poke("wVM", ref.vm_bytes())
        self.poke("wHint", struct.pack("<H", self.sym["wSoup"]))  # allocator hint: rescan

    def soup(self):
        return self.mem("wSoup", 4096)

    def table(self):
        return self.mem("wTable", 96 * 32)

    def queue(self):
        return self.mem("wQueue", 256)

    def vm(self):
        return self.mem("wVM", self.sym["wVMEnd"] - self.sym["wVM"])

    def total(self):
        return int.from_bytes(self.mem("wTotal", 4), "little")

    def screenshot(self, path):
        self.tick(2, render=True)
        self.pb.screen.image.save(path)

    def cart_ram(self):
        """The 32 KB of cartridge RAM (what a .sav/.ram file holds)."""
        import io
        buf = io.BytesIO()
        self.pb.stop(save=True, ram_file=buf)
        self.stopped = True
        return buf.getvalue()

    def close(self):
        if not getattr(self, "stopped", False):
            self.pb.stop(save=False)
        shutil.rmtree(self.dir, ignore_errors=True)


def diff(ref, m):
    """Names of the state blocks that differ between a reference Tierra and
    a Machine (empty list = bit-exact)."""
    bad = []
    if bytes(ref.soup) != m.soup():
        bad.append("soup")
    if bytes(ref.table) != m.table():
        bad.append("table")
    if bytes(ref.queue) != m.queue():
        bad.append("queue")
    if ref.vm_bytes() != m.vm():
        bad.append("vm")
    return bad
