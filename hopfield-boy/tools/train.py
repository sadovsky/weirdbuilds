#!/usr/bin/env python3
"""Work out the weights -> data/network.bin.  Only needed after changing the
sprites; the result is kept in the repository.  Needs numpy.

    python3 tools/train.py              train, quantise, write
    python3 tools/train.py --compare    recall of four ways to choose weights

data/network.bin: 144 x 144 signed bytes (row by row, symmetric, diagonal 0),
then 144 thresholds as little endian 16-bit words.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scribbles  # noqa: E402
import sprites  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "network.bin")
X = np.array([sprites.bits(n) for n in sprites.NAMES])
S = 2 * X - 1                       # the learning rules work on -1 / +1


def no_self(w):
    np.fill_diagonal(w, 0)
    return w


def hebb():
    """Cells that are on together get a link: the textbook rule."""
    return no_self((S.T @ S).astype(float)), np.zeros(144)


def projection():
    """The rule that makes every sprite a resting point, however alike they are."""
    return no_self(np.linalg.pinv(S.astype(float)) @ S), np.zeros(144)


def practised(kinds=True, steps=5000, seed=0):
    """Start from the projection rule, then practise on messy copies: nudge
    each link so that the cells it feeds lean towards the clean sprite.  The
    nudge is averaged over both directions, so the links stay symmetric and
    the energy argument still holds."""
    r = np.random.default_rng(seed)
    w, b = projection()
    w *= 3
    for t in range(steps):
        want = np.tile(S, (6, 1))
        if kinds:
            messy = np.array([scribbles.practice(x, r) for _ in range(6) for x in X])
        else:
            messy = np.array([scribbles.flip(x, r.uniform(0, .35), r) for _ in range(6) for x in X])
        messy = 2 * messy - 1
        push = want / (1 + np.exp(np.clip(want * (messy @ w + b), -30, 30)))
        g = messy.T @ push / len(want)
        rate = .2 if t < steps * .6 else .04
        w = no_self(w + rate * (g + g.T) / 2)
        b += rate * push.mean(0)
    return w, b


def quantise(w, b):
    """-> signed bytes and thresholds for cells that are 0 or 1:
    w(2x - 1) + b  =  2 (w x + (b - sum of w) / 2)."""
    k = 127 / np.abs(w).max()
    w = np.rint(w * k).astype(int)
    return w, np.rint((b * k - w.sum(1)) / 2).astype(int)


def settle(w, t, x):
    """Many drawings at once -> where they come to rest."""
    x = np.array(x)
    h = x @ w + t
    at = np.arange(len(x))
    while True:
        gain = np.where(x > 0, -h, h)
        i = gain.argmax(1)
        go = np.nonzero(gain[at, i] > 0)[0]
        if not len(go):
            return x
        i = i[go]
        x[go, i] ^= 1
        h[go] += np.where(x[go, i] > 0, 1, -1)[:, None] * w[i]


def score(w, t, each=100, seed=99):
    """-> {kind of scribble: share that ends on exactly the sprite meant}"""
    out = {"the sprite itself": float((settle(w, t, X) == X).all(1).mean())}
    for kind, mess in scribbles.KINDS.items():
        r = np.random.default_rng(seed)
        messy = np.array([mess(x, r) for x in X for _ in range(each)])
        out[kind] = float((settle(w, t, messy) == np.repeat(X, each, 0)).all(1).mean())
    return out


def load(path=OUT):
    raw = open(path, "rb").read()
    return (np.frombuffer(raw, "i1", 144 * 144).reshape(144, 144).astype(int),
            np.frombuffer(raw, "<i2", 144, 144 * 144).astype(int))


def main():
    if "--compare" in sys.argv:
        rules = [("Hebb", hebb()), ("projection", projection()), ("practised, noise only", practised(False))]
        table = [(n, score(*quantise(*net))) for n, net in rules] + [("the ROM's", score(*load()))]
        print(" " * 32 + "".join(f"{n:>24}" for n, _ in table))
        for kind in table[0][1]:
            print(f"{kind:32}" + "".join(f"{s[kind]:24.0%}" for _, s in table))
        return
    w, t = quantise(*practised())
    assert (w == w.T).all() and not w.diagonal().any()
    with open(OUT, "wb") as f:
        f.write(w.astype("i1").tobytes() + t.astype("<i2").tobytes())
    for kind, share in score(w, t).items():
        print(f"{share:5.0%}  {kind}")


if __name__ == "__main__":
    main()
