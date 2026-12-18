"""Regression: seeded dry-run of the mechanisms -> summary stats vs stored baseline.

Real process runs are not bit-reproducible (the scheduler is part of the
ecology), so the seeded target is model/mech.py, which applies the same rules
without forking.  The committed real logs are checked for invariants instead.
Regenerate the baseline with:  python3 tests/test_regression.py --rebaseline
"""
import glob
import json
import os
import sys

import numpy as np
import pytest

from conftest import ROOT
from model.analyze import load_csv, summarize
from model.mech import Params, simulate

BASELINE = os.path.join(ROOT, "tests", "baseline.json")
SEEDS = [1, 2, 3, 4]


def current():
    runs = [summarize(simulate(Params(), seconds=90, seed=s)) for s in SEEDS]
    return {"cycles": [r["cycles"] for r in runs],
            "mean_period": float(np.mean([r["period"] for r in runs if r["period"]])),
            "mean_amplitude": float(np.mean([r["amplitude"] for r in runs if r["amplitude"]])),
            "R_mean": float(np.mean([r["R_mean"] for r in runs])),
            "F_mean": float(np.mean([r["F_mean"] for r in runs]))}


def test_seeded_dry_run_matches_baseline():
    base, now = json.load(open(BASELINE)), current()
    assert now["cycles"] == base["cycles"]                       # same seed, same code -> same peaks
    for key in ("mean_period", "mean_amplitude", "R_mean", "F_mean"):
        assert now[key] == pytest.approx(base[key], rel=0.02), key


def test_dry_run_is_deterministic():
    a, b = simulate(Params(), seconds=20, seed=7), simulate(Params(), seconds=20, seed=7)
    assert np.array_equal(a, b)
    assert not np.array_equal(a, simulate(Params(), seconds=20, seed=8))


def summary_of(path):
    for line in open(path):
        if line.startswith("# summary "):
            return json.loads(line[len("# summary "):])
    return None


REAL = sorted(glob.glob(os.path.join(ROOT, "runs", "*.csv")))


@pytest.mark.parametrize("path", REAL, ids=[os.path.basename(p) for p in REAL])
def test_committed_real_runs_respect_the_safety_invariants(path):
    d, s = load_csv(path), summary_of(path)
    assert s is not None, "run did not end through the supervisor's normal shutdown"
    assert d["pids_current"].max() <= s["pids_max"]              # never past the fuse
    assert (d["R"] + d["F"]).max() <= 200                        # never past the compile-time cap
    assert s["left_after_kill"] == 0                             # kill switch emptied both species
    assert s["canaries_alive"] == s["canaries"]                  # no bystander was ever hit
    assert np.all(np.diff(d["t"]) >= 0)                          # equal stamps: supervisor caught up after a stall


if __name__ == "__main__" and "--rebaseline" in sys.argv:
    json.dump(current(), open(BASELINE, "w"), indent=1)
    print(open(BASELINE).read())
