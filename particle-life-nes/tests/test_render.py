"""Picture tests in cynes, a cycle-accurate NES emulator with a real PPU:
sprites, the 8-per-scanline limit and the OAM rotation, HUD and overlay tiles.
The checks read the emulator's RGB frame buffer (240x256x3)."""
import numpy as np
import pytest

import gen_chr
import gen_tables
import nesrun
import plconfig as C
import romlib

B = romlib.BTN
TILES, NAMES = gen_chr.build()
# longest stretch (frames) a particle may stay undrawn with this many on one line
MAX_GAP = {24: 12, 40: 28, 64: 28}


def lit(frame):
    return frame.astype(int).sum(axis=2) > 0


def tile_mask(frame, addr):
    """8x8 boolean mask of the background tile at nametable address addr."""
    a = addr - 0x2000
    col, row = a % 32, a // 32
    return lit(frame)[row * 8:row * 8 + 8, col * 8:col * 8 + 8]


def expect_tile(frames, addr, name, slack=0):
    """The tile at addr shows glyph `name` (sprites may cover a few pixels, so
    several frames can be passed and the best one counts)."""
    want = np.array(TILES[NAMES[name]]) > 0
    best = min(int((tile_mask(f, addr) != want).sum()) for f in frames)
    assert best <= slack, "tile %s at $%04X: %d pixels differ" % (name, addr, best)


def hide_particles(c):
    """Park the main loop, switch the force pass off and move every particle
    off-screen so that background tiles can be compared exactly."""
    c.park_at(c.v16("tick_count") + 2)
    s = c.sym
    c.poke(s["dbg_nophys"], 1)
    for p in range(64):
        c.poke(s["ys_hi"] + p, 245)
        for arr in ("vx_hi", "vx_lo", "vy_hi", "vy_lo"):
            c.poke(s[arr] + p, 0)
    c.unpark()
    c.step(4)


def test_boots_and_runs_600_frames_without_lag():
    c = nesrun.Console()
    c.step(20)
    lag0, t0, f0 = c.v("lag_count"), c.v16("tick_count"), c.v16("nmi_count")
    c.step(600)
    assert not c.nes.has_crashed
    assert c.v16("nmi_count") - f0 == 600
    assert c.v16("tick_count") - t0 == 600      # one main-loop tick per frame, never late
    assert c.v("lag_count") == lag0 == 0
    assert c.v("nparts") == 32
    assert 30 <= c.v("hz") <= 40                # measured physics rate shown in the HUD


@pytest.mark.parametrize("mode", [0, 2, 3])
def test_other_modes_run_without_lag(mode):
    c = nesrun.Console()
    c.step(20)
    while c.v("mode") != mode:
        c.press(B["UP"] if c.v("mode") < mode else B["DOWN"])
    c.step(5)
    lag0, t0 = c.v("lag_count"), c.v16("tick_count")
    c.step(600)
    assert c.v("nparts") == C.MODES[mode]
    assert c.v("lag_count") == lag0 == 0
    assert c.v16("tick_count") - t0 == 600
    lo, hi = {0: (60, 60), 2: (12, 20), 3: (6, 10)}[mode]
    assert lo <= c.v("hz") <= hi


