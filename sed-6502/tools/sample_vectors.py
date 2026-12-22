#!/usr/bin/env python3
"""Cut tests/data/vectors.jsonl out of a SingleStepTests/65x02 checkout.

  python3 tools/sample_vectors.py path/to/65x02/6502/v1 16 > tests/data/vectors.jsonl

Keeps N vectors for each documented opcode and drops the bus cycles, which this
emulator does not model.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ref6502 import OP  # noqa: E402

folder, count = sys.argv[1], int(sys.argv[2])
for code in sorted(OP):
    with open(os.path.join(folder, f"{code:02x}.json")) as f:
        for v in json.load(f)[:count]:
            del v["cycles"]
            print(json.dumps(v, separators=(",", ":")))
