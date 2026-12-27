"""What the ROM should show, worked out from the reference model."""
import gen_tables as gt
import sprites


def art(rows):
    return [[0 if c == "." else int(c) for c in r] for r in rows]


def letters(s):
    """A line of text as 8 rows of colour numbers."""
    rows = [[] for _ in range(8)]
    for ch in s:
        bits = [0] * 7 if ch == " " else [int(v, 16) for v in gt.FONT_ROWS[ch].split()]
        for y, b in enumerate([0] + bits):
            rows[y] += [0] + [3 * (b >> k & 1) for k in (4, 3, 2, 1, 0)] + [0, 0]
    return rows


def picture(x, energies, found):
    """The settled screen with the cursor hidden.  -> 144 rows of 160 pairs
    (palette, colour number)"""
    px = [[(0, 0)] * 160 for _ in range(144)]

    def paint(top, left, rows, pal=0, clear=True):
        for y, row in enumerate(rows):
            for c, v in enumerate(row):
                if v or clear:
                    px[top + y][left + c] = (pal, v)

    paint(0, 8, letters("NO MATCH" if found == 255 else sprites.NAMES[found]))
    paint(0, 112, letters("MEMORY"))
    paint(96, 112, letters("FLIPS"))
    paint(104, 112, letters(f"{len(energies) - 1:03}"))
    paint(112, 8, letters("ENERGY"))
    for i, on in enumerate(x):
        paint(16 + i // 12 * 8, 8 + i % 12 * 8, art(gt.CELLS[1 if on else 0]), 1)
    for n, name in enumerate(sprites.NAMES):
        b = sprites.bits(name)
        paint(18 + n // 3 * 16, 114 + n % 3 * 16, [[3 * v for v in b[r:r + 12]] for r in range(0, 144, 12)])
    paint(120, 8, [[0] * 144] * 24, 2)
    for k, e in enumerate(energies[:144]):
        height = max(1, min(24, (e + 16384) // 768 + 1))
        for y in range(144 - height, 144):
            px[y][8 + k] = (2, 1)
        px[144 - height][8 + k] = (2, 3)
    if found != 255:                            # four corners around the sprite
        top, left = 16 + found // 3 * 16, 112 + found % 3 * 16
        for d in range(4):
            for y, c in ((0, d), (d, 0)):
                for yy in (y, 15 - y):
                    for cc in (c, 15 - c):
                        px[top + yy][left + cc] = (3, 3)
    return px


def mismatches(rgb, want, colour):
    """rgb: 160 * 144 * 3 bytes.  Each palette entry must have one colour of
    its own.  -> places where it does not hold"""
    seen, bad = {}, []
    for i in range(160 * 144):
        y, x = divmod(i, 160)
        pal, n = want[y][x]
        if not colour:
            pal = 0                             # one palette for all, sprites too
        got = tuple(rgb[3 * i:3 * i + 3])
        if seen.setdefault((pal, n), got) != got:
            bad.append((x, y))
    for pal in range(4):
        mine = [c for (p, _), c in seen.items() if p == pal]
        if len(set(mine)) != len(mine):
            bad.append(f"palette {pal} has two equal colours")
    return bad
