"""The generated force tables: shape, symmetry, and that the ROM carries them."""
import math

import gen_tables
import plconfig as C
import romlib


def test_levels_and_ranges():
    tabs = gen_tables.force_tables()
    assert len(tabs) == 7
    for fxp, fyp, fxn, fyn in tabs:
        assert len(fxp) == len(fyp) == 256
        assert all(-128 <= v <= 127 for v in fxp + fyp)
        assert fxn == [-v for v in fxp] and fyn == [-v for v in fyp]


def test_mirror_symmetry():
    """Bucket b and bucket 15-b are mirror images, so F(-d) = -F(d) exactly."""
    for fxp, fyp, _, _ in gen_tables.force_tables():
        for by in range(16):
            for bx in range(16):
                i, m = by * 16 + bx, (15 - by) * 16 + (15 - bx)
                assert fxp[m] == -fxp[i] and fyp[m] == -fyp[i]
                # 4-fold symmetry of the profile
                assert fyp[bx * 16 + by] == fxp[i]


def test_short_range_repulsion_is_level_independent():
    tabs = gen_tables.force_tables()
    for by in range(16):
        for bx in range(16):
            cx, cy = 8 * bx - 60, 8 * by - 60
            if math.hypot(cx, cy) < C.R0:
                i = by * 16 + bx
                vals = {(t[0][i], t[1][i]) for t in tabs}
                assert len(vals) == 1
                fx, fy = vals.pop()
                assert fx * cx + fy * cy < 0          # points away from the other particle


def test_neutral_level_has_no_long_range_force():
    fxp, fyp, _, _ = gen_tables.force_tables()[3]
    for by in range(16):
        for bx in range(16):
            if math.hypot(8 * bx - 60, 8 * by - 60) >= C.R0:
                assert fxp[by * 16 + bx] == 0 and fyp[by * 16 + bx] == 0


def test_attraction_sign_follows_level():
    tabs = gen_tables.force_tables()
    i = 8 * 16 + 13                     # dx ~ +44, dy ~ +4: mid range
    assert tabs[6][0][i] > tabs[5][0][i] > tabs[4][0][i] > 0
    assert tabs[0][0][i] < tabs[1][0][i] < tabs[2][0][i] < 0


def test_rom_contains_the_tables():
    sym = romlib.symbols()
    prg = romlib.prg_bytes()
    base = sym["force_tables"]
    assert base & 0xFF == 0, "force tables must be page aligned"
    off = base - 0x8000
    for level, tabs in enumerate(gen_tables.force_tables()):
        for k, t in enumerate(tabs):
            page = prg[off + (level * 4 + k) * 256: off + (level * 4 + k + 1) * 256]
            assert list(page) == [v & 0xFF for v in t]


def test_rom_layout():
    with open(romlib.ROM_PATH, "rb") as f:
        rom = f.read()
    assert len(rom) == 16 + 0x8000 + 0x2000
    assert rom[4] == 2 and rom[5] == 1 and rom[6] >> 4 == 0     # NROM
    sym = romlib.symbols()
    assert sym["xs_hi"] == 0x0300 and sym["vx_hi"] == 0x0400     # layout from the brief
    # zero-page code must fit behind the variables
    assert sym["__ZPCODE_RUN__"] + sym["__ZPCODE_SIZE__"] <= 0x100
