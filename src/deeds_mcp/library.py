"""DEEDS library parts: pin maps, zero-delay behaviour and Verilog.

Pin numbers and positions were read from files in which DEEDS itself had placed and wired each part.
"""
from __future__ import annotations

import itertools

LEVELS = {"HIGH": 0x03C0, "LOW": 0x03D0}  # fixed levels, "High Level" and "Low Level" in DEEDS


def _parts() -> dict:
    """code -> (kind, label, width, height, pins); pins: number -> (name, dx, dy, direction), relative to the part's (x, y)."""
    table = {}

    def row(names, x, y, way, dx=2, dy=0):
        return [(nm, x + dx * i, y + dy * i, way) for i, nm in enumerate(names)]

    def bus(prefix, n):  # most significant bit first
        return [f"{prefix}{i}" for i in range(n - 1, -1, -1)]

    def up(prefix, n):
        return [f"{prefix}{i}" for i in range(n)]

    def part(code, kind, label, w, h, *rows, first=0):
        table[code] = (kind, label, w, h, dict(enumerate(itertools.chain(*rows), first)))

    ck, cl = ("Ck", -2, -4, "in"), ("CL'", 8, 2, "in")
    part(0x03C0, "LEVEL_HIGH", "'1'", 8, 6, [("Y", 8, -2, "out")])
    part(0x03D0, "LEVEL_LOW", "'0'", 8, 6, [("Y", 4, -6, "out")])

    for code, n, w, h, a0, en in ((0x4220, 2, 12, 16, -12, 6), (0x4230, 3, 12, 24, -16, 6), (0x4240, 4, 14, 40, -24, 6), (0x4250, 5, 16, 72, -40, 8)):
        part(code, f"DECODER_{n}_{1 << n}", f"Dec {n}-{1 << n}", w, h, row(up("A", n), -2, a0, "in", 0, 2), [("EN", en, 2, "in")],
             row(up("Y", 1 << n), w + 2, 2 - h, "out", 0, 2), first=1)
    part(0x42F0, "DECODER_138", "'138", 12, 24, row(up("A", 3), -2, -16, "in", 0, 2), [("S0", 8, 2, "in"), ("S1'", 6, 2, "in"), ("S2'", 4, 2, "in")],
         row([f"Y{i}'" for i in range(8)], 14, -22, "out", 0, 2), first=1)
    part(0x43F0, "ENCODER_147", "'147", 12, 22, row([f"I{i}'" for i in range(1, 10)], -2, -20, "in", 0, 2),
         row([f"Q{i}'" for i in range(4)], 14, -14, "out", 0, 2), first=1)

    part(0x4010, "MUX_2_1", "Mux 2-1", 12, 14, [("Q", 14, -10, "out"), ("I0", -2, -12, "in"), ("I1", -2, -8, "in"), ("S0", 6, 2, "in")])
    part(0x4020, "MUX_4_1", "Mux 4-1", 12, 16, [("Q", 14, -10, "out")], row(up("I", 4), -2, -14, "in", 0, 2), row(bus("S", 2), 4, 2, "in", 4))
    part(0x4110, "DEMUX_1_2", "Dmx 1-2", 12, 14, [("IN", -2, -10, "in"), ("S0", 6, 2, "in"), ("Q0", 14, -12, "out"), ("Q1", 14, -8, "out")], first=1)
    part(0x4120, "DEMUX_1_4", "Dmx 1-4", 12, 16, [("IN", -2, -10, "in")], row(bus("S", 2), 4, 2, "in", 4), row(up("Q", 4), 14, -14, "out", 0, 2), first=1)
    for k, n, w, h, mid in ((3, 8, 12, 24, -14), (4, 16, 14, 40, -22), (5, 32, 16, 72, -38)):
        part(0x4000 + 16 * k, f"MUX_{n}_1", f"Mux {n}-1", w, h, [("Q", w + 2, mid, "out")], row(up("I", n), -2, 2 - h, "in", 0, 2), row(bus("S", k), 4, 2, "in"))
        part(0x4100 + 16 * k, f"DEMUX_1_{n}", f"Dmx 1-{n}", w, h, [("IN", -2, mid, "in")], row(bus("S", k), 4, 2, "in"), row(up("Q", n), w + 2, 2 - h, "out", 0, 2), first=1)

    part(0x46E0, "HALF_ADDER", "HA", 16, 14, [("Co", -2, -6, "out"), ("A", 4, -14, "in"), ("B", 12, -14, "in"), ("S", 8, 2, "out")])
    part(0x46F0, "FULL_ADDER", "FA", 16, 14, [("Ci", 18, -6, "in"), ("Co", -2, -6, "out"), ("A", 4, -14, "in"), ("B", 12, -14, "in"), ("S", 8, 2, "out")])
    part(0x4610, "ADDER_4", "Add 4", 30, 14, [("Ci", 30, -4, "in"), ("Co", 0, -4, "out"), ("Ov", 0, -6, "out")],
         row(bus("A", 4), 4, -14, "in"), row(bus("B", 4), 20, -14, "in"), row(bus("S", 4), 12, 2, "out"))
    part(0x4700, "COMPLEMENTER_4", "CpL 4", 16, 12, [("Two", 12, 2, "in"), ("Cpl", 18, -6, "in")], row(bus("D", 4), 2, -12, "in"), row(bus("C", 4), 2, 2, "out"))
    part(0x4800, "COMPARATOR_4", "Cp4", 28, 14, row(bus("A", 4), 4, -14, "in"), row(bus("B", 4), 18, -14, "in"), row(["LT", "EQ", "GT"], 10, 2, "out", 4))
    part(0x48A0, "EQUALITY_4", "Eq4", 24, 14, row(bus("A", 4), 4, -14, "in"), row(bus("B", 4), 14, -14, "in"), [("EQ", 12, 0, "out")])
    part(0x4B00, "MULTIPLIER_2", "M2x2", 18, 16, [("A1", 2, -16, "in"), ("A0", 6, -16, "in"), ("B1", 12, -16, "in"), ("B0", 16, -16, "in")], row(bus("M", 4), 6, 0, "out"))
    part(0x4B20, "MULTIPLIER_4", "M4x4", 30, 16, [("sA", 12, -16, "in"), ("sB", 18, -16, "in")], row(bus("A", 4), 2, -16, "in"), row(bus("B", 4), 22, -16, "in"),
         row(bus("M", 8), 8, 2, "out"))

    q = [("PR'", 6, -14, "in"), ("CL'", 6, 2, "in"), ("Q", 14, -10, "out"), ("QN", 14, -2, "out")]
    for code, kind, label in ((0x2120, "FF_E_PET", "E-pet"), (0x2130, "FF_E_NET", "E-net")):
        part(code, kind, label, 12, 14, [("Ck", -2, -6, "in"), ("D", -2, -10, "in"), ("E", -2, -2, "in"), *q], first=1)
    part(0x2220, "LATCH_SR", "SR", 12, 14, [("S", -2, -10, "in"), ("R", -2, -2, "in"), *q], first=2)
    part(0x2230, "LATCH_SR_EN", "SR-latch", 12, 14, [("En", -2, -6, "in"), ("S", -2, -10, "in"), ("R", -2, -2, "in"), *q], first=1)
    part(0x2250, "LATCH_D", "D-latch", 12, 14, [("En", -2, -6, "in"), ("D", -2, -10, "in")], first=1)
    table[0x2250][4].update(enumerate(q, 4))  # it has no pin 3

    part(0x2600, "COUNTER_UCNT4", "UCnt4", 24, 12, [ck, cl], row(bus("Q", 4), 14, 2, "out"), [("TC", 26, -6, "out")])
    part(0x2610, "COUNTER_ECNT4", "ECnt4", 24, 12, [ck, cl, ("En", -2, -8, "in")], row(bus("Q", 4), 14, 2, "out"), [("TC", 26, -6, "out")])
    for code, n, w in ((0x2620, 4, 24), (0x2680, 8, 32)):
        part(code, f"COUNTER_DCNT{n}", f"DCnt{n}", w, 14, [ck, cl, ("En", -2, -8, "in"), ("U/D'", 6, -14, "in")], row(bus("Q", n), 14, 2, "out"), [("TC", w + 2, -6, "out")])
    for code, kind, label in ((0x2750, "COUNTER_BCD", "CntBCD"), (0x2760, "COUNTER_BQN", "CntBQN")):
        part(code, kind, label, 24, 12, [ck, cl, ("Et", -2, -8, "in")], row(bus("Q", 4), 14, 2, "out"), [("TC", 26, -8, "out")])
    for code, n, w in ((0x2710, 4, 24), (0x2720, 8, 32)):
        part(code, f"COUNTER_CNT{n}", f"Cnt{n}", w, 16, [("U/D'", 6, -16, "in"), ck, ("LD", 10, -16, "in"), cl, ("En", -2, -8, "in"), ("Et", -2, -10, "in")],
             row(bus("P", n), 14, -16, "in"), [("TC", w + 2, -6, "out")], row(bus("Q", n), 14, 2, "out"), first=1)

    head = [("Ck", -2, -8, "in"), ("CL'", 6, 2, "in"), ("E", -2, -4, "in")]
    for bit, n, w in ((0x10, 4, 20), (0x20, 8, 28)):
        part(0x3300 + bit, f"REGISTER_UNIV{n}", f"Univ{n}", w, 16, [("Ck", -2, -6, "in"), ("CL'", 6, 2, "in"), ("InR", -2, -8, "in"), ("S1", 4, -16, "in"), ("S0", 6, -16, "in")],
             row(bus("P", n), 10, -16, "in"), [("InL", w + 2, -8, "in")], row(bus("Q", n), 10, 2, "out"), first=1)
        part(0x3500 + bit, f"REGISTER_PIPO{n}", f"PiPo{n}", w - 2, 14, head, row(bus("P", n), 10, -14, "in"), row(bus("Q", n), 10, 2, "out"), first=1)
        part(0x3600 + bit, f"REGISTER_PISO{n}", f"PiSo{n}", w, 14, [("Q0", w - 2, 2, "out")], head, [("LD", 6, -14, "in")], row(bus("P", n), 12, -14, "in"))
        part(0x3700 + bit, f"REGISTER_SIPO{n}", f"SiPo{n}", w - 2, 14, head, [("In", 10, -14, "in")], row(bus("Q", n), 10, 2, "out"), first=1)
    return table


