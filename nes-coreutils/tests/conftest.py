import os
import random
import subprocess
import sys

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path[:0] = [os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests")]
from asm import assemble  # noqa: E402

TOOLS = ("cat", "rot13", "wc")
REAL = {"cat": ["cat"], "wc": ["wc"], "rot13": ["tr", "A-Za-z", "N-ZA-Mn-za-m"]}


@pytest.fixture(scope="session")
def nesrun(tmp_path_factory):
    exe = tmp_path_factory.mktemp("bin") / "nesrun"
    subprocess.run([os.environ.get("CC", "cc"), "-O2", "-Wall", "-Wextra", "-Werror", "-o", exe,
                    os.path.join(ROOT, "src", "nesrun.c")], check=True)
    return str(exe)


@pytest.fixture(scope="session")
def roms(tmp_path_factory):
    """The three ROMs, assembled now. wc follows this machine's wc on odd bytes."""
    old = subprocess.run(["wc", "-w"], input=b"\1", capture_output=True,
                         env={**os.environ, "LC_ALL": "C"}).stdout.split() == [b"0"]
    folder = tmp_path_factory.mktemp("roms")
    out = {}
    for t in TOOLS:
        image, _, _ = assemble(os.path.join(ROOT, "src", t + ".s"),
                               {"ODD": 2} if old and t == "wc" else {})
        out[t] = str(folder / (t + ".nes"))
        with open(out[t], "wb") as f:
            f.write(image)
    return out


def _samples():
    r = random.Random(1985)
    text = open(os.path.join(ROOT, "src", "nesrun.c"), "rb").read()
    words = b"".join(r.choice([b"nes", b"a", b"  ", b" ", b"\t", b"\n", b"\r\n", b"\v", b"\f", b"."])
                     for _ in range(30000))
    s = {
        "empty": b"", "one byte": b"x", "one newline": b"\n", "one space": b" ",
        "no newline at the end": b"the last line has no end", "only blanks": b" \t\n\v\f\r" * 9,
        "every byte": bytes(range(256)), "every byte between blanks": b" ".join(
            bytes([b]) for b in range(256)),
        "every pair of bytes": bytes(b for a in range(256) for c in range(256) for b in (a, c)),
        "nul bytes": bytes(1000), "all $FF": b"\xff" * 1000,
        "source code": text, "word soup": words, "utf-8": "naïve café ☃ ひと\n".encode() * 50,
        "one long line": b"y" * 300000,
    }
    for n in (255, 256, 257, 65535, 65536, 65537, 131072, 1000003):
        s[f"{n} random bytes"] = r.randbytes(n)
    return s


SAMPLES = _samples()
