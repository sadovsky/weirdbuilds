#!/usr/bin/env python3
"""sameboy_run.py - optional third emulator: SameBoy's headless tester.

    sameboy_run.py SAMEBOY_TESTER FILE {title|blank}

Copies FILE to a scratch directory (the tester writes its screenshot next to
the ROM), runs `sameboy_tester --dmg --length 8`, and checks the final frame:
`title` expects dark text on a light background, `blank` expects one flat colour.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image


def run(tester: str, rom: Path, seconds: int = 8) -> tuple[int, str]:
    """-> (number of dark pixels in the last frame, tester log text)."""
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / rom.name
        shutil.copy(rom, copy)
        subprocess.run([tester, "--dmg", "--length", str(seconds), str(copy)],
                       check=True, capture_output=True, timeout=300)
        img = Image.open(copy.with_suffix(".bmp")).convert("L")
        log = copy.with_suffix(".log")
        dark = sum(n for n, c in img.getcolors() if c < 128)
        return dark, log.read_text() if log.exists() else ""


def main() -> int:
    tester, rom, expect = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
    dark, log = run(tester, rom)
    ok = (300 < dark < 160 * 144 // 2) if expect == "title" else dark == 0
    print(f"sameboy: {rom}: {dark} dark pixels, expected {expect}  [{'ok' if ok else 'FAIL'}]")
    if log.strip():
        print("   tester log:", " / ".join(log.split("\n")).strip(" /"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
