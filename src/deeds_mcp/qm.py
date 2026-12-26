"""Exact two-level minimisation (Quine-McCluskey) and gate lists for the result. No file access.

An implicant is a pair (value, mask): mask has a 1 for each variable that was eliminated, value holds the others.
Variables are numbered MSB first, so with variables A B C the minterm 0b110 means A=1, B=1, C=0. A term is a list of
(variable, complemented) literals.
"""
from __future__ import annotations

from dataclasses import dataclass

TERM_COST = 1000   # fewest terms first, then fewest literals
NODE_LIMIT = 3000  # search effort before settling for a cover that is not proven minimal


@dataclass
class Cover:
    primes: list[tuple[int, int]]     # every prime implicant
    essential: set[tuple[int, int]]   # the only prime covering some required minterm
    chosen: list[tuple[int, int]]     # the selected cover
    proven_minimal: bool


def covers(imp: tuple[int, int], m: int) -> bool:
    return m & ~imp[1] == imp[0]


def prime_implicants(care: set[int], n: int) -> list[tuple[int, int]]:
    """All prime implicants of the function that is 1 on `care` (minterms and don't-cares)."""
    primes, level = set(), {(m, 0) for m in care}
    while level:
        merged, used = set(), set()
        for v, mask in level:
            for k in range(n):
                bit = 1 << k
                if not (mask | v) & bit and (v | bit, mask) in level:
                    merged.add((v, mask | bit))
                    used |= {(v, mask), (v | bit, mask)}
        primes |= level - used
        level = merged
    return sorted(primes, key=lambda p: (-p[1].bit_count(), p[0], p[1]))


def _reduce(rows: list[int], cols: list[tuple[int, int, int]]):
    """Apply essential columns and row/column dominance. cols: (row bitmask, cost, id). Returns (picked, rows, cols)."""
    picked = []
    while True:
        live = sum(1 << r for r in rows)
        cols = sorted(((m & live, c, i) for m, c, i in cols if m & live), key=lambda q: (-q[0].bit_count(), q[1], q[2]))
        kept: list[tuple[int, int, int]] = []
        for q in cols:
            if not any(q[0] | k[0] == k[0] and k[1] <= q[1] for k in kept):
                kept.append(q)
        cols = kept
        by_row = {r: sum(1 << k for k, q in enumerate(cols) if q[0] >> r & 1) for r in rows}
        single = next((s for s in by_row.values() if s.bit_count() == 1), None)
        if single is not None:
            q = cols[single.bit_length() - 1]
            picked.append(q)
            rows = [r for r in rows if not q[0] >> r & 1]
            continue
        keep: list[int] = []
        for r in sorted(rows, key=lambda r: (by_row[r].bit_count(), r)):  # a row covered whenever a kept row is
            if not any(by_row[r] & by_row[k] == by_row[k] for k in keep):
                keep.append(r)
        if len(keep) == len(rows):
            return picked, rows, cols
        rows = keep


def _select(on: list[int], primes: list[tuple[int, int]], n: int) -> tuple[list[tuple[int, int]], bool]:
    """Cheapest set of primes covering `on`, by branch and bound."""
    cols = [(sum(1 << r for r, m in enumerate(on) if covers(p, m)), TERM_COST + n - p[1].bit_count(), i)
            for i, p in enumerate(primes)]
    best: tuple[float, list[int]] = (float("inf"), [])
    nodes = 0

    def search(rows, cols, cost, ids):
        nonlocal best, nodes
        nodes += 1
        picked, rows, cols = _reduce(rows, cols)
        cost += sum(q[1] for q in picked)
        ids = ids + [q[2] for q in picked]
        if not rows:
            if cost < best[0]:
                best = (cost, ids)
            return
        bound, taken = cost, 0
        by_row = {r: [q for q in cols if q[0] >> r & 1] for r in rows}
        for r in sorted(rows, key=lambda r: (len(by_row[r]), r)):  # rows that share no column each need their own
            mask = sum(1 << q[2] for q in by_row[r])
            if not mask & taken:
                taken |= mask
                bound += min(q[1] for q in by_row[r])
        if bound >= best[0]:
            return
        pivot = min(rows, key=lambda r: (len(by_row[r]), r))
        for q in by_row[pivot]:
            if nodes >= NODE_LIMIT and best[1]:
                return
            search([r for r in rows if not q[0] >> r & 1], [c for c in cols if c != q], cost + q[1], ids + [q[2]])
            cols = [c for c in cols if c != q]  # later branches need not reconsider q
            if any(not any(c[0] >> r & 1 for c in cols) for r in rows):
                return

    if on:
        search(list(range(len(on))), cols, 0, [])
    return [primes[i] for i in sorted(best[1])], nodes < NODE_LIMIT


