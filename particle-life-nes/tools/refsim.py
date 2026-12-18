#!/usr/bin/env python3
"""Bit-exact reference simulation of the Particle Life NES ROM.

Same fixed-point math, same generated tables, same LFSR, same scheduler as
src/physics.s. After T ticks, `Sim` holds exactly the bytes the ROM has in
RAM after T main-loop ticks (tests/test_refmatch.py checks this against the
real ROM running in an emulator).

    python3 tools/refsim.py --preview docs/preview.png     # matplotlib picture
    python3 tools/refsim.py --ticks 600 --mode 1 --dump    # print final state
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plconfig as C
import gen_tables


def s8(v):
    return v - 256 if v >= 128 else v


def s16(v):
    return v - 65536 if v >= 32768 else v


class Sim:
    def __init__(self, mode=C.DEFAULT_MODE, preset=0, seed=C.SEED):
        self.tables = gen_tables.force_tables()
        self.seed = seed
        self.levels = [0] * 16
        self.busy_prev = False
        self.frac = 0               # fractional part of the scheduler budget
        self.pad_prev = 0
        self.preset_idx = preset
        self.overlay_on = False
        self.cur_x = self.cur_y = 0
        self.nmi_offset = 0         # nmi_count - tick_count on the console (for randomize)
        self.load_preset(preset)
        self.tick_count = 0
        self.pass_count = 0
        self.pairs_hit = 0          # statistics only
        self.pairs_seen = 0
        self.x = [0] * 64           # 8.8 positions as 16-bit unsigned
        self.y = [0] * 64
        self.vx = [0] * 64          # 8.8 velocities as 16-bit unsigned
        self.vy = [0] * 64
        self.ax = [0] * 64          # force accumulators (plain ints)
        self.ay = [0] * 64
        self.set_mode(mode)

    # ---- LFSR, identical to `rng` in main.s -----------------------------
    def rng(self):
        lo, hi = self.seed & 0xFF, self.seed >> 8
        for _ in range(8):
            c = lo >> 7
            lo = (lo << 1) & 0xFF
            c2 = hi >> 7
            hi = ((hi << 1) | c) & 0xFF
            if c2:
                lo ^= 0x39
        self.seed = (hi << 8) | lo
        return lo

    def load_preset(self, k):
        self.levels = list(C.preset_levels(k))
        self.redraw_idx = 0         # the ROM repaints the table, one cell per tick

    def randomize(self, nmi_count_lo):
        lo = (self.seed & 0xFF) ^ nmi_count_lo
        if lo == 0:
            lo = 0x5A
        self.seed = (self.seed & 0xFF00) | lo
        for i in range(16):
            while True:
                v = self.rng() & 7
                if v != 7:
                    break
            self.levels[i] = v
        self.redraw_idx = 0

    def set_mode(self, mode):
        self.mode = mode
        self.n = C.MODES[mode]
        bs = self.n // 4
        self.blk_end = [bs * (b + 1) for b in range(4)]
        self.respawn()

    def respawn(self):
        # like the ROM, only the first n entries are rewritten
        for p in range(self.n):
            self.x[p] = self.rng() << 8
            self.y[p] = self.rng() << 8
            self.vx[p] = self.vy[p] = 0
            self.ax[p] = self.ay[p] = 4
        self.pass_reset()

    def pass_reset(self):
        self.phase = 0
        self.ph_a = self.ph_b = 0
        self.bp_open = False

    # ---- one main-loop tick ---------------------------------------------
    def tick(self, pad=0):
        """pad: controller byte for this tick (A=$80 B=$40 Select=$20 Start=$10
        Up=$08 Down=$04 Left=$02 Right=$01). Mirrors main_tick + ui_update."""
        self.tick_count += 1
        pad_new = pad & ~self.pad_prev
        self.pad_prev = pad
        busy_now = pad_new != 0 or self.redraw_idx < 16
        busy = busy_now or self.busy_prev
        self.busy_prev = busy_now
        heavy = self.ui(pad, pad_new)
        if self.redraw_idx < 16:
            self.redraw_idx += 1
        if heavy:
            return
        n = self.n
        for p in range(n):
            self.y[p] = (self.y[p] + self.vy[p]) & 0xFFFF
            self.x[p] = (self.x[p] + self.vx[p]) & 0xFFFF
        self.budget = C.tick_budget(n, busy)
        self.applied = False
        self.physics_slice()

    def ui(self, pad, pad_new):
        """ui_update in ui.s. Returns True for a "heavy" tick (no integrate, no physics)."""
        A, B, SEL, START, UP, DOWN, LEFT, RIGHT = 0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1
        heavy = False
        if pad_new & SEL:
            if pad & START:
                self.respawn()
                heavy = True
            elif pad & B:
                self.preset_idx = (self.preset_idx + 1) % len(C.PRESETS)
                self.load_preset(self.preset_idx)
                heavy = True
            else:
                self.overlay_on = not self.overlay_on
        elif pad_new & START:
            if pad & SEL:
                self.respawn()
            else:
                self.randomize((self.tick_count + self.nmi_offset) & 0xFF)
            heavy = True
        if not self.overlay_on:
            if pad_new & UP and self.mode < 3:
                self.set_mode(self.mode + 1)
                heavy = True
            elif pad_new & DOWN and self.mode > 0:
                self.set_mode(self.mode - 1)
                heavy = True
        else:
            if pad_new & UP:
                self.cur_y -= 1
            if pad_new & DOWN:
                self.cur_y += 1
            if pad_new & LEFT:
                self.cur_x -= 1
            if pad_new & RIGHT:
                self.cur_x += 1
            self.cur_x &= 3
            self.cur_y &= 3
            i = self.cur_y * 4 + self.cur_x
            if pad_new & A and self.levels[i] < 6:
                self.levels[i] += 1
            if pad_new & B and not pad & SEL and self.levels[i] > 0:
                self.levels[i] -= 1
        return heavy

    def physics_slice(self):
        n = self.n
        bs = n // 4
        while True:
            if self.phase == 1:
                if self.applied or self.budget < C.apply_need(n):
                    return
                self.budget -= C.apply_need(n)
                self.apply()
                continue
            a, b = self.ph_a, self.ph_b
            if not self.bp_open:
                # the ROM patches the table pages here, so a table edit takes
                # effect at the next block pair
                self.lv_ab = self.levels[a * 4 + b]
                self.lv_ba = self.levels[b * 4 + a]
                self.ph_i = a * bs
                self.iend = (a + 1) * bs - (1 if a == b else 0)
                self.bp_open = True
            jend = (b + 1) * bs
            while self.ph_i < self.iend:
                i = self.ph_i
                j0 = i + 1 if a == b else b * bs
                cnt = jend - j0
                if self.budget < C.seg_need(cnt, n):
                    return
                whole, frac = C.seg_base(cnt, n)
                self.frac -= frac
                if self.frac < 0:           # fraction borrowed: one more unit
                    self.frac += 256
                    whole += 1
                self.budget -= whole
                self.segment(i, j0, jend)
                self.ph_i += 1
            self.bp_open = False
            self.ph_b += 1
            if self.ph_b == 4:
                self.ph_a += 1
                self.ph_b = self.ph_a
                if self.ph_a == 4:
                    self.phase = 1

    def segment(self, i, j0, jend):
        fxp, fyp, _, _ = self.tables[self.lv_ab]
        _, _, fxn, fyn = self.tables[self.lv_ba]
        yi = self.y[i] >> 8
        xi = self.x[i] >> 8
        for j in range(j0, jend):
            self.pairs_seen += 1
            dy = ((self.y[j] >> 8) - yi + C.RADIUS) & 0xFF
            if dy >= 128:
                continue
            dx = ((self.x[j] >> 8) - xi + C.RADIUS) & 0xFF
            if dx >= 128:
                continue
            idx = ((dy & 0x78) << 1) | (dx >> 3)
            self.budget -= 1
            self.pairs_hit += 1
            self.ax[i] += fxp[idx]
            self.ay[i] += fyp[idx]
            self.ax[j] += fxn[idx]
            self.ay[j] += fyn[idx]

    def apply(self):
        for p in range(self.n):
            t = s16((self.ax[p] - self.vx[p]) & 0xFFFF)
            self.vx[p] = (self.vx[p] + (t >> 3)) & 0xFFFF
            t = s16((self.ay[p] - self.vy[p]) & 0xFFFF)
            self.vy[p] = (self.vy[p] + (t >> 3)) & 0xFFFF
            self.ax[p] = self.ay[p] = 4
        self.pass_reset()
        self.applied = True
        self.pass_count += 1

    # ---- RAM image of the particle arrays ($0300-$04FF) -----------------
    def ram_image(self):
        out = bytearray(0x200)
        for p in range(64):
            out[0x000 + p] = self.x[p] >> 8
            out[0x040 + p] = self.x[p] & 0xFF
            out[0x080 + p] = self.y[p] >> 8
            out[0x0C0 + p] = self.y[p] & 0xFF
            out[0x100 + p] = self.vx[p] >> 8
            out[0x140 + p] = self.vx[p] & 0xFF
            out[0x180 + p] = self.vy[p] >> 8
            out[0x1C0 + p] = self.vy[p] & 0xFF
        return bytes(out)

    def species(self, p):
        return p // (self.n // 4)


NES_RGB = {0x15: "#e4007c", 0x2A: "#4cdc48", 0x21: "#3cbcfc", 0x28: "#f8d878"}


def preview(path, ticks=900, trail=240):
    """Grid of presets x particle counts: final positions plus a short trail."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    modes = [1, 3]
    fig, axes = plt.subplots(len(modes), len(C.PRESETS),
                             figsize=(3.2 * len(C.PRESETS), 3.3 * len(modes)),
                             facecolor="black")
    for r, mode in enumerate(modes):
        for c, (name, _) in enumerate(C.PRESETS):
            sim = Sim(mode=mode, preset=c)
            hist = []
            for t in range(ticks):
                sim.tick()
                if t >= ticks - trail and t % 4 == 0:
                    hist.append(([v >> 8 for v in sim.x[:sim.n]],
                                 [v >> 8 for v in sim.y[:sim.n]]))
            ax = axes[r][c]
            ax.set_facecolor("black")
            cols = [NES_RGB[C.SPECIES_COLORS[sim.species(p)]] for p in range(sim.n)]
            for k, (xs, ys) in enumerate(hist):
                ax.scatter(xs, ys, s=3, c=cols, alpha=0.08 + 0.3 * k / len(hist),
                           linewidths=0)
            ax.scatter(*hist[-1], s=14, c=cols, linewidths=0)
            ax.axhline(240, color="#444444", lw=0.6, ls=":")
            ax.set_xlim(0, 256)
            ax.set_ylim(256, 0)
            ax.set_aspect("equal")
            ax.set_xticks([])
            ax.set_yticks([])
            hz = 60.0 * sim.pass_count / sim.tick_count
            ax.set_title("%s, N=%d, %.0f Hz physics" % (name, sim.n, hz),
                         color="white", fontsize=9)
            for sp in ax.spines.values():
                sp.set_color("#444444")
    fig.suptitle("refsim.py: %d ticks, last %d as trails (dotted line = bottom of the "
                 "visible 240 rows)" % (ticks, trail), color="white", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=110, facecolor="black")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", type=int, default=C.DEFAULT_MODE, help="0..3 = 16/32/48/64")
    ap.add_argument("--preset", type=int, default=0)
    ap.add_argument("--ticks", type=int, default=600)
    ap.add_argument("--dump", action="store_true")
    ap.add_argument("--preview", metavar="PNG")
    a = ap.parse_args()
    if a.preview:
        preview(a.preview)
        return 0
    sim = Sim(mode=a.mode, preset=a.preset)
    for _ in range(a.ticks):
        sim.tick()
    print("N=%d ticks=%d passes=%d (%.1f Hz at 60 ticks/s) pairs hit %.0f%%" % (
        sim.n, sim.tick_count, sim.pass_count, 60.0 * sim.pass_count / sim.tick_count,
        100.0 * sim.pairs_hit / max(1, sim.pairs_seen)))
    if a.dump:
        img = sim.ram_image()
        for off in range(0, len(img), 32):
            print("%04X: %s" % (0x300 + off, img[off:off + 32].hex()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
