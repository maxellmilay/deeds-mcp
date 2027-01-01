"""Layout: the file has the requested connections, and nothing touches or overlaps on the page."""
import random

import pytest

from geometry import problems
from helpers_circuits import adder_subtractor, bcd_to_7seg
from deeds_mcp import writer
from deeds_mcp.pbs import LIB, Circuit, lib_def


def random_circuit(rnd, size):
    """Gates and flip-flops with random sources; some gate inputs feed back from later parts."""
    inputs, clocks = [f"I{k}" for k in range(rnd.randint(1, 8))], ["CK"] if rnd.random() < 0.6 else []
    buttons = [f"B{k}" for k in range(rnd.choice([0, 0, 1, 2]))]
    dips = {f"SW{k}": rnd.choice([4, 8]) for k in range(rnd.choice([0, 0, 1, 2]))}
    gates, ffs, parts, nets = [], [], [], inputs + clocks + buttons + [f"{s}.{k}" for s, n in dips.items() for k in range(n)]
    mix = rnd.choice([["gate"], ["gate", "gate", "ff"], ["gate", "gate", "ff", "lib"]])
    kinds = [("gate" if kind == "ff" and not clocks else kind, f"p{k}") for k in range(size) for kind in [rnd.choice(mix)]]
    types = {n: rnd.choice(list(writer.LIB_TYPES)) for k, n in kinds if k == "lib"}
    pins = lambda n, way: [nm for nm, _, _, d in LIB[writer.LIB_TYPES[types[n]]][4].values() if d == way]
    later = [n if k == "gate" else f"{n}.{rnd.choice(['Q', 'QN'] if k == 'ff' else pins(n, 'out'))}" for k, n in kinds]
    loops = rnd.choice([0, 0, 0.1])
    for k, (kind, name) in enumerate(kinds):
        near = nets[-12:] if rnd.random() < 0.7 else nets
        pick = lambda: rnd.choice(later[k:]) if rnd.random() < loops else rnd.choice(near) if rnd.random() < 0.95 else rnd.choice(["HIGH", "LOW"])
        if kind == "gate":
            t = rnd.choice(["NOT", "BUF", "AND", "NAND", "OR", "NOR", "XOR", "XNOR"])
            gates.append({"name": name, "type": t, "inputs": [pick() for _ in range(1 if t in ("NOT", "BUF") else rnd.choice([2, 3, 4, 5, 6, 8]))]})
            nets = nets + [name]
        elif kind == "lib":
            parts.append({"name": name, "type": types[name], "pins": {nm: pick() for nm in pins(name, "in")}})
            nets = nets + [f"{name}.{o}" for o in pins(name, "out")]
        else:
            f = {"name": name, "type": rnd.choice("DJ"), "edge": rnd.choice(["PET", "NET"]), "CLK": "CK"}
            f |= {"D": pick()} if f["type"] == "D" else {"type": "JK", "J": pick(), "K": pick()}
            f |= {pin: pick() for pin in ("PR", "CLR") if rnd.random() < 0.4}
            ffs.append(f)
            nets = nets + [f"{name}.Q", f"{name}.QN"]
    outputs = {f"O{k}": rnd.choice(nets) for k in range(rnd.randint(1, 6))}
    return inputs, gates, outputs, {"clocks": clocks, "flipflops": ffs, "parts": parts, "buttons": buttons, "dip_switches": dips}


