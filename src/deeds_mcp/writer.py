"""Creating and editing .pbs files: layout, routing and the create/edit/rename tools."""
from __future__ import annotations

import itertools
from pathlib import Path
import re
import struct

from .analysis import check_circuit
from .app import WRITES_NEW_FILE, mcp
from .desktop import opens_in_deeds
from .layout import Node, Pin, arrange
from .library import LEVELS, LIB, LIB_TYPES, side
from .pbs import BUF, BUTTON, CLOCK, DIPS, Circuit, FF_PINS, GATES, INPUT, JUNCTION, NOT, OUTPUT, WIRE


# ---------------------------------------------------------------- writing

GATE_BASE = {v: k for k, v in GATES.items()}  # for XNOR this is the last one, 0x7800
GATE_PINS = {2: [(2, -6), (3, -2)], 3: [(2, -6), (1, -4), (3, -2)], 4: [(4, -8), (2, -6), (3, -2), (5, 0)],
             5: [(4, -8), (2, -6), (1, -4), (3, -2), (5, 0)], 6: [(6, -10), (4, -8), (2, -6), (3, -2), (5, 0), (7, 2)],
             8: [(8, -12), (6, -10), (4, -8), (2, -6), (3, -2), (5, 0), (7, 2), (9, 4)]}
SINGLE = {"NOT": NOT, "BUF": BUF}
FIXED = {"HIGH": "=1", "LOW": "=0"}  # sources for layout() that stand for DEEDS's High Level and Low Level parts
LABEL = re.compile(r"[A-Za-z0-9_!+\-]{1,16}")


def new_file(path: str) -> Path:
    p = Path(path).expanduser()
    if p.suffix.lower() != ".pbs":
        raise ValueError("The new file must end in .pbs")
    if p.exists():
        raise ValueError(f"{p} already exists; choose a new name")
    if not p.parent.is_dir():
        raise ValueError(f"Folder does not exist: {p.parent}")
    return p


def save_new(p: Path, data: bytes) -> None:
    with open(p, "xb") as f:
        f.write(data)


def check_label(name: str) -> str:
    if not LABEL.fullmatch(name):
        raise ValueError(f"Label '{name}' must be 1-16 letters, digits or _ ! + -")
    return name


CLOCK_TAIL = bytes.fromhex("ffffffff46000000000000004e850300010000000d0000005465737453657175656e636531000000004600000000000000000000000000000000000000")  # copied from a DEEDS-written clock; period/phase fields are not decoded


def encode(p: dict) -> bytes:
    b = b"\xff\x0f" + struct.pack("<HII", p["code"], p["id"], p["orient"])
    if p["code"] == WIRE:
        b += struct.pack("<5I", *p["xy"], 1)
    elif p["code"] == JUNCTION:
        b += struct.pack("<3I", 7, *p["xy"]) + b"\xff" * 12
    else:
        b += struct.pack("<2I", *p["xy"]) + b"\xff" * 12
    label = p["label"].encode("ascii")
    b += b"\0\0\xff\xff" + struct.pack("<I", len(label)) + label + bytes(4)
    for pin, (far_pin, flag, q) in sorted(p["links"].items()):
        b += struct.pack("<IBBHI", pin, far_pin, flag, q["code"], q["id"])
    if p["code"] == CLOCK:  # tail cloned from a DEEDS-written clock (period/phase fields are not decoded)
        v = 50 + round(p.get("period", 200) / 10)
        return b + CLOCK_TAIL[:4] + struct.pack("<I", v) + CLOCK_TAIL[8:]
    b += b"\xff" * 4 + (bytes(4) if p["code"] in (INPUT, BUTTON, *DIPS) else b"\xff" * 4)  # inputs start at 0
    b += struct.pack("<I", 200000)  # purpose unknown; mid-range of values seen in real files
    if p["code"] == INPUT and p.get("seq"):
        name = b"TestSequence1"
        durs = p["seq"]
        return b + struct.pack("<II", 1, len(name)) + name + bytes(4) + b"\xff" * 4 + bytes(8) + struct.pack(
            f"<I{len(durs)}I", len(durs), *durs) + bytes(4)
    return b + bytes(8)


