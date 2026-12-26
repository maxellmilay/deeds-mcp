"""Creating and editing .pbs files: layout, routing and the create/edit/rename tools."""
from __future__ import annotations

from pathlib import Path
import itertools
import re
import struct

from .app import WRITES_NEW_FILE, mcp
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


def layout(inputs: list[str], gates: dict[str, tuple[str, list[str]]], outputs: dict[str, str]) -> bytes:
    """Place and route. Each gate owns a horizontal band and each net its own vertical track, so nothing overlaps."""
    names = [*inputs, *gates]
    for n in (*inputs, *outputs):
        check_label(n)
    if not inputs or not outputs:
        raise ValueError("A circuit needs at least one input and one output")
    if len(set(names)) != len(names):
        raise ValueError("Input and gate names must all be different")
    if len(gates) > 300:
        raise ValueError("Too many gates (limit 300)")
    for g, (kind, srcs) in gates.items():
        if not (kind == "NOT" and len(srcs) == 1 or kind in GATE_BASE and len(srcs) in GATE_PINS):
            raise ValueError(f"{g}: {kind} with {len(srcs)} input(s) is not supported (NOT takes 1, others 2-4)")
    for s in [s for _, srcs in gates.values() for s in srcs] + list(outputs.values()):
        if s not in names:
            raise ValueError(f"Unknown source '{s}'")

    level, todo = dict.fromkeys(inputs, 0), dict(gates)
    while todo:
        ready = [g for g, (_, srcs) in todo.items() if all(s in level for s in srcs)]
        if not ready:  # feedback: place the gate with the fewest unresolved sources first
            ready = [min(todo, key=lambda g: sum(s not in level for s in todo[g][1]))]
        for g in ready:
            level[g] = 1 + max((level[s] for s in todo.pop(g)[1] if s in level), default=0)

    parts: list[dict] = []

    def add(code, xy, orient, label=""):
        parts.append({"code": code, "xy": xy, "orient": orient, "label": label, "links": {}})
        return parts[-1]

    def join(a, pa, b, pb):
        def flag(p, pin):
            return 4 if p["code"] == OUTPUT or (p["code"] >= 0x1000 and pin) else 0
        a["links"][pa], b["links"][pb] = (pb, flag(b, pb), b), (pa, flag(a, pa), a)

    source, track = {}, {}
    sinks: dict[str, list] = {n: [] for n in names}  # (part, pin, x, y, return track or None)
    for k, i in enumerate(inputs):
        source[i], track[i] = (add(INPUT, (8 + 16 * k, 8), 3, i), 12 + 16 * k, 22), 12 + 16 * k
    x, y = 16 + 16 * len(inputs), 40
    for lv in range(1, max(level.values()) + 1):
        col = [g for g in gates if level[g] == lv]
        back = {s: x + 4 * k for k, s in enumerate(dict.fromkeys(s for g in col for s in gates[g][1] if level[s] >= lv))}
        x += 4 * len(back) + (4 if back else 0)
        for k, g in enumerate(col):
            kind, srcs = gates[g]
            code, pins, width = (NOT, [(1, -4)], 10) if kind == "NOT" else (GATE_BASE[kind] + 16 * len(srcs), GATE_PINS[len(srcs)], 14)
            p = add(code, (x, y), 0)
            for (pin, dy), s in zip(pins, srcs):
                sinks[s].append((p, pin, x - 2, y + dy, back.get(s)))
            source[g], track[g] = (p, x + width, y - 4), x + 20 + 4 * k
            y += 16
        x += 28 + 4 * len(col)
    for o, s in outputs.items():
        sinks[s].append((add(OUTPUT, (x + 6, y), 0, o), 1, x, y - 4, None))
        y += 16

    for n in names:
        if not sinks[n]:
            continue
        part, sx, sy = source[n]
        t, ends = track[n], {(source[n][1], source[n][2]): [(part, 0)]}
        columns: dict[int, set] = {t: {sy}}
        rows = [((sx, sy), (t, sy))] if sx != t else []
        for ret in dict.fromkeys(s[4] for s in sinks[n] if s[4] is not None):
            columns[t].add(y)
            columns[ret] = {y}
            rows.append(((ret, y), (t, y)))
            y += 4
        for p, pin, ex, ey, ret in sinks[n]:
            v = t if ret is None else ret
            columns[v].add(ey)
            rows.append(((v, ey), (ex, ey)))
            ends.setdefault((ex, ey), []).append((p, pin))
        segments = rows + [((v, a), (v, b)) for v, ys in columns.items() for a, b in itertools.pairwise(sorted(ys))]
        for a, b in segments:
            w = add(WIRE, (*a, *b), 4 if a[1] == b[1] else 5)
            ends.setdefault(a, []).append((w, 1))
            ends.setdefault(b, []).append((w, 2))
        for (px, py), e in ends.items():
            if len(e) == 2:
                join(*e[0], *e[1])
            elif len(e) == 3:
                j = add(JUNCTION, (px, py), 3)
                for k, (p, pin) in enumerate(e, 1):
                    join(j, k, p, pin)
            else:
                raise ValueError(f"Internal routing error on net {n}")
    for k, p in enumerate(parts, 1):
        p["id"] = 16 * k
    # view, grid, 5 zero fields, default-sequence name length, FPGA pin count, FPGA board, part count
    head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0")
    head += struct.pack("<11I", 0, 5, 20, 0, 0, 0, 0, 0, 0, 0, len(parts))
    return head + b"".join(map(encode, parts))


