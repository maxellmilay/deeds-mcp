"""Creating and editing .pbs files: layout, routing and the create/edit/rename tools."""
from __future__ import annotations

from pathlib import Path
import re
import struct

from .app import WRITES_NEW_FILE, mcp
from .layout import Node, Pin, arrange
from .pbs import CLOCK, Circuit, GATES, INPUT, JUNCTION, NOT, OUTPUT, WIRE


# ---------------------------------------------------------------- writing

GATE_BASE = {v: k for k, v in GATES.items()}
GATE_PINS = {2: [(2, -6), (3, -2)], 3: [(2, -6), (1, -4), (3, -2)], 4: [(4, -8), (2, -6), (3, -2), (5, 0)]}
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
    b += b"\xff" * 4 + (bytes(4) if p["code"] == INPUT else b"\xff" * 4)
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
    if not (kind == "NOT" and len(srcs) == 1 or kind in GATE_BASE and len(srcs) in GATE_PINS):
        raise ValueError(f"{name}: {kind} with {len(srcs)} input(s) is not supported (NOT takes 1, others 2-4)")
    code, pins, width = (NOT, [(1, -4)], 10) if kind == "NOT" else (GATE_BASE[kind] + 16 * len(srcs), GATE_PINS[len(srcs)], 14)
    return Node(name, code, [Pin(n, -2, dy, s) for (n, dy), s in zip(pins, srcs)], [Pin(0, width, -4, name)], 10, 2, width)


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


def layout(inputs: list[str], clocks: list[str], gates: dict[str, tuple[str, list[str]]],
           ffs: dict[str, tuple[str, str, dict[str, str]]], outputs: dict[str, str],
           seqs: dict[str, list[int]] | None = None, period_ns: float = 200) -> tuple[bytes, dict[str, int]]:
    """Check, place and route a circuit. Returns the file contents and the part id of each gate and flip-flop.

    ffs: name -> (kind 'D' or 'JK', edge 'PET' or 'NET', {pin name: source}). A flip-flop's outputs are the nets
    'name.Q' and 'name.QN'. seqs: switch name -> segment durations in ps (start at 0, alternating).
    """
    seqs = seqs or {}
    for n in (*inputs, *clocks, *outputs):
        check_label(n)
    if not (inputs or clocks) or not outputs:
        raise ValueError("A circuit needs at least one input (or clock) and one output")
    names = [*inputs, *clocks, *gates, *ffs]
    if len(set(names)) != len(names):
        raise ValueError("Input, clock, gate and flip-flop names must all be different")
    if ffs and any("." in n for n in names):
        raise ValueError("Names may not contain '.'")
    if len(gates) + len(ffs) > 300:
        raise ValueError("Too many gates and flip-flops (limit 300)")
    nodes = [gate_node(g, kind, srcs) for g, (kind, srcs) in gates.items()] + [ff_node(f, *spec) for f, spec in ffs.items()]
    nets = {*inputs, *clocks, *(p.net for n in nodes for p in n.outs)}
    for where, s in [(f"{n.name}: ", p.net) for n in nodes for p in n.ins] + [(f"Output {o}: ", s) for o, s in outputs.items()]:
        if s not in nets:
            raise ValueError(f"{where}Unknown source '{s}'" + (" (flip-flop outputs are written name.Q and name.QN)" if ffs else ""))
    for k in seqs:
        if k not in inputs:
            raise ValueError(f"A test sequence can only be given to a switch, not '{k}'")

    # Switches and outputs may share a label with a gate or with each other, so their node names get a prefix.
    sources = [Node(f"in {i}", INPUT, [], [Pin(0, 14, -4, i)], 12, 2, 14, i, {"seq": seqs.get(i)}) for i in inputs]
    sources += [Node(f"in {i}", CLOCK, [], [Pin(0, 14, -4, i)], 14, 4, 14, i, {"period": period_ns}) for i in clocks]
    sinks = [Node(f"out {o}", OUTPUT, [Pin(1, -6, -4, s)], [], 12, 4, 14, o) for o, s in outputs.items()]
    parts, ids = arrange(sources, nodes, sinks)
    # view, grid, 5 zero fields, default-sequence name length, FPGA pin count, FPGA board, part count
    head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0")
    head += struct.pack("<11I", 0, 5, 20, 0, 0, 0, 0, 0, 0, 0, len(parts))
    return head + b"".join(map(encode, parts)), {n.name: ids[n.name] for n in nodes}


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


def summary(path: Path, ids: dict[str, int]) -> dict:
    c = Circuit(str(path))
    if c.warnings:
        raise ValueError("Written file failed its read-back check: " + "; ".join(c.warnings))
    return {"created": str(path), "inputs": [i.name for i in c.inputs], "outputs": [o.name for o in c.outputs],
            "gates": len(c.gates), "names_in_file": {name: c.parts[i].name for name, i in ids.items()}, "page": page_fit(c),
            "note": "Unstamped file in DEEDS format 1.036. DEEDS converts it when you save it."}


