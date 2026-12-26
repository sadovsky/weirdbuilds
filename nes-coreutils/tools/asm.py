#!/usr/bin/env python3
"""A small 6502 assembler: enough of ca65's syntax for the ROMs in src/.

  python3 tools/asm.py [-D NAME=VALUE] [-l] src/cat.s cat.nes

One flat image, from the first .org to the last byte. Directives: .org .byte
.word .res .align .include. Labels, NAME = value, @local labels, and + - * / & |
with < and > for the low and high byte. Zero page is used when the operand is
already known to fit in it.
"""
import os
import re
import sys

# mnemonic -> {mode: opcode}
OPS = {}
for _base, _name in ((0x00, "ORA"), (0x20, "AND"), (0x40, "EOR"), (0x60, "ADC"),
                     (0x80, "STA"), (0xA0, "LDA"), (0xC0, "CMP"), (0xE0, "SBC")):
    OPS[_name] = {"izx": _base + 1, "zp": _base + 5, "imm": _base + 9, "abs": _base + 13,
                  "izy": _base + 17, "zpx": _base + 21, "aby": _base + 25, "abx": _base + 29}
del OPS["STA"]["imm"]
for _line in """ASL acc 0A zp 06 zpx 16 abs 0E abx 1E
ROL acc 2A zp 26 zpx 36 abs 2E abx 3E
LSR acc 4A zp 46 zpx 56 abs 4E abx 5E
ROR acc 6A zp 66 zpx 76 abs 6E abx 7E
DEC zp C6 zpx D6 abs CE abx DE
INC zp E6 zpx F6 abs EE abx FE
LDX imm A2 zp A6 zpy B6 abs AE aby BE
LDY imm A0 zp A4 zpx B4 abs AC abx BC
STX zp 86 zpy 96 abs 8E
STY zp 84 zpx 94 abs 8C
CPX imm E0 zp E4 abs EC
CPY imm C0 zp C4 abs CC
BIT zp 24 abs 2C
JMP abs 4C ind 6C
JSR abs 20""".splitlines():
    _w = _line.split()
    OPS[_w[0]] = {m: int(h, 16) for m, h in zip(_w[1::2], _w[2::2])}
for _w in ("BPL10 BMI30 BVC50 BVS70 BCC90 BCSB0 BNED0 BEQF0").split():
    OPS[_w[:3]] = {"rel": int(_w[3:], 16)}
for _w in ("CLC18 SEC38 CLI58 SEI78 CLVB8 CLDD8 SEDF8 NOPEA TAXAA TXA8A TAYA8 TYA98 "
           "TSXBA TXS9A INXE8 INYC8 DEXCA DEY88 PHA48 PLA68 PHP08 PLP28 RTS60 RTI40 "
           "BRK00").split():
    OPS[_w[:3]] = {"imp": int(_w[3:], 16)}

TOKEN = re.compile(r"\s*(?:\$([0-9A-Fa-f]+)|%([01]+)|(\d+)|'(.)'|(@?[A-Za-z_]\w*)|(.))")


class AsmError(Exception):
    pass


class Unknown(Exception):
    """A symbol that has no value yet."""


def value(text, names, scope, pc):
    """Evaluate an expression, left to right with * / & before + - |."""
    toks = []
    for h, b, d, ch, name, other in TOKEN.findall(text.strip()):
        if h or b or d or ch:
            toks.append(int(h, 16) if h else int(b, 2) if b else int(d) if d else ord(ch))
        else:
            toks.append(name or other)

    def atom():
        if not toks:
            raise AsmError(f"unfinished expression: {text}")
        t = toks.pop(0)
        if isinstance(t, int):
            return t
        if t == "(":
            v = total()
            if not toks or toks.pop(0) != ")":
                raise AsmError(f"missing ) in {text}")
            return v
        if t == "-":
            return -atom()
        if t == "*":
            return pc
        key = scope + t if t.startswith("@") else t
        if key not in names:
            if re.match(r"@?\w", t):
                raise Unknown(t)
            raise AsmError(f"cannot read {text!r}")
        return names[key]

    def product():
        v = atom()
        while toks and toks[0] in ("*", "/", "&"):
            o, r = toks.pop(0), atom()
            v = v * r if o == "*" else v // r if o == "/" else v & r
        return v

    def total():
        v = product()
        while toks and toks[0] in ("+", "-", "|"):
            o, r = toks.pop(0), product()
            v = v + r if o == "+" else v - r if o == "-" else v | r
        return v

    half = toks.pop(0) if toks and toks[0] in ("<", ">") else ""
    v = total()
    if toks:
        raise AsmError(f"cannot read {text!r}")
    return v & 255 if half == "<" else v >> 8 & 255 if half == ">" else v


def split(text):
    """Split on commas that are not inside quotes."""
    return [p.strip() for p in re.findall(r"""((?:"[^"]*"|'.'|[^,"'])+)""", text)]


def operand(text):
    """Return (the modes to try, best first, and the expression)."""
    if not text:
        return ("imp", "acc"), ""
    if text.upper() == "A":
        return ("acc",), ""
    if text[0] == "#":
        return ("imm",), text[1:]
    for pattern, modes in ((r"\((.*),\s*[xX]\s*\)$", ("izx",)), (r"\((.*)\)\s*,\s*[yY]$", ("izy",)),
                           (r"\((.*)\)$", ("ind",)), (r"(.*?),\s*[xX]$", ("zpx", "abx")),
                           (r"(.*?),\s*[yY]$", ("zpy", "aby"))):
        m = re.match(pattern, text)
        if m:
            return modes, m[1]
    return ("rel", "zp", "abs"), text


