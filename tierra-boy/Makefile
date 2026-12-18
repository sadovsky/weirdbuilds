# Tierra Boy -- build with RGBDS (tested with 0.9.1)
RGBASM  ?= rgbasm
RGBLINK ?= rgblink
RGBFIX  ?= rgbfix
PYTHON  ?= python3

ROM := build/tierra.gbc
SRC := $(wildcard src/*.asm) src/defs.inc

all: $(ROM)

build/ancestor.inc: src/ancestor.tierra tools/asm_tierra.py
	@mkdir -p build
	$(PYTHON) tools/asm_tierra.py inc $< $@

build/font.inc: tools/mkfont.py
	@mkdir -p build
	$(PYTHON) tools/mkfont.py $@

build/tierra.o: $(SRC) build/ancestor.inc build/font.inc
	$(RGBASM) -Wall -I src -I build -o $@ src/main.asm

# rgbfix writes the Nintendo logo, header checksum and global checksum, so
# no logo bytes are kept in this repository and the ROM is not committed.
$(ROM): build/tierra.o
	$(RGBLINK) -n build/tierra.sym -m build/tierra.map -o $@ $<
	$(RGBFIX) -v -c -m 0x1B -r 0x03 -t TIERRABOY -p 0xFF $@

test: $(ROM)
	$(PYTHON) -m pytest -q tests

screenshots: $(ROM)
	$(PYTHON) tools/screenshots.py

clean:
	rm -rf build

.PHONY: all test screenshots clean
