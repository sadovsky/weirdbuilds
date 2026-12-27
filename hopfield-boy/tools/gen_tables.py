#!/usr/bin/env python3
"""Generate every table the ROM needs -> build/tables.inc.

    Weights      the 144 x 144 links, copied from data/network.bin
    Thresholds   one per neuron
    Patterns     the sprites, 18 bytes each, and their names
    Tiles        cells, frames, font, small sprites; the plot tiles are empty
    PlayMap      the main screen, and which palette each tile uses
    TitleMap     the title screen

No third-party assets: glyphs are drawn in this file, sprites in sprites.py.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sprites  # noqa: E402

NETWORK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "network.bin")

FONT_ROWS = {
    "A": "0E 11 11 1F 11 11 11", "B": "1E 11 11 1E 11 11 1E", "C": "0E 11 10 10 10 11 0E",
    "D": "1E 11 11 11 11 11 1E", "E": "1F 10 10 1E 10 10 1F", "F": "1F 10 10 1E 10 10 10",
    "G": "0E 11 10 17 11 11 0F", "H": "11 11 11 1F 11 11 11", "I": "0E 04 04 04 04 04 0E",
    "K": "11 12 14 18 14 12 11", "L": "10 10 10 10 10 10 1F", "M": "11 1B 15 15 11 11 11",
    "N": "11 19 15 13 11 11 11", "O": "0E 11 11 11 11 11 0E", "P": "1E 11 11 1E 10 10 10",
    "R": "1E 11 11 1E 14 12 11", "S": "0F 10 10 0E 01 01 1E", "T": "1F 04 04 04 04 04 04",
    "U": "11 11 11 11 11 11 0E", "V": "11 11 11 11 11 0A 04", "W": "11 11 11 15 15 1B 11",
    "Y": "11 11 0A 04 04 04 04", "-": "00 00 00 0E 00 00 00",
    "0": "0E 11 13 15 19 11 0E", "1": "04 0C 04 04 04 04 0E", "2": "0E 11 01 02 04 08 1F",
    "3": "1E 01 01 0E 01 01 1E", "4": "02 06 0A 12 1F 02 02", "5": "1F 10 1E 01 01 11 0E",
    "6": "0E 10 10 1E 11 11 0E", "7": "1F 01 02 04 08 08 08", "8": "0E 11 11 0E 11 11 0E",
    "9": "0E 11 11 0F 01 01 0E",
}

# cells: off, on, just switched on, just switched off
CELLS = [
    ["0000000."] * 7 + [".......1"],
    ["33333330"] * 7 + ["00000000"],
    ["22222220"] * 7 + ["00000000"],
    ["11111110"] * 7 + ["00000000"],
]
CURSOR = ["33333333", "31111113", "31....13", "31....13", "31....13", "31....13", "31111113", "33333333"]
CORNER = ["3333....", "3.......", "3.......", "3.......", "........", "........", "........", "........"]

T_BLANK, T_CELL, T_CURSOR, T_CORNER = 0, 1, 5, 6
T_FONT = 7
T_SMALL = T_FONT + len(FONT_ROWS)               # 12 sprites, 2 x 2 tiles each
T_PLOT = T_SMALL + 4 * len(sprites.NAMES)       # 18 x 3 tiles, column by column
PLOT_COLS, PLOT_ROWS = 18, 3

# where things are on the main screen, in tiles
BOARD = (2, 1)                                  # row, column
GALLERY = (2, 14)                               # 4 rows of 3
PLOT = (15, 1)
FLIPS = (13, 14)

PAL_TEXT, PAL_BOARD, PAL_PLOT = 0, 1, 2


def pack(rows):
    """8 rows of 8 colour numbers -> 16 bytes of 2bpp tile."""
    out = []
    for row in rows:
        lo = hi = 0
        for px in row:
            px = 0 if px == "." else int(px)
            lo = lo << 1 | (px & 1)
            hi = hi << 1 | (px >> 1)
        out += [lo, hi]
    return out


def glyph(ch):
    rows = [0] + [int(x, 16) << 2 for x in FONT_ROWS[ch].split()]
    return pack([[3 if b >> (7 - i) & 1 else 0 for i in range(8)] for b in rows])


def small(name):
    """A sprite at one pixel per cell, in the middle of 16 x 16: 4 tiles, top
    left, top right, bottom left, bottom right."""
    b = sprites.bits(name)
    px = [[0] * 16 for _ in range(16)]
    for i, on in enumerate(b):
        px[2 + i // 12][2 + i % 12] = 3 * on
    return [v for ty in (0, 8) for tx in (0, 8) for v in pack([r[tx:tx + 8] for r in px[ty:ty + 8]])]


def tile_of(ch):
    return T_BLANK if ch == " " else T_FONT + list(FONT_ROWS).index(ch)


def text(s, width=None):
    return [tile_of(c) for c in s.ljust(width or len(s))]


def put(grid, row, col, tiles):
    grid[row][col:col + len(tiles)] = tiles


def put_small(grid, row, col, n):
    t = T_SMALL + 4 * n
    put(grid, row, col, [t, t + 1])
    put(grid, row + 1, col, [t + 2, t + 3])


def play_map():
    tiles = [[T_BLANK] * 32 for _ in range(18)]
    pals = [[PAL_TEXT] * 32 for _ in range(18)]
    for r in range(12):
        put(tiles, BOARD[0] + r, BOARD[1], [T_CELL] * 12)
        put(pals, BOARD[0] + r, BOARD[1], [PAL_BOARD] * 12)
    put(tiles, 0, 14, text("MEMORY"))
    for n in range(12):
        put_small(tiles, GALLERY[0] + n // 3 * 2, GALLERY[1] + n % 3 * 2, n)
    put(tiles, FLIPS[0] - 1, FLIPS[1], text("FLIPS"))
    put(tiles, PLOT[0] - 1, PLOT[1], text("ENERGY"))
    for c in range(PLOT_COLS):
        for r in range(PLOT_ROWS):
            tiles[PLOT[0] + r][PLOT[1] + c] = T_PLOT + PLOT_ROWS * c + r
            pals[PLOT[0] + r][PLOT[1] + c] = PAL_PLOT
    return sum(tiles, []), sum(pals, [])


def title_map():
    tiles = [[T_BLANK] * 32 for _ in range(18)]
    put(tiles, 1, 4, text("HOPFIELD BOY"))
    for n in range(12):
        put_small(tiles, 3 + n // 6 * 2, 4 + n % 6 * 2, n)
    for row, line in ((8, "PAD    MOVE"), (9, "A      DRAW"), (10, "B      ERASE"),
                      (11, "START  REMEMBER"), (12, "SELECT CLEAR"), (13, "       OR SMUDGE")):
        put(tiles, row, 2, text(line))
    put(tiles, 16, 4, text("PRESS START"))
    return sum(tiles, [])


def packed(bits):
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, 144, 8)]


def db(f, label, data, per=16):
    f.write(f"{label}::\n")
    for i in range(0, len(data), per):
        f.write("    db " + ", ".join(f"${b & 255:02X}" for b in data[i:i + per]) + "\n")


def main():
    net = open(NETWORK, "rb").read()
    assert len(net) == 144 * 144 + 288
    assert len(sprites.NAMES) == 12
    tiles = [0] * 16
    for rows in CELLS + [CURSOR, CORNER]:
        tiles += pack(rows)
    for ch in FONT_ROWS:
        tiles += glyph(ch)
    for name in sprites.NAMES:
        tiles += small(name)
    assert len(tiles) == T_PLOT * 16 and T_PLOT + PLOT_ROWS * PLOT_COLS <= 256
    tiles_map, pals = play_map()
    with open(sys.argv[1], "w") as f:
        f.write("; generated by tools/gen_tables.py -- do not edit\n")
        for name, v in (("T_OFF", T_CELL), ("T_ON", T_CELL + 1), ("T_NEW_ON", T_CELL + 2), ("T_NEW_OFF", T_CELL + 3),
                        ("T_CURSOR", T_CURSOR), ("T_CORNER", T_CORNER), ("T_ZERO", tile_of("0")), ("T_PLOT", T_PLOT),
                        ("BOARD_MAP", 0x9800 + BOARD[0] * 32 + BOARD[1]), ("STATUS_MAP", 0x9801),
                        ("FLIPS_MAP", 0x9800 + FLIPS[0] * 32 + FLIPS[1]),
                        ("BOARD_X", BOARD[1] * 8), ("BOARD_Y", BOARD[0] * 8),
                        ("GALLERY_X", GALLERY[1] * 8), ("GALLERY_Y", GALLERY[0] * 8)):
            f.write(f"DEF {name} EQU {v}\n")
        f.write('\nSECTION "Weights", ROM0\n')
        db(f, "Weights", net[:144 * 144], 144)
        f.write('\nSECTION "Tables", ROM0\n')
        db(f, "ThresholdLo", net[144 * 144::2])
        db(f, "ThresholdHi", net[144 * 144 + 1::2])
        db(f, "Patterns", [b for n in sprites.NAMES for b in packed(sprites.bits(n))], 18)
        db(f, "Names", [t for n in sprites.NAMES for t in text(n, 12)], 12)
        for label, s in (("TextDraw", "DRAW"), ("TextRecall", "RECALLING"), ("TextNone", "NO MATCH")):
            db(f, label, text(s, 12))
        db(f, "Tiles", tiles)
        f.write("TilesEnd::\n")
        db(f, "PlayMap", tiles_map, 32)
        db(f, "PlayPalettes", pals, 32)
        db(f, "TitleMap", title_map(), 32)


if __name__ == "__main__":
    main()
