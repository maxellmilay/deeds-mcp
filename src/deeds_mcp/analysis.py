"""Tools that read, check and simulate circuits, and draw timing diagrams."""
from __future__ import annotations

from pathlib import Path
import itertools
import struct

from .app import READS, WRITES_NEW_FILE, mcp
from .common import hatch_rows, new_png, table_for
from .pbs import OLD_XNOR, Circuit, FF_PINS, lib_def, show
from .sim import ff_async, ff_next, run_circuit


@mcp.tool(title="List circuits", annotations=READS)
def list_circuits(folder: str) -> list[dict]:
    """List Deeds .pbs circuit files under a folder."""
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ValueError(f"No such folder: {folder}")
    return [{"path": str(p), "bytes": p.stat().st_size} for p in itertools.islice(sorted(root.rglob("*.pbs")), 500)]


@mcp.tool(title="Read circuit", annotations=READS)
def read_circuit(path: str) -> dict:
    """Read a .pbs file: inputs, outputs, gates with their connections, and text notes.

    `at` gives schematic [x, y] (y grows downward); use it to relate notes to nearby outputs.
    """
    c = Circuit(path)

    def src(net):
        names = [p.name for p in c.drivers.get(net, [])] + ([c.ff_out_names[net]] if net in c.ff_out_names else [])
        return "+".join(names) or "unconnected"

    def ff_info(f):
        pins = FF_PINS[f.ff[0]]
        return {"name": f.name, "type": f"{f.ff[0]} flip-flop, {'positive' if f.ff[1] == 'PET' else 'negative'}-edge", "at": [f.x, f.y],
                **{k: (src(c.ff_net(f, k)) if c.ff_net(f, k) is not None else "unconnected") for k in pins if k not in ("q", "qb")}}

    return {
        "file": c.path.name,
        "format_version": c.version,
        "inputs": [i.name for i in c.inputs],
        "push_buttons": [i.name for i in c.inputs if i.kind == "BUTTON"],
        "dip_switches": [p.name for p in c.dips],
        "clocks": [k.name for k in c.clocks],
        "flip_flops": [ff_info(f) for f in c.ffs],
        "outputs": [{"name": o.name, "at": [o.x, o.y], "driven_by": src(c.out_net(o)), "depends_on": [i.name for i in c.cone(o)[0]]} for o in c.outputs],
        "gates": [{"name": g.name, "type": g.kind, "inputs": [src(n) for n in c.gate_nets(g)]} for g in c.gates],
        "library_parts": [{"name": u.name, "type": lib_def(u)[1], "at": [u.x, u.y],
                           "pins": {nm: (src(c.net(u, pn)) if pn in u.links else "unconnected") for pn, (nm, _x, _y, _d) in lib_def(u)[4].items()}}
                          for u in c.libs],
        "displays": [{"type": p.title, "at": [p.x, p.y], "pins": {n: src(c.net(p, n)) for n in sorted(p.links)}} for p in c.displays],
        "notes": [{"text": t.label.strip(), "at": [t.x, t.y]} for t in c.of("TEXT")],
        "unsupported": sorted({p.title for p in c.unsupported}),
        "warnings": c.warnings,
    }


