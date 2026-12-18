#!/usr/bin/env python3
"""compare.py - does the booted PC speaker play what the MIDI file says?

    tools/compare.py out/ode_to_joy.mid            # boots it, renders it, compares

Four views of the same song are lined up note by note:
  file    the note events in the .mid (strict parser, tempo map applied)
  trace   what the boot code wrote to the PIT / speaker ports in QEMU
  boot    QEMU's WAV recording of the PC speaker
  render  the .mid rendered by FluidSynth (a normal software MIDI player)
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys

import numpy as np
from scipy.io import wavfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smf import notes_from_events, parse_strict  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOUNDFONT = "/usr/share/sounds/sf2/FluidR3_GM.sf2"


def key_hz(key: float) -> float:
    return 440.0 * 2 ** ((key - 69) / 12)


def cents(f: float, ref: float) -> float:
    return 1200 * math.log2(f / ref) if f > 0 and ref > 0 else float("inf")


def load_wav(path: str) -> tuple[int, np.ndarray]:
    sr, d = wavfile.read(path)
    x = d.astype(np.float64)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return sr, x


def expected_notes(mid: str):
    with open(mid, "rb") as f:
        _, events = parse_strict(f.read())
    notes, total = notes_from_events(events)
    return [{"on": a, "off": b, "key": k} for a, b, k in notes], total


# ---- QEMU PC speaker WAV: square wave or exact silence -------------------

def speaker_segments(sr: int, x: np.ndarray, hold: float = 0.004):
    """Split the speaker recording at silences -> [(on_s, off_s, hz)]."""
    loud = np.abs(x) > 0.2 * np.abs(x).max() if len(x) and np.abs(x).max() > 0 else np.zeros(len(x), bool)
    n = max(1, int(sr * hold))
    held = np.convolve(loud, np.ones(n), "same") > 0          # bridge the zero crossings
    edges = np.flatnonzero(np.diff(np.concatenate(([0], held.astype(np.int8), [0]))))
    segs = []
    for a, b in zip(edges[::2], edges[1::2]):
        seg = x[a:b]
        zc = np.flatnonzero((seg[:-1] < 0) & (seg[1:] >= 0))
        hz = sr * (len(zc) - 1) / (zc[-1] - zc[0]) if len(zc) > 2 else 0.0
        segs.append(((a + n / 2) / sr, (b - n / 2) / sr, hz))
    return segs


# ---- FluidSynth render: a real instrument sound --------------------------

def render(mid: str, wav: str, sr: int = 44100) -> str:
    os.makedirs(os.path.dirname(wav), exist_ok=True)
    subprocess.run(["fluidsynth", "-ni", "-q", "-r", str(sr), "-g", "1.0", "-F", wav, SOUNDFONT, mid],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wav


def pitch_autocorr(sr: int, seg: np.ndarray, lo_hz: float = 50, hi_hz: float = 4500) -> float:
    """Fundamental of a steady tone by autocorrelation (parabolic peak fit)."""
    seg = seg - seg.mean()
    if len(seg) < 64 or not seg.any():
        return 0.0
    n = len(seg)
    spec = np.fft.rfft(seg, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    ac /= ac[0]
    lo, hi = max(2, int(sr / hi_hz)), min(n - 2, int(sr / lo_hz))
    peak = ac[lo:hi].max()
    # first lag that is nearly as good as the best one = the fundamental period
    cand = np.flatnonzero(ac[lo:hi] >= 0.9 * peak) + lo
    lag = cand[0]
    while lag + 1 < hi and ac[lag + 1] > ac[lag]:
        lag += 1
    a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
    denom = a - 2 * b + c
    shift = 0.5 * (a - c) / denom if denom else 0.0
    return sr / (lag + shift)


def render_notes(sr: int, x: np.ndarray, expected, search: float = 0.08):
    """For each expected note find its attack (steepest rise of the level
    near the expected time) and its pitch -> [(onset_s or None, hz)]."""
    hop = int(sr * 0.002)
    win = int(sr * 0.008)
    idx = np.arange(0, max(1, len(x) - win), hop)
    csum = np.concatenate(([0.0], np.cumsum(x * x)))
    env = np.sqrt((csum[idx + win] - csum[idx]) / win)
    top = env.max() if len(env) else 0.0
    out = []
    for n in expected:
        t, d = n["on"], n["off"] - n["on"]
        a = max(0, int((t - search) * sr / hop))
        b = min(len(env) - 6, int((t + search) * sr / hop))
        onset = None
        if b > a:
            rise = env[a + 5:b + 5] - env[a:b]                # level change over 10 ms
            j = int(np.argmax(rise))
            if rise[j] > 0.1 * top:
                onset = (a + j) * hop / sr + win / sr / 2 + 0.005
        seg = x[int((t + 0.3 * d) * sr):int((t + 0.8 * d) * sr)]
        out.append((onset, pitch_autocorr(sr, seg)))
    return out


# ---- the comparison --------------------------------------------------------

def compare(mid: str, boot_result: dict | None = None, disk: str = "floppy") -> dict:
    """Boot + render + line everything up.  Returns per-note rows and summary numbers."""
    if boot_result is None:
        from qemu_boot import boot
        boot_result = boot(mid, disk)
    expected, total = expected_notes(mid)
    trace = boot_result["notes"]
    rep = {"mid": mid, "expected": len(expected), "trace": len(trace), "rows": [], "duration": total}

    sr, x = load_wav(boot_result["wav"])
    segs = speaker_segments(sr, x)
    rep["boot_segments"] = len(segs)

    # one render per boot recording (several comparisons may run at once)
    rsr, rx = load_wav(render(mid, os.path.splitext(boot_result["wav"])[0] + ".fluidsynth.wav"))
    rnotes = render_notes(rsr, rx, expected)
    rep["render_seconds"] = len(rx) / rsr

    if not (len(expected) == len(trace) == len(segs)):
        rep["ok_counts"] = False
        return rep
    rep["ok_counts"] = True
    t0, w0 = trace[0]["on"], segs[0][0]
    r0 = rnotes[0][0] if rnotes[0][0] is not None else 0.0
    for e, t, s, (ron, rhz) in zip(expected, trace, segs, rnotes):
        ideal = key_hz(e["key"])
        rep["rows"].append({
            "key": e["key"], "on": e["on"], "dur": e["off"] - e["on"],
            "trace_on": t["on"] - t0, "trace_dur": t["off"] - t["on"], "trace_cents": cents(t["hz"], ideal),
            "boot_on": s[0] - w0, "boot_dur": s[1] - s[0], "boot_cents": cents(s[2], ideal),
            "render_on": None if ron is None else ron - r0, "render_cents": cents(rhz, ideal),
        })
    rows = rep["rows"]
    first = rows[0]["on"]

    def stat(vals):
        vals = [abs(v) for v in vals]
        return {"max": float(max(vals)), "median": float(np.median(vals)), "p95": float(np.percentile(vals, 95))}

    span = max(1e-9, rows[-1]["on"] - first)
    rep["trace_cents"] = stat([r["trace_cents"] for r in rows])
    rep["boot_cents"] = stat([r["boot_cents"] for r in rows])
    rep["render_cents"] = stat([r["render_cents"] for r in rows])
    rep["boot_vs_render_cents"] = stat([r["boot_cents"] - r["render_cents"] for r in rows])
    # port trace: the precise timing record
    rep["trace_onset_err"] = stat([r["trace_on"] - (r["on"] - first) for r in rows])
    rep["trace_dur_err"] = stat([r["trace_dur"] - r["dur"] for r in rows])
    rep["trace_drift"] = (rows[-1]["trace_on"] - (rows[-1]["on"] - first)) / span
    # speaker WAV (QEMU's audio engine works in ~10 ms slices)
    rep["boot_onset_err"] = stat([r["boot_on"] - (r["on"] - first) for r in rows])
    rep["boot_dur_err"] = stat([r["boot_dur"] - r["dur"] for r in rows])
    rep["boot_vs_trace_onset"] = stat([r["boot_on"] - r["trace_on"] for r in rows])
    # FluidSynth render
    rep["render_onsets_found"] = sum(r["render_on"] is not None for r in rows)
    found = [r for r in rows if r["render_on"] is not None]
    rep["render_onset_err"] = stat([r["render_on"] - (r["on"] - first) for r in found]) if found else None
    rep["boot_vs_render_onset"] = stat([r["boot_on"] - r["render_on"] for r in found]) if found else None
    return rep


def print_report(rep: dict, verbose: bool = False) -> None:
    print(f"{rep['mid']}: {rep['expected']} notes in the file, {rep['trace']} in the port trace, "
          f"{rep['boot_segments']} in the speaker WAV")
    if not rep["ok_counts"]:
        print("  note counts differ - cannot line the recordings up")
        return
    if verbose:
        print("   # key |  file on   dur | trace on   dur  cents | wav on    dur  cents | render on  cents")
        for i, r in enumerate(rep["rows"]):
            ro = "   -   " if r["render_on"] is None else f"{r['render_on']:7.3f}"
            print(f" {i:3d} {r['key']:3d} | {r['on']:7.3f} {r['dur']:5.3f} | {r['trace_on']:7.3f} {r['trace_dur']:5.3f} "
                  f"{r['trace_cents']:+5.1f} | {r['boot_on']:7.3f} {r['boot_dur']:5.3f} {r['boot_cents']:+5.1f} | "
                  f"{ro} {r['render_cents']:+6.1f}")
    ms = lambda s: f"median {s['median'] * 1e3:.1f} ms, max {s['max'] * 1e3:.1f} ms"   # noqa: E731
    ct = lambda s: f"median {s['median']:.1f}, max {s['max']:.1f} cents"               # noqa: E731
    print(f"  pitch vs equal temperament:  port trace {ct(rep['trace_cents'])}")
    print(f"                               speaker WAV {ct(rep['boot_cents'])}")
    print(f"                               FluidSynth  {ct(rep['render_cents'])}")
    print(f"  speaker WAV vs FluidSynth:   pitch {ct(rep['boot_vs_render_cents'])}")
    if rep["boot_vs_render_onset"]:
        print(f"                               onsets {ms(rep['boot_vs_render_onset'])} "
              f"({rep['render_onsets_found']}/{rep['expected']} attacks found in the render)")
    print(f"  port trace vs file:          onsets {ms(rep['trace_onset_err'])}")
    print(f"                               note lengths {ms(rep['trace_dur_err'])}")
    print(f"                               drift at the last note {rep['trace_drift'] * 100:+.3f} % of {rep['duration']:.1f} s")
    print(f"  speaker WAV vs file:         onsets {ms(rep['boot_onset_err'])}")
    print(f"                               note lengths {ms(rep['boot_dur_err'])}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mid")
    ap.add_argument("--disk", choices=["floppy", "ide"], default="floppy")
    ap.add_argument("-v", "--verbose", action="store_true", help="print the per-note table")
    args = ap.parse_args(argv)
    rep = compare(args.mid, disk=args.disk)
    print_report(rep, args.verbose)
    return 0 if rep["ok_counts"] else 1


if __name__ == "__main__":
    sys.exit(main())
