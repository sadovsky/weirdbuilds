# sed 6502

> Brief and design notes. The build exists: read this before changing it. `6502.sed` is generated, so edit `tools/gen_sed.py`, run `make`, then `make test`.

## Goal

A 6502 emulator where the running machine is only `sed`: 64K of memory in the hold space, arithmetic as lookup tables in substitutions, slow but real, running the Woz Monitor at an interactive prompt.

## Feasibility: what works and what had to change

| Question | Answer | Design consequence |
|---|---|---|
| Can 64K live as one hex string? | No. `.{n}` stops at 32,767, and chaining two of them to reach the middle took 23 s for one byte. | Tagged pages, ` FF:g<16 bytes>h<16 bytes>...`, with row letters `g` to `v`. |
| Can an address held in a variable pick the byte? | Only with a back-reference, and those cost 17 ms on 128 KB, 0.13 ms on 1.3 KB. | **No back-references on memory.** Branch on the address digits to a leaf with a literal regex. |
| Is all of memory needed? | No. Cost grows with the bytes held, about 1 ns per character passed. | Pages appear on first touch. Past eight pages, a `~` fence keeps recent ones in front. |
| How does a value get from memory to the registers? | `G` and a cut works but scans all of memory. | Carry each digit as control flow: 16 leaves, each does `x;s/^/D/;x`. |
| Arithmetic? | Two digits and a carry is 512 cases, 9 tests deep. | One adder for ADC, SBC, compares, indexing, branches and left shifts. Decimal mode adds a correction between digits. |
| Interactive keys? | sed reads lines. `N` blocks until one arrives. | A read of `$D011` with nothing queued runs `N`. Wozmon's polling loop needs no change. |
| Output without a newline? | sed always ends a line. | Buffer the display line; print on CR, or before blocking for input. |
| POSIX sed? | The script uses `\U`, `\n` in classes, `t label` inside blocks and `env -S`. | GNU sed only. `LC_ALL=C` is required: `[ -_]` is a byte range. |
| Is a generator still "entirely in sed"? | The generator only unrolls tables. The script runs alone, also under `--sandbox`. | Commit `6502.sed`. A test checks that it matches the generator. |

## Conventions inside the script

- **Register line:** `<operands><tags>p<PC>c<C>a<A>x<X>y<Y>s<S>n.z.v.d.i.t.o.{<display>}<echo>|<keys>`. Registers are lower-case letters, digits are upper-case hex, so `/a00/` can only mean A.
- **Display and key text is hostile.** It can hold any of space to `_`. Tests on the register line must not look for bare punctuation. (`/=/` once did, and `=` on the display broke fetch.)
- **Memory marks:** `@` after the page tag, `%` before the byte. Whoever sets them removes them. `#` is a page waiting to be filled, `~` the fence.
- **Tags:** `G` to `Z` and some lower case. Never `A` to `F` straight after an address: an address followed by hex is a write. Tags are per routine, so check `ret`, `add3`, `inc3`, `inc16d` and `st3` before reusing one.
- **Page-end fetch** (PC low byte FD to FF) reads three bytes one at a time and parks them in front of memory as `%<bytes>`. An `=` after the `o` field says to remove them.
- **On the memory side, phrase tests so the usual case matches.** A failing regex scans the whole buffer.
- Captures cost about 40 ns per character spanned. Keep spans short, use `&` where possible.

## Milestones

1. Memory and tables measured in isolation. Done.
2. All 151 opcodes against single-step vectors, decimal mode included. Done.
3. Wozmon prompt, store, dump, run, through a pseudo-terminal. Done.
4. Functional test in lockstep with a reference. Done.

## Testing

- `make test` runs the committed vectors, small programs, display and keyboard, page-crossing fetches and a terminal session (that last one needs `make build/wozmon.woz` once).
- `python3 tests/vectors.py path/to/65x02/6502/v1` runs all vectors from a checkout (590 MB).
- `make klaus` after any change to memory, fetch or the fence. `make klaus-full` before trusting a change to the ALU or flags.

## Safety notes

- Do not commit the Wozmon ROM or its listing (no licence found), or the functional test (GPL-3.0). Both are fetched into `build/`.
- Nothing here needs network access at run time.

## Stretch ideas

- A cache of the current 16-byte code row in the register line, so that straight-line code stops searching memory. Writes to that row must drop it. Probably the largest speedup left.
- Apple 1 Integer BASIC. It uses the `$D0F2` mirror, which is decoded, but has not been tried.
- Undocumented opcodes. The vectors already cover them.
- Character-by-character display: print the partial line again after `ESC [A` each time.
- The generator, in sed.
