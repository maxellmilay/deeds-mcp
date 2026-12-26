"""Tools that compare circuits and export Verilog."""
from __future__ import annotations

import itertools
import re

from .app import READS, mcp
from .common import table_for
from .pbs import Circuit, MAX_INPUTS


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
    """Return the circuit as structural Verilog."""
    c = Circuit(path)
    if c.unsupported:
        raise ValueError("Cannot export: unsupported components present.")
    if len(c.libs) > len(c.comb_libs):
        raise ValueError("Cannot export: counters and registers (library parts) are not supported by the Verilog export yet.")
    if c.ffs or c.clocks:
        raise ValueError("Cannot export: flip-flops and clocks are not supported by the Verilog export yet.")
    ident = {}
    used = set()
    for prefix, group in (("in", c.inputs), ("out", c.outputs), ("g", c.gates)):
        for p in group:
            base = p.name if prefix == "g" else f"{prefix}_{re.sub(r'[^A-Za-z0-9_]', '_', p.name)}"
            while base in used:
                base += "_"
            used.add(base)
            ident[p.id] = base

    def sig(net):
        drv = c.sources(net)
        if len(drv) > 1:
            raise ValueError("Cannot export: outputs are shorted together.")
        if net in lib_wires:
            return lib_wires[net]
        return ident[drv[0].id] if drv else "1'bx"

    lib_wires, lib_lines = {}, []
    for u in c.comb_libs:
        for nm, n in c.lib_pins[u.id]["out"].items():
            if n is not None:
                wire = f"{u.name}_{nm}"
                while wire in used:
                    wire += "_"
                used.add(wire)
                lib_wires[n] = wire
    for u in c.comb_libs:
        pin = {k: sig(n) for k, n in c.lib_pins[u.id]["in"].items()}
        for nm, n in c.lib_pins[u.id]["out"].items():
            if n is None:
                continue
            if u.kind.startswith("LIB_DECODER"):
                address = [pin[f"A{k}"] if int(nm[1:]) >> k & 1 else f"~{pin[f'A{k}']}" for k in range(len(pin) - 1)]
                value = " & ".join([pin["EN"], *reversed(address)])
            elif "S1" in pin:
                value = f"{pin['S1']} ? ({pin['S0']} ? {pin['I3']} : {pin['I2']}) : ({pin['S0']} ? {pin['I1']} : {pin['I0']})"
            else:
                value = f"{pin['S0']} ? {pin['I1']} : {pin['I0']}"
            lib_lines += [f"  wire {lib_wires[n]};", f"  assign {lib_wires[n]} = {value};"]

    mod = re.sub(r"\W", "_", c.path.stem, flags=re.ASCII)
    mod = mod if re.match(r"[A-Za-z_]", mod) else "_" + mod
    ports = [f"input {ident[i.id]}" for i in c.inputs] + [f"output {ident[o.id]}" for o in c.outputs]
    lines = [f"module {mod}(", "  " + ",\n  ".join(ports), ");"]
    lines += [f"  wire {ident[g.id]};" for g in c.gates]
    lines += lib_lines
    lines += [f"  {g.kind.lower()} u_{ident[g.id]}({', '.join([ident[g.id]] + [sig(n) for n in c.gate_nets(g)])});" for g in c.gates]
    lines += [f"  assign {ident[o.id]} = {sig(c.out_net(o))};" for o in c.outputs]
    return "\n".join(lines + ["endmodule", ""])
