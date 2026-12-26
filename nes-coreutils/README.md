# NES coreutils

`cat`, `wc` and `rot13` as NES cartridges. Linux runs them like any other
program, so they go in a pipeline.

```
$ ./binfmt.sh try                       # a shell where the kernel knows .nes files
$ cat.nes < src/cat.s | rot13.nes | wc.nes
     12      45     285
$ echo 'Uryyb, Jbeyq' | rot13.nes
Hello, World
$ file wc.nes; ls -l wc.nes | cut -d' ' -f5
wc.nes: NES ROM image (iNES): 1x16k PRG, 0x8k CHR [H-mirror]
16400
```

Each `.nes` file is a 16 KB mapper 0 cartridge written in 6502 assembly. All
the copying, counting and printing happens on the emulated CPU. `nesrun` is that
CPU, and two pipes wired to addresses the console does not use.

## Build and run

```
make            # needs a C compiler and Python 3; changes nothing outside this directory
make demo       # the three ROMs in a pipe
make test       # needs pytest, about 5 s
make speed
```

There are three ways to run a ROM:

| Way | What it touches |
|---|---|
| `./nesrun cat.nes < file` | nothing. No kernel feature needed |
| `./binfmt.sh try [command]` | nothing outside: a private namespace, no root, gone when you exit. The ROMs are on the `PATH` in it. Inside, the shell says it is root; it is still you |
| `sudo ./binfmt.sh on` | **the whole machine**, until reboot: every executable `.nes` file now starts `nesrun`. `sudo ./binfmt.sh off` undoes it |

`try` needs Linux 6.7 or later and a system that lets ordinary users make
namespaces (Ubuntu 24.04 restricts that by default). `on` works on any
Linux with `binfmt_misc`. It points at `nesrun` where it is now, so run it again
if you move this directory.

`nesrun -t rom.nes`, or `NESRUN_TIME=1` in the environment, reports the
instructions, the cycles, and how long a real NES would have needed.

## How it works

```
 bash        ./cat.nes < file | ./rot13.nes | ./wc.nes
                                     │
 kernel      the file starts with 4E 45 53 1A ("NES", then a Ctrl-Z),
             so run  nesrun ./rot13.nes  in the same process
                                     │
 nesrun      ┌───────┬───────────────▼────────────────────────────┐
             │ $0000 │ 2 KB of RAM                                │
             │ $2000 │ no picture, no sound                       │
   stdin ───►│ $4020 │ lda STDIN    the next byte                 │
  stdout ◄───│       │ sta STDOUT                                 │
             │ $4021 │ bit STATUS   N: a byte waits  V: it failed │
  stderr ◄───│       │ sta STDERR                                 │
    exit ◄───│ $4022 │ stx EXIT                                   │
             │ $8000 │ the cartridge                              │
             └───────┴────────────────────────────────────────────┘
```

`$4020` is the first address the NES leaves to the cartridge. This is all of
`cat`, apart from its error message:

```
copy:   lda STDIN
        sta STDOUT
main:   bit STATUS      ; blocks until there is a byte or never will be
        bmi copy
        jmp finish
```

- **How a ROM learns that input is over.** Every byte value is data, so the end
  cannot be a byte. Reading `STATUS` waits until the answer is known: a byte is
  there, or none will ever come. `BIT` copies bits 7 and 6 of what it reads
  straight into the N and V flags, so one instruction answers both "more?"
  and "did it fail?" without using a register.
- **How it exits.** It writes a status to `$4022` and jumps to itself, which is
  how a 6502 stops.
- **When output appears.** `nesrun` buffers 64 KB, and empties the buffer
  whenever it is about to wait for input. So `tail -f log | ./rot13.nes` keeps up.
- **`wc` has no "inside a word" flag.** It has two copies of its loop, and which
  one is running is the flag. That is 21 cycles for a letter.
