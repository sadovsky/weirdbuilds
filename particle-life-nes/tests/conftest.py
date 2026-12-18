import os
import subprocess
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))


def pytest_sessionstart(session):
    """Always test the ROM that the current sources build."""
    subprocess.run(["make", "-C", ROOT, "--no-print-directory"], check=True,
                   stdout=subprocess.DEVNULL)
