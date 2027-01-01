"""Schematic drawing (SVG/PNG) of .pbs circuits."""
from __future__ import annotations

from pathlib import Path
import math

from .app import WRITES_NEW_FILE, mcp
from .library import LIB, side
from .pbs import DIPS, Circuit, GATE_KINDS, Part


# ---------------------------------------------------------------- schematic drawing

def _bez(p0, c, p1, n=10):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * c[0] + t * t * p1[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * c[1] + t * t * p1[1])
            for t in (i / n for i in range(n + 1))]


def _gate_shapes(part: Part) -> list:
    """Drawing primitives for a gate at (x, y): input pins at x-2, output pin at x+14 (x+10 for NOT)."""
    x, y = part.x, part.y
    cy = y - 4
    kind, fan = part.kind, part.fan_in
    h = {1: 4, 2: 5, 3: 6, 4: 6, 6: 8, 8: 10}.get(fan, 6)
    out: list = []
    base = kind.replace("N", "", 1) if kind in ("NAND", "NOR") else kind
    if fan == 1:
        out += [("poly", [(x, cy - h), (x, cy + h), (x + 8, cy)], True)] + [("circle", x + 9, cy, 1.0)] * (kind == "NOT")
        out.append(("line", x + 10, cy, x + 10, cy))
        ends = x + (10 if kind == "NOT" else 8)
    else:
        bubble = kind in ("NAND", "NOR", "XNOR")
        w = 12
        if base in ("AND", "NAND"):
            top = [(x, cy - h), (x + 6, cy - h)]
            arc = [(x + 6 + 6 * math.sin(a), cy - h * math.cos(a)) for a in (math.pi * i / 12 for i in range(13))]
            pts = top + arc + [(x + 6, cy + h), (x, cy + h)]
            out.append(("poly", pts, True))
        else:  # OR family
            up = _bez((x, cy - h), (x + 8, cy - h), (x + w, cy))
            lo = _bez((x + w, cy), (x + 8, cy + h), (x, cy + h))
            back = _bez((x, cy + h), (x + 3, cy), (x, cy - h))
            out.append(("poly", up + lo[1:] + back[1:], True))
            if base in ("XOR", "XNOR"):
                out.append(("poly", _bez((x - 2, cy + h), (x + 1, cy), (x - 2, cy - h)), False))
        if bubble:
            out.append(("circle", x + w + 1, cy, 1.0))
        ends = x + w + (2 if bubble else 0)
        for dy in {1: [-4], 2: [-6, -2], 3: [-6, -4, -2], 4: [-8, -6, -2, 0], 5: [-8, -6, -4, -2, 0], 6: [-10, -8, -6, -2, 0, 2],
                   8: [-12, -10, -8, -6, -2, 0, 2, 4]}.get(fan, []):
            out.append(("line", x - 2, y + dy, x, y + dy))
    if fan == 1:
        out.append(("line", x - 2, y - 4, x, y - 4))
    out.append(("line", ends, cy, x + (10 if fan == 1 else 14), cy))
    return out


