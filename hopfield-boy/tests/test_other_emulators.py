"""The same checks in SameBoy and mGBA, when `make sameboy` / `make mgba` has
built the dump programs.  SameBoy models the lines and the video memory lock
most closely, so a write that came too late would show up there."""
import os
import subprocess

import pytest

import hopfield_ref as ref
from expect import mismatches, picture
from harness import ROOT, patched, symbols
from test_screen import CASES

SAMEBOY = os.environ.get("SAMEBOY", "")


@pytest.mark.parametrize("name", ["HEART", "KEY", "BOAT", "CROWN", "ROCKET", "noise"])
@pytest.mark.parametrize("model", ["dmg", "cgb"])
@pytest.mark.parametrize("emulator", ["sameboy", "mgba"])
def test_flips_and_picture(emulator, model, name, tmp_path):
    prog = os.path.join(ROOT, "build", "dump_" + emulator)
    if not os.path.exists(prog):
        pytest.skip(f"not built (make {emulator})")
    rom, out = tmp_path / "h.gb", tmp_path / "out"
    rom.write_bytes(patched(drawing=CASES[name], speed=2))
    boot = "-"
    if emulator == "sameboy":
        boot = os.path.join(SAMEBOY, "build", "bin", "BootROMs", model + "_boot.bin")
    s = symbols()
    subprocess.run([prog, rom, model, boot, hex(s["hMode"]), hex(s["hSteps"]), out], check=True, timeout=120)
    data = out.read_bytes()
    end, order, energies = ref.recall(CASES[name])
    ram, steps, rgb = data[:0x500], data[0x500], data[0x501:]
    assert list(ram[:144]) == list(end)
    assert list(ram[0x400:0x400 + steps]) == order
    assert (len({rgb[j] - rgb[j + 2] for j in range(0, len(rgb), 3)}) == 1) == (model == "dmg")
    assert mismatches(rgb, picture(end, energies, ref.which(end)), model == "cgb") == []
