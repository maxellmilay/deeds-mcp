"""Zero-delay logic simulation: gates, flip-flops, clocks and library parts."""
from __future__ import annotations

from .pbs import Circuit, Part, lib_def


# ---------------------------------------------------------------- flip-flops and timing

def ff_next(kind: str, q, v: dict):
    """Next Q after an active clock edge. kind 'D' or 'JK'; v holds the pre-edge inputs (None = unknown)."""
    if kind == "D":
        return v["d"]
    j, k = v["j"], v["k"]
    if j == 0 and k == 0:
        return q
    if j == 1 and k == 0:
        return 1
    if j == 0 and k == 1:
        return 0
    if j == 1 and k == 1:
        return None if q is None else 1 - q
    return None


def ff_async(pr, clr, active_low: bool = True):
    """Asynchronous preset/clear. Returns (applies, q). Both active together is invalid (q None)."""
    on = 0 if active_low else 1
    if pr == on and clr == on:
        return True, None
    if pr == on:
        return True, 1
    if clr == on:
        return True, 0
    return False, None


def _num(bits):
    """Bits (MSB first, each 0/1/None) -> int, or None if any is unknown."""
    if any(b is None for b in bits):
        return None
    return int("".join(map(str, bits)), 2) if bits else 0


def _bits(n: int | None, width: int):
    return [None] * width if n is None else [int(b) for b in format(n, f"0{width}b")]


def lib_comb(kind: str, v: dict) -> dict:
    """Combinational library parts (decoder, mux): pin values -> output pin values. Unconnected pins read None."""
    if kind.startswith("LIB_DECODER"):
        n = int(kind[-1]) if kind.endswith("8") else 2
        bits = 3 if kind.endswith("_8") else 2
        outs = 8 if bits == 3 else 4
        en, addr = v.get("EN"), _num([v.get(f"A{i}") for i in range(bits - 1, -1, -1)])
        if en == 0:
            return {f"Y{i}": 0 for i in range(outs)}
        if en is None or addr is None:
            return {f"Y{i}": None for i in range(outs)}
        return {f"Y{i}": int(i == addr) for i in range(outs)}
    if kind.startswith("LIB_MUX"):
        four = kind.endswith("4_1")
        idx = _num([v.get("S1"), v.get("S0")] if four else [v.get("S0")])
        ins = [v.get(f"I{i}") for i in range(4 if four else 2)]
        if idx is None:
            return {"Q": ins[0] if all(x == ins[0] for x in ins) else None}
        return {"Q": ins[idx]}
    raise KeyError(kind)


def lib_seq(kind: str, q, now: dict, pre: dict, edge: bool):
    """Next state of a counter or register. q = state (int for counters, list of bits for registers, None unknown).
    `now` are current pin values (asynchronous clear), `pre` the values just before the clock edge."""
    if kind.startswith("LIB_COUNTER"):
        width = 8 if kind.endswith("8") else 4
        if now.get("CL'") == 0:
            return 0
        if now.get("CL'") is None:
            return None
        if not edge:
            return q
        if kind.endswith("UCNT4"):  # simple up counter: Ck, CL', Q3..Q0, TC (behaviour assumed, not yet measured)
            return None if q is None else (q + 1) % 16
        ld, en, et, ud = pre.get("LD"), pre.get("En"), pre.get("Et"), pre.get("U/D'")
        if ld == 1:
            return _num([pre.get(f"P{i}") for i in range(width - 1, -1, -1)])
        if ld is None:
            return None
        if en == 0 or et == 0:
            return q
        if en is None or et is None or ud is None or q is None:
            return None
        return (q + (1 if ud == 1 else -1)) % (1 << width)
    if kind.startswith("LIB_REGISTER"):
        width = 8 if kind.endswith("8") else 4
        if now.get("CL'") == 0:
            return [0] * width
        if now.get("CL'") is None:
            return [None] * width
        if not edge:
            return q
        mode = _num([pre.get("S1"), pre.get("S0")])
        if mode is None:
            return [None] * width
        if mode == 0:
            return q
        if mode == 1:  # shift right: InR enters at the top bit
            return [pre.get("InR")] + q[:-1]
        if mode == 2:  # shift left: InL enters at Q0
            return q[1:] + [pre.get("InL")]
        return [pre.get(f"P{i}") for i in range(width - 1, -1, -1)]
    raise KeyError(kind)


def lib_state_outputs(u: Part, q, now: dict) -> dict:
    kind = u.kind
    if kind.startswith("LIB_COUNTER"):
        width = 8 if kind.endswith("8") else 4
        out = {f"Q{width - 1 - i}": b for i, b in enumerate(_bits(q, width))}
        ud = 1 if kind.endswith("UCNT4") else now.get("U/D'")
        top = (1 << width) - 1
        out["TC"] = None if q is None or ud is None else int(q == (top if ud == 1 else 0))
        return out
    return {f"Q{len(q) - 1 - i}": b for i, b in enumerate(q)}


