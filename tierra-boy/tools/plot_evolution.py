#!/usr/bin/env python3
"""Run the reference Tierra and plot how the soup evolves.

  plot_evolution.py [--seed 0xACE1] [--rate 2] [--steps 6000000] [-o docs/evolution.png]
"""
import argparse
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tierra_ref import RATE_NAMES, Tierra, replication_test  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"     # categorical slots 1-3
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=lambda s: int(s, 0), default=0xACE1)
    ap.add_argument("--rate", type=int, default=2)
    ap.add_argument("--steps", type=int, default=6_000_000)
    ap.add_argument("--sample", type=int, default=20_000)
    ap.add_argument("-o", "--out", default=os.path.join(os.path.dirname(__file__), "..", "docs", "evolution.png"))
    a = ap.parse_args()

    t = Tierra(seed=a.seed, rate=a.rate)
    xs, cls, sizes = [], [], []
    parasite = None
    while t.total < a.steps:
        t.run(a.sample)
        crs = t.creatures()
        xs.append(t.total / 1e6)
        cls.append(t.census())
        sizes.append(Counter(c["len"] for c in crs))
        if parasite is None:
            g = Counter(c["genome"] for c in crs if c["len"] < 60)
            for genome, n in g.items():
                if n >= 3 and replication_test(genome, 0) <= 0 and replication_test(genome, 1) >= 3:
                    parasite = (t.total, len(genome))
                    print(f"first confirmed parasite: length {len(genome)} at {t.total} instructions")

    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": GRID})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.4), sharex=True, height_ratios=[1, 1])
    for ax in (a1, a2):
        ax.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    series = [(1, "ancestor-like (72-88)", BLUE), (2, "parasite-like (under 60)", ORANGE),
              (3, "other sizes", AQUA)]
    for i, name, col in series:
        a1.plot(xs, [c[i] for c in cls], color=col, linewidth=2, label=name)
    a1.set_ylabel("living creatures")
    a1.legend(loc="upper left", frameon=False, ncols=3)
    a1.set_title(f"Tierra Boy reference: seed ${a.seed:04X}, mutation rate '{RATE_NAMES[a.rate]}', "
                 f"4,096-cell soup", loc="left", fontsize=11)
    px, py, ps, pc = [], [], [], []
    for x, cnt in zip(xs, sizes):
        for size, n in cnt.items():
            px.append(x)
            py.append(size)
            ps.append(6 + 5 * n)
            pc.append(BLUE if 72 <= size <= 88 else ORANGE if size < 60 else AQUA)
    a2.scatter(px, py, s=ps, c=pc, alpha=0.55, linewidths=0)
    a2.set_ylabel("creature size (instructions)\ndot area = how many")
    a2.set_xlabel("Tierra instructions executed (millions)")
    a2.set_ylim(0, 260)
    if parasite:
        x = parasite[0] / 1e6
        for ax in (a1, a2):
            ax.axvline(x, color=MUTED, linewidth=1, linestyle=(0, (4, 3)))
        a2.annotate(f"first confirmed parasite: length {parasite[1]}, {parasite[0]:,} instructions",
                    xy=(x, 225), xytext=(-8, 0), textcoords="offset points",
                    ha="right", va="center", color=INK, fontsize=9)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    fig.savefig(a.out, dpi=110, facecolor="white")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
