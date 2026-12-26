"""Tool that minimises a logic function, draws its Karnaugh map and can build the resulting circuit."""
from __future__ import annotations

from . import qm
from .app import WRITES_NEW_FILE, mcp
from .common import new_png, table_for
from .pbs import Circuit
from .writer import create_circuit, new_file

MAX_VARS = 8
STYLES = {"AND_OR": (False, False), "NAND": (False, True), "OR_AND": (True, False), "NOR": (True, True)}  # (POS, one gate type)
COLOURS = [(214, 39, 40), (31, 119, 180), (44, 160, 44), (148, 103, 189), (255, 127, 14), (23, 150, 170), (227, 119, 194), (120, 80, 60)]


def _font(size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("DejaVuSans.ttf", size)
    except OSError:
        try:
            return ImageFont.load_default(size)
        except TypeError:  # Pillow 10.0
            return ImageFont.load_default()


def _runs(hit: list[int], size: int) -> list[tuple[int, int, bool, bool]]:
    """Neighbouring positions as (first, last, open at start, open at end); a group that wraps gives two open runs."""
    if len(hit) == size:
        return [(0, size - 1, False, False)]
    if size == 4 and hit == [0, 3]:
        return [(0, 0, True, False), (3, 3, False, True)]
    return [(hit[0], hit[-1], False, False)]


def draw_kmap(path, names: list[str], cells: list, groups: list[tuple[tuple[int, int], str]], title: str) -> None:
    """cells: value (0, 1 or None = don't-care) per minterm. groups: (implicant, label) drawn as coloured loops."""
    from PIL import Image, ImageDraw
    n, cell, left, top = len(names), 96, 130, 120
    row_bits = n // 2
    col_bits = n - row_bits
    gray = {1: [0, 1], 2: [0, 1, 3, 2]}
    rows, cols = gray[row_bits], gray[col_bits]
    width = max(left + cell * len(cols) + 40, 520)
    img = Image.new("RGB", (width, top + cell * len(rows) + 30 + 26 * len(groups) + 20), "white")
    d = ImageDraw.Draw(img)
    big, mid, small = _font(30), _font(18), _font(13)
    d.text((20, 16), title, fill="black", font=mid)
    d.line([(left - 60, top - 60), (left, top)], fill="black", width=2)
    d.text((left - 4, top - 56), " ".join(names[row_bits:]), fill="black", font=mid)
    d.text((left - 66, top - 26), " ".join(names[:row_bits]), fill="black", font=mid, anchor="ra")
    for c, v in enumerate(cols):
        d.text((left + cell * c + cell / 2, top - 8), f"{v:0{col_bits}b}", fill="black", font=mid, anchor="mb")
    for r, v in enumerate(rows):
        d.text((left - 12, top + cell * r + cell / 2), f"{v:0{row_bits}b}", fill="black", font=mid, anchor="rm")
        for c, w in enumerate(cols):
            m = v << col_bits | w
            x, y = left + cell * c, top + cell * r
            d.rectangle([x, y, x + cell, y + cell], outline=(120, 120, 120))
            d.text((x + cell / 2, y + cell / 2), "X" if cells[m] is None else str(cells[m]), fill="black", font=big, anchor="mm")
            d.text((x + cell - 26, y + cell - 24), str(m), fill=(150, 150, 150), font=small, anchor="rb")
    for k, (imp, label) in enumerate(groups):
        colour, inset = COLOURS[k % len(COLOURS)], 5 + 4 * (k % 5)
        hit_r = [r for r, v in enumerate(rows) if any(qm.covers(imp, v << col_bits | w) for w in cols)]
        hit_c = [c for c, w in enumerate(cols) if any(qm.covers(imp, v << col_bits | w) for v in rows)]
        for r0, r1, open_top, open_bottom in _runs(hit_r, len(rows)):
            for c0, c1, open_left, open_right in _runs(hit_c, len(cols)):
                x0, x1 = left + cell * c0 + (0 if open_left else inset), left + cell * (c1 + 1) - (0 if open_right else inset)
                y0, y1 = top + cell * r0 + (0 if open_top else inset), top + cell * (r1 + 1) - (0 if open_bottom else inset)
                for skip, line in ((open_top, (x0, y0, x1, y0)), (open_bottom, (x0, y1, x1, y1)),
                                   (open_left, (x0, y0, x0, y1)), (open_right, (x1, y0, x1, y1))):
                    if not skip:
                        d.line(line, fill=colour, width=3)
        y = top + cell * len(rows) + 30 + 26 * k
        d.rectangle([left - 60, y + 3, left - 42, y + 17], outline=colour, width=3)
        d.text((left - 30, y), label.replace("·", " "), fill="black", font=mid)
    img.save(path, "PNG")


def _numbers(what: str, values: list[int], n: int) -> set[int]:
    bad = [v for v in values if not 0 <= v < 1 << n]
    if bad:
        raise ValueError(f"{what} {bad} out of range: {n} variable(s) allow 0 to {(1 << n) - 1}")
    return set(values)


def _form(on: set[int], dont_care: set[int], names: list[str], pos: bool) -> tuple[dict, list, qm.Cover]:
    cover = qm.minimise(on, dont_care, len(names))
    terms = [qm.term(p, names, pos) for p in cover.chosen]
    shown = cover.primes[:64]
    out = {"expression": qm.expression(terms, pos), "terms": len(terms), "literals": sum(map(len, terms)),
           "proven_minimal": cover.proven_minimal, "prime_implicant_count": len(cover.primes),
           "prime_implicants": [{"term": qm.expression([qm.term(p, names, pos)], pos),
                                 "covers": [m for m in range(1 << len(names)) if qm.covers(p, m)],
                                 "essential": p in cover.essential, "used": p in cover.chosen} for p in shown]}
    if len(shown) < len(cover.primes):
        out["note"] = f"Only the largest {len(shown)} prime implicants are listed."
    return out, terms, cover


@mcp.tool(title="Minimize logic function", annotations=WRITES_NEW_FILE)
def minimize(variables: list[str] = [], minterms: list[int] | None = None, maxterms: list[int] | None = None,
             truth_table: str = "", dont_cares: list[int] = [], path: str = "", output: str = "",
             style: str = "AND_OR", out_png: str = "", out_pbs: str = "") -> dict:
    """Minimise a logic function (K-map / Quine-McCluskey) to its smallest SOP and POS, up to 8 variables.

    Describe the function in exactly one way: minterms, maxterms, truth_table (a string of 0, 1 and X, one per row
    starting at row 0), or path and output (an existing .pbs circuit). variables are listed most significant first,
    e.g. ["A", "B", "C"], so ABC=110 is row 6; with path they come from the circuit. dont_cares may be added to any.

    The result has the fewest terms, then the fewest literals. Another answer of the same size may also exist. In POS,
    each prime implicant is a sum term and "covers" lists the rows where it is 0.
    out_png: draw the Karnaugh map (2 to 4 variables) with the chosen groups; groups the 1s, or the 0s for the POS styles.
    out_pbs: also create the circuit. style: AND_OR or NAND (from the SOP), OR_AND or NOR (from the POS); NAND and NOR
    use only that gate. The circuit's output is named `output`, or F. Files are never overwritten.
    """
    style = style.upper()
    if style not in STYLES:
        raise ValueError(f"style must be one of {', '.join(STYLES)}")
    if sum([minterms is not None, maxterms is not None, bool(truth_table), bool(path)]) != 1:
        raise ValueError("Give exactly one of minterms, maxterms, truth_table or path")
    png, pbs = new_png(out_png) if out_png else None, new_file(out_pbs) if out_pbs else None

    if path:
        if variables:
            raise ValueError("With path, the variables come from the circuit; leave variables empty")
        c = Circuit(path)
        if not output and len(c.outputs) != 1:
            raise ValueError(f"Choose an output: {', '.join(o.name for o in c.outputs)}")
        out = c.pick(output, c.outputs) if output else c.outputs[0]
        ins, rows = table_for(c, out)
        names, output = [i.name for i in ins], output or out.name
        if None in rows:
            raise ValueError(f"{out.name} is undefined for some inputs; see check_circuit")
    else:
        names = list(variables)
    n = len(names)
    if not 1 <= n <= MAX_VARS:
        raise ValueError(f"The function has {n} variables; 1 to {MAX_VARS} are supported")
    if len(set(names)) != n or not all(names):
        raise ValueError("Variable names must be different and not empty")
    if png and not 2 <= n <= 4:
        raise ValueError("A Karnaugh map can be drawn for 2 to 4 variables")

    every = set(range(1 << n))
    dc = _numbers("dont_cares", dont_cares, n)
    if path:
        on = {m for m, v in enumerate(rows) if v}
    elif truth_table:
        text = "".join(truth_table.split()).upper()
        if len(text) != 1 << n or set(text) - set("01X"):
            raise ValueError(f"truth_table needs {1 << n} characters (0, 1 or X) for {n} variable(s)")
        on = {m for m, v in enumerate(text) if v == "1"}
        dc |= {m for m, v in enumerate(text) if v == "X"}
    elif minterms is not None:
        on = _numbers("minterms", minterms, n)
        if on & dc:
            raise ValueError(f"Rows {sorted(on & dc)} are both minterms and don't-cares")
    else:
        off = _numbers("maxterms", maxterms, n)
        if off & dc:
            raise ValueError(f"Rows {sorted(off & dc)} are both maxterms and don't-cares")
        on = every - off - dc
    on -= dc
    off = every - on - dc

    forms = {False: _form(on, dc, names, False), True: _form(off, dc, names, True)}
    result = {"variables_msb_first": names, "minterms": sorted(on), "dont_cares": sorted(dc),
              "sop": forms[False][0], "pos": forms[True][0]}
    pos, universal = STYLES[style]
    info, terms, cover = forms[pos]
    constant = not terms or not terms[0]
    if pbs and constant:
        raise ValueError(f"The function is always {info['expression']}, so there is no circuit to create")
    label = output or "F"
    if pbs:
        used = [v for v in names if any(v == w for t in terms for w, _ in t)]
        gates, src = qm.gate_list(terms, pos, universal)
        result["circuit"] = {**create_circuit(str(pbs), used, gates, {label: src}), "style": style}
        if len(used) < n:
            result["circuit"]["inputs_not_needed"] = [v for v in names if v not in used]
    if png:
        groups = [] if constant and not cover.chosen else [(p, qm.expression([t], pos)) for p, t in zip(cover.chosen, terms)]
        draw_kmap(png, names, [None if m in dc else int(m in on) for m in sorted(every)], groups, f"{label} = {info['expression']}".replace("·", " "))
        result["kmap"] = str(png)
    return result
