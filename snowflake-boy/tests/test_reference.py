"""The reference model itself."""
import snow_ref


def test_published_counts():
    """Totals for one starting cell are sequence A151723 of the OEIS."""
    totals, n = [], 0
    for g in snow_ref.grow(1):
        n += len(g)
        totals.append(n)
    assert totals == [1, 7, 13, 31, 37, 55, 85, 127, 133, 151, 181, 235, 289, 331, 409, 499,
                      505, 523, 553, 607, 661, 715, 817, 967, 1069, 1111, 1189, 1327, 1489, 1603, 1789, 1975]


def test_groups_are_symmetric_and_cover_the_middle():
    cells = [c for _, group in snow_ref.orbits() for c in group]
    assert len(cells) == len(set(cells)) == 61              # hexagon of radius 4
    for _, group in snow_ref.orbits():
        g = set(group)
        assert {(-r, q + r) for q, r in g} == g             # turned by 60 degrees
        assert {(r, q) for q, r in g} == g                  # mirrored


def test_every_snowflake_stays_in_the_world_and_keeps_growing():
    for mask in range(1, 512):
        gens = snow_ref.grow(mask)
        assert all(0 < r < 64 and 0 < c < 64 for g in gens for r, c in g)
        assert all(0 < len(g) <= 186 for g in gens)         # the ROM lists fit