def _part_shapes(part: Part) -> list:
    x, y, kind = part.x, part.y, part.kind
    out: list = []
    label = part.label if kind != "TEXT" else ""
    if kind == "WIRE" and part.geom:
        x1, y1, x2, y2 = part.geom
        return [("line", x1, y1, x2, y2)]
    if kind == "JUNCTION" and part.geom:
        return [("dot", part.geom[0], part.geom[1], 0.9)]
    if kind in GATE_KINDS and part.fan_in:
        out = _gate_shapes(part)
        return out
    if kind == "INPUT" and getattr(part, "orient", 0) == 3:  # turned to face down, as this server's layout places switches
        out += [("rect", x, y, 8, 12), ("rect", x + 1.5, y + 1.5, 5, 3), ("line", x + 4, y + 12, x + 4, y + 14)]
        out.append(("text", x, y - 1.5, label, "start", 2.8))
    elif kind == "INPUT":
        out += [("rect", x, y - 8, 12, 8), ("rect", x + 2, y - 7, 3, 6), ("line", x + 12, y - 4, x + 14, y - 4)]
        out.append(("text", x, y - 9.5, label, "start", 2.8))
    elif kind == "BUTTON":
        out += [("rect", x, y - 8, 12, 8), ("circle", x + 4, y - 4, 2.2), ("line", x + 12, y - 4, x + 14, y - 4)]
        out.append(("text", x, y - 9.5, label, "start", 2.8))
    elif kind.startswith("DIP"):
        n = DIPS[part.code]
        out += [("rect", x, y - 2 * n - 2, 10, 2 * n + 2)]
        for k in range(n):
            py = y - 2 * (n - k)
            out += [("rect", x + 1, py - 0.7, 5, 1.4), ("line", x + 10, py, x + 12, py), ("text", x + 8, py + 0.6, str(k), "middle", 1.6)]
        out.append(("text", x, y - 2 * n - 3.5, label, "start", 2.8))
    elif kind == "CLOCK":
        out += [("rect", x, y - 8, 12, 8), ("poly", [(x + 2, y - 2), (x + 2, y - 6), (x + 6, y - 6), (x + 6, y - 2), (x + 10, y - 2), (x + 10, y - 6)], False),
                ("line", x + 12, y - 4, x + 14, y - 4)]
        out.append(("text", x, y - 9.5, label, "start", 2.8))
    elif kind == "OUTPUT":
        out += [("rect", x - 4, y - 8, 8, 8), ("line", x - 6, y - 4, x - 4, y - 4)]
        out.append(("text", x - 4, y - 9.5, label, "start", 2.8))
    elif part.ff:
        typ, edge = part.ff
        ins = ["D", ""] if typ == "D" else ["J", "K"]
        out += [("rect", x, y - 12, 12, 12)]
        pins = {"CLK": (x - 2, y - 6), "A": (x - 2, y - 10), "B": (x - 2, y - 2), "Q": (x + 14, y - 10), "QN": (x + 14, y - 2)}
        for nm, (px, py) in pins.items():
            if nm == "B" and typ == "D":
                continue
            if px < x:
                out.append(("line", px, py, x, py))
            else:
                out.append(("line", x + 12, py, px, py))
        out += [("line", x + 6, y - 14, x + 6, y - 12), ("line", x + 6, y, x + 6, y + 2)]
        out += [("circle", x + 6, y - 13.2, 0.8), ("circle", x + 6, y + 1.2, 0.8)]
        out.append(("poly", [(x, y - 7.5), (x + 2, y - 6), (x, y - 4.5)], False))
        if edge == "NET":
            out.append(("circle", x - 0.9, y - 6, 0.9))
        t = 2.4
        out += [("text", x + 1, y - 9, ins[0], "start", t), ("text", x + 11, y - 9, "Q", "end", t), ("text", x + 11, y - 1.2, "Q̄", "end", t),
                ("text", x + 4.6, y - 10.6, "PR", "end", 1.8), ("text", x + 4.8, y - 1.4, "CL", "end", 1.8)]
        if typ == "JK":
            out.append(("text", x + 1, y - 1.2, "K", "start", t))
        out.append(("text", x + 14, y + 4, f"{typ}-{edge.lower()}", "end", 2.4))
    elif kind == "ANNOTATION":
        out += [("rect", x, y - 3, 14, 3)]
    elif kind.startswith("LIB_"):
        _, lab, w, h, pins = LIB[part.code]
        where = {n: side(pin, w, h) for n, pin in pins.items()}
        low = y - 2 if any(where[n] == "bottom" and pin[2] == 0 for n, pin in pins.items()) else y
        top = y - h + 2
        if kind.startswith("LIB_LEVEL"):
            _, dx, dy, _ = pins[0]
            box = (x, y - 4, 4, 4) if dx > 4 else (x + 2, y - 4, 4, 4)
            return [("rect", *box), ("text", box[0] + 2, y - 1.2, lab[1], "middle", 2.4), ("line", x + 4, y - 2, x + dx, y + dy) if dx > 4 else ("line", x + 4, y - 4, x + dx, y + dy)]
        out += [("rect", x, top, w, low - top), ("text", x + w / 2, (top + low) / 2 + 1, lab, "middle", 2.4)]
        for n, (nm, dx, dy, _d) in pins.items():
            px, py = x + dx, y + dy
            if where[n] == "left":
                out += [("line", px, py, x, py), ("text", x + 1, py + 0.8, nm, "start", 1.8)]
            elif where[n] == "right":
                out += [("line", px, py, x + w, py), ("text", x + w - 1, py + 0.8, nm, "end", 1.8)]
            elif where[n] == "bottom":
                out += [("line", px, py, px, low), ("text", px, low - 1, nm, "middle", 1.8)]
            else:
                out += [("line", px, py, px, top), ("text", px, top + 2.4, nm, "middle", 1.8)]
    else:
        out += [("rect", x, y - 8, 14, 8), ("text", x + 7, y - 3, part.title[:28], "middle", 2.0)]
    return out