def minimise(on: set[int], dont_care: set[int], n: int) -> Cover:
    """Minimal sum of products for `on`; `dont_care` minterms may be covered or not."""
    primes = prime_implicants(on | dont_care, n)
    essential = set()
    for m in on:
        hits = [p for p in primes if covers(p, m)]
        if len(hits) == 1:
            essential.add(hits[0])
    chosen, proven = _select(sorted(on), primes, n)
    return Cover(primes, essential, chosen, proven)


def term(imp: tuple[int, int], names: list[str], pos: bool = False) -> list[tuple[str, bool]]:
    """Literals of a product term or, with pos=True, of the sum term that is 0 exactly on the implicant."""
    n = len(names)
    return [(v, bool(imp[0] >> (n - 1 - k) & 1) == pos) for k, v in enumerate(names) if not imp[1] >> (n - 1 - k) & 1]


def term_text(lits: list[tuple[str, bool]], pos: bool = False) -> str:
    words = [v + "'" * neg for v, neg in lits]
    if pos:
        return "(" + " + ".join(words) + ")" if len(words) != 1 else words[0]
    return ("" if all(len(v) == 1 for v, _ in lits) else "·").join(words)


def expression(terms: list[list[tuple[str, bool]]], pos: bool = False) -> str:
    if not terms:
        return "1" if pos else "0"
    if not terms[0]:
        return "0" if pos else "1"
    texts = [term_text(t, pos) for t in terms]
    if not pos:
        return " + ".join(texts)
    return texts[0].strip("()") if len(texts) == 1 else "".join(t if t[0] == "(" else f"({t})" for t in texts)


def gate_list(terms: list[list[tuple[str, bool]]], pos: bool, universal: bool) -> tuple[list[dict], str]:
    """Gates for a non-constant two-level form; returns (gates for create_circuit, name of the output's source).

    SOP gives AND-OR or, with universal=True, NAND only. POS gives OR-AND or NOR only. Gates have at most 4 inputs.
    """
    inner, outer = ("OR", "AND") if pos else ("AND", "OR")
    neg_gate = "NOR" if pos else "NAND"
    taken = {v for t in terms for v, _ in t}
    gates: list[dict] = []
    inverted: dict[str, str] = {}

    def gate(kind: str, ins: list[str]) -> str:
        k = len(gates) + 1
        while f"n{k}" in taken:
            k += 1
        taken.add(f"n{k}")
        gates.append({"name": f"n{k}", "type": kind, "inputs": ins})
        return f"n{k}"

    def invert(s: str) -> str:
        if s not in inverted:
            inverted[s] = gate(neg_gate, [s, s]) if universal else gate("NOT", [s])
        return inverted[s]

    def literal(v: str, neg: bool) -> str:
        return invert(v) if neg else v

    def narrow(kind: str, ins: list[str]) -> list[str]:
        """Combine inputs in groups until at most 4 are left."""
        while len(ins) > 4:
            group, ins = ins[:4], ins[4:]
            ins.append(invert(gate(neg_gate, group)) if universal else gate(kind, group))
        return ins

    if not universal:
        nets = []
        for t in terms:
            ins = narrow(inner, [literal(*q) for q in t])
            nets.append(ins[0] if len(ins) == 1 else gate(inner, ins))
        nets = narrow(outer, nets)
        return gates, nets[0] if len(nets) == 1 else gate(outer, nets)

    def negated(t) -> str:
        """The complement of one term, which is what the second level needs."""
        if len(t) == 1:
            return literal(t[0][0], not t[0][1])
        return gate(neg_gate, narrow(inner, [literal(*q) for q in t]))

    if len(terms) == 1:
        t = terms[0]
        return gates, literal(*t[0]) if len(t) == 1 else invert(negated(t))
    # Second level: NAND(p', q') = p + q, and NOR(p', q') = p q.
    return gates, gate(neg_gate, narrow(inner, [negated(t) for t in terms]))
