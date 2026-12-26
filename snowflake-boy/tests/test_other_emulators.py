"""The same checks in SameBoy and mGBA, when `make sameboy` / `make mgba` has
built the dump programs.  SameBoy models the lines and the video memory lock
most closely, so a write that came too late would show up there."""
import os
import subprocess

import pytest

import snow_ref
from expect import cell_bytes, picture, same_picture, shades, view
from harness import ROOT, patched, symbols

SAMEBOY = os.environ.get("SAMEBOY", "")
GENS = {1: [1, 3, 9, 10, 19, 20, 31], 0x02A: [5, 14, 28]}
SIZES = (4096, 8192, 160 * 144 * 3)


@pytest.mark.parametrize("mask", GENS)
@pytest.mark.parametrize("model", ["dmg", "cgb"])
@pytest.mark.parametrize("emulator", ["sameboy", "mgba"])
def test_cells_and_picture(emulator, model, mask, tmp_path):
    prog = os.path.join(ROOT, "build", "dump_" + emulator)
    if not os.path.exists(prog):
        pytest.skip(f"not built (make {emulator})")
    rom, out = tmp_path / "s.gb", tmp_path / "out"
    rom.write_bytes(patched(mask=mask, delay=8))
    boot = "-"
    if emulator == "sameboy":
        boot = os.path.join(SAMEBOY, "build", "bin", "BootROMs", model + "_boot.bin")
    subprocess.run([prog, rom, model, boot, hex(symbols()["hDrawn"]), out, *map(str, GENS[mask])],
                   check=True, timeout=120)
    data = out.read_bytes()
    all_gens = snow_ref.grow(mask)
    for i, g in enumerate(GENS[mask]):
        at = i * sum(SIZES)
        gens = all_gens[:g + 1]
        assert data[at:at + 4096] == cell_bytes(gens), f"cells, generation {g}"
        rgb = data[at + sum(SIZES[:2]):at + sum(SIZES)]
        assert (len({rgb[j] - rgb[j + 2] for j in range(0, len(rgb), 3)}) == 1) == (model == "dmg")
        want = picture(gens, view(g + snow_ref.crystal(mask)[1]))
        assert same_picture(shades(rgb, model == "cgb"), want) == [], f"picture, generation {g}"
