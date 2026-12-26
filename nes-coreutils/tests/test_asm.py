import os

import pytest
from asm import OPS, AsmError, assemble
from conftest import ROOT, TOOLS


def test_the_151_documented_opcodes_once_each():
    codes = [c for modes in OPS.values() for c in modes.values()]
    assert len(codes) == len(set(codes)) == 151


@pytest.mark.parametrize("tool", TOOLS)
def test_committed_rom_is_what_the_source_says(tool):
    image, names, _ = assemble(os.path.join(ROOT, "src", tool + ".s"))
    with open(os.path.join(ROOT, tool + ".nes"), "rb") as f:
        assert f.read() == image
    assert len(image) == 16 + 16384
    assert image[:6] == b"NES\x1a\x01\x00"
    assert image[-4:-2] == names["reset"].to_bytes(2, "little")


def asm(tmp_path, text):
    p = tmp_path / "t.s"
    p.write_text(".org $8000\n" + text)
    return assemble(str(p))[0].hex(" ")


def test_small_programs(tmp_path):
    assert asm(tmp_path, "z = $10\nlda z\nlda z+1,x\nlda z,y\nlda ($20),y\nlda ($20,x)") \
        == "a5 10 b5 11 b9 10 00 b1 20 a1 20"
    assert asm(tmp_path, "a1: jmp b1\n@l: bne @l\nb1: beq @l\n@l: lda #<b1\nldx #>b1") \
        == "4c 05 80 d0 fe f0 00 a9 05 a2 80"
    assert asm(tmp_path, ".byte \"a;b\", ';', ',', 2*3+1 ; note\n.word *, 5\nasl a\nasl") \
        == "61 3b 62 3b 2c 07 06 80 05 00 0a 0a"


@pytest.mark.parametrize("text", ["foo", "lda #256", "lda nowhere", "sta #1", "x: x: rts",
                                  "beq far\n.res 200\nfar: rts", ".byte 1+", ".org $7000"])
def test_mistakes_are_reported(tmp_path, text):
    with pytest.raises(AsmError):
        asm(tmp_path, text)
