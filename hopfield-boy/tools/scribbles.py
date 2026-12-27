"""Messy versions of a sprite: what the network is trained on and tested with.

Every function takes 144 numbers, 0 or 1, and a numpy random generator, and
returns 144 numbers.  WOBBLE is never used in training: it stands in for a
drawing the network has not been prepared for."""
import numpy as np

N = 12


def flip(x, p, r):
    """Every cell is wrong with probability p."""
    return np.where(r.random(x.shape) < p, 1 - x, x)


def outline(x, r=None):
    """Only cells on the edge of the shape."""
    g = np.pad(x.reshape(N, N), 1)
    inner = g[:-2, 1:-1] & g[2:, 1:-1] & g[1:-1, :-2] & g[1:-1, 2:]
    return (g[1:-1, 1:-1] & ~inner & 1).ravel()


def half(x, r):
    """The top, bottom, left or right half; the rest is not drawn."""
    g = x.reshape(N, N).copy()
    g[[np.s_[6:], np.s_[:6], np.s_[:, 6:], np.s_[:, :6]][r.integers(4)]] = 0
    return g.ravel()


def thin(x, r):
    """A random part of the shape, 20 to 70 percent of it, is missing."""
    return x * (r.random(144) >= r.uniform(.2, .7))


def shifted(x, r):
    """Everything one cell up, down, left or right."""
    dy, dx = [(0, 1), (1, 0), (0, -1), (-1, 0)][r.integers(4)]
    g = np.pad(x.reshape(N, N), 1)
    return g[1 - dy:13 - dy, 1 - dx:13 - dx].ravel()


def wobble(x, r):
    """A shaky outline: a third of its cells land one cell off."""
    out = np.zeros((N, N), int)
    for y, c in zip(*np.nonzero(outline(x).reshape(N, N))):
        if r.random() < .35:
            y, c = y + r.integers(-1, 2), c + r.integers(-1, 2)
        out[min(max(y, 0), 11), min(max(c, 0), 11)] = 1
    return out.ravel()


KINDS = {
    "20% of cells wrong": lambda x, r: flip(x, .2, r),
    "30% of cells wrong": lambda x, r: flip(x, .3, r),
    "outline only": lambda x, r: flip(outline(x), .03, r),
    "half of it": lambda x, r: flip(half(x, r), .03, r),
    "thin": thin,
    "one cell off": shifted,
    "one cell off, outline": lambda x, r: shifted(outline(x), r),
    "shaky outline (not trained on)": wobble,
}


def practice(x, r):
    """One training example."""
    if r.random() < .4:
        return flip(x, r.uniform(0, .35), r)
    kind = r.integers(4)
    if kind == 0:
        x = outline(x)
    elif kind == 1:
        x = half(x, r)
    elif kind == 2:
        x = thin(x, r)
    else:
        x = shifted(outline(x) if r.random() < .4 else x, r)
    return flip(x, r.uniform(0, .08), r)
