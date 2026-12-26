"""What is on the screen, pixel by pixel, and in video memory."""
import pytest

import snow_ref
from expect import picture, same_picture, shades, view
from harness import Machine

# (crystal, generation): each view, at its first and last radius
SHOTS = [(1, 0), (1, 3), (1, 9), (1, 10), (1, 19), (1, 20), (1, 31),
         (0x02A, 5), (0x02A, 14), (0x02A, 28), (0x1FF, 27)]


@pytest.mark.parametrize("cgb", [False, True], ids=["dmg", "cgb"])
@pytest.mark.parametrize("mask,g", SHOTS)
def test_picture(cgb, mask, g):
    m = Machine(cgb=cgb, mask=mask, delay=6)
    m.generation(g)
    gens = snow_ref.grow(mask)[:g + 1]
    which = view(g + snow_ref.crystal(mask)[1])
    assert m.byte("hView") == which
    got = shades(m.image().tobytes(), cgb)
    assert same_picture(got, picture(gens, which)) == []
    m.close()


def test_no_row_of_the_far_map_is_missing():
    m = Machine(mask=1, delay=1)
    m.generation(31)
    import gen_tables
    assert list(m.mem(0x9C00, 1024)) == gen_tables.bitmap_layout()[1]
    m.close()


def test_drawing_ends_inside_vblank():
    """The busiest frames must finish before line 0 is drawn."""
    for cgb in (False, True):
        m = Machine(cgb=cgb, mask=1, delay=1)
        m.generation(31)
        assert 144 <= m.byte("hWorstLY") <= 152
        m.close()
