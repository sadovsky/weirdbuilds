#!/usr/bin/env python3
"""Run a program on 6502.sed and on the reference in lockstep.

The reference runs ahead once and takes a snapshot every CHUNK instructions.
Each chunk is then replayed by its own sed process from that snapshot, with the
trace on, and every register line is compared with the reference. Chunks are
independent, so a program of any length spreads over all cores.

  python3 tests/lockstep.py image.woz                 every instruction
  python3 tests/lockstep.py image.woz --sample 40     40 chunks spread evenly
"""
import argparse
import os
import subprocess
import sys
import time
import zlib
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
import ref6502  # noqa: E402
from vectors import ENV, ROOT, SED, regs_line  # noqa: E402


def image(mem):
    rows = []
    for a in range(0, 65536, 16):
        row = mem[a:a + 16]
        if any(row):
            rows.append(f"{a:04X}: " + " ".join(f"{b:02X}" for b in row))
    return "\n".join(rows) + "\n"


def snapshot(cpu):
    return (cpu.pc, cpu.a, cpu.x, cpu.y, cpu.s, cpu.getp(), zlib.compress(bytes(cpu.m), 1))


def replay(job):
    """Return (chunk number, instructions compared, first mismatch or None)."""
    k, (pc, a, x, y, s, p, packed), count = job
    mem = zlib.decompress(packed)
    ref = ref6502.CPU(mem, apple1=False)
    ref.pc, ref.a, ref.x, ref.y, ref.s = pc, a, x, y, s
    ref.setp(p)
    sed = subprocess.Popen([SED, "-nEf", os.path.join(ROOT, "6502.sed")], env=ENV,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    sed.stdin.write(image(mem) + regs_line(pc, a, x, y, s, p, 1) + "\n")
    sed.stdin.close()
    bad = None
    done = 0
    try:
        for done in range(count):
            got = sed.stdout.readline()
            if not got.startswith(ref.line()):
                bad = (ref.line(), got.strip())
                break
            ref.step()
        else:
            done = count
    except ref6502.Halt:
        done += 1
        got = sed.stdout.readline()
        if not got.startswith("halted: " + ref.line()):
            bad = ("halted: " + ref.line(), got.strip())
    sed.kill()
    sed.stdout.close()
    sed.wait()
    return k, done, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("image")
    ap.add_argument("--chunk", type=int, default=0)
    ap.add_argument("--sample", type=int, default=0, help="only this many chunks")
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    args = ap.parse_args()
    chunk = args.chunk or (2000 if args.sample else 100000)

    t0 = time.time()
    mem, start = ref6502.load(args.image)
    cpu = ref6502.CPU(mem, apple1=False)
    cpu.pc = start
    snaps, n = [], 0
    try:
        while True:
            if n % chunk == 0:
                snaps.append(snapshot(cpu))
            cpu.step()
            n += 1
    except ref6502.Halt as why:
        n += 1
        print(f"reference: {n} instructions, {why} at {cpu.line()}, "
              f"{time.time() - t0:.0f} s", flush=True)
    jobs = [(k, s, chunk) for k, s in enumerate(snaps)]
    if args.sample and args.sample < len(jobs):
        step = (len(jobs) - 1) / (args.sample - 1)
        jobs = [jobs[round(i * step)] for i in range(args.sample)]
    total, t0 = 0, time.time()
    with Pool(args.jobs) as pool:
        for i, (k, done, bad) in enumerate(pool.imap_unordered(replay, jobs), 1):
            total += done
            if bad:
                pool.terminate()
                sys.exit(f"MISMATCH in chunk {k} after {done} instructions\n"
                         f"  reference {bad[0]}\n  sed       {bad[1]}")
            if i % 20 == 0 or i == len(jobs):
                print(f"{i}/{len(jobs)} chunks, {total} instructions identical, "
                      f"{time.time() - t0:.0f} s", flush=True)
    print(f"OK: {total} of {n} instructions identical")


if __name__ == "__main__":
    main()
