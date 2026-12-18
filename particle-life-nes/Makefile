# Particle Life NES
CA65 ?= ca65
LD65 ?= ld65
PYTHON ?= python3

ROM    = particle-life.nes
SRC    = src/main.s src/nmi.s src/physics.s src/render.s src/ui.s src/tables.s src/defs.inc
GEN    = src/gen/tables.inc src/gen/consts.inc src/gen/chrmap.inc chr/particle.chr build/nametable.bin
TOOLS  = tools/gen_tables.py tools/gen_chr.py tools/plconfig.py

all: $(ROM)

$(GEN) &: $(TOOLS)
	$(PYTHON) tools/gen_tables.py

build/main.o: $(SRC) $(GEN)
	$(CA65) -g -I src -o $@ src/main.s

$(ROM): build/main.o nes.cfg
	$(LD65) -C nes.cfg -o $@ -m build/particle-life.map -Ln build/particle-life.lbl build/main.o

test: $(ROM)
	$(PYTHON) -m pytest -q tests

preview: $(ROM)
	$(PYTHON) tools/refsim.py --preview docs/preview.png

clean:
	rm -rf build $(ROM) src/gen chr/particle.chr

.PHONY: all test preview clean
