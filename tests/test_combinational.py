from pathlib import Path

import pytest

from deeds_mcp import analysis, compare_export, writer
from deeds_mcp.pbs import Circuit

from conftest import bits, run
from helpers_circuits import BCD_SEGMENTS, adder_subtractor, bcd_to_7seg


@pytest.mark.parametrize("kind, fn", [
    ("AND", lambda a, b: a & b), ("NAND", lambda a, b: 1 - (a & b)), ("OR", lambda a, b: a | b),
    ("NOR", lambda a, b: 1 - (a | b)), ("XOR", lambda a, b: a ^ b), ("XNOR", lambda a, b: 1 - (a ^ b)),
])
def test_two_input_gates(make, kind, fn):
    path = make(kind, ["A", "B"], [{"name": "g", "type": kind, "inputs": ["A", "B"]}], {"Y": "g"})
    for a in (0, 1):
        for b in (0, 1):
            assert run(path, [{"A": a, "B": b}])[0]["Y"] == str(fn(a, b))


def test_not_gate_and_wide_gates(make):
    path = make("wide", ["A", "B", "C", "D"], [
        {"name": "n", "type": "NOT", "inputs": ["A"]},
        {"name": "w", "type": "AND", "inputs": ["A", "B", "C", "D"]},
    ], {"N": "n", "W": "w"})
    assert run(path, [{"A": 1, "B": 1, "C": 1, "D": 1}])[0] == {"N": "0", "W": "1"}
    assert run(path, [{"A": 0, "B": 1, "C": 1, "D": 1}])[0] == {"N": "1", "W": "0"}


def test_unknown_inputs_propagate_as_x(make):
    path = make("x", ["A", "B"], [{"name": "g", "type": "AND", "inputs": ["A", "B"]}], {"Y": "g"})
    assert run(path, [{"A": 1}])[0]["Y"] == "X"      # B never set
    assert run(path, [{"A": 0}])[0]["Y"] == "0"      # a 0 forces AND low even with B unknown


def test_adder_subtractor_all_512_cases(make):
    """Sum, carry and signed overflow for every M, A, B."""
    inputs, gates, outputs = adder_subtractor()
    path = make("addsub", inputs, gates, outputs)
    steps = [{"M": m, **{f"A{i}": (a >> i) & 1 for i in range(4)}, **{f"B{i}": (b >> i) & 1 for i in range(4)}}
             for m in (0, 1) for a in range(16) for b in range(16)]
    results = run(path, steps)
    k = 0
    for m in (0, 1):
        for a in range(16):
            for b in range(16):
                total = a + b if m == 0 else a + ((~b) & 15) + 1
                signed = lambda v: v - 16 if v > 7 else v  # noqa: E731
                exact = signed(a) + signed(b) if m == 0 else signed(a) - signed(b)
                out = results[k]
                k += 1
                assert bits(out, "S", 4) == total & 15, (m, a, b)
                assert int(out["Cout"]) == (total >> 4) & 1, (m, a, b)
                assert int(out["OVF"]) == int(not -8 <= exact <= 7), (m, a, b)


def test_bcd_to_7segment_digits(make):
    inputs, gates, outputs = bcd_to_7seg()
    path = make("bcd", inputs, gates, outputs)
    for digit, pattern in BCD_SEGMENTS.items():
        step = {"A": digit & 1, "B": (digit >> 1) & 1, "C": (digit >> 2) & 1, "D": (digit >> 3) & 1}
        out = run(path, [step])[0]
        assert "".join(out[f"seg_{s}"] for s in "abcdefg") == pattern, digit


def test_truth_table(make):
    path = make("and", ["A", "B"], [{"name": "g", "type": "AND", "inputs": ["A", "B"]}], {"Y": "g"})
    (row,) = analysis.truth_table(path)
    assert row["output"] == "Y" and row["minterms"] == [3]
    assert row["rows"] == ["00 -> 0", "01 -> 0", "10 -> 0", "11 -> 1"]


def test_compare_equivalent_and_different(make):
    ins = ["A", "B"]
    a = make("and", ins, [{"name": "g", "type": "AND", "inputs": ins}], {"Y": "g"})
    a2 = make("and2", ins, [{"name": "g", "type": "AND", "inputs": ins}], {"Y": "g"})
    o = make("or", ins, [{"name": "g", "type": "OR", "inputs": ins}], {"Y": "g"})
    assert compare_export.compare_circuits(a, a2) == [{"output": "Y", "result": "equivalent"}]
    (diff,) = compare_export.compare_circuits(a, o)
    assert diff["result"] == "different"
    assert diff["counterexample"]["inputs"] in ({"A": 0, "B": 1}, {"A": 1, "B": 0})


def test_verilog_export(make):
    path = make("v", ["A", "B"], [{"name": "g", "type": "NAND", "inputs": ["A", "B"]}], {"Y": "g"})
    text = compare_export.export_verilog(path)
    assert "module" in text and "endmodule" in text


def test_xnor_has_the_code_of_deeds_and_old_files_can_be_repaired(make, tmp_path):
    """DEEDS refuses files with part code 0x16n0, which versions before 0.4.0 wrote for XNOR."""
    path = make("xn", ["A", "B", "C"], [{"name": "g", "type": "XNOR", "inputs": ["A", "B", "C"]}], {"Y": "g"})
    assert [(g.kind, g.code) for g in Circuit(path).gates] == [("XNOR", 0x7830)]
    good = make("x", ["A", "B"], [{"name": "g", "type": "XOR", "inputs": ["A", "B"]}], {"Y": "g"})
    old = tmp_path / "old.pbs"
    old.write_bytes(Path(good).read_bytes().replace(b"\x20\x15", b"\x20\x16"))
    assert [g.kind for g in Circuit(str(old)).gates] == ["XNOR"]
    assert "DEEDS cannot load" in analysis.check_circuit(str(old))["issues"][0]
    fixed = tmp_path / "fixed.pbs"
    writer.edit_circuit(str(old), str(fixed))
    assert analysis.check_circuit(str(fixed))["ok"]
    assert analysis.truth_table(str(fixed))[0]["minterms"] == [0, 3]