@mcp.tool(title="Check circuit wiring", annotations=READS)
def check_circuit(path: str) -> dict:
    """Find wiring problems: unconnected pins, shorted outputs, dangling wires, unsupported parts."""
    c = Circuit(path)
    issues = []
    for g in c.gates:
        where = f"{g.kind} {g.name} at ({g.x},{g.y})"
        bad = sum(1 for n in c.gate_nets(g) if n is None or not (c.drivers.get(n) or n in c.ff_out_nets))
        if bad and not c.unsupported:
            issues.append(f"{where}: {bad} input(s) not driven")
        if 0 not in g.links:
            issues.append(f"{where}: output not connected")
        if g.code & 0xFF00 == OLD_XNOR:
            issues.append(f"{where}: DEEDS cannot load this file, because versions before 0.4.0 wrote XNOR gates with a wrong part code; "
                          "make a copy with edit_circuit, which corrects them, or create the circuit again")
    for o in c.outputs:
        if not c.unsupported and not (c.drivers.get(c.out_net(o)) or c.out_net(o) in c.ff_out_nets):
            issues.append(f"Output {o.name}: not driven")
    notes = []
    for f in c.ffs:
        need = ["clk", "d"] if f.ff[0] == "D" else ["clk", "j", "k"]
        for k in need:
            n = c.ff_net(f, k)
            if n is None or not (c.drivers.get(n) or n in c.ff_out_nets):
                issues.append(f"{f.kind} {f.name} at ({f.x},{f.y}): {k.upper()} input not driven")
        for k in ("pr", "clr"):
            if c.ff_net(f, k) is None:
                issues.append(f"{f.kind} {f.name} at ({f.x},{f.y}): {k.upper()} is unconnected, which DEEDS reads as unknown, so Q becomes unknown; connect it to a 1")
    for u in c.libs:
        driven = lambda n: n is not None and (c.drivers.get(n) or n in c.ff_out_nets)
        for nm in [nm for nm, _, _, d in lib_def(u)[4].values() if d == "in" and not driven(c.lib_net(u, nm))]:
            text = f"{lib_def(u)[1]} {u.name} at ({u.x},{u.y}): {nm} is not connected, which is read as unknown"
            (issues if nm in ("Ck", "CL'", "PR'") and not c.unsupported else notes).append(text)
    for i in c.inputs + c.clocks:
        if not i.links and i.kind.startswith("DIP") and any(j.links for j in c.inputs if j.code == i.code and j.owner is i.owner):
            notes.append(f"Switch {i.name} of a dip switch is not used")
        elif not i.links:
            issues.append(f"{'Clock' if i.kind == 'CLOCK' else 'Input'} {i.name}: not connected")
    for drv in c.drivers.values():
        if len(drv) > 1:
            issues.append("Outputs shorted together: " + ", ".join(p.name for p in drv))
    loose = [f"({w.x},{w.y})" for w in c.of("WIRE") if len(w.links) < 2]
    for u in c.unsupported:
        issues.append(f"Unsupported component: {u.title} (code 0x{u.code:04X}) at ({u.x},{u.y})")
    return {"ok": not issues and not c.warnings, "issues": issues, "harmless_loose_wire_ends": loose, "warnings": c.warnings, "notes": notes}


@mcp.tool(title="Truth table", annotations=READS)
def truth_table(path: str, output: str = "") -> list[dict]:
    """Truth table per output, over only the inputs it depends on. Leave `output` empty for all."""
    c = Circuit(path)
    result = []
    for o in [c.pick(output, c.outputs)] if output else c.outputs:
        try:
            ins, rows = table_for(c, o)
        except ValueError as e:
            if output:
                raise
            result.append({"output": o.name, "error": str(e)})
            continue
        n = len(ins)
        result.append({
            "output": o.name,
            "inputs_msb_first": [i.name for i in ins],
            "minterms": [k for k, v in enumerate(rows) if v == 1],
            "rows": [f"{k:0{n}b} -> {show(v)}" if n else show(v) for k, v in enumerate(rows)],
        })
    return result


@mcp.tool(title="Simulate circuit", annotations=READS)
def simulate(path: str, steps: list[dict[str, int]], initial: dict[str, int] = {}) -> list[dict]:
    """Apply input values step by step and return all outputs after each step.

    Each step maps input names to 0/1. Inputs keep their value between steps and are X
    (unknown) until first set, so gate-level latches work. Zero-delay: no timing or glitches.

    Circuits with clocks and flip-flops are supported (D and JK, positive or negative edge, with PR/CLR
    active low), and so are the DEEDS library parts that create_circuit offers. Set a clock by its name, 0 then 1, to make an edge. `initial` sets flip-flop outputs
    before the first step, e.g. {"ff1": 1}; otherwise they start unknown (X) until set.
    """
    c = Circuit(path)
    if c.unsupported:
        raise ValueError("Circuit has unsupported components: " + ", ".join(sorted({p.title for p in c.unsupported})))
    if c.ffs or c.clocks or c.libs:
        return [{"applied": e["applied"], "inputs": {k: show(v) for k, v in e["inputs"].items()},
                 "outputs": {k: show(v) for k, v in e["outputs"].items()},
                 "flip_flops": {k: {a: show(b) for a, b in v.items()} for k, v in e["flip_flops"].items()},
                 "library_parts": {k: {a: show(b) for a, b in v.items()} for k, v in e["library_parts"].items()}} for e in run_circuit(c, steps, initial)]
    values: dict[int, int] = {}
    nets: dict | None = None
    log = []
    for step in steps:
        for name, v in step.items():
            if v not in (0, 1):
                raise ValueError(f"{name}: value must be 0 or 1")
            values[c.pick(name, c.inputs).id] = v
        nets = c.settle(values, nets)
        log.append({"applied": step, "outputs": {o.name: show(nets.get(c.out_net(o))) for o in c.outputs}})
    return log


