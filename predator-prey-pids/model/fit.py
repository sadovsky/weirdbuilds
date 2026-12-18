"""Fit textbook Rosenzweig-MacArthur parameters r, K, a, h, e, m to logged runs.

The supervisor logs cumulative event counters, so each term can be fitted on
its own instead of guessing all six from two wiggly curves:

  kills / fox / s        vs R   ->  a R / (1 + a h R)       gives a, h
  fox births / kills            ->  e
  fox starvations / fox / s     ->  m   (the machine's m is NOT constant: also reported per R bin)
  (births - starved) / rabbit / s  vs R  ->  r (1 - R/K)    gives r, K

  python3 -m model.fit runs/m3_seed*.csv
"""
from __future__ import annotations

import sys
import numpy as np
from scipy.optimize import curve_fit

from model.analyze import load_csv
from model.rm import RM


def binned_rates(d, bin_s=1.0):
    """Per-bin mean R, F and event counts per second."""
    t = d["t"]
    edges = np.arange(t[0], t[-1], bin_s)
    idx = np.searchsorted(t, edges)
    rows = []
    for a, b in zip(idx[:-1], idx[1:]):
        if b - a < 2:
            continue
        dt = t[b] - t[a]
        rows.append((d["R"][a:b].mean(), d["F"][a:b].mean(),
                     (d["kills"][b] - d["kills"][a]) / dt,
                     (d["births"][b] - d["births"][a]) / dt,
                     (d["starved"][b] - d["starved"][a]) / dt,
                     (d["fox_births"][b] - d["fox_births"][a]) / dt,
                     (d["fox_starved"][b] - d["fox_starved"][a]) / dt))
    return np.array(rows)


def fit(paths, bin_s=1.0) -> dict:
    rows = np.vstack([binned_rates(load_csv(p), bin_s) for p in paths])
    R, F, kills, births, starved, fbirths, fstarved = rows.T
    ok = (F >= 1) & (R >= 1)

    def holling(R_, a, h):
        return a * R_ / (1 + a * h * R_)
    (a, h), _ = curve_fit(holling, R[ok], kills[ok] / F[ok], p0=[0.03, 0.5], bounds=([1e-5, 0], [1, 10]))
    e = fbirths.sum() / max(kills.sum(), 1)
    m = fstarved[ok].sum() / F[ok].sum()
    growth = (births[ok] - starved[ok]) / R[ok]              # per-capita, predation excluded
    slope, r = np.polyfit(R[ok], growth, 1)
    K = -r / slope if slope < 0 else float("inf")

    # how the machine's fox mortality depends on prey density (textbook says: it doesn't)
    m_by_R = []
    qs = np.quantile(R[ok], [0, 1 / 3, 2 / 3, 1])
    for lo, hi in zip(qs[:-1], qs[1:]):
        sel = ok & (R >= lo) & (R <= hi)
        m_by_R.append((float(R[sel].mean()), float(fstarved[sel].sum() / F[sel].sum())))
    out = {"r": float(r), "K": float(K), "a": float(a), "h": float(h), "e": float(e), "m": float(m),
           "m_by_R": m_by_R, "bins": int(ok.sum()), "R_range": (float(R[ok].min()), float(R[ok].max()))}
    if np.isfinite(K) and e > m * h:
        rm = RM(r, K, a, h, e, m)
        out["R_star"] = float(m / (a * (e - m * h)))
        out["hopf_K"] = float(rm.hopf_K())
    return out


if __name__ == "__main__":
    res = fit(sys.argv[1:])
    for k, v in res.items():
        print(f"{k:8s} {v}")
