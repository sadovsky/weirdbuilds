"""The C core against vectors made from hardware (see tests/data/LICENSE)."""
import json
import os

import vectors


def test_every_documented_opcode():
    check = vectors.core()
    with open(os.path.join(vectors.ROOT, "tests", "data", "vectors.jsonl")) as f:
        vs = [json.loads(line) for line in f]
    assert len(vs) == 8 * 151
    assert [r for r in map(check, vs) if r is not True] == []
