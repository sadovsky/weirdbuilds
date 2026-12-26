#!/usr/bin/env python3
"""Reference model of the snowflake: the rule and nothing else.

A cell of a hexagonal grid freezes when exactly one of its six neighbours is
frozen, and never melts.  Every generation looks at the whole previous one.

This is written differently from the ROM on purpose.  The ROM keeps a
neighbour counter per cell and only visits the growing edge; this model works
on an unbounded set of axial (q, r) coordinates and recounts every
neighbour of every candidate cell from scratch, so the two can only agree if
the ROM's bookkeeping is right.

    python3 tools/snow_ref.py                  the one-cell flake, as text
    python3 tools/snow_ref.py --mask 0x02A     another starting crystal
"""
import argparse

SIZE = 64          # the ROM's world is SIZE x SIZE cells, "odd-r" offset rows
MID = 32           # the centre cell is (row 32, column 32)
RADIUS = 31        # largest hexagon around it that stays off row 0 / column 0
RINGS = 4          # starting crystals live within this distance of the centre

SIX = ((1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1))


def dist(q, r):
    return max(abs(q), abs(r), abs(q + r))


def step(frozen):
    """One generation: the set of cells that freeze next."""
    near = {(q + a, r + b) for q, r in frozen for a, b in SIX} - frozen
    return {(q, r) for q, r in near
            if sum((q + a, r + b) in frozen for a, b in SIX) == 1}


def orbits():
    """The cells within RINGS of the centre, grouped so that each group maps
    to itself under the 12 symmetries of a hexagon.  A starting crystal is a
    choice of groups, one bit each, so it is always symmetric."""
    seen, out = set(), []
    for d in range(RINGS + 1):
        for q in range(-d, d + 1):
            for r in range(-d, d + 1):
                if dist(q, r) != d or (q, r) in seen:
                    continue
                s = -q - r
                group = {(k * a, k * b) for k in (1, -1)
                         for a, b in ((q, r), (r, q), (q, s), (s, q), (r, s), (s, r))}
                seen |= group
                out.append((d, sorted(group)))
    return out


def crystal(mask):
    """-> (set of cells, its radius) for a 9-bit choice of groups."""
    cells, rad = set(), 0
    for bit, (d, group) in enumerate(orbits()):
        if mask >> bit & 1:
            cells |= set(group)
            rad = d
    return cells, rad


def grid(q, r):
    """axial -> (row, column) in the ROM's world; odd rows sit half a cell
    to the right of even ones."""
    row = MID + r
    return row, MID + q + (r - (r & 1)) // 2


def grow(mask=1, generations=None):
    """-> list of generations; each is the set of (row, col) that froze in
    it.  Stops when the next generation could leave the world."""
    new, rad = crystal(mask)
    frozen = set(new)
    out = [{grid(*c) for c in new}]
    n = RADIUS - rad if generations is None else generations
    for _ in range(n):
        new = step(frozen)
        frozen |= new
        out.append({grid(*c) for c in new})
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--mask", type=lambda s: int(s, 0), default=1)
    p.add_argument("--generations", type=int, default=15)
    a = p.parse_args()
    gens = grow(a.mask, a.generations)
    cells = set().union(*gens)
    rows = [r for r, _ in cells]
    for r in range(min(rows), max(rows) + 1):
        print(" " * (r & 1) + " ".join("*" if (r, c) in cells else " " for c in range(SIZE)).rstrip()[0:])
    print("cells per generation:", [len(g) for g in gens], "total", len(cells))


if __name__ == "__main__":
    main()
