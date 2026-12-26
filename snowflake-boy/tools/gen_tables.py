#!/usr/bin/env python3
"""Generate every table the ROM needs -> build/tables.inc.

    ScrollTabs   per-scanline SCX/SCY for each view (the hex grid trick)
    IceTiles     signed tiles: 81 packed 2x2-cell tiles, 2 big hexagons, font
    FarMap       tile map of the bitmap view
    Glyphs       digits, stored in bitmap tiles no snowflake can reach
    TitleMap     title screen
    Orbits       symmetric groups of cells for the starting crystals

No third-party assets: glyphs and hexagons are drawn in this file.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snow_ref  # noqa: E402

LINES = 144
# view: (cell size in pixels, scanlines per cell row, first world row/column
# that is in the tile map)
VIEWS = [(8, 7.0, 16), (4, 3.5, 0), (2, 1.75, 0)]
BIG = 81           # tile numbers of the two big hexagons are BIG, BIG + 1
FONT = 83

FONT_ROWS = {
    "A": "0E 11 11 1F 11 11 11", "B": "1E 11 11 1E 11 11 1E", "E": "1F 10 10 1E 10 10 1F",
    "F": "1F 10 10 1E 10 10 10", "K": "11 12 14 18 14 12 11", "L": "10 10 10 10 10 10 1F",
    "N": "11 19 15 13 11 11 11", "O": "0E 11 11 11 11 11 0E", "P": "1E 11 11 1E 10 10 10",
    "R": "1E 11 11 1E 14 12 11", "S": "0F 10 10 0E 01 01 1E", "T": "1F 04 04 04 04 04 04",
    "W": "11 11 11 15 15 1B 11", "Y": "11 11 0A 04 04 04 04",
    "0": "0E 11 13 15 19 11 0E", "1": "04 0C 04 04 04 04 0E", "2": "0E 11 01 02 04 08 1F",
    "3": "1E 01 01 0E 01 01 1E", "4": "02 06 0A 12 1F 02 02", "5": "1F 10 1E 01 01 11 0E",
    "6": "0E 10 10 1E 11 11 0E", "7": "1F 01 02 04 08 08 08", "8": "0E 11 11 0E 11 11 0E",
    "9": "0E 11 11 0F 01 01 0E",
}
LETTERS = [c for c in FONT_ROWS if c.isalpha()]

HEXAGON = ["..3333..", ".3####3.", "3######3", "3######3", "3######3", ".3####3.", "..3333..", "........"]


def pack(rows):
    """8 rows of 8 colour numbers -> 16 bytes of 2bpp tile."""
    out = []
    for row in rows:
        lo = hi = 0
        for px in row:
            lo = lo << 1 | (px & 1)
            hi = hi << 1 | (px >> 1)
        out += [lo, hi]
    return out


def glyph(ch, colour):
    rows = [0] + [int(x, 16) << 2 for x in FONT_ROWS[ch].split()]
    return pack([[colour if b >> (7 - i) & 1 else 0 for i in range(8)] for b in rows])


def packed_tile(n):
    """Tile n shows 2x2 cells of colours 0-2, the base-3 digits of n:
    top left, top right, bottom left, bottom right."""
    d = [n // 3 ** i % 3 for i in range(4)]
    return pack([[d[(y // 4) * 2 + x // 4] for x in range(8)] for y in range(8)])


def hexagon(colour):
    return pack([[{".": 0, "3": 3, "#": colour}[c] for c in row] for row in HEXAGON])


def scroll(view):
    """-> [(scx, scy)] for each scanline.

    Rows get 7/8 of the lines their cells are tall: 0.875, against the
    0.866 (half the square root of 3) of a true hexagonal grid.  The lines
    that do not fit are skipped by moving SCY on early.  Odd rows are moved
    right by half a cell through SCX."""
    size, pitch, first = VIEWS[view]
    top = lambda k: math.floor(LINES / 2 - pitch / 2 + k * pitch + 0.5)  # noqa: E731
    mid_px = (snow_ref.MID - first) * size + size // 2
    out = []
    for y in range(LINES):
        k = -60
        while top(k + 1) <= y:
            k += 1
        src = (snow_ref.MID + k - first) * size + (y - top(k))
        scx = mid_px - 80 - (size // 2 if k & 1 else 0)
        out.append((scx & 255, (src - y) & 255))
    return out


TITLE_LINES = 7 * 11       # lines of the title screen that show the hex grid


def title():
    """-> (32x32 map, scroll table).  A small snowflake on top, drawn with the
    big hexagons, and unshifted text below it."""
    tiles = [[0] * 32 for _ in range(32)]
    for g, cells in enumerate(snow_ref.grow(1, 4)):
        for r, c in cells:
            tiles[r - snow_ref.MID + 5][c - snow_ref.MID + 10] = BIG + (1 if g in (0, 1, 4) else 0)
    for row, text in ((14, "SNOWFLAKE BOY"), (17, "PRESS START")):
        for i, ch in enumerate(text):
            if ch != " ":
                tiles[row][(20 - len(text)) // 2 + i] = FONT + LETTERS.index(ch)
    tab = []
    for y in range(LINES):
        if y < TITLE_LINES:
            k, sub = divmod(y, 7)
            # map row 5 is world row 32, so map rows are odd where world rows are
            tab.append(((4 - (4 if k % 2 == 0 else 0)) & 255, (k * 8 + sub - y) & 255))
        else:
            tab.append((0, 16))        # two rows further down the map
    return [t for row in tiles for t in row], tab


def scroll_pages(tab):
    """The interrupt handler reads entry LY in the blank after line LY, so
    the entry holds the values for line LY + 1.  Line 0 is set during VBlank
    from entry 153."""
    scx, scy = [0] * 256, [0] * 256
    for y, (x, s) in enumerate(tab):
        scx[y - 1 if y else 153], scy[y - 1 if y else 153] = x, s
    return scx + scy


def bitmap_layout():
    """-> (tiles of the bitmap view no cell can reach, 32x32 map).  The bitmap
    is 16x16 tiles of 4x4 cells; a hexagon leaves its corners free."""
    used = set()
    R = snow_ref.RADIUS
    for q in range(-R, R + 1):
        for r in range(-R, R + 1):
            if snow_ref.dist(q, r) <= R:
                row, col = snow_ref.grid(q, r)
                used.add((row // 4) * 16 + col // 4)
    free = [t for t in range(256) if t not in used]
    assert free[0] == 0
    tmap = [0] * 1024
    for t in used:
        tmap[(t // 16) * 32 + t % 16] = t
    return free, tmap


def db(f, label, data, per=16):
    f.write(f"{label}::\n")
    for i in range(0, len(data), per):
        f.write("    db " + ", ".join(f"${b:02X}" for b in data[i:i + per]) + "\n")


def main():
    free, far_map = bitmap_layout()
    title_map, title_tab = title()
    digits = free[2:12]
    with open(sys.argv[1], "w") as f:
        f.write("; generated by tools/gen_tables.py -- do not edit\n")
        f.write(f"DEF BIG EQU {BIG}\nDEF TILE_JUNK EQU {free[1]}\n")
        f.write(f"DEF MAX_RADIUS EQU {snow_ref.RADIUS}\nDEF ORBITS EQU {len(snow_ref.orbits())}\n\n")
        f.write('SECTION "ScrollTabs", ROM0, ALIGN[8]\nScrollTabs::\n')
        for v in range(3):
            db(f, f"ScrollView{v}", scroll_pages(scroll(v)))
        db(f, "ScrollTitle", scroll_pages(title_tab))
        f.write('\nSECTION "Double", ROM0, ALIGN[4]\n')
        db(f, "Double", [sum(3 << 2 * i for i in range(4) if n >> i & 1) for n in range(16)])
        f.write('\nSECTION "Tables", ROMX\n')
        ice = [b for n in range(81) for b in packed_tile(n)] + hexagon(1) + hexagon(2)
        ice += [b for ch in LETTERS for b in glyph(ch, 2)]
        assert len(ice) <= 128 * 16
        db(f, "IceTiles", ice)
        f.write("IceTilesEnd::\n")
        db(f, "Glyphs", [b for ch in "0123456789" for b in glyph(ch, 1)])
        f.write("GlyphsEnd::\n")
        db(f, "DigitTiles", digits)
        db(f, "FarMap", far_map, 32)
        db(f, "TitleMap", title_map, 32)
        f.write("; per group: radius, number of cells, cell addresses\nOrbits::\n")
        for d, group in snow_ref.orbits():
            addr = [0xC000 + r * 64 + c for r, c in (snow_ref.grid(*g) for g in group)]
            f.write(f"    db {d}, {len(addr)}\n    dw " + ", ".join(f"${a:04X}" for a in addr) + "\n")


if __name__ == "__main__":
    main()
