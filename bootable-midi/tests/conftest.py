import concurrent.futures
import hashlib
import os
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

PLAYER_SONGS = ["scale", "ode_to_joy", "minuet_in_g"]
# every (song, disk) pair that gets booted in QEMU
BOOTS = [("beep", "floppy"), ("scale", "floppy"), ("scale", "ide"),
         ("ode_to_joy", "floppy"), ("minuet_in_g", "floppy")]


def out(name: str) -> str:
    return os.path.join(ROOT, "out", name + ".mid")


def sha(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


@pytest.fixture(scope="session")
def built():
    """Rebuild out/*.mid from the sources (nasm + mkmidi.py)."""
    subprocess.run(["make", "-s", "-B", "-C", ROOT, "all"], check=True)
    return {n: out(n) for n in ["beep"] + PLAYER_SONGS}


def _timing_badness(rep) -> float:
    if not rep.get("ok_counts"):
        return float("inf")
    return max(rep["trace_onset_err"]["p95"], rep["boot_vs_trace_onset"]["p95"],
               rep["trace_onset_err"]["max"] / 4, rep["boot_vs_trace_onset"]["max"] / 4)


def _boot_and_compare(name: str, disk: str):
    from compare import compare
    from qemu_boot import boot

    path = out(name)
    if name == "beep":
        return boot(path, disk)
    # Times are host wall-clock times on a machine that may be busy with other
    # things; a QEMU thread that is kept off the CPU for a moment shows up as
    # one late note.  One retry if a run looks disturbed, keep the cleaner one.
    best = None
    for _ in range(2):
        rep = compare(path, boot(path, disk))
        if best is None or _timing_badness(rep) < _timing_badness(best):
            best = rep
        if _timing_badness(best) < 0.020:
            break
    return best


@pytest.fixture(scope="session")
def boots(built):
    """Boot every image once and analyse it.  The player busy-polls the PIT,
    so each QEMU keeps a core busy: two at a time."""
    if not shutil.which("qemu-system-i386"):
        pytest.skip("qemu-system-i386 not installed")
    before = {n: sha(p) for n, p in built.items()}
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        futs = {key: pool.submit(_boot_and_compare, *key) for key in BOOTS}
        results = {key: f.result() for key, f in futs.items()}
    results["sha_before"] = before
    results["sha_after"] = {n: sha(p) for n, p in built.items()}
    return results
