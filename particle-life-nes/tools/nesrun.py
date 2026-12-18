"""Helpers for running the ROM in cynes, a headless cycle-accurate NES
emulator (pip install cynes). Used by the picture tests and for screenshots.

    python3 tools/nesrun.py --frames 600 --shot docs/screenshot.png [--overlay]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import romlib


class Console:
    def __init__(self):
        from cynes import NES
        self.nes = NES(romlib.ROM_PATH)
        self.sym = romlib.symbols()
        self.frame = None
        # reset clears RAM (including the dbg_stop hook), so boot first
        for _ in range(10):
            self.step()
            if self.v16("nmi_count"):
                break

    def step(self, n=1, pad=0):
        self.nes.controller = pad
        for _ in range(n):
            self.frame = self.nes.step()
        return self.frame

    def press(self, pad, hold=2, release=2, held=0):
        """Tap `pad` while keeping `held` down."""
        self.step(hold, pad | held)
        self.step(release, held)

    def peek(self, a):
        return self.nes[a]

    def poke(self, a, v):
        self.nes[a] = v & 0xFF

    def peek16(self, a):
        return self.nes[a] | (self.nes[a + 1] << 8)

    def ram(self, a, n):
        return bytes(self.nes[a + i] for i in range(n))

    def v(self, name):
        return self.nes[self.sym[name]]

    def v16(self, name):
        return self.peek16(self.sym[name])

    def park_at(self, tick, max_frames=4000):
        """Run until the main loop is parked at the start of tick `tick`
        (ticks 1..tick-1 done, RAM stable). Uses the dbg_stop hook."""
        s = self.sym
        self.poke(s["dbg_stop"], tick & 0xFF)
        self.poke(s["dbg_stop"] + 1, tick >> 8)
        for _ in range(max_frames):
            self.step(1, self.nes.controller)
            if self.v16("tick_count") == tick:
                self.step(1, self.nes.controller)
                return
        raise RuntimeError("tick %d not reached" % tick)

    def unpark(self):
        self.poke(self.sym["dbg_stop"], 0)
        self.poke(self.sym["dbg_stop"] + 1, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=600)
    ap.add_argument("--mode", type=int, default=1)
    ap.add_argument("--overlay", action="store_true")
    ap.add_argument("--shot", required=True)
    a = ap.parse_args()
    from PIL import Image
    c = Console()
    while c.v("mode") != a.mode:
        c.press(romlib.BTN["UP"] if c.v("mode") < a.mode else romlib.BTN["DOWN"])
    c.step(a.frames)
    if a.overlay:
        c.press(romlib.BTN["SELECT"])
        c.step(20)
    Image.fromarray(c.frame).resize((512, 480), Image.NEAREST).save(a.shot)
    print("N=%d ticks=%d frames=%d lag=%d physics=%d Hz" % (
        c.v("nparts"), c.v16("tick_count"), c.v16("nmi_count"), c.v("lag_count"), c.v("hz")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