@mcp.tool(title="Create circuit", annotations=WRITES_NEW_FILE)
def create_circuit(path: str, inputs: list[str], gates: list[dict], outputs: dict[str, str],
                   clocks: list[str] = [], flipflops: list[dict] = [], sequences: dict[str, list[float]] = {},
                   clock_period_ns: int = 200) -> dict:
    """Create a new .pbs circuit, automatically placed and wired. Never overwrites a file.

    inputs: switch labels. gates: [{"name": "n1", "type": "NAND", "inputs": ["A", "B"]}, ...] where each
    input is a switch or gate name (loops such as latches are allowed). outputs: {"Sum": "n1"}.
    Types: NOT (1 input); AND NAND OR NOR XOR XNOR (2-4 inputs; chain gates for more).
    clocks: clock labels (usable as sources). flipflops: [{"name": "ff1", "type": "D" | "JK" | "T", "edge": "PET"
    (default) | "NET", "D": src, "CLK": src, "PR": src, "CLR": src}] (JK uses J and K, T uses T; PR and CLR are
    optional and active low). Flip-flop outputs are the sources "ff1.Q" and "ff1.QN". A T flip-flop is built as a
    JK with J and K tied together. sequences: {"D": [300, 700, 500]} gives a switch a saved test sequence of
    alternating segment lengths in ns (starting from 0).
    clock_period_ns: period of every clock, a multiple of 10 from 200 to 2000 (DEEDS offers 200 nS upward; only 200
    and 250 were checked against DEEDS).
    names_in_file maps your gate and flip-flop names to the names other tools use for them (g1, ff1, ...).
    Afterwards, verify the result with truth_table, simulate or timing_diagram.
    """
    p = new_file(path)
    if clocks or flipflops or sequences:
        ffs = {}
        inputs, sequences = list(inputs), dict(sequences)
        for f in flipflops:
            f = dict(f)
            for pin in ("PR", "CLR"):
                if str(f.get(pin, "")).upper() == "HIGH":  # tie inactive: a switch that goes high after 1 ns
                    sw = f"{f['name']}_{pin}"
                    inputs.append(sw)
                    sequences[sw] = [1]
                    f[pin] = sw
            name, kind, edge = f.pop("name"), str(f.pop("type")).upper(), str(f.pop("edge", "PET")).upper()
            if name in ffs:
                raise ValueError(f"Duplicate flip-flop name '{name}'")
            if kind == "T":
                if "T" not in f:
                    raise ValueError(f"{name}: a T flip-flop needs a T source")
                f["J"] = f["K"] = f.pop("T")
                kind = "JK"
            ffs[name] = (kind, edge, f)
        net = {g["name"]: (str(g["type"]).upper(), list(g["inputs"])) for g in gates}
        seqs = {k: [round(float(v) * 1000) for v in vs] for k, vs in sequences.items()}
        if not 200 <= clock_period_ns <= 2000 or clock_period_ns % 10:
            raise ValueError("clock_period_ns must be a multiple of 10 between 200 and 2000")
        data, ids = layout(inputs, clocks, net, ffs, outputs, seqs, clock_period_ns)
        save_new(p, data)
        return summary(p, ids)
    net = {}
    for g in gates:
        if g["name"] in net:
            raise ValueError(f"Duplicate gate name '{g['name']}'")
        net[g["name"]] = (str(g["type"]).upper(), list(g["inputs"]))
    data, ids = layout(inputs, [], net, {}, outputs)
    save_new(p, data)
    return summary(p, ids)


@mcp.tool(title="Edit circuit", annotations=WRITES_NEW_FILE)
def edit_circuit(path: str, new_path: str, set_gates: list[dict] = [], remove_gates: list[str] = [],
                 add_inputs: list[str] = [], remove_inputs: list[str] = [],
                 set_outputs: dict[str, str] = {}, remove_outputs: list[str] = []) -> dict:
    """Change an unstamped circuit (one made by create_circuit and not yet saved in DEEDS); writes a new file.

    Use names from read_circuit. set_gates adds a gate, or replaces the one with that name; same format as
    create_circuit. The drawing is laid out again and text notes are dropped. Files saved by DEEDS carry
    authorship stamps and are refused: use rename_labels, or edit those in DEEDS.
    """
    c, p = Circuit(path), new_file(new_path)
    if c.stamped:
        raise ValueError("This file has DEEDS authorship stamps, so its parts can't be changed here. Edit it in DEEDS, or use rename_labels.")
    if c.unsupported or c.warnings or c.ffs or c.clocks or c.libs:
        raise ValueError("This circuit contains parts that can't be rewritten; see check_circuit.")

    def src(net):
        d = c.drivers.get(net, [])
        if len(d) != 1:
            raise ValueError("Circuit has an unconnected or shorted pin; see check_circuit.")
        return d[0].name

    inputs = [i.name for i in c.inputs]
    gates = {g.name: (g.kind, [src(n) for n in c.gate_nets(g)]) for g in c.gates}
    outputs = {o.name: src(c.out_net(o)) for o in c.outputs}
    for names, pool in ((remove_gates, gates), (remove_inputs, inputs), (remove_outputs, outputs)):
        for n in names:
            if n not in pool:
                raise ValueError(f"'{n}' not found")
            pool.remove(n) if isinstance(pool, list) else pool.pop(n)
    inputs += add_inputs
    for g in set_gates:
        gates[g["name"]] = (str(g["type"]).upper(), list(g["inputs"]))
    outputs.update(set_outputs)
    data, ids = layout(inputs, [], gates, {}, outputs)
    save_new(p, data)
    return summary(p, ids)


@mcp.tool(title="Rename labels", annotations=WRITES_NEW_FILE)
def rename_labels(path: str, new_path: str, changes: dict[str, str]) -> dict:
    """Rename switches/outputs in a copy of any circuit: {"old": "new"}. All else, stamps included, is unchanged."""
    c, p = Circuit(path), new_file(new_path)
    d = c.path.read_bytes()
    gap = 0 if c.stamped else 33
    for part, new in [(c.pick(old, c.inputs + c.outputs), new) for old, new in changes.items()]:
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
    return {"created": str(p), "inputs": [i.name for i in after.inputs], "outputs": [o.name for o in after.outputs], "warnings": after.warnings}
