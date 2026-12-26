#!/usr/bin/env python3
"""loss.py - lose each of the 128 saves in turn and count the files that go with it.

    OUT=build tools/vm.sh 'python3 tools/loss.py /scratch/disk /out/loss.json'
    python3 tools/loss.py --draw build/loss.json docs/loss.svg

Fills a new disk, then mounts it 128 times, read-only, each time with one save's
sectors replaced by device-mapper's `error` target, and reads every file back.
Needs root, so it is meant for tools/vm.sh.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import random
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "savefs-loss-test"


def load_savefs():
    loader = importlib.machinery.SourceFileLoader("savefs", os.path.join(ROOT, "savefs"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("savefs", loader))
    loader.exec_module(module)
    return module


def readable(top, sums):
    good = 0
    for name, want in sums.items():
        try:
            with open(os.path.join(top, name), "rb") as f:
                good += hashlib.sha256(f.read()).hexdigest() == want
        except OSError:
            pass
    return good


def measure(disk, out):
    savefs = load_savefs()
    tool, mnt = savefs.tool, disk + ".mnt"
    script = os.path.join(ROOT, "savefs")
    subprocess.run([script, "make", disk], check=True)
    subprocess.run([script, "mount", disk, mnt], check=True)
    rng, sums = random.Random(1986), {}
    for d in range(6):
        os.mkdir(f"{mnt}/dir{d}")
        for n in range(10):
            name, data = f"dir{d}/file{n}", rng.randbytes(int(rng.paretovariate(1.2) * 3000) % 60000)
            with open(f"{mnt}/{name}", "wb") as f:
                f.write(data)
            sums[name] = hashlib.sha256(data).hexdigest()
    subprocess.run([script, "unmount", disk], check=True)
    survey = savefs.Disk(disk).survey()
    pieces = [0] * savefs.SAVES
    for path, _, blocks in savefs.ext2_files(survey.image()):
        if path[1:] in sums:
            for slot in savefs.saves_of(blocks):
                pieces[slot] += 1

    loops = []
    for slot in range(savefs.SAVES):
        fd = os.open(f"{disk}/{slot:03}.sav", os.O_RDONLY)
        loops.append(savefs.attach(fd, f"{slot:03}.sav", True))
    os.makedirs(mnt, exist_ok=True)
    tool("dmesg", "-n", "1")                    # the kernel has a lot to say about this
    left = []
    for lost in range(-1, savefs.SAVES):        # -1: nothing lost, to check the check
        table = "".join(f"{s * 16} 16 " + ("error\n" if s == lost else f"linear {path} 0\n")
                        for s, (path, _) in enumerate(loops))
        tool("dmsetup", "create", NAME, "--readonly", input=table)
        minor = tool("dmsetup", "info", "-c", "--noheadings", "-o", "minor", NAME).stdout.strip()
        if tool("mount", "-t", "ext2", "-o", "ro", f"/dev/dm-{minor}", mnt, ok=None).returncode == 0:
            left.append(readable(mnt, sums))
            tool("umount", mnt)
        else:
            left.append(None)
        tool("dmsetup", "remove", "--retry", NAME)
    assert left.pop(0) == len(sums), "files were unreadable with every save in place"
    with open(out, "w") as f:
        json.dump({"files": len(sums), "left": left, "pieces": pieces}, f)
    print(left)


def draw(source, target):
    with open(source) as f:
        result = json.load(f)
    total, cell, gap, left, top = result["files"], 38, 3, 20, 74
    width = left * 2 + 16 * (cell + gap) - gap
    height = top + 8 * (cell + gap) + 40

    def shade(lost):
        if lost == 0:
            return "#e8eef4", "#4a5a6a"
        if lost <= 6:
            return ("#c6dbef", "#9ecae1", "#6baed6", "#4292c6", "#2f7ebc", "#1f6aad")[lost - 1], "#08244a"
        return "#b3261e", "#ffffff"

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
           'font-family="system-ui, sans-serif">', f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
           f'<text x="{left}" y="30" font-size="18" font-weight="600" fill="#1b2733">'
           f'Files lost when one save is lost, out of {total}</text>',
           f'<text x="{left}" y="52" font-size="13" fill="#4a5a6a">One square per 8 KB save, 0 at the top left. '
           'X: the drive no longer mounts.</text>']
    for slot, kept in enumerate(result["left"]):
        lost = total if kept is None else total - kept
        fill, ink = shade(lost)
        x, y = left + slot % 16 * (cell + gap), top + slot // 16 * (cell + gap)
        label = "X" if kept is None else str(lost)
        svg.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="4" fill="{fill}"/>'
                   f'<text x="{x + cell / 2}" y="{y + 24}" font-size="14" text-anchor="middle" fill="{ink}">{label}</text>')
    svg.append(f'<text x="{left}" y="{height - 16}" font-size="13" fill="#4a5a6a">'
               'The filesystem\'s own tables are on saves 0 to 4.</text></svg>')
    with open(target, "w") as f:
        f.write("\n".join(svg) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--draw":
        draw(*sys.argv[2:])
    else:
        measure(*sys.argv[1:])
