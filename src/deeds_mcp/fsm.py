"""Tool that turns a state table into flip-flop equations and a finished circuit."""
from __future__ import annotations

import itertools

from . import qm
from .app import WRITES_NEW_FILE, mcp
from .minimize import MAX_VARS
from .pbs import Circuit
from .sim import run_circuit
from .writer import create_circuit, new_file

FF_PINS = {"D": ("D",), "JK": ("J", "K"), "T": ("T",)}


def excitation(pin: str, now: int, after: int) -> int | None:
    """Value a flip-flop input needs so that Q goes from `now` to `after` (None = either)."""
    if pin == "D":
        return after
    if pin == "T":
        return now ^ after
    if pin == "J":
        return after if now == 0 else None
    return 1 - after if now == 1 else None  # K


def _codes(states: list[str], encoding: str, custom: dict[str, str]) -> dict[str, str]:
    if custom:
        if set(custom) != set(states):
            raise ValueError("codes must give a code for every state, and only for those")
        width = len(custom[states[0]])
        if not width or any(len(c) != width or set(c) - set("01") for c in custom.values()):
            raise ValueError("codes must be strings of 0 and 1, all of the same length")
        if len(set(custom.values())) != len(states):
            raise ValueError("Two states have the same code")
        return {s: custom[s] for s in states}
    width = max(1, (len(states) - 1).bit_length())
    if encoding == "BINARY":
        return {s: f"{k:0{width}b}" for k, s in enumerate(states)}
    if encoding == "GRAY":
        return {s: f"{k ^ k >> 1:0{width}b}" for k, s in enumerate(states)}
    if encoding == "ONE_HOT":
        return {s: f"{1 << k:0{len(states)}b}" for k, s in enumerate(states)}
    raise ValueError("encoding must be BINARY, GRAY or ONE_HOT")


def _bits(text, width: int, what: str) -> str:
    text = "".join(str(text).split()).upper().replace("X", "-")
    if len(text) != width or set(text) - set("01-"):
        raise ValueError(f"{what} must have {width} character(s): 0, 1 or - (either); got '{text}'")
    return text


def _state_table(states, inputs, outputs, transitions, state_outputs) -> dict[tuple[str, int], tuple[str, str]]:
    """(state, input value) -> (next state, output bits), complete and without contradictions."""
    table: dict[tuple[str, int], tuple[str, str]] = {}
    for k, t in enumerate(transitions, 1):
        where = f"Transition {k}"
        if not {"from", "to"} <= set(t) or set(t) - {"from", "to", "in", "out"}:
            raise ValueError(f"{where} needs the keys from, to, in (if there are inputs) and out (for a Mealy machine)")
        for s in (t["from"], t["to"]):
            if s not in states:
                raise ValueError(f"{where}: unknown state '{s}'")
        pattern = _bits(t.get("in", ""), len(inputs), f"{where}: in")
        if state_outputs:
            if "out" in t:
                raise ValueError(f"{where}: give outputs either per state (state_outputs) or per transition (out), not both")
            out = _bits(state_outputs.get(t["from"], ""), len(outputs), f"state_outputs of {t['from']}")
        else:
            out = _bits(t.get("out", ""), len(outputs), f"{where}: out")
        for bits in itertools.product(*("01" if b == "-" else b for b in pattern)):
            key = t["from"], int("".join(bits) or "0", 2)
            if table.get(key, (t["to"], out)) != (t["to"], out):
                raise ValueError(f"{where} contradicts an earlier one for state {t['from']}" + (f" with input {''.join(bits)}" if bits else ""))
            table[key] = t["to"], out
    missing = [f"{s}" + (f" with input {v:0{len(inputs)}b}" if inputs else "") for s in states for v in range(1 << len(inputs)) if (s, v) not in table]
    if missing:
        raise ValueError(f"No transition given for state {'; '.join(missing[:8])}" + (f" and {len(missing) - 8} more" if len(missing) > 8 else ""))
    return table