LIB = _parts()

# Name for create_circuit -> part code.
LIB_TYPES = {
    "CNT4": 0x2710, "CNT8": 0x2720, "UCNT4": 0x2600, "ECNT4": 0x2610, "DCNT4": 0x2620, "DCNT8": 0x2680, "BCD": 0x2750, "BIQUINARY": 0x2760,
    "UNIV4": 0x3310, "UNIV8": 0x3320, "PIPO4": 0x3510, "PIPO8": 0x3520, "PISO4": 0x3610, "PISO8": 0x3620, "SIPO4": 0x3710, "SIPO8": 0x3720,
    "E_PET": 0x2120, "E_NET": 0x2130, "SR": 0x2220, "SR_LATCH": 0x2230, "D_LATCH": 0x2250,
    "DEC2_4": 0x4220, "DEC3_8": 0x4230, "DEC4_16": 0x4240, "DEC5_32": 0x4250, "DEC138": 0x42F0, "ENC147": 0x43F0,
    "MUX2_1": 0x4010, "MUX4_1": 0x4020, "MUX8_1": 0x4030, "MUX16_1": 0x4040, "MUX32_1": 0x4050,
    "DEMUX1_2": 0x4110, "DEMUX1_4": 0x4120, "DEMUX1_8": 0x4130, "DEMUX1_16": 0x4140, "DEMUX1_32": 0x4150,
    "HALF_ADDER": 0x46E0, "FULL_ADDER": 0x46F0, "ADDER4": 0x4610, "COMPLEMENTER4": 0x4700, "COMPARATOR4": 0x4800, "EQUALITY4": 0x48A0,
    "MULTIPLIER2": 0x4B00, "MULTIPLIER4": 0x4B20,
}