FF_CODE = {("D", "PET"): 0x2100, ("D", "NET"): 0x2110, ("JK", "PET"): 0x2150, ("JK", "NET"): 0x2160}
# input pin -> (pin number, dx, dy) of the wire end, relative to the part position; read from DEEDS-written files
FF_IN = {"D": {"CLK": (1, -2, -6), "D": (2, -2, -10), "PR": (4, 6, -14), "CLR": (5, 6, 2)},
         "JK": {"CLK": (1, -2, -6), "J": (2, -2, -10), "K": (3, -2, -2), "PR": (4, 6, -14), "CLR": (5, 6, 2)}}
FF_OUT = {"Q": (6, 14, -10), "QN": (7, 14, -2)}


def gate_node(name: str, kind: str, srcs: list[str]) -> Node:
    if not (kind in SINGLE and len(srcs) == 1 or kind in GATE_BASE and len(srcs) in GATE_PINS):
        raise ValueError(f"{name}: {kind} with {len(srcs)} input(s) is not supported (NOT and BUF take 1, others 2, 3, 4, 5, 6 or 8)")
    code, pins, width = (SINGLE[kind], [(1, -4)], 10) if kind in SINGLE else (GATE_BASE[kind] + 16 * len(srcs), GATE_PINS[len(srcs)], 14)
    ins = [Pin(n, -2, dy, s) for (n, dy), s in zip(pins, srcs)]
    return Node(name, code, ins, [Pin(0, width, -4, name)], max(10, 2 - ins[0].dy), max(2, ins[-1].dy + 2), width)


def ff_node(name: str, kind: str, edge: str, srcs: dict[str, str]) -> Node:
    if (kind, edge) not in FF_CODE:
        raise ValueError(f"{name}: unknown flip-flop {kind} {edge}")
    bad = set(srcs) - set(FF_IN[kind])
    if bad:
        raise ValueError(f"{name}: {kind} flip-flop has no pin {sorted(bad)} (pins: {sorted(FF_IN[kind])})")
    for need in {"D": ["D", "CLK"], "JK": ["J", "K", "CLK"]}[kind]:
        if need not in srcs:
            raise ValueError(f"{name}: pin {need} must be connected")
    return Node(name, FF_CODE[kind, edge], [Pin(*FF_IN[kind][k], s) for k, s in srcs.items()],
                [Pin(n, dx, dy, f"{name}.{o}") for o, (n, dx, dy) in FF_OUT.items()], 18, 4, 14)


def lib_type(name: str, kind: str) -> str:
    plain = re.sub(r"[^A-Z0-9]", "", str(kind).upper())
    for k in LIB_TYPES:
        if plain == k.replace("_", ""):
            return k
    raise ValueError(f"{name}: unknown part type '{kind}' (types: {', '.join(LIB_TYPES)})")


def lib_node(name: str, kind: str, srcs: dict[str, str]) -> Node:
    """A library part. Pin names may be written without punctuation (CL for CL', UD for U/D')."""
    code = LIB_TYPES[kind]
    _, _, w, h, pins = LIB[code]
    plain = lambda s: re.sub(r"[^A-Z0-9]", "", str(s).upper())
    given = {plain(k): v for k, v in srcs.items()}
    wanted = {plain(nm): nm for nm, _, _, d in pins.values() if d == "in"}
    if len(given) != len(srcs) or set(given) - set(wanted):
        raise ValueError(f"{name}: {kind} has input pins {', '.join(wanted.values())}; got {', '.join(srcs)}")
    missing = [nm for k, nm in wanted.items() if k not in given]
    if missing:
        raise ValueError(f"{name}: connect every input pin of the {kind}; missing {', '.join(missing)} (use HIGH or LOW for a fixed level)")
    ins, outs = [], []
    for n, (nm, dx, dy, d) in pins.items():
        (ins if d == "in" else outs).append(Pin(n, dx, dy, given[plain(nm)] if d == "in" else f"{name}.{nm}"))
    # Pins on the top and bottom leave at different heights, nearest first, so that their wires do not meet. An input on
    # the right side goes over the top, above all the others, and so does the upper of two outputs on the left side; the
    # other one goes below.
    where = {n: side(pin, w, h) for n, pin in pins.items()}
    left = sorted((p for p in outs if where[p.number] == "left"), key=lambda p: p.dy)
    over = sorted((p for p in ins if where[p.number] in ("top", "right")), key=lambda p: p.dx) + left[:-1]
    for k, p in enumerate(over):
        p.row = -h - 2 * k
    ins_below = sorted((p for p in ins if where[p.number] == "bottom"), key=lambda p: p.dx)
    outs_below = sorted((p for p in outs if where[p.number] == "bottom"), key=lambda p: -p.dx) + left[-1:]
    # Inputs leave to the left and outputs to the right, so they share heights unless they would have to pass each other.
    apart = bool(ins_below and outs_below) and max(p.dx for p in ins_below) > min(p.dx for p in outs_below)
    for k, p in enumerate(outs_below):
        p.row = max(2, p.dy) + 2 * (k + apart)
    for k, p in enumerate(ins_below):
        p.row = max(2, p.dy) + 2 * (k + (len(outs_below) + 1) * apart)
    rows = [p.row for p in ins + outs]
    return Node(name, code, ins, outs, max(h, -min(rows)) + 2, max(2, *rows) + 2, w + 2)