class _Gates:
    """Collects the gates of several equations, sharing identical ones."""

    def __init__(self, sources: dict[str, tuple[str, str | None]], taken: set[str], universal: bool, q0: str):
        self.sources, self.taken, self.universal, self.q0 = sources, taken, universal, q0
        self.gates: list[dict] = []
        self.known: dict[tuple, str] = {}

    def gate(self, kind: str, ins: list[str]) -> str:
        key = kind, tuple(sorted(ins))
        if key not in self.known:
            name = next(n for k in itertools.count(len(self.gates) + 1) if (n := f"n{k}") not in self.taken)
            self.taken.add(name)
            self.gates.append({"name": name, "type": kind, "inputs": ins})
            self.known[key] = name
        return self.known[key]

    def constant(self, value: int) -> str:
        """A fixed level made from a flip-flop's two opposite outputs."""
        pair = [f"{self.q0}.Q", f"{self.q0}.QN"]
        if not self.universal:
            return self.gate("OR" if value else "AND", pair)
        one = self.gate("NAND", pair)
        return one if value else self.gate("NAND", [one, one])

    def build(self, terms: list[list[tuple[str, bool]]]) -> str:
        """Net that carries the sum of products."""
        if not terms or not terms[0]:
            return self.constant(int(bool(terms)))
        lits = []
        for t in terms:  # a flip-flop provides its complement, so only the inputs need inverters
            lits.append([(self.sources[v][neg], False) if self.sources[v][1] else (v, neg) for v, neg in t])
        gates, out = qm.gate_list(lits, False, self.universal)
        name: dict[str, str] = {}
        for g in gates:
            name[g["name"]] = self.gate(g["type"], [name.get(i, i) for i in g["inputs"]])
        return name.get(out, out)


def _verify(path: str, names: dict, ffs: list[str], codes, table, inputs, outputs, reset, reset_code: str, active: int, used_only: bool) -> int:
    """Simulate the written file for every state and input. Returns the number of cases checked."""
    c = Circuit(path)
    n, checked = len(ffs), 0
    by_code = {c_: s for s, c_ in codes.items()}
    idle = {reset: 1, "CLK": 1 - active}
    for value in range(1 << n):
        code = f"{value:0{n}b}"
        state = by_code.get(code)
        if state is None and used_only:
            continue
        start = {names[f]: int(b) for f, b in zip(ffs, code)}
        for v in range(1 << len(inputs)):
            given = {i: v >> (len(inputs) - 1 - k) & 1 for k, i in enumerate(inputs)}
            before, after = run_circuit(c, [{**idle, **given}, {"CLK": active}], start)
            to, out = table[state, v] if state else (None, "-" * len(outputs))
            got = "".join("X" if (q := after["flip_flops"][names[f]]["Q"]) is None else str(q) for f in ffs)
            if got != (codes[to] if to else reset_code) or any(b != "-" and before["outputs"][o] != int(b) for o, b in zip(outputs, out)):
                raise ValueError(f"Internal error: the circuit is wrong for state {state or code}, input {v:0{len(inputs)}b}")
            checked += 1
    log = run_circuit(c, [{**{i: 0 for i in inputs}, reset: 0, "CLK": 1 - active}])
    if [log[0]["flip_flops"][names[f]]["Q"] for f in ffs] != [int(b) for b in reset_code]:
        raise ValueError("Internal error: reset does not reach the reset state")
    return checked


