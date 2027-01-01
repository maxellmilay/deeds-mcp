"""Push-buttons, dip switches, wide gates, editing circuits with memory, and their Verilog."""
import itertools
import random

import pytest

from deeds_mcp import analysis, animate, compare_export, render, writer
from deeds_mcp.pbs import Circuit
from deeds_mcp.sim import run_circuit
from geometry import problems


def outputs(path, steps):
    return [e["outputs"] for e in run_circuit(Circuit(str(path)), steps)]


def clocked(n):
    return [{"R": 0, "CK": 0}, {"R": 1}] + [{"CK": v} for _ in range(n) for v in (1, 0)]


@pytest.fixture
def counter(tmp_path):
    """A counter, a flip-flop that follows its Q0, a button, a dip switch and a test sequence."""
    f = tmp_path / "counter.pbs"
    writer.create_circuit(str(f), ["R", "D"], [{"name": "n", "type": "AND", "inputs": ["cnt.Q0", "B", "SW.1"]}],
                          {"Q0": "cnt.Q0", "Q1": "cnt.Q1", "F": "ff.Q", "G": "n", "X": "D"}, clocks=["CK"], clock_period_ns=250,
                          flipflops=[{"name": "ff", "type": "D", "edge": "NET", "D": "cnt.Q0", "CLK": "CK", "CLR": "R"}],
                          parts=[{"name": "cnt", "type": "ECNT4", "pins": {"Ck": "CK", "CL": "R", "En": "HIGH"}}],
                          sequences={"D": [300, 700]}, buttons=["B"], dip_switches={"SW": 4})
    return f


def test_buttons_and_dip_switches_are_inputs(counter):
    c = Circuit(str(counter))
    assert c.warnings == [] and not problems(counter)
    r = analysis.read_circuit(str(counter))
    assert sorted(r["inputs"]) == ["B", "D", "R", "SW.0", "SW.1", "SW.2", "SW.3"]
    assert r["push_buttons"] == ["B"] and r["dip_switches"] == ["SW"]
    log = outputs(counter, clocked(1) + [{"B": 1, "SW.1": 0}, {"SW.1": 1}, {"SW.1": 0}])
    assert [o["G"] for o in log[-3:]] == [0, 1, 0]
    check = analysis.check_circuit(str(counter))
    assert check["issues"] == [] and sum("dip switch" in n for n in check["notes"]) == 3


@pytest.mark.parametrize("size", [4, 8])
def test_every_switch_of_a_dip_switch_reaches_its_own_pin(tmp_path, size):
    f = tmp_path / "dip.pbs"
    writer.create_circuit(str(f), [], [], {f"O{k}": f"SW.{k}" for k in range(size)}, dip_switches={"SW": size})
    off = {f"SW.{k}": 0 for k in range(size)}
    for k in range(size):
        assert outputs(f, [{**off, f"SW.{k}": 1}])[-1] == {f"O{j}": int(j == k) for j in range(size)}
    render.render_circuit(str(f), str(tmp_path / "dip.svg"))
    writer.rename_labels(str(f), str(tmp_path / "new.pbs"), {"SW": "KEYS"})
    assert Circuit(str(tmp_path / "new.pbs")).inputs[0].name == "KEYS.0"
    with pytest.raises(ValueError, match="4 or 8"):
        writer.create_circuit(str(tmp_path / "bad.pbs"), [], [], {"O": "SW.0"}, dip_switches={"SW": 5})


@pytest.mark.parametrize("kind", ["AND", "NAND", "OR", "NOR", "XOR", "XNOR"])
@pytest.mark.parametrize("n", [7, 9, 10, 17, 65])
def test_wide_gates_are_built_from_smaller_ones(tmp_path, kind, n):
    f, ins = tmp_path / "wide.pbs", [f"I{k}" for k in range(n)]
    r = writer.create_circuit(str(f), ins, [{"name": "g", "type": kind, "inputs": ins}, {"name": "g_1", "type": "NOT", "inputs": ["g"]}], {"Y": "g", "Z": "g_1"})
    assert set(r["names_in_file"]) == {"g", "g_1"} and not problems(f)
    rnd = random.Random(n)
    rows = [[0] * n, [1] * n, *([int(j == k) for j in range(n)] for k in range(n)), *([int(j != k) for j in range(n)] for k in range(n)),
            *([rnd.getrandbits(1) for _ in range(n)] for _ in range(20))]
    for row, out in zip(rows, outputs(f, [dict(zip(ins, row)) for row in rows])):
        want = {"AND": all(row), "OR": any(row), "XOR": sum(row) % 2}[writer.INNER.get(kind, kind)] ^ (kind in writer.INNER)
        assert out == {"Y": want, "Z": 1 - want}


def test_editing_keeps_everything_that_is_not_mentioned(counter, tmp_path):
    new = tmp_path / "same.pbs"
    writer.edit_circuit(str(counter), str(new))
    a, b = writer.describe(Circuit(str(counter))), writer.describe(Circuit(str(new)))
    for d in (a, b):  # the layout may swap the inputs of a gate
        d["gates"] = {g: (kind, sorted(srcs)) for g, (kind, srcs) in d["gates"].items()}
    assert a == b and b["periods"] == {"CK": 250} and b["seqs"] == {"D": [300000, 700000]} and b["ffs"]["ff1"][1] == "NET"
    steps = clocked(5) + [{"B": 1, "SW.1": 1}]
    assert outputs(counter, steps) == outputs(new, steps)


