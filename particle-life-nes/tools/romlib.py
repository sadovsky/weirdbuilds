"""Symbols of the built ROM: labels from ld65's label file plus the RAM
equates in src/defs.inc. Shared by both test harnesses."""
import os
import re

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ROM_PATH = os.path.join(ROOT, "particle-life.nes")

BTN = {"A": 0x80, "B": 0x40, "SELECT": 0x20, "START": 0x10,
       "UP": 0x08, "DOWN": 0x04, "LEFT": 0x02, "RIGHT": 0x01}


def symbols():
    sym = {}
    with open(os.path.join(ROOT, "src", "defs.inc")) as f:
        for line in f:
            m = re.match(r"^(\w+)\s*=\s*\$([0-9A-Fa-f]+)", line)
            if m:
                sym[m.group(1)] = int(m.group(2), 16)
    with open(os.path.join(ROOT, "build", "particle-life.lbl")) as f:
        for line in f:
            parts = line.split()
            if len(parts) == 3 and parts[0] == "al" and not parts[2].startswith(".@"):
                sym[parts[2].lstrip(".")] = int(parts[1], 16)
    return sym


def prg_bytes():
    with open(ROM_PATH, "rb") as f:
        data = f.read()
    assert data[:4] == b"NES\x1a"
    return data[16:16 + 0x8000]
