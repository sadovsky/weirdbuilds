"""Drawing and remembering through emulated button presses."""
import pytest

import hopfield_ref as ref
import scribbles
import sprites
from harness import DRAW, SETTLED, Machine

import numpy as np


@pytest.fixture
def m():
    m = Machine(auto=False, speed=1)
    m.booted()
    m.tick(30)
    m.press("start")
    m.tick(5)
    yield m
    m.close()


def goto(m, x, y):
    for var, more, less, want in (("hX", "right", "left", x), ("hY", "down", "up", y)):
        while m.byte(var) != want:
            m.press(more if m.byte(var) < want else less, 2, 2)


def draw(m, drawing):
    """Visit every cell that is on, one key press at a time."""
    for i in np.nonzero(drawing)[0]:
        goto(m, i % 12, i // 12)
        m.press("a", 2, 2)


def wait_settled(m):
    m.until(lambda: m.byte("hMode") == SETTLED)


def test_title_waits_for_start():
    m = Machine(auto=False)
    m.booted()
    m.tick(200)
    assert m.byte("hLCDC") == 0x99 and m.byte("hOn") == 0
    m.press("a")
    assert m.byte("hLCDC") == 0x99
    m.press("start")
    m.tick(3)
    assert m.byte("hLCDC") == 0x93 and m.byte("hMode") == DRAW
    m.close()


def test_a_drawn_scribble_is_remembered(m):
    x = scribbles.outline(np.array(sprites.bits("UMBRELLA")))
    draw(m, x)
    assert m.neurons() == list(x)
    assert m.energy() == ref.energy(x)
    m.press("start")
    wait_settled(m)
    end, order, _ = ref.recall(x)
    assert m.trace() == order and m.neurons() == list(end)
    assert sprites.NAMES[m.byte("hFound")] == "UMBRELLA"


def test_holding_a_draws_and_holding_b_erases(m):
    goto(m, 0, 3)
    m.pb.button_press("a")
    m.pb.button_press("right")
    m.tick(90)
    m.pb.button_release("right")
    m.pb.button_release("a")
    m.tick(3)
    assert m.byte("hX") == 11                   # stops at the edge
    assert m.neurons() == [0] * 36 + [1] * 12 + [0] * 96
    m.pb.button_press("b")
    m.press("left", 30)
    m.pb.button_release("b")
    m.tick(3)
    row = m.neurons()[36:48]
    assert row[0] == 1 and row[11] == 0 and sum(row) < 8
    assert m.energy() == ref.energy(m.neurons())
    assert m.fields() == [int(v) for v in ref.LINKS @ np.array(m.neurons()) + ref.THRESHOLDS]


def test_the_cursor_stays_on_the_board(m):
    for key, x, y in (("up", 5, 0), ("left", 0, 0), ("down", 0, 11), ("right", 11, 11)):
        m.press(key, 100)
        assert (m.byte("hX"), m.byte("hY")) == (x, y)


def test_start_on_an_empty_board_does_nothing(m):
    m.press("start")
    m.tick(30)
    assert m.byte("hMode") == DRAW and m.byte("hRuns") == 0 and not any(m.neurons())


def test_select_smudges_then_clears(m):
    seen = set()
    for i in range(12):
        m.press("select")
        m.tick(60 + i)
        x = np.array(m.neurons())
        n = m.byte("hLast")
        wrong = int((x != sprites.bits(sprites.NAMES[n])).sum())
        assert 15 <= wrong <= 60                # a quarter of 144 is 36
        assert m.energy() == ref.energy(x)
        seen.add(n)
        m.press("select")
        m.tick(30)
        assert not any(m.neurons()) and m.energy() == 0
    assert len(seen) >= 5


def test_drawing_goes_on_after_a_result(m):
    draw(m, scribbles.outline(np.array(sprites.bits("KEY"))))
    m.press("start")
    wait_settled(m)
    assert m.byte("hFound") == sprites.NAMES.index("KEY")
    goto(m, 11, 11)
    assert m.byte("hMode") == SETTLED           # looking around changes nothing
    m.press("a")
    m.tick(30)
    assert m.byte("hMode") == DRAW and m.byte("hFound") == 255 and m.neurons()[143] == 1
    m.press("start")
    wait_settled(m)
    assert m.trace() == [143] and m.byte("hFound") == sprites.NAMES.index("KEY")
    assert m.byte("hRuns") == 2


def test_select_stops_a_recall():
    m = Machine(drawing=scribbles.half(np.array(sprites.bits("CAT")), np.random.default_rng(3)), speed=4)
    m.booted()
    m.until(lambda: m.byte("hSteps") == 10)
    m.press("select")
    m.tick(30)
    assert m.byte("hMode") == DRAW and m.byte("hRuns") == 0 and not any(m.neurons())
    m.close()
