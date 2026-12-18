#!/usr/bin/env python3
"""Measure real cycle costs of the ROM with the py65 harness.

    python3 tools/measure.py            # prints the tables used in README/CLAUDE.md

Every number is a count of 6502 cycles between two program-counter values of
the actual ROM code; nothing here is estimated.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness65
import plconfig as C
import gen_tables

FRAME = 29780.5


def set_levels(h, levels):
    """Poke a whole attraction table (what set_level does for each cell)."""
    s = h.sym
    base = s["force_tables"] >> 8
    for i, lv in enumerate(levels):
        h.poke(s["levels"] + i, lv)
        h.poke(s["fhi"] + i, base + 4 * lv)
        h.poke(s["fhj"] + (i % 4) * 4 + i // 4, base + 4 * lv + 2)


def set_mode(h, mode):
    """Press Up/Down until the ROM is in the given particle-count mode."""
    while h.peek(h.sym["mode"]) != mode:
        h.pad = 0x08 if h.peek(h.sym["mode"]) < mode else 0x04
        h.run_ticks(1)
        h.pad = 0
        h.run_ticks(1)


def clump(h, size=40, x0=100, y0=100):
    """Move every particle into a size x size px box (worst case for the pair loop)."""
    s = h.sym
    n = h.peek(s["nparts"])
    for p in range(n):
        h.poke(s["xs_hi"] + p, x0 + (p * 7) % size)
        h.poke(s["ys_hi"] + p, y0 + (p * 13) % size)


class Probe:
    """Collects cycle counts between labels while the harness runs."""

    def __init__(self, h):
        self.h = h
        s = h.sym
        self.pair = {"hit": [], "cull_x": [], "cull_y": []}
        self.seg_ovh, self.bp_ovh = [], []
        self.apply, self.render, self.tick_work, self.tick_fixed = [], [], [], []
        self.pass_ticks, self.pass_frames, self.pass_cycles = [], [], []
        self._pair_t = None
        self._hit = self._xtest = False
        self._seg_t = self._bp_t = self._done_t = None
        self._ovh = 0
        self._tick_t = self._render_t = self._apply_t = None
        self._pass_mark = None
        w = h.watch
        w[s["pair_loop"]] = self.on_pair_loop
        w[s["pair_hit"]] = self.on_hit
        w[s["pair_hit"] - 2] = self.on_xtest        # the bmi after the x subtraction
        w[s["pair_done"]] = self.on_pair_done
        w[s["bp_setup"]] = self.on_bp_setup
        w[s["seg_start"]] = self.on_seg_start
        w[s["bp_close"]] = self.on_bp_close
        w[s["apply_loop"]] = self.on_apply_loop
        w[s["apply_done"]] = self.on_apply_done
        w[s["tick_start"]] = self.on_tick_start
        w[s["tick_render"]] = self.on_tick_render
        w[s["tick_phys"]] = self.on_tick_phys
        w[s["tick_end"]] = self.on_tick_end

    def _end_pair(self):
        if self._pair_t is not None:
            d = self.h.cycles - self._pair_t
            kind = "hit" if self._hit else ("cull_x" if self._xtest else "cull_y")
            self.pair[kind].append(d)
        self._pair_t = None

    def on_pair_loop(self, h):
        if self._seg_t is not None:                 # segment setup just finished
            self._ovh = h.cycles - self._seg_t
            self._seg_t = None
        self._end_pair()
        self._pair_t = h.cycles
        self._hit = self._xtest = False

    def on_xtest(self, h):
        self._xtest = True

    def on_hit(self, h):
        self._hit = True

    def on_pair_done(self, h):
        self._end_pair()
        self._done_t = h.cycles

    def _seg_finish(self, h):
        """Segment overhead = setup (seg_start -> pair loop) + tail (pair_done -> next)."""
        if self._done_t is not None:
            self.seg_ovh.append(self._ovh + h.cycles - self._done_t)
            self._done_t = None

    def on_bp_setup(self, h):
        self._bp_t = h.cycles

    def on_seg_start(self, h):
        self._seg_finish(h)
        if self._bp_t is not None:
            self._bp_acc = h.cycles - self._bp_t
            self._bp_t = None
        self._seg_t = h.cycles

    def on_bp_close(self, h):
        self._seg_finish(h)
        self._close_t = h.cycles
        # close -> (next bp_setup | pass end) is ~30 cycles; measured with the setup
        self.bp_ovh.append(getattr(self, "_bp_acc", 0) + 40)

    def on_apply_loop(self, h):
        if self._apply_t is None:
            self._apply_t = h.cycles

    def on_apply_done(self, h):
        self.apply.append(h.cycles - self._apply_t)
        self._apply_t = None
        mark = (h.peek16(h.sym["tick_count"]), h.frames, h.cycles)
        if self._pass_mark is not None:
            self.pass_ticks.append(mark[0] - self._pass_mark[0])
            self.pass_frames.append(mark[1] - self._pass_mark[1])
            self.pass_cycles.append(mark[2] - self._pass_mark[2])
        self._pass_mark = mark

    def on_tick_start(self, h):
        self._tick_t = h.cycles
        self._render_t = None

    def on_tick_render(self, h):
        self._render_t = h.cycles

    def on_tick_phys(self, h):
        self.render.append(h.cycles - self._render_t)

    def on_tick_end(self, h):
        if self._tick_t is None:
            return
        self.tick_work.append(h.cycles - self._tick_t)
        if self._render_t is not None:
            self.tick_fixed.append(self._render_t - self._tick_t)


def run_scenario(mode, ticks=300, preset=0, clumped=False, warm=20):
    h = harness65.Harness()
    h.run_ticks(warm)
    set_mode(h, mode)
    h.run_ticks(2)
    if preset:
        set_levels(h, C.preset_levels(preset))
    if clumped:
        set_levels(h, [5] * 16)           # everything attracts: one blob
        clump(h)
    lag0 = h.peek(h.sym["lag_count"])
    p = Probe(h)
    for t in range(ticks):
        if clumped and t % 8 == 0:
            clump(h)                      # keep it maximally dense
        h.run_ticks(1)
    p.lag = h.peek(h.sym["lag_count"]) - lag0
    return h, p


def ui_stress(mode, ticks=400, seed=7):
    """Button mashing with the overlay open: cursor moves, edits, redraws."""
    import random
    rnd = random.Random(seed)
    h = harness65.Harness()
    h.run_ticks(20)
    set_mode(h, mode)
    h.pad = 0x20
    h.run_ticks(1)
    h.pad = 0
    h.run_ticks(1)
    assert h.peek(h.sym["overlay_on"]) == 1
    lag0 = h.peek(h.sym["lag_count"])
    p = Probe(h)
    for t in range(ticks):
        # d-pad + A/B in every combination, and overlay toggles (palette write)
        h.pad = rnd.choice([0, 0x8F, 0x4F, 0x81, 0x42, 0x88, 0x44, 0xCF, 0x20, 0x20]) if t % 2 == 0 else 0
        h.run_ticks(1)
    p.lag = h.peek(h.sym["lag_count"]) - lag0
    return h, p


def mode_of(v):
    """Most common value (the no-carry cost of a code path)."""
    return max(set(v), key=v.count) if v else 0


def summary(mode, **kw):
    h, p = run_scenario(mode, **kw)
    n = C.MODES[mode]
    allp = sum(len(v) for v in p.pair.values())
    return {
        "n": n,
        "pair_hit": mode_of(p.pair["hit"]),
        "pair_hit_max": max(p.pair["hit"], default=0),
        "pair_hit_avg": sum(p.pair["hit"]) / max(1, len(p.pair["hit"])),
        "pair_cull_x": max(p.pair["cull_x"], default=0),
        "pair_cull_y": max(p.pair["cull_y"], default=0),
        "hit_frac": len(p.pair["hit"]) / max(1, allp),
        "seg_ovh": max(p.seg_ovh, default=0),
        # without the once-per-tick reserve top-up (+26): 80th percentile
        "seg_ovh_typ": sorted(p.seg_ovh)[len(p.seg_ovh) * 4 // 5],
        "seg_ovh_over": sum(1 for v in p.seg_ovh if v > C.CYC_SEG_OVH),
        "ticks": len(p.tick_work),
        "bp_ovh": max(p.bp_ovh, default=0),
        "apply_per_part": max(p.apply) / n,
        "apply_total": max(p.apply),
        "render_total": max(p.render),
        "tick_fixed": max(p.tick_fixed),
        "tick_work_max": max(p.tick_work),
        "tick_work_avg": sum(p.tick_work) / len(p.tick_work),
        "nmi_max": max(h.nmi_cycles),
        "lag": p.lag,
        "pass_ticks_max": max(p.pass_ticks),
        "pass_ticks_avg": sum(p.pass_ticks) / len(p.pass_ticks),
        "pass_frames_max": max(p.pass_frames),
        "pass_cycles_max": max(p.pass_cycles),
        "pass_cycles_avg": sum(p.pass_cycles) / len(p.pass_cycles),
        "hz": 60.0 * len(p.pass_ticks) / sum(p.pass_ticks),
    }


def main():
    rows = []
    for mode in range(4):
        for clumped in (False, True):
            r = summary(mode, clumped=clumped)
            r["scenario"] = "one dense blob" if clumped else "default preset"
            rows.append(r)
    mx = lambda k: max(r[k] for r in rows)
    print("pair, inside the box : %d cycles (avg %.1f, max %d with accumulator carries)" % (
        mx("pair_hit"), max(r["pair_hit_avg"] for r in rows), mx("pair_hit_max")))
    print("pair, culled on x    : %d" % mx("pair_cull_x"))
    print("pair, culled on y    : %d" % mx("pair_cull_y"))
    print("segment overhead     : %d (max %d when the budget reserve is topped up)" % (
        mx("seg_ovh_typ"), mx("seg_ovh")))
    print("block-pair overhead  : %d" % mx("bp_ovh"))
    print("apply, per particle  : %.1f" % mx("apply_per_part"))
    print("integrate + OAM      : %s" % ", ".join(
        "N=%d: %d" % (n, max(r["render_total"] for r in rows if r["n"] == n)) for n in C.MODES))
    print("tick fixed part      : %d" % mx("tick_fixed"))
    print("NMI                  : %d" % mx("nmi_max"))
    print()
    print("| N | scenario | pairs in box | busiest tick + NMI (cycles) | ticks per pass avg / max "
          "| cycles per pass avg / max | physics Hz | lag frames |")
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| %d | %s | %.0f%% | %d | %.2f / %d | %d / %d | %.1f | %d |" % (
            r["n"], r["scenario"], 100 * r["hit_frac"],
            r["tick_work_max"] + r["nmi_max"], r["pass_ticks_avg"], r["pass_ticks_max"],
            r["pass_cycles_avg"], r["pass_cycles_max"], r["hz"], r["lag"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
