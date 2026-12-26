# Echo creatures: the build needs Python 3 only. Tests need numpy, pytest and the emulator cores.
PYTHON ?= python3
ROM = echo-creatures.sfc

$(ROM): $(wildcard src/*) tools/build.py tools/asm.py tools/gfx.py
	$(PYTHON) tools/build.py $@

# One pytest per emulator, side by side: 2 to 3 minutes
test: $(ROM)
	@$(PYTHON) -m pytest -q tests -k "bsnes and species" & a=$$!; \
	 $(PYTHON) -m pytest -q tests -k "bsnes and not species" & b=$$!; \
	 $(PYTHON) -m pytest -q tests -k "not bsnes" & c=$$!; \
	 wait $$a && wait $$b && wait $$c

shot: $(ROM)
	mkdir -p build
	$(PYTHON) tools/snesrun.py $(ROM) --frames 900 --shot build/shot.png --wav build/sound.wav

docs: $(ROM)
	$(PYTHON) tools/mkdocs.py

clean:
	rm -rf build

.PHONY: test shot docs clean
