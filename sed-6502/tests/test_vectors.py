"""One instruction at a time, against vectors recorded from real hardware models."""
import json
import os

import pytest

import ref6502
import vectors

with open(os.path.join(os.path.dirname(__file__), "data", "vectors.jsonl")) as f:
    ALL = [json.loads(line) for line in f]
BY_OP = {}
for v in ALL:
    BY_OP.setdefault(v["name"][:2], []).append(v)


def test_every_documented_opcode_is_covered():
    assert {int(k, 16) for k in BY_OP} == set(ref6502.OP)


@pytest.mark.parametrize("code", sorted(BY_OP))
def test_sed(code):
    vs = [v for v in BY_OP[code] if vectors.usable(v)]
    assert vs
    assert vectors.check(vs) == []


def test_reference():
    for v in ALL:
        i, f = v["initial"], v["final"]
        cpu = ref6502.CPU(apple1=False)
        for a, b in i["ram"]:
            cpu.m[a] = b
        cpu.pc, cpu.a, cpu.x, cpu.y, cpu.s = i["pc"], i["a"], i["x"], i["y"], i["s"]
        cpu.setp(i["p"])
        try:
            cpu.step()
        except ref6502.Halt:
            pass
        assert (cpu.pc, cpu.a, cpu.x, cpu.y, cpu.s, cpu.getp()) == \
            (f["pc"], f["a"], f["x"], f["y"], f["s"], f["p"] | 0x30), v["name"]
        assert all(cpu.m[a] == b for a, b in f["ram"]), v["name"]
