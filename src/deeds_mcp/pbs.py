"""The DEEDS .pbs file format: part codes, library part pin maps, and the Circuit reader."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import struct



WIRE, JUNCTION, INPUT, OUTPUT, TEXT, NOT = 0x0380, 0x0390, 0x03B0, 0x03E0, 0x0A00, 0x1010
CLOCK = 0x03A0
# Flip-flop part codes, read from a DEEDS sample file: (kind, active clock edge).
FFS = {0x2100: ("D", "PET"), 0x2110: ("D", "NET"), 0x2150: ("JK", "PET"), 0x2160: ("JK", "NET")}
FF_PINS = {"D": {"clk": 1, "d": 2, "pr": 4, "clr": 5, "q": 6, "qb": 7},
           "JK": {"clk": 1, "j": 2, "k": 3, "pr": 4, "clr": 5, "q": 6, "qb": 7}}
# Library parts decoded from wired DEEDS probe files. code -> (kind, label, width, height, pins).
# pins: pin number (as stored in wire links) -> (name, dx, dy, direction); dx, dy are the pin end relative to the part (x, y).
def _mk_lib():
    L = {}

    def pins(spec):
        return {n: (nm, dx, dy, d) for n, nm, dx, dy, d in spec}

    L[0x4220] = ("DECODER_2_4", "Dec 2-4", 12, 16, pins([(1, "A0", -2, -12, "in"), (2, "A1", -2, -10, "in"), (3, "EN", 6, 2, "in"),
                 (4, "Y0", 14, -14, "out"), (5, "Y1", 14, -12, "out"), (6, "Y2", 14, -10, "out"), (7, "Y3", 14, -8, "out")]))
    L[0x4230] = ("DECODER_3_8", "Dec 3-8", 12, 24, pins([(1, "A0", -2, -16, "in"), (2, "A1", -2, -14, "in"), (3, "A2", -2, -12, "in"), (4, "EN", 6, 2, "in")]
                 + [(5 + i, f"Y{i}", 14, -22 + 2 * i, "out") for i in range(8)]))
    L[0x4010] = ("MUX_2_1", "Mux 2-1", 12, 14, pins([(0, "Q", 14, -10, "out"), (1, "I0", -2, -12, "in"), (2, "I1", -2, -8, "in"), (3, "S0", 6, 2, "in")]))
    L[0x4020] = ("MUX_4_1", "Mux 4-1", 12, 16, pins([(0, "Q", 14, -10, "out")] + [(1 + i, f"I{i}", -2, -14 + 2 * i, "in") for i in range(4)]
                 + [(5, "S1", 4, 2, "in"), (6, "S0", 8, 2, "in")]))
    L[0x2600] = ("COUNTER_UCNT4", "UCnt4", 24, 12, pins([(0, "Ck", -2, -4, "in"), (1, "CL'", 8, 2, "in"), (2, "Q3", 14, 2, "out"), (3, "Q2", 16, 2, "out"),
                 (4, "Q1", 18, 2, "out"), (5, "Q0", 20, 2, "out"), (6, "TC", 26, -6, "out")]))
    for code, n, w in ((0x2710, 4, 24), (0x2720, 8, 32)):
        sp = [(1, "U/D'", 6, -16, "in"), (2, "Ck", -2, -4, "in"), (3, "LD", 10, -16, "in"), (4, "CL'", 8, 2, "in"), (5, "En", -2, -8, "in"), (6, "Et", -2, -10, "in")]
        sp += [(7 + i, f"P{n - 1 - i}", 14 + 2 * i, -16, "in") for i in range(n)]
        sp += [(7 + n, "TC", w + 2, -6, "out")]
        sp += [(8 + n + i, f"Q{n - 1 - i}", 14 + 2 * i, 2, "out") for i in range(n)]
        L[code] = (f"COUNTER_CNT{n}", f"Cnt{n}", w, 16, pins(sp))
    L[0x3310] = ("REGISTER_UNIV4", "Univ4", 20, 16, pins([(1, "Ck", -2, -6, "in"), (2, "CL'", 6, 2, "in"), (3, "InR", -2, -8, "in"), (4, "S1", 4, -16, "in"),
                 (5, "S0", 6, -16, "in")] + [(6 + i, f"P{3 - i}", 10 + 2 * i, -16, "in") for i in range(4)] + [(10, "InL", 22, -8, "in")]
                 + [(11 + i, f"Q{3 - i}", 10 + 2 * i, 2, "out") for i in range(4)]))
    L[0x3320] = ("REGISTER_UNIV8", "Univ8", 28, 16, pins([(1, "Ck", -2, -6, "in"), (2, "CL'", 6, 2, "in"), (3, "InR", -2, -8, "in"), (4, "S1", 4, -16, "in"),
                 (5, "S0", 6, -16, "in")] + [(6 + i, f"P{7 - i}", 10 + 2 * i, -16, "in") for i in range(8)] + [(14, "InL", 30, -8, "in")]
                 + [(15 + i, f"Q{7 - i}", 10 + 2 * i, 2, "out") for i in range(8)]))
    return L


LIB = _mk_lib()

# Behaviour measured by running generated probe circuits in DEEDS (timing diagrams), 2026-12.
LIB_BEHAVIOUR = {
    "DECODER": "Outputs active high. EN active high (EN=0 -> all Y=0). Y[i]=1 when address (A0 = LSB) equals i.",
    "MUX_4_1": "Q = I[2*S1 + S0]; of the two select pins the left one is S1 (MSB).",
    "COUNTER_CNT": "Rising-edge. Counts only when En=1 and Et=1. CL' active low, asynchronous. U/D'=1 counts up, 0 down. LD=1 loads P on the clock edge "
                   "(synchronous). TC=1 at 1111 counting up and 0000 counting down (checked up; down inferred from one pulse).",
    "REGISTER_UNIV": "Rising-edge. S1S0: 00 hold, 01 shift right (Q3<-InR, Q[i]<-Q[i+1]... toward Q0), 10 shift left (Q0<-InL), 11 parallel load of P.",
}
GATES = {0x1100: "AND", 0x1200: "NAND", 0x1300: "OR", 0x1400: "NOR", 0x1500: "XOR", 0x1600: "XNOR"}
END = 0xFFFFFFFF
MAX_INPUTS = 12


def kind_of(code: int) -> tuple[str, int]:
    """Type code -> (kind, number of gate inputs)."""
    fixed = {WIRE: "WIRE", JUNCTION: "JUNCTION", INPUT: "INPUT", OUTPUT: "OUTPUT", TEXT: "TEXT"}
    if code in fixed:
        return fixed[code], 0
    if code == NOT:
        return "NOT", 1
    if code == CLOCK:
        return "CLOCK", 0
    if code in FFS:
        return "%s_%s" % FFS[code], 0
    if code == 0x09F0:
        return "ANNOTATION", 0  # labelled text box (holds a name string, e.g. DECODER)
    if code in LIB:
        return "LIB_" + LIB[code][0], 0
    fan = (code >> 4) & 0xF
    if code & 0xFF00 in GATES and code & 0xF == 0 and fan in (2, 3, 4, 5, 6, 8):
        return GATES[code & 0xFF00], fan
    return f"UNSUPPORTED_{code:04X}", 0


@dataclass
class Part:
    code: int
    id: int
    x: int
    y: int
    label: str = ""
    links: dict[int, tuple[int, int, int]] = field(default_factory=dict)  # pin -> (pin, code, id)
    name: str = ""

    @property
    def kind(self) -> str:
        return kind_of(self.code)[0]

    @property
    def fan_in(self) -> int:
        return kind_of(self.code)[1]

    @property
    def ff(self):
        """('D' | 'JK', 'PET' | 'NET') for a flip-flop, else None."""
        return FFS.get(self.code)


def parse_record(d: bytes, p: int) -> Part:
    code, pid = struct.unpack_from("<HI", d, p + 2)
    x, y = struct.unpack_from("<II", d, p + 45)
    part = Part(code, pid, x, y)
    o = p + 69 + (4 if code == JUNCTION else 0)
    n = struct.unpack_from("<I", d, o)[0]
    if n > 256:
        raise ValueError("implausible label length")
    part.label = d[o + 4:o + 4 + n].decode("latin-1")
    o += 8 + n
    while True:
        pin = struct.unpack_from("<I", d, o)[0]
        if pin == END:
            break
        if pin > 256:
            raise ValueError("implausible pin index")
        far_pin, _flag, far_code, far_id = struct.unpack_from("<BBHI", d, o + 4)
        part.links[pin] = (far_pin, far_code, far_id)
        o += 12
    part.seq = None
    part.period_ns = None
    part.orient = struct.unpack_from("<I", d, p + 41)[0]
    part.geom = None  # wire end points (x1, y1, x2, y2) / junction position (x, y), for drawing
    if code == WIRE:
        part.geom = struct.unpack_from("<4I", d, p + 45)
    elif code == JUNCTION:
        part.geom = struct.unpack_from("<2I", d, p + 49)
    if code == CLOCK and struct.unpack_from("<I", d, o)[0] == END and o + 8 <= len(d):
        v = struct.unpack_from("<I", d, o + 4)[0]
        if 50 <= v <= 5000:
            part.period_ns = 10 * (v - 50)  # stored as period/10 + 50; checked at 200 and 250 ns
    if code in (INPUT, CLOCK) and struct.unpack_from("<I", d, o)[0] == END and o + 20 <= len(d) and struct.unpack_from("<I", d, o + 12)[0] == 1:
        n = struct.unpack_from("<I", d, o + 16)[0]
        q = o + 20 + n
        if n <= 64 and q + 20 <= len(d):
            count = struct.unpack_from("<I", d, q + 16)[0]
            if count <= 100000 and q + 20 + 4 * count <= len(d):
                # DEEDS stores a test sequence as the durations (ps) of alternating segments. The input starts at its
                # default value (0) and keeps the last level once the segments run out.
                part.seq = (d[o + 20:q].decode("latin-1"), list(struct.unpack_from(f"<{count}I", d, q + 20)))
                part.seq_at = q + 16  # offset of the segment count, for rewriting
    if code == TEXT:
        n = struct.unpack_from("<I", d, o + 20)[0]
        if n <= 20000:
            part.label = d[o + 24:o + 24 + n].decode("utf-16le", "replace")
    return part


class Circuit:
    def __init__(self, path: str):
        self.path = Path(path).expanduser()
        d = self.path.read_bytes()
        m = re.match(rb"\x1fd-DcS Circuit File \(V= ([\d.]+)\)\r\n", d)
        if not m:
            raise ValueError(f"{self.path.name} is not a Deeds-DcS .pbs circuit file")
        self.version = m.group(1).decode()
        self.warnings: list[str] = []
        if self.version not in ("1.036", "1.043"):
            self.warnings.append(f"File format {self.version} is untested (built against 1.036 and 1.043).")
        # Formats before 1.038 lack the 33-byte authorship stamp in each record.
        self.stamped = tuple(map(int, self.version.split("."))) >= (1, 38)
        first = d.find(b"\xff\x0f", len(m.group()))
        expected = struct.unpack_from("<I", d, first - 4)[0] if first > 0 else 0
        self.parts: dict[int, Part] = {}
        opaque = 0
        starts = [m2.start() for m2 in re.finditer(rb"(?=\xff\x0f)", d)]
        if not self.stamped:
            if 0 < expected < len(starts) and struct.unpack_from("<I", d, starts[expected] - 4)[0] == len(starts) - expected:
                starts = starts[expected:]  # skip the leading FPGA pin-assignment table
                expected = len(starts)
            recs = [d[a:b] for a, b in zip(starts, starts[1:] + [len(d)])]
            d = b""
            starts = []
            for rec in recs:  # normalise to the stamped layout
                starts.append(len(d))
                d += rec[:8] + bytes(33) + rec[8:]
        for p in starts:
            if p + 77 > len(d):
                continue
            code, pid = struct.unpack_from("<HI", d, p + 2)
            x, y = struct.unpack_from("<II", d, p + 45)
            # 0xFF0F also occurs inside creation IDs; real records have aligned IDs and sane coordinates
            if not pid or pid & 0xF or pid > 0xFFFFFF or code & 0xF or x > 100000 or y > 100000:
                continue
            try:
                self.parts[pid] = parse_record(d, p)
            except (ValueError, struct.error):
                opaque += 1
                self.parts[pid] = Part(code, pid, x, y)
        if len(self.parts) != expected:
            self.warnings.append(f"Header declares {expected} objects but {len(self.parts)} were read; results may be incomplete.")
        if opaque:
            self.warnings.append(f"{opaque} object(s) had an unknown layout; their connections were not read.")
        self._build()

    def of(self, *kinds: str) -> list[Part]:
        return sorted((p for p in self.parts.values() if p.kind in kinds), key=lambda p: (p.y, p.x))

    def _build(self) -> None:
        parent: dict = {}

        def find(a):
            parent.setdefault(a, a)
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def node(p: Part, pin: int):
            return ("w", p.id) if p.code in (WIRE, JUNCTION) else (p.id, pin)

        for p in self.parts.values():
            for pin, (fpin, fcode, fid) in p.links.items():
                q = self.parts.get(fid)
                if q is None or q.code != fcode:
                    self.warnings.append(f"{p.kind} {p.id:X} links to missing object {fid:X}.")
                    continue
                back = q.links.get(fpin)
                if back != (pin, p.code, p.id):
                    self.warnings.append(f"Link {p.id:X}.{pin} -> {fid:X}.{fpin} is not mirrored.")
                parent[find(node(p, pin))] = find(node(q, fpin))
        self.net = lambda p, pin: find(node(p, pin))

        counts: dict[str, int] = {}
        ios = self.of("INPUT", "OUTPUT", "CLOCK")
        for p in ios:
            counts[p.label] = counts.get(p.label, 0) + 1
        for p in ios:
            unique = p.label and counts[p.label] == 1
            p.name = p.label if unique else f"{p.label or p.kind}@{p.id:X}"
        for i, p in enumerate((q for q in self.of(*GATES.values(), "NOT")), 1):
            p.name = f"g{i}"

        self.inputs, self.outputs = self.of("INPUT"), self.of("OUTPUT")
        self.gates = self.of(*GATES.values(), "NOT")
        self.unsupported = [p for p in self.parts.values() if p.kind.startswith("UNSUPPORTED")]
        self.clocks = self.of("CLOCK")
        self.ffs = self.of("D_PET", "D_NET", "JK_PET", "JK_NET")
        self.ff_out_names: dict = {}
        for i, f in enumerate(self.ffs, 1):
            f.name = f"ff{i}"
            for key, label in (("q", "Q"), ("qb", "Qbar")):
                n = self.ff_net(f, key)
                if n is not None:
                    self.ff_out_names[n] = f"{f.name}.{label}"
        self.libs = [p for p in self.parts.values() if p.kind.startswith("LIB_")]
        self.libs.sort(key=lambda p: (p.y, p.x))
        for i, u in enumerate(self.libs, 1):
            u.name = f"u{i}"
            for pn, (nm, _dx, _dy, d) in lib_def(u)[4].items():
                if d == "out" and pn in u.links:
                    self.ff_out_names[self.net(u, pn)] = f"{u.name}.{nm}"
        self.ff_out_nets = set(self.ff_out_names)
        # Decoders and multiplexers hold no state, so they are evaluated along with the gates.
        self.comb_libs = [u for u in self.libs if u.kind.startswith(("LIB_DECODER", "LIB_MUX"))]
        self.lib_pins = {u.id: {d: {nm: self.net(u, pn) if pn in u.links else None for pn, (nm, _x, _y, way) in lib_def(u)[4].items() if way == d}
                                for d in ("in", "out")} for u in self.comb_libs}
        self.lib_drivers = {n: u for u in self.comb_libs for n in self.lib_pins[u.id]["out"].values() if n is not None}
        self.drivers: dict = {}
        for p in self.inputs + self.clocks + self.gates:
            if 0 in p.links:
                self.drivers.setdefault(self.net(p, 0), []).append(p)

    def lib_net(self, u: Part, pin_name: str):
        """Net on a library part's pin (by name, e.g. 'Ck', 'Q3'), or None if unconnected."""
        for pn, (nm, *_r) in lib_def(u)[4].items():
            if nm == pin_name:
                return self.net(u, pn) if pn in u.links else None
        raise KeyError(pin_name)

    def ff_net(self, f: Part, name: str):
        """Net on a flip-flop pin ('clk', 'd', 'j', 'k', 'pr', 'clr', 'q', 'qb'), or None if the pin is unconnected."""
        pin = FF_PINS[f.ff[0]].get(name)
        return self.net(f, pin) if pin in f.links else None

    def gate_nets(self, g: Part) -> list:
        nets = [self.net(g, pin) for pin in sorted(g.links) if pin != 0]
        return nets + [None] * (g.fan_in - len(nets))

    def input_nets(self, p: Part) -> list:
        """Nets a gate, decoder or multiplexer reads."""
        return list(self.lib_pins[p.id]["in"].values()) if p.id in self.lib_pins else self.gate_nets(p)

    def sources(self, net) -> list[Part]:
        """The inputs, clocks, gates, decoders and multiplexers driving a net."""
        return self.drivers.get(net, []) + ([self.lib_drivers[net]] if net in self.lib_drivers else [])

    def out_net(self, o: Part):
        return self.net(o, next(iter(o.links))) if o.links else None

    def cone(self, o: Part) -> tuple[list[Part], list[Part], bool, bool]:
        """(inputs, gates in dependency order, has_feedback, touches unknown) for one output."""
        order, state, ins, fb = [], {}, [], False
        unknown_nets = {self.net(u, pin) for u in self.unsupported for pin in u.links} | (self.ff_out_nets - set(self.lib_drivers))
        unknown = False
        stack = [(self.out_net(o), None)]
        while stack:
            net, g = stack.pop()
            if g is not None:
                state[g.id] = 2
                order.append(g)
                continue
            if net in unknown_nets:
                unknown = True
            for drv in self.sources(net):
                if state.get(drv.id) == 1:
                    fb = True
                if drv.id in state:
                    continue
                if drv.code in (INPUT, CLOCK):
                    state[drv.id] = 2
                    ins.append(drv)
                    continue
                state[drv.id] = 1
                stack.append((None, drv))
                stack.extend((n, None) for n in self.input_nets(drv))
        # A gate seen in-progress may just be shared fan-out, so confirm feedback by position.
        if fb:
            fb = self._cyclic(order)
        return sorted(ins, key=lambda p: (p.y, p.x)), order, fb, unknown

    def _cyclic(self, gates: list[Part]) -> bool:
        left, done = list(gates), set()
        ids = {g.id for g in gates}
        while left:
            ready = [g for g in left if all(dr.id in done or dr.id not in ids for n in self.input_nets(g) for dr in self.sources(n))]
            if not ready:
                return True
            done |= {g.id for g in ready}
            left = [g for g in left if g.id not in done]
        return False

    def settle(self, values: dict[int, int], prev: dict | None = None) -> dict:
        """Three-valued evaluation (0, 1, None = unknown). `prev` keeps latch state."""
        nets = dict(prev or {})
        for i in self.inputs + self.clocks:
            if 0 in i.links:
                nets[self.net(i, 0)] = values.get(i.id)
        for _ in range(4 * (len(self.gates) + len(self.comb_libs)) + 4):
            changed = False
            for g in self.gates:
                if 0 not in g.links:
                    continue
                n = self.net(g, 0)
                v = evaluate(g.kind, [nets.get(a) if a is not None else None for a in self.gate_nets(g)])
                if len(self.drivers.get(n, [])) > 1:
                    v = None
                if nets.get(n) != v:
                    nets[n] = v
                    changed = True
            for u in self.comb_libs:
                pins = self.lib_pins[u.id]
                for nm, v in lib_comb(u.kind, {k: nets.get(n) for k, n in pins["in"].items()}).items():
                    n = pins["out"][nm]
                    if n is not None and nets.get(n) != v:
                        nets[n] = v
                        changed = True
            if not changed:
                return nets
        raise ValueError("Circuit does not settle (it oscillates for these inputs).")

    def pick(self, name: str, pool: list[Part]) -> Part:
        hits = [p for p in pool if name in (p.name, p.label)]
        if len(hits) == 1:
            return hits[0]
        options = ", ".join(p.name for p in pool)
        raise ValueError(f"'{name}' is {'ambiguous' if hits else 'not found'}. Available: {options}")


