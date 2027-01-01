"""Tools that compare circuits and export Verilog."""
from __future__ import annotations

import itertools
import re

from .app import READS, mcp
from .common import table_for
from .library import LIB, asynchronous, verilog, verilog_state
from .pbs import FF_PINS, Circuit, MAX_INPUTS


@mcp.tool(title="Compare circuits", annotations=READS)
def compare_circuits(path_a: str, path_b: str, output_a: str = "", output_b: str = "") -> list[dict]:
    """Check whether outputs behave identically, matching inputs by name.

    By default compares same-named outputs. Give output_a and output_b to compare one specific
    pair instead; path_a and path_b may be the same file (e.g. an original vs its NAND version).
    """
    a, b = Circuit(path_a), Circuit(path_b)
    if bool(output_a) != bool(output_b):
        raise ValueError("Give both output_a and output_b, or neither.")
    names_b = {o.name: o for o in b.outputs}
    if output_a:
        chosen = a.pick(output_a, a.outputs)
        a.outputs, names_b = [chosen], {chosen.name: b.pick(output_b, b.outputs)}
    res = []
    for o in a.outputs:
        if o.name not in names_b:
            res.append({"output": o.name, "result": "missing in second circuit"})
            continue
        try:
            (ia, ra), (ib, rb) = table_for(a, o), table_for(b, names_b[o.name])
        except ValueError as e:
            res.append({"output": o.name, "result": f"not comparable: {e}"})
            continue
        na, nb = [i.name for i in ia], [i.name for i in ib]
        names = sorted(set(na) | set(nb))
        if len(names) > MAX_INPUTS:
            res.append({"output": o.name, "result": "too many inputs"})
            continue

        def look(rows, order, env):
            return rows[int("".join(str(env[n]) for n in order) or "0", 2)]

        diff = undefined = None
        for bits in itertools.product((0, 1), repeat=len(names)):
            env = dict(zip(names, bits))
            va, vb = look(ra, na, env), look(rb, nb, env)
            if va is None or vb is None:
                undefined = env
            elif va != vb:
                diff = {"inputs": env, "first": va, "second": vb}
                break
        if diff:
            res.append({"output": o.name, "result": "different", "counterexample": diff})
        elif undefined:
            res.append({"output": o.name, "result": "undefined for some inputs", "example": undefined})
        else:
            res.append({"output": o.name, "result": "equivalent"})
    for name in names_b.keys() - {o.name for o in a.outputs}:
        res.append({"output": name, "result": "missing in first circuit"})
    return res


@mcp.tool(title="Export Verilog", annotations=READS)
def export_verilog(path: str) -> str:
    """Return the circuit as Verilog: one module with gates, flip-flops and the logic of library parts.

    Switches, push-buttons, dip switches and clocks become inputs named in_<label>, outputs out_<label>. Flip-flops and counters
    start unknown (x), as in DEEDS, until something clears, presets or loads them. With clear and preset active together, clear wins here,
    while the simulator reports an unknown output.
    """
    c = Circuit(path)
    if c.unsupported:
        raise ValueError("Cannot export: unsupported components present: " + ", ".join(sorted({p.title for p in c.unsupported})))
    ident, used = {}, set()

    def fresh(base: str) -> str:
        base = re.sub(r"[^A-Za-z0-9_]", "_", base.replace("'", "_n"))
        while base in used:
            base += "_"
        used.add(base)
        return base

    for prefix, group in (("in_", c.inputs + c.clocks), ("out_", c.outputs), ("", c.gates)):
        for p in group:
            ident[p.id] = fresh(prefix + p.name)
    literal = {c.net(u, 0): "1'b1" if u.kind == "LIB_LEVEL_HIGH" else "1'b0" for u in c.levels if 0 in u.links}
    wires: dict = {}  # net -> the wire that carries an output of a flip-flop or library part
    for f in c.ffs:
        for pin, o in (("q", "Q"), ("qb", "QN")):
            if (n := c.ff_net(f, pin)) is not None:
                wires.setdefault(n, []).append(fresh(f"{f.name}_{o}"))
    for u in c.libs:
        for nm, _, _, d in LIB[u.code][4].values():
            if d == "out" and (n := c.lib_net(u, nm)) is not None:
                wires.setdefault(n, []).append(fresh(f"{u.name}_{nm}"))

    def sig(net) -> str:
        names = [ident[p.id] for p in c.drivers.get(net, [])] + wires.get(net, []) + ([literal[net]] if net in literal else [])
        if len(names) > 1:
            raise ValueError("Cannot export: outputs are shorted together.")
        return names[0] if names else "1'bx"

    lines = []

    def clock(name: str, signal: str) -> str:
        """An edge needs a signal, not a constant."""
        if "'b" not in signal:
            return signal
        lines.append(f"  wire {(w := fresh(name))} = {signal};")
        return w

    def assign(pins: dict) -> None:
        for net, value in pins.items():
            if net is not None:
                lines.append(f"  assign {wires[net][0]} = {value};")

    for f in c.ffs:
        kind, edge = f.ff
        pin = {nm: sig(c.ff_net(f, nm)) for nm in FF_PINS[kind] if nm not in ("q", "qb")}
        reg = fresh(f"{f.name}_q")
        events, chain = asynchronous(pin, "clr", "pr", reg, "1'b0", "1'b1")
        sens = " or ".join([("posedge " if edge == "PET" else "negedge ") + clock(f"{f.name}_clk", pin["clk"]), *events])
        new = pin["d"] if kind == "D" else f"{pin['j']} ? ({pin['k']} ? ~{reg} : 1'b1) : ({pin['k']} ? 1'b0 : {reg})"
        lines += [f"  reg {reg};", f"  always @({sens}) {chain}{reg} <= {new};"]
        assign({c.ff_net(f, "q"): reg, c.ff_net(f, "qb"): f"~{reg}"})
    for u in c.libs:
        pin = {nm: sig(c.lib_net(u, nm)) for nm, _, _, d in LIB[u.code][4].values() if d == "in"}
        outs = {nm: c.lib_net(u, nm) for nm, _, _, d in LIB[u.code][4].values() if d == "out"}
        if u in c.comb_libs:
            assign({n: verilog(u.kind, pin, nm) for nm, n in outs.items()})
            continue
        if "Ck" in pin:
            pin["Ck"] = clock(f"{u.name}_Ck", pin["Ck"])
        text, value = verilog_state(u.kind, pin, fresh(f"{u.name}_q"))
        lines += text
        assign({n: value[nm] for nm, n in outs.items()})

    mod = re.sub(r"\W", "_", c.path.stem, flags=re.ASCII)
    mod = mod if re.match(r"[A-Za-z_]", mod) else "_" + mod
    ports = [f"input {ident[i.id]}" for i in c.inputs + c.clocks] + [f"output {ident[o.id]}" for o in c.outputs]
    head = [f"module {mod}(", "  " + ",\n  ".join(ports), ");"]
    head += [f"  wire {name};" for name in [ident[g.id] for g in c.gates] + [w for names in wires.values() for w in names]]
    lines += [f"  {g.kind.lower()} u_{ident[g.id]}({', '.join([ident[g.id]] + [sig(n) for n in c.gate_nets(g)])});" for g in c.gates]
    lines += [f"  assign {ident[o.id]} = {sig(c.out_net(o))};" for o in c.outputs]
    return "\n".join(head + lines + ["endmodule", ""])
