# Bootable MIDI

`out/ode_to_joy.mid` is a valid Standard MIDI File. Open it in any MIDI player
and you hear Beethoven. Write the *same bytes* to a disk, boot an x86 PC from
it, and the PC speaker plays the same tune. There is one copy of the song in
the file: the boot code finds and parses the file's own note events.

Status: milestones 1 to 4 are built and verified in QEMU. Milestone 5 (real
hardware) has not been attempted. Details and evidence are under
[Status](#status-per-milestone).

```
make                              # build out/*.mid  (needs nasm, python3, mido)
make verify                       # static checks of every invariant
make compare NAME=ode_to_joy      # boot in QEMU, render with FluidSynth, compare note by note
make test                         # everything, with pytest
```

## One file, two readers

![Byte map of the first sector of out/ode_to_joy.mid](docs/layout.svg)

The picture is drawn from the real output file (`make docs`). The same thing
as text, with what each reader makes of the bytes:

```
offset  bytes         what a MIDI player sees        what the CPU executes (16-bit real mode)
------  ------------  -----------------------------  -----------------------------------------
0x000   4D            "M"                            dec bp
0x001   54            "T"                            push sp
0x002   68 64 00      "hd", length...                push word 0x64           (80186+)
0x005   00 00         ...length...                   add [bx+si],al           <- memory write
0x007   06            ...length = 6                  push es
0x008   00 00         format 0                       add [bx+si],al           <- memory write
0x00A   00 01         1 track                        add [bx+di],al           <- memory write
0x00C   0C 00         division 3072 ticks/quarter    or al,0                  forces CF = 0
0x00E   4D 54         "MT"                           dec bp / push sp
0x010   72 6B         "rk"                           jc 0x7d                  never taken (CF = 0)
0x012   00 00         track length, high word        add [bx+si],al           <- memory write
0x014   03 EA         track length, low word         add bp,dx                chosen to be harmless
0x016   00 FF         delta 0, meta event            add bh,bh
0x018   04 82         Instrument Name, length...     add al,0x82              swallows a length byte
0x01A   27            ...length = 295                daa                      harmless one-byte op
0x01B   FA 31 C0 ...  "instrument name" (gibberish)  cli / xor ax,ax / ...    THE BOOT CODE (293 bytes)
0x142   00 FF 51 03.. Set Tempo                      -+
0x149   00 C0 50      Program Change (square lead)    |  never executed: the boot code
0x14C   00 90 40 64.. Note On / Note Off ...          |  reads these as data, exactly
0x1F8   00 FF 7F 04   sequencer-specific event,       |  like the MIDI player does
        7D 00 55 AA   4 data bytes: 7D 00 55 AA      -+  55 AA = boot signature at 510/511
0x200   ...           more notes, padding, FF 2F 00  loaded by the boot code (INT 13h)
```

Bytes 0x00 to 0x1A are fixed by the MIDI format or forced by the decode. The
committed golden listings are `tests/golden/*.ndisasm`.

## What happens when it boots

```
 BIOS                         header (as code)                 boot code at 0x7C1B
+-----------------------+    +---------------------------+    +----------------------------------+
| loads sector 1 to     |    | "MThd....MTrk...." runs:  |    | 1 stack, segments, fix INT 0     |
| 0000:7C00, checks     |--->| pushes, four byte-adds to |--->| 2 INT 13h: load sectors 2..n     |
| 55 AA, jumps to 7C00  |    | memory, a jc that never   |    | 3 PIT ch0 = free-running clock   |
| DL = boot drive       |    | fires, falls into 0x7C1B  |    | 4 si = 0x7C16, first track event |
+-----------------------+    +---------------------------+    +----------------+-----------------+
                                                                               |
                 +-------------------------------------------------------------+
                 v
        +------------------+     +-------------------------+     +-------------------------------+
   +--->| read VLQ delta   |---->| wait: poll PIT ch0      |---->| read event (running status)   |
   |    | (in 16-tick      |     | until the event's       |     |  9n vel>0 : PIT ch2 := divisor|
   |    |  steps)          |     | absolute time arrives   |     |            speaker on         |
   |    +------------------+     +-------------------------+     |  8n / 9n vel 0 : speaker off  |
   |                                                             |  FF 51 : new tempo            |
   |                                                             |  FF 04, FF 7F, other meta,    |
   +-------------------------------------------------------------|  sysex, Cn: skip by length    |
                                                                 |  FF 2F : speaker off, halt    |
                                                                 +-------------------------------+
```

The first event the player meets is its own code (`FF 04`, 295 bytes). It skips
it by length like any other meta event, which is why the boot code needs no
pointer to "where the notes start".

## Build, play, boot

Needed: `nasm` (with `ndisasm`), `python3` with `mido`, `numpy`, `scipy`,
`pytest`; `qemu-system-i386`, `fluidsynth` with the FluidR3 GM soundfont,
`timidity`; optional `midicsv` (a third, independent MIDI parser used by the
tests).

```
sudo apt-get install nasm qemu-system-x86 fluidsynth fluid-soundfont-gm timidity midicsv
pip install mido numpy scipy pytest
```

| Command | What it does |
|---|---|
| `make` | build `out/beep.mid` and one `out/<name>.mid` per `songs/<name>.txt` |
| `make SONG=songs/x.txt` | build just `out/x.mid`; an ordinary `songs/x.mid` works as a source too |
| `make verify` | `tools/verify.py`: 27 static checks per file (strict MIDI parse, header decode, signature, player limits) |
| `make boot NAME=x` | boot `out/x.mid` in headless QEMU; writes `build/boot/x.floppy.wav` and `.notes.json` |
| `make boot NAME=x DISK=ide` | same, as a hard disk image of exactly the file's size |
| `make compare NAME=x` | boot + FluidSynth render + per-note table of pitch and timing |
| `make render NAME=x` | render the MIDI side with FluidSynth and TiMidity into `build/render/` |
| `make test` | pytest: 74 static tests, 25 QEMU tests (about 2 to 4 minutes, the songs play in real time) |
| `make golden` / `make docs` | regenerate `tests/golden/*.ndisasm` / `docs/layout.svg` |

To just listen: `timidity out/ode_to_joy.mid` or
`fluidsynth /usr/share/sounds/sf2/FluidR3_GM.sf2 out/ode_to_joy.mid`.

To boot it by hand (the tools do this for you, on a copy):

```
cp out/ode_to_joy.mid /tmp/ode.img          # never give QEMU the .mid itself
qemu-system-i386 -drive format=raw,file=/tmp/ode.img \
    -machine pcspk-audiodev=snd0 -audiodev wav,id=snd0,path=/tmp/ode.boot.wav -device gus,audiodev=snd0
```

Replace the `-audiodev wav,...` part with `-audiodev pa,id=snd0` (or `alsa`,
`sdl`) to hear it live. The `-device gus` is only there for WAV recording, see
[QEMU notes](#qemu-notes).

### Writing a song

`songs/*.txt` is a tiny score format (`tools/mkmidi.py --help`):

```
@tempo=132 @gate=0.85          # bpm; fraction of each note that sounds
E4:1 E4:1 F4:1 G4:1 | G4:1 F4:1 E4:1 D4:1 | C4:1 C4:1 D4:1 E4:1 | E4:1.5 D4:0.5 D4:2
@tempo=112 C4:1 R:1 F#4:0.5    # tempo changes anywhere; R = rest; note:beats; C4 = middle C
```

An ordinary `.mid` also works as input: all tracks are merged, the drum
channel is dropped and the highest sounding note wins (the speaker is
monophonic).

## Status per milestone

| | Milestone | Status | How it was verified |
|---|---|---|---|
| M1 | Polyglot shell that beeps once | done | `out/beep.mid` (516 bytes): parsed by mido, midicsv and the strict parser; rendered by FluidSynth and TiMidity; `55 AA` at 510; boots in QEMU and the port trace shows exactly one note, PIT divisor 2711 (440.1 Hz); golden `ndisasm` listing of 0x00 to 0x1A committed and compared in the tests |
| M2 | Player parses the file's own events, plays a scale | done | `out/scale.mid`: 16 of 16 notes on the speaker, every divisor within 0.7 cents of the note in the file, booted both as a floppy and as an IDE disk |
| M3 | Real song, tempo changes, recording matches MIDI render | done | `out/ode_to_joy.mid` (Beethoven, 62 notes, four tempos 132/112/96/80 bpm): speaker WAV and FluidSynth render agree note by note in pitch and onset time; the ritardando shows up on the speaker with the right ratios |
| M4 | Longer songs through an INT 13h load | done | Every player file needs it: `ode_to_joy.mid` is 2 sectors with 40 of 62 notes beyond byte 512; `minuet_in_g.mid` (Petzold, 126 notes) is 6 sectors with 5 sectors read by the boot code. All notes play, up to the last one |
| M5 | Real hardware | **not attempted** | No hardware in this environment. See [Real hardware](#real-hardware-m5-not-done) for what is known and what is likely to break |

Measured in this container with `make compare NAME=...` (times are host
wall-clock times on a shared machine):

| File | Notes played / in file | Pitch, speaker vs file (port trace) | Note starts, speaker vs file (port trace) | Drift at last note | Speaker WAV vs FluidSynth render |
|---|---|---|---|---|---|
| `scale.mid` (6.8 s) | 16 / 16 | max 0.7 cents | median 0.6 ms, max 0.7 ms | −0.012 % | pitch max 6.4 cents; onsets median 2.4 ms, max 7.6 ms |
| `ode_to_joy.mid` (30.8 s) | 62 / 62 | max 0.5 cents | median 1.0 ms, max 2.0 ms | +0.006 % | pitch max 13.2 cents; onsets median 2.8 ms, max 18.8 ms |
| `minuet_in_g.mid` (46.4 s) | 126 / 126 | max 1.4 cents | median 2.2 ms, max 4.2 ms | −0.009 % | pitch max 6.7 cents; onsets median 2.9 ms, max 11.6 ms |

(100 cents = one semitone. FluidSynth attacks were located for 16/16, 61/62
and 125/126 notes. When the machine was busier, single notes were up to
about 50 ms late in some runs, without any accumulation.)

What the three kinds of evidence are:

- **Port trace**: QEMU logs every write to the PIT (ports 0x42/0x43) and the
  speaker gate (0x61) with a timestamp. This gives the exact divisor (pitch)
  and on/off time of every note the boot code played.
- **Speaker WAV**: QEMU's `wav` audio backend attached to the emulated PC
  speaker. Notes are found by silence gaps, pitch by counting zero crossings.
- **MIDI render**: FluidSynth renders the same `.mid` (the generator selects
  GM program 81, square lead). Attacks are located by the steepest rise of the
  level near each expected note, pitch by autocorrelation.

Things that are **not** verified, stated plainly:

- Nothing has run on a physical PC, and nothing was tested on another BIOS or
  emulator (Bochs, 86Box, PCem). Only QEMU 8.2.2 with SeaBIOS.
- Nobody listened to it. All audio checks are numeric.
- QEMU's speaker is an ideal square wave; real speaker acoustics are not
  modelled.
- The per-note timing limits in the tests are loose (95 % of notes within
  25 ms, worst note within 150 ms) because measurements are taken in host
  time on a machine that was running five other builds. Drift is checked
  tightly (0.4 %).

## Design notes: where reality differed from the brief

**Four memory writes, not three.** The brief counts three `add [bx+si],al`
style writes in the header. The two zero bytes of the track length at 0x12 are
a fourth. With SeaBIOS' boot-time registers all four hit byte `0000:0000`, the
low byte of the INT 0 vector. The boot code re-points INT 0 at its own `iret`
first thing.

**The track length must not touch DX.** The low word of the track length is
executed. The brief suggests any register-only `add`/`or`. That is not enough:
the first 5-sector build had track length `0x09EA`, which decodes as
`or dx,bp` and destroys DL, the BIOS boot drive, before the boot code can save
it. The symptom was a song that stopped after the 32 notes of sector 1.
`smf.tracklen_is_inert()` now also requires that DX survives, and a test
cross-checks all 4621 allowed byte pairs against `ndisasm`.

**File sizes come in steps.** The player wants a file of exactly n×512 bytes
(so that a raw disk image of the file is bootable as is, and so that the
sector count can be read from the header: `byte[0x14] >> 1 = n-1`). Then the
track length is n×512−22, its low word is `(2n-1) EA`, and that has to be a
harmless instruction that keeps DX:

```
sectors  track length  decodes as        ok?
   2       03 EA       add bp,dx         yes
   3       05 EA ..    add ax,imm16      no  (3 bytes, derails the decode)
   4       07 / EA     pop es; jmp far   no
   5       09 EA       or dx,bp          no  (clobbers DL)
   6       0B EA       or bp,dx          yes
  10       13 EA       adc bp,dx         yes
  14       1B EA       sbb bp,dx         yes
  18       23 EA       and bp,dx         yes
```

So files are 1, 3, 5, 7 or 9 KiB, padded with a sequencer-specific event. 18
sectors (9216 bytes, roughly 1200 notes) is the limit: the load is a single
INT 13h call, kept within one floppy track.

**The code does not fit in 127 bytes.** The brief's trick (`04 nn` swallows a
one-byte length) needs a code event under 128 bytes; the player is 293. With
a two-byte length `8x yy`, `04 8x` is still `add al,imm8` but `yy` gets
executed. `mkmidi.py` picks the smallest length whose `yy` is harmless: a
one-byte `inc`/`dec`/`push`/`daa`, or a two-byte instruction whose operand
is a "glue" zero placed before the code (`24 00` = `and al,0`, or `7x 00` = a
conditional jump to the next instruction), and re-assembles the code at the
matching address. Here: length 295 = `82 27` (`daa`), two unused bytes at the
end, code at 0x1B. The M1 beep (61 bytes) uses the brief's one-byte form
unchanged, code at 0x1A.

**Timing: no `INT 15h AH=86h`.** The first player waited with the BIOS. That
call counts 1024 Hz RTC interrupts and rounds up, so every wait was about 1 ms
long, and every interrupt QEMU delivered late was lost for good: 0.6 to 3 %
slow depending on how busy the host was. The current player programs PIT
channel 0 as a free-running counter (mode 2) and polls it, keeping a running
32-bit "counts still to wait" that goes negative when an event is late, so
lateness is paid back on the next wait instead of piling up. Measured drift is
now about 0.01 % (the tempo is converted to PIT counts per step once, rounded
to 16 bits). To keep the arithmetic in 16-bit registers the player works in steps
of 16 ticks; the generator snaps all times to that grid (1/192 of a quarter
note). `src/beep.asm` (M1) still uses the BIOS wait, on purpose: it is the
simplest possible payload.

**Supported tempo range** is about 7.2 bpm and up (the tempo must be below
0x800000 µs per quarter for the 32/16-bit division).

## QEMU notes

- **Recorded WAVs lose their rests** unless something keeps the mixer awake.
  QEMU only writes audio while a voice is active, and the PC speaker's voice
  is active only while its gate is on. `tools/qemu_boot.py` attaches an idle
  Gravis Ultrasound to the same audiodev (`-device gus,audiodev=snd0`); its
  always-active silent voice keeps the WAV running.
- **`-icount` was tried and dropped** as a way to get timing that does not
  depend on host load. With `sleep=off` QEMU lost about half of the 1024 Hz
  RTC interrupts (the recording came out 1.92× too long), with `sleep=on` the
  guest clock follows the host clock again.
- **I/O trace**: `-d trace:memory_region_ops_write -msg timestamp=on` logs
  port writes under TCG (`trace:cpu_out` does not).
- The `.mid` files are never opened by QEMU. `qemu_boot.py` copies them to
  `build/boot/*.img` (padded to 1440 KiB for the floppy case) and boots the
  copy; a test checks the SHA-256 of every `out/*.mid` before and after.

## Real hardware (M5, not done)

No physical machine was available, so this is untested. What to expect:

- **Undefined registers.** The four header writes go to `[bx+si]`/`[bx+di]`
  with whatever BX, SI, DI and DS the BIOS leaves. On SeaBIOS that is
  `0000:0000`. On another BIOS it is somewhere else in the first megabyte
  and could hit something that matters.
- **USB sticks booted as floppies**: some BIOSes overwrite a BPB at offsets
  0x0B to 0x3D of the loaded sector, which would destroy `MTrk`, the track
  length and the start of the code. Try "USB-HDD" mode, or a real floppy.
- **CHS read**: the boot code reads sectors 2..n with one INT 13h AH=02h call
  at cylinder 0, head 0, with no retry and no error check. Fine for floppies
  (up to 18 sectors per track) and LBA-translated disks; a real floppy drive
  that is not yet up to speed may fail the first read.
- **8086/8088**: will not work (`push imm16` in the header, `shl r,imm8` in
  the player). 80186 or later.
- **A20, interrupts**: nothing special needed; the BIOS timer tick keeps
  running (channel 0 stays at 18.2 Hz).

Safety: never `dd` one of these files anywhere without checking the target
device twice. Use a dedicated USB stick, and confirm the device path with the
owner of the machine first. Nothing in this directory writes to a device;
`mkmidi.py` refuses `/dev/*` outputs.

## Limits

- Monophonic: one note at a time. Chords in a source `.mid` are reduced to
  their highest note.
- Keys 24 to 107 (C1 to B7); anything outside is moved by octaves.
- Up to 9216 bytes per file, delta times up to 65520 ticks (longer rests are
  split with empty text events).
- The player understands note on/off on any channel, Set Tempo, End of Track,
  and skips every other meta event, sysex, and channel message by its length.
  The generator only emits note on (`9n`, with velocity 0 for note off),
  one Program Change, Set Tempo and padding.
- After End of Track the player turns the speaker off and halts. It does not
  loop.

## Files

```
src/boot.asm            the player (293 bytes), lives in the Instrument Name event
src/beep.asm            M1 payload: one 440 Hz beep (61 bytes)
tools/mkmidi.py         the polyglot linker: score or .mid -> bootable .mid
tools/verify.py         static invariants; --decode prints the header as x86
tools/smf.py            strict SMF parser, VLQ, "is this byte pair harmless x86" rules
tools/qemu_boot.py      boot a copy in headless QEMU, record WAV + port trace
tools/compare.py        port trace vs speaker WAV vs FluidSynth render vs file
tools/layout_svg.py     draws docs/layout.svg from a real output file
songs/                  beep, scale, ode_to_joy (Beethoven), minuet_in_g (Petzold)
out/*.mid               built files, committed (they are the point)
tests/                  pytest; tests/golden/*.ndisasm
```

The melodies are public domain: Beethoven's "Ode to Joy" theme (1824) and the
Minuet in G from the Notebook for Anna Magdalena Bach (Christian Petzold,
c. 1725).
