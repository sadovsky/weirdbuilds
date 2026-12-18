"""Milestones 6 and 7: the controller, the inspector, saving to cartridge
RAM and reading the save back on a PC."""
import io
import os
import subprocess
import sys

import pytest

import analyze
from harness import ROOT, Machine
from tierra_ref import Tierra


def window_text(m, row):
    return "".join(chr(b + 32) for b in m.pb.memory[0x9C00 + 32 * row:0x9C00 + 32 * row + 20])


def flag(m, name):
    return m.pb.memory[m.sym[name]]


@pytest.fixture(params=["cgb", "dmg"])
def game(request):
    """A game started from the title screen with the Start button."""
    m = Machine(cgb=request.param == "cgb", auto=False)
    m.tick(150)
    assert flag(m, "hMode") == 1 and "TIERRA BOY" in window_text(m, 3)
    assert m.total() == 0
    m.press("start")
    m.tick(30)
    yield m
    m.close()


def test_title_start_seeds_and_runs(game):
    m = game
    assert flag(m, "hMode") == 0 and m.total() > 0
    assert flag(m, "wMutOn") == 2                      # Ray's rate by default
    assert m.vm()[0:2] != b"\x00\x00"                  # PRNG seeded (never zero)


def test_a_pauses_b_single_steps_a_resumes(game):
    m = game
    m.press("a")
    assert flag(m, "hPaused") == 1
    t0 = m.total()
    m.tick(20)
    assert m.total() == t0                             # really stopped
    for i in range(1, 4):
        m.press("b")
        assert m.total() == t0 + i                     # one instruction per press
    # move the cursor off the creature (it sits at cell 0,0 on the ancestor)
    for _ in range(3):
        m.press("up")
    assert 55 <= flag(m, "wCurY") <= 61                # (held keys auto-repeat)
    m.press("a")
    assert flag(m, "hPaused") == 0
    m.tick(10)
    assert m.total() > t0 + 3


def test_dpad_moves_cursor(game):
    m = game
    for _ in range(4):
        m.press("right", frames=2, wait=2)
        m.press("down", frames=2, wait=2)
    x, y = flag(m, "wCurX"), flag(m, "wCurY")
    assert 4 <= x <= 12 and 4 <= y <= 12               # (held keys auto-repeat)
    m.press("left", frames=2, wait=2)
    m.press("up", frames=2, wait=2)
    assert x - 2 <= flag(m, "wCurX") < x and y - 2 <= flag(m, "wCurY") < y
    m.tick(2)
    oam = bytes(m.pb.memory[0xFE00:0xFE04])            # cursor sprite follows
    assert oam[0] == 15 + 2 * flag(m, "wCurY") and oam[1] == 7 + 2 * flag(m, "wCurX")


def test_inspector_shows_disassembly(game):
    m = game
    m.press("a")                                       # pause (and save: a few frames on DMG)
    m.tick(10)
    m.press("a")                                       # cursor is on the ancestor: inspect
    m.tick(20)
    assert flag(m, "hMode") == 1
    assert window_text(m, 0).startswith("SLOT 00 LEN 50")
    assert window_text(m, 1).startswith("IP ")
    assert window_text(m, 5)[:4] == "0000" and "NOP1" in window_text(m, 5)
    assert "ZERO" in window_text(m, 9) and "NOT0" in window_text(m, 10)
    m.press("down")                                    # scroll by four
    m.tick(20)
    assert window_text(m, 5)[:4] == "0004" and "ZERO" in window_text(m, 5)
    m.press("b")                                       # back to the paused soup
    assert flag(m, "hMode") == 0 and flag(m, "hPaused") == 1
    m.press("a")
    m.tick(20)
    assert flag(m, "hMode") == 1
    m.press("a")                                       # A in the inspector resumes
    assert flag(m, "hMode") == 0 and flag(m, "hPaused") == 0


def test_start_injects_an_ancestor(game):
    m = game
    m.press("a")                                       # pause so the count is stable
    n = flag(m, "wNpop")
    free = int.from_bytes(m.mem("wFree", 2), "little")
    m.press("start")
    assert flag(m, "wNpop") == n + 1
    assert int.from_bytes(m.mem("wFree", 2), "little") == free - 80


def test_select_cycles_mutation_rate(game):
    m = game
    seen = []
    for _ in range(4):
        m.press("select")
        seen.append(flag(m, "wMutOn"))
    assert seen == [3, 0, 1, 2]
    m.tick(3)
    assert "RAY" in "".join(chr(b + 32) for b in m.pb.memory[0x9A20:0x9A34])


def test_start_select_toggles_turbo_only(game):
    m = game
    m.press("a")
    n, rate = flag(m, "wNpop"), flag(m, "wMutOn")
    m.pb.button_press("select")
    m.tick(3)
    m.pb.button_press("start")
    m.tick(3)
    m.pb.button_release("start")
    m.tick(3)
    m.pb.button_release("select")
    m.tick(3)
    assert flag(m, "wTurbo") == 1
    assert flag(m, "wNpop") == n and flag(m, "wMutOn") == rate   # no inject, no rate change


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_m7_save_analyze_continue(cgb, tmp_path):
    # run a mutating soup, pause (pausing saves), take the cartridge RAM
    m = Machine(cgb=cgb, seed=7, rate=3)
    m.tick(900)
    m.press("a")
    m.tick(10)
    assert flag(m, "hPaused") == 1
    soup, table, queue, vm = m.soup(), m.table(), m.queue(), m.vm()
    ram = m.cart_ram()
    m.close()
    assert len(ram) == 0x8000

    # the PC side reads the same state, and the genebank the ROM stored
    # equals the one recomputed from the soup
    t, bank = analyze.parse(ram)
    assert bytes(t.soup) == soup and bytes(t.table) == table
    assert bytes(t.queue) == queue and t.vm_bytes() == vm
    assert bank == analyze.genebank(t) and sum(n for _, _, n in bank) == t.npop

    sav = tmp_path / "soup.sav"
    sav.write_bytes(ram)
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "analyze.py"), str(sav),
                          "--png", str(tmp_path / "soup.png")], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "genebank stored by the ROM matches." in out.stdout
    assert (tmp_path / "soup.png").stat().st_size > 1000

    # a new console with that cartridge: title offers "continue", A loads it
    m2 = Machine(cgb=cgb, auto=False, ram_file=io.BytesIO(ram))
    try:
        m2.tick(150)
        assert "CONTINUE" in window_text(m2, 12)
        m2.press("a")
        m2.tick(10)
        assert flag(m2, "hPaused") == 1
        assert m2.soup() == soup and m2.table() == table and m2.vm() == vm
        # ... and it carries on exactly as the reference does from the save
        m2.step(5000)
        t.run(5000)
        assert bytes(t.soup) == m2.soup() and bytes(t.table) == m2.table() and t.vm_bytes() == m2.vm()
    finally:
        m2.close()
