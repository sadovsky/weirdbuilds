CC      ?= gcc
CFLAGS  ?= -std=c17 -O2 -g -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wno-sign-conversion -Wno-format-truncation
# Compile-time population cap (Safety 2). Override: make MAX_POP=500
MAX_POP ?= 200
CPPFLAGS += -D_GNU_SOURCE -DECO_MAX_POP=$(MAX_POP) -Isrc
LDLIBS  = -lm

OBJ = build/cg.o build/params.o build/rabbit.o build/fox.o

all: build/eco

build/%.o: src/%.c src/cg.h src/common.h | build
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

build/eco: build/eco.o $(OBJ)
	$(CC) $(CFLAGS) $^ $(LDLIBS) -o $@

build/test_cg: tests/test_cg.c $(OBJ) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $^ $(LDLIBS) -o $@

build/test_strike: tests/test_strike.c $(OBJ) | build
	$(CC) $(CPPFLAGS) $(CFLAGS) $^ $(LDLIBS) -o $@

build:
	mkdir -p build

# Unit tests: no forks beyond two sleeping children, no cgroups needed.
test: build/eco build/test_cg build/test_strike
	./build/test_cg
	./build/test_strike
	python3 -m pytest -q tests

plots:
	python3 -m model.rm --out plots

clean:
	rm -rf build

.PHONY: all test plots clean
