import glob
import os
import subprocess
import sys

import pytest

from conftest import ROOT

RUNS = sorted(glob.glob(os.path.join(ROOT, "runs", "m3_*.csv")))


@pytest.mark.skipif(not RUNS, reason="no committed run logs")
def test_live_py_renders_a_frame_from_a_real_log(tmp_path):
    png = tmp_path / "frame.png"
    out = subprocess.run([sys.executable, os.path.join(ROOT, "viz", "live.py"), RUNS[0], "--once", str(png)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "overlay skipped" not in out.stderr
    assert png.stat().st_size > 20_000


def test_live_py_survives_a_log_that_has_only_a_header(tmp_path):
    csv = tmp_path / "empty.csv"
    csv.write_text("# quota=0.42\nt,R,F\n")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "viz", "live.py"), str(csv), "--once",
                          str(tmp_path / "f.png")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
