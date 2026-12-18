#!/usr/bin/env python3
"""verify.py - check every invariant of a WAV/Game Boy polyglot.

    verify.py FILE [--silent PASS1] [--sym SYMFILE] [--self-capture]

  WAV side   python `wave`, ffprobe and sox agree; RIFF size; chunk walk
  GB side    logo, header checksum, global checksum, ROM size byte, MBC5
  --silent   bank identity: banks 0-1 of FILE equal those of the silent build
  --sym      boot test: 300 frames in PyBoy, reaches the title, no RST $38
  --self-capture   fixed point: booting FILE and recording it reproduces
                   FILE's own data chunk byte for byte

Exit status 0 only if every check passes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import polyglot  # noqa: E402

# SHA-256 of the 48 logo bytes at $0104. A hash, not the logo: the bytes
# themselves are only ever written by rgbfix at build time.
LOGO_SHA256 = "daf4cabdc852baa0291849203f0b41fd0b4ecd58e0d7aff4a509f5de4d7f9a2e"
GLOBAL_CHECKSUM = slice(0x14E, 0x150)


def parse_chunks(data: bytes):
    """Walk the RIFF chunk list -> [(id, header_offset, size)]. Raises on bad structure."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE file")
    chunks, pos = [], 12
    while pos < len(data):
        if pos + 8 > len(data):
            raise ValueError(f"truncated chunk header at ${pos:X}")
        cid, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        chunks.append((cid, pos, size))
        pos += 8 + size + (size & 1)
    if pos != len(data):
        raise ValueError(f"chunks end at ${pos:X}, file ends at ${len(data):X}")
    return chunks


def load_sym(path: Path) -> dict[str, int]:
    sym = {}
    for line in path.read_text().splitlines():
        line = line.split(";")[0].strip()
        if line:
            addr, name = line.split()
            sym[name] = int(addr.split(":")[1], 16)
    return sym


def bank_diff(a: bytes, b: bytes) -> list[int]:
    """Offsets in banks 0-1 where two builds differ, ignoring the global checksum."""
    return [i for i in range(polyglot.BANK01)
            if a[i] != b[i] and not GLOBAL_CHECKSUM.start <= i < GLOBAL_CHECKSUM.stop]


class Report:
    def __init__(self):
        self.failed = 0

    def check(self, name: str, ok: bool, detail: str = ""):
        self.failed += not ok
        print(f"  [{'ok' if ok else 'FAIL'}] {name}{'  - ' + detail if detail else ''}")


def check_wav(path: Path, data: bytes, r: Report):
    print("WAV side")
    size = len(data)
    r.check("riff_size == len - 8", struct.unpack_from("<I", data, 4)[0] == size - 8)
    try:
        chunks = parse_chunks(data)
        ids = [c[0] for c in chunks]
        r.check("chunk list is fmt, JUNK, data and ends exactly at EOF",
                ids == [b"fmt ", b"JUNK", b"data"], " ".join(i.decode() for i in ids))
        r.check("chunks are word-aligned",
                all(off % 2 == 0 and sz % 2 == 0 for _, off, sz in chunks),
                ", ".join(f"{i.decode().strip()}@${o:X}+${s:X}" for i, o, s in chunks))
        d = chunks[-1]
        r.check("data header at $7FF8, samples start at $8000 (bank 2)",
                d[1] == polyglot.DATA_HDR and d[2] == size - polyglot.BANK01)
        j = chunks[1]
        r.check("JUNK covers $002C-$7FF7",
                j[1] == polyglot.JUNK_HDR and j[2] == polyglot.JUNK_SIZE)
    except ValueError as e:
        r.check("RIFF structure", False, str(e))
        return

    with wave.open(str(path)) as w:
        py = (w.getframerate(), w.getnchannels(), w.getnframes())
        r.check("python wave opens it", w.getsampwidth() == 1 and w.getcomptype() == "NONE",
                f"{py[0]} Hz, {py[1]} ch, {py[2]} frames")
        r.check("wave reads the samples that sit in banks 2+",
                w.readframes(py[2]) == data[polyglot.BANK01:])
    dur = py[2] / py[0]

    if shutil.which("ffprobe"):
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_name,sample_rate,channels:format=duration,format_name",
             "-of", "json", str(path)], capture_output=True, text=True)
        try:
            info = json.loads(out.stdout)
            s = info["streams"][0]
            ff = (int(s["sample_rate"]), int(s["channels"]), float(info["format"]["duration"]))
            r.check("ffprobe agrees (rate, channels, duration)",
                    ff[:2] == py[:2] and abs(ff[2] - dur) < 0.01 and s["codec_name"] == "pcm_u8"
                    and not out.stderr.strip(),
                    f"{s['codec_name']} {ff[0]} Hz {ff[1]} ch {ff[2]:.3f} s")
        except (KeyError, IndexError, ValueError) as e:
            r.check("ffprobe agrees", False, f"{e!r} {out.stderr.strip()}")
    else:
        r.check("ffprobe agrees", False, "ffprobe not installed")

    if shutil.which("sox"):
        q = lambda flag: subprocess.run(["sox", "--i", flag, str(path)],
                                        capture_output=True, text=True)
        res = [q(f) for f in ("-r", "-c", "-s", "-b")]
        try:
            sx = tuple(int(x.stdout) for x in res)
            r.check("sox --i agrees (rate, channels, samples)",
                    sx[:3] == py and sx[3] == 8 and not any(x.stderr.strip() for x in res),
                    f"{sx[0]} Hz {sx[1]} ch {sx[2]} samples {sx[3]}-bit")
        except ValueError:
            r.check("sox --i agrees", False, res[0].stderr.strip())
    else:
        r.check("sox --i agrees", False, "sox not installed")


