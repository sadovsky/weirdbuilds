# NES coreutils -- three ROMs, and nesrun to run them. "make" changes nothing
# outside this directory; ./binfmt.sh is the only thing that can.
CC     ?= cc
CFLAGS ?= -O2 -Wall -Wextra
PYTHON ?= python3
# ODD=2 builds a wc that ignores control and non-ASCII bytes, as GNU 9.4 does
ODD    ?= 0

ROMS = cat.nes rot13.nes wc.nes

all: nesrun $(ROMS)

nesrun: src/nesrun.c src/cpu.h
	$(CC) $(CFLAGS) -o $@ src/nesrun.c

%.nes: src/%.s src/nes.inc src/end.inc tools/asm.py
	$(PYTHON) tools/asm.py -D ODD=$(ODD) $< $@
	chmod +x $@

demo: all
	./nesrun cat.nes < src/cat.s | ./nesrun rot13.nes | ./nesrun wc.nes

test: all
	$(PYTHON) -m pytest -q tests

speed: all
	$(PYTHON) tools/speed.py

clean:
	rm -rf build nesrun

.PHONY: all demo test speed clean
