#!/usr/bin/env python3
"""The SNES sound chip's echo loop as integer arithmetic, with no voices playing.

  echo.py --species HEARTS --rows 184 --out hearts.png         from one spark
  echo.py --taps "0 17 88 95 -39 95 88 17" --feedback 48 --noise --skip 300 --out x.png

One pass of the buffer is D = 512 stereo samples (echo length 1, 16 ms). With
y[t] the value written back at sample t, and tap 7 the newest:

  acc  = sum over i = 0..6 of  (y[t-D-7+i] / 2) * tap[i] >> 6
  acc  = acc wrapped to 16 bits                      <- the seven overflow freely
  out  = clip(acc + ((y[t-D] / 2) * tap[7] >> 6)) and an even number
  y[t] = clip(out * feedback >> 7), even             <- back into the buffer
  sound = out * volume >> 7
"""
import argparse
import numpy as np

D = 512


def i16(x):
    return ((x + 32768) & 65535) - 32768


class Echo:
    """B independent mono buffers side by side; step() is one pass of all of them."""

    def __init__(self, taps, feedback, row, tail=None, wrap=True):
        self.taps = np.asarray(taps, np.int32).reshape(-1, 8)
        self.fb = np.asarray(feedback, np.int32).reshape(-1, 1)
        row = np.atleast_2d(np.asarray(row, np.int32))
        n = max(len(self.taps), len(row))
        self.row = np.broadcast_to(row, (n, row.shape[1])).copy()
        self.tail = np.zeros((n, 7), np.int32) if tail is None else np.atleast_2d(np.asarray(tail, np.int32))
        self.wrap = wrap                        # False: a chip that clips where this one wraps
        self.out = None

    def step(self):
        x = np.concatenate([self.tail, self.row], 1) >> 1
        n = self.row.shape[1]
        acc = np.zeros_like(self.row)
        for i in range(7):
            acc += x[:, i:i + n] * self.taps[:, i:i + 1] >> 6
        if self.wrap:
            acc = i16(acc)
        acc += i16(x[:, 7:7 + n] * self.taps[:, 7:8] >> 6)
        self.out = np.clip(acc, -32768, 32767) & ~1
        self.tail = self.row[:, -7:]
        self.row = np.clip(i16(self.out * self.fb >> 7), -32768, 32767) & ~1
        return self.row


def stream(taps, fb, passes, row, wrap=True):
    e = Echo(taps, fb, row, wrap=wrap)
    return np.concatenate([e.step()[0] for _ in range(passes)])


def noise(seed=0, width=D):
    """a buffer with `width` random samples in the middle, like the ROM's sparks"""
    row = np.zeros(D, np.int32)
    a = (D - width) // 2
    row[a:a + width] = np.random.default_rng(seed).integers(-128, 128, width) * 256
    return row


def levels(high, fb):
    """sample high bytes -> colours 1 to 15, 8 is silence. What main.s does."""
    e = max(1, abs(int(fb)))
    v = np.asarray(high, np.int32)
    return 8 + np.sign(v) * np.minimum(7, (15 * np.abs(v) + e) // (2 * e))


def picture(y, fb, lean, rows, zoom=False, start=0):
    """rows of 256 colours, each row 512 + lean samples after the last"""
    o = np.arange(256) + 128 if zoom else np.arange(256) * 2
    at = start + np.arange(rows)[:, None] * (D + lean) + o
    return levels(y[at] >> 8, fb)


def overflow(taps, fb):
    """> 1: a full flat patch overflows in the first seven taps, so nothing can settle"""
    return (sum(taps) - taps[7]) * fb / 16384


def rgb(lv, pal=0):
    import gfx
    return np.array([(0, 0, 0)] + gfx.ramp(gfx.RAMPS[pal]), np.uint8)[lv]


if __name__ == "__main__":
    import build
    from PIL import Image
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--species"); ap.add_argument("--taps"); ap.add_argument("--feedback", type=int, default=48)
    ap.add_argument("--lean", type=int, default=3); ap.add_argument("--palette", type=int, default=0)
    ap.add_argument("--rows", type=int, default=184); ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--noise", action="store_true"); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--clip", action="store_true", help="clip where the chip wraps")
    ap.add_argument("--zoom", action="store_true"); ap.add_argument("--out", required=True)
    o = ap.parse_args()
    if o.species:
        _, taps, fb, lean, _, pal = next(s for s in build.species() if s[0] == o.species.upper())
    else:
        taps, fb, lean, pal = [int(t) for t in o.taps.split()], o.feedback, o.lean, o.palette
    n = o.skip + o.rows
    y = stream(taps, fb, n + n * abs(lean) // D + 3, noise(o.seed, D if o.noise else 32), not o.clip)
    a = rgb(picture(y, fb, lean, o.rows, o.zoom, o.skip * (D + lean)), pal)
    Image.fromarray(a).resize((768, o.rows * 3), 0).save(o.out)
    print(f"{o.out}: overflow {overflow(taps, fb):.2f}")
