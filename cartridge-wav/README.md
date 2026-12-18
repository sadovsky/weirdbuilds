# Cartridge WAV

One file, two lives. `out/game.wav` plays in an audio player as 46 seconds of
chiptune, and the exact same bytes boot in a Game Boy emulator as the game that
music came from. The recording in the file was made by booting the file.

![title screen and gameplay](docs/screens.png)

## How one file can be both

```
        WAV player reads...            byte offset            Game Boy reads...
 ┌──────────────────────────────┐                     ┌──────────────────────────────┐
 │ "RIFF" size "WAVE"           │ $000000 ─ $00000B   │ RST $00, RST $08             │
 │ "fmt " 16, PCM, mono,        │ $00000C ─ $000023   │ RST $08 ─ RST $20            │ never
 │   22050 Hz, 8-bit            │                     │                              │ executed
 │ "JUNK" size=$7FCC            │ $000024 ─ $00002B   │ RST $20, RST $28             │
 ├──────────────────────────────┤                     ├──────────────────────────────┤
 │                              │ $000030             │ RST $30  = jp hl             │
 │                              │ $000038             │ RST $38  = jp Crash          │
 │                              │ $000040             │ VBlank interrupt vector      │
 │   JUNK payload               │ $000100             │ entry point: nop / jp $0150  │
 │                              │ $000104 ─ $000133   │ Nintendo logo (from rgbfix)  │ ROM
 │   32,716 bytes a player      │ $000134 ─ $00014C   │ title, MBC5, ROM size byte   │ banks
 │   skips without looking      │ $00014D             │ header checksum              │ 0 ─ 1
 │                              │ $00014E ─ $00014F   │ global checksum              │
 │                              │ $000150 ─ $007FF7   │ game code, graphics, song    │
 ├──────────────────────────────┤                     │                              │
 │ "data" size=$F8000           │ $007FF8 ─ $007FFF   │ (8 bytes nobody runs)        │
 ├──────────────────────────────┤                     ├──────────────────────────────┤
 │                              │ $008000             │                              │ ROM
 │   1,015,808 samples          │    ...              │ never mapped, never executed │ banks
 │   = 46.07 s of music         │ $0FFFFF             │                              │ 2 ─ 63
 └──────────────────────────────┘                     └──────────────────────────────┘
                              file length = 1,048,576 = 32 KB << 5
```

The same picture as a graphic: [docs/layout.svg](docs/layout.svg).

Why it works:

- The Game Boy starts at `$0100`, not `$0000`. The first 44 bytes only run if
  the game executes `RST $00`–`$28`, and this game never does.
- A WAV player walks the chunk list: `fmt `, then a `JUNK` chunk it is required
  to skip, then `data`. The cartridge header and the whole game are the junk.
- Both formats are little-endian, and both want a power-of-two-friendly layout:
  `data` starts exactly at `$8000`, the first byte of ROM bank 2.

### The chicken-and-egg

The file contains a recording of itself running. Two passes solve it:

```
 src/*.asm ──rgbasm/rgblink──► 32 KB image ──rgbfix──► build/game.gb   (logo + header written here)
                                                            │
                               polyglot.py --silent         ▼
                        ┌────────────────────────── build/silent.wav   pass 1: data chunk = silence
                        │                                   │
                        │                capture.py (PyBoy, headless, no input)
                        │                                   ▼
                        │                           build/capture.u8   the game's own soundtrack
                        │      polyglot.py --pcm            │
                        └──────────────────────────► out/game.wav      pass 2: data chunk = music
                                                            │
                                   verify.py ◄──────────────┘  banks 0–1 unchanged? boot it again
                                                               and record: same bytes as its data chunk?
```

Samples live in banks the CPU never sees, so the game behaves identically in
both passes. `verify.py` proves it twice: banks 0–1 are compared byte for byte,
and the final file is booted and re-recorded, which must reproduce its own
`data` chunk exactly (a fixed point).

## Build and test

Needs RGBDS (built with 0.9.1), Python 3 with `pyboy`, `numpy`, `pytest`,
`Pillow`, plus `sox` and `ffprobe` for the cross-checks.

```sh
make            # out/game.wav (1 MB) and out/m1.wav (64 KB milestone-1 file)
make verify     # 25 invariant checks on out/game.wav
make test       # pytest: 65 tests (+2 opt-in SameBoy tests)
make mgba       # optional: second emulator, needs libmgba-dev
make sameboy SAMEBOY_TESTER=/path/to/sameboy_tester    # optional: third emulator
make clean
```

Step by step: `make rom` → `make silent` → `make capture` → `make wav` → `make verify`.

Then try both lives:

```sh
ffplay out/game.wav        # or any audio player
mgba out/game.wav          # or SameBoy / BGB / PyBoy; rename to .gb if a front-end insists
```

`out/` and `build/` are gitignored on purpose. The built file contains the
Nintendo logo, which `rgbfix -v` writes at build time; it is not stored in this
repository in any form (`verify.py` checks it against a SHA-256, and a test
greps the tracked files for it). The build is deterministic, so everyone gets
the same `game.wav`.

## The game

**NOTE CATCH.** Title screen with the song looping; START begins. Move the
basket with left/right, catch the falling notes. Three lives; every 16 catches
the notes fall faster (up to 4 px/frame). Score and high score in BCD on the
HUD; catches and misses play sound effects on channel 1 over the music. START
after GAME OVER returns to the title.

Banks 0–1 use 3,477 of 32,768 bytes (ROM0 1,735, ROMX 1,742); the rest is `$FF`
padding, which is `rst $38`, which jumps to a crash handler that sets a RAM flag
and silences the APU.

## The music

