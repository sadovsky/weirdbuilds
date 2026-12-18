"""Shared fixtures. The whole build runs once per session via `make all`."""
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
warnings.filterwarnings("ignore")


@pytest.fixture(scope="session", autouse=True)
def built():
    subprocess.run(["make", "-s", "all"], cwd=ROOT, check=True, capture_output=True)


@pytest.fixture(scope="session")
def root():
    return ROOT


@pytest.fixture(scope="session")
def game(built):
    return ROOT / "out" / "game.wav"


@pytest.fixture(scope="session")
def game_bytes(game):
    return game.read_bytes()


@pytest.fixture(scope="session")
def silent_bytes(built):
    return (ROOT / "build" / "silent.wav").read_bytes()


@pytest.fixture(scope="session")
def rom32k(built):
    return (ROOT / "build" / "game.gb").read_bytes()


@pytest.fixture(scope="session")
def sym(built):
    from verify import load_sym
    return load_sym(ROOT / "build" / "game.sym")


@pytest.fixture
def pyboy(game):
    import capture
    pb = capture.open_pyboy(game)
    yield pb
    pb.stop(save=False)