def test_every_particle_is_drawn_where_ram_says():
    c = nesrun.Console()
    c.park_at(150)
    c.step(2)
    s = c.sym
    n = c.v("nparts")
    xs = [c.peek(s["xs_hi"] + p) for p in range(n)]
    ys = [c.peek(s["ys_hi"] + p) for p in range(n)]
    frame = c.frame
    on = lit(frame)
    # scanlines with more than 8 sprites drop some: only check uncrowded particles
    def crowd(p):
        return sum(1 for q in range(n) if ys[q] <= ys[p] + 1 <= ys[q] + 7 or
                   ys[q] <= ys[p] <= ys[q] + 7)
    colors = {}
    checked = 0
    for p in range(n):
        if ys[p] >= 238 or xs[p] >= 255 or crowd(p) > 8:
            continue
        y, x = ys[p] + 1, xs[p]             # sprites are drawn one scanline late
        assert on[y:y + 2, x:x + 2].all(), "particle %d not drawn at (%d,%d)" % (p, x, y)
        colors.setdefault(p // (n // 4), set()).add(tuple(frame[y, x]))
        checked += 1
    assert checked >= 20
    # one colour per species, four different colours
    assert all(len(v) == 1 for v in colors.values())
    assert len({next(iter(v)) for v in colors.values()}) == 4
    # and nothing else is lit below the HUD: exactly the dots
    assert on[40:].sum() <= 4 * n


def _line_up(c, count, y=100):
    """Put `count` particles on one scanline, the rest on lines of their own."""
    s = c.sym
    n = c.v("nparts")
    c.park_at(c.v16("tick_count") + 2)
    c.poke(s["dbg_nophys"], 1)
    xs = []
    for p in range(n):
        if p < count:
            px, py = 8 + p * (240 // count), y
        else:
            px, py = 16, (y + 20 + 9 * (p - count)) % 256
            if 90 <= py <= 110 or py > 230:
                py = 250                    # hidden rows
        xs.append(px)
        c.poke(s["xs_hi"] + p, px)
        c.poke(s["ys_hi"] + p, py)
        for arr in ("vx_hi", "vx_lo", "vy_hi", "vy_lo"):
            c.poke(s[arr] + p, 0)
    c.unpark()
    c.step(3)
    return xs[:count]


def _visible(frame, xs, y=100):
    on = lit(frame)
    return [bool(on[y + 1, x]) for x in xs]


def test_sprite_overflow_becomes_flicker_16_on_a_line():
    """16 particles on one scanline: the PPU draws 8 per frame. Forward and
    backward OAM order alternate, so each particle is drawn every other frame;
    when the rotation base moves (every 4 frames) one can miss two in a row."""
    c = nesrun.Console()
    c.step(10)
    xs = _line_up(c, 16)
    vis = [_visible(c.step(), xs) for _ in range(64)]
    for v in vis:
        assert sum(v) == 8                  # the hardware limit, really emulated
    strict = 0
    for p in range(16):
        shown = [v[p] for v in vis]
        assert sum(shown) >= len(vis) * 3 // 8          # ~half the frames each
        run = gap = 0
        for sh in shown:
            run = 0 if sh else run + 1
            gap = max(gap, run)
        assert gap <= 2, "particle %d missing %d frames in a row" % (p, gap)
    for f in range(len(vis) - 1):
        strict += all(vis[f][p] or vis[f + 1][p] for p in range(16))
    # consecutive frame pairs that show all 16: all except the base moves
    assert strict >= (len(vis) - 1) * 3 // 4


@pytest.mark.parametrize("mode,count", [(1, 24), (3, 40), (3, 64)])
def test_sprite_overflow_dense_line_still_shows_everyone(mode, count):
    """More than 16 on a line cannot all be shown every other frame; the
    rotation must still reach each one within a few frames."""
    c = nesrun.Console()
    c.step(10)
    while c.v("mode") != mode:
        c.press(B["UP"])
    xs = _line_up(c, count)
    frames = 8 * count
    vis = [_visible(c.step(), xs) for _ in range(frames)]
    assert all(sum(v) == 8 for v in vis)
    worst = 0
    for p in range(count):
        gap = run = 0
        for v in vis:
            run = 0 if v[p] else run + 1
            gap = max(gap, run)
        worst = max(worst, gap)
        assert any(v[p] for v in vis), "particle %d never drawn" % p
    print("\n%d on a line: longest invisible stretch %d frames" % (count, worst))
    assert worst <= MAX_GAP[count], worst


def test_hud_shows_particle_count_and_measured_rate():
    c = nesrun.Console()
    c.step(130)                             # two HUD updates
    hide_particles(c)
    frames = [c.step() for _ in range(2)]
    hz = c.v("hz")
    expect_tile(frames, gen_tables.HUD_N_ADDR, "D3")
    expect_tile(frames, gen_tables.HUD_N_ADDR + 1, "D2")
    expect_tile(frames, gen_tables.HUD_HZ_ADDR, "D%d" % (hz // 10))
    expect_tile(frames, gen_tables.HUD_HZ_ADDR + 1, "D%d" % (hz % 10))
    expect_tile(frames, 0x2000 + C.HUD_ROW * 32 + 2, "LP")


def test_overlay_toggle_edit_cursor_and_presets():
    c = nesrun.Console()
    c.step(30)
    hide_particles(c)
    lag0 = c.v("lag_count")                 # (parking the loop counts as lag)
    region = (slice(C.OV_ROW * 8, (C.OV_ROW + 10) * 8), slice(C.OV_COL * 8, (C.OV_COL + 10) * 8))
    assert not lit(c.frame)[region].any()           # hidden: black on black

    c.press(B["SELECT"])
    c.step(4)
    assert c.v("overlay_on") == 1
    f = [c.frame]
    assert lit(c.frame)[region].sum() > 300
    sign = ["MINUS"] * 3 + ["BLANK"] + ["PLUS"] * 3
    digit = ["NEG3", "NEG2", "NEG1", "ZERO", "POS1", "POS2", "POS3"]

    def check_table():
        fr = [c.frame]
        for i in range(16):
            lv = c.peek(c.sym["levels"] + i)
            expect_tile(fr, gen_tables.cell_addr(i), sign[lv])
            expect_tile(fr, gen_tables.cell_addr(i) + 1, digit[lv])

    check_table()
    assert [c.peek(c.sym["levels"] + i) for i in range(16)] == C.preset_levels(0)
    expect_tile(f, gen_tables.cell_addr(0) + 32, "UNDER")       # cursor under cell 0

    # move to row 2, column 1 and raise it twice, lower once
    c.press(B["DOWN"]); c.press(B["DOWN"]); c.press(B["RIGHT"])
    c.step(3)
    idx = 2 * 4 + 1
    expect_tile([c.frame], gen_tables.cell_addr(0) + 32, "BLANK")
    expect_tile([c.frame], gen_tables.cell_addr(idx) + 32, "UNDER")
    before = c.peek(c.sym["levels"] + idx)
    c.press(B["A"]); c.press(B["A"]); c.press(B["B"])
    c.step(3)
    assert c.peek(c.sym["levels"] + idx) == before + 1
    check_table()
    # force pointers follow the cell (both directions of the pair)
    base = c.sym["force_tables"] >> 8
    assert c.peek(c.sym["fhi"] + idx) == base + 4 * (before + 1)
    assert c.peek(c.sym["fhj"] + 1 * 4 + 2) == base + 4 * (before + 1) + 2

    # species colours: 4 row headers have 4 different colours
    cols = set()
    for sp in range(4):
        y = (C.OV_ROW + 2 + 2 * sp) * 8 + 3
        x = (C.OV_COL + 1) * 8 + 3
        cols.add(tuple(c.frame[y, x]))
    assert len(cols) == 4

    # B+Select: next preset, repainted one cell per frame
    c.press(B["SELECT"], held=B["B"])
    c.step(20)
    assert [c.peek(c.sym["levels"] + i) for i in range(16)] == C.preset_levels(1)
    check_table()

    # Start: randomize
    c.press(B["START"])
    c.step(20)
    lv = [c.peek(c.sym["levels"] + i) for i in range(16)]
    assert lv != C.preset_levels(1) and all(0 <= v <= 6 for v in lv)
    check_table()

    # Select again hides it
    c.press(B["SELECT"])
    c.step(4)
    assert c.v("overlay_on") == 0
    assert not lit(c.frame)[region].any()
    assert c.v("lag_count") == lag0         # none of the UI work overran a frame


def test_start_select_respawns():
    c = nesrun.Console()
    c.step(120)
    s = c.sym
    before = c.ram(s["xs_hi"], 32)
    c.press(B["START"], held=B["SELECT"])
    c.step(1)
    after = c.ram(s["xs_hi"], 32)
    assert before != after
    assert c.v("nparts") == 32
