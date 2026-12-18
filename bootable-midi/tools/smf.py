"""Tiny, strict Standard MIDI File helpers shared by mkmidi.py and verify.py.

Deliberately independent of mido so that verify.py is a second opinion.
"""
from __future__ import annotations

from dataclasses import dataclass

DIVISION = 0x0C00          # 3072 ticks per quarter; decodes as `or al,0`
HEADER = bytes.fromhex("4d546864 00000006 0000 0001 0c00".replace(" ", ""))
LOAD = 0x7C00
TRACK_OFF = 0x16           # file offset of the first track event
SECTOR = 512


def vlq(n: int) -> bytes:
    """Encode a MIDI variable-length quantity."""
    if n < 0 or n >= 1 << 28:
        raise ValueError(f"VLQ out of range: {n}")
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


class SMFError(ValueError):
    pass


@dataclass
class Event:
    offset: int        # file offset of the delta-time
    delta: int
    tick: int          # absolute tick
    status: int        # 0x80..0xEF, 0xF0, 0xF7 or 0xFF
    meta_type: int     # only for 0xFF, else -1
    data: bytes        # data bytes (meta/sysex payload, or 1-2 channel bytes)
    data_offset: int   # file offset of data[0]
    running: bool      # status byte was omitted (running status)
    end: int           # file offset one past the event


def read_vlq(buf: bytes, pos: int, limit: int) -> tuple[int, int]:
    value = 0
    for i in range(4):
        if pos >= limit:
            raise SMFError(f"VLQ runs past the end of the track at {pos:#x}")
        b = buf[pos]
        pos += 1
        value = (value << 7) | (b & 0x7F)
        if not b & 0x80:
            return value, pos
    raise SMFError(f"VLQ longer than 4 bytes at {pos - 4:#x}")


def parse_strict(buf: bytes) -> tuple[dict, list[Event]]:
    """Parse a single-track SMF, rejecting anything sloppy.

    Stricter than most players: exact chunk sizes, no trailing bytes, no
    data bytes without a status, running status cancelled by meta/sysex,
    exactly one End of Track and it must be the last event.
    """
    if len(buf) < 22:
        raise SMFError("file shorter than MThd + MTrk headers")
    if buf[0:4] != b"MThd":
        raise SMFError("missing MThd")
    if int.from_bytes(buf[4:8], "big") != 6:
        raise SMFError("MThd length is not 6")
    fmt = int.from_bytes(buf[8:10], "big")
    ntrks = int.from_bytes(buf[10:12], "big")
    division = int.from_bytes(buf[12:14], "big")
    if fmt != 0 or ntrks != 1:
        raise SMFError(f"expected format 0 with 1 track, got format {fmt}, {ntrks} tracks")
    if division & 0x8000 or division == 0:
        raise SMFError("SMPTE or zero division")
    if buf[14:18] != b"MTrk":
        raise SMFError("missing MTrk")
    trklen = int.from_bytes(buf[18:22], "big")
    end = 22 + trklen
    if end != len(buf):
        raise SMFError(f"track length says the file is {end} bytes, it is {len(buf)}")

    events: list[Event] = []
    pos, tick, status = 22, 0, None
    while pos < end:
        start = pos
        delta, pos = read_vlq(buf, pos, end)
        tick += delta
        if pos >= end:
            raise SMFError(f"event at {start:#x} has no status")
        b = buf[pos]
        running = b < 0x80
        if running:
            if status is None:
                raise SMFError(f"data byte {b:#04x} at {pos:#x} without running status")
        else:
            pos += 1
            status_byte = b
        if not running and status_byte == 0xFF:
            if pos >= end:
                raise SMFError("truncated meta event")
            mtype = buf[pos]
            if mtype >= 0x80:
                raise SMFError(f"bad meta type {mtype:#x} at {pos:#x}")
            n, pos = read_vlq(buf, pos + 1, end)
            if pos + n > end:
                raise SMFError(f"meta event at {start:#x} runs past the track end")
            events.append(Event(start, delta, tick, 0xFF, mtype, buf[pos:pos + n], pos, False, pos + n))
            pos += n
            status = None
            if mtype == 0x2F:
                if n != 0:
                    raise SMFError("End of Track with data")
                if pos != end:
                    raise SMFError(f"End of Track at {start:#x} is not the last event")
            elif mtype == 0x51 and n != 3:
                raise SMFError("Set Tempo length is not 3")
        elif not running and status_byte in (0xF0, 0xF7):
            n, pos = read_vlq(buf, pos, end)
            if pos + n > end:
                raise SMFError("sysex runs past the track end")
            events.append(Event(start, delta, tick, status_byte, -1, buf[pos:pos + n], pos, False, pos + n))
            pos += n
            status = None
        elif not running and status_byte >= 0xF0:
            raise SMFError(f"system status {status_byte:#x} is not allowed in a file (at {pos - 1:#x})")
        else:
            if not running:
                status = status_byte
            need = 1 if status & 0xE0 == 0xC0 else 2
            if pos + need > end:
                raise SMFError("truncated channel message")
            data = buf[pos:pos + need]
            if any(d & 0x80 for d in data):
                raise SMFError(f"status byte inside channel message data at {pos:#x}")
            events.append(Event(start, delta, tick, status, -1, data, pos, running, pos + need))
            pos += need
    if not events or events[-1].status != 0xFF or events[-1].meta_type != 0x2F:
        raise SMFError("track does not end with End of Track")
    return {"format": fmt, "ntrks": ntrks, "division": division, "track_length": trklen}, events