@mcp.tool(title="Draw timing diagram", annotations=WRITES_NEW_FILE)
def timing_diagram(path: str, steps: list[dict[str, int]], out_png: str, initial: dict[str, int] = {}, title: str = "") -> dict:
    """Simulate a circuit with clocks/flip-flops and draw its timing diagram as a PNG (never overwrites).

    steps is as in simulate; each step is one equal-width interval. Rows: every switch and clock, then every
    output. Undefined values (X) are drawn hatched, as DEEDS does. Returns the per-step table too.
    """
    c = Circuit(path)
    if c.unsupported:
        raise ValueError("Circuit has unsupported components: " + ", ".join(sorted({p.title for p in c.unsupported})))
    out = new_png(out_png)
    log = run_circuit(c, steps, initial)
    rows = [(n, [e["inputs"][n] for e in log]) for n in (i.name for i in c.inputs + c.clocks)]
    rows += [(n, [e["outputs"][n] for e in log]) for n in (o.name for o in c.outputs)]
    hatch_rows(rows, list(range(len(log) + 1)), out, marks=range(len(log) + 1)[:-1], title=title)
    return {"created": str(out), "steps": [{k: v for k, v in e.items() if k != "applied"} | {"applied": e["applied"]} for e in log]}


def input_events(c: Circuit, clock_period_ns: float, end_ps: int, constants: dict, rise_at_ns: float):
    """Time-ordered (ps, {name: level}) events from the file's test sequences plus the clock."""
    ev: dict[int, dict] = {0: {}}
    for i in c.inputs:
        ev[0][i.name] = constants.get(i.name, 0)
        if i.seq and i.name not in constants:
            t, lvl = 0, 0
            for dur in i.seq[1]:
                t += dur
                lvl ^= 1
                if t > end_ps:
                    break
                ev.setdefault(t, {})[i.name] = lvl
    half = int(clock_period_ns * 500)
    for k in c.clocks:
        ev[0][k.name] = 0
        t, lvl = int(rise_at_ns * 1000), 1
        while t <= end_ps:
            ev.setdefault(t, {})[k.name] = lvl
            t += half
            lvl ^= 1
    return sorted(ev.items())


@mcp.tool(title="Set test sequence", annotations=WRITES_NEW_FILE)
def set_test_sequence(path: str, out_path: str, segments_ns: dict[str, list[float]]) -> dict:
    """Copy a .pbs circuit and replace the saved test sequence of some inputs (never overwrites out_path).

    segments_ns maps an input's label to its segment durations in nanoseconds. The input starts at 0, flips at the
    end of each segment, and keeps its final level afterwards (an empty list = constant 0). Only inputs that already
    have a test sequence in the file (create one in DEEDS first) can be changed. Verify the copy by opening it in DEEDS.
    """
    c = Circuit(path)
    if not c.stamped:
        raise ValueError("Only files in the 1.038+ format can be rewritten this way.")
    out = Path(out_path).expanduser()
    if out.suffix.lower() != ".pbs" or out.exists() or not out.parent.is_dir():
        raise ValueError("out_path must be a new .pbs file in an existing folder")
    d = c.path.read_bytes()
    edits = []
    for name, segs in segments_ns.items():
        part = c.pick(name, c.inputs)
        if not getattr(part, "seq_at", None):
            raise ValueError(f"'{name}' has no saved test sequence in this file; create one in DEEDS first.")
        ps = [round(x * 1000) for x in segs]
        if any(v <= 0 or v > 0xFFFFFFFF for v in ps):
            raise ValueError("segment durations must be positive")
        old = struct.unpack_from("<I", d, part.seq_at)[0]
        edits.append((part.seq_at, part.seq_at + 4 + 4 * old, struct.pack(f"<I{len(ps)}I", len(ps), *ps)))
    new, last = bytearray(), 0
    for a, b, blob in sorted(edits):
        new += d[last:a] + blob
        last = b
    new += d[last:]
    out.write_bytes(bytes(new))
    chk = Circuit(str(out))
    return {"created": str(out), "sequences": {i.name: [x / 1000 for x in i.seq[1]] for i in chk.inputs if i.seq}}


