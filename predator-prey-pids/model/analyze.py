"""Summary statistics for a run: cycles, period, amplitude, extinction times.

A "cycle" is a prominent peak of the smoothed rabbit count that happens before
either species first hits zero.  Prominent = stands at least `min_prom` animals
AND 30 % of the mean above the neighbouring troughs, so shot noise on a flat
equilibrium is not counted as cycling.
"""
from __future__ import annotations

import csv
import numpy as np
from scipy.signal import find_peaks


def load_csv(path: str) -> dict[str, np.ndarray]:
    """Load a supervisor CSV (lines starting with '#' are comments)."""
    with open(path) as fh:
        rows = list(csv.DictReader(line for line in fh if not line.startswith("#")))
    if not rows:
        raise ValueError(f"{path}: no data rows")
    return {k: np.array([float(r[k]) for r in rows]) for k in rows[0]}


def smooth(x: np.ndarray, t: np.ndarray, window_s: float = 1.0) -> np.ndarray:
    dt = float(np.median(np.diff(t))) if len(t) > 1 else 1.0
    n = max(1, int(round(window_s / dt)))
    if n == 1 or len(x) < n:
        return x.astype(float)
    pad = np.pad(x.astype(float), (n // 2, n - 1 - n // 2), mode="edge")
    return np.convolve(pad, np.ones(n) / n, mode="valid")


def first_zero(t: np.ndarray, x: np.ndarray) -> float | None:
    idx = np.flatnonzero(x <= 0)
    return float(t[idx[0]]) if len(idx) else None


def summarize(data, min_prom: float = 8.0) -> dict:
    """data: dict with t,R,F arrays, or an (n,3) array of t,R,F."""
    if isinstance(data, dict):
        t, R, F = data["t"], data["R"], data["F"]
    else:
        t, R, F = data[:, 0], data[:, 1], data[:, 2]
    r_ext, f_ext = first_zero(t, R), first_zero(t, F)
    ends = [x for x in (r_ext, f_ext) if x is not None]
    t_end = min(ends) if ends else float(t[-1])
    keep = t <= t_end
    tt, Rs = t[keep], smooth(R[keep], t[keep])
    out = {"duration": round(float(t[-1]), 2), "rabbit_extinct_at": r_ext,
           "fox_extinct_at": f_ext, "cycles": 0, "period": None, "amplitude": None,
           "R_mean": round(float(R[keep].mean()), 1), "F_mean": round(float(F[keep].mean()), 1),
           "R_max": int(R.max()), "F_max": int(F.max())}
    if len(Rs) < 5:
        return out
    prom = max(min_prom, 0.3 * float(Rs.mean()))
    dt = float(np.median(np.diff(tt)))
    peaks, props = find_peaks(Rs, prominence=prom, distance=max(1, int(2.0 / dt)))
    out["cycles"] = int(len(peaks))
    if len(peaks) >= 2:
        out["period"] = round(float(np.mean(np.diff(tt[peaks]))), 2)
    if len(peaks):
        out["amplitude"] = round(float(np.mean(props["prominences"])), 1)
    return out


if __name__ == "__main__":
    import json
    import sys
    for path in sys.argv[1:]:
        print(path, json.dumps(summarize(load_csv(path))))
