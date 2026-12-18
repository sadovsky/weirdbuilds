# Particle Life NES

Particle Life for a stock NES (NROM, 32 KB PRG + 8 KB CHR, NTSC). Four species
of particles push and pull each other through a 4×4 attraction table that you
edit live with the controller. The spec is [CLAUDE.md](CLAUDE.md); this file
says what was built, how it was measured and what was not verified.

![screenshot: 64 particles with the table editor open](docs/screenshot-overlay.png)

*Frame rendered by the cynes emulator from `particle-life.nes` (64 particles, editor open).*

## Build and test

```
pip install -r requirements.txt      # numpy matplotlib pillow pytest py65 cynes
make                                 # needs ca65/ld65 (cc65) -> particle-life.nes
make test                            # 41 tests, about 80 s
make preview                         # docs/preview.png from the reference simulation
python3 tools/measure.py             # the cycle tables below, re-measured
python3 tools/nesrun.py --shot out.png --frames 600 --mode 3 --overlay
```

The built ROM `particle-life.nes` is committed. All CHR is original (drawn by
`tools/gen_chr.py`).

## Controls

| Button | Overlay hidden | Overlay shown |
|---|---|---|
| Select | show the table | hide the table |
| D-pad | Up / Down: 16 → 32 → 48 → 64 particles (respawns) | move the cursor |
| A / B | | raise / lower the cell (−3 … +3) |
| Start | randomize the table | randomize the table |
| Start + Select | respawn the particles | respawn the particles |
| B + Select (hold B, tap Select) | next preset: chasers, cells, snakes, uniform | same |

Row = the species that feels, column = the species being felt. The HUD shows the
particle count and the **measured** physics rate (force passes completed in the
last 60 frames).

## How a frame is spent

One main-loop iteration is one *tick*, locked to one video frame. Positions move
every tick (60 Hz motion); the force pass over all pairs is sliced across ticks.

```
 one NTSC frame = 29,780 CPU cycles                      (numbers: N = 32, measured)
 ├────┬──┬──────────┬─────────────────────────────────────────────────────┬──────┤
 │NMI │UI│integrate │        force pass slice                             │ idle │
 │704 │≤ │ + OAM    │   pairs (i,j) until the budget runs out             │ wait │
 │    │555│ 3,002   │   ≤ 310 units × 81 cycles ≈ 25,100                  │  for │
 │    │  │          │                                                     │ NMI  │
 ├────┴──┴──────────┴─────────────────────────────────────────────────────┴──────┤
  ▲ vblank: OAM DMA (514), palette, ≤16 queued tiles      busiest tick + NMI seen:
                                                          26,462 (default) / 28,603 (blob)
```

A force pass ("physics step") visits every pair once, then applies forces:

```
 N = 16   tick 1 │████ all 120 pairs ████│apply│                    → 60 Hz physics
 N = 32   tick 1 │██████ pairs ██████████│      tick 2 │███ pairs ███│apply│   → 30 Hz
 N = 64   tick 1 │█ pairs █│ 2 │█ pairs █│ ...  7 │█ pairs █│apply│  → 8.6 Hz
                  positions are integrated and sprites redrawn in EVERY tick
```

The slice must stop before vblank, and the result must not depend on the clock
(otherwise no reference simulation could match it). So the loop spends an
abstract **budget** instead of watching time:

```
 segment = one particle i against one species block (n pairs)
 ┌──────────────────────────────────────────────────────────────────────────┐
 │ budget ≥ need[n] ?  ── no ──► stop here, resume at this segment next tick│
 │        │ yes            need[n] = cost if all n pairs interact           │
 │        ▼                                                                 │
 │ budget −= base[n]       overhead + n pairs culled   (164 + 31·n cycles)  │
 │ for each pair: inside the 128×128 px box?                                │
 │        no  → next       16 cycles (culled on y) or 31 (culled on x)      │
 │        yes → budget −= 1, 4 table lookups, 4 adds   107 cycles           │
 └──────────────────────────────────────────────────────────────────────────┘
 1 unit = 81 cycles = (pair that interacts) − (pair that is culled)
```

Because the budget is charged for the worst case before work starts, the main
loop **never overruns a frame**, even with all particles in one clump. A dense
state makes passes take more ticks (lower physics Hz), never a dropped frame.

## Measured cycle costs

