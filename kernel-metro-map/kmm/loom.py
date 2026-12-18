"""Thin wrapper around the LOOM binaries (loom, octi, transitmap).

LOOM is not vendored. Build it with scripts/build_loom.sh (pinned commit) and
kmm finds it in third_party/loom/build, or point KMM_LOOM_BIN / --loom-bin at a
directory containing the binaries, or put them on PATH.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

TOOLS = ("loom", "octi", "transitmap")


class LoomNotFound(RuntimeError):
    pass


class LoomError(RuntimeError):
    pass


def find(bin_dir: str | None = None) -> dict[str, str]:
    here = Path(__file__).resolve().parent.parent
    dirs = [bin_dir] if bin_dir else [os.environ.get("KMM_LOOM_BIN"),
                                      here / "third_party" / "loom" / "build"]
    for d in dirs:
        if d and all((Path(d) / t).is_file() for t in TOOLS):
            return {t: str(Path(d) / t) for t in TOOLS}
    if bin_dir:
        raise LoomNotFound(f"no loom, octi and transitmap binaries in {bin_dir}")
    found = {t: shutil.which(t) for t in TOOLS}
    if all(found.values()):
        return found  # type: ignore[return-value]
    raise LoomNotFound(
        "LOOM binaries (loom, octi, transitmap) not found. Run scripts/build_loom.sh, "
        "or set KMM_LOOM_BIN / --loom-bin to the directory that contains them.")


def available(bin_dir: str | None = None) -> bool:
    try:
        find(bin_dir)
        return True
    except LoomNotFound:
        return False


def run(exe: str, args: list[str], stdin: str, timeout: int = 300) -> str:
    try:
        p = subprocess.run([exe, *args], input=stdin.encode(), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise LoomError(f"{Path(exe).name} timed out after {timeout}s") from e
    if p.returncode != 0 or not p.stdout.strip():
        tail = p.stderr.decode(errors="replace").strip().splitlines()[-3:]
        raise LoomError(f"{Path(exe).name} failed (exit {p.returncode}): {' | '.join(tail)}")
    return p.stdout.decode()