def side(pin: tuple, w: int, h: int) -> str:
    """Which side of the part a pin is on."""
    _, dx, dy, _ = pin
    return "top" if dy <= -h else "bottom" if dy >= 0 else "left" if dx <= 0 else "right"


def num(bits):
    """Bits (MSB first, each 0/1/None) -> int, or None if any is unknown."""
    if any(b is None for b in bits):
        return None
    return int("".join(map(str, bits)), 2) if bits else 0


def _bits(n: int | None, width: int) -> list:
    return [None] * width if n is None else [n >> i & 1 for i in range(width - 1, -1, -1)]


def _bus(v: dict, name: str, n: int):
    return num([v.get(f"{name}{i}") for i in range(n - 1, -1, -1)])


def _named(prefix: str, bits: list, suffix: str = "") -> dict:
    return {f"{prefix}{len(bits) - 1 - i}{suffix}": b for i, b in enumerate(bits)}


def _not(v):
    return None if v is None else 1 - v


# ---------------------------------------------------------------- parts without memory

def _add(a: list, b: list, carry):
    """Add bit by bit, lowest first, with unknown bits. Returns (sum bits, all carries)."""
    total, carries = [], [carry]
    for x, y in zip(a, b):
        bits = [x, y, carries[-1]]
        total.append(None if None in bits else sum(bits) % 2)
        carries.append(1 if bits.count(1) > 1 else 0 if bits.count(0) > 1 else None)
    return total, carries


