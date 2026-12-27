# Hopfield Boy

> Brief and design notes. The build exists: read this before changing it.

## Goal

Scribble on a Game Boy and a 144 neuron network pulls the drawing toward the nearest sprite it remembers. Every neuron links to every other, and the 20 KB weight table fits in a plain 32 KB ROM.

## Feasibility: what works and what had to change

| Question | Answer | Design consequence |
|---|---|---|
| Does the table fit? | 144 x 144 signed bytes = 20,736 of 32,768. | Stored whole, though it is symmetric: a row is then one straight run. Linked with `rgblink -t`, because it is longer than a 16 KB bank. |
| Does plain Hebbian learning recall sprites? | No. Of 12 sprites 2 are stable. They overlap far more than random patterns. | Projection rule, then practice on messy copies (`tools/train.py`). Links stay symmetric with a zero diagonal, so the energy argument holds. |
| How many sprites? | 18 also worked in the model, with smaller basins (77% against 89% at 35% noise). | 12: they fit beside the board at 16 x 16 pixels, and recall stays high. |
| "Nearest" sprite? | A half-drawn sprite is often nearer to another one by plain count. | Trained toward the sprite that was meant. README gives both numbers. |
| Which neuron next? | In a fixed shuffled order, or the one that gains most. The second recalled better at high noise. | Steepest descent, first of equals. Needs no random numbers, so runs can be checked flip by flip. |
| Speed? | Keep the fields, add one row per flip. | One flip per frame possible; `CfgSpeed` is 4. |
| A scribble near none of them? | Mostly lands on a sprite anyway, else in a valley nobody dug. | `NO MATCH`, decided by comparing all 144 cells. In tests such states were 14 or more cells from every sprite. |
| Empty board? | Runs to BOAT by itself. | Start does nothing on an empty board. |

## Conventions

- `data/network.bin` is the trained network and is committed; `make` does not need numpy. After changing `tools/sprites.py`, run `tools/train.py`. Practice kinds are in `tools/scribbles.py`; keep `wobble` and `tools/sketches.py` out of training.
- Neurons are 0 or 1 in the ROM, in the file and in the reference; only the learning rules use -1 and 1.
- `wX`, `wFieldLo`, `wFieldHi` and `wBoard` are consecutive pages, so `inc h` moves between them.
- Every change of a neuron goes through `Flip`, which keeps fields, energy, `hOn` and the board tile right. `ResetNet` is the only other writer.
- Only the VBlank handler writes video memory while the screen is on: half the board per frame, plus one plot column when `hColumnAt` is set. Wait a frame before changing `wColumn` again.
- `hMode` is 2 when the network rests. The tests wait on it.
- Main screen layout: constants at the top of `tools/gen_tables.py`.

## Milestones

1. Model: rules compared, sprites chosen. Done.
2. Recall equal to the reference, flip by flip. Done.
3. Screen, buttons, smudge, energy plot. Done.
4. Second and third emulator. Done.
5. A real Game Boy. Not done.

## Testing

- `make test`. Add `make mgba` and `make sameboy SAMEBOY=...` first to include those emulators.
- After changing the VBlank handler, look at `hWorstLY`: it must stay at or below 152.
- To see that the tests can fail: turn a `jr nc` in `FindBest` into `jr c`, or let it take the last of equals.

## Safety notes

Nothing risky. No Nintendo assets; `rgbfix` writes the logo at build time. The sprites are original.

## Stretch ideas

- Teach it a 13th sprite on the Game Boy: a single pattern adds a simple correction to every field, so it needs 18 bytes, not a new table.
- A tone whose pitch follows the energy.
- Two boards of memories, with B + Select to switch.
