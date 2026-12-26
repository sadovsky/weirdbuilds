# NES coreutils

> Brief and design notes. The build exists: read this before changing it. The `.nes` files are built and committed, so after editing `src/`, run `make`, then `make test`.

## Goal

Write `cat`, `wc` and `rot13` as NES ROMs and pipe them together in bash. Linux's `binfmt_misc` spots the NES magic bytes and launches a headless emulator that maps stdin and stdout to spare 6502 addresses.

## Feasibility: what was open and how it was settled

| Question | Answer | Design consequence |
|---|---|---|
| Which addresses are spare? | `$4018-$401F` are APU test registers. From `$4020` on, the bus belongs to the cartridge, and mapper 0 leaves it empty up to `$8000`. | Ports at `$4020-$4022`. |
| How does a ROM see the end of input? | Not in the data: all 256 values are legal. | A status port whose read blocks. Bit 7 and bit 6 land in N and V through `BIT`. |
| How does it exit? | A 6502 has no exit. | Status to `$4022`, then `JMP *`, which the core reports as a loop. |
| Does `binfmt_misc` need root? | Machine-wide, yes. Since Linux 6.7 a user namespace can mount its own. | `binfmt.sh try` is the default to suggest. `on` is explicit, says what it changes, and has `off`. |
| Will it swallow real games? | Yes: the magic is in every `.nes` file. | ROMs for us carry `STDIO` at `$FFF0`. Anything else exits 126 with a message. |
| 16-bit counts overflow at 64 KB | 64-bit counters cost nothing extra: the low byte of the byte count is Y, the carry is rare. | Y is reserved in the counting loop. |
| Decimal output | The 2A03 has no decimal mode. | Shift-and-subtract division by ten. |
| Which `wc`? | GNU up to 9.4 skips unprintable bytes when counting words in the C locale. 9.5 onwards and POSIX do not. | `ODD` in `wc.s`: 0 is the default, 2 the old rule. |
| Toolchain | One assembler and one C file are enough. | `tools/asm.py`, so there is nothing to install. The source sticks to ca65's instruction syntax, but the header is in the image, not in segments. |

## Conventions

- **Reach the ports with plain absolute instructions.** The core makes no dummy reads. A real 2A03 reads twice in `INC $4020` or a page-crossing `LDA ($xx),Y`, which would eat a byte.
- `STATUS` may be read again after the end. It never blocks twice, so Ctrl-D counts once.
- The bus macros in `cpu.h` may evaluate their address more than once: no `pc++` inside them.
- `nesrun` flushes before it waits. Keep that, or interactive pipes stall.
- Tables are page aligned, so `lda table,x` is always 4 cycles.
- `$4021` read with bit 5 (plain file) exists only so that `wc` can choose its column width.

## Milestones

1. CPU against the vectors, cycles included. Done.
2. Three ROMs, equal to the real tools byte for byte. Done.
3. Edges: closed descriptors, broken pipes, full disks, terminals. Done.
4. `binfmt_misc`, private and machine-wide. Done.

## Testing

- `make test` for everything small.
- `python3 tests/vectors.py path/to/65x02/nes6502/v1` runs all vectors from a checkout (1.1 GB, about 10 s on 4 cores). Do this after any change to `cpu.h`.
- Counters past 32 bits take minutes: `yes a | head -c 8700000000 | tee >(wc >&2) | ./nesrun wc.nes`.

## Safety notes

- Nothing in the Makefile or the tests registers anything on the machine. Keep it that way: only `binfmt.sh on` may, and only a person runs it.
- `binfmt_misc` belongs to the kernel, so `on` inside a privileged container reaches the host.

## Stretch ideas

- File names: a port that opens the next argument, so that `wc.nes a b` prints totals.
- `tee`, `head`, `yes`, `sort` of whatever fits in 2 KB.
- Real hardware: the same three ports on a cartridge with a USB serial chip. At 15 cycles a byte `cat` would do 119 KB a second.
- A line on the screen when the ports are missing, for people who open it in an emulator.