def is_comb(kind: str) -> bool:
    """Whether a library part holds no state, so that it can be evaluated along with the gates."""
    return kind.startswith("LIB_") and not kind.startswith(("LIB_COUNTER", "LIB_REGISTER", "LIB_FF", "LIB_LATCH"))


def lib_comb(kind: str, v: dict) -> dict:
    """Input pin values -> output pin values. Unconnected pins read None (unknown); what that does was measured in DEEDS."""
    size = int(kind.rsplit("_", 1)[-1]) if kind[-1].isdigit() else 0
    if kind.startswith("LIB_LEVEL"):
        return {"Y": int(kind == "LIB_LEVEL_HIGH")}
    if kind == "LIB_DECODER_138":
        s = [v.get("S0"), _not(v.get("S1'")), _not(v.get("S2'"))]
        on, a = None if None in s else min(s), _bus(v, "A", 3)
        return {f"Y{i}'": 1 if on == 0 else None if on is None or a is None else int(i != a) for i in range(8)}
    if kind.startswith("LIB_DECODER"):
        en, a = v.get("EN"), _bus(v, "A", size.bit_length() - 1)
        return {f"Y{i}": 0 if en == 0 else None if en is None or a is None else int(i == a) for i in range(size)}
    if kind == "LIB_ENCODER_147":
        top = 0
        for i in range(9, 0, -1):
            if v.get(f"I{i}'") != 1:
                top = i if v.get(f"I{i}'") == 0 else 15  # measured: an unknown input makes all outputs 0, not unknown
                break
        return _named("Q", [_not(b) for b in _bits(top, 4)], "'")
    if kind.startswith("LIB_MUX"):
        n = int(kind.split("_")[2])
        a, data = _bus(v, "S", n.bit_length() - 1), [v.get(f"I{i}") for i in range(n)]
        return {"Q": None if a is None else data[a]}
    if kind.startswith("LIB_DEMUX"):
        a, d = _bus(v, "S", size.bit_length() - 1), v.get("IN")
        return {f"Q{i}": None if a is None else d if i == a else 0 for i in range(size)}
    if kind in ("LIB_HALF_ADDER", "LIB_FULL_ADDER"):
        (total,), carry = _add([v.get("A")], [v.get("B")], v.get("Ci") if kind == "LIB_FULL_ADDER" else 0)
        return {"Co": carry[-1], "S": total}
    if kind == "LIB_COMPLEMENTER_4":
        d, cpl = [v.get(f"D{i}") for i in range(4)], v.get("Cpl")
        out = d if cpl == 0 else [None] * 4 if cpl is None else _add([_not(x) for x in d], [0] * 4, v.get("Two"))[0]
        return _named("C", out[::-1])
    if kind in ("LIB_ADDER_4", "LIB_COMPARATOR_4", "LIB_EQUALITY_4"):
        a, b = ([v.get(f"{x}{i}") for i in range(4)] for x in "AB")
        if kind == "LIB_ADDER_4":
            total, carry = _add(a, b, v.get("Ci"))
            return {"Co": carry[4], "Ov": None if None in carry[3:] else carry[3] ^ carry[4], **_named("S", total[::-1])}
        result = {"LT": 0, "EQ": 1, "GT": 0}
        for x, y in zip(a[::-1], b[::-1]):  # the highest bit that differs, or is unknown, decides
            if x is None or y is None:
                result = {"LT": 0 if x == 1 or y == 0 else None, "EQ": None, "GT": 0 if x == 0 or y == 1 else None}
                break
            if x != y:
                result = {"LT": y, "EQ": 0, "GT": x}
                break
        return {"EQ": result["EQ"]} if kind == "LIB_EQUALITY_4" else result
    if kind == "LIB_MULTIPLIER_2":
        a, b = _bus(v, "A", 2), _bus(v, "B", 2)
        return _named("M", _bits(None if None in (a, b) else a * b, 4))
    if kind == "LIB_MULTIPLIER_4":
        a, b, sa, sb = _bus(v, "A", 4), _bus(v, "B", 4), v.get("sA"), v.get("sB")
        n = None if None in (a, b, sa, sb) else (a - 16 * (sa & a >> 3)) * (b - 16 * (sb & b >> 3))
        return _named("M", _bits(None if n is None else n & 255, 8))
    raise KeyError(kind)


