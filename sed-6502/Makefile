# sed 6502 -- the emulator is 6502.sed; everything else here builds or tests it
SED    ?= sed
PYTHON ?= python3
export SED

RUN = LC_ALL=C $(SED) -nuEf 6502.sed

all: 6502.sed

6502.sed: tools/gen_sed.py
	$(PYTHON) tools/gen_sed.py $@
	chmod +x $@

demo: 6502.sed
	$(RUN) images/sierpinski.woz

# An interactive Wozmon prompt. The ROM is not in this repository: it is fetched.
wozmon: 6502.sed build/wozmon.woz
	$(RUN) build/wozmon.woz images/tty.woz -

build/wozmon.woz: tools/get_wozmon.sh
	sh tools/get_wozmon.sh $@

test: 6502.sed
	$(PYTHON) -m pytest -q tests

# Klaus Dormann's functional test, in lockstep with the reference.
# klaus: 40 windows, under a minute. klaus-full: all 30.6 M instructions.
build/klaus.woz: tools/get_klaus.sh tools/bin2woz.py
	PYTHON=$(PYTHON) sh tools/get_klaus.sh $@

klaus: 6502.sed build/klaus.woz
	$(PYTHON) tests/lockstep.py build/klaus.woz --sample 40

klaus-full: 6502.sed build/klaus.woz
	$(PYTHON) tests/lockstep.py build/klaus.woz

speed: 6502.sed
	$(PYTHON) tools/measure.py

clean:
	rm -rf build

.PHONY: all demo wozmon test klaus klaus-full speed clean
