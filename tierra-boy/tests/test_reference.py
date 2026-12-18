"""Milestone 1: the Python reference on its own."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
from tierra_ref import ANCESTOR, RESERVE, SOUP_SIZE, Tierra, replication_test  # noqa: E402
from asm_tierra import MNEMONICS, assemble, disassemble  # noqa: E402


def test_assembler_roundtrip():
    assert len(MNEMONICS) == 32
    text = "\n".join(MNEMONICS)
    assert assemble(text) == bytes(range(32))
    assert disassemble(bytes([0x1F])).endswith("divide")


def test_ancestor_is_80_instructions():
    assert len(ANCESTOR) == 80
    assert ANCESTOR[:4] == b"\x01\x01\x01\x01"
    assert ANCESTOR[75:79] == b"\x01\x01\x01\x00"


def test_first_divide_makes_exact_copy():
    t = Tierra(rate=0)
    while t.npop < 2:
        t.step()
    kids = t.creatures()
    assert t.total == 827
    assert kids[1]["start"] == 80 and kids[1]["genome"] == ANCESTOR


def test_soup_fills_without_mutation():
    t = Tierra(rate=0)
    t.run(200_000)
    cs = t.creatures()
    assert len(cs) == 20                      # 80% of 4096 cells / 80
    assert all(c["genome"] == ANCESTOR for c in cs)
    assert t.free >= RESERVE
    assert t.free == SOUP_SIZE - sum(1 for b in t.soup if b & 0x60)
    assert t.deaths > 0                       # the reaper has been at work


def test_deterministic_for_a_seed():
    a, b = Tierra(seed=0x1234, rate=3), Tierra(seed=0x1234, rate=3)
    a.run(50_000)
    b.run(50_000)
    assert a.soup == b.soup and a.table == b.table and a.vm_bytes() == b.vm_bytes()
    c = Tierra(seed=0x1235, rate=3)
    c.run(50_000)
    assert c.soup != a.soup


def test_ancestor_replicates_alone():
    assert replication_test(ANCESTOR, hosts=0) > 5
