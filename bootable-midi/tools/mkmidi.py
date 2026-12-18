#!/usr/bin/env python3
"""mkmidi.py - the polyglot linker.

Takes a melody (text score or ordinary .mid), assembles the boot code with
NASM, and writes ONE file that is both a Standard MIDI File and an x86 boot
sector whose code plays the file's own note events on the PC speaker.

    tools/mkmidi.py songs/ode_to_joy.txt -o out/ode_to_joy.mid
    tools/mkmidi.py some.mid -o out/some.mid          # needs mido
    tools/mkmidi.py songs/beep.txt --asm src/beep.asm --tight -o out/beep.mid

It only ever writes the output .mid (and NASM temp files under build/).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smf import (DIVISION, HEADER, LOAD, SECTOR, TRACK_OFF, length_glue,  # noqa: E402
                 tracklen_is_inert, vlq)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_MIN, KEY_MAX = 24, 107      # divisor table starts at C1; B7 is ~3.9 kHz
MAX_SECTORS = 18                # one INT 13h read, one floppy track (sectors 2..18)
STEP = 16                       # the boot code times in steps of 16 ticks (1/192 quarter)
MAX_DELTA = 0xFFF0              # the boot code keeps 16 bits of each delta
MAX_TEMPO = 0x7FFFFF            # us per quarter the boot code can divide (about 7.2 bpm)
MFR_ID = 0x7D                   # "educational / non-commercial" manufacturer id
PROGRAM = 80                    # GM "Lead 1 (square)" - closest thing to a PC speaker
VELOCITY = 100

NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d+)$")
SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


# --------------------------------------------------------------------------
# melody sources -> (notes [(start_tick, end_tick, key)], tempos [(tick, uspq)])
# --------------------------------------------------------------------------

def parse_score(text: str):
    """Text score.  Tokens, whitespace separated; a token starting with `#`
    comments out the rest of the line (so F#4 is still a note):

        C4:1  F#5:0.5  Bb3:1.5   note name, octave (C4 = middle C = key 60) : beats
        R:1                      rest
        @tempo=120               tempo in quarter notes per minute, from here on
        @gate=0.9                fraction of each note that sounds (rest is silence)
        |                        bar line, ignored
    """
    notes, tempos = [], []
    tick, gate = 0, 0.9
    for lineno, line in enumerate(text.splitlines(), 1):
        for tok in line.split():
            if tok.startswith("#"):
                break
            if tok == "|":
                continue
            if tok.startswith("@"):
                name, _, val = tok[1:].partition("=")
                if name == "tempo":
                    tempos.append((tick, round(60e6 / float(val))))
                elif name == "gate":
                    gate = float(val)
                    if not 0 < gate <= 1:
                        raise SystemExit(f"line {lineno}: gate must be in (0, 1]")
                else:
                    raise SystemExit(f"line {lineno}: unknown directive {tok!r}")
                continue
            name, _, beats = tok.partition(":")
            try:
                ticks = round(float(beats) * DIVISION)
            except ValueError:
                raise SystemExit(f"line {lineno}: bad token {tok!r}") from None
            if ticks <= 0:
                raise SystemExit(f"line {lineno}: bad duration in {tok!r}")
            if name.upper() != "R":
                m = NOTE_RE.match(name)
                if not m:
                    raise SystemExit(f"line {lineno}: bad note {tok!r}")
                key = 12 * (int(m.group(3)) + 1) + SEMITONE[m.group(1).upper()]
                key += {"#": 1, "b": -1, "": 0}[m.group(2)]
                notes.append((tick, tick + max(1, round(ticks * gate)), key))
            tick += ticks
    return notes, tempos, tick


def parse_midi(path: str):
    """Any ordinary .mid -> monophonic line: the highest sounding note wins."""
    import mido

    mid = mido.MidiFile(path)
    if mid.ticks_per_beat <= 0:
        raise SystemExit("SMPTE-timed MIDI files are not supported")
    scale = DIVISION / mid.ticks_per_beat
    spans, tempos, active, end_tick = [], [], {}, 0
    for track in mid.tracks:
        tick = 0
        for msg in track:
            tick += msg.time
            t = round(tick * scale)
            end_tick = max(end_tick, t)
            if msg.type == "set_tempo":
                tempos.append((t, msg.tempo))
            elif msg.type in ("note_on", "note_off") and msg.channel != 9:
                k = (msg.channel, msg.note)
                if msg.type == "note_on" and msg.velocity > 0:
                    active.setdefault(k, t)
                elif k in active:
                    spans.append((active.pop(k), t, msg.note))
    tempos.sort()
    # sweep: at every boundary the highest active key sounds
    bounds = sorted({t for s in spans for t in s[:2]})
    notes = []
    for a, b in zip(bounds, bounds[1:]):
        live = [k for s, e, k in spans if s <= a and e >= b]
        if not live:
            continue
        key = max(live)
        if notes and notes[-1][2] == key and notes[-1][1] == a and not any(
                s == a and k == key for s, e, k in spans):
            notes[-1] = (notes[-1][0], b, key)      # same note carrying on
        else:
            notes.append((a, b, key))
    return notes, tempos, end_tick


def quantise(notes, tempos, end_tick):
    """Snap every time to the boot code's 16-tick step (absolute times, so
    nothing accumulates)."""
    def q(t):
        return STEP * round(t / STEP)
    out = []
    for s, e, k in notes:
        s, e = q(s), q(e)
        if out and s < out[-1][1]:
            s = out[-1][1]
        out.append((s, max(e, s + STEP), k))
    return out, [(q(t), u) for t, u in tempos], max(q(end_tick), out[-1][1] if out else 0)


def fit_range(notes):
    """Octave-shift keys the PC speaker table cannot play into range."""
    out = []
    for s, e, k in notes:
        while k < KEY_MIN:
            k += 12
        while k > KEY_MAX:
            k -= 12
        out.append((s, e, k))
    return out


# --------------------------------------------------------------------------
# events
# --------------------------------------------------------------------------

def build_events(notes, tempos, end_tick, program):
    """-> list of (tick, body_bytes, kind) in play order.  body excludes delta
    time; channel events are full (status included) - running status is
    applied during layout."""
    evs = []
    for tick, uspq in tempos:
        if not 0 < uspq <= MAX_TEMPO:
            raise SystemExit(f"tempo {uspq} us/quarter out of range (slowest is about 7.2 bpm)")
        evs.append((tick, 0, b"\xff\x51\x03" + uspq.to_bytes(3, "big")))
    if program is not None:
        evs.append((0, 1, bytes([0xC0, program])))
    prev_end = 0
    for s, e, k in notes:
        if s < prev_end:
            raise SystemExit("internal: melody is not monophonic")
        prev_end = e
        evs.append((s, 3, bytes([0x90, k, VELOCITY])))
        evs.append((e, 2, bytes([0x90, k, 0])))      # note off as 9n vel 0: running status
    evs.sort(key=lambda x: (x[0], x[1]))
    out, last = [], 0
    for tick, _, body in evs:
        delta = tick - last
        while delta > MAX_DELTA:                      # keep deltas inside 16 bits
            out.append((MAX_DELTA, b"\xff\x01\x00"))
            delta -= MAX_DELTA
        out.append((delta, body))
        last = tick
    tail = max(0, end_tick - last)                    # trailing rest before End of Track
    while tail > MAX_DELTA:
        out.append((MAX_DELTA, b"\xff\x01\x00"))
        tail -= MAX_DELTA
    return out, tail


def pad_events(total: int) -> bytes:
    """Sequencer-specific meta event(s) occupying exactly `total` bytes (0 or >= 5)."""
    if total == 0:
        return b""
    if total < 5:
        raise ValueError("a padding event needs at least 5 bytes")
    for n in (total - 4, total - 5):                  # 1- or 2-byte length
        ev = b"\x00\xff\x7f" + vlq(n) + bytes([MFR_ID]) + bytes(n - 1)
        if n >= 1 and len(ev) == total:
            return ev
    half = total // 2                                 # the one size no single event hits
    return pad_events(half) + pad_events(total - half)


def signature_pad(pos: int) -> bytes:
    """Sequencer-specific event starting at file offset `pos` whose data
    covers offsets 510/511 and holds 55 AA there."""
    n = SECTOR - (pos + 4)                            # one length byte: data ends at 511
    if n > 127:                                       # two length bytes; data may run past 511
        n = max(128, SECTOR - (pos + 5))
    if n < 3:
        raise ValueError(f"cannot place the boot signature from offset {pos}")
    head = b"\x00\xff\x7f" + vlq(n)
    data = bytearray(n)
    data[0] = MFR_ID
    sig = SECTOR - 2 - (pos + len(head))
    data[sig:sig + 2] = b"\x55\xaa"
    return head + bytes(data)


# --------------------------------------------------------------------------
# boot code
# --------------------------------------------------------------------------

def assemble(asm: str, org: int) -> bytes:
    os.makedirs(os.path.join(ROOT, "build"), exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=os.path.join(ROOT, "build"), suffix=".bin", delete=False) as f:
        tmp = f.name
    try:
        subprocess.run(["nasm", "-f", "bin", f"-DCODE_ORG={org:#x}", asm, "-o", tmp], check=True)
        with open(tmp, "rb") as f:
            return f.read()
    finally:
        os.unlink(tmp)


def code_event(asm: str) -> tuple[bytes, int, int]:
    """-> (complete FF 04 event incl. delta, code file offset, blob size).

    The length byte(s) of the event are executed, so they are chosen (and
    the blob re-assembled at the matching origin) to be harmless:
      < 128 bytes : `04 nn`     = add al,nn             code at 0x1A
      else        : `04 8x yy`  = add al,8x ; <yy ...>  yy from smf.length_glue
    """
    blob = assemble(asm, LOAD + TRACK_OFF + 4)
    if len(blob) <= 127:
        return b"\x00\xff\x04" + vlq(len(blob)) + blob, TRACK_OFF + 4, len(blob)
    best = None
    for glue_len in (0, 1):
        org = LOAD + TRACK_OFF + 5 + glue_len
        blob = assemble(asm, org)
        for total in range(glue_len + len(blob), 1 << 14):
            glue = length_glue(total & 0x7F)
            if total >= 128 and glue is not None and len(glue) == glue_len:
                if best is None or total < best[0]:
                    best = (total, glue, blob, org - LOAD)
                break
    total, glue, blob, off = best
    data = glue + blob
    data += bytes(total - len(data))
    return b"\x00\xff\x04" + vlq(total) + data, off, len(blob)


# --------------------------------------------------------------------------
# layout
# --------------------------------------------------------------------------

def link(asm: str, events, tail: int, tight: bool) -> tuple[bytes, dict]:
    code_ev, code_off, blob_len = code_event(asm)
    body = bytearray(code_ev)                         # track data, starts at file offset 0x16
    info = {"code_offset": code_off, "code_bytes": blob_len, "code_event_len": len(code_ev)}

    def here() -> int:
        return TRACK_OFF + len(body)

    if here() > SECTOR - 2 - 5:
        raise SystemExit("boot code does not fit in the first sector")

    status = None
    signed = False

    def sign():
        nonlocal signed, status
        info["sig_event_offset"] = here()
        body.extend(signature_pad(here()))
        assert here() >= SECTOR
        signed, status = True, None                   # a meta event cancels running status

    for delta, ev in events:
        if ev[0] < 0xF0 and ev[0] == status:
            enc = vlq(delta) + ev[1:]
        else:
            enc = vlq(delta) + ev
        # the signature pad must start at or before 505 (>= 3 data bytes: id, 55, AA)
        if not signed and here() + len(vlq(delta)) + len(ev) > SECTOR - 7:
            sign()
            enc = vlq(delta) + ev
        body.extend(enc)
        status = ev[0] if ev[0] < 0xF0 else None
    if not signed:
        sign()

    eot = vlq(tail) + b"\xff\x2f\x00"
    natural = len(body) + len(eot)                    # track length with no extra padding
    for trklen in range(natural, MAX_SECTORS * SECTOR - 22 + 1):
        slack = trklen - natural
        if slack and slack < 5:
            continue
        if not tracklen_is_inert(trklen >> 8, trklen & 0xFF):
            continue
        if not tight and (trklen + 22) % SECTOR:
            continue
        break
    else:
        raise SystemExit(f"song too long: needs {natural + 22} bytes, limit is "
                         f"{MAX_SECTORS} sectors ({MAX_SECTORS * SECTOR} bytes)")
    body.extend(pad_events(slack))
    body.extend(eot)
    assert len(body) == trklen
    out = HEADER + b"MTrk" + trklen.to_bytes(4, "big") + bytes(body)
    assert out[510:512] == b"\x55\xaa"
    info.update(size=len(out), track_length=trklen, sectors=-(-len(out) // SECTOR),
                padding=slack, aligned=len(out) % SECTOR == 0)
    return out, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("song", help="text score (.txt) or Standard MIDI File (.mid)")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--asm", default=os.path.join(ROOT, "src", "boot.asm"),
                    help="boot code source (default: src/boot.asm, the player)")
    ap.add_argument("--tight", action="store_true",
                    help="smallest harmless track length instead of a multiple of 512 bytes. "
                         "src/boot.asm needs the aligned size; use this only with code that "
                         "does not load further sectors (src/beep.asm)")
    ap.add_argument("--program", type=int, default=PROGRAM,
                    help="GM program for the MIDI side, 0-127 (default 80, square lead); -1 for none")
    ap.add_argument("-q", "--quiet", action="store_true")
    args = ap.parse_args(argv)

    out_real = os.path.realpath(args.output)
    if out_real.startswith("/dev/") or (os.path.exists(out_real) and not os.path.isfile(out_real)):
        raise SystemExit("refusing to write to a device or non-regular file")

    if args.song.lower().endswith((".mid", ".midi")):
        notes, tempos, end_tick = parse_midi(args.song)
    else:
        with open(args.song) as f:
            notes, tempos, end_tick = parse_score(f.read())
    if not notes:
        raise SystemExit("no notes in the song")
    notes, tempos, end_tick = quantise(fit_range(notes), tempos, end_tick)
    events, tail = build_events(notes, tempos, end_tick, None if args.program < 0 else args.program)
    data, info = link(args.asm, events, tail, args.tight)

    os.makedirs(os.path.dirname(out_real) or ".", exist_ok=True)
    with open(out_real, "wb") as f:
        f.write(data)
    if not args.quiet:
        print(f"{args.output}: {info['size']} bytes ({info['sectors']} sector(s)), "
              f"{len(notes)} notes, code {info['code_bytes']} bytes at {info['code_offset']:#x}, "
              f"track length {info['track_length']:#06x}, {info['padding']} bytes of padding")
    return 0


if __name__ == "__main__":
    sys.exit(main())