def verilog(kind: str, pin: dict, out: str) -> str:
    """Verilog expression for one output of a part without memory. pin: input pin name -> signal."""
    def vec(name, n, width=0):
        bits = [pin[f"{name}{i}"] for i in range(n - 1, -1, -1)]
        return "{" + ", ".join([f"{width - n}'b0"] * (width > n) + bits) + "}"

    def choose(items, select):
        if len(items) == 1:
            return items[0]
        half = len(items) // 2
        parts = [choose(x, select[1:]) for x in (items[half:], items[:half])]
        return f"{select[0]} ? {' : '.join(p if half == 1 else f'({p})' for p in parts)}"

    def match(address, n):
        return [s if n >> i & 1 else f"~{s}" for i, s in reversed(list(enumerate(address)))]

    digits = "".join(ch for ch in out if ch.isdigit())
    k = int(digits) if digits else 0
    if kind.startswith("LIB_LEVEL"):
        return "1'b1" if kind == "LIB_LEVEL_HIGH" else "1'b0"
    if kind == "LIB_DECODER_138":
        return "~(" + " & ".join([pin["S0"], "~" + pin["S1'"], "~" + pin["S2'"], *match([pin[f"A{i}"] for i in range(3)], k)]) + ")"
    if kind.startswith("LIB_DECODER"):
        return " & ".join([pin["EN"], *match([pin[f"A{i}"] for i in range(len(pin) - 1)], k)])
    if kind.startswith("LIB_DEMUX"):
        return " & ".join([pin["IN"], *match([pin[f"S{i}"] for i in range(len(pin) - 1)], k)])
    if kind.startswith("LIB_MUX"):
        n = int(kind.split("_")[2])
        return choose([pin[f"I{i}"] for i in range(n)], [pin[f"S{i}"] for i in range(n.bit_length() - 2, -1, -1)])
    if kind == "LIB_ENCODER_147":
        chain = "1'b1"
        for i in range(1, 10):  # the highest active (low) input wins
            sig, bit = pin[f"I{i}'"], 1 - (i >> k & 1)
            chain = f"~{sig} ? 1'b{bit} : ({chain})"
        return chain
    if kind in ("LIB_HALF_ADDER", "LIB_FULL_ADDER"):
        s = [pin["A"], pin["B"]] + ([pin["Ci"]] if "Ci" in pin else [])
        if out == "S":
            return " ^ ".join(s)
        return f"{s[0]} & {s[1]}" + (f" | {s[2]} & ({s[0]} ^ {s[1]})" if len(s) == 3 else "")
    if kind == "LIB_ADDER_4":
        total = f"({vec('A', 4, 5)} + {vec('B', 4, 5)} + {{4'b0, {pin['Ci']}}})"
        if out == "Ov":
            return f"~({pin['A3']} ^ {pin['B3']}) & ({pin['A3']} ^ ({total} >> 3))"
        return f"{total} >> {4 if out == 'Co' else k}"
    if kind == "LIB_COMPLEMENTER_4":
        return f"{pin['Cpl']} ? ((~{vec('D', 4)} + {{3'b0, {pin['Two']}}}) >> {k}) : {pin[f'D{k}']}"
    if kind in ("LIB_COMPARATOR_4", "LIB_EQUALITY_4"):
        return f"{vec('A', 4)} {dict(LT='<', EQ='==', GT='>')[out]} {vec('B', 4)}"
    if kind == "LIB_MULTIPLIER_2":
        return f"({vec('A', 2, 4)} * {vec('B', 2, 4)}) >> {k}"
    if kind == "LIB_MULTIPLIER_4":
        a, b = ("{" + f"{{4{{{pin['s' + x]} & {pin[x + '3']}}}}}, " + vec(x, 4)[1:] for x in "AB")
        return f"({a} * {b}) >> {k}"
    raise KeyError(kind)