@mcp.tool(title="Run saved test sequence", annotations=WRITES_NEW_FILE)
def run_test_sequence(path: str, out_png: str, end_ns: float = 0, clock_period_ns: float = 0, first_rise_ns: float = 0,
                      initial: dict[str, int] = {}, constants: dict[str, int] = {}) -> dict:
    """Run the test sequences saved in a .pbs file through a clocked simulation and draw the DEEDS-style timing diagram.

    Inputs follow their saved sequence (they start at 0 and alternate at the saved durations, keeping the last level);
    switches with no sequence stay 0, as in DEEDS, unless `constants` sets them, e.g. {"d-pet preset": 1}. The clock
    period is read from the file when 0 (else 200 ns); the first rising edge is half a period unless given (a DEEDS
    clock starts low). `initial` sets flip-flop outputs, e.g. {"ff1": 0}; otherwise they start
    unknown and are hatched until PR/CLR or a clock edge sets them. end_ns 0 = the end of the longest sequence + 200 ns.
    PR and CLR are active low (the symbols show inversion bubbles). Never overwrites out_png.
    """
    c = Circuit(path)
    if c.unsupported:
        raise ValueError("Circuit has unsupported components: " + ", ".join(sorted({p.title for p in c.unsupported})))
    out = new_png(out_png)
    if not clock_period_ns:
        clock_period_ns = next((k.period_ns for k in c.clocks if k.period_ns), 200)
    first_rise_ns = first_rise_ns or clock_period_ns / 2
    longest = max([sum(i.seq[1]) for i in c.inputs if i.seq] + [0])
    end_ps = int((end_ns or longest / 1000 + 200) * 1000)
    events = input_events(c, clock_period_ns, end_ps, constants, first_rise_ns)
    log = run_circuit(c, [e for _, e in events], initial)
    times = [t for t, _ in events] + [end_ps]
    names_in = [i.name for i in c.inputs + c.clocks]
    rows = [(n, [e["inputs"][n] for e in log]) for n in names_in]
    rows += [(n, [e["outputs"][n] for e in log]) for n in (o.name for o in c.outputs)]
    rises = [t for (t, e), prev in zip(events[1:], events) if any(e.get(k.name) == 1 for k in c.clocks)]
    ticks = [(t, f"{t / 1e6:g} \u00b5s") for t in range(0, end_ps + 1, 1_000_000)]
    hatch_rows(rows, times, out, marks=rises, title=Path(path).name, ticks=ticks)
    return {"created": str(out), "end_ns": end_ps / 1000, "clock_rising_edges_ns": [t / 1000 for t in rises],
            "sequences": {i.name: {"name": i.seq[0], "segment_ns": [d / 1000 for d in i.seq[1]]} for i in c.inputs if i.seq},
            "at_each_rising_edge": [{"edge": k + 1, "t_ns": t / 1000,
                                     "flip_flops": {f: {a: show(b) for a, b in v.items()} for f, v in log[[tt for tt, _ in events].index(t)]["flip_flops"].items()}}
                                    for k, t in enumerate(rises)]}


DEVICES = ("SR_NOR", "GATED_SR", "GATED_D", "D_PET", "D_NET", "JK_PET", "JK_NET", "T_PET", "T_NET")


