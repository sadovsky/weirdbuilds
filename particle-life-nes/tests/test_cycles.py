"""Cycle budget. Every number is measured on the real ROM code by the py65
harness (tools/harness65.py); tools/measure.py does the bookkeeping.

The constants in tools/plconfig.py drive the ROM's scheduler tables, so these
tests fail if the code ever gets slower than the scheduler believes.
"""
import pytest

import measure
import plconfig as C

FRAME = 29780


@pytest.fixture(scope="module")
def runs():
    out = {}
    for mode in range(4):
        for clumped in (False, True):
            out[(mode, clumped)] = measure.summary(mode, clumped=clumped)
    return out


def test_pair_costs_match_the_scheduler_constants(runs):
    for r in runs.values():
        assert r["pair_hit"] == 107                       # the common path, exactly
        assert r["pair_hit_avg"] <= C.CYC_PAIR_HIT        # including accumulator carries
        assert r["pair_cull_x"] <= C.CYC_PAIR_CULL_X + 2  # +2: loop exit instead of branch back
        assert r["pair_cull_y"] <= C.CYC_PAIR_CULL_Y + 2
    assert any(r["pair_cull_x"] for r in runs.values())


def test_overheads_match_the_scheduler_constants(runs):
    for r in runs.values():
        n = r["n"]
        assert r["seg_ovh_typ"] <= C.CYC_SEG_OVH
        assert r["seg_ovh"] <= C.CYC_SEG_OVH + 30         # the reserve top-up path ...
        assert r["seg_ovh_over"] <= r["ticks"] + 1        # ... at most once per tick
        assert r["bp_ovh"] <= C.CYC_BP_OVH
        assert r["apply_total"] <= C.CYC_APPLY_OVH + C.CYC_APPLY_PER_PART * n
        assert r["render_total"] <= C.CYC_RENDER_OVH + C.CYC_PER_PART_TICK * n
        assert r["tick_fixed"] <= C.CYC_TICK_FIXED
        assert r["nmi_max"] <= C.CYC_NMI


def test_no_tick_overruns_the_frame(runs):
    """Main-loop work plus the NMI handler fits in one NTSC frame, even with
    every particle in one clump (all pairs interact)."""
    for key, r in runs.items():
        assert r["tick_work_max"] + r["nmi_max"] < FRAME - 300, key
        assert r["lag"] == 0, key


def test_16_particles_60hz(runs):
    for clumped in (False, True):
        r = runs[(0, clumped)]
        assert r["pass_frames_max"] == 1
        assert r["pass_cycles_max"] <= FRAME + 300      # +jitter of where the pass ends in the tick


def test_32_particles_fit_in_two_frames(runs):
    """The brief's budget test: a physics step at 32 particles takes at most 2 frames."""
    r = runs[(1, False)]
    assert r["pass_frames_max"] <= 2
    assert r["pass_cycles_max"] <= 2 * FRAME + 300
    assert r["hz"] >= 30.0


def test_32_particles_worst_case_is_three_frames(runs):
    """Honest worst case: all 496 pairs inside the box -> 3 frames (20 Hz)."""
    r = runs[(1, True)]
    assert r["hit_frac"] > 0.95
    assert r["pass_frames_max"] == 3


def test_48_and_64_particles(runs):
    assert runs[(2, False)]["pass_frames_max"] <= 4
    assert runs[(2, True)]["pass_frames_max"] <= 7
    assert runs[(3, False)]["pass_frames_max"] <= 8
    assert runs[(3, True)]["pass_frames_max"] <= 13


@pytest.mark.parametrize("mode", [1, 3])
def test_ui_work_does_not_overrun(mode):
    h, p = measure.ui_stress(mode)
    assert p.lag == 0
    assert max(p.tick_work) + max(h.nmi_cycles) < FRAME
    assert max(h.nmi_cycles) > 900          # the VRAM queue really was exercised


def test_mode_change_and_respawn_fit_in_a_frame():
    """Respawning 64 particles is the dearest single tick."""
    import harness65
    h = harness65.Harness()
    h.run_ticks(10)
    measure.set_mode(h, 3)
    p = measure.Probe(h)
    for pad in (0x10, 0x30, 0, 0x04, 0, 0x08, 0, 0x40, 0x60, 0, 0x10, 0):
        h.pad = pad                         # randomize, respawn, 48, 64, preset, randomize
        h.run_ticks(1)
    assert h.peek(h.sym["nparts"]) == 64
    assert h.peek(h.sym["lag_count"]) == 0
    assert max(p.tick_work) + max(h.nmi_cycles) < FRAME
