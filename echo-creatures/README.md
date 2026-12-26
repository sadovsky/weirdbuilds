# Echo creatures

A SNES ROM whose graphics and sound both come from the sound chip's echo buffer.
No instrument plays. One spark of noise goes into an empty 16 ms echo, the chip's
own 8 tap filter runs over it 62 times a second, and things grow.

![hearts and stripes, drawn by the echo buffer](docs/hearts.png)

*The ROM in bsnes. Each row is one trip around the echo, newest at the bottom.
Blue is a negative sample, orange a positive one, and it is the sound you hear.*

![four species growing from one spark](docs/growth.png)

*Hearts, Knots, Wildfire and Bark in their first three seconds.*

## Run it

`echo-creatures.sfc` is committed. Open it in any accurate SNES emulator, or put it
on a flash cartridge (untested, see Limits).

| Button | |
|---|---|
| L / R | the 12 species, each grown again from one spark |
| A | drop another spark |
| B | hush: feedback off for three passes, then silence |
| X | a random rule |
| Left / Right, Up / Down | pick a tap, the feedback or the lean, and change it |
| Y | the whole ring at half width, or its middle half sample for sample |
| Select | left ear or right ear. They share a rule and live apart |
| Start | sound off, on |

```
make            # needs only Python 3: the assembler is tools/asm.py
make test       # needs numpy, pytest, pillow and two emulator cores, about 2 minutes
make shot       # build/shot.png and build/sound.wav
make docs       # the pictures and the sound table below
python3 tools/survey.py find                               # look for new rules
python3 tools/echo.py --species KNOTS --out knots.png      # the model alone
```

The cores are the Debian/Ubuntu packages `libretro-bsnes-mercury-accuracy` and
`libretro-snes9x`. Neither is in this repository.

![all twelve species](docs/species.png)

## How it works

The echo buffer is a ring of 512 stereo samples. Every 1/32000 s the chip reads the
sample at its position, filters it with the seven before it, scales it, and
writes it back in the same place.

```
                    the ring, 512 samples = 16 ms
   ┌───────────────────────────────────────────────────────────┐
   │ new new new new new │ old old old old old old old old old │
   └──────────────────▲──┴──▲──────────────────────────────────┘
                      │     │ read this one; the 7 before it are remembered
              write back    ▼
                      │   × tap 0 .. tap 6, added up ──► wraps at 16 bits   ◄── the creatures
                      │   + × tap 7                  ──► clips              ◄── keeps it bounded
                      │        ├──► × volume ──► speaker
                      └── × feedback
```

So a sample's next value depends on itself and seven neighbours: a cellular automaton
with eight cells of reach, 32,768 states (the chip drops the lowest bit), two worlds (left and right), and a clock
of 62.5 generations a second.

### Clipping is not what does it

The pitch was that clipping keeps the patterns bounded and interesting. Bounded,
yes. But with clipping alone, four of the liveliest rules here settle into still stripes. What
keeps them moving is a quirk: the chip adds the first seven taps **without** clipping,
so a sum past 32,767 comes back as a large negative number. Only the eighth is
added with care.

