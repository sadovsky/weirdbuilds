#!/usr/bin/env python3
"""Regenerate docs/ from the ROM running in PyBoy: recall.gif, the stills and
the sheet of outlines with what became of them."""
import os
import sys
import warnings

from PIL import Image

warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from harness import SETTLED, Machine  # noqa: E402
import sketches  # noqa: E402
import sprites  # noqa: E402

DOCS = os.path.join(ROOT, "docs")


def save(img, name, scale=3):
    img.resize((img.width * scale, img.height * scale), 0).save(os.path.join(DOCS, name), optimize=True)
    print("wrote docs/" + name)


class Film:
    def __init__(self, m):
        self.m, self.frames, self.times = m, [], []

    def shoot(self, ms):
        self.frames.append(self.m.pb.screen.image.convert("RGB").resize((320, 288), 0))
        self.times.append(ms)

    def run(self, ticks, every, ms):
        for i in range(ticks):
            self.m.tick(1, render=True)
            if i % every == every - 1:
                self.shoot(ms)

    def draw(self, x):
        """Draw with the buttons, every other row from right to left."""
        m = self.m
        for y in range(12):
            cells = [c for c in range(12) if x[12 * y + c]]
            for c in cells if m.byte("hX") < 6 else reversed(cells):
                for var, more, less, want in (("hY", "down", "up", y), ("hX", "right", "left", c)):
                    while m.byte(var) != want:
                        m.press(more if m.byte(var) < want else less, 2, 1)
                m.press("a", 2, 1)
                m.tick(1, render=True)
                self.shoot(50)

    def recall(self):
        self.m.press("start", 1, 0)
        while self.m.byte("hMode") != SETTLED:
            self.run(4, 4, 70)
        self.run(8, 8, 2600)

    def write(self, name):
        strip = Image.new("RGB", (320, 288 * 8))         # one palette for the whole film
        for i in range(8):
            strip.paste(self.frames[(len(self.frames) - 1) * i // 7], (0, 288 * i))
        same = strip.quantize(32)
        out = [f.quantize(palette=same, dither=0) for f in self.frames]
        out[0].save(os.path.join(DOCS, name), save_all=True, append_images=out[1:],
                    duration=self.times, loop=0, optimize=True)
        print("wrote docs/" + name)


def main():
    os.makedirs(DOCS, exist_ok=True)
    m = Machine(cgb=True, auto=False, speed=4)
    m.booted()
    m.tick(30)
    save(m.image(), "title.png")
    m.press("start")
    film = Film(m)
    film.draw(sketches.bits("CAT"))
    film.run(8, 8, 700)
    save(m.image(), "drawn.png")
    film.recall()
    save(m.image(), "remembered.png")
    m.press("select")
    m.tick(40)
    m.press("select", 1, 0)
    film.run(40, 4, 50)
    film.run(8, 8, 900)
    film.recall()
    film.write("recall.gif")
    m.close()

    m = Machine(cgb=False, drawing=sketches.bits("BOAT"), speed=4)
    m.booted()
    m.until(lambda: m.byte("hSteps") == 14)
    save(m.image(), "halfway_dmg.png")
    m.close()

    board = (8, 16, 104, 112)
    sheet = Image.new("RGB", (6 * 104 + 8, 428), (120, 116, 128))
    for i, name in enumerate(sprites.NAMES):
        x, y = 8 + i % 6 * 104, 8 + i // 6 * 216
        m = Machine(cgb=True, auto=False)
        m.booted()
        m.press("start")
        Film(m).draw(sketches.bits(name))
        m.until(lambda: m.byte("hClock") & 0x3F < 4)     # while the cursor blinks off
        sheet.paste(m.image().crop(board), (x, y))
        m.press("start", 1, 0)
        m.until(lambda: m.byte("hMode") == SETTLED)
        m.tick(4)
        assert m.byte("hFound") == i
        sheet.paste(m.image().crop(board), (x, y + 100))
        m.close()
    save(sheet, "outlines.png", 2)


if __name__ == "__main__":
    main()
