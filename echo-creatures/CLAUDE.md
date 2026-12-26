# Echo creatures

> Brief and design notes. The build exists: read this before changing it. Then `make`, `make test`.

## Goal

A SNES ROM that grows patterns inside its sound chip's echo buffer. The 8 tap filter mixes neighboring samples, something keeps them bounded, and you see and hear what emerges.

## Feasibility: what works and what had to change

| Question | Answer | Design consequence |
|---|---|---|
| Do filter, feedback and clipping make patterns? | Clipping alone freezes them into stripes. The 16 bit wrap after the first seven taps keeps them alive. | Rules are chosen to overflow: (sum of taps 0 to 6) x feedback just above 16384. |
| Do creatures live alone in silence? | None found (`tools/survey.py lonely`). | Species have gain a little above 1, so one spark fills the ring. |
| How long is a world? | The shortest echo is 512 samples, 16 ms. | One pass per row, 62 rows a second, close to one a frame. |
| Patterns drift, the filter only looks back. | About 3 samples a pass for a filter that is even around tap 4. | A row starts 512 + lean samples after the last. No seam. |
| Can samples reach the screen in time? | 256 bytes a row over four ports take about 40% of the time. | Lockstep handshake, 3 bytes a packet, settings returned on the same packets. |
| Can the sound CPU read the buffer while the DSP writes? | Yes, if it stays between "not yet written" and "overwritten". | Copy starts 328 to 503 samples into the row and takes 205. |
| Is it safe to listen to? | Output is a clipped value times the echo volume. | Volume held to 28 of 127 in the sound CPU, 12 for random and edited rules, moved one step a row. |

## Conventions

- **Time** in `spc.s` is `now`, in samples, 16 bits, up to 31 behind. `now mod 512` is where the DSP is. `tick` must run at least every 480 samples or timer 0's 4 bit counter wraps.
- **The start-up order matters**: echo writes off, echo length set, wait 0.4 s for the old length to run out, then find the write position by watching the marked buffer turn to zeros.
- **`par`** is the same 16 bytes on both CPUs. Spark and hush are counters, so an order is a change and none is lost. A spark waits for a hush to finish.
- **Colours** are doubled in memory because they index word tables.
- Changing timing in `spc.s`: run the `timing` and `species` tests. They fail if a row is ever late.
- The assembler knows only the instructions listed at its top. Add to the tables when one is missing.

## Milestones

1. Model of the loop, survey, twelve species. Done.
2. ROM with picture, sound and controls. Done.
3. Buffer, picture and sound identical to the model in two emulators. Done.
4. A real console. Not done.

## Safety notes

- Do not raise `VMAX` without measuring. Rules with energy near 16 kHz get the lowest volumes.
- The emulator cores are installed from the distribution, never committed. Snes9x is not free software.

## Stretch ideas

- A real SNES, first of all: compare a recording with `tools/echo.py`.
- Echo length 2 and up: worlds of 1024 samples and more at half the pace.
- Cross the ears: play one side's buffer into the other through a voice.
- Save favourite rules to battery RAM.
- Voices as weather: a quiet instrument feeding the echo, so a melody shapes what grows.
