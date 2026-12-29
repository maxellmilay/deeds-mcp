import sys, struct, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import types
from deeds_mcp import pbs, writer

m = types.SimpleNamespace(**{**vars(pbs), **vars(writer)})  # format constants and the file writer in one namespace

def build_lib_probe(code, plan, period_ns=200):
    """One library part, every input pin on its own switch (Ck on a clock), every output pin on an OUTPUT.
    plan: pin name -> list of change times in ns (switch starts 0, toggles at each time)."""
    kind, label, w, h, pins = m.LIB[code]
    ins = [(n, nm, dx, dy) for n, (nm, dx, dy, d) in pins.items() if d == "in"]
    outs = [(n, nm, dx, dy) for n, (nm, dx, dy, d) in pins.items() if d == "out"]
    parts = []
    def add(c, xy, orient, lab="", **kw):
        parts.append({"code": c, "xy": xy, "orient": orient, "label": lab, "links": {}, **kw}); return parts[-1]
    def flag(q, pin):
        return 4 if q["code"] == m.OUTPUT or q["code"] in m.LIB and m.LIB[q["code"]][4][pin][3] == "in" else 0
    def join(a, pa, b, pb):
        a["links"][pa], b["links"][pb] = (pb, flag(b, pb), b), (pa, flag(a, pa), a)
    ntop = sum(1 for _, _, dx, dy in ins if dy < -h)
    px = 24 + 4 * len(ins) + 14
    py = 20 + 4 * (ntop + 1) + 16
    part = add(code, (px, py), 0)
    ends = {}
    def seg(a, b):
        if a == b: return
        wp = add(m.WIRE, (*a, *b), 4 if a[1] == b[1] else 5)
        ends.setdefault(a, []).append((wp, 1)); ends.setdefault(b, []).append((wp, 2))
    top_row = py - 16
    j = 0; sy = 10
    for k, (n, nm, dx, dy) in enumerate(ins):
        t = 24 + 4 * k
        if nm == "Ck":
            src = add(m.CLOCK, (4, sy), 0, nm, period=period_ns); out = (18, sy - 4); step = 18
        else:
            tm = plan.get(nm, [])
            durs = [int(round(tm[0] * 1000))] + [int(round((b - a) * 1000)) for a, b in zip(tm, tm[1:])] if tm else None
            src = add(m.INPUT, (2, sy), 0, nm, seq=durs); out = (16, sy - 4); step = 14
        ends.setdefault(out, []).append((src, 0))
        pin = (px + dx, py + dy)
        if dx < 0:
            pts = [out, (t, out[1]), (t, pin[1]), pin]
        elif dy < -h + 2 or dy <= -h:      # top pin
            j += 1; r = top_row - 4 * j
            pts = [out, (t, out[1]), (t, r), (pin[0], r), pin]
        else:                               # bottom pin used as input
            r = py + 8 + 4 * k
            pts = [out, (t, out[1]), (t, r), (pin[0], r), pin]
        for a, b in zip(pts, pts[1:]): seg(a, b)
        ends[pin].append((part, n)) if pin in ends else ends.setdefault(pin, [(part, n)])
        sy += step
    xo = px + w + 12 + 6 * len(outs)
    yo = 10
    for k, (n, nm, dx, dy) in enumerate(outs):
        pin = (px + dx, py + dy)
        if dy > 0:   # bottom pin
            r = py + 8 + 10 * k
            pts = [pin, (pin[0], r), (xo, r)]; oy = r
        else:        # right pin
            xr = px + dx + 4 + 4 * k; r = yo
            pts = [pin, (xr, pin[1]), (xr, r), (xo, r)]; oy = r; yo += 10
        for a, b in zip(pts, pts[1:]): seg(a, b)
        ends.setdefault(pin, []).append((part, n))
        o = add(m.OUTPUT, (xo + 6, oy + 4), 0, nm)
        ends.setdefault((xo, oy), []).append((o, 1))
    for (x, y), e in ends.items():
        if len(e) == 2: join(*e[0], *e[1])
        elif len(e) == 3:
            jn = add(m.JUNCTION, (x, y), 3)
            for k, (p, pin) in enumerate(e, 1): join(jn, k, p, pin)
        elif len(e) != 1 or True and len(e) > 3:
            raise ValueError(f"routing error at {(x,y)}: {len(e)} ends")
    for k, p in enumerate(parts, 1): p["id"] = 16 * k
    head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0")
    head += struct.pack("<11I", 0, 5, 20, 0, 0, 0, 0, 0, 0, 0, len(parts))
    return head + b"".join(map(m.encode, parts))

if __name__ == "__main__":
    # Example: write a probe for the universal 4-bit counter to the path given on the command line.
    # plan (ns): pin name -> times at which that switch toggles (it starts at 0); clock edges fall at 100, 300, ...
    out = sys.argv[1] if len(sys.argv) > 1 else "lib_cnt4_probe.pbs"
    plan = {"CL'": [150], "En": [20], "Et": [20], "U/D'": [20], "LD": [],
            "P3": [], "P2": [], "P1": [], "P0": []}
    Path(out).write_bytes(build_lib_probe(0x2710, plan))
    c = m.Circuit(out)
    print(out, c.warnings, len(c.parts))
