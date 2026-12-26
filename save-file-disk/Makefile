# Save file disk -- the tool is ./savefs, a single script; nothing has to be built to use it
CA65   ?= ca65
LD65   ?= ld65
PYTHON ?= python3
BUILD  ?= build
ROM    ?= rom/editor.nes

all: $(ROM)

$(ROM): rom/editor.s rom/nes.cfg rom/gen_chr.py
	mkdir -p $(BUILD)
	$(PYTHON) rom/gen_chr.py $(BUILD)/editor.chr
	$(CA65) --bin-include-dir $(BUILD) -o $(BUILD)/editor.o rom/editor.s
	$(LD65) -C rom/nes.cfg -o $@ $(BUILD)/editor.o

# No root needed: the saves, damage and repair, and the NES editor.
test:
	$(PYTHON) -m unittest discover -s tests -p 'test_files.py'

# The real loop devices, device mapper and mounts, as root in a throwaway virtual machine.
# ONLY='-k shuffled' picks tests.
test-vm:
	tools/vm.sh '$(PYTHON) -m unittest -v $(ONLY) tests/test_mount.py'

# The same on this computer.
test-root:
	sudo $(PYTHON) -m unittest -v tests/test_mount.py

clean:
	rm -rf build

.PHONY: all test test-vm test-root clean
