"""Checks on where things are drawn. The reader follows stored links, so it cannot see wires that touch on the page."""
from __future__ import annotations

from deeds_mcp.pbs import BUTTON, CLOCK, DIPS, INPUT, JUNCTION, BUF, LIB, NOT, OUTPUT, WIRE, Circuit
from deeds_mcp.writer import FF_IN, FF_OUT, GATE_PINS


def body(p):
    """Drawn outline (x1, y1, x2, y2) without the pins."""
    if p.ff:
        return p.x, p.y - 12, p.x + 12, p.y
    if p.code in LIB:
        return p.x, p.y - LIB[p.code][3] + 2, p.x + LIB[p.code][2], p.y
    if p.code in DIPS:
        return p.x, p.y - 2 * DIPS[p.code] - 2, p.x + 10, p.y
    rows = [dy for _, dy in GATE_PINS[p.fan_in]] if p.fan_in > 1 else [0]
    return p.x, p.y + min(-8, *rows), p.x + (8 if p.fan_in == 1 else 12), p.y + max(0, *rows)


def pin_positions(p):
    if p.code in DIPS:
        return {k: (p.x + 12, p.y - 2 * (DIPS[p.code] - k)) for k in range(DIPS[p.code])}
    if p.code in (INPUT, CLOCK, BUTTON):
        return {0: (p.x + 14, p.y - 4)}
    if p.code == OUTPUT:
        return {1: (p.x - 6, p.y - 4)}
    if p.ff:
        table = list(FF_IN[p.ff[0]].values()) + list(FF_OUT.values())
        return {n: (p.x + dx, p.y + dy) for n, dx, dy in table}
    if p.code in LIB:
        return {n: (p.x + dx, p.y + dy) for n, (_, dx, dy, _d) in LIB[p.code][4].items()}
    if p.code in (NOT, BUF):
        return {0: (p.x + 10, p.y - 4), 1: (p.x - 2, p.y - 4)}
    return {0: (p.x + 14, p.y - 4)} | {n: (p.x - 2, p.y + dy) for n, dy in GATE_PINS[p.fan_in]}


def problems(path) -> list[str]:
    c = Circuit(str(path))
    found = list(c.warnings)
    wires = [(p, c.net(p, 1), *p.geom) for p in c.parts.values() if p.code == WIRE]
    solid = [p for p in c.parts.values() if p.code not in (WIRE, JUNCTION)]
    for p, _, x1, y1, x2, y2 in wires:
        if (x1 == x2) == (y1 == y2) or (x1, y1) > (x2, y2):
            found.append(f"wire {p.geom} is empty, slanted or reversed")
        for pin, (far, _, other) in p.links.items():  # both ends of a link must be at the same place
            q = c.parts[other]
            here = (x1, y1) if pin == 1 else (x2, y2)
            there = q.geom[2 * far - 2:2 * far] if q.code == WIRE else q.geom if q.code == JUNCTION else pin_positions(q)[far]
            if tuple(there) != here:
                found.append(f"wire end {here} is linked to {q.kind} at {there}")
        if len(p.links) != 2:
            found.append(f"wire {p.geom} has a loose end")
    for i, (_, net, ax, ay, bx, by) in enumerate(wires):
        for _, net2, cx, cy, dx, dy in wires[i + 1:]:
            if net == net2 or bx < cx or dx < ax or by < cy or dy < ay:
                continue
            crossing = (ax == bx) != (cx == dx)
            if crossing:  # allowed only if it is inside both wires
                (vx, v1, v2), (hy, h1, h2) = ((ax, ay, by), (cy, cx, dx)) if ax == bx else ((cx, cy, dy), (ay, ax, bx))
                crossing = v1 < hy < v2 and h1 < vx < h2
            if not crossing:
                found.append(f"different nets touch: {(ax, ay, bx, by)} and {(cx, cy, dx, dy)}")
        for p in solid:
            x1, y1, x2, y2 = body(p)
            if ax < x2 and bx > x1 and ay < y2 and by > y1:
                found.append(f"wire {(ax, ay, bx, by)} runs through {p.kind} {p.name}")
    for i, p in enumerate(solid):
        a = body(p)
        if a[0] < 0 or a[1] < 0:
            found.append(f"{p.kind} {p.name} is off the page")
        for q in solid[i + 1:]:
            b = body(q)
            if a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]:
                found.append(f"{p.kind} {p.name} overlaps {q.kind} {q.name}")
    return found
