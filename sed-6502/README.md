# sed 6502

A MOS 6502 written in `sed`. It boots the Apple 1's Woz Monitor, takes
commands from the keyboard, and passes Klaus Dormann's functional test with
every one of its 30.6 million instructions checked against a reference.

```
$ make wozmon
\                                      <- Wozmon's prompt
300: A9 C1 20 EF FF 4C 1F FF           <- you: LDA #'A' / JSR ECHO / JMP GETLINE

0300: 00
300.307                                <- you: show me

0300: A9 C1 20 EF FF 4C 1F FF
300R                                   <- you: run it

0300: A9A                              <- the A at the end is the program's output
```

The running emulator is one file, [`6502.sed`](6502.sed), and one process,
GNU sed. It works under `sed --sandbox`, which refuses the commands that could
run a shell or touch files. Python writes that file (its tables are too long to
type) and tests it, and is not involved when it runs.

## Run it

```
make demo          # a Sierpinski triangle, no download needed
make wozmon        # fetches the ROM, then an interactive prompt (Ctrl-D to leave)
make test          # needs pytest, about 20 s
make klaus         # functional test, 40 windows in lockstep, under a minute
make klaus-full    # all of it, about 40 minutes on 4 cores
make speed
```

By hand, a program is a text file in Wozmon's own syntax, so a listing you
could type into an Apple 1 is already a cartridge:

```
./6502.sed images/sierpinski.woz
./6502.sed build/wozmon.woz images/tty.woz -
printf '0300: A9 05 0A 69 01 4C 05 03\n0300R\n' | ./6502.sed
```

| Line | What it does |
|---|---|
| `FF00: D8 58 A0` | store bytes; a line starting with `:` carries on |
| `0300` | print one byte |
| `0300R`, `R` | run from an address, or from the reset vector |
| `R TTY` | the same, for a real terminal: hides echo you have already seen |
| `p0300c0a00x00y00sFDn0z0v0d0i1t1o0{}\|` | resume from a register line; `t1` traces, `t2` single-steps |
| `Z` | clear memory |

Needs GNU sed (4.9 tested). On a Mac: `make SED=gsed demo`. An ESC typed at the
terminal reaches Wozmon as ESC; lower case is folded to upper.