def layout(inputs: list[str], clocks: list[str], gates: dict[str, tuple[str, list[str]]],
           ffs: dict[str, tuple[str, str, dict[str, str]]], outputs: dict[str, str],
           seqs: dict[str, list[int]] | None = None, periods: dict[str, int] | None = None,
           libs: dict[str, tuple[str, dict[str, str]]] | None = None,
           buttons: list[str] | None = None, dips: dict[str, int] | None = None) -> tuple[bytes, dict[str, int]]:
    """Check, place and route a circuit. Returns the file contents and the part id of each gate, flip-flop and library part.

    ffs: name -> (kind 'D' or 'JK', edge 'PET' or 'NET', {pin name: source}). A flip-flop's outputs are the nets
    'name.Q' and 'name.QN'. seqs: switch name -> segment durations in ps (start at 0, alternating).
    libs: name -> (type from LIB_TYPES, {pin name: source}); their outputs are nets such as 'name.Q3'.
    periods: clock name -> period in ns. dips: label -> 4 or 8; the switches are the nets 'label.0' (top), 'label.1', ...
    The sources in FIXED become High Level and Low Level parts.
    """
    seqs, libs, periods, buttons, dips = seqs or {}, libs or {}, periods or {}, buttons or [], dips or {}
    for n in (*inputs, *buttons, *dips, *clocks, *outputs):
        check_label(n)
    for name, n in dips.items():
        if n not in DIPS.values():
            raise ValueError(f"{name}: a dip switch has 4 or 8 switches, not {n}")
    if not (inputs or clocks or buttons or dips) or not outputs:
        raise ValueError("A circuit needs at least one input (or clock) and one output")
    names = [*inputs, *buttons, *dips, *clocks, *gates, *ffs, *libs]
    if len(set(names)) != len(names):
        raise ValueError("Input, clock, gate, flip-flop and part names must all be different")
    if (ffs or libs or dips) and any("." in n for n in names):
        raise ValueError("Names may not contain '.'")
    if len(gates) + len(ffs) + len(libs) > 300:
        raise ValueError("Too many parts (limit 300)")
    nodes = [gate_node(g, kind, srcs) for g, (kind, srcs) in gates.items()] + [ff_node(f, *spec) for f, spec in ffs.items()]
    nodes += [lib_node(u, *spec) for u, spec in libs.items()]
    levers = {name: [f"{name}.{k}" for k in range(n)] for name, n in dips.items()}
    nets = {*inputs, *buttons, *clocks, *itertools.chain(*levers.values()), *(p.net for n in nodes for p in n.outs)}
    fixed = [k for k, s in FIXED.items() if s in outputs.values() or any(p.net == s for n in nodes for p in n.ins)]
    nets |= {FIXED[k] for k in fixed}
    for where, s in [(f"{n.name}: ", p.net) for n in nodes for p in n.ins] + [(f"Output {o}: ", s) for o, s in outputs.items()]:
        if s not in nets:
            raise ValueError(f"{where}Unknown source '{s}'" + (" (outputs of flip-flops and parts are written name.Q, name.QN, name.Q3, ..., and a dip switch has name.0, name.1, ...)" if ffs or libs or dips else ""))
    for k in seqs:
        if k not in inputs:
            raise ValueError(f"A test sequence can only be given to a switch, not '{k}'")

    # Switches and outputs may share a label with a gate or with each other, so their node names get a prefix.
    sources = [Node(f"in {i}", INPUT, [], [Pin(0, 14, -4, i)], 12, 2, 14, i, {"seq": seqs.get(i)}) for i in inputs]
    sources += [Node(f"in {i}", BUTTON, [], [Pin(0, 14, -4, i)], 12, 2, 14, i) for i in buttons]
    codes = {n: code for code, n in DIPS.items()}
    sources += [Node(f"in {i}", codes[len(s)], [], [Pin(k, 12, -2 * (len(s) - k), net) for k, net in enumerate(s)], 2 * len(s) + 6, 2, 12, i) for i, s in levers.items()]
    sources += [Node(f"in {i}", CLOCK, [], [Pin(0, 14, -4, i)], 14, 4, 14, i, {"period": periods.get(i, 200)}) for i in clocks]
    for k in fixed:
        _, _, w, h, pins = LIB[LEVELS[k]]
        _, dx, dy, _ = pins[0]
        sources.append(Node(f"level {k}", LEVELS[k], [], [Pin(0, dx, dy, FIXED[k], dy - 2 if k == "LOW" else dy)], h + 4, 4, w))
    sinks = [Node(f"out {o}", OUTPUT, [Pin(1, -6, -4, s)], [], 12, 4, 14, o) for o, s in outputs.items()]
    parts, ids = arrange(sources, nodes, sinks)
    # view, grid, 5 zero fields, default-sequence name length, FPGA pin count, FPGA board, part count
    head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0")
    head += struct.pack("<11I", 0, 5, 20, 0, 0, 0, 0, 0, 0, 0, len(parts))
    return head + b"".join(map(encode, parts)), {n: ids[n] for n in (*gates, *ffs, *libs)}


