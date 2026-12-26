"""What the ROM should hold and show, worked out from the reference model."""
import math

import snow_ref
from gen_tables import HEXAGON

WATER, LIGHT, WHITE, EDGE = range(4)


def colour(generation):
    return LIGHT if generation & 4 else WHITE


def cell_bytes(gens):
    """The 64x64 cell bytes after len(gens) - 1 generations.  Counts lag one
    step: the cells that froze last have not told their neighbours yet."""
    out = [0] * 4096
    for g, cells in enumerate(gens):
        for r, c in cells:
            out[r * 64 + c] |= colour(g) << 6
    told = set().union(*gens[:-1]) if len(gens) > 1 else set()
    for r, c in told:
        k = c - 1 + (r & 1)
        for rr, cc in ((r, c - 1), (r, c + 1), (r - 1, k), (r - 1, k + 1), (r + 1, k), (r + 1, k + 1)):
            if rr < 64:
                out[rr * 64 + cc] += 1
    return bytes(out)


def view(radius):
    return 0 if radius <= 9 else 1 if radius <= 19 else 2


def picture(gens, which):
    """144 rows of 160 colour numbers, straight from the geometry: a cell k
    rows below the centre is `size` pixels wide, 7/8 of that tall, and odd
    rows sit half a cell to the right."""
    size = (8, 4, 2)[which]
    pitch = size * 7 / 8
    age = {cell: g for g, cells in enumerate(gens) for cell in cells}
    top = [math.floor(72 - pitch / 2 + k * pitch + 0.5) for k in range(-50, 52)]
    rows, k = [], 0
    for y in range(144):
        while top[k + 1] <= y:
            k += 1
        r = snow_ref.MID + k - 50
        line = []
        for x in range(160):
            c, sub = divmod(x - 80 + size // 2 - (size // 2 if r & 1 else 0), size)
            g = age.get((r, snow_ref.MID + c))
            if g is None:
                line.append(WATER)
            elif which == 0:
                art = HEXAGON[y - top[k]][sub]
                line.append({".": WATER, "3": EDGE, "#": colour(g)}[art])
            else:
                line.append(colour(g))
        rows.append(line)
    return rows


def shades(rgb, cgb):
    """RGB picture bytes -> rows of colour numbers.  The four colours are told
    apart by brightness: water < edge < light < white."""
    px = [tuple(rgb[i:i + 3]) for i in range(0, len(rgb), 3)]
    order = sorted(set(px), key=sum)
    if len(order) == 4:
        names = dict(zip(order, (WATER, EDGE, LIGHT, WHITE)))
    elif len(order) == 3 and sum(order[1]) > 300:
        names = dict(zip(order, (WATER, LIGHT, WHITE)))
    else:
        names = dict(zip(order, (WATER, EDGE, WHITE)))
    return [[names[p] for p in px[y * 160:(y + 1) * 160]] for y in range(144)]


def same_picture(got, want):
    """Compare, leaving out the two digits in the bottom left corner."""
    return [(x, y) for y in range(144) for x in range(160)
            if got[y][x] != want[y][x] and not (y >= 134 and x < 20)]
