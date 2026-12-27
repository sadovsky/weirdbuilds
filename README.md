# weirdbuilds

Odd little builds, one directory each. Every directory has its brief in
`CLAUDE.md` and its own `README.md` with build and test instructions.

| Directory | What it is |
|---|---|
| [`bootable-midi/`](bootable-midi/) | A Standard MIDI File that is also an x86 boot sector playing the same song on the PC speaker |
| [`cartridge-wav/`](cartridge-wav/) | A WAV file that is also a Game Boy ROM whose audio is the game's own soundtrack |
| [`echo-creatures/`](echo-creatures/) | A SNES ROM that grows patterns inside its sound chip's echo buffer, seen and heard |
| [`hopfield-boy/`](hopfield-boy/) | A Game Boy ROM where a 144 neuron memory turns your scribble into a sprite it knows |
| [`kernel-metro-map/`](kernel-metro-map/) | Loaded kernel modules drawn as an octilinear transit poster |
| [`nes-coreutils/`](nes-coreutils/) | `cat`, `wc` and `rot13` as NES ROMs that Linux runs in a bash pipeline |
| [`particle-life-nes/`](particle-life-nes/) | Particle Life on a stock NES with a live-editable attraction table |
| [`predator-prey-pids/`](predator-prey-pids/) | A predator-prey ecosystem made of Linux processes under cgroup limits |
| [`save-file-disk/`](save-file-disk/) | A Linux filesystem mounted from 128 NES battery saves, with a cartridge that edits them |
| [`sed-6502/`](sed-6502/) | A 6502 emulator written in sed that runs the Apple 1's Woz Monitor |
| [`snowflake-boy/`](snowflake-boy/) | A Game Boy ROM that grows snowflakes from one rule on a faked hex grid |
| [`tierra-boy/`](tierra-boy/) | Tom Ray's Tierra on a Game Boy, checked against a Python reference |

## Toolchain

Debian/Ubuntu packages: `nasm qemu-system-x86 cc65 timidity fluidsynth fluid-soundfont-gm sox ffmpeg graphviz cmake bison flex libpng-dev midicsv libmgba-dev mgba-sdl`.
RGBDS (0.9.x) is built from source: <https://github.com/gbdev/rgbds>.
Python: `pip install mido pyboy numpy scipy matplotlib networkx click pytest cairosvg py65 cynes`.
LOOM (for `kernel-metro-map`) is built by `kernel-metro-map/scripts/build_loom.sh`.

## License

MIT, see [LICENSE](LICENSE).
