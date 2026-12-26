"""The ROM in two emulators against the model."""
import os
import subprocess
import sys
import numpy as np
import pytest
from harness import ROM, ROOT, SPECIES, SYM, SPCSYM, D, echo, follow

from snesrun import CORES, core_path  # noqa: E402

NAMES = [s[0] for s in SPECIES]


@pytest.mark.parametrize("i", range(len(SPECIES)), ids=NAMES)
def test_species(m, i):
    """Echo buffer, picture and sound of ten seconds of growth, all sample for sample."""
    name, taps, fb, lean, vol, pal = SPECIES[i]
    m.go(i)
    m.run(60)
    m.audio.clear()
    skips = m.mem(2)[SYM["skips"]]                          # a change of species may cost a row
    passes, checked, y, n = follow(m, 600, every=3)
    assert passes > 600 and checked >= 200 * 2 * D
    assert m.mem(2)[SYM["skips"]] == skips, "the sound CPU fell behind"

    # picture: the newest 170 lines are rows of the left buffer, 512 + lean apart
    last = m.word("vline") - 1
    lines = [m.line(last - k) for k in range(170)]
    want = lambda at: echo.levels(y[0][at + np.arange(256) * 2] >> 8, fb)
    at = [a for a in range(n + D - 2600, n + D - 511) if np.array_equal(want(a), lines[0])]
    assert at, "the newest line is not in the model"
    for a in at:
        if all(np.array_equal(want(a - k * (D + lean)), l) for k, l in enumerate(lines)):
            break
    else:
        raise AssertionError("lines do not follow each other")

    # sound: the filter's output times the volume, nothing else
    heard = m.sound()[-20000:]
    e = echo.Echo([taps, taps], [fb, fb], y[:, 7:D + 7], y[:, :7])
    out = np.concatenate([(e.step(), e.out)[1] for _ in range(y.shape[1] // D - 1)], 1) * vol >> 7
    probe = heard[:64].T
    hits = [k for k in np.flatnonzero(out[0] == probe[0, 0]) if np.array_equal(out[:, k:k + 64], probe)]
    assert any(np.array_equal(out[:, k:k + len(heard)], heard.T) for k in hits), "the sound is not the model's"


def test_quiet(m):
    """Loudness has a ceiling that no rule can pass, and Start silences it."""
    m.go(0)
    m.audio.clear()
    for i in range(len(SPECIES)):
        m.press("R", after=60)
    assert abs(m.sound().astype(int)).max() <= 32768 * SPCSYM["VMAX"] // 128
    m.press("LEFT"); m.press("LEFT")                        # to the feedback, and up to 127
    m.run(400, "UP")
    assert m.par()[8] == 127
    m.audio.clear()
    m.run(60)
    a = abs(m.sound().astype(int)).max()
    assert 0 < a <= 32768 * 12 // 128, "an edited rule is held to volume 12"
    m.press("START", after=60)
    m.audio.clear()
    m.run(30)
    assert not m.sound().any()
    m.press("START", after=60)
    m.press("RIGHT"); m.press("RIGHT")
    m.go(1); m.go(0)


def test_buttons(m):
    m.go(0)
    p = m.par()
    m.press("RIGHT"); m.press("UP"); assert m.par()[1] == p[1] + 1
    m.press("DOWN"); m.press("DOWN"); assert m.par()[1] == p[1] - 1
    m.press("LEFT")
    m.press("Y"); assert m.par()[10] == 2
    m.press("SELECT"); assert m.par()[10] == 3
    m.press("Y"); m.press("SELECT"); assert m.par()[10] == 0
    m.press("L"); assert m.mem(2)[SYM["species"]] == len(SPECIES) - 1
    m.press("R"); assert m.par()[:10] == p[:10]


def test_random_rules_live(m):
    """X makes rules that overflow, and most of what they grow keeps moving"""
    moving = 0
    for i in range(8):
        m.run(i * 7 % 13)
        m.press("X", after=450)
        s8 = [v - 256 if v > 127 else v for v in m.par()]
        assert s8[0] == 0 and s8[1:4] == s8[7:4:-1] and -16 <= s8[1] < 16
        assert 1 < echo.overflow(s8[:8], s8[8]) < 1.2
        last = m.word("vline") - 1
        moving += np.mean([np.mean(m.line(last - k) != m.line(last - k - 40)) for k in range(40)]) > .2
    assert moving >= 5, moving
    m.go(1); m.go(0)


def test_timing(m):
    """Both ears, both zooms, both ends of lean: every row is made in time and none is lost"""
    m.go(0)
    m.press("LEFT")                                         # to lean
    for button, lean in (("UP", 32), ("DOWN", -32)):
        m.run(200, button)
        assert m.par()[9] == lean & 255
        for view in ("Y", "SELECT", "Y", "SELECT"):
            m.press(view)
            a, t, skips = m.word("lines"), m.samples(), m.mem(2)[SYM["skips"]]
            m.run(300)
            rows, due = m.word("lines") - a, (m.samples() - t) / (D + lean)
            assert abs(rows - due) < 2 and m.mem(2)[SYM["skips"]] == skips
    m.press("RIGHT")


def test_header():
    assert (ROOT / "echo-creatures.sfc").read_bytes() == ROM, "run make"
    assert len(ROM) == 32768 and ROM[0x7FC0:0x7FD5] == b"ECHO CREATURES       "
    s, c = (int.from_bytes(ROM[a:a + 2], "little") for a in (0x7FDE, 0x7FDC))
    assert s ^ c == 0xFFFF and sum(ROM) & 0xFFFF == s


@pytest.mark.parametrize("core", list(CORES))
def test_pal_and_mashing(core):
    if not os.path.exists(core_path(core)):
        pytest.skip("core not installed")
    r = subprocess.run([sys.executable, str(ROOT / "tests" / "pal_and_mash.py"), core], capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr[-600:]
