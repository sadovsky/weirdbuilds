#!/usr/bin/env python3
"""Live view of a run: time series + phase portrait (R vs F), with the ODE.

  live:    python3 viz/live.py runs/my.csv            (while the supervisor writes it)
  static:  python3 viz/live.py runs/my.csv --once plots/my.png

Put htop next to it (filter on rabbit|fox) for the full effect:
  tmux split-window -h 'htop -F rabbit'   # see README
Grey dashes are the machine's mean-field ODE started from the run's first
logged state (re-started at the enrichment step if there is one).
"""
from __future__ import annotations

import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from model import style                                   # noqa: E402
from model.analyze import load_csv, smooth, summarize     # noqa: E402
from model.mech import Params                             # noqa: E402
from model.rm import Machine, integrate                   # noqa: E402


def ode_overlay(path, d):
    """Machine ODE along the run's own quota schedule. Returns t, R, F, list of (t, quota)."""
    p = Params.from_csv_header(path)
    mach = Machine(p)
    period = float(open(path).read().split("# period-us=")[1].split()[0])
    quota = d["rabbit_quota_us"] / period
    t = d["t"]
    start = min(int(np.searchsorted(t, 0.3)), len(t) - 2)             # founders take a few ticks to appear
    cuts = [start] + [int(i) + 1 for i in np.flatnonzero(np.abs(np.diff(quota)) > 1e-9) if i + 1 > start] + [len(t)]
    T, R, F, steps = [], [], [], []
    y = [max(d["R"][start], 1), max(d["F"][start], 1)]
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b - a < 2:
            continue
        q = float(quota[a])
        steps.append((float(t[a]), q))
        tt, rr, ff = integrate(lambda _t, yy: mach.rhs(_t, yy, q), y, float(t[b - 1] - t[a]), n=max(50, (b - a) * 2))
        T.append(tt + t[a]); R.append(rr); F.append(ff)
        y = [max(rr[-1], 1e-6), max(ff[-1], 1e-6)]
    return np.concatenate(T), np.concatenate(R), np.concatenate(F), steps, mach


def draw(fig, path, tail_s=None):
    fig.clear()
    try:
        d = load_csv(path)
    except (ValueError, OSError, KeyError):
        fig.text(0.5, 0.5, f"waiting for {path} ...", ha="center")
        return
    if len(d["t"]) < 3:
        return
    t, R, F = d["t"], d["R"], d["F"]
    gs = fig.add_gridspec(1, 2, width_ratios=[1.7, 1])
    ax, ph = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    try:
        mt, mR, mF, steps, mach = ode_overlay(path, d)
    except Exception as exc:                       # an overlay problem must not kill the live view
        mt = None
        steps = []
        print(f"overlay skipped: {exc}", file=sys.stderr)

    ax.plot(t, R, color=style.RABBIT, lw=1.6, label="rabbits (processes)")
    ax.plot(t, F, color=style.FOX, lw=1.6, label="foxes (processes)")
    if mt is not None:
        ax.plot(mt, mR, "--", color=style.RABBIT, lw=1.1, alpha=0.75, label="rabbits (ODE)")
        ax.plot(mt, mF, "--", color=style.FOX, lw=1.1, alpha=0.75, label="foxes (ODE)")
    for ts, q in steps[1:]:
        ax.axvline(ts, color=style.MUTED, lw=1, ls=":")
        ax.annotate(f"cpu.max raised to {q:.2f} CPUs", (ts, ax.get_ylim()[1]), textcoords="offset points",
                    xytext=(4, -12), color=style.MUTED)
    s = summarize(d)
    ax.set_title(f"{os.path.basename(path)}: {s['cycles']} rabbit peaks"
                 + (f", period {s['period']} s" if s["period"] else "")
                 + ("" if s["fox_extinct_at"] is None else f", foxes extinct at {s['fox_extinct_at']:.0f} s")
                 + ("" if s["rabbit_extinct_at"] is None else f", rabbits extinct at {s['rabbit_extinct_at']:.0f} s"))
    ax.set_xlabel("time (s)")
    ax.set_ylabel("live processes")
    ax.set_ylim(0, max(10, R.max(), F.max()) * 1.18)
    ax.legend(ncol=4, loc="upper left", fontsize=8, handlelength=1.6, columnspacing=1.2)

    keep = slice(None) if tail_s is None else t >= t[-1] - tail_s
    Rs, Fs = smooth(R, t, 1.0)[keep], smooth(F, t, 1.0)[keep]
    if mt is not None:
        ph.plot(mR, mF, "--", color=style.MODEL, lw=1.1, label="ODE")
        eq = mach.equilibrium(steps[-1][1]) if steps else None
        if eq:
            ph.plot([eq[0]], [eq[1]], "x", color=style.MODEL, ms=9, mew=2)
            ph.annotate("ODE fixed point", eq, textcoords="offset points", xytext=(7, -12), color=style.MODEL, fontsize=8)
    n = len(Rs)
    for i in range(0, n - 1, max(1, n // 60)):          # older = fainter, so the direction is visible
        j = min(n, i + max(1, n // 60) + 1)
        ph.plot(Rs[i:j], Fs[i:j], color=style.INK, lw=1.4, alpha=0.2 + 0.8 * i / n)
    ph.plot([Rs[-1]], [Fs[-1]], "o", color=style.INK, ms=7, label="processes (1 s mean; dot = now)")
    ph.set_title("Phase portrait")
    ph.set_xlabel("rabbits")
    ph.set_ylabel("foxes")
    ph.set_xlim(0, max(10, R.max()) * 1.1)
    ph.set_ylim(0, max(10, F.max()) * 1.25)
    ph.legend(loc="upper right", fontsize=8)
    fig.tight_layout()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--once", metavar="PNG", help="render one frame to a file and exit")
    ap.add_argument("--tail", type=float, default=None, help="phase portrait shows only the last N seconds")
    ap.add_argument("--interval", type=float, default=0.5, help="refresh period in seconds")
    args = ap.parse_args()

    import matplotlib
    if args.once:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    style.apply()
    fig = plt.figure(figsize=(13, 5.2))
    if args.once:
        draw(fig, args.csv, args.tail)
        fig.savefig(args.once, dpi=130)
        print(f"wrote {args.once}")
        return
    from matplotlib.animation import FuncAnimation
    _anim = FuncAnimation(fig, lambda _i: draw(fig, args.csv, args.tail), interval=int(args.interval * 1000),
                          cache_frame_data=False)
    plt.show()


if __name__ == "__main__":
    main()