def evaluate(kind: str, v: list) -> int | None:
    if kind == "NOT":
        return None if v[0] is None else 1 - v[0]
    if kind in ("AND", "NAND"):
        r = 0 if 0 in v else None if None in v else 1
    elif kind in ("OR", "NOR"):
        r = 1 if 1 in v else None if None in v else 0
    else:
        r = None if None in v else sum(v) % 2
    return r if r is None or kind in ("AND", "OR", "XOR") else 1 - r


def num(bits):
    """Bits (MSB first, each 0/1/None) -> int, or None if any is unknown."""
    if any(b is None for b in bits):
        return None
    return int("".join(map(str, bits)), 2) if bits else 0


def lib_comb(kind: str, v: dict) -> dict:
    """Combinational library parts (decoder, mux): pin values -> output pin values. Unconnected pins read None."""
    if kind.startswith("LIB_DECODER"):
        n = int(kind[-1]) if kind.endswith("8") else 2
        bits = 3 if kind.endswith("_8") else 2
        outs = 8 if bits == 3 else 4
        en, addr = v.get("EN"), num([v.get(f"A{i}") for i in range(bits - 1, -1, -1)])
        if en == 0:
            return {f"Y{i}": 0 for i in range(outs)}
        if en is None or addr is None:
            return {f"Y{i}": None for i in range(outs)}
        return {f"Y{i}": int(i == addr) for i in range(outs)}
    if kind.startswith("LIB_MUX"):
        four = kind.endswith("4_1")
        idx = num([v.get("S1"), v.get("S0")] if four else [v.get("S0")])
        ins = [v.get(f"I{i}") for i in range(4 if four else 2)]
        if idx is None:
            return {"Q": ins[0] if all(x == ins[0] for x in ins) else None}
        return {"Q": ins[idx]}
    raise KeyError(kind)


def show(v) -> str:
    return "X" if v is None else str(v)


def lib_def(u: Part):
    return next(v for v in LIB.values() if "LIB_" + v[0] == u.kind)
