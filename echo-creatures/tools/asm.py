#!/usr/bin/env python3
"""A small two-CPU assembler: 65816 (the SNES main CPU) and SPC700 (its sound CPU).

Only what this ROM needs, in one file, so the build wants nothing but Python.

  label:   @local:   name = expr          @locals belong to the last full label
  .org a   .db ..    .dw ..    .ds n      strings are allowed in .db
  .a8 .a16 .i8 .i16                       65816 register widths, for # operands
  .rept n, i  ...  .endr                  i is 0..n-1; {i+1} in a line is replaced
  .if expr  ...  .endif

Numbers are $hex, %binary, decimal or 'c'. <x and >x take the low and high byte.
65816 operand size follows the value (below $100 is direct page); a .w suffix on
the mnemonic forces absolute.
"""
import re

ALU = {"ora": 0x00, "and": 0x20, "eor": 0x40, "adc": 0x60, "sta": 0x80, "lda": 0xA0, "cmp": 0xC0, "sbc": 0xE0}
ALU_MODES = {"#": 0x09, "d": 0x05, "w": 0x0D, "l": 0x0F, "d,x": 0x15, "w,x": 0x1D, "l,x": 0x1F,
             "w,y": 0x19, "(d)": 0x12, "(d),y": 0x11, "[d]": 0x07, "[d],y": 0x17}
OP816 = {(m, k): b + o for m, b in ALU.items() for k, o in ALU_MODES.items() if (m, k) != ("sta", "#")}
for line in """
asl a 0A|asl d 06|asl w 0E|asl d,x 16|asl w,x 1E|lsr a 4A|lsr d 46|lsr w 4E|rol a 2A|rol d 26|rol w 2E|ror a 6A|ror d 66|ror w 6E
inc a 1A|inc d E6|inc w EE|inc d,x F6|inc w,x FE|dec a 3A|dec d C6|dec w CE|dec d,x D6|dec w,x DE|bit # 89|bit d 24|bit w 2C
stz d 64|stz w 9C|stz d,x 74|stz w,x 9E|ldx # A2|ldx d A6|ldx w AE|ldx w,y BE|ldy # A0|ldy d A4|ldy w AC|ldy w,x BC
stx d 86|stx w 8E|sty d 84|sty w 8C|cpx # E0|cpx d E4|cpx w EC|cpy # C0|cpy d C4|cpy w CC
jmp w 4C|jmp l 5C|jsr w 20|jsr l 22|jml l 5C|sep # E2|rep # C2|pea w F4
""".split("\n"):
    for item in filter(None, line.split("|")):
        m, k, o = item.split()
        OP816[m, k] = int(o, 16)
IMP816 = {k: int(v, 16) for k, v in (x.split(":") for x in
    "clc:18 sec:38 cli:58 sei:78 cld:D8 xce:FB xba:EB nop:EA wai:CB rts:60 rtl:6B rti:40 inx:E8 iny:C8 dex:CA dey:88 "
    "tax:AA tay:A8 txa:8A tya:98 txy:9B tyx:BB tcs:1B txs:9A tcd:5B pha:48 pla:68 phx:DA plx:FA phy:5A ply:7A "
    "phb:8B plb:AB phd:0B pld:2B phk:4B php:08 plp:28".split())}
BR816 = {"bra": 0x80, "beq": 0xF0, "bne": 0xD0, "bcs": 0xB0, "bcc": 0x90, "bmi": 0x30, "bpl": 0x10}

OPSPC = {}
for line in """
mov a,# E8|mov x,# CD|mov y,# 8D|mov a,d E4|mov a,! E5|mov a,!+x F5|mov a,!+y F6|mov a,[]+y F7|mov x,d F8|mov y,d EB
mov d,a C4|mov !,a C5|mov !+x,a D5|mov !+y,a D6|mov []+y,a D7|mov d,x D8|mov d,y CB|mov d,# 8F
mov d,d FA|mov a,x 7D|mov a,y DD|mov x,a 5D|mov y,a FD|mov sp,x BD|movw ya,d BA|movw d,ya DA|addw ya,d 7A|subw ya,d 9A|incw d 3A
inc a BC|inc x 3D|inc y FC|inc d AB|dec a 9C|dec x 1D|dec y DC|dec d 8B|adc a,# 88|adc a,d 84|sbc a,# A8|sbc a,d A4
cmp a,# 68|cmp a,d 64|cmp x,# C8|cmp y,# AD|cmp y,d 7E|cmp d,# 78|cmp a,! 65|and a,# 28|and a,d 24|or a,# 08|or a,d 04
eor a,# 48|asl a 1C|lsr a 5C|asl d 0B|rol d 2B|mul ya CF|jmp ! 5F|call ! 3F|ret 6F|push a 2D|push x 4D|push y 6D|pop a AE|pop x CE|pop y EE
clrc 60|setc 80|clrp 20|di C0|nop 00
""".split("\n"):
    for item in filter(None, line.split("|")):
        *m, o = item.split()
        OPSPC[" ".join(m)] = int(o, 16)