# DEEDS work areas in grid units (the dashed border measured on an A4 vertical page: 400 x 567; sizes scale with cm).
_PAGES = [("A5", 14.8, 21.0), ("A4", 21.0, 29.7), ("A3", 29.7, 42.0), ("A2", 42.0, 59.4)]


def page_fit(c: Circuit) -> dict:
    """Size of the circuit in grid units and the smallest DEEDS work area (File > Work Area Setup) that holds it."""
    xs, ys = [0], [0]
    for p in c.parts.values():
        if p.geom:
            xs += list(p.geom[0::2]) if len(p.geom) == 4 else [p.geom[0]]
            ys += list(p.geom[1::2]) if len(p.geom) == 4 else [p.geom[1]]
        else:
            xs.append(p.x + 16)
            ys.append(p.y + 16)
    w, h = max(xs) + 8, max(ys) + 8
    u = 400 / 21.0
    fits = [(a * b, f"{n} {o}") for n, a, b in _PAGES for o, (pw, ph) in (("vertical", (a, b)), ("horizontal", (b, a)))
            if w <= pw * u and h <= ph * u]
    best = min(fits)[1] if fits else None
    out = {"size_units": [w, h], "fits_default_a4_vertical": w <= u * 21.0 and h <= u * 29.7}
    if out["fits_default_a4_vertical"]:
        return out
    out["smallest_work_area"] = best
    if best:
        out["warning"] = (f"This circuit is {w} x {h} grid units, larger than DEEDS's default A4 vertical work area (400 x 567), "
                          f"so part of it would be cut off. In DEEDS choose File > Work Area Setup > {best} (then Save As).")
    else:
        out["warning"] = f"This circuit is {w} x {h} grid units, larger than the biggest DEEDS work area (A2)."
    return out


def file_checks(path: Path) -> dict:
    """The checks every written file gets before it is handed over: does DEEDS load it, and is the wiring complete?"""
    opens, issues = opens_in_deeds(str(path)), check_circuit(str(path))["issues"]
    out = {"opens_in_deeds": opens, "wiring_problems": issues}
    if opens is False:
        out["do_not_use"] = "DEEDS could not load this file. Do not hand it over; report the problem instead."
    return out


def summary(path: Path, ids: dict[str, int]) -> dict:
    c = Circuit(str(path))
    if c.warnings:
        raise ValueError("Written file failed its read-back check: " + "; ".join(c.warnings))
    return {"created": str(path), "inputs": [i.name for i in c.inputs], "outputs": [o.name for o in c.outputs],
            "gates": len(c.gates), "names_in_file": {name: c.parts[i].name for name, i in ids.items()}, "page": page_fit(c), **file_checks(path),
            "note": "Unstamped file in DEEDS format 1.036. DEEDS converts it when you save it."}


def unique(items: list[dict], what: str) -> dict[str, dict]:
    seen = {}
    for item in items:
        if item["name"] in seen:
            raise ValueError(f"Duplicate {what} name '{item['name']}'")
        seen[item["name"]] = item
    return seen


