"""Run single-instruction vectors through 6502.sed, many per sed process."""
import json
import os
import subprocess
import sys
from multiprocessing import Pool

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SED = os.environ.get("SED", "sed")
ENV = {**os.environ, "LC_ALL": "C"}


def run_sed(text, *files, script="6502.sed", timeout=600):
    """Run the emulator on `files` plus `text` as stdin; return its output lines."""
    cmd = [SED, "-nuE", "-f", os.path.join(ROOT, script), *files, "-"]
    r = subprocess.run(cmd, input=text, capture_output=True, text=True,
                       env=ENV, timeout=timeout)
    assert not r.stderr, r.stderr[:500]
    return r.stdout.split("\n")[:-1]


def regs_line(pc, a, x, y, s, p, t=0):
    n, v, d, i, z, c = (p >> 7 & 1, p >> 6 & 1, p >> 3 & 1, p >> 2 & 1, p >> 1 & 1, p & 1)
    return (f"p{pc:04X}c{c}a{a:02X}x{x:02X}y{y:02X}s{s:02X}"
            f"n{n}z{z}v{v}d{d}i{i}t{t}o0{{}}|")



def is_io(a):
    """The Apple 1 PIA and its mirrors, the only addresses that are not plain RAM."""
    return a >> 8 == 0xD0 and (a >> 4) & 1 and (a & 15) < 4


def usable(v):
    """Skip vectors that touch the PIA, and taken branches to self (they halt)."""
    ram = v["initial"]["ram"] + v["final"]["ram"]
    if any(is_io(a) for a, _ in ram):
        return False
    code = dict(map(tuple, v["initial"]["ram"]))
    pc = v["initial"]["pc"]
    if code[pc] & 0x1F == 0x10 and code.get((pc + 1) & 0xFFFF) == 0xFE:
        return False
    return True


def check(vectors):
    """Return a list of (name, expected, got) mismatches."""
    text, expect = [], []
    for v in vectors:
        i, f = v["initial"], v["final"]
        text.append("Z")
        text += [f"{a:04X}: {b:02X}" for a, b in i["ram"]]
        text.append(regs_line(i["pc"], i["a"], i["x"], i["y"], i["s"], i["p"], 2))
        want = [regs_line(f["pc"], f["a"], f["x"], f["y"], f["s"], f["p"], 3)]
        for a, b in f["ram"]:
            text.append(f"{a:04X}")
            want.append(f"{b:02X}")
        expect.append(want)
    got = run_sed("\n".join(text) + "\n")
    bad, k = [], 0
    for v, want in zip(vectors, expect):
        g = got[k:k + len(want)]
        k += len(want)
        if g != want:
            bad.append((v["name"], want, g))
    assert k == len(got) or bad, "extra output"
    return bad


def _file(job):
    path, count = job
    with open(path) as f:
        vs = [v for v in json.load(f)[:count] if usable(v)]
    # a few hundred at a time keeps each sed's output small
    bad = [b for k in range(0, len(vs), 500) for b in check(vs[k:k + 500])]
    return os.path.basename(path), len(vs), bad


if __name__ == "__main__":
    # python3 tests/vectors.py path/to/65x02/6502/v1 [per opcode, default all 10,000]
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from ref6502 import OP
    folder, count = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10000
    jobs = [(os.path.join(folder, f"{c:02x}.json"), count) for c in sorted(OP)]
    total = wrong = 0
    with Pool() as pool:
        for name, n, bad in pool.imap(_file, jobs):
            total += n
            wrong += len(bad)
            for b in bad[:2]:
                print(name, *b, sep="\n  ")
    print(f"{total} vectors, {wrong} mismatches")
    sys.exit(wrong > 0)
