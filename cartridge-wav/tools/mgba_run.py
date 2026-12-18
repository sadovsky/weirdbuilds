#!/usr/bin/env python3
"""mgba_run.py - second-opinion checks in mGBA via tools/mgba_check.c.

    mgba_run.py MGBA_CHECK FILE SYMFILE

1. mGBA recognises the .wav as a Game Boy ROM, boots it for 300 frames, the
   game reaches its title state, no RST $38 crash, and mGBA logs nothing.
2. (game only) mGBA's own audio output for the full length is compared with the
   WAV data chunk (which PyBoy recorded): in what fraction of 186 ms windows do
   both have the same dominant frequency?
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import polyglot  # noqa: E402
from verify import load_sym  # noqa: E402

WINDOW = 4096
FPS = 4194304 / 70224


def run(exe: str, rom: Path, frames: int, audio: str, addrs: list[int]):
    p = subprocess.run([exe, str(rom), str(frames), audio] + [f"{a:04X}" for a in addrs],
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"mgba_check failed: {p.stderr.strip()}")
    known = {}
    extra = []
    for line in p.stdout.splitlines():
        key, _, val = line.partition("=")
        if _ and (key in ("platform", "pc") or len(key) == 4):
            known[key] = val
        else:
            extra.append(line)
    return known, extra + p.stderr.splitlines()


def boot_check(exe: str, rom: Path, sym: dict[str, int]) -> dict:
    vals, log = run(exe, rom, 300, "-", [sym["wState"], sym["wCrash"]])
    return {
        "platform": vals["platform"],
        "state": int(vals[f"{sym['wState']:04X}"], 16),
        "crash": int(vals[f"{sym['wCrash']:04X}"], 16),
        "log": log,
    }


def dominant_bins(x: np.ndarray) -> np.ndarray:
    win = np.hanning(WINDOW)
    out = []
    for i in range(0, len(x) - WINDOW, WINDOW):
        spec = np.abs(np.fft.rfft(x[i:i + WINDOW] * win))
        spec[:8] = 0                       # ignore DC / sub-40 Hz
        out.append(int(np.argmax(spec)))
    return np.array(out)


def audio_agreement(exe: str, rom: Path) -> tuple[float, int]:
    data = rom.read_bytes()
    wav = np.frombuffer(data[polyglot.BANK01:], dtype=np.uint8).astype(float) - 128
    rate = int.from_bytes(data[0x18:0x1C], "little")
    frames = int(len(wav) / rate * FPS) + 2
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "mgba.s16"
        run(exe, rom, frames, str(raw), [])
        mg = np.fromfile(raw, dtype="<i2").astype(float)
    n = min(len(wav), len(mg)) - rate      # leave out the faded tail
    a, b = dominant_bins(wav[:n]), dominant_bins(mg[:n] - mg[:n].mean())
    return float((np.abs(a - b) <= 1).mean()), len(a)


def main() -> int:
    exe, rom, sym_path = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    sym = load_sym(sym_path)
    b = boot_check(exe, rom, sym)
    ok = b["platform"] == "GB" and b["state"] == 1 and b["crash"] == 0 and not b["log"]
    print(f"mgba: {rom}: platform={b['platform']} wState={b['state']} "
          f"wCrash=${b['crash']:02X} log lines={len(b['log'])}  [{'ok' if ok else 'FAIL'}]")
    for line in b["log"]:
        print("   mGBA:", line)
    if "wScore" in sym:
        frac, n = audio_agreement(exe, rom)
        good = frac >= 0.85
        ok = ok and good
        print(f"mgba: dominant frequency matches the WAV in {frac:.1%} of {n} windows "
              f"[{'ok' if good else 'FAIL'}]")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
