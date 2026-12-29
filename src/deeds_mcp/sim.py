"""Zero-delay logic simulation: gates, flip-flops, clocks and library parts."""
from __future__ import annotations

from .library import active_edge, is_comb, lib_seq, lib_start, lib_state_outputs
from .pbs import Circuit, lib_def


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


def run_circuit(c: Circuit, steps: list[dict], initial: dict | None = None):
    """Zero-delay simulation with flip-flops. Inputs and clocks keep their values between steps.

    A flip-flop samples D (or J, K) from just before the clock edge. An unconnected PR or CLR reads
    as unknown, which makes Q unknown unless the other one is active (seen in DEEDS). Returns one
    record per step: inputs, outputs, and each flip-flop's Q and Qbar.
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
    lstate: dict = {u.id: lib_start(u.kind) for u in c.libs if not is_comb(u.kind)}

    def lib_pins(u, src):
        names = [nm for nm, _dx, _dy, d in lib_def(u)[4].values() if d == "in"]
        return {nm: (src.get(c.lib_net(u, nm)) if c.lib_net(u, nm) is not None else None) for nm in names}

    def publish_lib(u):
        out = lib_state_outputs(u.kind, lstate[u.id], lib_pins(u, nets))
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
                pr, clr = get(nets, "pr"), get(nets, "clr")  # unconnected reads as unknown, as in DEEDS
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
                    now, before = lib_pins(u, nets), lib_pins(u, ref)
                    new = lib_seq(u.kind, lstate[u.id], now, before, (before.get("Ck"), now.get("Ck")) == active_edge(u.kind))
                    if new != lstate[u.id]:
                        lstate[u.id] = new
                        changed = True
                    # TC also follows its input pins, without a clock edge
                    out = lib_state_outputs(u.kind, new, lib_pins(u, nets))
                    changed |= any(nets.get(n) != v for nm, v in out.items() if (n := c.lib_net(u, nm)) is not None)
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
