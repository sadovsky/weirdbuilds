#!/usr/bin/env python3
"""Time the ROMs against the real tools: python3 tools/speed.py [file]

Without a file it uses 64 MB of this directory's own source, repeated. Each
figure is the best of three.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ENV = {**os.environ, "LC_ALL": "C"}
REAL = {"cat": "cat", "rot13": "tr A-Za-z N-ZA-Mn-za-m", "wc": "wc"}


def clock(cmd, path):
    best, err = 1e9, b""
    for _ in range(3):
        with open(path, "rb") as f:
            t = time.perf_counter()
            r = subprocess.run(["bash", "-c", cmd + " > /dev/null"], stdin=f,
                               stderr=subprocess.PIPE, env=ENV, cwd=ROOT, check=True)
            best = min(best, time.perf_counter() - t)
            err = r.stderr
    return best, err


def main(path):
    size = os.path.getsize(path)
    print(f"{path}: {size / 1e6:.1f} MB\n")
    print("tool     nesrun    MB/s  Minstr/s  cycles/byte  a real NES     real tool")
    for tool, real in REAL.items():
        t, err = clock(f"./nesrun -t {tool}.nes", path)
        ins, cyc = (int(n) for n in re.findall(rb"(\d+) (?:instructions|cycles)", err))
        console = cyc / 1789773
        t2, _ = clock(real + " | cat" if tool == "cat" else real, path)
        print(f"{tool:6} {t:7.2f} s {size / t / 1e6:7.1f} {ins / t / 1e6:9.0f} {cyc / size:12.1f}"
              f"  {console / 60:7.1f} min {t2:9.3f} s")
    t, _ = clock("./nesrun cat.nes | ./nesrun rot13.nes | ./nesrun wc.nes", path)
    t2, _ = clock("cat | tr A-Za-z N-ZA-Mn-za-m | wc", path)
    print(f"cat|rot13|wc {t:.2f} s, the real three {t2:.2f} s")
    t, _ = clock("for i in {1..200}; do ./nesrun cat.nes < README.md; done", path)
    t2, _ = clock("for i in {1..200}; do cat < README.md; done", path)
    print(f"one short file: {t * 5:.2f} ms with nesrun, {t2 * 5:.2f} ms with cat, process start included")


if len(sys.argv) > 1:
    main(sys.argv[1])
else:
    text = b"".join(open(os.path.join(ROOT, "src", f), "rb").read()
                    for f in sorted(os.listdir(os.path.join(ROOT, "src"))))
    with tempfile.NamedTemporaryFile(prefix="nes-coreutils-") as tmp:
        tmp.write((text * (64000000 // len(text) + 1))[:64000000])
        tmp.flush()
        main(tmp.name)
