"""The ROM's grid against the reference, generation by generation."""
import pytest

import snow_ref
from expect import cell_bytes
from harness import Machine, patched

CHUNKS = 8          # so that pytest can be split over several processes


@pytest.mark.parametrize("cgb", [False, True], ids=["dmg", "cgb"])
def test_one_cell(cgb):
    m = Machine(cgb=cgb, mask=1, delay=2)
    gens = snow_ref.grow(1)
    assert len(gens) == 32
    for g in range(len(gens)):
        m.generation(g)
        assert m.cells() == cell_bytes(gens[:g + 1]), f"generation {g}"
    m.until(lambda: m.byte("hDone"))
    m.tick(500)
    assert m.byte("hGen") == 31
    assert m.cells() == cell_bytes(gens)
    m.close()


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_all_511_crystals(chunk):
    """Every starting crystal, every generation, every byte."""
    for mask in range(1 + chunk, 512, CHUNKS):
        m = Machine(rom=patched(mask=mask, delay=2))
        gens = snow_ref.grow(mask)
        for g in range(len(gens)):
            m.generation(g)
            assert m.cells() == cell_bytes(gens[:g + 1]), f"crystal {mask:#x} generation {g}"
        m.tick(20)
        assert m.byte("hDone") and m.byte("hGen") == len(gens) - 1
        assert 144 <= m.byte("hWorstLY") <= 152
        m.close()