@mcp.tool(title="Synthesize state machine", annotations=WRITES_NEW_FILE)
def synthesize_fsm(states: list[str], transitions: list[dict], inputs: list[str] = [], outputs: list[str] = [],
                   state_outputs: dict[str, str] = {}, flipflop: str = "D", edge: str = "PET", encoding: str = "BINARY",
                   codes: dict[str, str] = {}, reset_state: str = "", unused_states: str = "DONT_CARE",
                   style: str = "AND_OR", out_pbs: str = "", clock_period_ns: int = 200) -> dict:
    """Turn a state table into state codes, flip-flop input equations, output equations and, with out_pbs, a circuit.

    transitions: [{"from": "S0", "in": "1", "to": "S1", "out": "0"}, ...]. in has one character per input and out one per
    output, in the order of `inputs` and `outputs`; "-" means either value. Every state needs a transition for every
    input. Mealy machine: give out on each transition. Moore machine: give state_outputs, e.g. {"S0": "0", "S1": "1"},
    and leave out off the transitions.
    flipflop: D, JK or T. edge: PET or NET. encoding: BINARY, GRAY or ONE_HOT, in the order of `states`; or give codes,
    e.g. {"S0": "00", "S1": "01"}. reset_state: the first state unless given.
    unused_states: DONT_CARE gives the smallest equations, but a circuit that ever got into an unused code could stay
    there; RESET sends unused codes to the reset state at the next clock edge.
    style: AND_OR or NAND (only NAND gates, except an XOR and a NOT that hold the unused PR or CLR pins at 1). State bits plus inputs may be at most 8.

    The circuit has a clock CLK and an active-low reset switch nRESET. It starts at 0, which holds the reset state; turn
    it on to run. The state bits are flip-flops Q1, Q0, ... (most significant first), also shown as outputs. The written
    circuit is simulated for every state and input and compared with the table. States are not merged: if two states are
    equivalent, both are kept.
    """
    flipflop, encoding, unused_states, style, edge = (s.upper() for s in (flipflop, encoding, unused_states, style, edge))
    if flipflop not in FF_PINS:
        raise ValueError("flipflop must be D, JK or T")
    if edge not in ("PET", "NET"):
        raise ValueError("edge must be PET or NET")
    if unused_states not in ("DONT_CARE", "RESET"):
        raise ValueError("unused_states must be DONT_CARE or RESET")
    if style not in ("AND_OR", "NAND"):
        raise ValueError("style must be AND_OR or NAND")
    if not states or len(set(states)) != len(states):
        raise ValueError("Give at least one state, all with different names")
    if state_outputs and set(state_outputs) != set(states):
        raise ValueError("state_outputs must give the outputs of every state, and only of those")
    reset_state = reset_state or states[0]
    if reset_state not in states:
        raise ValueError(f"Unknown reset state '{reset_state}'")
    code = _codes(states, encoding, codes)
    n = len(code[states[0]])
    ffs = [f"Q{k}" for k in range(n - 1, -1, -1)]
    names = [*inputs, *outputs, *ffs, "CLK", "nRESET"]
    if len(set(names)) != len(names):
        raise ValueError(f"Inputs and outputs need different names, and may not be called {', '.join(ffs)}, CLK or nRESET")
    if n + len(inputs) > MAX_VARS:
        raise ValueError(f"{n} state bits and {len(inputs)} inputs are too many: at most {MAX_VARS} together")
    target = new_file(out_pbs) if out_pbs else None
    table = _state_table(states, inputs, outputs, transitions, state_outputs)

    # Truth table of every equation over the state bits and the inputs.
    variables, m = [*ffs, *inputs], len(inputs)
    pins = [(f, pin) for f in ffs for pin in FF_PINS[flipflop]]
    wanted: dict = {q: {} for q in pins + outputs}
    state_of = {c: s for s, c in code.items()}
    for row in range(1 << len(variables)):
        now, v = f"{row >> m:0{n}b}", row & (1 << m) - 1
        state = state_of.get(now)
        if state is not None:
            to, out = table[state, v]
            after = code[to]
        else:
            after, out = code[reset_state] if unused_states == "RESET" else None, "-" * len(outputs)
        for k, f in enumerate(ffs):
            for pin in FF_PINS[flipflop]:
                wanted[f, pin][row] = None if after is None else excitation(pin, int(now[k]), int(after[k]))
        for o, b in zip(outputs, out):
            wanted[o][row] = None if b == "-" else int(b)
    terms, proven = {}, True
    for q, rows in wanted.items():
        cover = qm.minimise({r for r, b in rows.items() if b == 1}, {r for r, b in rows.items() if b is None}, len(variables))
        terms[q] = [qm.term(p, variables) for p in cover.chosen]
        proven &= cover.proven_minimal

    result = {
        "machine": "Moore" if state_outputs else "Mealy" if outputs else "no outputs",
        "state_bits_msb_first": ffs, "codes": code, "reset_state": reset_state,
        "unused_codes": [c for c in (f"{k:0{n}b}" for k in range(1 << n)) if c not in state_of],
        "state_table": [{"state": s, "code": code[s], **({"in": f"{v:0{m}b}"} if m else {}), "next": to, "next_code": code[to],
                         **({"out": out} if outputs else {})} for (s, v), (to, out) in sorted(table.items(), key=lambda q: (states.index(q[0][0]), q[0][1]))],
        "flip_flop_equations": {f"{pin}{f[1:]}": qm.expression(terms[f, pin]) for f, pin in pins},
        "output_equations": {o: qm.expression(terms[o]) for o in outputs},
        "equations_proven_minimal": proven,
    }
    if target:
        sources = {f: (f"{f}.Q", f"{f}.QN") for f in ffs} | {i: (i, None) for i in inputs}
        net = _Gates(sources, set(names), style == "NAND", ffs[-1])
        flops = []
        for f, bit in zip(ffs, code[reset_state]):
            flops.append({"name": f, "type": flipflop, "edge": edge, "CLK": "CLK", "PR" if bit == "1" else "CLR": "nRESET",
                          **{pin: net.build(terms[f, pin]) for pin in FF_PINS[flipflop]}})
        driven = {o: net.build(terms[o]) for o in outputs} | {f: f"{f}.Q" for f in ffs}
        made = create_circuit(str(target), [*inputs, "nRESET"], net.gates, driven, clocks=["CLK"], flipflops=flops, clock_period_ns=clock_period_ns)
        cases = _verify(str(target), made["names_in_file"], ffs, code, table, inputs, outputs, "nRESET", code[reset_state],
                        int(edge == "PET"), unused_states == "DONT_CARE")
        result["circuit"] = {**made, "verified": f"Simulated all {cases} combinations of state and input; every one matches the table."}
    return result