`src/music/driver.asm` is a hand-rolled sequencer (495 bytes): four independent
channel streams, one tick per VBlank, order lists of one-bar patterns. The song
in `src/music/song.asm`, "Two Lives", is an original tune written for this
project: A minor, 24 bars at ~128 bpm, exactly 2,688 frames = 45.0 s, then it
loops. Pulse lead, pulse arpeggio, triangle-ish wave bass, noise drums. The
assembler asserts every pattern is exactly one bar and every channel has 24 bars.

The 46.07 s recording therefore holds one full pass of the song plus the first
second of the repeat, with a 0.75 s fade to silence at the end.

Capture details (`tools/capture.py`): PyBoy at 22,050 Hz, stereo averaged to
mono, DC offset removed with a 20 Hz one-pole high-pass (the APU's DACs are
unipolar), fixed gain of 4, no clipping (peak 111 of 127). Recording starts
when the CPU reaches `$0100`, so PyBoy's built-in boot ROM and its chime are
not in the WAV.

## Layout

```
src/riff.asm        bytes $0000–$002B (RIFF/fmt/JUNK placeholders) and "data" at $7FF8
src/vectors.asm     RST $30/$38, interrupt vectors
src/header.asm      $0100 entry + zeroed header for rgbfix
src/main.asm        the game
src/m1.asm          milestone 1: blank screen + halt loop
src/music/          driver.asm (sequencer), song.asm (the tune)
tools/polyglot.py   owns every size field and checksum; pads; splices audio
tools/capture.py    PyBoy headless → raw u8 PCM
tools/verify.py     all invariants
tools/gen_assets.py font (2bpp) and note frequency table, generated at build time
tools/mgba_check.c, mgba_run.py, sameboy_run.py   optional extra emulators
tests/              pytest
```

## Status, honestly

| Milestone | State | How it was checked |
|---|---|---|
| M1 header polyglot | Done | `out/m1.wav`: 64 KB, MBC5, 32,768 samples (1.49 s) of 440 Hz. Opens in Python `wave`, `ffprobe`, `sox`; FFT peak at 440 Hz. Boots to a blank screen with the LCD off in PyBoy, mGBA 0.10.2 and SameBoy 1.0.5 (tester, DMG mode). |
| M2 music ROM | Done | Title screen + looping song. Test follows all four channels through all 24 bars and back to bar 1. `build/silent.wav` is this milestone's artefact. |
| M3 capture and splice | Done | Two-pass build. Banks 0–1 identical between passes; re-recording the final file reproduces its `data` chunk byte for byte; FFT finds the written notes (E5, A3, A2) in bar 1. Independently, mGBA's own audio has the same dominant frequency as the WAV in 91.7% of 242 windows. |
| M4 real game | Done | Tests drive it in PyBoy: start, move, walls, lose all lives, game over, back to title. A simple bot catches 20+ notes; score, speed, HUD and high score all follow. Hooks confirm the CPU never enters `$00`–`$28` or `$38`. |
| M5 hardware | **Not done** | No flash cart, no phone here. See below. |

Things that were **not** verified, or are weaker than they look:

- **Nobody has listened to it.** This was built in a headless container. The
  notes are provably the written ones, levels are sane and nothing clips, but
  whether the tune and the drum sounds are *pleasant* is untested by ear.
  Likewise the game's feel and difficulty were only tried by a bot.
- **No real boot ROM was used.** PyBoy ran its bundled boot ROM, mGBA ran with
  none, SameBoy ran its open-source one. I corrupted the header checksum and the
  logo on purpose and mGBA and SameBoy's tester still booted the file without
  complaint, so "boots without warnings" there says the file is recognised and
  runs, not that the header would pass a real DMG. The header is instead checked
  arithmetically: logo by SHA-256, header checksum by the boot ROM's formula
  (which agrees with what `rgbfix` wrote independently), global checksum, size
  byte, cartridge type.
- **mGBA's SDL front-end** was only run for 5 s with dummy video/audio drivers:
  it stays up and logs nothing at full log level, and exits with an error on a
  non-ROM file. The real mGBA checks go through `libmgba` (`make mgba`).
- **SameBoy is not part of the default test run** (it has to be cloned and
  built; `make tester` took about a minute). It was run once by hand through
  `make sameboy` and the two opt-in tests, all passing.
- **Bank identity has one honest exception:** the two global-checksum bytes at
  `$014E`–`$014F` sum the whole file, audio included, so they differ between
  the silent and final builds. Everything else in banks 0–1 is identical, and
  no code reads those bytes.
- **BGB** (Windows) was not tried. `docs/layout.svg` is well-formed XML but was
  not rendered here (no SVG rasteriser installed).
- Stretch ideas (cartridge playing its own samples, stereo, a third format,
  CGB mode) were not attempted.

### M5: trying it on hardware

Not attempted. What to do with a flash cart:

1. `make`, then copy `out/game.wav` to the SD card as `game.gb` (EverDrive and
   EZ-Flash menus pick files by extension; the bytes need no change).
2. It declares MBC5, no RAM, 1 MB, DMG-compatible. Any cart that runs MBC5 games
   should accept it.
3. Expected: Nintendo logo scroll, then the title screen with music. If it hangs
   on the logo, the header check failed on real hardware; run `make verify`.
4. Copy the same `out/game.wav` to a phone and play it. If a player refuses it,
   the likely cause is an unusually strict parser disliking the 32 KB `JUNK`
   chunk before `data`; `ffprobe`, `sox` and Python's `wave` all accept it.

One known risk for real DMG units: the driver retriggers the wave channel, which
can corrupt wave RAM on DMG hardware. It turns the channel's DAC off and on
before each retrigger to avoid that, but this has only been run on emulators.