# ---------------------------------------------------------------- parts with memory

BIQUINARY = [0, 1, 2, 3, 4, 8, 9, 10, 11, 12]


def _width(kind: str) -> int:
    return 8 if kind.endswith("8") else 4


def lib_start(kind: str):
    """State before anything is known: a number for counters, a list of bits (MSB first) for registers, a bit for flip-flops."""
    return [None] * _width(kind) if kind.startswith("LIB_REGISTER") else None


def active_edge(kind: str) -> tuple[int, int]:
    return (1, 0) if kind.endswith("_NET") else (0, 1)


def _sr(q, s, r):
    if s == 0 and r == 0:
        return q
    if s == 1 and r == 0 or s is None and r == 0 and q == 1:
        return 1
    if s == 0 and r == 1 or s == 0 and r is None and q == 0:
        return 0
    return None


def lib_seq(kind: str, q, now: dict, pre: dict, edge: bool):
    """Next state. `now` are the current pin values (asynchronous pins, latches), `pre` those just before the clock edge."""
    if kind.startswith(("LIB_FF", "LIB_LATCH")):
        pr, clr = now.get("PR'"), now.get("CL'")
        if pr == 0 or clr == 0:
            return None if pr == clr else int(pr == 0)
        if pr is None or clr is None:
            return None
        if kind == "LIB_LATCH_SR":
            return _sr(q, now.get("S"), now.get("R"))
        if kind.startswith("LIB_LATCH"):
            new = now.get("D") if kind == "LIB_LATCH_D" else _sr(q, now.get("S"), now.get("R"))
            en = now.get("En")
            return new if en == 1 else q if en == 0 or new == q else None
        if not edge:
            return q
        e, d = pre.get("E"), pre.get("D")
        return d if e == 1 else q if e == 0 or d == q else None
    width = _width(kind)
    register = kind.startswith("LIB_REGISTER")
    if now.get("CL'") != 1:
        known = now.get("CL'") == 0
        return ([0] * width if known else [None] * width) if register else (0 if known else None)
    if not edge:
        return q
    if register:
        parallel = [pre.get(f"P{i}") for i in range(width - 1, -1, -1)]
        if "UNIV" in kind:
            mode = num([pre.get("S1"), pre.get("S0")])
            if mode is None:
                return [None] * width
            return [q, [pre.get("InR"), *q[:-1]], [*q[1:], pre.get("InL")], parallel][mode]  # hold, right, left, load
        if "PISO" in kind and pre.get("LD") != 0:
            return parallel if pre.get("LD") == 1 else [None] * width  # measured: LD loads even while E is 0
        new = parallel if "PIPO" in kind else [pre.get("In") if "SIPO" in kind else 0, *q[:-1]]
        e = pre.get("E")
        return new if e == 1 else q if e == 0 else [a if a == b else None for a, b in zip(new, q)]
    if "_CNT" in kind:
        if pre.get("LD") == 1:
            return num([pre.get(f"P{i}") for i in range(width - 1, -1, -1)])
        if pre.get("LD") is None:
            return None
    enables = {"LIB_COUNTER_UCNT4": [], "LIB_COUNTER_BCD": ["Et"], "LIB_COUNTER_BQN": ["Et"], "LIB_COUNTER_CNT4": ["En", "Et"], "LIB_COUNTER_CNT8": ["En", "Et"]}.get(kind, ["En"])
    on = [pre.get(e) for e in enables]
    if 0 in on:
        return q
    ud = pre.get("U/D'") if "_CNT" in kind or "_DCNT" in kind else 1
    if None in on or ud is None or q is None:
        return None
    if kind == "LIB_COUNTER_BCD":
        return 0 if q == 9 else (q + 1) % 16
    if kind == "LIB_COUNTER_BQN":
        return BIQUINARY[(BIQUINARY.index(q) + 1) % 10]
    return (q + (1 if ud == 1 else -1)) % (1 << width)


