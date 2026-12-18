"""Shared constants for the table generator, the reference simulation and the tests.

Everything the ROM and refsim.py must agree on lives here, so there is exactly
one place to change a number.
"""

# ---- world / force law -------------------------------------------------
RADIUS = 64          # interaction box half-width in px (cull if |dx| or |dy| >= 64)
R0 = 16              # short-range repulsion radius (px), same for every species pair
AMP = 40             # peak attraction at |level| = 3, in velocity-lo units (1/256 px/tick)
REP = 100            # repulsion strength at d -> 0
NLEVELS = 7          # levels 0..6 are displayed as -3..+3 (3 = neutral)
BUCKET = 8           # px per force-table bucket
NB = 16              # buckets per axis: signed offsets -64..+63

SEED = 0xACE1        # LFSR seed at reset
MODES = [16, 32, 48, 64]
DEFAULT_MODE = 1     # 32 particles

# ---- NTSC timing -------------------------------------------------------
FRAME_CYCLES = 29780     # 29780.5 really; we budget against the short frame

# ---- measured cycle costs (py65 harness: tools/measure.py, tests/test_cycles.py)
# The scheduler in physics.s spends "units"; one unit is the extra cost of a
# pair that interacts over one that is culled on x (the dearer cull).
# tests/test_cycles.py fails if a measurement ever exceeds one of these.
CYC_PAIR_HIT = 112       # pair inside the box: 107 plain, +11..13 per accumulator carry (avg < 110)
CYC_PAIR_CULL_X = 31     # culled on |dx| (after the y test passed)
CYC_PAIR_CULL_Y = 16     # culled on |dy|
UNIT = CYC_PAIR_HIT - CYC_PAIR_CULL_X
CYC_SEG_OVH = 164        # per segment (one i against one species block)
CYC_BP_OVH = 155         # per block pair: patch table pages and ranges
CYC_APPLY_PER_PART = 160 # pass end: v += (acc - v) >> 3 for x and y
CYC_APPLY_OVH = 80
CYC_PER_PART_TICK = 93   # integrate position + write the OAM entry, every tick
CYC_RENDER_OVH = 80
CYC_NMI = 800            # NMI with OAM DMA and the HUD's two tiles
CYC_TICK_FIXED = 600     # pad read, idle UI, HUD, loop glue
CYC_UI = 1200            # extra on a tick with UI work: handlers + the longer NMI after it
CYC_MARGIN = 200         # safety: rounding, one top-up, one failed check per tick

RESERVE_MAX = 110        # see physics.s: the budget is an 8-bit counter plus a top-up
UI_UNITS = -(-CYC_UI // UNIT)


def ceil_div(a, b):
    return -(-a // b)


def seg_cost(n, nparts):
    """Cycles charged up front for a segment of n pairs (all assumed culled).
    The block-pair setup is spread over the segments of the smallest block pair."""
    bp_share = ceil_div(CYC_BP_OVH, nparts // 4 - 1)
    return CYC_SEG_OVH + bp_share + CYC_PAIR_CULL_X * n


def seg_base(n, nparts):
    """(whole units, fraction in 1/256 units) of seg_cost. The scheduler carries
    the fraction from segment to segment so rounding up does not waste budget."""
    c = seg_cost(n, nparts)
    return c // UNIT, ceil_div((c % UNIT) * 256, UNIT) if c % UNIT else 0


def seg_need(n, nparts):
    """Units that must be available before the segment may start (all pairs hit,
    and the fraction carries)."""
    return seg_base(n, nparts)[0] + 1 + n


def apply_need(nparts):
    return ceil_div(CYC_APPLY_OVH + CYC_APPLY_PER_PART * nparts, UNIT)


def tick_budget(nparts, ui_busy=False):
    avail = (FRAME_CYCLES - CYC_NMI - CYC_TICK_FIXED - CYC_RENDER_OVH
             - CYC_PER_PART_TICK * nparts - CYC_MARGIN)
    return min(avail // UNIT, 255 + RESERVE_MAX) - (UI_UNITS if ui_busy else 0)


def rot_step(nparts):
    return nparts // 4 + 1       # coprime with 16, 32, 48, 64


# ---- presets: PRESETS[k][a][b] = how species a feels about species b, -3..+3
PRESETS = [
    ("chasers", [[ 1,  3, -1, -2],
                 [-2,  1,  3, -1],
                 [-1, -2,  1,  3],
                 [ 3, -1, -2,  1]]),
    ("cells",   [[ 3, -2, -2, -2],
                 [-2,  3, -2, -2],
                 [-2, -2,  3, -2],
                 [-2, -2, -2,  3]]),
    ("snakes",  [[ 3,  2,  0, -1],
                 [-1,  3,  2,  0],
                 [ 0, -1,  3,  2],
                 [ 2,  0, -1,  3]]),
    ("uniform", [[ 2,  2,  2,  2],
                 [ 2,  2,  2,  2],
                 [ 2,  2,  2,  2],
                 [ 2,  2,  2,  2]]),
]


def preset_levels(k):
    """Flat list of 16 level indices 0..6 for preset k (index a*4+b)."""
    m = PRESETS[k][1]
    return [m[a][b] + 3 for a in range(4) for b in range(4)]


# ---- NES colours -------------------------------------------------------
SPECIES_COLORS = [0x15, 0x2A, 0x21, 0x28]     # pink, green, sky blue, yellow
COL_BG = 0x0F
COL_POS, COL_NEG, COL_TEXT, COL_DIM = 0x2C, 0x16, 0x30, 0x10

# ---- overlay geometry (tile coordinates, all even so they align with the
# 16x16 px attribute grid) ------------------------------------------------
OV_COL, OV_ROW = 10, 8
HUD_ROW = 2
