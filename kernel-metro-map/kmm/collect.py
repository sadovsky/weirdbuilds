"""Read-only collection of kernel module data into a JSON snapshot.

Nothing here loads, unloads or probes modules, and nothing needs root.
Every source is optional: in a container there may be no /proc/modules and
no /lib/modules at all, and the snapshot then simply records what was missing.

Snapshot format (version 1) keeps the *raw text* of each source so that the
parsers in :mod:`kmm.graph` are the single place where formats are interpreted
and so that a snapshot can be re-parsed after a parser fix.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import platform
import socket
from pathlib import Path

SNAPSHOT_VERSION = 1


def _read(path: Path) -> str | None:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return None


def _holders(sys_module: Path) -> dict[str, list[str]] | None:
    """/sys/module/<m>/holders/ as {module: [modules holding it]} (cross-check)."""
    if not sys_module.is_dir():
        return None
    out: dict[str, list[str]] = {}
    try:
        entries = sorted(os.listdir(sys_module))
    except OSError:
        return None
    for name in entries:
        hdir = sys_module / name / "holders"
        try:
            holders = sorted(os.listdir(hdir))
        except OSError:
            continue
        # only loadable modules have a holders/ dir; built-ins with params don't
        out[name] = holders
    return out


def take_snapshot(root: str | os.PathLike = "/", release: str | None = None,
                  hostname: str | None = None) -> dict:
    """Collect a snapshot. ``root`` lets tests point at a fake filesystem tree."""
    root = Path(root)
    release = release or platform.release()
    hostname = hostname or socket.gethostname()
    moddir = root / "lib" / "modules" / release
    sources = {
        "proc_modules": root / "proc" / "modules",
        "modules_dep": moddir / "modules.dep",
        "modules_builtin": moddir / "modules.builtin",
    }
    snap: dict = {
        "kmm_snapshot": SNAPSHOT_VERSION,
        "uname_r": release,
        "hostname": hostname,
        "machine": platform.machine(),
        "taken_at": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "synthetic": False,
        "missing": [],
    }
    for key, path in sources.items():
        text = _read(path)
        snap[key] = text if text is not None else ""
        if text is None:
            snap["missing"].append(str(Path("/") / path.relative_to(root)))
    holders = _holders(root / "sys" / "module")
    snap["sys_holders"] = holders
    if holders is None:
        snap["missing"].append("/sys/module")
    return snap


def load_snapshot(path: str | os.PathLike) -> dict:
    with open(path) as fh:
        snap = json.load(fh)
    if snap.get("kmm_snapshot") != SNAPSHOT_VERSION:
        raise ValueError(f"{path}: not a kmm snapshot (version {SNAPSHOT_VERSION})")
    for key in ("proc_modules", "modules_dep", "modules_builtin"):
        snap.setdefault(key, "")
    return snap


def dump_snapshot(snap: dict) -> str:
    return json.dumps(snap, indent=1, sort_keys=True) + "\n"
