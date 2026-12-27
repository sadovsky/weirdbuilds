"""What is on the screen when the network rests, pixel by pixel."""
import numpy as np
import pytest

import hopfield_ref as ref
import scribbles
import sprites
from expect import mismatches, picture
from harness import Machine


def cases():
    r = np.random.default_rng(21)
    ways = list(scribbles.KINDS.values())
    out = {n: ways[i % len(ways)](np.array(sprites.bits(n)), r) for i, n in enumerate(sprites.NAMES)}
    out["noise"] = next(x for x in ((r.random(144) < .5).astype(int) for _ in range(500))
                        if ref.which(ref.recall(x)[0]) == 255)
    out["full"] = np.ones(144, int)
    return out


CASES = cases()


@pytest.mark.parametrize("cgb", [False, True], ids=["dmg", "cgb"])
@pytest.mark.parametrize("name", CASES)
def test_picture(cgb, name):
    m = Machine(cgb=cgb, drawing=CASES[name])
    m.settled()
    m.tick(4)
    end, _, energies = ref.recall(CASES[name])
    want = picture(end, energies, ref.which(end))
    assert mismatches(m.image().tobytes(), want, cgb) == []
    assert 144 <= m.byte("hWorstLY") <= 152
    m.close()


def test_a_second_recall_leaves_nothing_of_the_first():
    """Longest plot first, then a short one."""
    m = Machine(auto=False, speed=1)
    m.booted()
    m.press("start")
    m.press("a")
    m.press("start")
    m.until(lambda: m.byte("hRuns") == 1)
    m.press("select")
    m.tick(40)
    m.press("select")
    m.tick(60)
    x = m.neurons()
    m.press("start")
    m.until(lambda: m.byte("hRuns") == 2)
    m.tick(4)
    end, _, energies = ref.recall(x)
    assert mismatches(m.image().tobytes(), picture(end, energies, ref.which(end)), False) == []
    m.close()
