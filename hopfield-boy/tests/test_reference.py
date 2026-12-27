"""The network itself, through the reference model."""
import numpy as np

import hopfield_ref as ref
import scribbles
import sketches
import sprites
import train


def test_links_go_both_ways_and_nobody_listens_to_himself():
    assert ref.LINKS.shape == (144, 144)
    assert (ref.LINKS == ref.LINKS.T).all()
    assert not ref.LINKS.diagonal().any()
    assert (ref.LINKS[~np.eye(144, dtype=bool)] != 0).mean() > .97      # all to all, give or take rounding


def test_every_sprite_is_a_resting_point():
    for n, name in enumerate(sprites.NAMES):
        x, order, _ = ref.recall(sprites.bits(name))
        assert order == [] and ref.which(x) == n


def test_energy_only_falls():
    r = np.random.default_rng(1)
    for _ in range(30):
        _, order, e = ref.recall(r.random(144) < r.random())
        assert all(b < a for a, b in zip(e, e[1:])) and len(e) == len(order) + 1


def test_numbers_fit_the_rom():
    """Fields and energy are 16-bit in the ROM.  A field cannot exceed the sum
    of its links; the energy is the highest and lowest found by climbing and
    falling from 2,000 drawings."""
    assert (np.abs(ref.LINKS).sum(1) + np.abs(ref.THRESHOLDS)).max() < 32768
    w, t = train.load()
    r = np.random.default_rng(2)
    x = (r.random((2000, 144)) < r.random((2000, 1))).astype(int)
    assert ref.energy(train.settle(-w, -t, x)).max() < 16384
    assert ref.energy(train.settle(w, t, x)).min() >= -16384            # the floor of the plot


def test_recall_rates_in_the_readme():
    got = train.score(*train.load(), each=100)
    least = {"the sprite itself": 1, "20% of cells wrong": .99, "30% of cells wrong": .85, "outline only": .97,
             "half of it": .94, "thin": .96, "one cell off": .80, "one cell off, outline": .48,
             "shaky outline (not trained on)": .93}
    assert set(got) == set(least)
    for kind, share in least.items():
        assert got[kind] >= share, kind


def test_quick_outlines_find_their_sprite():
    for name in sprites.NAMES:
        x = sketches.bits(name)
        assert len(x) == 144 and ref.which(ref.recall(x)[0]) == sprites.NAMES.index(name)


def test_the_textbook_rule_is_not_enough():
    """Why the links are not simply Hebb's: most sprites do not even stay put."""
    assert train.score(*train.quantise(*train.hebb()), each=5)["the sprite itself"] < .5


def test_the_fast_model_used_for_the_rates_agrees_with_this_one():
    r = np.random.default_rng(3)
    x = np.array([m(np.array(sprites.bits(n)), r) for m in scribbles.KINDS.values() for n in sprites.NAMES])
    fast = train.settle(*train.load(), x)
    for a, b in zip(x, fast):
        assert (ref.recall(a)[0] == b).all()