INNER = {"NAND": "AND", "NOR": "OR", "XNOR": "XOR"}


def split_wide(gates: dict[str, tuple[str, list[str]]], taken: set[str]) -> dict[str, tuple[str, list[str]]]:
    """Build gates with 7 inputs or more than 8 from smaller ones: the inner gates do not invert, the last one may."""
    out = {}
    for name, (kind, srcs) in gates.items():
        fresh = (n for k in itertools.count(1) if (n := f"{name}_{k}") not in taken)
        while kind in GATE_BASE and len(srcs) > 2 and len(srcs) not in GATE_PINS:
            groups = []
            while srcs:
                size = min(len(srcs), 8) if len(srcs) != 7 else 6
                groups.append(srcs[:size])
                srcs = srcs[size:]
            for g in groups:
                if len(g) > 1:
                    inner = next(fresh)
                    out[inner] = (INNER.get(kind, kind), g)
                    g = [inner]
                srcs = srcs + g
        out[name] = (kind, srcs)
    return out


def flipflop(name: str, f: dict, source) -> tuple[str, str, dict[str, str]]:
    """A flip-flop as layout() wants it, from the form that the tools take."""
    f = {k: v for k, v in f.items() if k != "name"}
    kind, edge = str(f.pop("type", "")).upper(), str(f.pop("edge", "PET")).upper()
    f = {k: source(v) for k, v in f.items()}
    if kind == "T":
        if "T" not in f:
            raise ValueError(f"{name}: a T flip-flop needs a T source")
        f["J"] = f["K"] = f.pop("T")
        kind = "JK"
    # DEEDS reads an unconnected PR or CLR as unknown, and then so is Q.
    return kind, edge, {**f, **{pin: FIXED["HIGH"] for pin in ("PR", "CLR") if pin not in f}}


def library_part(name: str, u: dict, source) -> tuple[str, dict[str, str]]:
    """A library part as layout() wants it, from the form that the tools take. Pin names lose their punctuation."""
    kind = lib_type(name, u.get("type", ""))
    pins = {}
    for k, v in u.get("pins", {}).items():
        k = re.sub(r"[^A-Z0-9]", "", str(k).upper())
        k = "CL" if k == "CLR" else k
        if k in pins:
            raise ValueError(f"{name}: pin {k} is given twice")
        pins[k] = source(v)
    if LIB[LIB_TYPES[kind]][0].startswith(("FF", "LATCH")):  # preset and clear are optional, as in flipflops
        pins = {"PR": FIXED["HIGH"], "CL": FIXED["HIGH"], **pins}
    return kind, pins


def period(ns: int) -> int:
    if not 200 <= ns <= 2000 or ns % 10:
        raise ValueError("clock_period_ns must be a multiple of 10 between 200 and 2000")
    return ns


