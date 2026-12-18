#!/usr/bin/env python3
"""verify.py - check every static invariant of a bootable .mid.

    tools/verify.py out/ode_to_joy.mid          # file built around src/boot.asm
    tools/verify.py --shell out/beep.mid        # polyglot shell only (no player rules)

Exit status 0 if everything passes.  Nothing is executed; the x86 side is
checked by disassembling the header with ndisasm.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smf import (DIVISION, HEADER, SECTOR, TRACK_OFF, SMFError, length_glue,  # noqa: E402
                 notes_from_events, parse_strict, tracklen_is_inert)

# What the fixed bytes 0x00..0x13 and 0x16..0x17 must disassemble to.
FIXED_DECODE = [
    (0x00, "dec bp"),
    (0x01, "push sp"),
    (0x02, "push word 0x64"),
    (0x05, "add [bx+si],al"),
    (0x07, "push es"),
    (0x08, "add [bx+si],al"),
    (0x0A, "add [bx+di],al"),
    (0x0C, "or al,0x0"),
    (0x0E, "dec bp"),
    (0x0F, "push sp"),
    (0x10, "jc 0x7d"),
    (0x12, "add [bx+si],al"),
    (0x14, None),               # track length: checked separately
    (0x16, "add bh,bh"),
    (0x18, None),               # add al,<length byte>
]
KEY_MIN, KEY_MAX, MAX_SECTORS, MAX_DELTA, STEP, MAX_TEMPO = 24, 107, 18, 0xFFFF, 16, 0x7FFFFF


def ndisasm(data: bytes) -> list[tuple[int, str, str]]:
    out = subprocess.run(["ndisasm", "-b16", "-"], input=data, capture_output=True, check=True).stdout.decode()
    rows = []
    for line in out.splitlines():
        m = re.match(r"^([0-9A-F]{8})\s+([0-9A-F]+)\s+(.*)$", line)
        if m:
            rows.append((int(m.group(1), 16), m.group(2), m.group(3).strip()))
    return rows


def header_decode(data: bytes, code_off: int) -> str:
    """ndisasm listing of everything the CPU executes before the boot code."""
    return subprocess.run(["ndisasm", "-b16", "-"], input=data[:code_off],
                          capture_output=True, check=True).stdout.decode()


class Report:
    def __init__(self, quiet=False):
        self.failed = 0
        self.quiet = quiet

    def check(self, ok: bool, what: str, detail: str = "") -> bool:
        if not ok:
            self.failed += 1
        if not self.quiet or not ok:
            print(f"  [{'ok' if ok else 'FAIL'}] {what}" + (f" - {detail}" if detail else ""))
        return ok


def verify(data: bytes, shell: bool = False, quiet: bool = False) -> tuple[int, dict]:
    r = Report(quiet)
    info: dict = {}

    # ---- MIDI side --------------------------------------------------------
    r.check(data[:14] == HEADER, "MThd is 4D546864 00000006 0000 0001 0C00 (format 0, 1 track, 3072 tpqn)")
    r.check(data[14:18] == b"MTrk", "MTrk chunk at 0x0E")
    try:
        hdr, events = parse_strict(data)
    except SMFError as e:
        r.check(False, "strict SMF parse", str(e))
        return r.failed, info
    r.check(True, "strict SMF parse", f"{len(events)} events, exact chunk sizes, End of Track last")
    r.check(hdr["division"] == DIVISION, "division is 0x0C00")

    try:
        import mido
        import io
        mid = mido.MidiFile(file=io.BytesIO(data))
        mine = [(e.status, tuple(e.data)) for e in events if e.status < 0xF0]
        theirs = [(m.bytes()[0], tuple(m.bytes()[1:])) for m in mid.tracks[0] if not m.is_meta and m.type != "sysex"]
        ticks_mine = events[-1].tick
        ticks_theirs = sum(m.time for m in mid.tracks[0])
        r.check(mine == theirs and ticks_mine == ticks_theirs, "mido parses it and agrees with the strict parser",
                f"{len(theirs)} channel messages, {ticks_theirs} ticks")
    except ImportError:
        print("  [skip] mido not installed")

    # ---- x86 side ---------------------------------------------------------
    first = events[0]
    ok = first.offset == TRACK_OFF and first.delta == 0 and first.status == 0xFF and first.meta_type == 0x04
    if not r.check(ok, "first event is `00 FF 04` (Instrument Name) at 0x16"):
        return r.failed, info
    len_bytes = first.data_offset - (TRACK_OFF + 3)
    code_len = len(first.data)
    if len_bytes == 1:
        glue = b""
        r.check(True, "code event length is one VLQ byte", f"{code_len} bytes: `04 {code_len:02X}` = add al,{code_len:#x}")
    else:
        b2 = data[TRACK_OFF + 4]
        glue = length_glue(b2) if len_bytes == 2 else None
        ok = glue is not None and data[first.data_offset:first.data_offset + len(glue)] == glue
        r.check(ok, "code event length is two VLQ bytes whose second byte is harmless",
                f"{code_len} bytes: 04 {data[TRACK_OFF + 3]:02X} | {b2:02X}" + (f" {glue.hex()}" if glue else ""))
        glue = glue or b""
    code_off = first.data_offset + len(glue)
    info.update(code_offset=code_off, code_event_len=code_len)

    hh, ll = data[0x14], data[0x15]
    r.check(data[0x12:0x14] == b"\0\0", "track length < 64 KiB (bytes 0x12-0x13 are 00 00)")
    r.check(tracklen_is_inert(hh, ll), "track length low word is a harmless 2-byte instruction (smf.tracklen_is_inert)", f"{hh:02X} {ll:02X}")

    rows = ndisasm(data[:code_off])
    offs = [o for o, _, _ in rows]
    want = [o for o, _ in FIXED_DECODE] + ([TRACK_OFF + 4] if code_off > TRACK_OFF + 4 else [])
    end = rows[-1][0] + len(rows[-1][1]) // 2 if rows else -1
    r.check(offs == want and end == code_off, "header decodes instruction-aligned up to the first code byte",
            f"code starts at {code_off:#x}" if offs == want and end == code_off else f"got offsets {[hex(o) for o in offs]}, end {end:#x}")
    text = dict((o, t) for o, _, t in rows)
    bad = [f"{o:#x}: {text.get(o)!r} != {t!r}" for o, t in FIXED_DECODE if t is not None and text.get(o) != t]
    r.check(not bad, "fixed header bytes decode as in the golden listing", "; ".join(bad))
    tl = text.get(0x14, "")
    dest = tl.split(None, 1)[1].split(",")[0] if " " in tl else ""
    r.check(tl.startswith("cmp") or ("[" not in dest and dest not in ("dx", "dl", "dh")),
            "track length instruction writes no memory and keeps DL (boot drive)", tl)
    r.check(text.get(0x0C) == "or al,0x0" and text.get(0x10, "").startswith("jc"),
            "`or al,0` clears CF before the `jc` hidden in \"rk\"")
    r.check(text.get(0x18, "").startswith("add al,"), "`04 nn` swallows the length byte", text.get(0x18, ""))

    # ---- boot signature ---------------------------------------------------
    r.check(data[510:512] == b"\x55\xaa", "55 AA at offsets 510-511")
    holder = [e for e in events if e.status == 0xFF and e.data_offset <= 510 and e.data_offset + len(e.data) >= 512]
    r.check(len(holder) == 1, "the signature lies inside the data of one meta event",
            f"FF {holder[0].meta_type:02X} at {holder[0].offset:#x}, {len(holder[0].data)} data bytes" if holder else "")
    r.check(code_off + 1 <= 510 and first.end <= 510, "boot code event ends before the signature")

    # ---- what src/boot.asm needs -------------------------------------------
    notes, total = notes_from_events(events)
    info.update(notes=notes, duration=total, size=len(data))
    if not shell:
        sectors = len(data) // SECTOR
        r.check(len(data) % SECTOR == 0, "file size is a whole number of sectors", f"{len(data)} bytes = {sectors} sectors")
        r.check(sectors <= MAX_SECTORS, f"at most {MAX_SECTORS} sectors (one INT 13h read on one floppy track)")
        r.check(hh >> 1 == sectors - 1, "track length byte 0x14 >> 1 == sectors still to load", f"{hh:#04x} >> 1 = {hh >> 1}")
        r.check(all(e.delta <= MAX_DELTA for e in events), "all delta times fit in 16 bits")
        r.check(all(e.delta % STEP == 0 for e in events), f"all delta times are multiples of {STEP} ticks")
        tempos = [int.from_bytes(e.data, "big") for e in events if e.status == 0xFF and e.meta_type == 0x51]
        r.check(all(0 < t <= MAX_TEMPO for t in tempos), "tempos are within what the boot code can divide",
                " ".join(f"{60e6 / t:.0f}" for t in tempos) + " bpm" if tempos else "none (120 bpm default)")
        r.check(not any(e.status & 0xF0 == 0x90 and e.data[1] for e in events[-2:-1]) and
                all(b <= events[-1].tick * 1e9 for _, b, _ in notes), "no note is left sounding at End of Track")
        keys = [k for _, _, k in notes]
        r.check(bool(keys) and KEY_MIN <= min(keys) and max(keys) <= KEY_MAX,
                f"all keys within the divisor table range {KEY_MIN}..{KEY_MAX}",
                f"{min(keys)}..{max(keys)}" if keys else "no notes")
        mono = all(a[1] <= b[0] for a, b in zip(notes, notes[1:]))
        r.check(mono, "melody is monophonic")
        kinds = {e.status & 0xF0 if e.status < 0xF0 else e.status for e in events}
        r.check(kinds <= {0x80, 0x90, 0xC0, 0xFF}, "only event kinds the generator emits",
                " ".join(f"{k:02X}" for k in sorted(kinds)))
    return r.failed, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--shell", action="store_true", help="skip the checks that only apply to src/boot.asm files")
    ap.add_argument("--decode", action="store_true", help="print the ndisasm listing of the header and exit")
    args = ap.parse_args(argv)
    failed = 0
    for path in args.files:
        with open(path, "rb") as f:
            data = f.read()
        if args.decode:
            _, events = parse_strict(data)
            n_len = events[0].data_offset - (TRACK_OFF + 3)
            glue = length_glue(data[TRACK_OFF + 4]) if n_len == 2 else b""
            sys.stdout.write(header_decode(data, events[0].data_offset + len(glue or b"")))
            continue
        print(f"{path}:")
        n, _ = verify(data, shell=args.shell)
        failed += n
        print(f"  => {'PASS' if n == 0 else f'{n} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
