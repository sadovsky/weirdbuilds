"""Second emulator: mGBA (libmgba). Skipped when libmgba-dev is not installed."""
import subprocess

import pytest

import mgba_run
import polyglot
import verify


@pytest.fixture(scope="module")
def exe(root):
    p = subprocess.run(["make", "-s", "build/mgba_check"], cwd=root, capture_output=True, text=True)
    if p.returncode:
        pytest.skip("cannot build tools/mgba_check.c (libmgba-dev missing?)")
    return str(root / "build" / "mgba_check")


def test_mgba_boots_m1(exe, root):
    b = mgba_run.boot_check(exe, root / "out/m1.wav", verify.load_sym(root / "build/m1.sym"))
    assert b == {"platform": "GB", "state": 1, "crash": 0, "log": []}


def test_mgba_boots_game_to_title(exe, game, sym):
    b = mgba_run.boot_check(exe, game, sym)
    assert b == {"platform": "GB", "state": 1, "crash": 0, "log": []}


def test_mgba_shows_the_title_text(exe, game):
    vals, _ = mgba_run.run(exe, game, 300, "-", list(range(0x9863, 0x9870)))
    text = bytes(int(vals[f"{a:04X}"], 16) for a in range(0x9863, 0x9870))
    assert text == b"CARTRIDGE.WAV"


def test_mgba_audio_matches_the_wav(exe, game):
    """mGBA's own rendering of the game vs the PyBoy recording in the data chunk."""
    frac, n = mgba_run.audio_agreement(exe, game)
    assert n > 200
    assert frac >= 0.85, f"only {frac:.1%} of windows share a dominant frequency"
