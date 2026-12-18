# Bootable MIDI

> Brief for Claude Code. Drop this into an empty repo as `CLAUDE.md` and work milestone by milestone.

## Goal

`song.mid` is a valid Standard MIDI File that plays in any MIDI player, and the same bytes, written to a disk and booted on an x86 PC, play the same song on the PC speaker. The boot code reads the note events out of the file itself, so it really is one song, not two copies.

## The decode (verified with `ndisasm -b16`)

A format-0 file with division `0x0C00` and the code in an **Instrument Name (FF 04)** meta event decodes like this:

```
off  bytes        MIDI meaning          16-bit x86
00   4D           "M"                   dec bp
01   54           "T"                   push sp
02   68 64 00     "hd" + len hi         push word 0x0064      (186+ only, see below)
05   00 00        len                   add [bx+si],al        ← memory write
07   06           len lo = 6            push es
08   00 00        format 0              add [bx+si],al        ← memory write
0A   00 01        ntrks 1               add [bx+di],al        ← memory write
0C   0C 00        division 3072 tpqn    or al,0               ← forces CF=0
0E   4D 54        "MT"                  dec bp ; push sp      (don't touch CF)
10   72 6B        "rk"                  jc +0x6B              ← never taken
12   00 00 HH LL  track length          add [bx+si],al ; HH LL
16   00 FF        delta 0, meta         add bh,bh
18   04 nn        type 04, length nn    add al,nn             ← swallows the length
1A   ...          event data            YOUR CODE STARTS HERE
```

Design choices that make this deterministic:

- **Division `0x0C00`** decodes as `or al,0`, which always clears CF, so the `jc` hidden in `"MTrk"` (`72 6B`) never fires. Without this, `"rk"` is a coin-flip jump to 0x7D.
- **Meta type 0x04, not 0x01.** `04 nn` = `add al,imm8`, which eats the length byte, so execution lands exactly on the first data byte at 0x1A. Type 0x01 would decode as `add r/m16,r16` with the length as ModRM and can write memory. Keep the code event under 128 bytes so its length is a single VLQ byte; if it must grow, the generator has to pick a length whose second VLQ byte is a harmless one-byte op (0x40–0x4F, inc/dec).
- **Track length `HH LL`** decodes as an instruction too. Have the generator pad the track so it's inert: `01 C0..FF` (`add r16,r16`, registers only, e.g. `01 F0` = `add ax,si`) or `02 xx` (`add r8,r/m8`, only *reads* memory).

## Where the original idea needs correcting

- **"Harmless" is not quite true.** Three `add [bx+si],al` / `add [bx+di],al` writes happen before your code runs, and the header bytes can't be changed. On SeaBIOS (QEMU's default) the boot entry zeroes every register except `AX=0xAA55` and `DL=boot drive`, with `DS=0`, so all three writes add `0x55` to byte `0000:0000`, the low byte of the INT 0 (divide error) vector. Fix: first thing in your code, restore a sane INT 0 vector (point it at an `iret`). On real hardware the registers are undefined, so the writes land somewhere unknown. That's why real hardware is a stretch goal, not M1.
- **`push imm16` (0x68) needs an 80186 or later.** On an 8086/8088, 0x68 aliases `js rel8`. Target 186+.
- **Monophonic.** The PC speaker plays one square wave. Pick a melody track, or play the highest active note, or fake chords with fast arpeggios (stretch).
- **The signature must be inside the MIDI file.** `55 AA` at offsets 510–511 has to sit inside some event's data. Use a second meta event (FF 7F sequencer-specific or FF 01 text) as padding whose data spans 510–511. The partition-table area (446–509) is just more event data; BIOSes don't validate it when booting a floppy image.

## File layout

```
0x000  MThd (14 bytes) + MTrk header (8 bytes)       decodes as above
0x016  00 FF 04 nn <boot code, ≤127 bytes>           code event
0x0??  note events (delta, 9n/8n, running status)    the song; boot code parses these
0x1??  00 FF 7F len <pad … 55 AA at 0x1FE … >        padding event spanning 510–511
0x2??  00 FF 2F 00                                    End of Track
```

