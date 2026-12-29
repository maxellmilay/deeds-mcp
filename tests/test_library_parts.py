"""Library parts. Expected behaviour was measured by running probe circuits in DEEDS (see README, 'Verification')."""
import itertools
import re

import pytest

import gen_lib
from conftest import bits, edge, run
from deeds_mcp import analysis, compare_export, writer
from geometry import problems

CNT4, UNIV4, DEC38, MUX41 = 0x2710, 0x3310, 0x4230, 0x4020


@pytest.fixture
def probe(tmp_path):
    def _probe(code):
        path = tmp_path / f"probe_{code:04x}.pbs"
        path.write_bytes(gen_lib.build_lib_probe(code, {}))
        return str(path)
    return _probe


def count(out):
    return bits(out, "Q", 4)


def test_cnt4_counts_up_on_rising_edges_after_clear(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), *edge("Ck"), *edge("Ck")])
    assert count(out[0]) == 0                      # clear is asynchronous: no clock needed
    assert [count(out[i]) for i in (2, 4, 6)] == [1, 2, 3]


def test_cnt4_counts_down_and_flags_terminal_count_at_1111(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 1, "P2": 1, "P1": 1, "P0": 1, "Ck": 0}
    # load 1111, then count up once: wraps to 0000; TC is high at 1111 when counting up
    out = run(path, [base, {"CL'": 1, "LD": 1}, *edge("Ck"), {"LD": 0}])
    assert count(out[2]) == 15 and out[2]["TC"] == "1"
    out = run(path, [base, {"CL'": 1, "LD": 1}, *edge("Ck"), {"LD": 0, "U/D'": 0}, *edge("Ck")])
    assert count(out[5]) == 14


def test_cnt4_load_is_synchronous(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 1, "P2": 0, "P1": 1, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1, "LD": 1}, {"Ck": 1}])
    assert count(out[1]) == 0 and count(out[2]) == 10   # nothing until the clock edge


@pytest.mark.parametrize("off", ["En", "Et"])
def test_cnt4_stops_counting_when_enable_is_low(probe, off):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), {off: 0}, *edge("Ck"), *edge("Ck")])
    assert [count(out[i]) for i in (2, 4, 6)] == [1, 1, 1]


def test_cnt4_asynchronous_clear_mid_count(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), *edge("Ck"), {"CL'": 0}])
    assert count(out[5]) == 2 and count(out[6]) == 0   # cleared at once, with no clock edge


def test_univ4_modes_hold_shift_and_load(probe):
    """S1S0: 00 hold, 01 shift right (InR enters Q3), 10 shift left (InL enters Q0), 11 parallel load."""
    path = probe(UNIV4)
    base = {"CL'": 0, "InR": 1, "InL": 1, "S1": 1, "S0": 1, "P3": 1, "P2": 0, "P1": 1, "P0": 1, "Ck": 0}
    steps = [base, {"CL'": 1}, *edge("Ck"),                    # load 1011
             {"S1": 0, "S0": 1}, *edge("Ck"), *edge("Ck"),      # shift right twice
             {"S1": 0, "S0": 0}, *edge("Ck"),                   # hold
             {"S1": 1, "S0": 0}, *edge("Ck"), *edge("Ck")]      # shift left twice
    out = run(path, steps)
    after_each_rising_edge = [bits(out[i], "Q", 4) for i in (2, 5, 7, 10, 13, 15)]
    assert after_each_rising_edge == [0b1011, 0b1101, 0b1110, 0b1110, 0b1101, 0b1011]


def test_decoder_3_to_8_is_active_high_with_active_high_enable(probe):
    path = probe(DEC38)
    for n in range(8):
        step = {"A0": n & 1, "A1": (n >> 1) & 1, "A2": (n >> 2) & 1, "EN": 1}
        out = run(path, [step])[0]
        assert [out[f"Y{i}"] for i in range(8)] == ["1" if i == n else "0" for i in range(8)]
    off = run(path, [{"A0": 1, "A1": 0, "A2": 1, "EN": 0}])[0]
    assert set(off.values()) == {"0"}


