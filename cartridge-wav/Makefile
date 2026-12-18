# Cartridge WAV - one file, two lives.
#
#   make rom      banks 0-1 (32 KB) assembled, linked, logo written by rgbfix
#   make silent   pass 1: full-size polyglot with a silent data chunk
#   make capture  run pass 1 headless in PyBoy, record its soundtrack
#   make wav      pass 2: splice the recording into banks 2+  -> out/game.wav
#   make verify   check every invariant on out/game.wav
#   make m1       milestone-1 artefact (64 KB, halt loop + 440 Hz tone)
#   make test     pytest (builds everything first)

PY      ?= python3
RGBASM  ?= rgbasm
RGBLINK ?= rgblink
RGBFIX  ?= rgbfix

SIZE    ?= 0x100000     # 1 MB total -> (1 MB - 32 KB) / 22050 Hz = 46.07 s of audio
RATE    ?= 22050
M1_SIZE := 0x10000      # 64 KB -> 32768 samples = 1.49 s

B := build
O := out
FIXFLAGS := -v -j -m 0x19 -r 0x00 -n 0 -l 0x33 -k HB -p 0xFF

GAME_SRC := src/riff.asm src/vectors.asm src/header.asm src/main.asm src/music/driver.asm src/music/song.asm
M1_SRC   := src/riff.asm src/vectors.asm src/header.asm src/m1.asm
INCS     := src/hw.inc $(B)/freq.inc $(B)/font.2bpp

GAME_OBJ := $(patsubst src/%.asm,$(B)/game/%.o,$(GAME_SRC))
M1_OBJ   := $(patsubst src/%.asm,$(B)/m1/%.o,$(M1_SRC))

.PHONY: all rom silent capture wav verify m1 test mgba sameboy clean
all: wav m1

$(B)/freq.inc $(B)/font.2bpp &: tools/gen_assets.py
	$(PY) tools/gen_assets.py $(B)

$(B)/game/%.o: src/%.asm $(INCS)
	@mkdir -p $(dir $@)
	$(RGBASM) -Wall -I src -I $(B) -o $@ $<

$(B)/m1/%.o: src/%.asm $(INCS)
	@mkdir -p $(dir $@)
	$(RGBASM) -Wall -I src -I $(B) -o $@ $<

# ---- banks 0-1 ------------------------------------------------------------
$(B)/game.gb: $(GAME_OBJ)
	$(RGBLINK) -p 0xFF -n $(B)/game.sym -m $(B)/game.map -o $@ $^
	$(RGBFIX) $(FIXFLAGS) -t CARTWAV $@

$(B)/m1.gb: $(M1_OBJ)
	$(RGBLINK) -p 0xFF -n $(B)/m1.sym -o $@ $^
	$(RGBFIX) $(FIXFLAGS) -t CARTWAV-M1 $@

rom: $(B)/game.gb

# ---- pass 1: silent polyglot ----------------------------------------------
$(B)/silent.wav: $(B)/game.gb tools/polyglot.py
	$(PY) tools/polyglot.py build $< -o $@ --size $(SIZE) --rate $(RATE) --silent
silent: $(B)/silent.wav

# ---- capture: the game records its own soundtrack ---------------------------
$(B)/capture.u8: $(B)/silent.wav tools/capture.py
	$(PY) tools/capture.py $< -o $@ --rate $(RATE)
capture: $(B)/capture.u8

# ---- pass 2: splice ---------------------------------------------------------
$(O)/game.wav: $(B)/game.gb $(B)/capture.u8 tools/polyglot.py
	$(PY) tools/polyglot.py build $< -o $@ --size $(SIZE) --rate $(RATE) --pcm $(B)/capture.u8
wav: $(O)/game.wav

verify: $(O)/game.wav $(B)/silent.wav
	$(PY) tools/verify.py $(O)/game.wav --silent $(B)/silent.wav --sym $(B)/game.sym --self-capture

# ---- milestone 1 --------------------------------------------------------------
$(O)/m1.wav: $(B)/m1.gb tools/polyglot.py
	$(PY) tools/polyglot.py build $< -o $@ --size $(M1_SIZE) --rate $(RATE) --tone 440
m1: $(O)/m1.wav
	$(PY) tools/verify.py $(O)/m1.wav --sym $(B)/m1.sym

# ---- optional second emulator (needs libmgba-dev) -----------------------------
$(B)/mgba_check: tools/mgba_check.c
	@mkdir -p $(B)
	$(CC) -O1 -o $@ $< -lmgba
mgba: $(B)/mgba_check $(O)/game.wav $(O)/m1.wav
	$(PY) tools/mgba_run.py $(B)/mgba_check $(O)/m1.wav $(B)/m1.sym
	$(PY) tools/mgba_run.py $(B)/mgba_check $(O)/game.wav $(B)/game.sym

# ---- optional third emulator: make sameboy SAMEBOY_TESTER=/path/to/sameboy_tester
sameboy: $(O)/game.wav $(O)/m1.wav
	$(PY) tools/sameboy_run.py $(SAMEBOY_TESTER) $(O)/m1.wav blank
	$(PY) tools/sameboy_run.py $(SAMEBOY_TESTER) $(O)/game.wav title

test: all
	$(PY) -m pytest -q tests

clean:
	rm -rf $(B) $(O)