**The Wozmon ROM is not in this repository.** I found no licence for the 1976
ROM, so `make wozmon` downloads it from a pinned commit of
[jefftranter/6502](https://github.com/jefftranter/6502) and checks its hash.
Your own dump works too: save it as `FF00: ..` lines in `build/wozmon.woz`.

## How it works

sed has two strings and no numbers. One string is the machine's memory, the
other is everything else, and `x` swaps them.

```
 pattern space                                     hold space
 ┌───────────────────────────────────────────┐     ┌──────────────────────────────────┐
 │ 0010 O p0302c0a41xFFy00sFDn0z0v0d0i1t0o1{>}| │  x  │  00:g<16 bytes>h<16 bytes>..v<..> │
 │ └┬─┘ │ └─┬─┘                          │ │ │◄───►│  01:g..  04:g..  FF:g..          │
 │ operand  registers, one letter each    │ │ │     │                                  │
 │      └ tag: which operation this is    │ │ │     │ only pages that were touched     │
 │                  display line so far ──┘ │ │     └──────────────────────────────────┘
 │                       keys not read yet ─┘ │
 └───────────────────────────────────────────┘

 one instruction, LDA $10:

 fetch    p03 ──8 tests──► s/ 03:/&@/            mark the page          (memory side)
          02  ──8 tests──► s/@g..../&%/          mark the byte          (memory side)
 decode   %A5 ──8 tests──► the LDA-zero-page leaf, which pushes tag O
 operand  %..1 ─4 tests──► leaf "1" ──x──► s/^/1/     a digit crosses over as control flow
 read     0010 ─────────── same marking, same crossing
 execute  s/^(..)O(p....c.a)../\2\1/             A := byte
 flags    /a00/ .. /a[89A-F]/
```

- **Tables are trees.** A lookup is a run of `/^[0-7]/{ /^[0-3]/{ ...` tests
  that ends in a leaf holding the literal answer. 256 cases take 8 tests, each
  about 60 ns. The textbook way, a table in the buffer and a back-reference, is
  used once, for the keyboard, where speed does not matter.
- **There is one adder**, 512 leaves for two hex digits and a carry, used per
  digit. Subtract, compare, indexed addresses, branches and left shifts all go
  through it. AND, OR and EOR share a 256-leaf table that gives all three.
- **No variable crosses the swap.** After `x` the other string is out of sight,
  so a digit is carried by *where the script is*: sixteen branches, each of
  which writes its own digit on the other side.
- **Tags are return addresses.** sed cannot call, so the letter behind an
  operand says what to do with it when a shared routine finishes.
- **Reading an empty keyboard reads stdin.** Wozmon polls `$D011` in a loop.
  Here that read runs `N`, which blocks until a line is typed. The loop never
  spins.
- **The next PC is precomputed.** The leaf that knows the low byte of PC writes
  the next three addresses as literals, so PC needs no arithmetic except at the
  end of a page.

### Why the pitch had to change

The idea was "64K of memory lives as hex in the hold space". It can't be one flat
string, or even all present at once. Reading or writing one byte, measured
with sed 4.9:

| Layout | bytes held | literal address | back-reference |
|---|---|---|---|
| flat hex, `.{32767}` counts | 128 K | 23 s, for a byte half-way up | |
| `FF1CEA` per byte | 448 K | 1.7 ms | 61 ms |
| 4,096 tagged rows | 148 K | 0.30 ms | 19 ms |
| 256 tagged pages | 129 K | 0.14 ms | 17 ms |
| **only the rows in use** (36) | 1.3 K | **0.003 ms** | 0.13 ms |

Two rules came out of that. Never use a back-reference on memory, and never
store what has not been touched. Pages appear on first use. When a program uses
more than eight, a `~` fence keeps the recently used ones in front, because a
search costs about 1 ns per character it passes. Tests on the memory side are
phrased so the common case *matches*: a match stops early, a failure scans
everything.

## Speed

Measured with `make speed` on one core of a 2.1 GHz Xeon, GNU sed 4.9:

| Program | Speed |
|---|---|
| Wozmon, dumping memory | 7,000 to 8,500 instructions a second |
| Cold start to the Wozmon prompt | about 0.1 s, half of it compiling the script |
| `300.307` typed, answer on screen | about 0.1 s |
| Functional test (56 pages of memory), traced and compared | about 3,500 instructions a second per core |

| Instruction | Time | | Instruction | Time |
|---|---|---|---|---|
| `NOP` | 11 us | | `ADC #` | 37 us |
| `LDA #` | 13 us | | `STA zp` | 38 us |
| `LDA abs` | 20 us | | `INC zp` | 49 us |
| `LDA zp` | 35 us | | `PHA` | 52 us |
| `LDA abs,X` | 36 us | | `LDA (zp),Y` | 66 us |

These are from a shared virtual machine and move by a third between runs. What
a read costs depends mostly on how far its page is from the front.

A real Apple 1 runs around 300,000 instructions a second, so this is roughly
40 times slower, which you do not notice at a prompt.

## What was tested

| Check | Result |
|---|---|
| [SingleStepTests](https://github.com/SingleStepTests/65x02), one instruction from a random state, registers and memory compared | 1,508,090 vectors, 10,000 per opcode: all but 1 match. The odd one is the JSR case under Limits |
| Klaus Dormann's 6502 functional test, every register line compared with the reference | all 30,646,177 instructions identical, ending at the success address `$3469` |
| Wozmon through a pseudo-terminal: prompt, store, dump, run | passes (`tests/test_terminal.py`) |
| `make test` | 173 tests |

[`tools/ref6502.py`](tools/ref6502.py) is a plain Python 6502 written for this,
and it passes 453,000 of the same vectors (3,000 per opcode). The lockstep runner takes a snapshot of it every
100,000 instructions and hands each stretch to its own sed, so the run
spreads over all cores. 16 vectors per opcode are committed here
under their MIT licence; the functional test is GPL and is downloaded.

## Limits, plainly

- The 151 documented opcodes. An undocumented one stops the machine with a
  message. No cycle counts, no IRQ or NMI input (BRK works).
- `JMP *` and a taken `BNE *` halt, print the registers and exit. Otherwise a
  program ends when its input does.
- Input is by line. A program that polls the keyboard while doing something
  else will stop and wait for you.
- Output appears when a line ends or the program asks for a key, not character by
  character. A prompt without a return gets one.
- `$D010` to `$D013` and their mirrors are the Apple 1's PIA. Everything else is
  RAM, `$FF00` included, so a program can overwrite the monitor.
- JSR reads its whole target before it pushes; the chip reads the high byte
  after. It matters only to a JSR that overwrites itself with its own stack (the
  one vector above).
- Not tried: BSD or BusyBox sed, other GNU sed versions, Apple 1 BASIC.

## Files

```
6502.sed               the emulator (generated, committed so it runs as is)
tools/gen_sed.py       writes it; read this one to understand the script
tools/ref6502.py       the reference 6502
tools/bin2woz.py       binary to memory image
tools/get_*.sh         fetch Wozmon and the functional test
images/                two small programs with source, and the TTY start line
tests/lockstep.py      sed against the reference, in parallel
```

MIT licensed (see the repository root), except `tests/data` (its own notice).
