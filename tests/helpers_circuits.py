"""Circuit definitions used by several tests."""
from __future__ import annotations

import itertools
import re


def adder_subtractor():
    """4-bit ripple-carry adder/subtractor. M=0 adds, M=1 subtracts (B is XORed with M, carry-in is M)."""
    gates, carry = [], "M"
    for i in range(4):
        gates += [
            {"name": f"x{i}", "type": "XOR", "inputs": [f"B{i}", "M"]},
            {"name": f"p{i}", "type": "XOR", "inputs": [f"A{i}", f"x{i}"]},
            {"name": f"s{i}", "type": "XOR", "inputs": [f"p{i}", carry]},
            {"name": f"g{i}", "type": "AND", "inputs": [f"A{i}", f"x{i}"]},
            {"name": f"t{i}", "type": "AND", "inputs": [f"p{i}", carry]},
            {"name": f"c{i + 1}", "type": "OR", "inputs": [f"g{i}", f"t{i}"]},
        ]
        carry = f"c{i + 1}"
    gates.append({"name": "ovf", "type": "XOR", "inputs": ["c3", "c4"]})
    outputs = {f"S{i}": f"s{i}" for i in range(4)} | {"Cout": "c4", "OVF": "ovf"}
    return ["M", *[f"A{i}" for i in range(4)], *[f"B{i}" for i in range(4)]], gates, outputs


# BCD digit -> segments lit (a..g), common-cathode, 1 = lit.
BCD_SEGMENTS = {
    0: "1111110", 1: "0110000", 2: "1101101", 3: "1111001", 4: "0110011",
    5: "1011011", 6: "1011111", 7: "1110000", 8: "1111111", 9: "1111011",
}


def bcd_to_7seg():
    """Gate-level BCD to 7-segment decoder; codes 10-15 are don't-cares. Inputs A (LSB) .. D (MSB)."""
    sop = {  # minimised sum-of-products per segment; a term is a string of literals, ' marks a complement
        "a": ["C'A'", "B", "CA", "D"], "b": ["C'", "B'A'", "BA"], "c": ["B'", "A", "C"],
        "d": ["C'A'", "C'B", "BA'", "CB'A", "D"], "e": ["C'A'", "BA'"],
        "f": ["B'A'", "CB'", "CA'", "D"], "g": ["C'B", "BA'", "CB'", "D"],
    }
    gates, made = [], {}

    def lit(ch, neg):
        if not neg:
            return ch
        if ch not in made:
            made[ch] = f"n{ch}"
            gates.append({"name": made[ch], "type": "NOT", "inputs": [ch]})
        return made[ch]

    terms, outputs = {}, {}
    for seg, products in sop.items():
        names = []
        for t in products:
            lits = [lit(m.group(1), bool(m.group(2))) for m in re.finditer(r"([A-D])(')?", t)]
            if len(lits) == 1:
                names.append(lits[0])
            else:
                key = tuple(lits)
                if key not in terms:
                    terms[key] = f"p{len(terms)}"
                    gates.append({"name": terms[key], "type": "AND", "inputs": list(key)})
                names.append(terms[key])
        pool, k = names, 0
        while len(pool) > 1:  # OR gates take at most 4 inputs
            group, pool = pool[:4], pool[4:]
            gates.append({"name": f"o_{seg}{k}", "type": "OR", "inputs": group})
            pool.append(f"o_{seg}{k}")
            k += 1
        outputs[f"seg_{seg}"] = pool[0]
    return list("ABCD"), gates, outputs


def all_inputs(names):
    for combo in itertools.product((0, 1), repeat=len(names)):
        yield dict(zip(names, combo))
