# Snowflake Boy

A Game Boy ROM that grows snowflakes from one rule:

> **A cell freezes when exactly one of its six neighbours is frozen.**

The Game Boy only has a square grid of tiles. An interrupt after every
scanline moves the background, so that every other row of cells sits half a
cell to the right and the rows close up, and the squares turn into a
hexagonal grid.

| Growing | Finished, 31 generations | On a grey Game Boy |
|---|---|---|
| ![growth](docs/growth.gif) | ![finished](docs/finished.png) | ![dmg](docs/finished_dmg.png) |

![gallery](docs/gallery.png)

*Same rule, other starting crystals. The first snowflake starts from a single
cell, and each one after it from a random symmetric crystal in the middle (511
exist). All pictures are PyBoy screen dumps made by `tools/screenshots.py`.*

## Build, run, test

```
make                # needs RGBDS (0.9.1 used) and python3  -> build/snowflake.gb
make test           # needs pyboy, pytest and Pillow (about two minutes)
make screenshots    # -> docs/
python3 tools/snow_ref.py --mask 0x02A      # the reference model, as text
```

Open `build/snowflake.gb` in any Game Boy emulator. It is a plain 32 KB ROM
with no mapper; it runs in grey on the original Game Boy and in blue on a
Color. The ROM is not committed: `rgbfix` writes the logo and checksums at
build time, and the repository contains no Nintendo data.

| Button | Action |
|---|---|
| **Start** | begin; later, a new random snowflake |
| **A** | pause and go on |
| **B** | one generation at a time |
| **Select** | back to the snowflake that starts from one cell |

The number in the corner is the generation. A snowflake takes about 11
seconds, stays for 6, and makes way for the next.

## The hex grid

```
  tile map in memory          on screen

  [ ][ ][ ][ ]                [ ][ ][ ][ ]          even row: SCX
  [ ][ ][ ][ ]                  [ ][ ][ ][ ]        odd row:  SCX - half a cell
  [ ][ ][ ][ ]                [ ][ ][ ][ ]
  [ ][ ][ ][ ]                  [ ][ ][ ][ ]        and SCY skips one line in eight
```

- **Sideways:** `SCX` is half a cell smaller on odd rows, which moves them right.
- **Up:** rows of a true hexagonal grid are 0.866 of a cell apart, and square
  tiles are 1.0 apart, which stretches the snowflake. So `SCY` moves on early
  and one line in eight is never shown: 7/8 = 0.875.

The horizontal blank interrupt reads both values for the next line from a
table. It takes 42 cycles per line, about a third of the processor's time,
and there is a table for each of the three sizes the picture is shown in:

| Generations (from one cell) | Cell | Rows | How it is drawn |
|---|---|---|---|
| 0 to 9 | 8 px | 7 lines | one hexagon tile per cell |
| 10 to 19 | 4 px | 3.5 lines | 81 tiles, one for every way to colour 2 x 2 cells |
| 20 to 31 | 2 px | 1.75 lines | a 128 x 128 bitmap |

| Title | 8 px cells | 4 px cells |
|---|---|---|
| ![title](docs/title.png) | ![generation 7](docs/generation_07.png) | ![generation 17](docs/generation_17.png) |

## The rule, all at once

Which cells touch depends on the row, because odd rows are moved:

```
       even row                    odd row
   (c-1)   (c)                   (c)   (c+1)       row above
 (c-1)  c  (c+1)               (c-1)  c  (c+1)     same row
   (c-1)   (c)                   (c)   (c+1)       row below
```

Each of the 64 x 64 cells is a byte: a count of frozen neighbours and a
colour. Only neighbours of the cells that froze last can change, so a
generation is two passes over that list:

1. each cell on it adds 1 to the counts of its six neighbours;
2. each neighbour that is still water with a count of exactly 1 freezes and
   goes on the next list.

The second pass reads counts and writes colours, so the whole generation sees
the same moment without a second copy of the grid. A count of exactly 1 also
means that only one cell on the list touches it, so nothing is listed twice.

**The edge.** Growth moves one cell per generation at most. The ROM stops at
radius 31, the last generation that is sure to fit the world, so the edge
never bends a snowflake.

**Video memory.** The hardware ignores writes to it while a line is being
drawn. The main program works out what to write (10 bytes per cell) and the
VBlank handler copies it, at most 22 cells per frame. In the tests it was
done by line 151 of 153.

## Tests

`make test` runs 49 tests. Results on 26 December 2026:

| What | Result |
|---|---|
| Reference model against published counts (OEIS [A151723](https://oeis.org/A151723)) | all 32 totals equal, 1 to 1,975 cells |
| ROM grid against the reference, every byte after every generation | equal for all 511 starting crystals |
| Screen against a picture computed from the geometry, every pixel except the two digits | equal at 11 moments in all three sizes, grey and Color |
| The same grid and screen checks in SameBoy 1.0.5 and mGBA 0.10.2 | equal at 10 moments each, grey and Color |
| VBlank deadline, buttons, title screen | pass |

The reference (`tools/snow_ref.py`) shares no method with the ROM: it works on
unbounded hexagonal coordinates and recounts every neighbour each time.

SameBoy and mGBA are optional and skipped when absent: `make mgba` needs
`libmgba-dev`, and `make sameboy SAMEBOY=/path/to/SameBoy` needs a built
checkout. Neither emulator is part of this repository.

## Limits

- **Never run on a real Game Boy.** Three emulators agree, and SameBoy is
  strict about timing, but that is not hardware.
- It is a cellular automaton, not a model of real ice: no temperature or
  humidity.
- Most of the 511 crystals look alike from a distance. The middle and the
  fringe differ.
- When the size changes, the picture jumps; there is no smooth zoom.
- No sound.

MIT licensed (see the repository root).
