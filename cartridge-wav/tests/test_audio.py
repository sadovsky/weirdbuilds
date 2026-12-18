"""The WAV life: what a player hears is what the emulator played."""
import wave

import numpy as np
import pytest

import capture

RATE = 22050


@pytest.fixture(scope="session")
def samples(game_bytes):
    return np.frombuffer(game_bytes[0x8000:], dtype=np.uint8).astype(float) - 128


def spectrum_peaks(x, n=16):
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1 / RATE)
    return [float(freqs[i]) for i in np.argsort(spec)[-n:]]


def has_peak(peaks, hz, tol=4.0):
    return any(abs(p - hz) <= tol for p in peaks)


def test_wave_module_reads_the_recording(game, game_bytes):
    with wave.open(str(game)) as w:
        assert w.getparams()[:4] == (1, 1, RATE, len(game_bytes) - 0x8000)
        assert w.getnframes() / RATE == pytest.approx(46.07, abs=0.01)
        assert w.readframes(w.getnframes()) == game_bytes[0x8000:]


def test_recording_is_music_not_silence(samples):
    per_second = [samples[i:i + RATE].std() for i in range(0, len(samples) - RATE, RATE)]
    assert min(per_second[:45]) > 10             # something is playing in every second
    assert abs(samples.mean()) < 1.0             # DC offset removed
    assert np.abs(samples).max() < 127           # no clipping
    assert np.abs(samples).max() > 64            # but reasonably loud


def test_first_bar_contains_the_written_notes(samples):
    """Bar 1 is A minor: lead starts on E5, arpeggio on A3, bass on A2 (written A3 on CH3)."""
    peaks = spectrum_peaks(samples[3200:3200 + 8192])
    assert has_peak(peaks, 659.26)               # E5, CH1
    assert has_peak(peaks, 220.0)                # A3, CH2
    assert has_peak(peaks, 110.0)                # A2, CH3


def test_song_loops_after_24_bars(samples):
    """The recording is longer than the 45.0 s song, so its last second is bar 1 again."""
    loop = round(2688 * 70224 / 4194304 * RATE)  # 24 bars x 16 steps x 7 frames
    first = spectrum_peaks(samples[3200:3200 + 8192], 6)
    again = spectrum_peaks(samples[3200 + loop:3200 + loop + 8192], 6)
    for hz in first:
        assert has_peak(again, hz, 3.0)


def test_fade_out_ends_on_silence(game_bytes):
    assert set(game_bytes[-64:]) == {0x80}


def test_capture_is_deterministic(game):
    a = capture.capture(game, RATE, 3 * RATE, fade=0)
    b = capture.capture(game, RATE, 3 * RATE, fade=0)
    assert a == b and len(a) == 3 * RATE


def test_wav_is_what_the_emulator_plays(game, game_bytes):
    """The fixed point: boot the final file, record it, get the file's own data chunk back."""
    n = len(game_bytes) - 0x8000
    assert capture.capture(game, RATE, n) == game_bytes[0x8000:]


def test_capture_skips_the_boot_rom(game):
    """Recording starts at the cartridge entry point, so it opens with the game's
    short silent init, not with PyBoy's boot-ROM chime (which would be ~1 s in)."""
    pcm = np.frombuffer(capture.capture(game, RATE, RATE, fade=0), dtype=np.uint8)
    first = int(np.nonzero(pcm != 0x80)[0][0])
    assert 0.05 * RATE < first < 0.25 * RATE


def test_apu_is_on_with_sound_enabled(game):
    pb = capture.open_pyboy(game, RATE)
    try:
        pb.tick(200, False, False)
        assert pb.memory[0xFF26] & 0x80
    finally:
        pb.stop(save=False)
