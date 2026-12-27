# Hopfield Boy

A Game Boy that remembers. Scribble on a 12 x 12 board and press Start: a
network of 144 neurons, one per cell and each linked to every other, pulls
your drawing cell by cell into one of the 12 sprites it knows.

| Draw, recall, smudge, recall | Halfway to a boat, on a grey Game Boy |
|---|---|
| ![recall](docs/recall.gif) | ![halfway](docs/halfway_dmg.png) |

![outlines](docs/outlines.png)

*Twelve quick outlines and what the network made of each. None of them was used
in training. All pictures are PyBoy screen dumps made by `tools/screenshots.py`.*

## Build, run, test

```
make                # needs RGBDS (0.9.1 used) and python3  -> build/hopfield.gb
make test           # needs pyboy, pytest, numpy and Pillow (about a minute)
make screenshots    # -> docs/
python3 tools/hopfield_ref.py CAT --mess half       # the reference model, as text
python3 tools/train.py --compare                    # four ways to choose the links
```

Open `build/hopfield.gb` in any Game Boy emulator. It is a plain 32 KB ROM
with no mapper; it runs in grey on the original Game Boy and in color on a
Color. The ROM is not committed: `rgbfix` writes the logo and checksums at
build time, and the repository contains no Nintendo data.

| Button | Action |
|---|---|
| **D-pad** | move the cursor |
| **A** / **B** | draw / erase; hold it and move to draw lines |
| **Start** | remember |
| **Select** | clear the board; on an empty board, show a sprite with a quarter of its cells wrong |

Orange cells have just been switched on, pale ones just off. When nothing
wants to change any more, the name of the sprite appears and it is framed in
the list. `NO MATCH` means the network came to rest on something it was never
taught.

## How it remembers

Each pair of cells has a link, a number from -127 to 127. A positive one means
"these two are usually alike", a negative one the opposite. A cell adds up its
links to all the cells that are on, plus a threshold of its own: that sum is
its **field**. If the field is positive the cell wants to be on, if negative
off.

All the wants together make an **energy**, the curve at the bottom of the
screen:

```
energy = - (links between cells that are both on) - (thresholds of cells that are on)
```

Because links are the same in both directions, flipping a cell that disagrees
with its field always lowers the energy. There are finitely many drawings, so
it has to stop, at the bottom of a valley. Training digs a valley for every
sprite. The ROM always flips the cell that lowers the energy most.

**In 32 KB.** The table is 144 x 144 bytes, 20,736 in all: two thirds of the
cartridge. The other code and data take under 6 KB.

**On a 1 MHz processor.** Adding 144 links for each of 144 cells after every
flip would be 20,736 additions. The ROM keeps the 144 fields instead, and a
flip corrects each by one link: 144 additions, one row of the table. Finding
the next cell, flipping it and drawing it all fit in one frame. The ROM waits
four, so that you can watch.

## The textbook rule does not work here

The usual way to choose the links (Hebb's rule: cells that are on together get
a link) assumes memories that look like random noise. Sprites do not: most are
filled in the middle and empty in the corners. With 12 of them, only 2 even
stay put. So the links are worked out on a PC, in two steps:

1. **The projection rule** makes every sprite a resting point, however alike
   they are.
2. **Practice.** The network is shown messy copies of the sprites 360,000
   times, and each link is nudged so that the cells lean towards the clean one.

Share of messy drawings that end on *exactly* the sprite they came from, 1,200
of each kind, from `tools/train.py --compare`:

| Drawing | Hebb | Projection | This ROM |
|---|---|---|---|
| the sprite itself | 17% | 100% | **100%** |
| 20% of cells wrong | 5% | 100% | **100%** |
| 30% of cells wrong | 1% | 95% | **88%** |
| outline only | 8% | 89% | **99%** |
| only half of it drawn | 2% | 66% | **96%** |
| 20 to 70% of it missing | 5% | 87% | **98%** |
| everything one cell off | 4% | 84% | **84%** |
| outline, one cell off | 0% | 37% | **54%** |
| shaky outline (this kind was not practised) | 0% | 80% | **96%** |

Practice trades a little resistance to noise for a lot more to the gaps that
real scribbles have. It also means that the network does not simply pick the
sprite with the most cells in common: for half-drawn ones, that would be right
82% of the time.

## Tests

`make test` runs 78 tests. Results on 27 December 2026:

| What | Result |
|---|---|
| ROM against the reference for 3,186 drawings: every flip in order, final cells, fields, energy, sprite found | all equal |
| Screen at rest against a picture computed from the reference, every pixel | equal for 14 drawings, grey and Color |
| The same flips and pixels in SameBoy 1.0.5 and mGBA 0.10.2 | equal for 6 drawings each, grey and Color |
| Drawing, erasing, remembering, smudging and stopping through emulated buttons | pass |
| VBlank deadline | done by line 152 of 153 at the latest |
| Recall rates above, energy only falls, numbers fit 16 bits | pass |

The reference (`tools/hopfield_ref.py`) shares no method with the ROM: at each
step it works out the energy of all 144 drawings one cell away from nothing
and takes the lowest.

SameBoy and mGBA are optional and skipped when absent: `make mgba` needs
`libmgba-dev`, and `make sameboy SAMEBOY=/path/to/SameBoy` needs a built
checkout. Neither emulator is part of this repository.

## Your own sprites

Edit the 12 pictures in `tools/sprites.py`, then:

```
python3 tools/train.py      # a few seconds; needs numpy, prints the recall rates
make
```

Names can have up to 12 letters (J, Q, X and Z are missing from the font). The
more two sprites differ, the better both are recalled.

## Limits

- **Never run on a real Game Boy.** Three emulators agree, and SameBoy is
  strict about timing, but that is not hardware.
- **It does not know about position.** A cell only knows its own place, so an
  outline drawn one cell off goes wrong about half the time.
- Something unlike all 12 still lands somewhere: a board of random cells ends
  on a sprite about three times in four, most often the cat or the note.
- It cannot learn on the Game Boy. The links are in ROM, and the table is
  bigger than the Game Boy's 8 KB of memory.
- The scribbles behind the percentages are made by a program. The twelve
  outlines were drawn by eye, but nobody has tested this with other people's
  drawings.
- No sound.

MIT licensed (see the repository root).
