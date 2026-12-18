# Tierra Boy

Tom Ray's **Tierra** on a Game Boy: a 4,096-cell "soup" of self-copying
programs that compete for memory and CPU time and mutate when copies go
wrong. The soup is drawn live, one 2x2-pixel dot per instruction.

A Python reference (`tools/tierra_ref.py`) defines the rules; the ROM is
checked against it **byte for byte** (soup, creature table, reaper queue,
PRNG state) by the test-suite.

| Ancestors fill the soup (CGB) | Parasites take over (CGB) | Same moment on DMG | Inspector |
|---|---|---|---|
| ![ancestors](docs/ancestors_cgb.png) | ![parasites](docs/parasites_cgb.png) | ![dmg](docs/parasites_dmg.png) | ![inspector](docs/inspector_cgb.png) |

Green = ancestor-like (72-88 instructions), red = parasite-like (under 60),
yellow = other sizes, dark = free memory. White dots are instruction
pointers of the creatures next in line for the CPU. Screenshots are PyBoy
screen dumps made by `tools/screenshots.py`.

![evolution](docs/evolution.png)

*Reference run, seed `$ACE1`, "Ray" mutation rate. At 2,820,000
instructions a 45-instruction creature is spreading; tested in isolation it
cannot copy itself, next to an ancestor it can (it calls the host's copy
loop), i.e. a parasite. Hosts and parasites then oscillate until the
parasites die out around 5.4 M instructions.*

## Build, test, run

```
make            # needs RGBDS (0.9.1 used) and python3  -> build/tierra.gbc
make test       # needs pyboy, numpy, matplotlib, pytest (about 100 s)
make screenshots
python3 tools/tierra_ref.py --seed 0xACE1 --rate 2 --steps 3000000
python3 tools/plot_evolution.py          # -> docs/evolution.png
python3 tools/analyze.py soup.sav --png soup.png   # read a cartridge save
```

The ROM is not committed: `rgbfix` writes the logo and checksums at build
time, and the repository contains no Nintendo data.

## Controls

| Button | Action |
|---|---|
| **Start** (title) | new soup, PRNG seeded from DIV and the frame counter |
| **A** (title) | continue the saved soup, if there is one |
| **A** | pause (this also saves). While paused: inspect the creature under the cursor, or resume if the cursor is on free memory |
| **B** | single step while paused; in the inspector: back to the soup |
| **D-pad** | move the cursor; in the inspector Up/Down scroll the listing |
| **Start** | inject a fresh ancestor |
| **Select** | mutation rate: off / low / Ray / high |
| **Start+Select** | turbo (soup redrawn every 16th frame) |

In the inspector `>` marks the instruction pointer and `*` a cell written
by a mutation; A resumes the run.

## Architecture

```
                         one Tierra instruction per byte
   soup byte:   [ M | c1 c0 | o4 o3 o2 o1 o0 ]
                  |    |       '-- opcode (Ray's 32 instructions)
                  |    '---------- size class of the owner: 0 free, 1 ancestor-like,
                  |                2 parasite-like, 3 other  (= the pixel colour,
                  |                and the allocator's "in use" bit)
                  '--------------- written by a mutation

 $0000 +-----------------------------+  ROM (32 KB, MBC5)
       | header, Config block ($150) |  Config = test hooks (seed, rate, limit)
       | VM  slicer  reaper  mem     |
       | renderer  UI  save  font    |
 $8000 +-----------------------------+  VRAM
       | $8000 font + sprite tiles   |
       | $8800 256 soup tiles (4 KB) | <--+ DMG: 5 dirty tiles copied per VBlank
       | $9800 BG map  $9C00 window  |    | CGB: HBlank DMA, 2 KB per frame
 $A000 +-----------------------------+    |
       | cart RAM bank 0             |    |
       |  $A000 tile shadow (4 KB) --+----+
       |  $B000 jump cache           |
       | cart RAM bank 1 (battery)   |  save: "TBS1", soup, table, queue,
       |  $A000 save + genebank      |        VM block, genebank
 $C000 +-----------------------------+  WRAM (fits a DMG: no banking)
       | $C000 soup, 4,096 cells     |  --compose 4x4 cells -> 1 tile--> shadow
       | $D000 VM block (26 bytes),  |
       |       UI variables          |
       | $D100 creature table 96x32  |
       | $DD00 reaper queue (ring)   |
       | $DE00 dirty-tile flags      |
       | $DF00 stack                 |
 $FF80 +-----------------------------+  HRAM
       | registers of the running    |  copied in/out of the table once per
       | creature (28 bytes)         |  time slice
       +-----------------------------+

  main loop (never blocks on the screen)          interrupts
  +------------------------------------+          +---------------------------+
  | frame flag? -> joypad, compose     |          | VBlank: tile copy / start |
  |               dirty tiles, stats   |          |   HDMA, stats row, sprites|
  | slicer: next creature, 24 instr.   |          | LY=127: switch tile area  |
  | VM: fetch -> jump table -> op      |          |   so the 2 stats rows use |
  | reaper: on mal, keep 20% free      |          |   the font                |
  +------------------------------------+          +---------------------------+
```

Creature record (32 bytes): flags, queue position, start, length, copied
count, daughter start/length, errors, IP, AX BX CX DX, stack pointer,
generation, 4-entry stack, idle counter.

## Rules, and where they differ from Ray's Tierra

Reimplemented from Ray's published descriptions (*An Approach to the
Synthesis of Life*, 1991); no code was taken from the Tierra sources.

