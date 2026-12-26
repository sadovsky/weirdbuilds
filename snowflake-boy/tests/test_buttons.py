"""Title screen and buttons, through emulated presses."""
from harness import Machine


def test_title_waits_for_start():
    m = Machine(auto=False, delay=4, stay=False)
    m.tick(300)
    assert m.byte("hView") == 3 and m.byte("hGen") == 0
    m.press("start")
    m.generation(3)
    assert m.byte("hMask") == 1
    m.close()


def test_pause_and_step():
    m = Machine(delay=4)
    m.generation(5)
    m.press("a")
    g = m.byte("hGen")
    m.tick(200)
    assert m.byte("hGen") == g
    for i in range(1, 4):
        m.press("b")
        m.tick(10)
        assert m.byte("hGen") == g + i
    m.press("a")
    m.generation(g + 8)
    m.close()


def mask(m):
    return m.byte("hMask") | m.mem(m.sym["hMask"] + 1, 1)[0] << 8


def test_start_makes_new_ones_and_select_goes_back():
    m = Machine(delay=4)
    m.generation(2)
    seen = {1}
    for i in range(12):
        m.press("start")
        m.tick(40 + 7 * i)
        assert 1 <= mask(m) <= 511
        seen.add(mask(m))
    assert len(seen) > 8
    m.press("select")
    m.generation(1)
    assert mask(m) == 1
    m.close()


def test_a_finished_snowflake_makes_way_for_another():
    m = Machine(delay=1, stay=False)
    m.until(lambda: m.byte("hDone"))
    m.tick(330)
    assert m.byte("hGen") == 31
    m.until(lambda: not m.byte("hDone"))
    m.generation(2)
    assert mask(m) != 1
    m.close()
