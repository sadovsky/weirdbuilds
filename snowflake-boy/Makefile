# Snowflake Boy -- build with RGBDS (tested with 0.9.1)
RGBASM  ?= rgbasm
RGBLINK ?= rgblink
RGBFIX  ?= rgbfix
PYTHON  ?= python3

ROM := build/snowflake.gb
SRC := $(wildcard src/*.asm) src/defs.inc

all: $(ROM)

build/tables.inc: tools/gen_tables.py tools/snow_ref.py
	@mkdir -p build
	$(PYTHON) tools/gen_tables.py $@

build/snowflake.o: $(SRC) build/tables.inc
	$(RGBASM) -Wall -I src -I build -o $@ src/main.asm

# rgbfix writes the Nintendo logo, header checksum and global checksum, so
# no logo bytes are kept in this repository and the ROM is not committed.
$(ROM): build/snowflake.o
	$(RGBLINK) -d -p 0xFF -n build/snowflake.sym -m build/snowflake.map -o $@ $<
	$(RGBFIX) -v -c -m 0x00 -t SNOWFLAKEBOY -p 0xFF $@

test: $(ROM)
	$(PYTHON) -m pytest -q tests

screenshots: $(ROM)
	$(PYTHON) tools/screenshots.py

# ---- optional second and third emulator, picked up by `make test` ----------
# mGBA needs libmgba-dev.
mgba: build/dump_mgba
build/dump_mgba: tools/emu_dump.c
	@mkdir -p build
	$(CC) -O1 -o $@ $< -lmgba

# SameBoy (https://github.com/LIJI32/SameBoy) needs clang and a checkout in which
# `make lib bootroms CONF=release` has run:  make sameboy test SAMEBOY=/path/to/SameBoy
export SAMEBOY
sameboy: build/dump_sameboy
build/dump_sameboy: tools/emu_dump.c
	@mkdir -p build
	clang -O1 -DUSE_SAMEBOY -DGB_INTERNAL -I$(SAMEBOY)/Core -o $@ $< $(SAMEBOY)/build/lib/libsameboy.a -lm

clean:
	rm -rf build

.PHONY: all test screenshots mgba sameboy clean