def run_circuit(c: Circuit, steps: list[dict], initial: dict | None = None):
    """Zero-delay simulation with flip-flops. Inputs and clocks keep their values between steps.

    A flip-flop samples D (or J, K) from just before the clock edge. Unconnected PR/CLR pins count as
    inactive. Returns one record per step: inputs, outputs, and each flip-flop's Q and Qbar.
    """
    state = {}
    for name, v in (initial or {}).items():
        f = next((f for f in c.ffs if f.name == name), None)
        if f is None or v not in (0, 1):
            raise ValueError(f"initial: '{name}' must be a flip-flop name ({', '.join(f.name for f in c.ffs)}) with value 0 or 1")
        state[f.id] = (v, 1 - v)
    values: dict[int, int] = {}
    pool = c.inputs + c.clocks
    nets: dict = {}
    log = []
    lstate: dict = {u.id: ([None] * (8 if u.kind.endswith("8") else 4) if u.kind.startswith("LIB_REGISTER") else None)
                    for u in c.libs if u.kind.startswith(("LIB_COUNTER", "LIB_REGISTER"))}

    def lib_pins(u, src):
        names = [nm for nm, _dx, _dy, d in lib_def(u)[4].values() if d == "in"]
        return {nm: (src.get(c.lib_net(u, nm)) if c.lib_net(u, nm) is not None else None) for nm in names}

    def publish_lib(u):
        out = lib_state_outputs(u, lstate[u.id], lib_pins(u, nets)) if u.id in lstate else lib_comb(u.kind, lib_pins(u, nets))
        for nm, v in out.items():
            n = c.lib_net(u, nm)
            if n is not None:
                nets[n] = v

    def load():
        for f in c.ffs:
            q = state.get(f.id, (None, None))
            for key, i in (("q", 0), ("qb", 1)):
                n = c.ff_net(f, key)
                if n is not None:
                    nets[n] = q[i]
        for u in c.libs:
            if u.id in lstate:
                publish_lib(u)

    for step in steps:
        for name, v in step.items():
            if name == "t":
                continue
            if v not in (0, 1):
                raise ValueError(f"{name}: value must be 0 or 1")
            values[c.pick(name, pool).id] = v
        ref = dict(nets)
        load()
        nets = c.settle(values, nets)
        for _ in range(50):
            changed = False
            for f in c.ffs:
                kind, edge = f.ff
                get = lambda src, key: (src.get(c.ff_net(f, key)) if c.ff_net(f, key) is not None else None)
                pr = get(nets, "pr") if c.ff_net(f, "pr") is not None else 1
                clr = get(nets, "clr") if c.ff_net(f, "clr") is not None else 1
                q = state.get(f.id, (None, None))[0]
                applies, forced = ff_async(pr, clr)
                if applies:
                    new = forced
                elif pr is None or clr is None:
                    new = None
                else:
                    before, now = get(ref, "clk"), get(nets, "clk")
                    hit = (before, now) == ((0, 1) if edge == "PET" else (1, 0))
                    names = ("d",) if kind == "D" else ("j", "k")
                    new = ff_next(kind, q, {k: get(ref, k) for k in names}) if hit else q
                st = (new, None if new is None else 1 - new)
                if state.get(f.id, (None, None)) != st:
                    state[f.id] = st
                    changed = True
            for u in c.libs:
                if u.id in lstate:
                    ck = c.lib_net(u, "Ck")
                    edge = ck is not None and (ref.get(ck), nets.get(ck)) == (0, 1)
                    new = lib_seq(u.kind, lstate[u.id], lib_pins(u, nets), lib_pins(u, ref), edge)
                    if new != lstate[u.id]:
                        lstate[u.id] = new
                        changed = True
                else:
                    out = lib_comb(u.kind, lib_pins(u, nets))
                    for nm, v in out.items():
                        n = c.lib_net(u, nm)
                        if n is not None and nets.get(n, "unset") != v:
                            nets[n] = v
                            changed = True
            if not changed:
                break
            ref = dict(nets)
            load()
            nets = c.settle(values, nets)
        else:
            raise ValueError("Circuit does not settle (a flip-flop loop oscillates).")
        log.append({
            "applied": {k: v for k, v in step.items() if k != "t"},
            "inputs": {i.name: values.get(i.id) for i in pool},
            "outputs": {o.name: nets.get(c.out_net(o)) for o in c.outputs},
            "flip_flops": {f.name: {"Q": state.get(f.id, (None, None))[0], "Qbar": state.get(f.id, (None, None))[1]} for f in c.ffs},
            "library_parts": {u.name: {nm: nets.get(c.lib_net(u, nm)) for _n, (nm, _dx, _dy, d) in lib_def(u)[4].items() if d == "out" and c.lib_net(u, nm) is not None}
                              for u in c.libs},
        })
    return log