BRSPC = {"bra": 0x2F, "beq": 0xF0, "bne": 0xD0, "bcs": 0xB0, "bcc": 0x90, "bmi": 0x30, "bpl": 0x10}


class AsmError(Exception):
    pass


def _split(s):
    """split on commas that are outside quotes"""
    return [p.strip() for p in re.findall(r'(?:"[^"]*"|\'.\'|[^,"\'])+', s)]


class Assembler:
    def __init__(self, cpu, symbols=None):
        self.cpu, self.base = cpu, dict(symbols or {})

    def ev(self, s):
        s = s.strip()
        if s[:1] in "<>":
            v = self.ev(s[1:])
            return v & 255 if s[0] == "<" else v >> 8 & 255
        s = re.sub(r"'(.)'", lambda m: str(ord(m[1])), s)
        s = re.sub(r"\$([0-9A-Fa-f]+)", r"0x\1", s)
        s = re.sub(r"(?<![\w)\]]\s)(?<![\w)\]])%([01]+)", r"0b\1", s)
        s = re.sub(r"@(\w+)", lambda m: f"_{self.scope}_{m[1]}", s)
        try:
            return eval(s, {"__builtins__": {}, "len": len}, self.sym)
        except NameError as e:
            if self.last:
                raise AsmError(f"{self.where}: {e}")
            self.unknown = True
            return 0x8000

    def expand(self, lines):
        out, i = [], 0
        while i < len(lines):
            n, t = lines[i]
            m = re.match(r"\s*\.rept\s+(.+),\s*(\w+)\s*$", t)
            if m:
                depth, j = 1, i + 1
                while depth:
                    s = lines[j][1].strip()
                    depth += s.startswith(".rept")
                    depth -= s.startswith(".endr")
                    j += 1
                body = lines[i + 1:j - 1]
                for k in range(eval(m[1], {}, dict(self.base))):
                    env = {m[2]: k}
                    def sub(g):
                        try:
                            return str(eval(g[1], {"__builtins__": {}}, env))
                        except NameError:       # belongs to an inner .rept
                            return g[0]
                    out += self.expand([(a, re.sub(r"\{([^}]*)\}", sub, b)) for a, b in body])
                i = j
            else:
                out.append((n, t))
                i += 1
        return out

    def assemble(self, text, name="src"):
        """-> {address: bytes}, merged into one (start, bytes) pair"""
        lines = [(f"{name}:{i}", re.sub(r'\s*;(?=(?:[^"]*"[^"]*")*[^"]*$).*', "", l).rstrip())
                 for i, l in enumerate(text.splitlines(), 1)]
        lines = [l for l in self.expand(lines) if l[1].strip()]
        self.sym, self.last, prev = dict(self.base), False, None
        for _ in range(12):
            mem = self._pass(lines)
            if self.last:
                break
            self.last = prev == self.sym
            prev = dict(self.sym)
        else:
            raise AsmError("sizes did not settle")
        lo, hi = min(mem), max(mem) + 1
        return lo, bytes(mem.get(a, 0) for a in range(lo, hi))

    def _pass(self, lines):
        self.pc, self.scope, self.m, self.x = 0, "top", 1, 1
        mem, skip = {}, []
        for self.where, t in lines:
            t = t.strip()
            if t.startswith(".if"):
                skip.append(not self.ev(t[3:])); continue
            if t == ".endif":
                skip.pop(); continue
            if any(skip):
                continue
            m = re.match(r"(@?\w+):\s*", t)
            if m:
                if m[1][0] == "@":
                    key = f"_{self.scope}_{m[1][1:]}"
                else:
                    self.scope = key = m[1]
                self.sym[key] = self.pc
                t = t[m.end():]
                if not t:
                    continue
            m = re.match(r"(\w+)\s*=\s*(.+)", t)
            if m:
                self.sym[m[1]] = self.ev(m[2]); continue
            op, _, arg = t.partition(" ")
            data = self.directive(op.lower(), arg) if op[0] == "." else self.instr(op.lower(), arg.strip())
            for b in data:
                if self.last and self.pc in mem:
                    raise AsmError(f"{self.where}: overlaps at {self.pc:04X}")
                mem[self.pc] = b & 255
                self.pc += 1
        return mem

    def directive(self, op, arg):
        if op == ".org":
            self.pc = self.ev(arg); return []
        if op in (".a8", ".a16"):
            self.m = op == ".a8"; return []
        if op in (".i8", ".i16"):
            self.x = op == ".i8"; return []
        if op == ".ds":
            return [0] * self.ev(arg)
        out = []
        for p in _split(arg):
            if op == ".db" and p[0] == '"':
                out += p[1:-1].encode()
            else:
                v = self.ev(p)
                out += v if isinstance(v, (bytes, list)) else [v & 255] if op == ".db" else [v & 255, v >> 8 & 255]
        return out

    def rel(self, target, size):
        d = self.ev(target) - (self.pc + size)
        if self.last and not -128 <= d <= 127:
            raise AsmError(f"{self.where}: branch out of range ({d})")
        return d & 255

    def instr(self, op, arg):
        try:
            return (self.i816 if self.cpu == "65816" else self.ispc)(op, arg)
        except KeyError as e:
            raise AsmError(f"{self.where}: no such instruction: {op} {arg} {e}")

    def i816(self, op, arg):
        wide = op.endswith(".w")
        op = op.removesuffix(".w")
        if not arg and op in IMP816:
            return [IMP816[op]]
        if op in BR816:
            return [BR816[op], self.rel(arg, 2)]
        if op == "mvn":
            s, d = map(self.ev, _split(arg))
            return [0x54, d, s]
        if arg in ("", "a"):
            return [OP816[op, "a"]]
        if arg[0] == "#":
            v = self.ev(arg[1:])
            narrow = op in ("sep", "rep") or (self.x if op in ("ldx", "ldy", "cpx", "cpy") else self.m)
            return [OP816[op, "#"], v & 255] + ([] if narrow else [v >> 8 & 255])
        m = re.fullmatch(r"([(\[]?)(.+?)([)\]]?)(,[xy])?", arg)
        if not m[1]:
            m = re.fullmatch(r"()(.+?)()(,[xy])?", arg)
        v, idx = self.ev(m[2]), m[4] or ""
        size = "d" if v < 0x100 and not wide else "w" if v < 0x10000 else "l"
        if op in ("jmp", "jsr", "pea") and size == "d" or op == "jml":
            size = "l" if op == "jml" else "w"
        k = m[1] + size + m[3] + idx
        if (op, k) not in OP816 and size == "d":            # e.g. lda dp,y exists only as absolute
            size, k = "w", m[1] + "w" + m[3] + idx
        n = {"d": 1, "w": 2, "l": 3}[size]
        return [OP816[op, k]] + [v >> 8 * i & 255 for i in range(n)]

    def ispc(self, op, arg):
        if op in BRSPC:
            return [BRSPC[op], self.rel(arg, 2)]
        ps = _split(arg)
        if op == "dbnz":
            return [0xFE, self.rel(ps[1], 2)] if ps[0] == "y" else [0x6E, self.ev(ps[0]), self.rel(ps[1], 3)]
        if op == "cbne":
            return [0x2E, self.ev(ps[0]), self.rel(ps[1], 3)]
        keys, args = [], []
        for p in ps:
            if p in ("a", "x", "y", "ya", "sp"):
                keys.append(p)
            elif p[0] == "#":
                keys.append("#"); args.append([self.ev(p[1:]) & 255])
            elif p[0] == "!":
                m = re.fullmatch(r"!(.+?)(\+[xy])?", p)
                v = self.ev(m[1])
                keys.append("!" + (m[2] or "")); args.append([v & 255, v >> 8 & 255])
            elif p[0] == "[":
                keys.append("[]+y"); args.append([self.ev(p[1:p.index("]")])])
            else:
                v = self.ev(p)
                if self.last and v > 255:
                    raise AsmError(f"{self.where}: {p} is not in the direct page")
                keys.append("d"); args.append([v & 255])
        code = OPSPC[(op + " " + ",".join(keys)).strip()]
        return [code] + sum(reversed(args), [])             # the SPC700 puts the source first


def assemble(cpu, text, symbols=None, name="src"):
    a = Assembler(cpu, symbols)
    start, data = a.assemble(text, name)
    return start, data, a.sym
