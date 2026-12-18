#!/usr/bin/env python3
"""qemu_boot.py - boot a .mid in QEMU (headless) and record what the PC speaker did.

    tools/qemu_boot.py out/ode_to_joy.mid              # floppy, padded copy
    tools/qemu_boot.py out/ode_to_joy.mid --disk ide   # hard disk, byte-exact copy

Safety: the .mid is never handed to QEMU.  It is copied to
build/boot/<name>.<disk>.img first (padded to 1440 KiB for the floppy case)
and QEMU only ever sees that regular file.  No host device is touched.

Two recordings come out, both under build/boot/:
  <name>.<disk>.wav         QEMU's `wav` audiodev attached to the PC speaker
  <name>.<disk>.notes.json  every speaker note as (on, off, PIT divisor),
                            from QEMU's I/O-port trace (ports 0x42/0x43/0x61)
                            with host timestamps: exact pitch, ~0.1 ms timing

QEMU quirk: its mixer stops writing to the WAV whenever no voice is active,
and the PC speaker's voice is only active while its gate is on, so rests
would simply be missing from the recording.  An idle Gravis Ultrasound
(`-device gus`) is attached to the same audiodev; its voice is always
active and silent, which keeps the WAV running through the rests.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smf import notes_from_events, parse_strict  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIT_HZ = 1193182
FLOPPY_BYTES = 1440 * 1024
BOOT_TIMEOUT = 30.0         # seconds allowed for the BIOS to reach the first note

TRACE_RE = re.compile(r"@(\d+\.\d+):memory_region_ops_write .* addr 0x([0-9a-f]+) value 0x([0-9a-f]+) size 1 name '(pit|pcspk)'")


class SpeakerTrace:
    """Incremental decoder of PIT channel 2 / port 0x61 writes."""

    def __init__(self):
        self.notes = []         # dicts: on, off, divisor
        self.pending = []       # bytes written to 0x42 since the last 0xB6
        self.divisor = None
        self.gate_on = None     # timestamp while the speaker is on
        self.last_event = None

    def feed(self, line: str):
        m = TRACE_RE.search(line)
        if not m:
            return
        t, addr, val, name = float(m.group(1)), int(m.group(2), 16), int(m.group(3), 16), m.group(4)
        if name == "pit" and addr == 0x43 and val & 0xC0 == 0x80:
            self.pending = []
            self.mode = val
        elif name == "pit" and addr == 0x42:
            self.pending.append(val)
            if len(self.pending) == 2:
                self.divisor = self.pending[0] | self.pending[1] << 8
                if self.gate_on is not None:            # re-tuned while sounding
                    self._close(t)
                    self.gate_on = t
        elif name == "pcspk" and addr == 0x61:
            on = val & 3 == 3
            if on and self.gate_on is None:
                self.gate_on = t
            elif not on and self.gate_on is not None:
                self._close(t)
                self.gate_on = None
        else:
            return
        self.last_event = t

    def _close(self, t):
        self.notes.append({"on": self.gate_on, "off": t, "divisor": self.divisor,
                           "hz": PIT_HZ / self.divisor if self.divisor else 0.0})


def _prefer():
    """Runs in the QEMU child before exec.  All timing is measured in host
    wall-clock time, so ask for some scheduling priority (needs root; it is
    fine if this is refused)."""
    try:
        os.nice(-10)
    except OSError:
        pass


def boot(mid: str, disk: str = "floppy", workdir: str | None = None, extra_tail: float = 0.7,
         wav: bool = True) -> dict:
    """Boot `mid`, wait for the song to finish, return the speaker log."""
    workdir = workdir or os.path.join(ROOT, "build", "boot")
    os.makedirs(workdir, exist_ok=True)
    with open(mid, "rb") as f:
        data = f.read()
    _, events = parse_strict(data)
    expected, duration = notes_from_events(events)

    stem = os.path.join(workdir, f"{os.path.splitext(os.path.basename(mid))[0]}.{disk}")
    img, wav_path, trace_path = stem + ".img", stem + ".wav", stem + ".trace"
    for p in (img, wav_path, trace_path):
        if os.path.exists(p):
            os.unlink(p)
    shutil.copyfile(mid, img)                           # QEMU gets the copy, never the .mid
    if disk == "floppy":
        os.truncate(img, FLOPPY_BYTES)
        drive = ["-drive", f"format=raw,if=floppy,file={img}", "-boot", "a"]
    elif disk == "ide":
        drive = ["-drive", f"format=raw,file={img}", "-boot", "c"]
    else:
        raise ValueError(disk)
    assert os.path.isfile(img) and not img.startswith("/dev/")

    cmd = ["qemu-system-i386", "-display", "none", "-nic", "none", "-m", "16", *drive,
           "-d", "trace:memory_region_ops_write", "-D", trace_path, "-msg", "timestamp=on"]
    if wav:
        cmd += ["-machine", "pcspk-audiodev=snd0", "-audiodev", f"wav,id=snd0,path={wav_path}",
                "-device", "gus,audiodev=snd0"]         # keeps the WAV running through rests
    else:
        cmd += ["-machine", "pcspk-audiodev=snd0", "-audiodev", "none,id=snd0"]

    tr = SpeakerTrace()
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, preexec_fn=_prefer)
    try:
        while not os.path.exists(trace_path):
            if proc.poll() is not None:
                raise RuntimeError("qemu exited early: " + proc.stderr.read().decode())
            time.sleep(0.05)
        with open(trace_path, "r", errors="replace") as log:
            first_note = done = None
            buf = ""
            while True:
                chunk = log.read()
                if chunk:
                    buf += chunk
                    *lines, buf = buf.split("\n")
                    for line in lines:
                        tr.feed(line)
                now = time.time()
                if first_note is None and (tr.notes or tr.gate_on is not None):
                    first_note = now
                if done is None and len(tr.notes) >= len(expected) and tr.gate_on is None:
                    done = now                          # last note is off: just a short tail now
                if first_note is None and now - t0 > BOOT_TIMEOUT:
                    break
                if done is not None and now - done > extra_tail:
                    break
                if first_note is not None and now - first_note > duration * 1.6 + 10:
                    break                               # stuck or far too slow: give up
                if proc.poll() is not None:
                    break
                time.sleep(0.05)
    finally:
        if proc.poll() is None:
            proc.terminate()                            # SIGTERM: QEMU finalises the WAV header
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    with open(trace_path, "r", errors="replace") as log:   # re-read once, complete
        tr = SpeakerTrace()
        for line in log:
            tr.feed(line)
    os.unlink(trace_path)                               # tens of thousands of lines; keep the digest
    result = {"mid": os.path.relpath(mid, ROOT), "disk": disk, "image": img,
              "wav": wav_path if wav and os.path.exists(wav_path) else None,
              "speaker_still_on": tr.gate_on is not None,
              "notes": tr.notes,
              "expected": [{"on": a, "off": b, "key": k} for a, b, k in expected],
              "duration": duration}
    with open(stem + ".notes.json", "w") as f:
        json.dump(result, f, indent=1)
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mid")
    ap.add_argument("--disk", choices=["floppy", "ide"], default="floppy")
    args = ap.parse_args(argv)
    res = boot(args.mid, args.disk)
    n = res["notes"]
    print(f"{args.mid} [{args.disk}]: speaker played {len(n)} notes (file has {len(res['expected'])})")
    if n:
        print(f"  first on at +0.000 s, last off at +{n[-1]['off'] - n[0]['on']:.3f} s; wav: {res['wav']}")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
