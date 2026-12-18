"""Milestone 1: the 64 KB header polyglot (halt loop + 440 Hz tone)."""
import wave

import numpy as np
import pytest

import capture
import verify


@pytest.fixture(scope="module")
def m1(root):
    return root / "out" / "m1.wav"


def test_m1_verifies(m1, root, capsys):
    assert verify.main([str(m1), "--sym", str(root / "build/m1.sym")]) == 0
    assert "FAIL" not in capsys.readouterr().out


def test_m1_is_64k_mbc5(m1):
    d = m1.read_bytes()
    assert len(d) == 0x10000 and d[0x147] == 0x19 and d[0x148] == 0x01


def test_m1_tone_is_440_hz(m1):
    with wave.open(str(m1)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (22050, 1, 1)
        assert w.getnframes() == 32768                      # 1.49 s
        x = np.frombuffer(w.readframes(32768), dtype=np.uint8).astype(float) - 128
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    peak = np.fft.rfftfreq(len(x), 1 / 22050)[np.argmax(spec)]
    assert peak == pytest.approx(440.0, abs=1.0)


def test_m1_boots_to_blank_screen_and_stays_silent(m1, root):
    sym = verify.load_sym(root / "build/m1.sym")
    pb = capture.open_pyboy(m1, 22050)
    try:
        pb.tick(300, True, True)
        assert pb.memory[sym["wState"]] == 1
        assert pb.memory[sym["wCrash"]] == 0
        assert pb.memory[0xFF40] & 0x80 == 0                # LCD off
        assert len(pb.screen.image.convert("L").getcolors()) == 1   # one flat colour
        assert not np.array(pb.sound.ndarray).any()
    finally:
        pb.stop(save=False)
