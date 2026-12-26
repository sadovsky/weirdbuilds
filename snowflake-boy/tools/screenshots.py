#!/usr/bin/env python3
"""Regenerate docs/ from the ROM running in PyBoy: growth.gif, the stills and
the gallery of crystals."""
import os
import sys
import warnings

from PIL import Image

warnings.filterwarnings("ignore")
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from harness import Machine  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
GALLERY = [0x002, 0x00C, 0x02A, 0x049, 0x0B1, 0x103, 0x12E, 0x1FF]


def save(img, name, scale=3):
    img.resize((img.width * scale, img.height * scale), 0).save(os.path.join(DOCS, name), optimize=True)
    print("wrote docs/" + name)


def main():
    os.makedirs(DOCS, exist_ok=True)
    m = Machine(cgb=True, auto=False)
    m.tick(300)
    save(m.image(), "title.png")
    m.close()

    m = Machine(cgb=False, mask=1, delay=4)
    m.generation(31)
    save(m.image(), "finished_dmg.png")
    m.close()

    m = Machine(cgb=True, mask=1, delay=14)
    frames = []
    for g in range(32):
        m.generation(g)
        frames.append(m.image())
        if g in (7, 17):
            save(frames[-1], f"generation_{g:02d}.png")
    save(frames[-1], "finished.png")
    m.close()
    frames = [f.resize((320, 288), 0) for f in frames]
    frames[0].save(os.path.join(DOCS, "growth.gif"), save_all=True, append_images=frames[1:],
                   duration=[260] * 31 + [3000], loop=0, optimize=True)
    print("wrote docs/growth.gif")

    sheet = Image.new("RGB", (4 * 160, 2 * 144))
    for i, mask in enumerate(GALLERY):
        m = Machine(cgb=True, mask=mask, delay=1)
        m.until(lambda: m.byte("hDone"))
        sheet.paste(m.image(), (i % 4 * 160, i // 4 * 144))
        m.close()
    save(sheet, "gallery.png", 2)


if __name__ == "__main__":
    main()
