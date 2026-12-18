#!/usr/bin/env python3
"""Static figures from committed run logs:  python3 viz/report.py   (writes into plots/)."""
from __future__ import annotations

import glob
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from model import style                              # noqa: E402
from model.analyze import load_csv, summarize        # noqa: E402
from model.mech import Params                        # noqa: E402


def rabbits_alone(out):
    paths = sorted(glob.glob(os.path.join(ROOT, "runs", "m2_rabbits_q*.csv")))
    if not paths:
        return
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    shades = ["#9cc4f2", "#257de0", "#12458a"]       # one hue, light -> dark = more grass
    for path, c in zip(paths, shades):
        d, p = load_csv(path), Params.from_csv_header(path)
        ax.plot(d["t"], d["R"], color=c, lw=1.8)
        ax.hlines(p.K, 0, d["t"][-1], color=style.MUTED, ls="--", lw=1)
        late = d["R"][d["t"] > 25].mean()
        ax.text(d["t"][-1] + 0.6, p.K, f"cpu.max {p.quota:.2f} CPUs\npredicted K = {p.K:.0f}\nmeasured {late:.0f}",
                va="center", fontsize=8)
    ax.set_xlim(0, 51)
    ax.set_ylim(0)
    ax.set_xlabel("time (s)")
    ax.set_ylabel("rabbit processes")
    ax.set_title("Rabbits alone: the population levels off at K = cpu.max / metabolism")
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    print("wrote", out)


def five_runs(out):
    paths = sorted(glob.glob(os.path.join(ROOT, "runs", "m3_seed*.csv")))
    if not paths:
        return
    fig, axes = plt.subplots(len(paths), 1, figsize=(9, 1.75 * len(paths) + 0.6), sharex=True, sharey=True)
    for ax, path in zip(np.atleast_1d(axes), paths):
        d, s = load_csv(path), summarize(load_csv(path))
        ax.plot(d["t"], d["R"], color=style.RABBIT, lw=1.4, label="rabbits")
        ax.plot(d["t"], d["F"], color=style.FOX, lw=1.4, label="foxes")
        ax.set_title(f"{os.path.basename(path)}: {s['cycles']} peaks, mean period {s['period']} s, no extinction"
                     if s["fox_extinct_at"] is None and s["rabbit_extinct_at"] is None else
                     f"{os.path.basename(path)}: {s['cycles']} peaks before an extinction", fontsize=9)
        ax.set_ylim(0, 85)
    np.atleast_1d(axes)[0].legend(ncol=2, loc="upper right", fontsize=8)
    np.atleast_1d(axes)[-1].set_xlabel("time (s)")
    fig.supylabel("live processes", fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=130)
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    style.apply()
    rabbits_alone(os.path.join(ROOT, "plots", "m2_rabbits_alone.png"))
    five_runs(os.path.join(ROOT, "plots", "m3_five_runs.png"))
