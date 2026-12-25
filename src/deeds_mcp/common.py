"""Shared helpers: waveform drawing, output-path checks, truth-table cones."""
from __future__ import annotations

from pathlib import Path
import itertools

from .pbs import Circuit, MAX_INPUTS, Part


def hatch_rows(rows, bounds, path, marks=(), title="", ticks=()):
    """Draw DEEDS-style waveforms. rows: [(name, [level per interval])], level 0/1/None (None = hatched, undefined)."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    left, right, rh, top = 190, 30, 64, 34
    width, height = 1100, top + rh * len(rows) + (46 if ticks else 16)
    t0, t1 = bounds[0], bounds[-1]
    X = lambda t: left + (t - t0) / (t1 - t0) * (width - left - right)
    img = Image.new("RGB", (width, height), "white")
    d = ImageDraw.Draw(img)
    if title:
        d.text((left, 8), title, fill="black", font=font)
    red = (204, 68, 68)

    def dotted(x0, y0, x1, y1, fill):
        n = int(max(abs(x1 - x0), abs(y1 - y0)) // 6)
        for k in range(n + 1):
            a = k / max(n, 1)
            d.point((x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), fill=fill)

    for k, m in enumerate(marks, 1):
        x = X(m)
        for y in range(top, top + rh * len(rows), 5):
            d.line([(x, y), (x, y + 1)], fill=red)
        d.text((x + 3, top - 16), str(k), fill="black", font=font)
    for r_i, (name, levels) in enumerate(rows):
        runs, cuts = [], [bounds[0]]
        for k, v in enumerate(levels):  # merge neighbouring undefined intervals into one hatched box
            if runs and v is None and runs[-1] is None:
                cuts[-1] = bounds[k + 1]
            else:
                runs.append(v)
                cuts.append(bounds[k + 1])
        levels, row_bounds = runs, [bounds[0]] + cuts[1:]
        y_top = top + r_i * rh + 12
        y_hi, y_lo = y_top, y_top + 34
        d.text((left - 10, (y_hi + y_lo) / 2), name, fill="black", font=font, anchor="rm")
        for x in range(int(left), int(width - right), 6):
            d.point((x, y_lo), fill=red)
        prev = "start"
        for k, v in enumerate(levels):
            xa, xb = X(row_bounds[k]), X(row_bounds[k + 1])
            if v is None:
                d.rectangle([xa, y_hi, xb, y_lo], outline="black", width=2)
                h = y_lo - y_hi
                s0 = xa - h
                while s0 < xb:
                    ax, bx = max(s0, xa), min(s0 + h, xb)
                    if bx > ax:
                        d.line([(ax, y_lo - (ax - s0)), (bx, y_lo - (bx - s0))], fill="black", width=1)
                    s0 += 7
            else:
                y = y_hi if v == 1 else y_lo
                d.line([(xa, y), (xb, y)], fill="black", width=3)
                if prev not in ("start", None) and prev != v:
                    d.line([(xa, y_hi), (xa, y_lo)], fill="black", width=3)
            prev = v
    for t, label in ticks:
        x = X(t)
        d.line([(x, height - 36), (x, height - 31)], fill="black")
        d.text((x, height - 24), label, fill="black", font=font, anchor="ma")
    img.save(path, "PNG")


def new_png(path: str) -> Path:
    p = Path(path).expanduser()
    if p.suffix.lower() != ".png":
        raise ValueError("out_png must end in .png")
    if p.exists():
        raise ValueError(f"{p} already exists; choose a new name")
    if not p.parent.is_dir():
        raise ValueError(f"Folder does not exist: {p.parent}")
    return p


def table_for(c: Circuit, o: Part) -> tuple[list[Part], list]:
    ins, _, feedback, unknown = c.cone(o)
    if unknown:
        raise ValueError(f"{o.name} depends on a flip-flop or an unsupported component; see check_circuit, or use simulate for flip-flops.")
    if feedback:
        raise ValueError(f"{o.name} depends on feedback (it stores state), so it has no truth table. Use simulate.")
    if len(ins) > MAX_INPUTS:
        raise ValueError(f"{o.name} depends on {len(ins)} inputs; the limit is {MAX_INPUTS}.")
    net = c.out_net(o)
    rows = [c.settle({i.id: b for i, b in zip(ins, bits)}).get(net) for bits in itertools.product((0, 1), repeat=len(ins))]
    return ins, rows