Measured on the real ROM code with the py65 harness (`tools/measure.py`,
asserted by `tests/test_cycles.py`). The brief's estimates are in the last column.

| Piece of code | Cycles | Brief's estimate |
|---|---|---|
| Pair inside the box (4 lookups, 4 accumulator adds) | **107** (avg 108.9 in a dense blob, 118–157 on the rare hi-byte carries) | 100–180 |
| Pair culled on \|dy\| | **16** | 30–40 |
| Pair culled on \|dx\| | **31** | 30–40 |
| Segment overhead (one i vs one species block) | 149–164 | |
| Block-pair setup (10 per pass) | 119 | |
| Apply forces + friction, per particle | 159.5 | |
| Integrate + write OAM, per particle per tick | 92 (3,002 at N=32, 5,914 at N=64) | |
| Pad + UI + HUD, idle tick | 330 (555 when the HUD digits update) | |
| NMI with OAM DMA | 704 (932 with a full VRAM queue + palette) | 1,500–2,500 |

Whole passes, 300 ticks each. "One dense blob" forces every pair inside the box
(all species attract, particles pushed back into a 40 px square every 8 ticks):
it is the worst case, not a typical state.

| N | Scenario | Pairs in box | Busiest tick + NMI | Ticks per pass (avg / max) | Cycles per pass (avg / max) | Physics Hz | Lag frames |
|---|---|---|---|---|---|---|---|
| 16 | default preset | 27% | 17,713 | 1.00 / 1 | 29,780 / 30,015 | 60.0 | 0 |
| 16 | one dense blob | 100% | 25,212 | 1.00 / 1 | 29,780 / 30,027 | 60.0 | 0 |
| 32 | default preset | 26% | 26,462 | 2.00 / 2 | 59,561 / 59,793 | 30.0 | 0 |
| 32 | one dense blob | 100% | 28,603 | 3.00 / 3 | 89,403 / 90,557 | 20.0 | 0 |
| 48 | default preset | 25% | 27,084 | 3.99 / 4 | 118,579 / 119,302 | 15.1 | 0 |
| 48 | one dense blob | 100% | 28,297 | 7.00 / 7 | 208,464 / 208,646 | 8.6 | 0 |
| 64 | default preset | 26% | 27,213 | 7.00 / 7 | 208,337 / 208,607 | 8.6 | 0 |
| 64 | one dense blob | 100% | 28,873 | 12.48 / 13 | 371,686 / 383,018 | 4.8 | 0 |

"Cycles per pass" is wall time between two pass ends, so it includes the idle
wait and comes in multiples of a frame. Over 3,600 ticks in the reference
simulation, N=32 runs at 31.0 Hz (chasers), 33.8 (cells), 25.6 (snakes) and
28.9 (uniform): **30 Hz at 32 particles holds for sparse tables, not for ones
that clump** (snakes puts 54% of pairs inside the box).

## What differs from the brief, and why

| Brief | Built | Reason |
|---|---|---|
| Force tables 8×8 buckets of (\|dx\|,\|dy\|), negate by sign: ~0.9 KB | 16×16 signed buckets, plus a pre-negated copy: 7 KB (28 pages) | no abs/negate in the pair loop, about 30 cycles saved per interacting pair; PRG has the room |
| 16 pointers (lo/hi) at `$0500` | 2×16 page numbers (`fhi`, `fhj`) at `$0510/$0520`; tables are page-aligned | editing a cell still just changes two bytes |
| Friction `v -= v>>3`, forces added to v | `v += (acc − v + 4) >> 3` once per pass | same friction, one shift instead of two, rounds to nearest (the plain form leaves a constant drift) |
| Pair loop in ROM | pair loop copied to zero-page RAM, operands patched | x_i, y_i, loop end and table pages become immediates: 107 instead of 115 cycles per interacting pair |
| "Rotate the starting OAM slot every frame" | alternate forward/backward OAM order, move the base every 4 frames | with ≤16 on a line each particle is drawn every other frame; plain rotation cannot guarantee that when the line's particles are not contiguous in OAM |
| Pad read in NMI | pad read in the main loop | the NMI only copies output; all state changes happen in tick order |
| Optional spatial grid (M6) | not built | the box cull already costs 16–31 cycles; the time goes to interacting pairs |

