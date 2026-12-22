"""Whole programs, the monitor syntax, the Apple 1 display, and the "only sed" claim."""
import os
import subprocess
import sys

import pytest

import ref6502
from vectors import ENV, ROOT, SED, run_sed


def path(*parts):
    return os.path.join(ROOT, *parts)


def reference(keys, *files):
    mem = None
    for f in files:
        mem, pc = ref6502.load(f, mem)
    cpu = ref6502.CPU(mem, keys)
    cpu.pc = pc
    try:
        while True:
            cpu.step()
    except ref6502.Halt as why:
        return "".join(cpu.screen), str(why), cpu


def test_script_is_what_the_generator_writes(tmp_path):
    new = tmp_path / "6502.sed"
    subprocess.run([sys.executable, path("tools", "gen_sed.py"), str(new)], check=True,
                   stdout=subprocess.DEVNULL)
    assert new.read_text() == open(path("6502.sed")).read()


def test_only_sed():
    """--sandbox makes sed refuse e, r and w: no shell, no files, just the script."""
    r = subprocess.run([SED, "--sandbox", "-nuEf", path("6502.sed"),
                        path("images", "sierpinski.woz")],
                       capture_output=True, text=True, env=ENV)
    assert r.returncode == 0 and r.stderr == ""
    assert r.stdout.startswith("6502 IN SED\n")


def test_sierpinski_matches_reference():
    f = path("images", "sierpinski.woz")
    screen, why, cpu = reference("", f)
    got = run_sed("", f)
    assert got[:-1] == screen.split("\r")[:-1]
    assert why == "jump to self" and got[-1].startswith("halted: " + cpu.line())
    assert got[-2] == "*" * 16


def test_display_character_set():
    """Every byte value through $D012: 64 glyphs, no lower case, bit 7 ignored."""
    got = run_sed("0300: A9 A7 8D 13 D0 A2 00 8A 8D 12 D0 E8 D0 F9 A9 8D 8D 12 D0 4C 13 03\n"
                  "0300R\n")
    glyphs = "".join(map(chr, range(0x20, 0x60)))
    row = glyphs + glyphs[32:]
    assert got[:3] == ["", row, row]


def test_display_needs_the_control_register():
    """Until bit 2 of $D013 is set, $D012 is the data direction register."""
    got = run_sed("0300: A9 C1 8D 12 D0 A9 8D 8D 12 D0 4C 0A 03\n0300R\n")
    assert len(got) == 1 and got[0].startswith("halted: p030A")


def test_keyboard_lines():
    f = path("images", "reverse.woz")
    got = run_sed("0300R\nhello, sed\n[\\]^_ !&/\n", f)
    assert got == [">", "HELLO, SED", "DES ,OLLEH", ">", "[\\]^_ !&/", "/&! _^]\\[", ">"]


def test_escape_key():
    # poll, read one key, stop with it in A
    got = run_sed("0300: AD 11 D0 10 FB AD 10 D0 4C 08 03\n0300R\n\x1b\n")
    assert "a9B" in got[-1]


@pytest.mark.parametrize("org", ["03FD", "03FE", "03FF", "FFFD", "FFFE", "FFFF"])
def test_fetch_across_a_page(org):
    """LDA $1234 / BRK-free stop, with the instruction split over two pages."""
    a = int(org, 16)
    code = [0xAD, 0x34, 0x12, 0x69, 0x01, 0xD0, 0xFE]
    img = "".join(f"{(a + i) & 0xFFFF:04X}: {b:02X}\n" for i, b in enumerate(code))
    got = run_sed(f"{img}1234: 41\n{org}R\n")
    assert got[-1].startswith("halted: ") and "a42" in got[-1]


def test_self_modifying_code():
    # INC the operand of the LDA that runs next
    got = run_sed("0400: EE 04 04 A9 10 C9 13 D0 F7 F0 FE\n0400R\n")
    assert "a13" in got[-1]


def test_monitor_lines():
    got = run_sed("0010: 01 02\n: 03\n# a comment\n\n0010\n0011\n0012\n0013\nZ\n0010\n")
    assert got == ["01", "02", "03", "00", "00"]


def test_illegal_opcode_stops():
    got = run_sed("0300: EA 02\n0300R\n")
    assert got == ["halted: p0302c0a00x00y00sFDn0z0v0d0i1t0o0 illegal opcode before PC"]


def test_reset_and_brk_vectors():
    got = run_sed("FFFC: 00 03 00 05\n0300: 38 F8 00 EA\n0500: 68 68 68 4C 03 05\nR\n")
    # P pushed with B set, then PC+2; A ends up as the high byte of the return address
    assert got[-1].startswith("halted: p0503c1a03x00y00sFDn0z0v0d1i1")


def test_all_64k_in_use():
    """Sum the first byte of 206 pages: the working set must stay ahead of the fence."""
    fill = "".join(f"{p:02X}00: {p:02X}\n" for p in range(1, 256) if p != 0xD0)
    code = ("0010: 00 00 00 02\n"
            "0420: A0 00 18 B1 12 65 10 85 10 A9 00 65 11 85 11\n"
            ": E6 13 A5 13 C9 D0 D0 EB A5 11 A6 10 D0 FE\n")
    got = run_sed(fill + code + "0420R\n")
    total = sum(range(2, 0xD0))
    assert f"a{total >> 8:02X}x{total & 255:02X}" in got[-1]