FF_CODE = {("D", "PET"): 0x2100, ("D", "NET"): 0x2110, ("JK", "PET"): 0x2150, ("JK", "NET"): 0x2160}
# input pin -> (pin number, dx, dy) of the wire end, relative to the part position; read from DEEDS-written files
FF_IN = {"D": {"CLK": (1, -2, -6), "D": (2, -2, -10), "PR": (4, 6, -14), "CLR": (5, 6, 2)},
         "JK": {"CLK": (1, -2, -6), "J": (2, -2, -10), "K": (3, -2, -2), "PR": (4, 6, -14), "CLR": (5, 6, 2)}}
FF_OUT = {"Q": (6, 14, -10), "QN": (7, 14, -2)}


def layout_seq(inputs: list[str], clocks: list[str], gates: dict[str, tuple[str, list[str]]],
               ffs: dict[str, tuple[str, str, dict[str, str]]], outputs: dict[str, str],
               seqs: dict[str, list[int]] | None = None, period_ns: float = 200) -> bytes:
    """Like layout, for circuits with clocks and flip-flops. Inputs and clocks stand in a column on the left.

    ffs: name -> (kind 'D' or 'JK', edge 'PET' or 'NET', {pin name: source}). A flip-flop's outputs are the nets
    'name.Q' and 'name.QN'. seqs: switch name -> segment durations in ps (start at 0, alternating).
    """
    seqs = seqs or {}
    srcs_all = [*inputs, *clocks]
    nets = set(srcs_all) | set(gates) | {f"{f}.{o}" for f in ffs for o in FF_OUT}
    for n in (*inputs, *clocks, *outputs):
        check_label(n)
    if not (inputs or clocks) or not outputs:
        raise ValueError("A circuit needs at least one input (or clock) and one output")
    allnames = [*inputs, *clocks, *gates, *ffs]
    if len(set(allnames)) != len(allnames):
        raise ValueError("Input, clock, gate and flip-flop names must all be different")
    if any("." in n for n in allnames):
        raise ValueError("Names may not contain '.'")
    if len(gates) + len(ffs) > 300:
        raise ValueError("Too many parts (limit 300)")
    nodes: dict[str, dict] = {}
    for g, (kind, srcs) in gates.items():
        if not (kind == "NOT" and len(srcs) == 1 or kind in GATE_BASE and len(srcs) in GATE_PINS):
            raise ValueError(f"{g}: {kind} with {len(srcs)} input(s) is not supported (NOT takes 1, others 2-4)")
        code, pins, width = (NOT, [(1, -4)], 10) if kind == "NOT" else (GATE_BASE[kind] + 16 * len(srcs), GATE_PINS[len(srcs)], 14)
        nodes[g] = dict(code=code, h=16, ins=[(pin, -2, dy, s) for (pin, dy), s in zip(pins, srcs)], outs=[(g, 0, width, -4)])
    for f, (kind, edge, pinsrc) in ffs.items():
        if (kind, edge) not in FF_CODE:
            raise ValueError(f"{f}: unknown flip-flop {kind} {edge}")
        bad = set(pinsrc) - set(FF_IN[kind])
        if bad:
            raise ValueError(f"{f}: {kind} flip-flop has no pin {sorted(bad)} (pins: {sorted(FF_IN[kind])})")
        for need in {"D": ["D", "CLK"], "JK": ["J", "K", "CLK"]}[kind]:
            if need not in pinsrc:
                raise ValueError(f"{f}: pin {need} must be connected")
        nodes[f] = dict(code=FF_CODE[(kind, edge)], h=24,
                        ins=[(FF_IN[kind][k][0], FF_IN[kind][k][1], FF_IN[kind][k][2], v) for k, v in pinsrc.items()],
                        outs=[(f"{f}.{o}", pin, dx, dy) for o, (pin, dx, dy) in FF_OUT.items()])
    for n, nd in nodes.items():
        for *_, s in nd["ins"]:
            if s not in nets:
                raise ValueError(f"{n}: unknown source '{s}' (flip-flop outputs are written name.Q and name.QN)")
    for s in outputs.values():
        if s not in nets:
            raise ValueError(f"Unknown source '{s}'")
    for k in seqs:
        if k not in inputs:
            raise ValueError(f"A test sequence can only be given to a switch, not '{k}'")

    level = dict.fromkeys(srcs_all, 0)
    todo = dict(nodes)
    while todo:
        ready = [g for g, nd in todo.items() if all(s in level for *_, s in nd["ins"])]
        if not ready:
            ready = [min(todo, key=lambda g: sum(s not in level for *_, s in todo[g]["ins"]))]
        for g in ready:
            nd = todo.pop(g)
            lv = 1 + max((level[s] for *_, s in nd["ins"] if s in level), default=0)
            for o in nd["outs"]:
                level[o[0]] = lv
            level[g] = lv

    parts: list[dict] = []

    def add(code, xy, orient, label="", **kw):
        parts.append({"code": code, "xy": xy, "orient": orient, "label": label, "links": {}, **kw})
        return parts[-1]

    def join(a, pa, b, pb):
        def flag(q, pin):
            return 4 if q["code"] == OUTPUT or (q["code"] >= 0x1000 and pin) else 0
        a["links"][pa], b["links"][pb] = (pb, flag(b, pb), b), (pa, flag(a, pa), a)

    source, track = {}, {}
    sinks: dict[str, list] = {n: [] for n in nets}
    y = 8
    for k, i in enumerate([*inputs, *clocks]):
        t = 24 + 4 * k
        if i in clocks:
            source[i] = (add(CLOCK, (4, y), 0, i, period=period_ns), 18, y - 4, 0)
            y += 18
        else:
            source[i] = (add(INPUT, (2, y), 0, i, seq=seqs.get(i)), 16, y - 4, 0)
            y += 14
        track[i] = t
    x = 24 + 4 * (len(inputs) + len(clocks)) + 8
    y = 16
    for lv in range(1, max(level.values(), default=0) + 1):
        col = [g for g in nodes if level[g] == lv]
        back = {s: x + 4 * k for k, s in enumerate(dict.fromkeys(s for g in col for *_, s in nodes[g]["ins"] if level[s] >= lv))}
        x += 4 * len(back) + (4 if back else 0)
        idx = 0
        for g in col:
            nd = nodes[g]
            pt = add(nd["code"], (x, y), 0)
            for pin, dx, dy, s in nd["ins"]:
                sinks[s].append((pt, pin, x + dx, y + dy, back.get(s)))
            for name, pin, dx, dy in nd["outs"]:
                source[name], track[name] = (pt, x + dx, y + dy, pin), x + 20 + 4 * idx
                idx += 1
            y += nd["h"]
        x += 28 + 4 * idx
    for o, sname in outputs.items():
        sinks[sname].append((add(OUTPUT, (x + 6, y), 0, o), 1, x, y - 4, None))
        y += 16

    for n in nets:
        if not sinks[n]:
            continue
        part, sx, sy, spin = source[n]
        t, ends = track[n], {(sx, sy): [(part, spin)]}
        columns: dict[int, set] = {t: {sy}}
        rows = [((sx, sy), (t, sy))] if sx != t else []
        for ret in dict.fromkeys(q[4] for q in sinks[n] if q[4] is not None):
            columns[t].add(y)
            columns[ret] = {y}
            rows.append(((ret, y), (t, y)))
            y += 4
        for pt, pin, ex, ey, ret in sinks[n]:
            v = t if ret is None else ret
            columns[v].add(ey)
            rows.append(((v, ey), (ex, ey)))
            ends.setdefault((ex, ey), []).append((pt, pin))
        segments = rows + [((v, a), (v, b)) for v, ys in columns.items() for a, b in itertools.pairwise(sorted(ys))]
        for a, b in segments:
            w = add(WIRE, (*a, *b), 4 if a[1] == b[1] else 5)
            ends.setdefault(a, []).append((w, 1))
            ends.setdefault(b, []).append((w, 2))
        for (px, py), e in ends.items():
            if len(e) == 2:
                join(*e[0], *e[1])
            elif len(e) == 3:
                j = add(JUNCTION, (px, py), 3)
                for k, (pt, pin) in enumerate(e, 1):
                    join(j, k, pt, pin)
            else:
                raise ValueError(f"Internal routing error on net {n} at {(px, py)} ({len(e)} ends)")
    for k, pt in enumerate(parts, 1):
        pt["id"] = 16 * k
    head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0")
    head += struct.pack("<11I", 0, 5, 20, 0, 0, 0, 0, 0, 0, 0, len(parts))
    return head + b"".join(map(encode, parts))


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


def summary(path: Path) -> dict:
    c = Circuit(str(path))
    if c.warnings:
        raise ValueError("Written file failed its read-back check: " + "; ".join(c.warnings))
    return {"created": str(path), "inputs": [i.name for i in c.inputs], "outputs": [o.name for o in c.outputs],
            "gates": len(c.gates), "page": page_fit(c),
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
        save_new(p, layout_seq(inputs, clocks, net, ffs, outputs, seqs, clock_period_ns))
        return summary(p)
    net = {}
    for g in gates:
        if g["name"] in net:
            raise ValueError(f"Duplicate gate name '{g['name']}'")
        net[g["name"]] = (str(g["type"]).upper(), list(g["inputs"]))
    save_new(p, layout(inputs, net, outputs))
    return summary(p)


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
    save_new(p, layout(inputs, gates, outputs))
    return summary(p)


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
