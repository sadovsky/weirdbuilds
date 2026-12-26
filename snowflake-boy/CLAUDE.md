# Snowflake Boy

> Brief and design notes. The build exists: read this before changing it.

## Goal

A Game Boy ROM grows snowflakes from one rule: a cell freezes when exactly one of its six neighbours is frozen. A scanline interrupt shifts every other row of cells by half a cell, faking a hex grid.

## Feasibility: what works and what had to change

| Question | Answer | Design consequence |
|---|---|---|
| One 8 px tile per cell, as first described? | The screen is 20 x 18 tiles, so a snowflake stops at radius 9. | Three views of one 64 x 64 world: 8, 4 and 2 px cells. The first is the original idea. |
| Is a half-cell shift enough for a hex grid? | Sideways yes, but rows end up 15% too far apart. | The same interrupt also moves SCY on, showing 7 of 8 lines. |
| Interrupt every row or every line? | A row is as short as 1 line in the smallest view. | HBlank interrupt on every line, one table lookup, 42 cycles, same code for all views. |
| Room for three views in video memory? | 81 + 2 + font tiles, and a 256-tile bitmap: 384 tiles, all there are. | Near and far views share the map at $9C00. It is rewritten during the middle view, one row a frame. Digits use bitmap tiles in the corners a hexagon can't reach. |
| Updating a whole generation at once? | Two passes over the last front: count, then freeze where the count is exactly 1. | One grid, no copy. Lists of at most 186 cells (checked for every crystal). |
| Growth at the edge? | At most one cell per generation. | Stop at radius 31, so the inner loop needs no edge test. |
| Does one rule give more than one snowflake? | Only with other starting crystals. | 9 symmetric groups of cells within radius 4, one bit each: 511 crystals. |

## Conventions

- `tools/gen_tables.py` makes every table, tile and glyph. Change geometry there. `VIEWS` holds cell size and row pitch.
- Scroll table entry `LY` holds the values for line `LY + 1`. Entry 153 is for line 0 and is loaded in VBlank.
- Only the VBlank handler writes video memory while the screen is on. `wJobs` must stay page aligned and shorter than a page.
- A crystal is `hMask`; bit order is the order of `snow_ref.orbits()`, which is sorted by radius (`PlaceCrystal` relies on it).
- `hDrawn` is `$FF` until generation 0 is on screen. The tests wait on `hDrawn` and `hGen`.
- Counts lag: the cells that froze last have not been counted by their neighbours yet. `tests/expect.py` models that.

## Milestones

1. Reference model, checked against published counts. Done.
2. Grid equal to the reference at every generation. Done.
3. Hex picture in all three views, checked pixel by pixel. Done.
4. Buttons, random crystals, Color palette. Done.
5. Second and third emulator. Done.
6. A real Game Boy. Not done.

## Testing

- `make test`. Add `make mgba` and `make sameboy SAMEBOY=...` first to include those emulators.
- After changing the VBlank handler or `CELLS_PER_FRAME`, look at `hWorstLY`: it must stay at or below 152.
- To see that the tests can fail: change a neighbour step in `src/grow.asm`, or add a delay loop to the handler.

## Safety notes

Nothing risky. No Nintendo assets; `rgbfix` writes the logo at build time.

## Stretch ideas

- Freeze on other neighbour counts too (Packard's snowflakes).
- A note per generation, pitched by how many cells froze.
- Two crystals at once, growing into each other.