@mcp.tool(title="Create circuit", annotations=WRITES_NEW_FILE)
def create_circuit(path: str, inputs: list[str], gates: list[dict], outputs: dict[str, str],
                   clocks: list[str] = [], flipflops: list[dict] = [], sequences: dict[str, list[float]] = {},
                   clock_period_ns: int = 200, parts: list[dict] = [],
                   buttons: list[str] = [], dip_switches: dict[str, int] = {}) -> dict:
    """Create a new .pbs circuit, automatically placed and wired. Never overwrites a file.

    inputs: switch labels. gates: [{"name": "n1", "type": "NAND", "inputs": ["A", "B"]}, ...] where each
    input is a switch or gate name (loops such as latches are allowed). outputs: {"Sum": "n1"}.
    Types: NOT, BUF (1 input); AND NAND OR NOR XOR XNOR (2 or more inputs; DEEDS has gates with 2, 3, 4, 5, 6
    and 8 inputs, and any other number is built from several of them).
    HIGH and LOW can be used as a source anywhere: they add DEEDS's fixed High Level or Low Level.
    buttons: labels of push-buttons, which are 1 while held down. dip_switches: {"SW": 4} or {"SW": 8}; its switches are the
    sources "SW.0" (the top one), "SW.1", ...
    clocks: clock labels (usable as sources). flipflops: [{"name": "ff1", "type": "D" | "JK" | "T", "edge": "PET"
    (default) | "NET", "D": src, "CLK": src, "PR": src, "CLR": src}] (JK uses J and K, T uses T; PR and CLR are
    optional and active low; an omitted one is connected to HIGH, because DEEDS reads an unconnected one as unknown).
    Flip-flop outputs are the sources "ff1.Q" and "ff1.QN". A T flip-flop is built as a
    JK with J and K tied together. sequences: {"D": [300, 700, 500]} gives a switch a saved test sequence of
    alternating segment lengths in ns (starting from 0).
    clock_period_ns: period of every clock, a multiple of 10 from 200 to 2000 (DEEDS offers 200 nS upward; only 200
    and 250 were checked against DEEDS).
    parts: library parts, [{"name": "u1", "type": "CNT4", "pins": {"Ck": "CLK", "CL": "R", "LD": "LOW", ...}}]. Connect every
    input pin. Outputs are sources such as "u1.Q3". In pin names a trailing ' (active low) may be left out for inputs, and
    P3..P0 means P3, P2, P1, P0. Clocks act on the rising edge unless noted; CL clears at once. Types: inputs -> outputs:
    UCNT4: Ck, CL -> Q3..Q0, TC. ECNT4: + En. DCNT4, DCNT8: + En, UD (1 = up). BCD, BIQUINARY: + Et (decade counters).
    CNT4, CNT8: Ck, CL, LD, UD, En, Et, P3..P0 (P7..P0) -> Q3..Q0 (Q7..Q0), TC.
    UNIV4, UNIV8: Ck, CL, S1, S0 (00 hold, 01 shift right, 10 shift left, 11 load), InR, InL, P3..P0 -> Q3..Q0.
    PIPO4/8: Ck, CL, E, P3..P0 -> Q3..Q0. PISO4/8: Ck, CL, E, LD, P3..P0 -> Q0. SIPO4/8: Ck, CL, E, In -> Q3..Q0.
    E_PET, E_NET (D flip-flop with enable, rising or falling edge): Ck, D, E. SR: S, R. SR_LATCH: En, S, R. D_LATCH: En, D.
    These have optional PR and CL; outputs Q, QN.
    DEC2_4, DEC3_8, DEC4_16, DEC5_32: A1 A0 ..., EN -> Y0... DEC138: A2..A0, S0, S1, S2 (S1, S2 active low) -> Y0'..Y7'.
    ENC147: I1..I9 -> Q3'..Q0' (all active low). MUX2_1 ... MUX32_1: I0..., S0... -> Q. DEMUX1_2 ... DEMUX1_32: IN, S0... -> Q0...
    HALF_ADDER: A, B -> S, Co. FULL_ADDER: + Ci. ADDER4: A3..A0, B3..B0, Ci -> S3..S0, Co, Ov.
    COMPLEMENTER4: D3..D0, Cpl, Two -> C3..C0. COMPARATOR4: A3..A0, B3..B0 -> LT, EQ, GT. EQUALITY4: -> EQ.
    MULTIPLIER2: A1 A0 B1 B0 -> M3..M0. MULTIPLIER4: A3..A0, B3..B0, sA, sB (1 = signed) -> M7..M0.
    names_in_file maps your gate, flip-flop and part names to the names other tools use (g1, ff1, u1, ...).
    The file is then loaded in DEEDS, out of sight, if DEEDS is installed (opens_in_deeds), and its wiring is checked
    (wiring_problems). Before handing it over, run verify_in_deeds if DEEDS is installed, and check the design with truth_table,
    simulate or timing_diagram.
    """
    p = new_file(path)
    net, ffs, libs = unique(gates, "gate"), unique(flipflops, "flip-flop"), unique(parts, "part")
    taken = {*inputs, *buttons, *clocks, *net, *ffs, *libs}

    def source(s):
        """HIGH and LOW are fixed levels, unless the circuit has something of that name."""
        return FIXED.get(str(s).upper(), s) if s not in taken else s

    wide = split_wide({name: (str(g["type"]).upper(), [source(s) for s in g["inputs"]]) for name, g in net.items()}, taken)
    seqs = {k: [round(float(v) * 1000) for v in vs] for k, vs in sequences.items()}
    data, ids = layout(inputs, clocks, wide, {name: flipflop(name, f, source) for name, f in ffs.items()}, {o: source(s) for o, s in outputs.items()},
                       seqs, dict.fromkeys(clocks, period(clock_period_ns)), {name: library_part(name, u, source) for name, u in libs.items()}, buttons, dip_switches)
    save_new(p, data)
    return summary(p, {name: i for name, i in ids.items() if name in taken})


