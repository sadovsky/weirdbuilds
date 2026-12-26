"""The model by itself, and the claims the README makes about it."""
import numpy as np
import pytest
from harness import SPECIES, SPCSYM, echo, D


def scalar(taps, fb, y, n):
    """the loop as the chip does it, one sample at a time"""
    c16 = lambda v: (v + 32768) % 65536 - 32768
    clip = lambda v: max(-32768, min(32767, v))
    y = list(y)
    for _ in range(n):
        old = [y[len(y) - D - 7 + i] >> 1 for i in range(8)]
        acc = c16(sum(o * t >> 6 for o, t in zip(old[:7], taps)))
        out = clip(acc + c16(old[7] * taps[7] >> 6)) & ~1
        y.append(clip(c16(out * fb >> 7)) & ~1)
    return np.array(y[D + 7:])


def test_vector_model_equals_scalar():
    for i, (_, taps, fb, *_r) in enumerate(SPECIES):
        row = echo.noise(i)
        a = scalar(taps, fb, np.concatenate([np.zeros(7, int), row]), 3 * D)
        assert np.array_equal(a, echo.stream(taps, fb, 3, row))


def motion(y, fb, lag=40):
    """share of the picture that is a different colour `lag` passes later, allowing for drift"""
    r = echo.levels(y >> 8, fb)[-200 * D:]
    a = lag * (D + 32)
    return min(np.mean(r[a:] != r[a - lag * (D + s):len(r) - lag * (D + s)]) for s in range(-20, 21))


@pytest.mark.parametrize("name", ["HEARTS", "KNOTS", "IVY", "BIG HEARTS"])
def test_overflow_makes_the_creatures(name):
    """Same rule, same noise: the chip keeps moving, one that clips instead stands still."""
    _, taps, fb, *_r = next(s for s in SPECIES if s[0] == name)
    real = motion(echo.stream(taps, fb, 1500, echo.noise(1)), fb)
    clip = motion(echo.stream(taps, fb, 1500, echo.noise(1), wrap=False), fb)
    assert real > .6 and clip < .02


def test_feedback_bounds_the_buffer():
    for _, taps, fb, *_r in SPECIES:
        y = echo.stream(taps, fb, 300, echo.noise(2))
        assert abs(y[D:]).max() <= abs(fb) * 256


def test_volumes():
    assert all(vol <= SPCSYM["VMAX"] for *_x, vol, _ in SPECIES)
