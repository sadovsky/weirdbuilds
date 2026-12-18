#!/usr/bin/env python3
"""polyglot.py - turn a 32 KB Game Boy ROM image into a WAV/ROM polyglot.

This script owns every size field and checksum in the file. One place, one truth.

Input : the 32 KB image from rgblink+rgbfix (banks 0-1: RIFF placeholders at
        $0000, cartridge header at $0100, "data" placeholder at $7FF8).
Output: a power-of-two sized file that is both a valid RIFF/WAVE file (8-bit
        unsigned mono PCM) and a valid MBC5 Game Boy ROM.

    polyglot.py build ROM -o OUT --size BYTES --rate HZ (--silent | --tone HZ | --pcm FILE)
"""
from __future__ import annotations

import argparse
import math
import struct
import sys
from pathlib import Path

BANK01 = 0x8000            # banks 0-1: everything the Game Boy executes
JUNK_HDR = 0x24            # "JUNK" chunk header
JUNK_PAYLOAD = 0x2C
DATA_HDR = 0x7FF8          # "data" chunk header; samples start at $8000 (bank 2)
JUNK_SIZE = DATA_HDR - JUNK_PAYLOAD      # $7FCC
CART_TYPE_MBC5 = 0x19
SILENCE = 0x80             # 8-bit WAV PCM is unsigned; 0x80 is the zero line
CHANNELS, BITS = 1, 8


def header_checksum(rom: bytes) -> int:
    x = 0
    for b in rom[0x134:0x14D]:
        x = (x - b - 1) & 0xFF
    return x


def global_checksum(rom: bytes) -> int:
    return (sum(rom) - rom[0x14E] - rom[0x14F]) & 0xFFFF


def rom_size_code(size: int) -> int:
    """Header byte $148: size = 32 KB << code."""
    if size < BANK01 or size & (size - 1):
        raise ValueError(f"ROM size {size} is not a power of two >= 32 KB")
    code = (size // BANK01).bit_length() - 1
    if code > 8:
        raise ValueError("MBC5 tops out at 8 MB")
    return code


def tone(freq: float, rate: int, n: int, amp: int = 100) -> bytes:
    return bytes(
        int(round(128 + amp * math.sin(2 * math.pi * freq * i / rate))) for i in range(n)
    )


def build(rom: bytes, size: int, rate: int, pcm: bytes) -> bytes:
    """Splice `pcm` (u8 mono) into banks 2+ and fix up every size and checksum."""
    if len(rom) != BANK01:
        raise ValueError(f"expected a {BANK01}-byte image, got {len(rom)}")
    for off, magic in ((0, b"RIFF"), (8, b"WAVEfmt "), (JUNK_HDR, b"JUNK"), (DATA_HDR, b"data")):
        if rom[off:off + len(magic)] != magic:
            raise ValueError(f"missing {magic!r} placeholder at ${off:04X}")
    if rom[0x147] != CART_TYPE_MBC5:
        raise ValueError(f"cartridge type is ${rom[0x147]:02X}, expected MBC5 ($19)")
    data_size = size - BANK01
    if len(pcm) > data_size:
        raise ValueError(f"{len(pcm)} samples do not fit in {data_size} bytes")

    out = bytearray(rom) + pcm + bytes([SILENCE]) * (data_size - len(pcm))
    assert len(out) == size

    # --- WAV side -----------------------------------------------------------
    block_align = CHANNELS * BITS // 8
    struct.pack_into("<I", out, 0x04, size - 8)                       # RIFF size
    struct.pack_into("<IHHIIHH", out, 0x10, 16, 1, CHANNELS, rate,    # fmt chunk
                     rate * block_align, block_align, BITS)
    struct.pack_into("<I", out, 0x28, JUNK_SIZE)                      # JUNK size
    struct.pack_into("<I", out, 0x7FFC, data_size)                    # data size

    # --- Game Boy side ------------------------------------------------------
    out[0x148] = rom_size_code(size)
    out[0x14D] = header_checksum(out)
    struct.pack_into(">H", out, 0x14E, global_checksum(out))          # always last
    return bytes(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("rom", type=Path)
    b.add_argument("-o", "--out", type=Path, required=True)
    b.add_argument("--size", type=lambda s: int(s, 0), required=True, help="total file size in bytes")
    b.add_argument("--rate", type=int, default=22050)
    src = b.add_mutually_exclusive_group(required=True)
    src.add_argument("--silent", action="store_true")
    src.add_argument("--tone", type=float, metavar="HZ")
    src.add_argument("--pcm", type=Path, help="raw unsigned 8-bit mono samples")
    args = ap.parse_args(argv)

    data_size = args.size - BANK01
    if args.silent:
        pcm = b""
    elif args.tone:
        pcm = tone(args.tone, args.rate, data_size)
    else:
        pcm = args.pcm.read_bytes()
    out = build(args.rom.read_bytes(), args.size, args.rate, pcm)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(out)
    print(f"polyglot: {args.out}  {len(out)} bytes  "
          f"{data_size / args.rate:.2f} s @ {args.rate} Hz  "
          f"hdr=${out[0x14D]:02X} global=${out[0x14E]:02X}{out[0x14F]:02X}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