def describe(c: Circuit) -> dict:
    """What layout() needs to write the circuit again, using the names that read_circuit shows."""
    made = {}
    for f in c.ffs:
        made |= {c.ff_net(f, pin): f"{f.name}.{o}" for pin, o in (("q", "Q"), ("qb", "QN"))}
    for u in c.libs:
        made |= {c.lib_net(u, nm): f"{u.name}.{nm}" for nm, _, _, d in LIB[u.code][4].values() if d == "out"}

    def src(net):
        names = {FIXED[d.kind[10:]] if d in c.levels else d.name for d in c.sources(net) if d not in c.libs} | ({made[net]} if net in made else set())
        if net is None or len(names) != 1:
            raise ValueError("Circuit has an unconnected or shorted pin; see check_circuit.")
        return names.pop()

    ffs, libs, types = {}, {}, {code: t for t, code in LIB_TYPES.items()}
    for f in c.ffs:
        pins = {pin: c.ff_net(f, pin) for pin in FF_PINS[f.ff[0]] if pin not in ("q", "qb")}
        ffs[f.name] = (*f.ff, {pin.upper(): FIXED["HIGH"] if net is None and pin in ("pr", "clr") else src(net) for pin, net in pins.items()})
    for u in c.libs:
        libs[u.name] = (types[u.code], {re.sub(r"[^A-Z0-9]", "", nm.upper()): src(c.lib_net(u, nm)) for nm, _, _, d in LIB[u.code][4].values() if d == "in"})
    return {"inputs": [i.name for i in c.inputs if i.kind == "INPUT"], "buttons": [i.name for i in c.inputs if i.kind == "BUTTON"],
            "dips": {p.name: DIPS[p.code] for p in c.dips}, "clocks": [k.name for k in c.clocks],
            "gates": {g.name: (g.kind, [src(n) for n in c.gate_nets(g)]) for g in c.gates}, "ffs": ffs, "libs": libs,
            "outputs": {o.name: src(c.out_net(o)) for o in c.outputs},
            "seqs": {i.name: i.seq[1] for i in c.inputs if i.seq}, "periods": {k.name: k.period_ns or 200 for k in c.clocks}}