def test_mux_4_to_1_select_is_s1_s0_with_s1_the_left_pin(probe):
    path = probe(MUX41)
    for sel in range(4):
        data = {"I0": 0, "I1": 0, "I2": 0, "I3": 0}
        data[f"I{sel}"] = 1
        step = {**data, "S1": (sel >> 1) & 1, "S0": sel & 1}
        assert run(path, [step])[0]["Q"] == "1"
        other = {**data, "S1": ((sel + 1) % 4 >> 1) & 1, "S0": (sel + 1) % 4 & 1}
        assert run(path, [other])[0]["Q"] == "0"


CNT4_COUNTING_UP = {"Ck": "CLK", "CL'": "R", "LD": "LOW", "U/D'": "HIGH", "En": "HIGH", "Et": "HIGH", "P3": "LOW", "P2": "LOW", "P1": "LOW", "P0": "LOW"}


def test_created_mod_10_counter(tmp_path):
    f = str(tmp_path / "mod10.pbs")
    pins = CNT4_COUNTING_UP | {"LD": "nine"}  # at 1001 the next edge loads 0
    made = writer.create_circuit(f, ["R"], [{"name": "nine", "type": "AND", "inputs": ["u.Q3", "u.Q0"]}], {f"Q{i}": f"u.Q{i}" for i in range(4)},
                                 clocks=["CLK"], parts=[{"name": "u", "type": "Cnt4", "pins": pins}])
    assert made["names_in_file"]["u"] == "u1" and made["inputs"] == ["R", "HIGH", "LOW"]
    assert problems(f) == [] and analysis.check_circuit(f)["ok"]
    out = run(f, [{"HIGH": 1, "LOW": 0, "R": 0, "CLK": 0}, {"R": 1}] + edge("CLK") * 12)
    assert [count(o) for o in out[1::2]] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2]


def test_created_shift_register(tmp_path):
    f = str(tmp_path / "shift.pbs")
    pins = {"Ck": "CLK", "CL": "R", "S1": "LOW", "S0": "HIGH", "InR": "D", "InL": "LOW", **{f"P{i}": "LOW" for i in range(4)}}
    writer.create_circuit(f, ["R", "D"], [], {f"Q{i}": f"u.Q{i}" for i in range(4)}, clocks=["CLK"], parts=[{"name": "u", "type": "UNIV4", "pins": pins}])
    out = run(f, [{"HIGH": 1, "LOW": 0, "R": 0, "D": 1, "CLK": 0}, {"R": 1}, {"CLK": 1}, {"CLK": 0, "D": 0}, {"CLK": 1}, {"CLK": 0, "D": 1}, {"CLK": 1}])
    assert [count(out[i]) for i in (1, 2, 4, 6)] == [0b0000, 0b1000, 0b0100, 0b1010]


@pytest.fixture
def majority(tmp_path):
    """Majority of A, B, C from a 4-1 multiplexer, and the same with a 3-8 decoder."""
    f = str(tmp_path / "maj.pbs")
    writer.create_circuit(f, ["A", "B", "C"], [
        {"name": "off", "type": "XOR", "inputs": ["A", "A"]}, {"name": "on", "type": "NOT", "inputs": ["off"]},
        {"name": "sum", "type": "OR", "inputs": ["d.Y3", "d.Y5", "d.Y6", "d.Y7"]}], {"M": "m.Q", "N": "sum"},
        parts=[{"name": "m", "type": "MUX4_1", "pins": {"S1": "A", "S0": "B", "I0": "off", "I1": "C", "I2": "C", "I3": "on"}},
               {"name": "d", "type": "DEC3_8", "pins": {"A2": "A", "A1": "B", "A0": "C", "EN": "on"}}])
    assert problems(f) == []
    return f


def test_truth_table_and_comparison_go_through_multiplexers_and_decoders(majority):
    assert [t["minterms"] for t in analysis.truth_table(majority)] == [[3, 5, 6, 7]] * 2
    assert compare_export.compare_circuits(majority, majority, "M", "N")[0]["result"] == "equivalent"