def lib_state_outputs(kind: str, q, now: dict) -> dict:
    """Output pin values for a state. The terminal count TC also depends on input pins, without waiting for a clock edge."""
    if kind.startswith(("LIB_FF", "LIB_LATCH")):
        return {"Q": q, "QN": _not(q)}
    if kind.startswith("LIB_REGISTER"):
        return {"Q0": q[-1]} if "PISO" in kind else _named("Q", q)
    width = _width(kind)
    ud = now.get("U/D'") if "_CNT" in kind or "_DCNT" in kind else 1
    top = {"LIB_COUNTER_BCD": 9, "LIB_COUNTER_BQN": 12}.get(kind, (1 << width) - 1)
    last = None if q is None or ud is None else q == (top if ud == 1 else 0)
    gate = now.get("Et") if "_CNT" in kind or kind.endswith(("BCD", "BQN")) else 1  # measured: Et = 0 holds TC at 0; En does not matter
    return {**_named("Q", _bits(q, width)), "TC": 0 if last is False or gate == 0 else None if last is None else gate}


def asynchronous(pin: dict, clear: str, preset: str | None, reg: str, zero: str, one: str = "") -> tuple[list[str], str]:
    """(signals to add to the sensitivity list, start of the if-chain) for active-low clear and preset pins; fixed ones are left out."""
    events, chain = [], ""
    for name, value in ((clear, zero), (preset, one)):
        if name and pin[name] != "1'b1":
            if "'b" not in pin[name]:
                events.append(f"negedge {pin[name]}")
            chain += f"if (!{pin[name]}) {reg} <= {value}; else "
    return events, chain


