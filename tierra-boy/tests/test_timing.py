"""Speed, and the cost of the worst instruction."""
import pytest

from asm_tierra import OPCODE
from harness import Machine
from tierra_ref import ANCESTOR, C_IP, REC, Tierra

FPS = 59.73


def measure(cgb, turbo, rate=0, warm=1500, frames=600):
    m = Machine(cgb=cgb, rate=rate, turbo=turbo)
    try:
        m.tick(warm)
        t0 = m.total()
        m.tick(frames)
        return (m.total() - t0) / frames * FPS
    finally:
        m.close()


@pytest.mark.parametrize("cgb,turbo,floor", [(False, False, 5000), (False, True, 6000),
                                              (True, False, 10000), (True, True, 12000)],
                         ids=["dmg", "dmg-turbo", "cgb", "cgb-turbo"])
def test_instructions_per_second(cgb, turbo, floor):
    ips = measure(cgb, turbo)
    print(f"\n{'CGB' if cgb else 'DMG'}{' turbo' if turbo else ''}: {ips:.0f} Tierra instructions/s "
          f"(full soup of ancestors, mutations off)")
    assert ips > floor


@pytest.mark.parametrize("cgb", [True, False], ids=["cgb", "dmg"])
def test_worst_case_template_search_fits_in_a_frame(cgb):
    """An 8-nop template in a soup made of near-misses: both 256-cell
    searches run to the limit and almost every candidate is verified to the
    last nop.  The instruction must still finish within one frame, and the
    VBlank handler must keep running meanwhile."""
    t = Tierra(rate=0, inject=False)
    t.inject(ANCESTOR)
    for a in range(4096):
        t.soup[a] = (t.soup[a] & 0xE0) | (1 if a % 8 != 7 else OPCODE["ifz"])
    b = t.cur * REC
    ip = 2048
    t.s16(b + C_IP, ip)
    t.soup[ip] = OPCODE["jmp"]
    for i in range(8):
        t.soup[ip + 1 + i] = 0           # wants 1111 1111: never there
    t.soup[ip + 9] = OPCODE["ifz"]
    m = Machine(cgb=cgb, rate=0, limit=0)
    try:
        m.run_until_done()
        m.load_state(t)
        frame0 = m.frames
        m.step(1)
        t.step()
        assert m.soup() == bytes(t.soup) and m.table() == bytes(t.table)
        assert m.frames - frame0 <= 2, "one instruction took more than a frame"
    finally:
        m.close()
