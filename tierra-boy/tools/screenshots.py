#!/usr/bin/env python3
"""Regenerate the screenshots in docs/ from the ROM running in PyBoy."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from harness import Machine  # noqa: E402

DOCS = os.path.join(ROOT, "docs")


def shot(m, name):
    m.tick(2, render=True)
    img = m.pb.screen.image.convert("RGB")
    img = img.resize((img.width * 3, img.height * 3), 0)
    img.save(os.path.join(DOCS, name))
    print("wrote docs/" + name)


def main():
    os.makedirs(DOCS, exist_ok=True)
    m = Machine(cgb=True, auto=False)
    m.tick(150)
    shot(m, "title_cgb.png")
    m.close()
    for cgb, tag in ((True, "cgb"), (False, "dmg")):
        m = Machine(cgb=cgb, seed=0xACE1, rate=2, limit=300_000)
        m.run_until_done()
        m.tick(130)
        shot(m, f"ancestors_{tag}.png")
        m.close()
        m = Machine(cgb=cgb, seed=0xACE1, rate=2, limit=3_200_000)
        m.run_until_done()
        m.tick(130)
        shot(m, f"parasites_{tag}.png")
        if cgb:
            m.poke("wCurX", [8])            # cursor onto a 45-instruction parasite
            m.poke("wCurY", [0])
            m.press("a")
            m.tick(20)
            shot(m, "inspector_cgb.png")
        m.close()


if __name__ == "__main__":
    main()