def notes_from_events(events: list[Event], division: int = DIVISION):
    """Return ([(start_s, end_s, key)], total_s) using the tempo map in the events."""
    tempo = 500000
    t = 0.0
    last_tick = 0
    active: dict[int, float] = {}
    notes = []
    for ev in events:
        t += (ev.tick - last_tick) * tempo / division / 1e6
        last_tick = ev.tick
        if ev.status == 0xFF and ev.meta_type == 0x51:
            tempo = int.from_bytes(ev.data, "big")
        elif ev.status & 0xF0 == 0x90 and ev.data[1] > 0:
            active[ev.data[0]] = t
        elif ev.status & 0xF0 == 0x80 or (ev.status & 0xF0 == 0x90 and ev.data[1] == 0):
            if ev.data[0] in active:
                notes.append((active.pop(ev.data[0]), t, ev.data[0]))
    notes.sort()
    return notes, t


# ---- x86 side: is a 2-byte sequence a harmless instruction? ----------------

def _modrm_len(modrm: int) -> int:
    """Length of a 16-bit ModRM operand (ModRM byte + displacement)."""
    mod, rm = modrm >> 6, modrm & 7
    if mod == 3:
        return 1
    if mod == 0:
        return 3 if rm == 6 else 1
    return 2 if mod == 1 else 3


def tracklen_is_inert(hh: int, ll: int) -> bool:
    """True if bytes HH LL decode as exactly one 2-byte instruction that
    writes no memory, does not branch and leaves DX alone (DL is the BIOS
    boot drive, which the boot code still needs).  Other registers and the
    flags may change."""
    arith = hh < 0x40 and (hh & 7) < 6          # 00..3F ALU block, minus push/pop/prefix columns
    if not arith:
        return False
    col = hh & 7
    if col == 4:                                 # op al, imm8
        return True
    if col == 5:                                 # op ax, imm16 -> 3 bytes
        return False
    if _modrm_len(ll) != 1:
        return False
    if hh & 0x38 == 0x38:                        # cmp: nothing is written at all
        return True
    mod, reg, rm = ll >> 6, (ll >> 3) & 7, ll & 7
    if col in (0, 1):                            # op r/m, r : destination is r/m
        if mod != 3:
            return False                         # ... which would be memory
        dest = rm
    else:                                        # op r, r/m : memory is only read
        dest = reg
    if col in (1, 3):
        return dest != 2                         # 16-bit: 2 = DX
    return dest not in (2, 6)                    # 8-bit: 2 = DL, 6 = DH


# second byte of a 2-byte VLQ code length -> bytes that must precede the code
# so that the pair (length byte, prefix) is a harmless instruction.
def length_glue(b: int) -> bytes | None:
    if 0x40 <= b <= 0x4F:                        # inc/dec r16
        return b""
    if 0x50 <= b <= 0x57:                        # push r16
        return b""
    if b in (0x27, 0x2F, 0x37, 0x3F):            # daa das aaa aas
        return b""
    if 0x70 <= b <= 0x7F:                        # jcc +0 : taken or not, same place
        return b"\x00"
    if b in (0x04, 0x0C, 0x14, 0x1C, 0x24, 0x2C, 0x34, 0x3C):   # op al, 0
        return b"\x00"
    return None
