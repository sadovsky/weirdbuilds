# Bootable MIDI - one file, a Standard MIDI File and an x86 boot sector.
#
#   make                       build every song in songs/ plus the M1 beep shell
#   make SONG=songs/x.txt      build just out/x.mid   (songs/x.mid works too)
#   make verify                static checks on everything in out/
#   make boot NAME=ode_to_joy  boot out/ode_to_joy.mid in QEMU (headless), record it
#   make compare NAME=...      boot + FluidSynth render + note-by-note comparison
#   make render NAME=...       render the MIDI side with FluidSynth and TiMidity
#   make test                  pytest (static tests + QEMU boots, ~1.5 min)
#   make golden                regenerate tests/golden/*.ndisasm
#   make docs                  regenerate docs/layout.svg (byte map of a real output file)
#
# Nothing here writes to a device: QEMU boots copies under build/boot/.

PY      ?= python3
SCORES  := $(filter-out songs/beep.txt,$(wildcard songs/*.txt))
NAMES   := $(basename $(notdir $(SCORES)))
OUTS    := $(NAMES:%=out/%.mid)
TOOLS   := tools/mkmidi.py tools/smf.py
NAME    ?= ode_to_joy
DISK    ?= floppy
SF2     ?= /usr/share/sounds/sf2/FluidR3_GM.sf2

ifdef SONG
all: out/$(basename $(notdir $(SONG))).mid
else
all: out/beep.mid $(OUTS)
endif

# milestone 1 shell: tiny beep blob, smallest harmless track length (516 bytes)
out/beep.mid: songs/beep.txt src/beep.asm $(TOOLS)
	$(PY) tools/mkmidi.py $< --asm src/beep.asm --tight -o $@

out/%.mid: songs/%.txt src/boot.asm $(TOOLS)
	$(PY) tools/mkmidi.py $< -o $@

out/%.mid: songs/%.mid src/boot.asm $(TOOLS)
	$(PY) tools/mkmidi.py $< -o $@

verify: all
	$(PY) tools/verify.py --shell out/beep.mid
	$(PY) tools/verify.py $(OUTS)

golden: all
	$(PY) tools/verify.py --decode out/beep.mid  > tests/golden/beep_header.ndisasm
	$(PY) tools/verify.py --decode out/scale.mid > tests/golden/player_header.ndisasm

boot: all
	$(PY) tools/qemu_boot.py out/$(NAME).mid --disk $(DISK)

compare: all
	$(PY) tools/compare.py out/$(NAME).mid --disk $(DISK) -v

render: all
	mkdir -p build/render
	fluidsynth -ni -q -F build/render/$(NAME).fluidsynth.wav $(SF2) out/$(NAME).mid
	timidity out/$(NAME).mid -Ow -o build/render/$(NAME).timidity.wav

test: all
	$(PY) -m pytest tests -q

docs: all
	$(PY) tools/layout_svg.py out/ode_to_joy.mid -o docs/layout.svg

clean:
	rm -rf build

.PHONY: all verify golden boot compare render test docs clean
