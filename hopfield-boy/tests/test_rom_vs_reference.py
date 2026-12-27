"""The ROM against the reference: every flip, in order, and the end state."""
import numpy as np
import pytest

import hopfield_ref as ref
import scribbles
import sprites
from harness import Machine

CHUNKS = 8          # so that pytest can be split over several processes


def drawings():
    """32 messy copies of each sprite in each of the 8 ways, 100 of plain noise
    from nearly empty to nearly full, and the extremes."""
    r = np.random.default_rng(12)
    out = [np.array(sprites.bits(n)) for n in sprites.NAMES]
    for mess in scribbles.KINDS.values():
        out += [mess(np.array(sprites.bits(n)), r) for n in sprites.NAMES for _ in range(32)]
    out += [(r.random(144) < p).astype(int) for p in np.linspace(.02, .98, 100)]
    return out + [np.zeros(144, int), np.ones(144, int)]


def check(m, x):
    end, order, energies = ref.recall(x)
    assert m.trace() == order
    assert m.neurons() == list(end)
    assert m.energy() == energies[-1]
    assert m.fields() == [int(v) for v in ref.LINKS @ end + ref.THRESHOLDS]
    assert m.byte("hFound") == ref.which(end)
    assert m.byte("hOn") == sum(end)
    assert 144 <= m.byte("hWorstLY") <= 152


@pytest.mark.parametrize("chunk", range(CHUNKS))
def test_every_flip(chunk):
    todo = drawings()[chunk::CHUNKS]
    m = Machine(drawing=todo[0])
    m.settled()
    check(m, todo[0])
    for x in todo[1:]:
        m.again(x)
        check(m, x)
    m.close()


def test_every_flip_on_a_color():
    todo = drawings()[5::40]
    m = Machine(cgb=True, drawing=todo[0])
    m.settled()
    for x in todo:
        m.again(x, cgb=True)
        check(m, x)
    m.close()