def lines(path):
    with open(path, encoding="ascii") as f:
        for n, line in enumerate(f, 1):
            code = re.match(r"""(?:"[^"]*"|'.'|[^;"'])*""", line)[0].strip()
            m = re.match(r'\.include\s+"(.*)"$', code)
            if m:
                yield from lines(os.path.join(os.path.dirname(path), m[1]))
            elif code:
                yield path, n, code


def assemble(path, defines=None):
    """Return (image, names, listing)."""
    names = dict(defines or {})
    items, pc, scope = [], None, ""
    # pass 1: sizes and labels. An item is (where, pc, scope, kind, data).
    for name, n, code in lines(path):
        where = f"{name}:{n}"
        try:
            m = re.match(r"(\w+)\s*=\s*(.*)$", code)
            if m:
                names.setdefault(m[1], value(m[2], names, scope, pc))
                continue
            m = re.match(r"(@?\w+):\s*(.*)$", code)
            if m:
                if m[1][0] != "@":
                    scope = m[1]
                key = scope + m[1] if m[1][0] == "@" else m[1]
                if key in names:
                    raise AsmError(f"{m[1]} is defined twice")
                names[key], code = pc, m[2]
                if not code:
                    continue
            word, _, rest = code.partition(" ")
            rest = rest.strip()
            if word == ".org":
                new = value(rest, names, scope, pc)
                if pc is not None:
                    if new < pc:
                        raise AsmError(f".org goes back from ${pc:04X} to ${new:04X}")
                    items.append((where, pc, scope, "fill", (new - pc, "0")))
                pc = new
                continue
            if word in (".res", ".align"):
                args = split(rest)
                k = value(args[0], names, scope, pc)
                k = -pc % k if word == ".align" else k
                items.append((where, pc, scope, "fill", (k, args[1] if len(args) > 1 else "0")))
                pc += k
                continue
            if word in (".byte", ".word"):
                args = split(rest)
                items.append((where, pc, scope, word, args))
                pc += sum(len(a) - 2 if a[0] == '"' else 1 if word == ".byte" else 2 for a in args)
                continue
            modes = OPS.get(word.upper())
            if modes is None:
                raise AsmError(f"unknown instruction {word}")
            tries, expr = operand(rest)
            tries = [t for t in tries if t in modes]
            if len(tries) == 2 and tries[0] in ("zp", "zpx", "zpy"):
                try:
                    tries = tries[:1] if 0 <= value(expr, names, scope, pc) < 256 else tries[1:]
                except Unknown:
                    tries = tries[1:]
            if not tries:
                raise AsmError(f"{word} cannot take {rest or 'no operand'}")
            items.append((where, pc, scope, tries[0], (modes[tries[0]], expr, code)))
            pc += 1 if tries[0] in ("imp", "acc") else 3 if tries[0][:2] == "ab" or tries[0] == "ind" else 2
        except (AsmError, Unknown) as e:
            raise AsmError(f"{where}: {e}") from None
    # pass 2: bytes
    out, listing = bytearray(), []
    for where, pc, scope, kind, data in items:
        def ev(text, lo, hi):
            v = value(text, names, scope, pc)
            if not lo <= v <= hi:
                raise AsmError(f"{text} = {v} is out of range")
            return v
        try:
            if kind == "fill":
                out += bytes([ev(data[1], 0, 255)]) * data[0]
            elif kind == ".byte":
                for a in data:
                    out += a[1:-1].encode() if a[0] == '"' else bytes([ev(a, 0, 255)])
            elif kind == ".word":
                for a in data:
                    out += ev(a, 0, 65535).to_bytes(2, "little")
            else:
                code, expr, text = data
                b = bytes([code])
                if kind == "rel":
                    b += bytes([ev(f"({expr})-{pc + 2}", -128, 127) & 255])
                elif kind[:2] == "ab" or kind == "ind":
                    b += ev(expr, 0, 65535).to_bytes(2, "little")
                elif kind not in ("imp", "acc"):
                    b += bytes([ev(expr, 0, 255)])
                out += b
                listing.append(f"{pc:04X}  {b.hex(' '):8}  {text}")
        except Unknown as e:
            raise AsmError(f"{where}: {e} is not defined") from None
        except AsmError as e:
            raise AsmError(f"{where}: {e}") from None
    return bytes(out), names, listing


def main(argv):
    defines, show, files = {}, False, []
    args = iter(argv)
    for a in args:
        if a == "-D":
            k, _, v = next(args).partition("=")
            defines[k] = int(v or "1", 0)
        elif a == "-l":
            show = True
        else:
            files.append(a)
    if len(files) != 2:
        sys.exit(__doc__)
    try:
        image, _, listing = assemble(files[0], defines)
    except AsmError as e:
        sys.exit(f"asm: {e}")
    with open(files[1], "wb") as f:
        f.write(image)
    if show:
        print("\n".join(listing))


if __name__ == "__main__":
    main(sys.argv[1:])
