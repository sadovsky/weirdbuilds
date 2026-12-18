#!/usr/bin/env python3
"""capture.py - run the polyglot headless in PyBoy and record its soundtrack.

    capture.py ROM -o OUT.u8 [--rate 22050] [--samples N] [--fade 0.75]

Output is raw unsigned 8-bit mono PCM, exactly as it goes into the WAV `data`
chunk. By default N is "however many samples the file has room for"
(file size - 0x8000), so the recording fills banks 2+ completely.

PyBoy hands out signed 8-bit interleaved stereo. The APU's DACs are unipolar,
so the raw signal rides on a large DC offset; like the capacitor on a real Game
Boy's output we remove it with a one-pole high-pass filter. Then the channels
are averaged, multiplied by a fixed GAIN, and re-biased to unsigned. Recording starts
when the boot ROM hands over to the cartridge at $0100. Everything is
deterministic: no input is pressed, so the same ROM always yields the same bytes.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np

BANK01 = 0x8000
GAIN = 4            # fixed, not "normalise": identical ROM -> identical bytes
HPF_HZ = 20.0       # DC-blocking corner frequency


def dc_block(x: np.ndarray, rate: int) -> np.ndarray:
    """y[n] = x[n] - x[n-1] + r * y[n-1], starting from rest at the first sample."""
    r = 1.0 - 2.0 * np.pi * HPF_HZ / rate
    y = np.empty(len(x))
    prev_x, prev_y = float(x[0]), 0.0
    for i, v in enumerate(x.tolist()):
        prev_y = v - prev_x + r * prev_y
        prev_x = v
        y[i] = prev_y
    return y


def open_pyboy(rom: Path, rate: int | None = None):
    warnings.filterwarnings("ignore")
    from pyboy import PyBoy

    kwargs = dict(window="null", sound_emulated=rate is not None, log_level="ERROR")
    if rate is not None:
        kwargs["sound_sample_rate"] = rate
    return PyBoy(str(rom), **kwargs)


def capture(rom: Path, rate: int, samples: int, fade: float = 0.75) -> bytes:
    """Record `samples` mono u8 samples from power-on, fading out the tail."""
    pyboy = open_pyboy(rom, rate)
    booted = []
    pyboy.hook_register(0, 0x0100, lambda ctx: ctx.append(True), booted)
    chunks, have = [], 0
    try:
        # PyBoy first runs its built-in boot ROM (~64 frames, with a start-up
        # chime). That is not the game's soundtrack: skip every frame up to and
        # including the one in which the CPU reaches the cartridge entry point.
        for _ in range(600):
            pyboy.tick(1, False, False)
            if booted:
                break
        else:
            raise RuntimeError("the boot ROM never jumped to $0100")
        while have < samples:
            pyboy.tick(1, False, True)          # one frame, no render, sample sound
            frame = np.array(pyboy.sound.ndarray, dtype=np.int16)   # (n, 2) signed
            chunks.append(frame)
            have += len(frame)
    finally:
        pyboy.stop(save=False)
    stereo = np.concatenate(chunks)[:samples]
    mono = dc_block(stereo.sum(axis=1), rate) * (GAIN / 2.0)
    n_fade = min(int(fade * rate), samples)
    if n_fade:
        mono[-n_fade:] *= np.linspace(1.0, 0.0, n_fade)
    return (np.clip(np.rint(mono), -128, 127) + 128).astype(np.uint8).tobytes()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("rom", type=Path)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--rate", type=int, default=22050)
    ap.add_argument("--samples", type=int, default=None)
    ap.add_argument("--fade", type=float, default=0.75, help="fade-out length in seconds")
    args = ap.parse_args(argv)
    samples = args.samples or args.rom.stat().st_size - BANK01
    pcm = capture(args.rom, args.rate, samples, args.fade)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(pcm)
    a = np.frombuffer(pcm, dtype=np.uint8).astype(np.int16) - 128
    print(f"capture: {args.out}  {len(pcm)} samples  {len(pcm) / args.rate:.2f} s  "
          f"peak={np.abs(a).max()}  rms={np.sqrt((a.astype(float) ** 2).mean()):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
