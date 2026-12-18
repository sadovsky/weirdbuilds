"""Milestone 2 and the display half of milestone 5: the 2x2-pixel soup
picture, through the DMG dirty-tile path and the CGB HBlank-DMA path."""
import numpy as np
import pytest

from harness import Machine
from tierra_ref import Tierra


def expected_tiles(soup):
    """What VRAM $8800-$97FF must hold for a soup: 256 tiles of 4x4 cells,
    each cell 2x2 pixels, colour = size class (bits 5-6)."""
    out = bytearray()
    for t in range(256):
        tx, ty = t & 15, t >> 4
        for r in range(4):
            lo = hi = 0
            for c in range(4):
                cls = (soup[(ty * 4 + r) * 64 + tx * 4 + c] >> 5) & 3
                lo = (lo << 2) | (3 if cls & 1 else 0)
                hi = (hi << 2) | (3 if cls & 2 else 0)
            out += bytes((lo, hi, lo, hi))
    return bytes(out)


def vram_tiles(m):
    return bytes(m.pb.memory[0x8800:0x9800])


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb-hdma", "dmg-queue"])
def test_m2_static_random_soup(cgb):
    m = Machine(cgb=cgb, seed=0x5EED, static=True)
    try:
        m.run_until_done()
        m.tick(90 if not cgb else 20)
        r = Tierra(seed=0x5EED, rate=0, inject=False)
        noise = bytes(r.rand() & 0xFF for _ in range(4096))
        assert m.soup() == noise
        assert vram_tiles(m) == expected_tiles(noise)
        # tile map: soup tile T is BG tile T ^ $80, 16 x 16
        for row in range(16):
            got = bytes(m.pb.memory[0x9800 + 32 * row:0x9800 + 32 * row + 16])
            assert got == bytes(((row * 16 + col) ^ 0x80) for col in range(16))
    finally:
        m.close()


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb-hdma", "dmg-queue"])
def test_picture_follows_a_living_soup(cgb):
    m = Machine(cgb=cgb, seed=7, rate=3, limit=250_000)
    try:
        m.run_until_done()
        m.tick(90 if not cgb else 20)
        soup = m.soup()
        assert vram_tiles(m) == expected_tiles(soup)
        # and the pixels: every soup cell is a 2x2 block of one colour per class
        m.tick(2, render=True)
        img = np.asarray(m.pb.screen.image.convert("RGB"))[:128, :128]
        cls = np.array([(b >> 5) & 3 for b in soup]).reshape(64, 64)
        colours = {}
        wrong = 0
        for y in range(64):
            for x in range(64):
                px = tuple(int(v) for v in img[2 * y + 1, 2 * x + 1])
                if colours.setdefault(cls[y, x], px) != px:
                    wrong += 1
        assert len(set(colours.values())) == len(colours)       # classes are told apart
        assert wrong <= 12                                      # only sprites may cover cells
    finally:
        m.close()


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_stats_rows_show_the_census(cgb):
    m = Machine(cgb=cgb, rate=0, limit=200_000)
    try:
        m.run_until_done()
        m.tick(130)
        row = bytes(m.pb.memory[0x9A00:0x9A14])
        text = "".join(chr(b + 32) for b in row)
        assert text == "ANC 20 PAR 00 OTH 00"
    finally:
        m.close()
