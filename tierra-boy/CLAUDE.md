# Tierra Boy

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` and work milestone by milestone. **Build the Python reference first; the ROM is checked against it.**

## Goal

Tom Ray's Tierra running on a Game Boy. Self-copying programs live in a "soup" of memory, compete for space and CPU time, and mutate when copies go wrong. The soup is drawn live on screen, one dot per instruction, so you can watch the ancestor fill memory, then parasites (short programs that borrow a host's copy loop) appear, then hosts that resist them. The controller lets you pause, inspect a creature, inject an ancestor and change the mutation rate.

## Feasibility: what works and what has to change

| Question | Answer | Design consequence |
|---|---|---|
| Does a soup fit in WRAM? | DMG: 8 KB WRAM (C000–DFFF). CGB: 32 KB (banks 1–7 at D000). | A **4 KB soup** (4,096 one-byte instructions) fits on both. Ray's ancestor is 80 instructions, so up to ~50 ancestors or ~90 parasites. Small, but enough for the classic host/parasite story. |
| Room for the creature table? | Per creature: start, length, IP, 4 registers, small stack, daughter block, error count. ~24–28 bytes if the stack is cut to 4 entries. | Cap at **96 creatures** (~2.5 KB). On DMG, 4 KB soup + 2.5 KB table + vars is tight but fits. CGB has room for a genebank (genome counts by size and hash). |
| CPU budget for the interpreter? | DMG: 1,048,576 M-cycles/s, ~17,556 per frame. Estimate ~60–100 M-cycles per Tierra instruction (fetch, mask, jump table, execute), more for template searches. | **~10k–15k Tierra instructions/s on DMG**, about twice that on CGB double-speed. The ancestor needs roughly 800–900 instruction executions per copy, so on the order of 10–20 copies a second across the whole soup. Parasites should appear in minutes, not seconds. Ship a "turbo" mode that skips most screen updates. Measure in an emulator; these are estimates. |
| Template searches | `jmp`, `call`, `adr` look outward for a matching nop pattern. Unbounded, they can scan the whole soup. | **Bound the search distance** (e.g. ±256 cells, as Tierra bounds it) so one instruction can't eat a frame. |
| Live tile updates | VRAM is locked during pixel transfer (mode 3). On DMG you can write in VBlank (~1,140 M-cycles/frame) and HBlank. In practice ~100–200 bytes per frame. | DMG: **dirty-tile queue**, ~8–10 tiles (16 B each) per frame; the picture lags during busy bursts and catches up. **CGB: HBlank DMA (HDMA)** moves 16 bytes every scanline automatically, ~2.3 KB per frame, enough for a full soup redraw every 2 frames. CGB is the better target; keep DMG as a fallback. |
| Is DIV a randomness source? | DIV (FF04) counts up at 16,384 Hz, tied to the CPU clock. A deterministic interpreter reading it gets a deterministic, strongly correlated sequence, and emulators boot with the same value every time. | **Don't use DIV as the RNG.** Use it (plus the frame count when the player presses Start on the title screen) only to **seed** a small PRNG (xorshift16 or a 16-bit LFSR). Bonus: a fixed seed makes runs reproducible, which the tests need. |

The idea works. The adjustments: small fixed soup, bounded searches, a real PRNG seeded from DIV, CGB as the main target for smooth drawing.

## Tierra rules to implement (from Ray's published descriptions)

- **Instruction set:** Ray's original 32 instructions (5 bits): `nop0 nop1 not0 shl zero ifz sub_ab sub_ac inc_a inc_b dec_c inc_c push_ax…dx pop_ax…dx jmp jmpb call ret mov_cd mov_ab mov_iab adr adrb adrf mal divide`. Store one per byte; the top 3 bits are free for display flags (e.g. "written by a mutation").
- **CPU per creature:** registers ax, bx, cx, dx (16-bit, but addresses are 12-bit for a 4 KB soup), IP, small stack, flag.
- **Memory rules:** anyone can read or execute anywhere; a creature may write only inside its own block or the daughter block it got from `mal`. `divide` turns the daughter into a new creature.
- **Slicer:** round-robin, each creature gets a time slice (Tierra used slices proportional to size; start with fixed slices).
- **Reaper:** when the soup is ~80% full, kill from the top of the reaper queue (oldest, moved up by errors).
- **Mutations:** cosmic-ray bit flips in the soup at a low background rate, copy errors in `mov_iab`, and occasional flawed execution. Rates adjustable from the controller.
- Reimplement from Ray's papers (e.g. *An Approach to the Synthesis of Life*, 1991). If any code is ported from the original Tierra source, check its license first.
- **Ancestor:** hand-assemble Ray's 80-instruction self-replicator into the soup at boot.

## Display

- 64×64 soup, each cell a **2×2 pixel** block: a 128×128 px area = 16×16 tiles = 256 unique tiles = 4 KB of tile data. Fits in the 384-tile VRAM area, no tile reuse.
- Four shades by the owner's size class: free memory, ~80 (ancestor-like), under 60 (parasite-like), other (hosts and oddities). On CGB, color is chosen per tile, not per pixel, so tint each tile by the main size class inside it and keep the four shades for detail.
- The remaining strip (window layer) shows population by size class, generation counter, instructions/s and a tiny histogram.
- Up to 40 sprites (10 per line) can mark the IPs of the busiest creatures as moving cursors.

## Controller

- **A** pause/run, **B** single step when paused.
- **D-pad** moves a cursor over the soup; **A** on a creature shows its disassembly in the window.
- **Start** injects a fresh ancestor, **Select** cycles mutation rate (off / low / Ray default / high).
- **Start+Select** toggles turbo (screen updates throttled).

## Suggested stack and layout

- **RGBDS** for the ROM, CGB-compatible (CGB flag 0x80, runs on DMG with the fallback renderer). MBC5 with battery SRAM so a soup and genebank can be saved.
- **Python** reference Tierra (`tierra_ref.py`): same instruction set, same PRNG, same slicer and reaper order, so runs are bit-exact with the ROM for a given seed.
- **PyBoy** for automated tests (read WRAM after N frames and compare to the reference); **SameBoy** for debugging; Emulicious is also good for its profiler.

```
tierra-boy/
  CLAUDE.md
  src/
    main.asm        # init, main loop, turbo
    vm.asm          # fetch, dispatch table, 32 ops
    slicer.asm      # round-robin, time slices
    reaper.asm      # queue, kills
    mem.asm         # mal, divide, write protection
    rng.asm         # xorshift16, DIV seeding
    gfx_dmg.asm     # dirty-tile queue, VBlank copy
    gfx_cgb.asm     # HDMA path, palettes
    ui.asm          # cursor, disassembly window, stats
    ancestor.asm    # Ray's 80-instruction ancestor
  tools/
    tierra_ref.py   # bit-exact reference
    asm_tierra.py   # tiny assembler for Tierra creatures
    analyze.py      # dumps from SRAM → size histogram, genebank
  tests/
  Makefile
