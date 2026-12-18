"""Integration test with REAL forks. Opt-in:  ECO_INTEGRATION=1 python3 -m pytest tests/test_integration.py

Uses the container fallback launcher (root + cgroup v1); on a cgroup v2 desktop
run scripts/run.sh by hand as described in the README.  One 20 s run, with
foxes deliberately aimed at bystander processes 20 % of the time.
"""
import json
import os
import subprocess

import pytest

from conftest import ROOT
from model.analyze import load_csv

pytestmark = pytest.mark.skipif(
    os.environ.get("ECO_INTEGRATION") != "1" or os.geteuid() != 0 or not os.path.isdir("/sys/fs/cgroup/cpu"),
    reason="real-fork test: set ECO_INTEGRATION=1 in a throwaway root container with cgroup v1")


def test_twenty_seconds_of_real_ecosystem(tmp_path):
    subprocess.run(["make", "-s", "build/eco"], cwd=ROOT, check=True)
    log = tmp_path / "run.csv"
    out = subprocess.run([os.path.join(ROOT, "scripts", "run-here.sh"), str(log), "--seconds", "20",
                          "--canaries", "3", "--bait", "0.2"], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    summary = json.loads([l for l in out.stderr.splitlines() if l.startswith("eco: {")][0][5:])
    d = load_csv(str(log))

    # population never exceeds pids.max (nor the compile-time cap)
    assert d["pids_current"].max() <= summary["pids_max"]
    assert (d["R"] + d["F"]).max() <= 200
    # no signal leaves rabbits/: every strike aimed at a bystander was refused, and all bystanders lived
    assert summary["refused"] > 0
    assert summary["canaries_alive"] == summary["canaries"] == 3
    assert summary["kills"] > 0 and summary["kills"] + summary["refused"] <= summary["strikes"]
    # no process outlives the scope
    assert summary["left_after_kill"] == 0
    assert "processes left in" in out.stderr and " = 0, cgroup dirs not removed = 0" in out.stderr
    assert "still visible = 0" in out.stderr
