# Cartridge WAV

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` and work milestone by milestone.

## Goal

One file, two lives. `game.wav` plays in any audio player as a recording of a Game Boy game's soundtrack, and the exact same bytes boot in a Game Boy emulator (and on a flash cart) as that game. The WAV's RIFF and `fmt ` headers live in the low RST vector area, a `JUNK` chunk hides the cartridge header and all the code, and the `data` chunk is the game's own music, recorded from the game.

## Does the idea work as stated?

Yes, and more cleanly than it sounds, because of one fact: **the Game Boy never executes 0x0000 at power-on.** The boot ROM checks the header and jumps to **0x0100**. Bytes 0x00–0x3F only run if the game executes an `RST` (or jumps there by mistake). Both RIFF and SM83 are little-endian, so size fields need no tricks.

## Byte layout

```
offset   WAV meaning                    Game Boy meaning
0x0000   "RIFF"                         RST 00  (never used)
0x0004   u32 file_size - 8              RST 00
0x0008   "WAVE"                         RST 08  (never used)
0x000C   "fmt " u32 16                  RST 08
0x0014   u16 fmt=1 (PCM), u16 ch        RST 10  (never used)
0x0018   u32 sample_rate                RST 18  (never used)
0x001C   u32 byte_rate                  RST 18
0x0020   u16 block_align, u16 bits      RST 20  (never used)
0x0024   "JUNK"                         RST 20
0x0028   u32 junk_size                  RST 28  (never used)
0x002C   ── JUNK payload starts ──      RST 28 tail
0x0030                                  RST 30  ✓ usable
0x0038                                  RST 38  ✓ usable (also the 0xFF crash trap)
0x0040                                  VBlank/STAT/Timer/Serial/Joypad vectors ✓
0x0100                                  entry point: nop; jp $0150
0x0104                                  Nintendo logo (48 bytes, must match)
0x0134-0x014C                           title, CGB/SGB flags, cart type, ROM/RAM size…
0x014D                                  header checksum (boot ROM checks it)
0x014E                                  global checksum (not checked by hardware)
0x0150   …game code and data…
0x7FF8   "data" u32 data_size           ── JUNK ends at 0x7FF7 ──
0x8000   PCM samples…                   ROM bank 2 onward (never executed)
(end)    file length padded to a power of two
```

Rules the layout must keep:

- `RST 00`–`RST 28` are off limits in game code. `RST 30`, `RST 38` and all interrupt vectors are free.
- JUNK must start at an even offset with an even size (RIFF word alignment). Here: header at 0x24, payload 0x2C–0x7FF7, size `0x7FCC`.
- Put the `data` header at 0x7FF8 so samples begin exactly at 0x8000, the start of ROM bank 2. Code and graphics live in banks 0–1 (32 KB).
- **ROM size must be a power of two** and match header byte 0x148 (`32 KB << n`). So the WAV total length is padded to e.g. 1, 2 or 4 MB by extending the `data` chunk with silence. Then `riff_size = file_size - 8` and `data_size = file_size - 0x8000`.
- A file over 32 KB needs a mapper. Use **MBC5** (cart type `0x19`, up to 8 MB, simplest banking). Not "ROM ONLY".
- Header checksum (0x14D) covers 0x134–0x14C: `x = 0; for b in rom[0x134:0x14D]: x = (x - b - 1) & 0xFF`. Wrong value = DMG boot ROM lockup.
- Global checksum (0x14E–0x14F, big-endian sum of every other byte) isn't checked by hardware, but emulators warn. Recompute it **last**, after audio is spliced in.
- Logo must be byte-exact (DMG checks all 48 bytes; CGB checks the first half). Let `rgbfix -v` write it.

Audio budget at 8-bit mono: 2 MB ≈ 46 s at 44.1 kHz, ≈ 4 min at 8 kHz. 16-bit 44.1 kHz mono ≈ 23 s. Pick format by song length; 8-bit unsigned 22.05 kHz is a good honest "chip" sound.

## The chicken-and-egg (it's fine)

The recording is of the game, and the game lives in the file containing the recording. Solve it in two passes: (1) build the ROM with a silent `data` chunk, (2) run it headless and record N seconds of audio, (3) splice the samples into banks 2+, recompute RIFF sizes and global checksum. Samples are never executed, so the game is byte-identical in banks 0–1 before and after. Add a check that asserts exactly that.

## Suggested stack and layout

- **RGBDS** (`rgbasm`, `rgblink`, `rgbfix`) for the game. A `SECTION "riff", ROM0[$0000]` emits the RIFF/fmt/JUNK bytes as `db`/`dw`/`dl` placeholders.
- **Python** post-processor (`polyglot.py`) owns all sizes and checksums. One place, one truth.
- **PyBoy** for headless capture: `pyboy.sound.ndarray` gives each frame's samples, signed 8-bit interleaved stereo, at the sample rate set in the constructor. Check the constructor flag that enables sound in the PyBoy docs before using it. Fallback: mGBA's recording.
- Music: write it with hUGETracker / hUGEDriver (RGBDS-friendly), or a tiny hand-rolled APU sequencer.

```
cartridge-wav/
  CLAUDE.md
  src/
    riff.asm        # bytes 0x0000–0x002B
    vectors.asm     # RST 30/38, interrupt vectors
    header.asm      # 0x0100 entry + header placeholders
    main.asm        # game
    music/          # song data + driver
  tools/
    polyglot.py     # sizes, padding, checksums, splice
    capture.py      # PyBoy headless → raw PCM
    verify.py       # every invariant below
  Makefile          # make rom → make capture → make wav → make verify
  tests/
  out/game.wav
```

## Milestones

1. **Header polyglot, no game.** A 64 KB MBC5 file: RIFF/fmt/JUNK + valid GB header + `halt` loop in banks 0–1, and a ~1.5 s 440 Hz tone (8-bit, 22.05 kHz) in banks 2–3. Done when it plays in a player **and** boots to a blank screen in SameBoy and mGBA without warnings.
2. **Music ROM.** The game is a title screen plus the song looping. Audio still silent.
3. **Capture and splice.** Two-pass build, real soundtrack in `data`. Done when the WAV sounds like the emulator.
4. **Real game.** Something small and playable that fits in 32 KB of code.
5. **Hardware.** Flash cart (EverDrive / EZ-Flash) boots it; the file still plays on a phone.

## Testing (`make verify`)

- WAV side: Python `wave` opens it; `ffprobe` and `sox --i` agree on rate/channels/duration; `riff_size == len-8`; chunks are word-aligned.
- GB side: logo bytes exact, header checksum, global checksum, ROM size byte matches file length, cart type is MBC5.
- Bank-identity check: banks 0–1 identical between silent and final builds.
- Boot test: run PyBoy headless for 300 frames, assert it reached the title (screen hash or a RAM flag), no crash into `RST 38`.
- Manual: SameBoy (most accurate, good debugger), mGBA, BGB if on Windows.

## Safety notes

Nothing risky. Don't redistribute the Nintendo logo bytes in the repo as a binary blob; let `rgbfix` write them at build time, which is the homebrew norm.

## Stretch ideas

- The GB plays its own `data` chunk: stream 4-bit PCM from banks 2+ through the wave channel (CH3), so the cartridge can "listen to itself".
- Stereo `data` with the GB's actual left/right panning.
- A ZIP or PDF hidden in trailing padding (a third format), checked by `unzip -t`.
- Make it a GBC game too (CGB flag 0x80) and confirm dual-mode boot.