def check_gb(data: bytes, r: Report):
    print("Game Boy side")
    size = len(data)
    r.check("entry point at $0100 is nop; jp", data[0x100] == 0x00 and data[0x101] == 0xC3)
    r.check("Nintendo logo is byte-exact (by SHA-256)",
            hashlib.sha256(data[0x104:0x134]).hexdigest() == LOGO_SHA256)
    r.check("cartridge type is MBC5 ($19)", data[0x147] == 0x19, f"${data[0x147]:02X}")
    r.check("file size is a power of two", size >= 0x8000 and size & (size - 1) == 0, f"{size}")
    r.check("ROM size byte matches file length", 0x8000 << data[0x148] == size,
            f"$148=${data[0x148]:02X} -> {0x8000 << data[0x148]}")
    r.check("header checksum", data[0x14D] == polyglot.header_checksum(data), f"${data[0x14D]:02X}")
    g = struct.unpack_from(">H", data, 0x14E)[0]
    r.check("global checksum", g == polyglot.global_checksum(data), f"${g:04X}")
    r.check("RST $00-$28 area holds only the RIFF header, RST $38 is a jp",
            data[0x24:0x28] == b"JUNK" and data[0x38] == 0xC3)


def check_identity(data: bytes, silent: bytes, r: Report):
    print("Bank identity (silent pass 1 vs final)")
    r.check("same file size", len(silent) == len(data))
    diff = bank_diff(data, silent)
    r.check("banks 0-1 identical except the 2 global-checksum bytes", not diff,
            f"{len(diff)} differing bytes" + (f", first at ${diff[0]:04X}" if diff else ""))
    r.check("silent build really is silent",
            set(silent[polyglot.BANK01:]) == {polyglot.SILENCE})
    r.check("final build is not", len(set(data[polyglot.BANK01:])) > 16)


def check_boot(path: Path, sym_path: Path, r: Report, frames: int = 300):
    print(f"Boot test (PyBoy, {frames} frames, headless)")
    import capture
    sym = load_sym(sym_path)
    pyboy = capture.open_pyboy(path)
    try:
        pyboy.tick(frames, True, False)
        state, crash = pyboy.memory[sym["wState"]], pyboy.memory[sym["wCrash"]]
        r.check("reached the title state", state == 1, f"wState={state}")
        r.check("no crash into RST $38", crash == 0, f"wCrash=${crash:02X}")
        if "wScore" in sym:                       # the real game, not milestone 1
            text = bytes(pyboy.memory[0x9863:0x9863 + 13])
            r.check("title text is on the tilemap", text == b"CARTRIDGE.WAV", repr(text))
    finally:
        pyboy.stop(save=False)


def check_self_capture(path: Path, data: bytes, r: Report):
    print("Fixed point (the file, booted, records its own data chunk)")
    import capture
    with wave.open(str(path)) as w:
        rate = w.getframerate()
    pcm = capture.capture(path, rate, len(data) - polyglot.BANK01)
    same = pcm == data[polyglot.BANK01:]
    r.check("fresh capture of the final file == its data chunk", same,
            "" if same else f"{sum(a != b for a, b in zip(pcm, data[polyglot.BANK01:]))} bytes differ")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("file", type=Path)
    ap.add_argument("--silent", type=Path)
    ap.add_argument("--sym", type=Path)
    ap.add_argument("--self-capture", action="store_true")
    args = ap.parse_args(argv)

    data = args.file.read_bytes()
    r = Report()
    print(f"verify: {args.file} ({len(data)} bytes)")
    check_wav(args.file, data, r)
    check_gb(data, r)
    if args.silent:
        check_identity(data, args.silent.read_bytes(), r)
    if args.sym:
        check_boot(args.file, args.sym, r)
    if args.self_capture:
        check_self_capture(args.file, data, r)
    print("ALL CHECKS PASSED" if not r.failed else f"{r.failed} CHECK(S) FAILED")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
