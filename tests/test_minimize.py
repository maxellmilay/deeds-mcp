"""minimize: correct on every row, as small as a brute-force search finds, and the circuits match the function."""
import random

import pytest

from deeds_mcp import analysis, qm
from deeds_mcp.minimize import minimize
from deeds_mcp.pbs import Circuit


def smallest_costs(n):
    """Cheapest cost of covering exactly each set of rows, by trying every product term (independent of qm)."""
    size = 1 << n
    products = [(sum(1 << m for m in range(size) if m & ~mask == v), qm.TERM_COST + n - mask.bit_count())
                for mask in range(size) for v in range(size) if not v & mask]
    best = [0] + [10**9] * ((1 << size) - 1)
    for done in range(1 << size):
        for rows, cost in products:
            best[done | rows] = min(best[done | rows], best[done] + cost)
    return best


def test_every_three_variable_function_is_correct_and_minimal():
    best = smallest_costs(3)
    for code in range(3**8):  # each row is 0, 1 or don't-care
        on, dc = set(), set()
        for m in range(8):
            code, digit = divmod(code, 3)
            (set(), on, dc)[digit].add(m)
        cover = qm.minimise(on, dc, 3)
        for m in set(range(8)) - dc:
            assert any(qm.covers(p, m) for p in cover.chosen) == (m in on)
        required, spare = sum(1 << m for m in on), sum(1 << m for m in dc)
        optimum, extra = best[required], spare
        while extra:
            optimum, extra = min(optimum, best[required | extra]), (extra - 1) & spare
        assert cover.proven_minimal and sum(qm.TERM_COST + 3 - p[1].bit_count() for p in cover.chosen) == optimum


def test_textbook_example_with_dont_cares():
    r = minimize(["A", "B", "C", "D"], minterms=[4, 8, 10, 11, 12, 15], dont_cares=[9, 14])
    assert (r["sop"]["terms"], r["sop"]["literals"]) == (3, 7)
    essential = {p["term"] for p in r["sop"]["prime_implicants"] if p["essential"]}
    assert essential == {"BC'D'", "AC"}


def test_the_ways_to_describe_a_function_agree():
    v = ["A", "B", "C"]
    a = minimize(v, minterms=[1, 3, 7], dont_cares=[5])
    assert a == minimize(v, maxterms=[0, 2, 4, 6], dont_cares=[5]) == minimize(v, truth_table="0101 0X01")
    assert a["sop"]["expression"] == a["pos"]["expression"] == "C"


def test_constants_and_long_names():
    assert minimize(["A"], minterms=[])["sop"]["expression"] == minimize(["A"], minterms=[])["pos"]["expression"] == "0"
    assert minimize(["A"], minterms=[0, 1])["sop"]["expression"] == minimize(["A"], minterms=[0, 1])["pos"]["expression"] == "1"
    r = minimize(["A1", "B1"], minterms=[2])
    assert r["sop"]["expression"] == "A1·B1'" and r["pos"]["expression"] in ("(A1)(B1')", "(B1')(A1)")


@pytest.mark.parametrize("style, allowed", [("AND_OR", {"AND", "OR", "NOT"}), ("OR_AND", {"AND", "OR", "NOT"}), ("NAND", {"NAND"}), ("NOR", {"NOR"})])
def test_circuits_match_the_function(tmp_path, style, allowed):
    rnd = random.Random(7)
    for k in range(25):
        n = 1 + k % 6  # six variables need gates wider than 4 inputs, which are split
        rows = rnd.sample(range(1 << n), rnd.randint(1, (1 << n) - 1))
        f = str(tmp_path / f"{k}.pbs")
        names = [f"n{i}" for i in range(1, n + 1)]  # the same style of name as the generated gates
        used = minimize(names, minterms=rows, style=style, out_pbs=f)["circuit"]["inputs"]
        assert {g.kind for g in Circuit(f).gates} <= allowed and analysis.check_circuit(f)["ok"]
        table = analysis.truth_table(f)[0]
        assert table["inputs_msb_first"] == used == [v for v in names if v in used]
        for m in range(1 << n):
            index = int("".join(f"{m:0{n}b}"[names.index(v)] for v in used), 2)
            assert (index in table["minterms"]) == (m in rows)


def test_minimize_an_existing_circuit(make):
    wasteful = make("w", ["A", "B"], [{"name": "x", "type": "AND", "inputs": ["A", "B"]}, {"name": "y", "type": "OR", "inputs": ["A", "x"]}], {"Y": "y"})
    assert minimize(path=wasteful)["sop"]["expression"] == "A"


def test_kmap_is_drawn_once_and_only_for_two_to_four_variables(tmp_path):
    for n in (2, 3, 4):
        png = tmp_path / f"{n}.png"
        minimize(list("ABCD")[:n], minterms=[0, 2], out_png=str(png))
        assert png.read_bytes().startswith(b"\x89PNG")
        with pytest.raises(ValueError, match="already exists"):
            minimize(list("ABCD")[:n], minterms=[0], out_png=str(png))
    with pytest.raises(ValueError, match="2 to 4"):
        minimize(list("ABCDE"), minterms=[0], out_png=str(tmp_path / "5.png"))


@pytest.mark.parametrize("args, message", [
    (dict(variables=["A"]), "exactly one"), (dict(variables=["A"], minterms=[2]), "out of range"),
    (dict(variables=["A"], minterms=[1], dont_cares=[1]), "both"), (dict(variables=["A"], truth_table="012"), "characters"),
    (dict(variables=["A", "A"], minterms=[1]), "different"), (dict(variables=list("ABCDEFGHI"), minterms=[1]), "1 to 8"),
    (dict(variables=["A"], minterms=[1], style="XOR"), "style"),
])
def test_bad_requests_are_rejected(args, message):
    with pytest.raises(ValueError, match=message):
        minimize(**args)
