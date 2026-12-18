"""Milestone 4: refsim.py and the ROM agree bit for bit.

Two independent emulators run the real ROM:
  * py65 (CPU only, harness65.py) - compared after EVERY tick
  * cynes (cycle-accurate NES with PPU) - compared at several ticks via the
    dbg_stop park hook
The compared image is $0300-$04FF: all positions and velocities (8.8 fixed).
"""
import random

import pytest

import harness65
import measure
import nesrun
import plconfig as C
import refsim
import romlib

B = romlib.BTN


def assert_same(ram, sim, where):
    img = sim.ram_image()
    if ram != img:
        bad = [i for i in range(len(img)) if ram[i] != img[i]]
        raise AssertionError("%s: %d bytes differ, first at $%04X (rom %02X, ref %02X)" % (
            where, len(bad), 0x300 + bad[0], ram[bad[0]], img[bad[0]]))


@pytest.mark.parametrize("mode", [0, 1, 2, 3])
def test_py65_matches_every_tick(mode):
    h = harness65.Harness()
    sim = refsim.Sim()
    steps = mode - sim.mode                     # tap Up or Down until the mode is reached
    script = {3 + 2 * k: (B["UP"] if steps > 0 else B["DOWN"]) for k in range(abs(steps))}
    ticks = 400 if mode < 3 else 300
    for T in range(1, ticks + 1):
        pad = script.get(T, 0)
        h.pad = pad
        h.run_ticks(1)
        sim.tick(pad)
        assert h.tick_count() == T
        assert_same(h.ram(0x300, 0x200), sim, "mode %d tick %d" % (mode, T))
    assert sim.n == C.MODES[mode] == h.peek(h.sym["nparts"])
    assert h.peek16(h.sym["pass_count"]) == sim.pass_count > 0
    assert h.peek(h.sym["lag_count"]) == 0
    # something actually moved
    assert any(sim.vx[p] or sim.vy[p] for p in range(sim.n))


@pytest.mark.parametrize("preset", [1, 2, 3])
def test_py65_matches_with_presets(preset):
    h = harness65.Harness()
    sim = refsim.Sim()
    script = {}
    for k in range(preset):                     # hold B, tap Select
        script[10 + 6 * k] = B["B"]
        script[11 + 6 * k] = B["B"] | B["SELECT"]
    for T in range(1, 301):
        pad = script.get(T, 0)
        h.pad = pad
        h.run_ticks(1)
        sim.tick(pad)
        assert_same(h.ram(0x300, 0x200), sim, "preset %d tick %d" % (preset, T))
    assert sim.levels == C.preset_levels(preset)
    assert [h.peek(h.sym["levels"] + i) for i in range(16)] == sim.levels


def test_py65_matches_under_random_input():
    """Mash every button (editing, randomize, respawn, presets, mode changes)."""
    rnd = random.Random(1234)
    h = harness65.Harness()
    sim = refsim.Sim()
    h.run_ticks(1)
    sim.tick()
    sim.nmi_offset = h.peek16(h.sym["nmi_count"]) - h.tick_count()
    script, t = {}, 5
    choices = [0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1, 0x60, 0x30, 0x80, 0x80, 0x40, 1, 2, 4, 8]
    while t < 900:
        script[t] = rnd.choice(choices)
        t += rnd.randint(1, 6)
    seen_modes = set()
    for T in range(2, 900):
        pad = script.get(T, 0)
        h.pad = pad
        h.run_ticks(1)
        sim.tick(pad)
        seen_modes.add(sim.mode)
        assert_same(h.ram(0x300, 0x200), sim, "tick %d pad %02X" % (T, pad))
        assert [h.peek(h.sym["levels"] + i) for i in range(16)] == sim.levels
        assert h.peek(h.sym["nparts"]) == sim.n
        assert h.peek16(h.sym["seed"]) == sim.seed
    assert len(seen_modes) >= 3
    assert h.peek(h.sym["lag_count"]) == 0
    assert h.peek16(h.sym["pass_count"]) == sim.pass_count


def test_py65_matches_dense_blob():
    """Worst case for the scheduler: everything attracts, all in one clump."""
    h = harness65.Harness()
    sim = refsim.Sim()
    for T in range(1, 6):
        h.run_ticks(1)
        sim.tick()
    measure.set_levels(h, [5] * 16)
    sim.levels = [5] * 16
    measure.clump(h)
    for p in range(sim.n):
        sim.x[p] = (h.peek(h.sym["xs_hi"] + p) << 8) | (sim.x[p] & 0xFF)
        sim.y[p] = (h.peek(h.sym["ys_hi"] + p) << 8) | (sim.y[p] & 0xFF)
    for T in range(6, 306):
        h.run_ticks(1)
        sim.tick()
        assert_same(h.ram(0x300, 0x200), sim, "blob tick %d" % T)
    assert sim.pairs_hit > 0.8 * sim.pairs_seen


@pytest.mark.parametrize("mode", [1, 3])
def test_cynes_matches_at_checkpoints(mode):
    c = nesrun.Console()
    sim = refsim.Sim()
    c.park_at(4)
    for _ in range(3):
        sim.tick()
    assert_same(c.ram(0x300, 0x200), sim, "tick 3")
    T = 4
    while sim.mode < mode:                      # tap Up, one tick at a time
        for pad in (B["UP"], 0):
            c.nes.controller = pad
            c.park_at(T + 1)
            sim.tick(pad)
            T += 1
    c.nes.controller = 0
    for target in (60, 200, 601):
        c.park_at(target)
        while sim.tick_count < target - 1:
            sim.tick()
        assert c.v("nparts") == sim.n == C.MODES[mode]
        assert_same(c.ram(0x300, 0x200), sim, "mode %d tick %d" % (mode, target - 1))
        assert c.v16("pass_count") == sim.pass_count
    assert not c.nes.has_crashed


def test_cynes_and_py65_agree_on_preset_and_edit():
    """Same button script on both emulators and on refsim."""
    c = nesrun.Console()
    sim = refsim.Sim()
    script = {5: B["B"], 6: B["B"] | B["SELECT"],        # next preset (cells)
              20: B["SELECT"],                           # overlay on
              24: B["RIGHT"], 28: B["DOWN"], 32: B["B"], 36: B["B"], 40: B["LEFT"], 44: B["A"]}
    c.park_at(2)
    sim.tick()
    for T in range(2, 240):
        pad = script.get(T, 0)
        c.nes.controller = pad
        c.park_at(T + 1)
        sim.tick(pad)
        assert_same(c.ram(0x300, 0x200), sim, "tick %d" % T)
    lv = [c.peek(c.sym["levels"] + i) for i in range(16)]
    assert lv == sim.levels
    want = C.preset_levels(1)
    want[5] -= 2            # cell (row 1, col 1) lowered twice
    want[4] += 1            # cell (row 1, col 0) raised once
    assert lv == want