RAM map: `$0200` OAM shadow · `$0300` xs_hi/xs_lo/ys_hi/ys_lo · `$0400`
vx_hi/vx_lo/vy_hi/vy_lo · `$0500` table levels, table pages, palette buffer,
species attributes, scheduler tables, test hooks · `$0600` force accumulators ·
`$0700` VRAM queue · zero page `$00–$3D` variables, `$3E–$B8` the pair loop.

## Emulators used, and what was not verified

| Tool | What it checked here |
|---|---|
| **py65** harness (`tools/harness65.py`): 6502 CPU with exact cycle counts, PPU/APU/pad registers stubbed, NMI every 29,780.5 cycles | every cycle number above; RAM vs `refsim.py` after every tick |
| **cynes** (`pip install cynes`): headless cycle-accurate NES emulator with a real PPU | boot, sprites at the RAM positions, the 8-sprites-per-scanline drop and the flicker, HUD and overlay tiles, palette hide/show, 600-frame runs with zero lag frames, RAM vs `refsim.py` |
| **Mesen 2** | **not used.** Mesen 2.1.1 for Linux was downloaded and started under xvfb, but `--testrunner` aborted with `std::bad_cast` in this container after four attempts. `tests/mesen/refmatch.lua` is written for it and has never been run. |
| **Real hardware** | **not tested.** No console or flash cart here. |

Things that follow from that:

- Cycle counts come from py65, not from Mesen's profiler. py65 and cynes agree
  on which tick every pass ends in (`pass_count` is compared), which they
  could not do if the CPU timing model were off by much, but that is indirect.
- Sprite overflow was checked in cynes' frame buffer, not in Mesen's event viewer.
- The ROM clears all RAM and waits two vblanks at reset, and does nothing
  mapper- or timing-exotic, but "boots on a flash cart" is unproven.
- PAL is not supported (the budget tables assume 29,780 cycles per frame).

## Status per milestone

| # | Milestone | Status |
|---|---|---|
| 1 | Dots, velocity, friction, OAM rotation | Done in emulators (cynes). Mesen and flash cart: not done. |
| 2 | All pairs, one table, 16 particles, cycles per pair measured | Done; numbers above and in CLAUDE.md. Measured with py65, not Mesen. |
| 3 | Four species, block-split loop, 32 particles, ≥ 30 Hz | Done. 30.0 Hz measured for the default preset; 20 Hz in the worst case; 25.6 Hz for the clumping "snakes" preset. |
| 4 | `refsim.py` matches the ROM | Done. Bit-exact on `$0300–$04FF` after every tick in py65 (4 modes, 4 presets, dense blob, 900 ticks of random button mashing) and at checkpoints up to tick 600 in cynes. |
| 5 | Editor: overlay, editing, randomize, presets | Done; tiles, cursor, colours and table bytes checked in cynes. |
| 6 | 48/64 particles, time-sliced, honest frame rate on screen | Done: 15 Hz at 48, 8.6 Hz at 64 (default preset), shown in the HUD. The optional spatial grid was not built. The rate is on the always-visible HUD; there is no separate title screen. |

Known limits: with more than 16 particles on one scanline a particle can stay
undrawn for up to 9 frames (24 on a line) or 24 frames (40–64 on a line);
Start+Select toggles the overlay or randomizes first, depending on which button
lands first; B+Select with the overlay open lowers the cell under the cursor
when B goes down.

## Files

```
src/main.s      reset, init, main loop (one tick per frame), LFSR
src/nmi.s       OAM DMA, palette, VRAM queue
src/physics.s   pair loop (zero-page RAM), scheduler, force apply
src/render.s    integrate positions, OAM fill with rotation
src/ui.s        pad, overlay editor, presets, HUD
src/tables.s    includes the generated tables
tools/plconfig.py     every shared constant (force law, measured cycle costs, presets)
tools/gen_tables.py   force tables, scheduler tables, nametable -> src/gen/
tools/gen_chr.py      CHR ROM
tools/refsim.py       bit-exact reference simulation + matplotlib preview
tools/harness65.py    py65 cycle-counting harness
tools/nesrun.py       cynes runner, screenshots
tools/measure.py      cycle measurements
tests/                pytest: tables, refsim match, cycle budget, rendering
tests/mesen/          Lua script for Mesen 2 (never run)
```

![reference simulation preview](docs/preview.png)

*`refsim.py` after 900 ticks: four presets at 32 and 64 particles, with trails.*
