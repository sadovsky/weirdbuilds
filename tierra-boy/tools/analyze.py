#!/usr/bin/env python3
"""Read a Tierra Boy save (cartridge RAM dump, .sav / .ram) on a PC.

  analyze.py soup.sav                 census, size histogram, genebank
  analyze.py soup.sav --png soup.png  also draw the soup, 64x64 cells
  analyze.py soup.sav --dis 3         disassemble the creature in slot 3
  analyze.py soup.sav --continue N    resume the soup in the reference
                                      for N more instructions and report

The save is the ROM's VM state byte for byte (see README, "Save format"),
so the reference implementation can pick it up and carry on.
"""
import argparse
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm_tierra import disassemble  # noqa: E402
from tierra_ref import MAX_CREATURES, RATE_NAMES, REC, SOUP_SIZE, Tierra, size_class  # noqa: E402

BANK = 0x2000
MAGIC = b"TBS1"
VM_LEN = 26
CLASS_NAMES = ["free", "ancestor-like (72-88)", "parasite-like (<60)", "other"]


def genome_hash(genome):
    """Same hash as the ROM's genebank: h = rol16(h) ^ opcode."""
    h = 0
    for op in genome:
        h = ((h << 1) | (h >> 15)) & 0xFFFF
        h ^= op & 31
    return h


def parse(data):
    """Return (Tierra, rom_genebank) from a cartridge RAM dump (32 KB), or
    from just its bank 1 (8 KB)."""
    if len(data) >= 2 * BANK:
        data = data[BANK:2 * BANK]
    if data[:4] != MAGIC:
        raise ValueError("no Tierra Boy save found (magic 'TBS1' missing)")
    o = 4
    soup = data[o:o + SOUP_SIZE]
    o += SOUP_SIZE
    table = data[o:o + MAX_CREATURES * REC]
    o += MAX_CREATURES * REC
    queue = data[o:o + 256]
    o += 256
    vm = data[o:o + VM_LEN]
    o += VM_LEN
    n = data[o]
    bank = []
    for i in range(n):
        e = data[o + 1 + 4 * i:o + 5 + 4 * i]
        bank.append((e[0], e[1] | (e[2] << 8), e[3]))
    t = Tierra(inject=False)
    t.load(soup, table, queue, vm)
    return t, bank


def genebank(t):
    """Recompute the genebank from the soup: [(length, hash, count)] in the
    ROM's order (first appearance by slot)."""
    c = Counter()
    for cr in t.creatures():
        c[(cr["len"], genome_hash(cr["genome"]))] += 1
    return [(k[0], k[1], v) for k, v in c.items()]


def soup_png(t, path, scale=6):
    import numpy as np
    from matplotlib import pyplot as plt
    from matplotlib.colors import ListedColormap
    cells = np.array([(b >> 5) & 3 for b in t.soup]).reshape(64, 64)
    cmap = ListedColormap(["#10103a", "#35d040", "#ff2828", "#ffd020"])
    fig = plt.figure(figsize=(scale, scale))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(cells, cmap=cmap, vmin=0, vmax=3, interpolation="nearest")
    ax.axis("off")
    fig.savefig(path, dpi=64)
    plt.close(fig)


def report(t, bank, out=sys.stdout):
    p = lambda *a: print(*a, file=out)  # noqa: E731
    crs = t.creatures()
    p(f"instructions executed : {t.total}")
    p(f"mutation rate         : {RATE_NAMES[t.mut_on]}")
    p(f"creatures             : {t.npop}   free cells: {t.free} / {SOUP_SIZE}")
    cen = t.census()
    for i in (1, 2, 3):
        p(f"  {CLASS_NAMES[i]:<22}: {cen[i]}")
    p("\nsize histogram")
    sizes = Counter(c["len"] for c in crs)
    for size in sorted(sizes):
        p(f"  {size:>3} {'#' * sizes[size]} {sizes[size]}")
    mine = genebank(t)
    p(f"\ngenebank ({len(mine)} genotypes)   size  hash  count")
    for size, h, n in sorted(mine, key=lambda e: (-e[2], e[0], e[1])):
        p(f"  {size:>4}  {h:04x}  {n}")
    if bank is not None:
        p("genebank stored by the ROM " + ("matches." if bank == mine else "DIFFERS from the recomputed one!"))
    return bank is None or bank == mine


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("save")
    ap.add_argument("--png")
    ap.add_argument("--dis", type=int, metavar="SLOT")
    ap.add_argument("--continue", dest="cont", type=int, metavar="N")
    a = ap.parse_args()
    with open(a.save, "rb") as f:
        t, bank = parse(f.read())
    ok = report(t, bank)
    if a.png:
        soup_png(t, a.png)
        print(f"\nwrote {a.png}")
    if a.dis is not None:
        cr = [c for c in t.creatures() if c["slot"] == a.dis]
        if not cr:
            sys.exit(f"slot {a.dis} is empty")
        s, n = cr[0]["start"], cr[0]["len"]
        print(f"\nslot {a.dis}: start {s:04x} length {n}")
        print(disassemble(t.soup[s:s + n], s))
    if a.cont:
        t.run(a.cont)
        print(f"\nafter {a.cont} more instructions in the reference:")
        report(t, None)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