def test_verilog_of_multiplexers_and_decoders_behaves_the_same(majority):
    """Evaluate the exported text for every input. Only the few forms the exporter writes are understood."""
    text = compare_export.export_verilog(majority)
    assert "1'bx" not in text
    for a, b, c in itertools.product((0, 1), repeat=3):
        v = {"in_A": a, "in_B": b, "in_C": c}

        def value(expr):
            tern = re.fullmatch(r"(\w+) \? \((.+)\) : \((.+)\)", expr) or re.fullmatch(r"(\w+) \? (\w+) : (\w+)", expr)
            if tern:
                return value(tern[2]) if v[tern[1]] else value(tern[3])
            return min(1 - v[x[1:]] if x[0] == "~" else v[x] for x in expr.split(" & "))

        todo = [ln.strip(" ;") for ln in text.splitlines() if re.match(r"  (assign|xor|not|or) ", ln)]
        for _ in range(len(todo)):  # statements may come in any order
            for ln in list(todo):
                try:
                    if ln.startswith("assign"):
                        name, expr = ln[7:].split(" = ")
                        v[name] = value(expr)
                    else:
                        kind, args = ln.split()[0], re.search(r"\((.*)\)", ln)[1].split(", ")
                        x = [v[q] for q in args[1:]]
                        v[args[0]] = {"xor": sum(x) % 2, "not": 1 - x[0], "or": max(x)}[kind]
                    todo.remove(ln)
                except KeyError:
                    pass
        assert not todo and v["out_M"] == v["out_N"] == int(a + b + c > 1)


def test_parts_are_checked(tmp_path):
    def make(**part):
        return writer.create_circuit(str(tmp_path / f"{len(list(tmp_path.iterdir()))}.pbs"), ["A"], [], {"Y": "u.Q"}, parts=[{"name": "u", **part}])
    with pytest.raises(ValueError, match="missing S0"):
        make(type="MUX2_1", pins={"I0": "A", "I1": "A"})
    with pytest.raises(ValueError, match="has input pins"):
        make(type="MUX2_1", pins={"I0": "A", "I1": "A", "S0": "A", "S9": "A"})
    with pytest.raises(ValueError, match="unknown part type"):
        make(type="ROM", pins={})
    assert make(type="MUX 2-1", pins={"I0": "A", "I1": "A", "S0": "A"})["wiring_problems"] == []


def test_verilog_export_and_edit_refuse_counters(tmp_path):
    f = tmp_path / "cnt.pbs"
    f.write_bytes(gen_lib.build_lib_probe(CNT4, {}))
    with pytest.raises(ValueError, match="library parts"):
        compare_export.export_verilog(str(f))
    with pytest.raises(ValueError, match="can't be rewritten"):
        writer.edit_circuit(str(f), str(tmp_path / "new.pbs"))


def test_terminal_count_follows_its_pins_as_measured_in_deeds(tmp_path):
    """TC = 1 at the last count of the chosen direction while Et = 1, without a clock edge; En and LD do not matter."""
    f, names = str(tmp_path / "tc.pbs"), ["CL", "LD", "UD", "En", "Et", "P"]
    pins = {"Ck": "CLK", **{n: n for n in names[:5]}, **{f"P{i}": "P" for i in range(4)}}
    writer.create_circuit(f, names, [], {"TC": "u.TC"}, clocks=["CLK"], parts=[{"name": "u", "type": "CNT4", "pins": pins}])
    for p in (0, 1):  # load 0000 or 1111, then try every combination
        rows = [{"UD": k >> 3 & 1, "En": k >> 2 & 1, "Et": k >> 1 & 1, "LD": k & 1} for k in range(16)]
        out = run(f, [{**{n: 0 for n in names}, "CLK": 0}, {"CL": 1, "LD": 1, "P": p}, {"CLK": 1}, {"CLK": 0}, *rows])[4:]
        assert [int(o["TC"]) for o in out] == [int(r["Et"] and r["UD"] == p) for r in rows]