With everything under 512 bytes, the BIOS loads the whole song. A track length of `0x01F0` gives a 518-byte file (ends just past the signature) and decodes as `add ax,si`. For longer songs, put the notes after 512 and have the boot code load more sectors with `INT 13h AH=02h` (choose `02 xx` track lengths then).

## Boot code outline (~150–250 bytes)

1. `cli`, set up `DS=ES=SS=0`, stack below 0x7C00, `sti`. Restore INT 0 vector.
2. Walk the track: read VLQ delta, handle running status, act on `9n` (note on, vel>0), `8n`/`9n vel 0` (note off), `FF 51` (tempo), skip other metas and sysex by length, stop at `FF 2F`.
3. Pitch: `divisor = 1193182 / freq`. Store a 12-entry divisor table for one octave and shift by octave (24 bytes). Program PIT channel 2: `out 0x43, 0xB6`, low then high byte to `0x42`, enable with bits 0–1 of port `0x61`.
4. Time: ticks → microseconds using tempo and 3072 tpqn; wait with `INT 15h AH=86h` (CX:DX µs) or by counting BIOS ticks at `0040:006C`.
5. After the end: loop the song, or `hlt`.

## Suggested stack and layout

- **NASM** for the code blob (`bits 16`, `org` matched to the load address of offset 0x1A: `0x7C1A`).
- **Python** generator `mkmidi.py`: takes a source melody (a normal `.mid` via `mido`, or a tiny text score), writes the header, inserts the assembled blob, emits note events, solves padding so the track length decodes inertly and `55 AA` lands at 510.

```
bootable-midi/
  CLAUDE.md
  src/boot.asm        # player, assembled flat
  tools/mkmidi.py     # the polyglot linker
  tools/verify.py     # all invariants
  songs/              # source melodies
  Makefile            # make SONG=songs/x.mid → out/x.mid
  tests/
```

## Milestones

1. **Polyglot shell.** A file that `mido` parses, plays one note in timidity/fluidsynth, has `55 AA` at 510, and boots in QEMU to a code blob that just beeps once. `ndisasm` output of offsets 0x00–0x1A committed as a golden file.
2. **Player.** Boot code parses the file's own note events and plays a scale.
3. **Real song.** A recognizable melody, tempo changes respected. Done when the QEMU recording and the MIDI render match in pitch and timing.
4. **Longer songs** via `INT 13h` second-sector load.
5. **Real hardware** (USB stick or floppy). Expect trouble: some BIOSes booting USB as a floppy rewrite a BPB at offsets 0x0B–0x3D, which would clobber `MTrk`. Try "USB-HDD" mode, or an old PC with a real floppy drive.

## Testing

- MIDI side: parse with `mido` (and one strict parser), render with `timidity -Ow` / `fluidsynth -F`.
- x86 side: `ndisasm -b16 out/x.mid | head` matches the golden decode; `verify.py` checks signature, track length decode, single-byte code length.
- Boot: `qemu-system-i386 -drive format=raw,file=out/x.mid -machine pcspk-audiodev=snd0 -audiodev wav,id=snd0,path=out/x.boot.wav`. If QEMU objects to a size that isn't a multiple of 512, boot a padded **copy** (`truncate -s 1440K`); the `.mid` itself stays untouched. Confirm the `wav` audiodev options with `qemu-system-i386 -audiodev help` on the installed version.
- Compare `x.boot.wav` to the MIDI render: detect pitch per note (FFT) and onset times; assert both match within tolerance.

## Safety notes

Only boot it in QEMU (or 86Box) during development. Never `dd` to a real disk without double-checking the target device; write only to a dedicated USB stick, and confirm the device path with Alex first.

## Stretch ideas

- Arpeggiated chords to fake polyphony; drum track as noise bursts.
- Also make it a valid `.com` DOS program (different entry, same file) for a triple polyglot.
- Draw a piano-roll visualizer in VGA text mode while it plays.
- Make the code event's bytes also be a readable string in the Instrument Name field when shown in a DAW (very hard, very funny).
