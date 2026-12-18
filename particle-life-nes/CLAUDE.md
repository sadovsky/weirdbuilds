# Particle Life NES

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` and work milestone by milestone. **Measure cycles before adding particles.**

## Goal

Particle Life on a stock NES. Particles of four species push and pull each other through a 4×4 attraction table (species A likes B, B flees A, and so on). Asymmetric rules produce chasers, cells, worms and orbiting clusters. The player edits the table live with the controller and watches new creatures form. It runs on real hardware from a flash cart, NTSC first.

## Feasibility: what the pitch gets right and what has to change

The pitch: 64 sprites, four species, all pairs interacting through a fixed-point table, every frame. Two hard limits hit it.

### 1. CPU: 64 particles at 60 Hz all-pairs won't fit

| | Number |
|---|---|
| NTSC CPU | 1.789773 MHz → ~29,780 cycles per frame |
| NMI work (OAM DMA 513–514 cycles, VRAM updates, pad read) | ~1,500–2,500 |
| Left for physics | ~27,000 |
| Pairs at 64 particles (n·(n−1)/2) | 2,016 |
| Pairs at 32 particles | 496 |
| Cost per pair, culled early (out of radius) | ~30–40 cycles (estimate) |
| Cost per pair, interacting, no multiply | ~100–180 cycles (estimate) |

64 particles ≈ 2,016 × ~100 ≈ 200k cycles ≈ **7 frames per physics step (~8 Hz)**. 32 particles ≈ 50k ≈ **2 frames (~30 Hz)**. Clustering, the whole point of Particle Life, pushes the cost up because more pairs land inside the radius.

**Fix:** split physics from rendering. Integrate position from velocity every frame (cheap, keeps motion at 60 Hz), and recompute forces on a rotating slice of pairs per frame (time-slicing). Ship with **32 particles (8 per species) as default** and a 48/64 mode that runs physics slower. Let measured cycle counts, not these estimates, set the final numbers.

### 2. PPU: 8 sprites per scanline, and creatures are clusters

The NES draws at most 8 sprites per scanline; the rest vanish. Clusters guarantee >8 particles on some lines.

**Fix:** OAM cycling. Rotate the starting OAM slot every frame so dropped sprites change each frame. Overflow becomes flicker instead of invisible particles, which is the honest NES look. Use 8×8 sprites drawing a 2×2 pixel dot per particle. Small dots read best, though any sprite size counts the same toward the limit. Background-pixel rendering through CHR-RAM is a stretch: vblank bandwidth is too small to redraw 64 dots every frame.

### 3. No multiply, 2 KB of RAM

The 6502 has no MUL, and the force `coeff × profile(d) × (dx,dy)/d` needs two multiplies and a square root. **Fix: put all of it in ROM tables.**

- Quantize each attraction value to 7 levels: −1, −⅔, −⅓, 0, ⅓, ⅔, 1 (display as −3…+3).
- For each level, precompute a **force-vector table** indexed by bucketed `(|dx|>>3, |dy|>>3)` within radius 64 px: 8×8 buckets × (fx, fy) signed bytes = 128 B. Seven levels ≈ 900 B of PRG ROM. A Python tool generates them.
- The live attraction table is just **16 pointers** in RAM (one per species pair) to the right level table. Editing a cell changes a pointer. No rebuild.
- Signs: look up with |dx|, |dy|, then negate fx/fy by the sign of dx/dy.
- The short-range repulsion that stops particles merging is baked into every table (same for all species pairs).

## Data layout (struct of arrays, indexed by X/Y)

```
RAM  $0300  xs_hi[64]  xs_lo[64]  ys_hi[64]  ys_lo[64]    8.8 fixed position
     $0400  vx_hi[64]  vx_lo[64]  vy_hi[64]  vy_lo[64]    8.8 fixed velocity
     $0500  force_ptr[16] (lo/hi)   oam_rotate   ui_state …
     $0200  OAM shadow (256 B, DMA'd via $4014)
```

- **Species is implicit in the index:** particles 0–7 are species 0, 8–15 species 1, etc. No species array, and the pair loop can be split by species block so the force pointer is loaded once per block pair, not per pair.
- **Free torus:** with 8-bit positions, `dx = x_j − x_i` wraps at 256 for free, so the world is a 256×256 torus. The screen shows 240 rows; the 16 hidden rows are part of the world (sprites at Y ≥ 239 aren't drawn).
- Distance cull before any lookup: if `|dx| ≥ 64` or `|dy| ≥ 64`, skip.
- Each pair is visited once: compute dx, dy once, add force[a][b] to particle i and force[b][a] to particle j (asymmetric rules, symmetric loop).
- Friction: `v −= v >> 3` each step, shifts only.

## Controller UI

- **Select** toggles an overlay: a 4×4 grid of colored cells (background tiles) showing the table, species colors on the row and column headers.
- **D-pad** moves the cursor, **A/B** raise or lower the value, **Start** randomizes the table, **Start+Select** respawns particles.
- Changed cells are written to VRAM during vblank only, one or two tiles per frame.
- Presets in ROM (chasers, cells, snakes) on B+Select.

## Suggested stack and layout

- **cc65 suite** (`ca65`, `ld65`) for 6502 assembly. **NROM** mapper (32 KB PRG, 8 KB CHR) is enough.
- **Python** (`numpy`) for table generation and a **bit-exact reference simulation** that uses the same fixed-point math and tables, so the ROM can be checked against it.
- **Mesen 2** for development: cycle-accurate, has a profiler, an event viewer showing sprite overflow, and Lua scripting for automated tests. Check its docs for the headless test-runner mode before building CI around it.

```
particle-life-nes/
  CLAUDE.md
  src/
    main.s        # reset, init, main loop (physics)
    nmi.s         # OAM DMA, VRAM queue, pad read
    physics.s     # pair loop, integrate, friction
    render.s      # OAM fill with rotation
    ui.s          # table overlay and editing
    tables.s      # generated: force tables, presets
  chr/            # dots, UI font, cell tiles
  tools/
    gen_tables.py # force-vector tables per level
    refsim.py     # bit-exact reference + matplotlib preview
  tests/
    mesen/*.lua   # scripted runs: RAM dumps, frame timing
  nes.cfg         # ld65 memory map
  Makefile
```

## Milestones

1. **Dots.** 16 particles drifting with velocity and friction, OAM rotation working. Done when it boots in Mesen and on a flash cart.
2. **Physics, one rule.** All pairs, one shared force table, 16 particles. Measure cycles per pair in Mesen; write the numbers into this file.
3. **Four species.** 16 pointers, block-split pair loop, 32 particles. Target ≥ 30 Hz physics.
4. **Reference match.** `refsim.py` and the ROM agree on positions after N steps from the same seed (dump RAM via Lua).
5. **Editor.** Overlay, editing, randomize, presets.
6. **More particles.** 48/64 mode with time-sliced forces and optionally a coarse spatial grid (8×8 cells of 32 px: only helps when particles are spread out). Report the frame rate honestly on the title screen.

## Testing

- Mesen Lua: run 600 frames, assert the main loop never overruns into NMI (frame counter vs physics counter), dump particle RAM, compare to `refsim.py`.
- Cycle budget test: script measures the physics step's cycles at 16/32/64 and fails if 32 exceeds 2 frames.
- Sprite overflow check in Mesen's event viewer: confirm every particle is drawn at least every other frame in a dense cluster.
- Real hardware: Everdrive N8 or PowerPak, NTSC console. PAL (~33,250 cycles/frame, 50 Hz) is a stretch.

## Measured numbers (this build)

Measured on the ROM's own code with the py65 harness (`python3 tools/measure.py`;
`tests/test_cycles.py` fails if they drift). Not measured in Mesen: its
`--testrunner` would not run in the build container. See README.md for the
full tables and the frame diagram.

| | Estimate above | Measured |
|---|---|---|
| Pair, culled on \|dy\| | ~30–40 | **16** |
| Pair, culled on \|dx\| | ~30–40 | **31** |
| Pair, interacting | ~100–180 | **107** (avg 108.9 with accumulator carries, max 157) |
| NMI (OAM DMA, palette, VRAM queue) | ~1,500–2,500 | **704** idle, 932 worst seen |
| Integrate + OAM per particle per tick | | 92 |
| Apply forces + friction per particle per pass | | 159.5 |
| Segment overhead / block-pair setup | | 149–164 / 119 |

| Particles | Physics step, default preset | Worst case (every pair interacting) |
|---|---|---|
| 16 | 1 frame, 60 Hz | 1 frame, 60 Hz |
| 32 | **2 frames, 30.0 Hz** (59,561 cycles wall time) | 3 frames, 20 Hz |
| 48 | 4 frames, 15.1 Hz | 7 frames, 8.6 Hz |
| 64 | 7 frames, 8.6 Hz | 13 frames, 4.8 Hz |

The busiest tick plus its NMI is 28,873 cycles of 29,780 (64 particles, dense
blob); no scenario produced a lag frame. Changes these numbers forced on the
design: signed 16×16 force tables instead of 8×8 with negation, the pair loop
in zero-page RAM with patched operands, and a budget-based scheduler so the
time-slicing is deterministic (needed for milestone 4).

## Safety notes

Nothing risky. Don't ship any Nintendo copyrighted code or assets; this is homebrew with our own CHR.

## Stretch ideas

- **MMC5** for its hardware 8×8 multiplier ($5205/$5206): exact forces instead of bucketed ones, plus finer radius steps.
- Sonify the swarm on the 2A03: each species a channel, pitch from its centroid, volume from its spread.
- Background trails: decay a CHR-RAM layer to show paths (cost budgeted per frame).
- Six species with a 6×6 table. The NES has only 4 sprite palettes, so pairs of species share a palette and differ by dot shape.
- Save favorite tables to battery RAM (switch to a mapper with PRG-RAM).
