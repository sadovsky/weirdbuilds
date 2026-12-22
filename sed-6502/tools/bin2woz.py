#!/usr/bin/env python3
"""Turn a binary into a Wozmon-format memory image on stdout.

Rows that are all 00 are left out (memory reads as 00 until written), and so are
rows that are all FF, the usual filler of unused ROM: pages that are never
mentioned cost the emulator nothing. Use --keep-ff if the FFs matter.
"""
import argparse

ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
ap.add_argument("file")
ap.add_argument("--org", default="0", help="load address, hex")
ap.add_argument("--run", help="start address, hex, or R for the reset vector")
ap.add_argument("--keep-ff", action="store_true")
args = ap.parse_args()
data = open(args.file, "rb").read()
org = int(args.org, 16)
for i in range(0, len(data), 16):
    row = data[i:i + 16]
    if any(row) and (args.keep_ff or set(row) != {255}):
        print(f"{org + i:04X}: " + " ".join(f"{b:02X}" for b in row))
if args.run:
    print("R" if args.run == "R" else f"{int(args.run, 16):04X}R")
