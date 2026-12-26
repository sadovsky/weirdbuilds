#!/usr/bin/env python3
"""Look for rules worth keeping.

  survey.py find --seconds 40        random rules, most promising first
  survey.py lonely --seconds 40      does anything survive in a silence that is stable?
"""
import argparse
import time
import numpy as np
from echo import Echo, D, noise


def gain(taps):
    """largest amplification of any steady tone, at feedback 128"""
    return abs(np.fft.rfft(taps / 128, 256, axis=1)).max(1)


def find(rng, seconds):
    out, end = [], time.time() + seconds
    while time.time() < end:
        taps = rng.integers(-128, 128, (128, 8)) * (rng.random((128, 8)) < rng.choice([.4, .7, 1]))
        fb = np.round(rng.choice([1.01, 1.05, 1.15, 1.3], 128) / np.maximum(gain(taps), .01) * 128) * rng.choice([1, -1], 128)
        ok = abs(fb) < 128
        e = Echo(taps[ok], fb[ok].astype(int), noise(rng.integers(1 << 30)))
        for _ in range(500):
            e.step()
        r = np.array([e.step().copy() for _ in range(200)]).transpose(1, 0, 2).astype(float)
        for t, f, w in zip(taps[ok], fb[ok], r):
            if w.std() < 1500:
                continue
            s = np.fft.fft(w, axis=1)
            same = lambda k: np.fft.ifft((s[k:] * s[:-k].conj()).mean(0)).real / D / (w ** 2).mean()
            near, far = same(1), same(40)
            lean = (int(near.argmax()) + D // 2) % D - D // 2
            p = abs(s[:, :D // 2]) ** 2
            centre = (p * np.arange(D // 2)).sum() / max(p.sum(), 1) * 62.5
            # alike from row to row, changed forty rows on, not too shrill
            out.append((near.max() - far.max() - centre / 16000, near.max(), far.max(), centre, lean, int(f), t))
    out.sort(key=lambda x: -x[0])
    print(f"{len(out)} rules. alike after 1 pass, after 40, centre Hz, lean, feedback, taps")
    for _, a, b, c, lean, f, t in out[:24]:
        print(f"{a:.2f} {b:.2f} {c:6.0f} {lean:4d} {f:5d}   {' '.join(map(str, t))}")


def lonely(rng, seconds):
    tried, left, end = 0, 0, time.time() + seconds
    while time.time() < end:
        taps = rng.integers(-128, 128, (6000, 8)) * (rng.random((6000, 8)) < rng.choice([.5, .7, 1]))
        g = gain(taps)
        best = np.argsort(-abs(taps).sum(1) / np.maximum(g, 1))[:200]      # most room to overflow for their gain
        taps, g = taps[best], g[best]
        fb = np.round(rng.choice([.85, .92, .96, .98], 200) / g * 128)
        ok = fb < 128
        row = noise(rng.integers(1 << 30), 100)
        e = Echo(taps[ok], (fb * rng.choice([1, -1], 200))[ok].astype(int), row)
        for _ in range(500):
            e.step()
        tried += int(ok.sum())
        left += int((abs(e.row).max(1) > 2000).sum())
    print(f"{tried} rules whose silence is stable by 2% or more, each given 100 samples of full noise:")
    print(f"{left} still had anything above 6% of full scale after 500 passes")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["find", "lonely"])
    ap.add_argument("--seconds", type=float, default=40); ap.add_argument("--seed", type=int, default=0)
    o = ap.parse_args()
    globals()[o.what](np.random.default_rng(o.seed), o.seconds)