@mcp.tool(title="Draw schematic", annotations=WRITES_NEW_FILE)
def render_circuit(path: str, out_svg: str, out_png: str = "", scale: int = 6) -> dict:
    """Draw a .pbs circuit as a schematic: SVG (always) and optionally a PNG. Never overwrites.

    Gates, flip-flops, switches, clocks, outputs, wires and junctions are drawn at their DEEDS positions. Parts this
    server does not know are drawn as labelled boxes. The picture is a faithful layout of the file, not DEEDS's own
    rendering, so symbols are approximate.
    """
    c = Circuit(path)
    shapes: list = []
    for part in c.parts.values():
        shapes += _part_shapes(part)
    xs, ys = [], []
    for sh in shapes:
        if sh[0] == "line":
            xs += [sh[1], sh[3]]; ys += [sh[2], sh[4]]
        elif sh[0] in ("rect",):
            xs += [sh[1], sh[1] + sh[3]]; ys += [sh[2], sh[2] + sh[4]]
        elif sh[0] in ("circle", "dot"):
            xs.append(sh[1]); ys.append(sh[2])
        elif sh[0] == "poly":
            xs += [q[0] for q in sh[1]]; ys += [q[1] for q in sh[1]]
        elif sh[0] == "text":
            w = len(sh[3]) * sh[5] * 0.62
            xs += [sh[1], sh[1] + w if sh[4] == "start" else sh[1]]; ys.append(sh[2])
    if not xs:
        raise ValueError("Nothing to draw")
    x0, y0 = min(xs) - 6, min(ys) - 6
    W, H = max(xs) + 8 - x0, max(ys) + 8 - y0
    sv = Path(out_svg).expanduser()
    if sv.suffix.lower() != ".svg" or sv.exists():
        raise ValueError("out_svg must be a new .svg path")
    png = Path(out_png).expanduser() if out_png else None
    if png and (png.suffix.lower() != ".png" or png.exists()):
        raise ValueError("out_png must be a new .png path")
    f = lambda v: f"{v:.2f}"
    el = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{f(x0)} {f(y0)} {f(W)} {f(H)}" width="{f(W * scale)}" height="{f(H * scale)}" '
          'font-family="DejaVu Sans, Arial, sans-serif"><rect x="%s" y="%s" width="%s" height="%s" fill="white"/>' % (f(x0), f(y0), f(W), f(H)),
          '<g fill="none" stroke="#1a1a1a" stroke-width="0.35" stroke-linejoin="round" stroke-linecap="round">']
    for sh in shapes:
        k = sh[0]
        if k == "line":
            wire = "stroke=\"#1f7a1f\"" if False else ""
            el.append(f'<line x1="{f(sh[1])}" y1="{f(sh[2])}" x2="{f(sh[3])}" y2="{f(sh[4])}"/>')
        elif k == "rect":
            el.append(f'<rect x="{f(sh[1])}" y="{f(sh[2])}" width="{f(sh[3])}" height="{f(sh[4])}" fill="#fffbe6"/>')
        elif k == "circle":
            el.append(f'<circle cx="{f(sh[1])}" cy="{f(sh[2])}" r="{f(sh[3])}" fill="white"/>')
        elif k == "dot":
            el.append(f'<circle cx="{f(sh[1])}" cy="{f(sh[2])}" r="{f(sh[3])}" fill="#1a1a1a" stroke="none"/>')
        elif k == "poly":
            pts = " ".join(f"{f(a)},{f(b)}" for a, b in sh[1])
            el.append(f'<{"polygon" if sh[2] else "polyline"} points="{pts}" fill="{"#fffbe6" if sh[2] else "none"}"/>')
    el.append("</g>")
    for sh in shapes:
        if sh[0] == "text" and sh[3]:
            t = sh[3].replace("&", "&amp;").replace("<", "&lt;")
            el.append(f'<text x="{f(sh[1])}" y="{f(sh[2])}" font-size="{sh[5]}" text-anchor="{sh[4]}" fill="#111">{t}</text>')
    el.append("</svg>")
    sv.write_text("\n".join(el), encoding="utf-8")
    result = {"svg": str(sv), "size_units": [round(W), round(H)], "parts_drawn": len(c.parts),
              "unsupported_drawn_as_boxes": sorted({p.title for p in c.unsupported + c.displays})}
    if png:
        from PIL import Image, ImageDraw, ImageFont
        k = scale * 2
        img = Image.new("RGB", (int(W * k), int(H * k)), "white")
        d = ImageDraw.Draw(img)
        T = lambda px, py: ((px - x0) * k, (py - y0) * k)
        lw = max(2, int(0.35 * k))
        for sh in shapes:
            kind = sh[0]
            if kind == "line":
                d.line([T(sh[1], sh[2]), T(sh[3], sh[4])], fill="#1a1a1a", width=lw)
            elif kind == "rect":
                a, b = T(sh[1], sh[2]), T(sh[1] + sh[3], sh[2] + sh[4])
                d.rectangle([a, b], fill="#fffbe6", outline="#1a1a1a", width=lw)
            elif kind in ("circle", "dot"):
                cx, cy = T(sh[1], sh[2]); rr = sh[3] * k
                d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill="white" if kind == "circle" else "#1a1a1a", outline="#1a1a1a", width=lw if kind == "circle" else 0)
            elif kind == "poly":
                pts = [T(a, b) for a, b in sh[1]]
                if sh[2]:
                    d.polygon(pts, fill="#fffbe6")
                    pts = pts + [pts[0]]
                d.line(pts, fill="#1a1a1a", width=lw, joint="curve")
        for sh in shapes:
            if sh[0] == "text" and sh[3]:
                try:
                    font = ImageFont.truetype("DejaVuSans.ttf", max(8, int(sh[5] * k * 0.9)))
                except OSError:
                    font = ImageFont.load_default()
                anchor = {"start": "ls", "middle": "ms", "end": "rs"}[sh[4]]
                d.text(T(sh[1], sh[2]), sh[3], fill="#111", font=font, anchor=anchor)
        img = img.resize((int(W * scale), int(H * scale)), Image.LANCZOS)
        img.save(png)
        result["png"] = str(png)
    return result