```

## Milestones

1. **Reference.** `tierra_ref.py` runs the ancestor alone and fills a 4 KB soup; with mutations on, parasites appear. This fixes the rules before any assembly.
2. **Framebuffer.** ROM draws a static random soup at 2×2 px, DMG dirty-tile path and CGB HDMA path.
3. **One replication.** The VM runs the ancestor until one `divide`. Done when soup bytes match the reference.
4. **Ecosystem.** Slicer, reaper, write protection, soup fills with copies, no mutations. Matches the reference for 10,000 instructions.
5. **Evolution.** PRNG and mutations; size-class colors; stats panel. Done when a parasite (size under 60) shows up in a run.
6. **Player tools.** Cursor, disassembly, injection, rate control, turbo.
7. **Save.** Soup and genebank to SRAM, and `analyze.py` reads it back on a PC.

## Testing

- PyBoy scripts: fixed seed → run N frames → read WRAM → compare soup and creature table to `tierra_ref.py`.
- Per-op unit tests: each of the 32 instructions on hand-built states, ROM vs reference.
- Timing: count instructions per frame in an emulator; fail if a frame overruns because of a template search.
- Visual: SameBoy (CGB and DMG modes) and real hardware via a flash cart.

## Safety notes

Nothing risky. No Nintendo assets; let `rgbfix` write the logo at build time.

## Stretch ideas

- A bigger soup in cartridge SRAM (MBC5 up to 128 KB, banked), with the screen as a moving window over it.
- Link cable "migration": two Game Boys exchange creatures over serial, like Ray's network Tierra.
- Sonify births and deaths on the APU, a drone that changes as the ecology does.
- Export the genebank and plot a phylogeny on a PC.

## Build status (measured, PyBoy 2.9.0 only)

Milestones 1-7 are built and covered by `make test` (123 tests pass). See
`README.md` for the memory map, the list of departures from Ray's Tierra and
the per-milestone status.

- Measured Tierra instructions/s, full soup of ancestors, mutations off:
  DMG 6,871 (turbo 7,808); CGB double speed 13,107 (turbo 14,990). In a
  parasite-dominated soup: DMG 1,870 (turbo 2,288); CGB 3,693 (turbo 5,705).
  The 10-15 k/s DMG estimate above was not reached.
- Parasites: reference and ROM (bit-exact, CGB) both hold a verified
  45-instruction parasite with seed `$ACE1`, rate "Ray"; first seen at
  2,820,000 instructions in the reference, checked in the ROM at 2,900,000.
- Not verified on SameBoy or hardware. The ancestor was written from memory
  of the published listing and not diffed against the original file.
- Spec lives in `tools/tierra_ref.py`; constants there must match
  `src/defs.inc`. Soup edits from outside the VM must clear the jump caches
  (`sJCKey`, `sNCKey`), as `tests/harness.py` does.
