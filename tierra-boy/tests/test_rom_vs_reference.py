"""Milestones 3-5: whole runs of the ROM against the reference, bit-exact.

After N Tierra instructions the ROM's soup (4096 bytes), creature table
(3072), reaper queue (256) and VM variables (26: PRNG state, mutation
countdowns, slicer and reaper pointers, counters) must equal the
reference's, byte for byte."""
import pytest

from harness import Machine, diff
from tierra_ref import ANCESTOR, Tierra, replication_test


def run_both(cgb, seed, rate, n):
    m = Machine(cgb=cgb, seed=seed, rate=rate, limit=n)
    frames = m.run_until_done()
    r = Tierra(seed=seed, rate=rate)
    r.run(n)
    return m, r, frames


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_m3_one_replication(cgb):
    # the ancestor's first `divide` is its 827th instruction
    m, r, _ = run_both(cgb, 0xACE1, 0, 827)
    try:
        assert diff(r, m) == []
        assert r.npop == 2
        assert m.soup()[80:160] == bytes(b | 0x20 for b in ANCESTOR)
    finally:
        m.close()


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_m4_ecosystem_10000_instructions(cgb):
    m, r, _ = run_both(cgb, 0xACE1, 0, 10_000)
    try:
        assert diff(r, m) == []
        assert r.npop == 8
    finally:
        m.close()


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_m4_soup_fills_and_reaper_runs(cgb):
    m, r, _ = run_both(cgb, 0xACE1, 0, 200_000)
    try:
        assert diff(r, m) == []
        assert r.npop == 20 and r.deaths > 100
        assert all(c["genome"] == ANCESTOR for c in r.creatures())
    finally:
        m.close()


@pytest.mark.parametrize("cgb,seed,rate", [(True, 7, 3), (False, 0x1234, 2), (True, 0xBEEF, 1),
                                           (False, 3, 3)],
                         ids=["cgb-high", "dmg-ray", "cgb-low", "dmg-high"])
def test_m5_mutations_stay_bit_exact(cgb, seed, rate):
    m, r, _ = run_both(cgb, seed, rate, 400_000)
    try:
        assert diff(r, m) == []
        assert any(b & 0x80 for b in m.soup()) or rate == 1   # mutation flags are set
    finally:
        m.close()


def test_m5_parasite_appears_in_the_rom():
    """Seed $ACE1 at the 'Ray' mutation rate: by 2,900,000 instructions a
    45-instruction creature is spreading.  It is checked to be a real
    parasite: alone it leaves no offspring, next to an ancestor it does."""
    n = 2_900_000
    m, r, frames = run_both(True, 0xACE1, 2, n)
    try:
        assert diff(r, m) == []
        rom = Tierra(inject=False)
        rom.load(m.soup(), m.table(), m.queue(), m.vm())
        small = [c for c in rom.creatures() if c["len"] < 60]
        assert len(small) >= 3, "no parasite-sized creatures in the ROM's soup"
        genome = max({c["genome"] for c in small}, key=lambda g: sum(c["genome"] == g for c in small))
        assert len(genome) == 45
        assert replication_test(genome, hosts=0) <= 0      # cannot copy itself
        assert replication_test(genome, hosts=1) >= 3      # borrows the host's copy loop
        print(f"\nparasite of length {len(genome)} x{sum(c['genome'] == genome for c in small)} "
              f"after {n} instructions ({frames} frames)")
    finally:
        m.close()
