#!/usr/bin/env python3
"""Cut tests/data/vectors.jsonl out of a SingleStepTests/65x02 checkout.

  python3 tools/sample_vectors.py path/to/65x02/nes6502/v1 8 > tests/data/vectors.jsonl

Keeps N vectors for each documented opcode, and the number of bus cycles in
place of their list.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asm import OPS  # noqa: E402

folder, count = sys.argv[1], int(sys.argv[2])
for code in sorted(c for modes in OPS.values() for c in modes.values()):
    with open(os.path.join(folder, f"{code:02x}.json")) as f:
        for v in json.load(f)[:count]:
            v["cycles"] = len(v["cycles"])
            print(json.dumps(v, separators=(",", ":")))
