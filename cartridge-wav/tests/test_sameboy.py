"""Third emulator: SameBoy's tester. Opt-in: set SAMEBOY_TESTER=/path/to/sameboy_tester."""
import os

import pytest

import sameboy_run

TESTER = os.environ.get("SAMEBOY_TESTER")
pytestmark = pytest.mark.skipif(not TESTER, reason="SAMEBOY_TESTER not set")


def test_sameboy_boots_game_to_title(game):
    dark, log = sameboy_run.run(TESTER, game)
    assert 300 < dark < 160 * 144 // 2
    assert log.strip() == ""


def test_sameboy_boots_m1_to_blank(root):
    dark, log = sameboy_run.run(TESTER, root / "out" / "m1.wav")
    assert dark == 0