- **Counters are 64 bits.** Printing them means dividing by ten bit by bit,
  because the NES's 6502 is the one with decimal mode removed.

## Speed

`tools/speed.py` on one 2.1 GHz Xeon core, best of three. The file is 63.9 MB
of C headers.

| | nesrun | | a real NES would need | the real tool |
|---|---|---|---|---|
| `cat.nes` | 0.69 s | 93 MB/s | 8.9 minutes | 0.04 s |
| `rot13.nes` | 0.92 s | 70 MB/s | 11.3 minutes | 0.03 s (`tr`) |
| `wc.nes` | 1.42 s | 45 MB/s | 13.7 minutes | 0.78 s |
| all three in a pipe | 1.35 s | 47 MB/s | | 0.64 s |

That is about 350 million instructions a second, near 750 times the console.
Runs on this shared machine differ by a quarter or so. On short input there is
no difference to see: starting `cat.nes` and starting `cat` both take 1.2 ms.

## What was tested

| Check | Result |
|---|---|
| CPU against [SingleStepTests](https://github.com/SingleStepTests/65x02) for the NES: registers, memory, cycle count | 1,510,000 vectors, 10,000 per documented opcode, 0 mismatches |
| Each ROM against GNU `cat`, `wc` and `tr` 9.4, byte for byte, from a pipe and from a file: 23 inputs, among them nothing, every byte, every pair of bytes, sizes around every buffer edge | identical (see the note on `wc` below) |
| `wc.nes` on 4.3 billion empty lines and on 4.35 billion words (8.7 GB), so all three counters pass 32 bits | same as `wc` |
| The 63.9 MB of headers, `wc.nes` against `wc` in a UTF-8 locale | same |
| The same ROMs on another 6502, `../sed-6502/tools/ref6502.py` | same output, same number of instructions |
| Broken pipe, full disk, closed or unreadable input, a terminal's Ctrl-D | same exit status as the real tools |
| `binfmt.sh try` as an ordinary user, and `on` / `off` as root | both ran for real, on Linux 6.18 |

`make test` runs 136 checks in a few seconds: 8 vectors per opcode, all of the
comparisons except the large ones, and `binfmt.sh try` where the system allows it.

## Limits, plainly

- **Standard input only.** No options and no file names. `cat.nes file` says so
  and exits with 2, where the real one would open the file.
- **`wc` on binary data depends on whose `wc` you ask.** Up to 9.4, GNU `wc` in
  the C locale ignores control characters and bytes over `$7F` when it counts
  words. POSIX and GNU 9.5 onwards say anything that is not white space makes a
  word, and so does `wc.nes`. The tests build the variant that matches the `wc`
  they find. `make -B ODD=2 wc.nes` builds the old rule for you. I read the newer
  GNU source but only ran 9.4.
- White space is the six ASCII characters. Unicode spaces do not separate words.
- `wc < file` in GNU makes columns as wide as the file size. `wc.nes` uses the
  number of bytes it read, which differs if the file is in `/proc` or was already
  partly read.
- `cat.nes < f >> f` never ends. GNU `cat` notices and refuses.
- Error messages are shorter: `cat: read error` without the reason.
- `nesrun` has no picture, sound, controllers or interrupts, and only documented
  opcodes. A game gets a message and status 126. In an ordinary emulator these
  ROMs have nothing to read or write and leave a blank screen. That was not tried,
  and neither was a console, a Mac, or any Linux but this one.

## Files

```
cat.nes rot13.nes wc.nes   the ROMs (built, committed so they run as they are)
src/*.s src/*.inc          their source
src/nesrun.c src/cpu.h     the console without a television, and its CPU
binfmt.sh                  try, on, off, status
tools/asm.py               a small 6502 assembler, in ca65's style
tools/speed.py             the table above
tests/                     pytest, and vectors.py for all 1.5 million vectors
```

MIT licensed (see the repository root), except `tests/data` (its own notice).
No other third-party code: the CPU and the assembler were written for this.