def verilog_state(kind: str, pin: dict, reg: str) -> tuple[list[str], dict[str, str]]:
    """(lines, output pin name -> expression) for a part with memory. pin: input pin name -> signal, reg: name of its register."""
    if kind.startswith(("LIB_FF", "LIB_LATCH")):
        events, chain = asynchronous(pin, "CL'", "PR'", reg, "1'b0", "1'b1")
        if kind.startswith("LIB_FF"):
            edge = "negedge" if kind.endswith("_NET") else "posedge"
            sens = " or ".join([edge + " " + pin["Ck"], *events])
            body = f"  always @({sens}) {chain}if ({pin['E']}) {reg} <= {pin['D']};"
        else:
            new = pin.get("D") or f"({pin['S']} == {pin['R']}) ? ({pin['S']} ? 1'bx : {reg}) : {pin['S']}"
            enable = pin.get("En", "1'b1")
            body = f"  always @* {chain}if ({enable}) {reg} <= {new};"
        return [f"  reg {reg};", body], {"Q": reg, "QN": f"~{reg}"}
    n = _width(kind)
    top = f"{reg}[{n - 1}:1]"
    low = f"{reg}[{n - 2}:0]"
    load = "{" + ", ".join(pin.get(f"P{i}", "") for i in range(n - 1, -1, -1)) + "}"
    events, chain = asynchronous(pin, "CL'", None, reg, f"{n}'d0")
    if kind.startswith("LIB_REGISTER"):
        if "UNIV" in kind:
            step = (f"case ({{{pin['S1']}, {pin['S0']}}}) 2'b01: {reg} <= {{{pin['InR']}, {top}}}; 2'b10: {reg} <= {{{low}, {pin['InL']}}}; "
                    f"2'b11: {reg} <= {load}; default: {reg} <= {reg}; endcase")
        elif "PISO" in kind:
            step = f"if ({pin['LD']}) {reg} <= {load}; else if ({pin['E']}) {reg} <= {{1'b0, {top}}};"
        else:
            new = load if "PIPO" in kind else f"{{{pin['In']}, {top}}}"
            step = f"if ({pin['E']}) {reg} <= {new};"
        out = {"Q0": f"{reg}[0]"} if "PISO" in kind else {f"Q{i}": f"{reg}[{i}]" for i in range(n)}
    else:
        ud = pin.get("U/D'")
        ten = kind.endswith(("BCD", "BQN"))
        last = 12 if kind.endswith("BQN") else 9 if ten else (1 << n) - 1
        if ten:
            jump = f"{reg} == 4'd4 ? 4'd8 : " if kind.endswith("BQN") else ""
            count = f"{reg} == 4'd{last} ? 4'd0 : {jump}{reg} + 4'd1"
        else:
            count = f"{ud} ? {reg} + {n}'d1 : {reg} - {n}'d1" if ud else f"{reg} + {n}'d1"
        on = " & ".join(pin[e] for e in ("En", "Et") if e in pin)
        step = (f"if ({pin['LD']}) {reg} <= {load}; else " if "LD" in pin else "") + (f"if ({on}) " if on else "") + f"{reg} <= {count};"
        done = f"({ud} ? {reg} == {n}'d{last} : {reg} == {n}'d0)" if ud else f"({reg} == {n}'d{last})"
        out = {f"Q{i}": f"{reg}[{i}]" for i in range(n)} | {"TC": done + (f" & {pin['Et']}" if "Et" in pin else "")}
    sens = " or ".join([f"posedge {pin['Ck']}", *events])
    return [f"  reg [{n - 1}:0] {reg};", f"  always @({sens}) {chain}{step}"], out