- The 32 instructions, numbered in Ray's order. The 80-instruction
  ancestor (`src/ancestor.tierra`) was written out from the published
  listing **from memory**; I could not diff it against the original file
  here. It has the published structure (same templates, 80 instructions,
  first `divide` after 827 instructions), but treat it as "equivalent to
  0080aaa" rather than certified identical.
- Soup 4,096 cells instead of 60,000; at most 96 creatures; sizes 12-255.
- Template search bounded to 256 candidates each way, templates up to 8
  nops; the nearer match wins, forward on a tie. `jmp`/`call` with no
  template jump to AX (my reading of the description).
- Stack: 4 entries, circular (Ray: 10). Exactly what the ancestor needs.
- Slicer: fixed slices of 24 instructions, round robin in slot order.
- Reaper: at `mal`, kills from the top of the queue until the block fits
  and 20% of the soup is free. Errors move a creature one place up.
  A creature given 128 slices without a `divide` is reaped (Tierra's
  "lazy tolerance"), and `divide` needs 3/4 of the daughter written
  (Tierra's move threshold). Both were added after the reference showed
  the small soup dying or filling with junk without them.
- Mutations use countdown timers reloaded from the PRNG (xorshift16):
  cosmic-ray bit flips, copy errors in `mov_iab`, flawed inc/dec. The bit
  to flip comes from an 8-entry table, so bits 0, 2 and 4 are twice as
  likely as bits 1 and 3.
- If every creature dies the soup stays empty until Start injects one.

Two ROM-side accelerations are invisible to the rules (and are covered by
the bit-exact tests): the allocator's first-fit scan skips ahead, and
`jmp` targets / failed searches are cached and dropped when an opcode in
reach changes.

## Measured speed (PyBoy 2.9.0)

Tierra instructions per second, 600 frames, counted from the ROM's own
instruction counter:

| Soup | DMG | DMG turbo | CGB (double speed) | CGB turbo |
|---|---|---|---|---|
| full of ancestors, mutations off | 6,871 | 7,808 | 13,107 | 14,990 |
| seed `$ACE1` at 3.2 M instr. (28 parasites, 4 hosts) | 1,870 | 2,288 | 3,693 | 5,705 |

The brief estimated 10-15 k/s on DMG; the ROM reaches about half of that
with ancestors and far less when parasites dominate, because starving
parasites loop through `mal` and full-length failed template searches.
The first parasite of the default seed needs 2.82 M instructions: about
5 minutes of console time on CGB (about 18,700 frames in the test), longer on
DMG. The worst single instruction (8-nop template, both searches to the
limit through near-misses) finishes within one frame on DMG and CGB
(`tests/test_timing.py`).

## Status by milestone

| # | Milestone | Status |
|---|---|---|
| 1 | Reference | Done. Ancestor fills the soup (20 creatures at the 80% cap); a verified parasite (length 45) appears at 2,820,000 instructions with seed `$ACE1`, rate "Ray". Only this seed was followed through to a verified parasite: a quick scan of 11 other seeds stopped at the first small genotype with three copies, which each time was non-replicating junk, and was not continued. |
| 2 | Framebuffer | Done. Static noise soup and live soups: VRAM tile data equals the expected tiles on the DMG queue path and the CGB HDMA path. |
| 3 | One replication | Done, bit-exact at the first `divide` (instruction 827). |
| 4 | Ecosystem | Done, bit-exact at 10,000 and 200,000 instructions. |
| 5 | Evolution | Done. Bit-exact with mutations (4 seed/rate combinations x 400,000 instructions). The same 45-instruction parasite is present in the ROM's soup at 2,900,000 instructions (CGB run, bit-exact with the reference). |
| 6 | Player tools | Done and tested through emulated button presses: pause, step, cursor, inspector, inject, rate, turbo. |
| 7 | Save | Done. Pausing saves soup, table, queue, VM block and genebank to battery RAM; `analyze.py` reads it, its recomputed genebank equals the ROM's, and both the ROM ("continue") and the reference resume from it identically. |

Not done / limits, plainly:

- **Only PyBoy was used.** No SameBoy, no other emulator, no real
  hardware. Mid-frame tricks (the LCDC switch at line 127, VBlank copy
  budget, HBlank DMA, double-speed switch) are only as verified as
  PyBoy's emulation of them.
- The panel has no histogram; it shows counts per size class,
  instructions/s, mutation rate and the highest generation (saturating at
  255). A size histogram is available from `analyze.py`.
- CGB colours are per pixel from one 4-colour palette rather than a
  per-tile tint (a single palette already gives each class its own colour).
- On DMG the 256 background tiles are all soup, so the strip right of the
  soup is a blank panel made of sprites; the legend there is CGB only.
- IP markers show 5 creatures (the next in line), not "the busiest".
- Hosts that resist parasites were not looked for.
- Saving takes a few frames on DMG, during which button presses are missed.
- Stretch ideas (banked soup, link cable, sound, phylogeny) not attempted.

## Tests

`make test` runs 123 tests: the reference alone; each of the 32
instructions on 10 randomised states per console type plus hand-built
edge cases (write protection, reaping, stack wrap, search limits and
wrap-around), ROM vs reference; whole runs compared byte for byte;
renderer; timing; controller and save round trip.

## Save format (cartridge RAM bank 1, file offset `$2000`)

`"TBS1"`, soup (4096), creature table (3072), reaper queue (256), VM block
(26), then the genebank: a count byte and that many `(length, hash lo,
hash hi, count)` entries, hash = `rol16(h) ^ opcode` over the genome.

MIT licensed (see the repository root).