def connections(path, names):
    """Every part's sources, in the names of the request."""
    c = Circuit(path)
    back = {v: k for k, v in names.items()}
    source = {c.net(p, 0): back.get(p.name, p.name) for p in c.inputs + c.clocks + c.gates if 0 in p.links}
    source |= {c.net(u, 0): u.name for u in c.levels}
    for f in c.ffs:
        source |= {c.ff_net(f, pin): f"{back[f.name]}.{o}" for pin, o in (("q", "Q"), ("qb", "QN")) if c.ff_net(f, pin) is not None}
    for u in c.libs:
        for nm, _, _, d in lib_def(u)[4].values():
            if d == "out" and c.lib_net(u, nm) is not None:
                source[c.lib_net(u, nm)] = f"{back[u.name]}.{nm}"
    got = {back.get(g.name, g.name): (g.kind, sorted(source[n] for n in c.gate_nets(g))) for g in c.gates}
    for f in c.ffs:
        pins = ("d", "j", "k", "clk", "pr", "clr")[(f.ff[0] == "JK"):]
        got[back[f.name]] = {p.upper(): source[c.ff_net(f, p)] for p in pins if (f.ff[0] == "D" or p != "d") and (f.ff[0] == "JK" or p not in "jk") and c.ff_net(f, p) is not None}
    for u in c.libs:
        got[back[u.name]] = {nm: source[c.lib_net(u, nm)] for nm, _, _, d in lib_def(u)[4].values() if d == "in"}
    return got | {f"output {o.name}": source[c.out_net(o)] for o in c.outputs}


def check(path, inputs, gates, outputs, **kw):
    made = writer.create_circuit(str(path), inputs, gates, outputs, **kw)
    assert problems(path) == []
    want = {g["name"]: (g["type"], sorted(g["inputs"])) for g in gates}
    want |= {f["name"]: {k: v for k, v in f.items() if k not in ("name", "type", "edge")} for f in kw.get("flipflops", [])}
    want |= {u["name"]: u["pins"] for u in kw.get("parts", [])}
    want |= {f"output {o}": s for o, s in outputs.items()}
    edited = path.with_name(path.stem + "-edited.pbs")  # editing nothing must keep every connection
    renamed = writer.edit_circuit(str(path), str(edited))["names_in_file"]
    assert problems(edited) == []
    for file, names in ((path, made["names_in_file"]), (edited, {k: renamed[v] for k, v in made["names_in_file"].items()})):
        got = connections(str(file), names)
        for f in kw.get("flipflops", []):
            for pin in {"PR", "CLR"} - set(f):
                assert got[f["name"]].pop(pin) == "HIGH"
        assert got == want
    assert made["inputs"] == inputs + kw.get("buttons", []) + [f"{s}.{k}" for s, n in kw.get("dip_switches", {}).items() for k in range(n)] and made["outputs"] == list(outputs)  # the order gives truth tables their meaning
    return made


@pytest.mark.parametrize("seed", range(60))
def test_random_circuits(tmp_path, seed):
    rnd = random.Random(seed)
    inputs, gates, outputs, kw = random_circuit(rnd, rnd.choice([1, 3, 8, 15, 30]))
    check(tmp_path / "r.pbs", inputs, gates, outputs, **kw)


def test_adder_subtractor_fits_the_default_page(tmp_path):
    made = check(tmp_path / "a.pbs", *adder_subtractor())
    assert made["page"]["fits_default_a4_vertical"], made["page"]


def test_bcd_decoder_layout(tmp_path):
    assert check(tmp_path / "b.pbs", *bcd_to_7seg())["page"]["fits_default_a4_vertical"]


def test_the_geometry_check_notices_touching_nets(tmp_path):
    f = tmp_path / "t.pbs"
    writer.create_circuit(str(f), ["A", "B"], [{"name": "g", "type": "AND", "inputs": ["A", "B"]}], {"Y": "g", "Z": "B"})
    c = Circuit(str(f))
    wires = [p for p in c.parts.values() if p.geom and len(p.geom) == 4]
    a = next(w for w in wires if c.net(w, 1) == c.net(c.inputs[0], 0))
    b = next(w for w in wires if c.net(w, 1) == c.net(c.inputs[1], 0))
    import struct
    data = f.read_bytes()
    assert data.count(struct.pack("<4I", *b.geom)) == 1
    f.write_bytes(data.replace(struct.pack("<4I", *b.geom), struct.pack("<4I", *a.geom)))
    assert any("different nets touch" in p for p in problems(f))