def device_run(device: str, sig: dict[str, list], initial_q, active_low: bool = True) -> list:
    """Q per interval for one latch or flip-flop. sig holds one level (0/1) per interval for each input."""
    n = len(next(iter(sig.values())))
    q, out = initial_q, []
    for i in range(n):
        g = lambda name, k=i: sig[name][k] if name in sig else None
        if device == "SR_NOR":
            s_, r_ = g("S"), g("R")
            q = 'x' if (s_, r_) == (1, 1) else 1 if s_ == 1 else 0 if r_ == 1 else q
        elif device == "GATED_SR":
            if g("E") == 1:
                s_, r_ = g("S"), g("R")
                q = 'x' if (s_, r_) == (1, 1) else 1 if s_ == 1 else 0 if r_ == 1 else q
        elif device == "GATED_D":
            if g("E") == 1:
                q = g("D")
        else:
            kind, edge = ("D" if device[0] == "D" else "JK" if device[0] == "J" else "T"), device[-3:]
            applies, forced = ff_async(g("PR") if "PR" in sig else 1, g("CLR") if "CLR" in sig else 1, active_low)
            if applies:
                q = forced if forced is not None else 'x'
            elif i > 0 and sig["CLK"][i - 1] is not None:
                hit = (sig["CLK"][i - 1], sig["CLK"][i]) == ((0, 1) if edge == "PET" else (1, 0))
                if hit:
                    if kind == "T":
                        q = (None if q in (None, 'x') else 1 - q) if g("T", i - 1) == 1 else q
                    else:
                        v = {"d": g("D", i - 1)} if kind == "D" else {"j": g("J", i - 1), "k": g("K", i - 1)}
                        q = ff_next("D" if kind == "D" else "JK", None if q == 'x' else q, v)
        q = None if q == 'x' else q
        out.append(q)
    return out


@mcp.tool(title="Latch or flip-flop timing diagram", annotations=WRITES_NEW_FILE)
def device_timing(device: str, signals: dict[str, list[list[float]]], end: float, out_png: str, initial_q: int | None = None,
                  marks: list[float] = [], pr_clr_active_low: bool = True, title: str = "") -> dict:
    """Timing diagram for a single latch or flip-flop, with no .pbs file needed (never overwrites out_png).

    device: SR_NOR, GATED_SR, GATED_D, D_PET, D_NET, JK_PET, JK_NET, T_PET or T_NET (PET/NET = positive/negative edge).
    signals: each input as edges [[time, level], ...] starting at time 0. Names: S R; S R E; D E; D CLK; J K CLK; T CLK;
    optional PR and CLR on flip-flops. end: last time shown. initial_q: 0, 1, or null for undefined (hatched until first set).
    Both PR and CLR active, or S = R = 1 on a latch, gives an undefined (hatched) output.
    """
    if device not in DEVICES:
        raise ValueError(f"device must be one of {', '.join(DEVICES)}")
    if initial_q not in (None, 0, 1):
        raise ValueError("initial_q must be 0, 1 or null")
    out = new_png(out_png)
    edges = {k: sorted((float(t), int(v)) for t, v in e) for k, e in signals.items()}
    for k, e in edges.items():
        if not e or e[0][0] != 0 or any(v not in (0, 1) for _, v in e) or e[-1][0] >= end:
            raise ValueError(f"{k}: edges must start at time 0, use levels 0/1 and end before `end`")
    times = sorted({t for e in edges.values() for t, _ in e} | {float(end)})
    pts = times[:-1]
    level = lambda e, t: [v for tt, v in e if tt <= t][-1]
    sig = {k: [level(e, t) for t in pts] for k, e in edges.items()}
    q = device_run(device, sig, initial_q, pr_clr_active_low)
    rows = [(k, sig[k]) for k in sig] + [("Q", q), ("Qbar", [None if v is None else 1 - v for v in q])]
    hatch_rows(rows, times, out, marks=marks, title=title or device)
    return {"created": str(out), "intervals": [{"from": a, "to": b, **{k: sig[k][i] for k in sig}, "Q": show(q[i])} for i, (a, b) in enumerate(zip(times, times[1:]))]}
