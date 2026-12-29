"""Placement and routing for new circuits.

Parts stand in columns: switches and clocks in column 0, then one column per logic level, then the outputs. Channel k is
the space between columns k and k + 1. A net has at most one vertical wire in each channel it uses, and passes a column
in a horizontal row that it has to itself. Feedback uses the same rule, just running to the left. A circuit that is too
wide for the page is folded: its levels continue in a second band below the first.

Two nets may cross but never touch: within a channel no two nets have a horizontal wire at the same height, and vertical
wires at the same x are kept apart.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import itertools

from .pbs import JUNCTION, WIRE

PAGE_W, PAGE_H = 400, 567  # DEEDS's default work area, A4 vertical, in grid units


@dataclass
class Pin:
    number: int
    dx: int
    dy: int
    net: str
    row: int | None = None  # height at which the wire leaves towards the channel, if not at the pin itself (top/bottom pins)

    def __post_init__(self):
        if self.row is None:
            self.row = self.dy


@dataclass
class Node:
    """A part to place. Pin offsets, `top` and `bottom` (the free space it needs) are relative to its position."""
    name: str
    code: int
    ins: list[Pin]
    outs: list[Pin]
    top: int
    bottom: int
    width: int
    label: str = ""
    extra: dict = field(default_factory=dict)


@dataclass(eq=False)
class _Item:
    """Something that takes up height in a column: a part, or a net passing through."""
    node: Node | None
    net: str | None
    band: float
    y: int = 0

    @property
    def top(self):
        return self.node.top if self.node else 2

    @property
    def bottom(self):
        return self.node.bottom if self.node else 2

    def left(self):
        return [(p.net, p.row) for p in self.node.ins] if self.node else [(self.net, 0)]

    def right(self):
        return [(p.net, p.row) for p in self.node.outs] if self.node else [(self.net, 0)]


def _levels(sources: list[Node], nodes: list[Node]) -> dict[str, int]:
    """Column of each node: one more than its deepest source. Feedback loops are cut at the node closest to ready."""
    level = {p.net: 0 for s in sources for p in s.outs}
    todo, out = list(nodes), {}
    while todo:
        ready = [n for n in todo if all(p.net in level for p in n.ins)]
        if not ready:
            ready = [min(todo, key=lambda n: sum(p.net not in level for p in n.ins))]
        found = {n.name: 1 + max((level[p.net] for p in n.ins if p.net in level), default=0) for n in ready}
        for n in ready:
            level.update({p.net: found[n.name] for p in n.outs})
        out.update(found)
        todo = [n for n in todo if n.name not in found]
    return out


def _spread(items: list[_Item], wanted: list[float | None]) -> None:
    """Set y as close as possible to the wanted heights (least squares) while keeping the order and the spacing."""
    offset, last, blocks = 0, None, []
    for it, w in zip(items, wanted):
        if last is not None:
            offset += last.bottom + it.top
        last = it
        w = blocks[-1][0] if w is None and blocks else (w or 0) - offset if w is not None else 0
        blocks.append([w, 1, [(it, offset)]])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            v, k, members = blocks.pop()
            u, m, before = blocks[-1]
            blocks[-1] = [(u * m + v * k) / (m + k), m + k, before + members]
    for v, _, members in blocks:
        for it, off in members:
            it.y = 2 * round((v + off) / 2)


def _median(values: list[float]) -> float | None:
    return sorted(values)[(len(values) - 1) // 2] if values else None


class _Plan:
    """One attempt at a layout, for a given number of bands and track spacing."""

    def __init__(self, sources, nodes, sinks, level, bands: int, pitch: int):
        self.pitch = pitch
        depth = max(level.values(), default=0)
        per_band = max(1, -(-depth // bands))
        self.last = min(depth, per_band) + 1  # column of the outputs
        column: dict[str, int] = {s.name: 0 for s in sources} | {s.name: self.last for s in sinks}
        band: dict[str, float] = {s.name: 0 for s in sources} | {s.name: 0 for s in sinks}
        for n in nodes:
            band[n.name], column[n.name] = (level[n.name] - 1) // per_band, (level[n.name] - 1) % per_band + 1
        everything = [*sources, *nodes, *sinks]
        start = {p.net: (column[n.name], band[n.name]) for n in everything for p in n.outs}
        uses: dict[str, list] = {}
        for n in everything:
            for p in n.ins:
                uses.setdefault(p.net, []).append((column[n.name] - 1, band[n.name]))
        self.nets = list(uses)
        self.columns = [[_Item(n, None, band[n.name]) for n in everything if column[n.name] == c] for c in range(self.last + 1)]
        self.count: dict[tuple[str, int], int] = {}  # wires meeting a net's vertical in a channel
        for net, ends in uses.items():
            c0, b0 = start[net]
            self.count[net, c0] = 1
            for ch, _ in ends:
                self.count[net, ch] = self.count.get((net, ch), 0) + 1
            for c in range(min(c0, *(ch for ch, _ in ends)) + 1, max(c0, *(ch for ch, _ in ends)) + 1):
                if c <= c0:  # running back to the left: below the band it comes from
                    b = min(bb for ch, bb in ends if ch < c)
                    b = b0 + 0.5 if b > b0 else b
                else:
                    b = min(bb for ch, bb in ends if ch >= c)
                self.columns[c].append(_Item(None, net, b))
                for ch in (c - 1, c):
                    self.count[net, ch] = self.count.get((net, ch), 0) + 1

    def place(self, passes: int = 6):
        """Yield successive improvements; each pass also uses the neighbours found by the previous one."""
        right_side: list[dict[str, list[int]]] = [{} for _ in self.columns]
        for turn in range(passes):
            left_side: dict[str, list[int]] = {}
            for c, items in enumerate(self.columns):
                want = {}
                for it in items:
                    near = [y - dy for net, dy in it.left() for y in left_side.get(net, ())]
                    if turn or not near:
                        near += [y - dy for net, dy in it.right() for y in right_side[c].get(net, ())]
                    want[id(it)] = _median(near)
                if 0 < c < self.last:
                    items.sort(key=lambda it: (it.band, want[id(it)] is None, want[id(it)] or 0))
                _spread(items, [want[id(it)] for it in items])
                self._separate(items, left_side, c - 1)
                left_side = {}
                for it in items:
                    for net, dy in it.right():
                        left_side.setdefault(net, []).append(it.y + dy)
            right_side = [{} for _ in self.columns]
            for c, items in enumerate(self.columns[1:]):
                for it in items:
                    for net, dy in it.left():
                        right_side[c].setdefault(net, []).append(it.y + dy)
            yield turn

    def _separate(self, items: list[_Item], left_side: dict[str, list[int]], channel: int) -> None:
        """Move items down until they fit on the page and share no wire height with another net in the channel."""
        taken = {y: net for net, ys in left_side.items() for y in ys if (net, channel) in self.count}
        floor = 0
        for it in items:
            it.y = max(it.y, floor + it.top)

            def clash():
                for net, dy in it.left():
                    other = taken.get(it.y + dy)
                    # A net may run straight through, unless its wire would then meet four ways: a junction joins three.
                    if other is not None and (other != net or self.count[net, channel] > 3):
                        return True
                return False

            while clash():
                it.y += 2
            floor = it.y + it.bottom

    def route(self):
        """Vertical tracks and column positions. Returns ({item id: x}, {(net, channel): x}, wire segments per net)."""
        ends: dict[tuple[str, int], list[int]] = {}
        for c, items in enumerate(self.columns):
            for it in items:
                for net, dy in it.left():
                    ends.setdefault((net, c - 1), []).append(it.y + dy)
                for net, dy in it.right():
                    if (net, c) in self.count:
                        ends.setdefault((net, c), []).append(it.y + dy)
        track, at, x = {}, {}, 2
        for c, items in enumerate(self.columns):
            for it in items:
                at[id(it)] = x
            edge = x + max((it.node.width for it in items if it.node), default=0)
            lanes: list[int] = []
            for (net, _), ys in sorted(((k, v) for k, v in ends.items() if k[1] == c), key=lambda q: (min(q[1]), max(q[1]), q[0][0])):
                if min(ys) == max(ys):
                    track[net, c] = edge + 2
                    continue
                lane = next((i for i, y in enumerate(lanes) if y + 4 <= min(ys)), len(lanes))
                lanes[lane:lane + 1] = [max(ys)]
                track[net, c] = edge + 2 + self.pitch * lane
            # pins left of the part; an adder's carry is an output on that side
            reach = [max(-p.dx, 0) for it in self.columns[min(c + 1, self.last)] if it.node for p in it.node.ins + it.node.outs]
            x = edge + 2 + self.pitch * max(len(lanes) - 1, 0) + 2 + max(reach, default=2)
        wires: dict[str, list] = {net: [] for net in self.nets}
        for (net, c), ys in ends.items():
            wires[net] += [((track[net, c], a), (track[net, c], b)) for a, b in itertools.pairwise(sorted(set(ys)))]
        for c, items in enumerate(self.columns):
            for it in items:
                if it.node is None:
                    wires[it.net].append(((track[it.net, c - 1], it.y), (track[it.net, c], it.y)))
                    continue
                for pins, ch in ((it.node.ins, c - 1), (it.node.outs, c)):
                    for p in pins:
                        if (p.net, ch) not in track:
                            continue
                        px, row = at[id(it)] + p.dx, it.y + p.row
                        wires[p.net].append(((track[p.net, ch], row), (px, row)))
                        if p.row != p.dy:
                            wires[p.net].append(((px, row), (px, it.y + p.dy)))
        return at, wires

    def result(self):
        at, wires = self.route()
        placed = [(it.node, at[id(it)], it.y) for items in self.columns for it in items if it.node]
        points = [p for segs in wires.values() for s in segs for p in s]
        w = max([x + 16 for _, x, _ in placed] + [x for x, _ in points]) + 8
        h = max([y + 16 for _, _, y in placed] + [y for _, y in points]) + 8
        length = sum(abs(a[0] - b[0]) + abs(a[1] - b[1]) for segs in wires.values() for a, b in segs)
        return placed, wires, w, h, length


def _join(a: dict, pa: int, b: dict, pb: int) -> None:
    def flag(p, pin):
        return 4 if pin in p.get("inputs", ()) else 0  # DEEDS marks input pins; without it, it takes a pin for an output
    a["links"][pa], b["links"][pb] = (pb, flag(b, pb), b), (pa, flag(a, pa), a)


def _straighten(segments: list, pins: set) -> list:
    """Merge wires that continue each other in a straight line."""
    at: dict = {}
    for a, b in segments:
        at.setdefault(a, set()).add(b)
        at.setdefault(b, set()).add(a)
    for p in list(at):
        if p not in pins and len(at[p]) == 2:
            a, b = at[p]
            if a[0] == b[0] == p[0] or a[1] == b[1] == p[1]:
                at[a].remove(p), at[b].remove(p), at.pop(p)
                at[a].add(b), at[b].add(a)
    return sorted({(min(a, b), max(a, b)) for a in at for b in at[a]})


def arrange(sources: list[Node], nodes: list[Node], sinks: list[Node]) -> tuple[list[dict], dict[str, int]]:
    """Place and connect everything. Returns the parts for writing, and the part id of each node by name.

    Sources and sinks keep their order from top to bottom, because the reader lists inputs and outputs by height.
    """
    level = _levels(sources, nodes)
    depth, best = max(level.values(), default=0), None
    for pitch, bands in itertools.product((4, 2), range(1, min(max(depth, 1), 6) + 1)):
        plan = _Plan(sources, nodes, sinks, level, bands, pitch)
        for _ in plan.place():
            placed, wires, w, h, length = plan.result()
            over = max(w / PAGE_W, h / PAGE_H, 1)
            if best is None or (over, length) < best[0]:
                best = (over, length), placed, wires
        if best[0][0] == 1:  # fits the page: prefer the fewest bands and the widest spacing that do
            break
    _, placed, wires = best

    parts: list[dict] = []

    def add(code, xy, orient, label="", **kw):
        parts.append({"code": code, "xy": xy, "orient": orient, "label": label, "links": {}, **kw})
        return parts[-1]

    made, ends = {}, {net: {} for net in wires}
    for node, x, y in placed:
        made[node.name] = part = add(node.code, (x, y), 0, node.label, inputs={p.number for p in node.ins}, **node.extra)
        for p in node.ins + node.outs:
            if p.net in ends:
                ends[p.net].setdefault((x + p.dx, y + p.dy), []).append((part, p.number))
    for net, segments in wires.items():
        meet = ends[net]
        for a, b in _straighten(segments, set(meet)):
            w = add(WIRE, (*a, *b), 4 if a[1] == b[1] else 5)
            meet.setdefault(a, []).append((w, 1))
            meet.setdefault(b, []).append((w, 2))
        for xy, e in meet.items():
            if len(e) == 2:
                _join(*e[0], *e[1])
            elif len(e) == 3:
                j = add(JUNCTION, xy, 3)
                for k, (part, pin) in enumerate(e, 1):
                    _join(j, k, part, pin)
            else:
                raise ValueError(f"Internal routing error on net {net} at {xy} ({len(e)} ends)")
    for k, part in enumerate(parts, 1):
        part["id"] = 16 * k
    return parts, {name: part["id"] for name, part in made.items()}