def test_editing_parts_and_flip_flops(counter, tmp_path):
    new = tmp_path / "new.pbs"
    r = writer.edit_circuit(str(counter), str(new), set_gates=[{"name": "off", "type": "NOT", "inputs": ["ff1.Qbar"]}],
                            set_parts=[{"name": "u1", "pins": {"En": "off"}}], set_flipflops=[{"name": "ff1", "D": "HIGH"}],
                            remove_inputs=["SW"], add_buttons=["P"], remove_outputs=["X"], clock_period_ns=300, sequences={"D": []},
                            set_outputs={"G": "P"}, remove_gates=["g1"])
    assert len(r["wiring_problems"]) == 2, r["wiring_problems"]      # D and B are left over
    d = writer.describe(Circuit(str(new)))
    assert d["periods"] == {"CK": 300} and d["seqs"] == {} and d["dips"] == {} and d["buttons"] == ["B", "P"]
    log = outputs(new, clocked(3))
    assert [(o["Q1"], o["Q0"]) for o in log[3::2]] == [(0, 0), (0, 1), (1, 0)]      # enabled after the first falling edge


def test_changing_a_flip_flop_to_another_type(counter, tmp_path):
    new = tmp_path / "t.pbs"
    writer.edit_circuit(str(counter), str(new), set_flipflops=[{"name": "ff1", "type": "T", "edge": "PET", "T": "HIGH"}])
    assert [o["F"] for o in outputs(new, clocked(3))[2::2]] == [1, 0, 1]
    newer = tmp_path / "t2.pbs"
    writer.edit_circuit(str(new), str(newer), set_flipflops=[{"name": "ff1", "T": "LOW"}])
    assert [o["F"] for o in outputs(newer, clocked(3))] == [0] * 8


def test_edits_that_leave_something_dangling_are_refused(counter, tmp_path):
    new = str(tmp_path / "bad.pbs")
    for change, message in (({"remove_parts": ["u1"]}, "nknown source"), ({"remove_parts": ["u7"]}, "not found"),
                            ({"set_parts": [{"name": "u1", "pins": {"LD": "D"}}]}, "has input pins"), ({"remove_inputs": ["CK"]}, "nknown source"),
                            ({"add_dip_switches": {"SW": 4}}, "exists already"), ({"clock_period_ns": 5}, "multiple of 10")):
        with pytest.raises(ValueError, match=message):
            writer.edit_circuit(str(counter), new, **change)
    assert not (tmp_path / "bad.pbs").exists()


def test_verilog_of_a_circuit_with_memory(counter):
    text = compare_export.export_verilog(str(counter))
    for line in ("input in_CK", "input in_SW_1", "always @(posedge in_CK or negedge in_R) if (!in_R) u1_q <= 4'd0; else if (1'b1) u1_q <= u1_q + 4'd1;",
                 "always @(negedge in_CK or negedge in_R) if (!in_R) ff1_q <= 1'b0; else ff1_q <= u1_Q0;", "assign ff1_Q = ff1_q;"):
        assert line in text, text


@pytest.mark.skipif(not __import__("os").environ.get("DEEDS_LIVE"), reason="set DEEDS_LIVE=1 to run the real DEEDS")
def test_live_buttons_dip_switches_and_wide_gates(tmp_path):
    f, ins = tmp_path / "live.pbs", [f"S8.{k}" for k in range(8)] + ["S4.3"]
    writer.create_circuit(str(f), ["A"], [{"name": "x", "type": "XNOR", "inputs": ins}, {"name": "n", "type": "NAND", "inputs": ins[:7]}],
                          {"X": "x", "N": "n", "OB": "B", "T": "ff.Q", "OA": "A", **{f"D{k}": f"S4.{k}" for k in range(4)}}, buttons=["B", "R"], dip_switches={"S8": 8, "S4": 4},
                          flipflops=[{"name": "ff", "type": "T", "T": "HIGH", "CLK": "B", "CLR": "R"}])
    steps = [{"R": 1}] + [{n: 1} for n in ins] + [{"B": 1}, {"B": 0}, {"B": 1}, {"A": 1}, {"S8.2": 0}, {"B": 0}, {"B": 1}, {"R": 0}, {"S4.3": 0}, {"S4.0": 1}]
    r = animate.verify_in_deeds(str(f), steps)
    assert r["verdict"] == "pass" and r["steps_run"] == len(steps), r


@pytest.mark.skipif(not __import__("os").environ.get("DEEDS_LIVE"), reason="set DEEDS_LIVE=1 to run the real DEEDS")
def test_live_edited_circuit(counter, tmp_path):
    new = tmp_path / "edited.pbs"
    writer.edit_circuit(str(counter), str(new), set_parts=[{"name": "u1", "pins": {"En": "ff1.QN"}}], set_gates=[{"name": "g1", "type": "XOR", "inputs": ["B", "SW.2", "u1.Q1"]}])
    r = animate.verify_in_deeds(str(new))
    assert r["verdict"] == "pass", r
