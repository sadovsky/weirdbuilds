#!/usr/bin/env python3
"""Assemble both programs and write the ROM.  build.py out.sfc"""
import pathlib
import sys
import gfx
from asm import assemble

SRC = pathlib.Path(__file__).resolve().parent.parent / "src"
MWC = 210                       # 210 * 256 - 1 and half of it (rounded down) are prime


def species():
    out = []
    for l in (SRC / "species.txt").read_text().splitlines():
        if l.strip() and l[0] != "#":
            *name, a, b, c, d, e, f, g, h, fb, lean, vol, pal = l.split()
            out.append((" ".join(name), [int(x) for x in (a, b, c, d, e, f, g, h)], int(fb), int(lean), int(vol), int(pal)))
    return out


def build():
    """-> (rom, main CPU symbols, sound CPU symbols, sound CPU program)"""
    org, spc, spcsym = assemble("spc700", (SRC / "spc.s").read_text(), {"MWC": MWC}, "spc.s")
    table = b""
    for name, taps, fb, lean, vol, pal in species():
        assert len(name) <= 10 and all(-128 <= t <= 127 for t in taps + [fb]) and vol <= spcsym["VMAX"]
        table += bytes(v & 255 for v in [*taps, fb, lean, vol, pal, 0, 0, 0, 0]) + name.ljust(16).encode()
    chars = gfx.chars()
    start, code, sym = assemble("65816", (SRC / "main.s").read_text(), {
        "SPCDATA": spc, "SPCORG": org, "len_spc": len(spc), "SPECDATA": table, "SPECIES": len(table) // 32,
        "PALDATA": gfx.palettes(), "TEXTPAL": gfx.textpal(), "CHARDATA": chars, "len_chars": len(chars),
        "BLANK": gfx.BLANK, "CLEAR": gfx.CLEAR, "BARUP": gfx.BARUP, "BARDOWN": gfx.BARDOWN}, "main.s")
    assert start == 0x8000 and len(code) == 0x8000, (hex(start), hex(len(code)))
    rom = bytearray(code)
    total = sum(rom) & 0xFFFF
    rom[0x7FDC:0x7FE0] = (total ^ 0xFFFF).to_bytes(2, "little") + total.to_bytes(2, "little")
    return bytes(rom), sym, spcsym, spc


if __name__ == "__main__":
    rom, sym, _, spc = build()
    pathlib.Path(sys.argv[1]).write_bytes(rom)
    print(f"{sys.argv[1]}: {len(rom)} bytes, {sym['chars'] + sym['len_chars'] + len(spc) - 0x8000} used, sound program {len(spc)}")
