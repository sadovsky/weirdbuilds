"""Per-instruction tests: every one of the 32 opcodes, on hand-built and on
randomised states, executed by the ROM and by the reference; afterwards
soup, creature table, reaper queue and VM variables must be identical."""
import random

import pytest

from asm_tierra import MNEMONICS, OPCODE
from harness import diff
from tierra_ref import (ANCESTOR, C_AX, C_BX, C_CX, C_DLEN, C_DSTART, C_DX, C_IP, C_LEN,
                        C_MOVED, C_SP, C_STACK, C_START, REC, Tierra)

VARIANTS = 10


def fresh(seed, rate, warm):
    t = Tierra(seed=seed, rate=rate)
    t.run(warm)
    if t.slice == 0:          # make sure the next step does not switch creature
        t.step()
    return t


def base(t):
    return t.cur * REC


def put(t, off, ops):
    """Write opcodes at the current creature's ip + off (class bits kept)."""
    ip = t.g16(base(t) + C_IP)
    for i, op in enumerate(ops):
        a = (ip + off + i) & 0xFFF
        t.soup[a] = (t.soup[a] & 0xE0) | op


def check(m, t, n=1):
    m.load_state(t)
    m.step(n)
    t.run(n)
    bad = diff(t, m)
    assert not bad, f"ROM and reference differ in {bad} after {n} step(s)"


@pytest.mark.parametrize("op", range(32), ids=MNEMONICS)
def test_op_on_random_states(stopped, op):
    rng = random.Random(1000 + op)
    for v in range(VARIANTS):
        rate = rng.choice([0, 0, 3])
        t = fresh(rng.randrange(1, 65536), rate, rng.randrange(500, 40000))
        b = base(t)
        put(t, 0, [op])
        kind = rng.randrange(4)
        if kind == 1:                       # random registers
            for r in (C_AX, C_BX, C_CX, C_DX):
                t.s16(b + r, rng.randrange(65536))
        elif kind == 2:                     # registers pointing into the soup
            s = t.g16(b + C_START)
            t.s16(b + C_AX, (s + rng.randrange(-40, 200)) & 0xFFFF)
            t.s16(b + C_BX, (s + rng.randrange(-40, 200)) & 0xFFFF)
            t.s16(b + C_CX, rng.choice([0, 1, 11, 12, 45, 80, 255, 256, 4000]))
        elif kind == 3:                     # random template after the op
            put(t, 1, [rng.randrange(2) for _ in range(rng.randrange(0, 10))] + [OPCODE["ifz"]])
        if rate and rng.random() < 0.5:     # force the mutation timers to fire now
            t.cosmic = t.copy = t.flaw = 1
        t.table[b + C_SP] = rng.randrange(4)
        check(stopped, t)


def test_mov_iab_write_protection(stopped):
    t = fresh(1, 0, 3000)
    b = base(t)
    s, n = t.g16(b + C_START), t.table[b + C_LEN]
    d, dn = t.g16(b + C_DSTART), t.table[b + C_DLEN]
    assert dn, "creature should own a daughter block at this point"
    for dst in (s, s + n - 1, s + n, s - 1, d, d + dn - 1, d + dn, d - 1, 0x1000 + s, 0xFFFF):
        t2 = Tierra(inject=False)
        t2.load(t.soup, t.table, t.queue, t.vm_bytes())
        put(t2, 0, [OPCODE["mov_iab"]])
        t2.s16(b + C_AX, dst & 0xFFFF)
        t2.s16(b + C_BX, s + 5)
        check(stopped, t2)


def test_mal_reaps_when_soup_is_full(stopped):
    t = fresh(0xACE1, 0, 60000)
    while t.soup[t.g16(base(t) + C_IP)] & 31 != OPCODE["mal"]:
        t.step()
    assert t.npop >= 20
    deaths = t.deaths
    check(stopped, t)
    assert t.deaths > deaths


def test_divide_and_first_slices_of_daughter(stopped):
    t = fresh(0xACE1, 0, 100)
    while t.soup[t.g16(base(t) + C_IP)] & 31 != OPCODE["divide"]:
        t.step()
    check(stopped, t, 60)
    assert t.npop == 2


def test_divide_needs_a_written_daughter(stopped):
    t = fresh(5, 0, 2000)
    b = base(t)
    put(t, 0, [OPCODE["divide"]])
    t.table[b + C_MOVED] = 3
    errs = t.table[b + 9]
    check(stopped, t)
    assert t.table[b + 9] == errs + 1


def test_stack_wraps_after_four_entries(stopped):
    t = fresh(9, 0, 1500)
    put(t, 0, [OPCODE[x] for x in ("push_ax", "push_bx", "push_cx", "push_dx", "push_ax",
                                   "pop_dx", "pop_cx", "pop_bx", "pop_ax", "pop_dx")])
    t.slice = 24
    check(stopped, t, 10)


def test_template_search_limits(stopped):
    # a template whose complement is nowhere within reach, then one at the
    # very edge of the 256-cell limit in each direction
    for op in ("jmp", "jmpb", "call", "adr", "adrb", "adrf"):
        for where in (None, 255, 256, -255, -256):
            t = Tierra(rate=0, inject=False)
            t.inject(ANCESTOR)
            for a in range(4096):
                t.soup[a] = (t.soup[a] & 0xE0) | OPCODE["ifz"]
            b = base(t)
            ip = 2000
            t.s16(b + C_IP, ip)
            tpl = [0, 1, 1, 0, 1]
            t.soup[ip] = OPCODE[op]
            for i, x in enumerate(tpl):
                t.soup[ip + 1 + i] = x
            if where is not None:
                p = ip + len(tpl) + 1 + where if where > 0 else ip - len(tpl) + where + 1
                for i, x in enumerate(tpl):
                    t.soup[p + i] = x ^ 1
            check(stopped, t, 3)


def test_search_wraps_around_the_soup(stopped):
    for ip in (0, 3, 4090, 4095):
        t = Tierra(rate=0, inject=False)
        t.inject(ANCESTOR)
        for a in range(200, 4000):
            t.soup[a] = OPCODE["ifz"]
        b = base(t)
        t.s16(b + C_IP, ip)
        for i, x in enumerate([OPCODE["jmp"], 0, 0, 1]):
            t.soup[(ip + i) & 0xFFF] = x
        for i, x in enumerate([1, 1, 0]):
            t.soup[(ip - 30 + i) & 0xFFF] = x
        check(stopped, t, 5)
