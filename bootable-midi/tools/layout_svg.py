#!/usr/bin/env python3
"""layout_svg.py - draw the byte map of a bootable .mid (first sector + whole file).

    tools/layout_svg.py out/ode_to_joy.mid -o docs/layout.svg

Every cell is one real byte of the file, coloured by what it is.
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mkmidi  # noqa: E402
from smf import length_glue, parse_strict  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (key, fill, text colour, legend)
KINDS = [
    ("mthd", "#4c6ef5", "#fff", "MThd header (executed as x86 first)"),
    ("mtrk", "#7950f2", "#fff", "MTrk + track length (executed too)"),
    ("evhdr", "#f59f00", "#000", "00 FF 04 len + glue byte (executed too)"),
    ("code", "#2f9e44", "#fff", "boot code = Instrument Name event data"),
    ("table", "#94d82d", "#000", "boot code data: clock word, divisor table"),
    ("slack", "#d3f9d8", "#555", "unused rest of the code event"),
    ("meta", "#ffd43b", "#000", "tempo / program change"),
    ("note", "#ff8787", "#000", "note events: the song, read by both sides"),
    ("pad", "#dee2e6", "#555", "padding (sequencer-specific event FF 7F)"),
    ("sig", "#e03131", "#fff", "55 AA boot signature (inside a padding event)"),
    ("eot", "#212529", "#fff", "End of Track FF 2F 00"),
]
STYLE = {k: (f, t) for k, f, t, _ in KINDS}


def classify(data: bytes, asm: str) -> list[str]:
    _, events = parse_strict(data)
    kind = ["pad"] * len(data)
    for i in range(0, 14):
        kind[i] = "mthd"
    for i in range(14, 22):
        kind[i] = "mtrk"
    first = events[0]
    len_bytes = first.data_offset - 0x19
    glue = length_glue(data[0x1A]) if len_bytes == 2 else b""
    code_off = first.data_offset + len(glue or b"")
    blob = mkmidi.assemble(asm, 0x7C00 + code_off)
    for i in range(0x16, code_off):
        kind[i] = "evhdr"
    table = 26 if len(blob) > 128 else 0
    for i in range(code_off, first.end):
        rel = i - code_off
        kind[i] = "code" if rel < len(blob) - table else "table" if rel < len(blob) else "slack"
    for ev in events[1:]:
        if ev.status == 0xFF and ev.meta_type == 0x2F:
            k = "eot"
        elif ev.status == 0xFF and ev.meta_type == 0x7F:
            k = "pad"
        elif ev.status == 0xFF or ev.status & 0xF0 == 0xC0:
            k = "meta"
        else:
            k = "note"
        for i in range(ev.offset, ev.end):
            kind[i] = k
    kind[510] = kind[511] = "sig"
    return kind


def svg(data: bytes, kind: list[str], name: str) -> str:
    cols, cell, left, top = 32, 23, 64, 64
    rows = 16
    width = left + cols * cell + 24
    legend_y = top + rows * cell + 28
    bar_y = legend_y + (len(KINDS) + 1) // 2 * 20 + 46
    height = bar_y + 86
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
         f'height="{height}" font-family="DejaVu Sans Mono, Menlo, Consolas, monospace">',
         f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
         f'<text x="{left}" y="24" font-size="15" font-weight="bold" fill="#212529">{name}: sector 1, '
         f'the 512 bytes the BIOS loads at 0000:7C00</text>',
         f'<text x="{left}" y="44" font-size="11" fill="#495057">one cell = one byte (hex). '
         f'A MIDI player reads the same bytes as chunks and events.</text>']
    for c in range(cols):
        if c % 4 == 0:
            o.append(f'<text x="{left + c * cell + cell / 2}" y="{top - 6}" font-size="9" fill="#868e96" '
                     f'text-anchor="middle">+{c:02X}</text>')
    for r in range(rows):
        o.append(f'<text x="{left - 8}" y="{top + r * cell + 15}" font-size="10" fill="#868e96" '
                 f'text-anchor="end">0x{r * cols:03X}</text>')
        for c in range(cols):
            i = r * cols + c
            fill, fg = STYLE[kind[i]]
            x, y = left + c * cell, top + r * cell
            o.append(f'<rect x="{x}" y="{y}" width="{cell - 1}" height="{cell - 1}" rx="2" fill="{fill}"/>')
            o.append(f'<text x="{x + (cell - 1) / 2}" y="{y + 15}" font-size="9" fill="{fg}" '
                     f'text-anchor="middle">{data[i]:02X}</text>')
    for n, (k, fill, fg, label) in enumerate(KINDS):
        x = left + (n % 2) * 380
        y = legend_y + (n // 2) * 20
        o.append(f'<rect x="{x}" y="{y - 11}" width="14" height="14" rx="2" fill="{fill}" stroke="#adb5bd" stroke-width="0.5"/>')
        o.append(f'<text x="{x + 20}" y="{y}" font-size="11" fill="#212529">{label}</text>')
    # whole-file bar
    total = len(data)
    bw = cols * cell
    o.append(f'<text x="{left}" y="{bar_y - 10}" font-size="12" font-weight="bold" fill="#212529">whole file: '
             f'{total} bytes = {total // 512} sectors (the BIOS loads sector 1, the boot code loads the rest)</text>')
    i = 0
    while i < total:
        j = i
        while j < total and kind[j] == kind[i]:
            j += 1
        x0, x1 = left + bw * i / total, left + bw * j / total
        o.append(f'<rect x="{x0:.2f}" y="{bar_y}" width="{max(0.6, x1 - x0):.2f}" height="30" fill="{STYLE[kind[i]][0]}"/>')
        i = j
    for s in range(total // 512 + 1):
        x = left + bw * s * 512 / total
        o.append(f'<line x1="{x:.2f}" y1="{bar_y - 4}" x2="{x:.2f}" y2="{bar_y + 36}" stroke="#212529" stroke-width="1"/>')
        if s < total // 512:
            o.append(f'<text x="{x + bw * 256 / total:.2f}" y="{bar_y + 50}" font-size="10" fill="#495057" '
                     f'text-anchor="middle">sector {s + 1}</text>')
    o.append('</svg>')
    return "\n".join(o) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mid")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--asm", default=os.path.join(ROOT, "src", "boot.asm"))
    args = ap.parse_args(argv)
    with open(args.mid, "rb") as f:
        data = f.read()
    out = svg(data, classify(data, args.asm), os.path.basename(args.mid))
    with open(args.output, "w") as f:
        f.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