@mcp.tool(title="Edit circuit", annotations=WRITES_NEW_FILE)
def edit_circuit(path: str, new_path: str, set_gates: list[dict] = [], remove_gates: list[str] = [],
                 add_inputs: list[str] = [], remove_inputs: list[str] = [],
                 set_outputs: dict[str, str] = {}, remove_outputs: list[str] = [],
                 set_flipflops: list[dict] = [], set_parts: list[dict] = [], remove_parts: list[str] = [],
                 add_clocks: list[str] = [], add_buttons: list[str] = [], add_dip_switches: dict[str, int] = {},
                 sequences: dict[str, list[float]] = {}, clock_period_ns: int = 0) -> dict:
    """Change an unstamped circuit (one made by create_circuit and not yet saved in DEEDS); writes a new file.

    Use names from read_circuit (g1, ff1, u1, ...); everything is in the format of create_circuit. set_gates, set_flipflops and
    set_parts add something, or replace what has that name. A flip-flop or part that exists already may be given in part:
    {"name": "u1", "pins": {"LD": "g2"}} or {"name": "ff1", "D": "g3"} changes only that pin. remove_parts removes flip-flops and
    library parts; remove_inputs removes switches, push-buttons, dip switches and clocks. Whatever used a removed source must
    be changed or removed too. sequences replaces the test sequences of those switches ([] removes one); clock_period_ns
    changes the period of every clock (0 keeps them).
    The drawing is laid out again, text notes are dropped, and gates, flip-flops and parts may be renumbered: names_in_file maps
    the names used here to the new ones. Unconnected PR and CLR pins are connected to HIGH. Files saved by DEEDS carry
    authorship stamps and are refused: use rename_labels, or edit those in DEEDS.
    """
    c, p = Circuit(path), new_file(new_path)
    if c.stamped:
        raise ValueError("This file has DEEDS authorship stamps, so its parts can't be changed here. Edit it in DEEDS, or use rename_labels.")
    if c.unsupported or c.displays or c.warnings:
        raise ValueError("This circuit contains parts that can't be rewritten; see check_circuit.")
    d = describe(c)
    for names, pools in ((remove_gates, ["gates"]), (remove_inputs, ["inputs", "buttons", "dips", "clocks"]), (remove_outputs, ["outputs"]), (remove_parts, ["ffs", "libs"])):
        for n in names:
            pool = next((d[k] for k in pools if n in d[k]), None)
            if pool is None:
                raise ValueError(f"'{n}' not found")
            pool.remove(n) if isinstance(pool, list) else pool.pop(n)
    d["seqs"] = {k: v for k, v in d["seqs"].items() if k in d["inputs"]}
    d["inputs"] += add_inputs
    d["buttons"] += add_buttons
    d["clocks"] += add_clocks
    if set(add_dip_switches) & set(d["dips"]):
        raise ValueError("A dip switch of that name exists already")
    d["dips"] |= add_dip_switches
    new_gates, new_ffs, new_libs = unique(set_gates, "gate"), unique(set_flipflops, "flip-flop"), unique(set_parts, "part")
    taken = {*d["inputs"], *d["buttons"], *d["clocks"], *d["gates"], *d["ffs"], *d["libs"], *new_gates, *new_ffs, *new_libs}

    def source(s):
        s = re.sub(r"\.Qbar$", ".QN", str(s))  # as read_circuit calls it
        return s if s in taken else FIXED.get(s.upper(), s)

    d["gates"] |= split_wide({n: (str(g["type"]).upper(), [source(s) for s in g["inputs"]]) for n, g in new_gates.items()}, taken)
    for n, f in new_ffs.items():
        old = d["ffs"].get(n)
        if old:  # keep the pins that are not mentioned; the data pins only if the type stays the same
            kind = str(f.get("type", "T" if "T" in f else old[0])).upper()
            kept = {k: v for k, v in old[2].items() if k in ("CLK", "PR", "CLR") or kind == old[0]}
            f = {**kept, "edge": old[1], **f, "type": kind}
        d["ffs"][n] = flipflop(n, f, source)
    for n, u in new_libs.items():
        old = d["libs"].get(n)
        if old and lib_type(n, u.get("type", old[0])) == old[0]:
            given = library_part(n, {"type": old[0], "pins": u.get("pins", {})}, source)[1]
            mentioned = {"CL" if (k := re.sub(r"[^A-Z0-9]", "", str(x).upper())) == "CLR" else k for x in u.get("pins", {})}
            d["libs"][n] = (old[0], old[1] | {k: v for k, v in given.items() if k in mentioned})
        else:
            d["libs"][n] = library_part(n, u, source)
    d["outputs"] |= {o: source(s) for o, s in set_outputs.items()}
    d["seqs"] |= {k: [round(float(v) * 1000) for v in vs] for k, vs in sequences.items()}
    d["seqs"] = {k: v for k, v in d["seqs"].items() if v}
    if clock_period_ns:
        d["periods"] = dict.fromkeys(d["clocks"], period(clock_period_ns))
    data, ids = layout(d["inputs"], d["clocks"], d["gates"], d["ffs"], d["outputs"], d["seqs"], d["periods"], d["libs"], d["buttons"], d["dips"])
    save_new(p, data)
    return summary(p, {n: i for n, i in ids.items() if n in taken})


@mcp.tool(title="Rename labels", annotations=WRITES_NEW_FILE)
def rename_labels(path: str, new_path: str, changes: dict[str, str]) -> dict:
    """Rename switches, push-buttons, dip switches and outputs in a copy of any circuit: {"old": "new"}. All else, stamps included, is unchanged."""
    c, p = Circuit(path), new_file(new_path)
    d = c.path.read_bytes()
    gap = 0 if c.stamped else 33
    for part, new in [(c.pick(old, [i for i in c.inputs if i.code not in DIPS] + c.dips + c.outputs), new) for old, new in changes.items()]:
        check_label(new)
        a, b = part.label.encode("latin-1"), new.encode("ascii")
        key = b"\xff\x0f" + struct.pack("<HI", part.code, part.id)
        want = struct.pack("<I", len(a)) + a
        spots = [m.start() + 69 - gap for m in re.finditer(re.escape(key), d)]
        spots = [q for q in spots if d[q:q + len(want)] == want]
        if len(spots) != 1:
            raise ValueError(f"Could not locate '{part.name}' unambiguously")
        q = spots[0]
        d = d[:q] + struct.pack("<I", len(b)) + b + d[q + len(want):]
    save_new(p, d)
    after = Circuit(str(p))
    return {"created": str(p), "inputs": [i.name for i in after.inputs], "outputs": [o.name for o in after.outputs], "warnings": after.warnings, **file_checks(p)}
