#!/usr/bin/env python3
"""Reference model: the network straight from the definition of its energy.

    E(x) = - sum over pairs of link * x_i * x_j  -  sum of threshold * x_i

A step tries all 144 drawings that differ in one cell, works out the energy of
each from nothing, and takes the lowest if it is lower than now (the first
cell if several are equal).  It knows nothing of fields or running sums, which
is how the ROM does it.

    python3 tools/hopfield_ref.py CAT --mess half --seed 3
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scribbles  # noqa: E402
import sprites  # noqa: E402

NETWORK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "network.bin")
RAW = open(NETWORK, "rb").read()
LINKS = np.frombuffer(RAW, "i1", 144 * 144).reshape(144, 144).astype(float)
THRESHOLDS = np.frombuffer(RAW, "<i2", 144, 144 * 144).astype(float)
PAIRS = np.triu(LINKS, 1)                       # each pair once
ONE_CELL = np.eye(144, dtype=int)


def energy(x):
    """Of one drawing or of many (one per row).  All sums are small whole
    numbers, so floating point is exact."""
    x = np.asarray(x, float)
    return (-((x @ PAIRS) * x).sum(-1) - x @ THRESHOLDS).astype(int)


def recall(x):
    """-> (final drawing, cells in the order they flipped, energies)"""
    x = np.array(x)
    order, energies = [], [int(energy(x))]
    while True:
        after = energy(x ^ ONE_CELL)
        i = int(after.argmin())
        if after[i] >= energies[-1]:
            return x, order, energies
        x[i] ^= 1
        order.append(i)
        energies.append(int(after[i]))


def which(x):
    """The number of the sprite x is, or 255."""
    for n, name in enumerate(sprites.NAMES):
        if list(x) == sprites.bits(name):
            return n
    return 255


def show(x):
    return "\n".join("".join(".#"[v] for v in x[i:i + 12]) for i in range(0, 144, 12))


def main():
    kinds = {k.split()[0]: f for k, f in scribbles.KINDS.items()}
    ap = argparse.ArgumentParser()
    ap.add_argument("sprite", choices=sprites.NAMES)
    ap.add_argument("--mess", choices=kinds, default="half")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    x = kinds[a.mess](np.array(sprites.bits(a.sprite)), np.random.default_rng(a.seed))
    end, order, energies = recall(x)
    n = which(end)
    print(show(x), "\n")
    print(show(end), "\n")
    print(f"{len(order)} flips, energy {energies[0]} to {energies[-1]}:",
          "NO MATCH" if n == 255 else sprites.NAMES[n])


if __name__ == "__main__":
    main()
