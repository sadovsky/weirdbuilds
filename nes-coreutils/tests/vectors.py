"""Single-instruction vectors for src/cpu.h: registers, memory and cycle count.

  python3 tests/vectors.py path/to/65x02/nes6502/v1 [per opcode, default all 10,000]
"""
import ctypes
import json
import os
import subprocess
import sys
from multiprocessing import Pool

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from asm import OPS  # noqa: E402

CODES = sorted(c for modes in OPS.values() for c in modes.values())


class Cpu(ctypes.Structure):
    _fields_ = [("pc", ctypes.c_uint16)] + [(r, ctypes.c_uint8) for r in "axysp"] \
        + [("ins", ctypes.c_uint64), ("cyc", ctypes.c_uint64)]


def core():
    """Build tests/vec.c and return a function that checks one vector."""
    so = os.path.join(ROOT, "build", f"vec{os.getpid()}.so")
    os.makedirs(os.path.dirname(so), exist_ok=True)
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-shared", "-fPIC", "-o", so,
                    os.path.join(ROOT, "tests", "vec.c")], check=True)
    lib = ctypes.CDLL(so)
    os.unlink(so)
    lib.memory.restype = ctypes.POINTER(ctypes.c_uint8)
    mem = lib.memory()

    def check(v):
        i, f = v["initial"], v["final"]
        for a, b in i["ram"]:
            mem[a] = b
        c = Cpu(i["pc"], i["a"], i["x"], i["y"], i["s"], i["p"], 0, 0)
        lib.step(ctypes.byref(c))
        got = [c.pc, c.a, c.x, c.y, c.s, c.p | 0x30, c.cyc] + [mem[a] for a, _ in f["ram"]]
        n = v["cycles"] if isinstance(v["cycles"], int) else len(v["cycles"])
        want = [f["pc"], f["a"], f["x"], f["y"], f["s"], f["p"] | 0x30, n] \
            + [b for _, b in f["ram"]]
        return got == want or (v["name"], want, got)
    return check


def _file(job):
    path, count = job
    check = core()
    with open(path) as fh:
        vs = json.load(fh)[:count]
    return os.path.basename(path), len(vs), [r for r in map(check, vs) if r is not True]


if __name__ == "__main__":
    folder, count = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 10000
    total = wrong = 0
    with Pool() as pool:
        jobs = [(os.path.join(folder, f"{c:02x}.json"), count) for c in CODES]
        for name, n, bad in pool.imap_unordered(_file, jobs):
            total += n
            wrong += len(bad)
            for b in bad[:2]:
                print(name, *b, sep="\n  ")
    print(f"{total} vectors over {len(CODES)} opcodes, {wrong} mismatches")
    sys.exit(wrong > 0)