![top: the chip's arithmetic. bottom: the same with clipping everywhere](docs/clip.png)

*Same rules, same starting noise, 700 passes in. Top: the chip. Bottom: the same
filter if it clipped where the chip wraps.*

A patch of one colour brightens until the sum overflows, a hole of the opposite colour
bursts open in it, and the hole heals or takes over. That is a heart. For a flat
patch it takes

```
(tap 0 + ... + tap 6) × feedback > 16384
```

and rules just past that line are the lively ones. X picks random rules at 1.05 to
1.13 times it, which is why most of them grow something. It is a guide and not a law:
Scales, Wildfire, Bark and Shards are uneven enough to overflow below it, and Zigzag,
once settled, never overflows at all. It is a plain oscillation.

What I looked for and did not find: a creature that lives alone in silence. That needs
a rule whose silence is stable. `tools/survey.py lonely` tried 15,590 of them,
stable by 2% or more and picked for their room to overflow, each with a burst of full noise. After
500 passes none had anything left above 6% of full scale. So the creatures need
the glow around them.

### Seeing it

- **Lean.** The filter only looks back, so a pattern drifts a few samples each pass.
  A row is therefore 512 + lean samples after the last one, and the picture stands up
  straight. The ring has no seam: its end is next to its own start, one pass later.
- **Out of the sound chip.** The sound CPU copies 256 samples in 205 samples of time,
  starting 328 to 503 into the row, so it neither catches the DSP's write
  position nor gets lapped. Then 87 handshakes carry them over the four ports. The main
  CPU's 16 settings ride back on the first sixteen.
- **Onto the screen.** Each byte becomes one of 15 colours, scaled by the feedback, since
  a stored sample can never exceed feedback/128 of full scale. The video chip's
  address rotation makes one bitmap line one 128 byte DMA.

## The sound

The buffer repeats almost exactly every 512 samples, so what you hear is a 62 Hz
buzz whose tone colour is the picture. (It is a relative of the Karplus-Strong
plucked string: a delay line, a filter, and here an overflow in place of a decay.)

I can't hear it, so these are measurements of the ROM's output in bsnes, five
seconds each:

| Species | Peak dBFS | RMS dBFS | Strongest tone | Centre | Above 6 kHz | Offset L, R |
|---|---|---|---|---|---|---|
| Hearts | -19.9 | -23.9 | 560 Hz | 890 Hz | 2% | -0.1%, +0.2% |
| Knots | -21.3 | -24.6 | 871 Hz | 1410 Hz | 4% | -0.1%, +0.0% |
| Swarm | -19.9 | -26.7 | 62 Hz | 1084 Hz | 4% | -4.1%, +4.3% |
| Comets | -19.2 | -24.3 | 372 Hz | 1035 Hz | 3% | -0.5%, +0.5% |
| Ivy | -19.2 | -25.2 | 62 Hz | 1504 Hz | 7% | -1.5%, -0.7% |
| Scales | -20.6 | -22.7 | 62 Hz | 1321 Hz | 6% | -1.7%, -2.1% |
| Rain | -18.1 | -23.8 | 186 Hz | 414 Hz | 1% | +0.5%, -4.0% |
| Big hearts | -19.2 | -26.9 | 187 Hz | 751 Hz | 2% | -5.2%, -6.0% |
| Wildfire | -28.2 | -28.4 | 5164 Hz | 6192 Hz | 11% | -0.0%, -0.0% |
| Bark | -20.6 | -24.2 | 1498 Hz | 2623 Hz | 11% | -0.2%, +0.0% |
| Zigzag | -26.6 | -27.8 | 1906 Hz | 2074 Hz | 0% | -0.0%, -0.0% |
| Shards | -28.2 | -29.8 | 15833 Hz | 15020 Hz | 97% | -0.0%, -0.0% |

- **Loudness has a ceiling.** The only thing that reaches the output is the filter's
  clipped result times the echo volume. The sound CPU will not set that volume above 28
  of 127, so no rule can pass -13 dBFS, and random or edited rules are held to
  -20 dBFS. Volume moves one step per row, so on, off and start-up are ramps.
- Shards is mostly a 16 kHz whistle. Adults may hear little of it, children and dogs more. It is set lower.
- Lopsided patterns carry a small constant offset, at most about 6% of full scale.

## What was tested

`make test`: 42 tests, in two emulators (bsnes-mercury accuracy and Snes9x).

| Check | Result |
|---|---|
| Echo buffer: hush, one spark, then the model runs alone for 600 passes, both ears | identical at all 200 frames compared, for each species, in both emulators |
| Picture: the newest 170 lines in video memory against the model, each 512 + lean samples after the last | identical, all species, both emulators |
| Sound: the last 20,000 recorded samples against model × volume | identical, all species, both emulators |
| Model against a plain sample-by-sample version of the loop | identical |
| Chip against clip: colours that change over 40 passes, Hearts, Knots, Ivy, Big Hearts | over 60% against under 2% |
| Every row in time at leans of 32 and -32, both ears, both zooms | none lost |
| X: 8 random rules in each emulator | all overflow, at least 5 still moving after 7 s |
| Peak level, mute, the feedback at 127, buttons, 50 Hz console, random mashing | pass |

## Limits, plainly

- **Not run on a real SNES.** The two emulators agree with the model bit for bit, but as far
  as I know both take their sound chip from the same research, so that is not
  independent proof about the hardware.
- Changing species can cost one row of picture. The sound is not affected.
- The start position of a spark depends on when you press, so no two runs match.
- 50 Hz was tried only by relabelling the ROM as European in the emulators.
- Echo length stays at the shortest. Longer ones would give wider, slower worlds.

## Files

```
echo-creatures.sfc    the ROM, 32 KB, 12 KB of it used
src/spc.s             the sound CPU: sets rules, drops sparks, sends rows
src/main.s            the main CPU: picture, buttons, status lines
src/species.txt       the 12 rules
tools/asm.py          65816 and SPC700 assembler
tools/echo.py         the model
tools/survey.py       searches for rules
tools/snesrun.py      runs a ROM without a window: pictures, sound, memory
tests/                see above
```

Everything here is original, letters included. MIT licensed (see the repository root).
