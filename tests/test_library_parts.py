"""Library parts. Expected behaviour was measured by running probe circuits in DEEDS (see README, 'Verification')."""
import itertools
import re
import struct

import pytest

import gen_lib
from conftest import bits, edge, run
from deeds_mcp import analysis, compare_export, library, writer
from deeds_mcp.layout import Node, Pin, arrange
from deeds_mcp.library import LIB, LIB_TYPES
from deeds_mcp.pbs import INPUT, OUTPUT, Circuit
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
    assert made["names_in_file"]["u"] == "u1" and made["inputs"] == ["R"]
    assert problems(f) == [] and analysis.check_circuit(f)["ok"]
    out = run(f, [{"R": 0, "CLK": 0}, {"R": 1}] + edge("CLK") * 12)
    assert [count(o) for o in out[1::2]] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 1, 2]


def test_created_shift_register(tmp_path):
    f = str(tmp_path / "shift.pbs")
    pins = {"Ck": "CLK", "CL": "R", "S1": "LOW", "S0": "HIGH", "InR": "D", "InL": "LOW", **{f"P{i}": "LOW" for i in range(4)}}
    writer.create_circuit(f, ["R", "D"], [], {f"Q{i}": f"u.Q{i}" for i in range(4)}, clocks=["CLK"], parts=[{"name": "u", "type": "UNIV4", "pins": pins}])
    out = run(f, [{"R": 0, "D": 1, "CLK": 0}, {"R": 1}, {"CLK": 1}, {"CLK": 0, "D": 0}, {"CLK": 1}, {"CLK": 0, "D": 1}, {"CLK": 1}])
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


# ---------------------------------------------------------------- the other parts; see tests/test_animate.py for the comparison with DEEDS

def alone(tmp_path, kind, **fixed):
    """A circuit with one part. Each input pin gets a switch of the same name without punctuation, each output pin an output."""
    f, pins = str(tmp_path / f"{kind}.pbs"), LIB[LIB_TYPES[kind]][4].values()
    label = {nm: "".join(ch for ch in nm if ch.isalnum()) for nm, *_ in pins}
    ins = [nm for nm, _, _, d in pins if d == "in" and nm != "Ck" and label[nm] not in fixed]
    clocks = ["CLK"] if "Ck" in label else []
    writer.create_circuit(f, [label[n] for n in ins], [], {"o" + label[n]: f"u.{n}" for n, _, _, d in pins if d == "out"}, clocks=clocks,
                          parts=[{"name": "u", "type": kind, "pins": {**{n: label[n] for n in ins}, **fixed, **({"Ck": "CLK"} if clocks else {})}}])
    assert problems(f) == [] and analysis.check_circuit(f)["ok"]
    return f


def word(name, value, n):
    return {f"{name}{i}": value >> i & 1 for i in range(n)}


ARITHMETIC = {
    "HALF_ADDER": ("A B", lambda v: {"Co": (v["A"] + v["B"]) >> 1, "S": (v["A"] + v["B"]) & 1}),
    "FULL_ADDER": ("A B Ci", lambda v: {"Co": sum(v.values()) >> 1, "S": sum(v.values()) & 1}),
    "MULTIPLIER2": ("A1 A0 B1 B0", lambda v: word("M", (2 * v["A1"] + v["A0"]) * (2 * v["B1"] + v["B0"]), 4)),
}


@pytest.mark.parametrize("kind", ARITHMETIC)
def test_small_arithmetic_parts(tmp_path, kind):
    f, (names, want) = alone(tmp_path, kind), ARITHMETIC[kind]
    steps = [dict(zip(names.split(), row)) for row in itertools.product((0, 1), repeat=len(names.split()))]
    assert run(f, steps) == [{"o" + k: str(b) for k, b in want(s).items()} for s in steps]


def signed(n, bits):
    return n - (1 << bits) if n >> (bits - 1) else n


def test_four_bit_arithmetic_parts(tmp_path):
    kinds = {k: alone(tmp_path, k) for k in ("ADDER4", "COMPARATOR4", "EQUALITY4", "MULTIPLIER4")}
    pairs = list(itertools.product(range(0, 16, 3), range(16)))
    ab = [word("A", a, 4) | word("B", b, 4) for a, b in pairs]
    for (a, b), out in zip(pairs, run(kinds["ADDER4"], [s | {"Ci": 1} for s in ab])):
        assert bits(out, "oS", 4) + 16 * int(out["oCo"]) == a + b + 1
        assert int(out["oOv"]) == (not -8 <= signed(a, 4) + signed(b, 4) + 1 <= 7)
    for (a, b), out, eq in zip(pairs, run(kinds["COMPARATOR4"], ab), run(kinds["EQUALITY4"], ab)):
        assert [out["oLT"], out["oEQ"], out["oGT"]] == [str(int(x)) for x in (a < b, a == b, a > b)] and eq["oEQ"] == out["oEQ"]
    for sa, sb in itertools.product((0, 1), repeat=2):
        for (a, b), out in zip(pairs, run(kinds["MULTIPLIER4"], [s | {"sA": sa, "sB": sb} for s in ab])):
            assert bits(out, "oM", 8) == (signed(a, 4) if sa else a) * (signed(b, 4) if sb else b) % 256


@pytest.mark.parametrize("kind, digits", [("BCD", list(range(10))), ("BIQUINARY", [0, 1, 2, 3, 4, 8, 9, 10, 11, 12])])
def test_decade_counters(tmp_path, kind, digits):
    f = alone(tmp_path, kind)
    out = run(f, [{"CL": 0, "Et": 1, "CLK": 0}, {"CL": 1}] + edge("CLK") * 9 + [{"Et": 0}, *edge("CLK"), {"Et": 1}, *edge("CLK")])
    assert [bits(o, "oQ", 4) for o in out[1:20:2]] == digits and [o["oTC"] for o in out[1:20:2]] == ["0"] * 9 + ["1"]
    assert out[20]["oTC"] == "0" and bits(out[22], "oQ", 4) == digits[-1] and bits(out[-1], "oQ", 4) == 0


@pytest.mark.parametrize("kind", ["ECNT4", "DCNT4", "CNT4"])
def test_terminal_count_follows_et_but_not_en(tmp_path, kind):
    more = {"ECNT4": {}, "DCNT4": {"UD": 1}, "CNT4": {"UD": 1, "Et": 1, "LD": 0, **word("P", 0, 4)}}[kind]
    out = run(alone(tmp_path, kind), [{"CL": 0, "En": 1, "CLK": 0, **more}, {"CL": 1}] + edge("CLK") * 15 + [{"En": 0}])
    assert bits(out[-1], "oQ", 4) == 15 and out[-1]["oTC"] == "1"


def test_piso_loads_without_enable_and_shifts_zeros_in(tmp_path):
    out = run(alone(tmp_path, "PISO4"), [{"CL": 0, "E": 0, "LD": 1, "CLK": 0, **word("P", 0b1011, 4)}, {"CL": 1}, *edge("CLK"), {"LD": 0}, *edge("CLK"), {"E": 1}] + edge("CLK") * 4)
    assert [o["oQ0"] for o in out[2::2]][:2] == ["1", "1"]                  # loaded although E = 0, then held
    assert [o["oQ0"] for o in out[8::2]] == ["1", "0", "1", "0"]


def test_latches_and_the_enabled_flip_flop(tmp_path):
    d = run(alone(tmp_path, "D_LATCH", PR="HIGH", CL="HIGH"), [{"En": 1, "D": 1}, {"D": 0}, {"D": 1}, {"En": 0}, {"D": 0}])
    assert [o["oQ"] for o in d] == ["1", "0", "1", "1", "1"]
    sr = run(alone(tmp_path, "SR", PR="HIGH", CL="HIGH"), [{"S": 1, "R": 0}, {"S": 0}, {"R": 1}, {"R": 0}])
    assert [o["oQ"] + o["oQN"] for o in sr] == ["10", "10", "01", "01"]
    e = run(alone(tmp_path, "E_NET", PR="HIGH"), [{"CL": 0, "E": 1, "D": 1, "CLK": 0}, {"CL": 1}, {"CLK": 1}, {"CLK": 0}, {"E": 0, "D": 0}, *edge("CLK")])
    assert [o["oQ"] for o in e] == ["0", "0", "0", "1", "1", "1", "1"]


def test_preset_and_clear_of_library_flip_flops_are_optional(tmp_path):
    f = str(tmp_path / "e.pbs")
    writer.create_circuit(f, ["D"], [], {"Q": "u.Q"}, clocks=["CLK"], parts=[{"name": "u", "type": "E_PET", "pins": {"Ck": "CLK", "D": "D", "E": "HIGH"}}])
    assert problems(f) == [] and [u.name for u in Circuit(f).levels] == ["HIGH"]
    assert [o["Q"] for o in run(f, [{"D": 1, "CLK": 0}, {"CLK": 1}])] == ["X", "1"]


@pytest.mark.parametrize("kind, pins, want", [  # rows read from the DEEDS window, with one input unknown (None)
    ("ADDER_4", {"Ci": 1, **word("A", 0b0101, 4), **word("B", 0b1101, 4), "B1": None}, "Co1 Ov0 S30 S2X S1X S01"),
    ("ADDER_4", {"Ci": 1, **word("A", 0b0111, 4), **word("B", 0b0101, 4), "A3": None}, "CoX OvX S3X S21 S10 S01"),
    ("COMPLEMENTER_4", {"Two": 1, "Cpl": 1, **word("D", 0b0100, 4), "D1": None}, "C31 C2X C1X C00"),
    ("COMPARATOR_4", {**word("A", 0b1011, 4), **word("B", 0b0010, 4), "B3": None}, "LT0 EQX GTX"),
    ("EQUALITY_4", {**word("A", 0b0101, 4), **word("B", 0b0110, 4), "A1": None}, "EQX"),
    ("ENCODER_147", {f"I{i}'": None if i == 5 else 1 for i in range(1, 10)}, "Q3'0 Q2'0 Q1'0 Q0'0"),
    ("MUX_2_1", {"I0": 0, "I1": 0, "S0": None}, "QX"),
    ("DEMUX_1_2", {"IN": 0, "S0": None}, "Q0X Q1X"),
    ("DECODER_2_4", {"A1": 0, "A0": None, "EN": 0}, "Y00 Y10 Y20 Y30"),
])
def test_unknown_inputs_spread_as_in_deeds(kind, pins, want):
    assert " ".join(f"{k}{'X' if v is None else v}" for k, v in library.lib_comb("LIB_" + kind, pins).items()) == want


def value_of(expr, v):
    """Evaluate the Verilog forms that the exporter writes; the result is assigned to one bit."""
    depth = 0
    for i, ch in enumerate(expr):
        depth += (ch in "({") - (ch in ")}")
        if ch == "?" and not depth:
            level = 0
            for j in range(i + 1, len(expr)):
                level += (expr[j] in "({") - (expr[j] in ")}")
                if expr[j] == ":" and not level:
                    return value_of(expr[i + 1:j] if value_of(expr[:i], v) else expr[j + 1:], v)
    expr = expr.strip()
    if "?" in expr:
        return value_of(expr[1:-1], v)

    def cat(m):
        n = 0
        for item in m[1].split(", "):
            zeros = re.fullmatch(r"(\d)'b0", item)
            fill = re.fullmatch(r"4\[(.+)\]", item)
            n = n << int(zeros[1]) if zeros else n << 4 | 15 * eval(fill[1], {}, v) if fill else n << 1 | v[item]
        return str(n)
    expr = re.sub(r"\{4\{([^{}]+)\}\}", r"4[\1]", expr)
    expr = re.sub(r"\{([^{}]+)\}", cat, expr)
    return int(eval(re.sub(r"1'b", "", expr), {}, v)) & 1


@pytest.mark.parametrize("kind", [k for k, code in LIB_TYPES.items() if library.is_comb("LIB_" + LIB[code][0])])
def test_verilog_of_every_part_without_memory(kind):
    import random
    name, _, _, _, pins = LIB[LIB_TYPES[kind]]
    ins, rnd = [nm for nm, _, _, d in pins.values() if d == "in"], random.Random(kind)
    rows = list(itertools.product((0, 1), repeat=len(ins))) if len(ins) <= 8 else [[rnd.getrandbits(1) for _ in ins] for _ in range(150)]
    signal = {nm: "s_" + re.sub(r"\W", "n", nm) for nm in ins}
    for row in rows:
        v = dict(zip(signal.values(), row))
        for out, want in library.lib_comb("LIB_" + name, dict(zip(ins, row))).items():
            assert value_of(library.verilog("LIB_" + name, signal, out), v) == want, (row, out)


def test_unsupported_parts_are_named_and_displays_do_not_disturb(tmp_path):
    def circuit(name, code):
        f = tmp_path / name
        parts, _ = arrange([Node("a", INPUT, [], [Pin(0, 14, -4, "A")], 12, 2, 14, "A")], [Node("x", code, [Pin(0, -2, -4, "A")], [], 10, 2, 14)],
                           [Node("y", OUTPUT, [Pin(1, -6, -4, "A")], [], 12, 4, 14, "Y")])
        head = b"\x1fd-DcS Circuit File (V= 1.036)\r\n".ljust(40, b"\0") + struct.pack("<11I", 0, 5, 20, *[0] * 7, len(parts))
        f.write_bytes(head + b"".join(map(writer.encode, parts)))
        return str(f)
    memory, led = circuit("m.pbs", 0x5010), circuit("l.pbs", 0x0420)
    assert analysis.read_circuit(memory)["unsupported"] == ["Asynchronous Static RAM 16 x 4"]
    assert "Asynchronous Static RAM 16 x 4" in analysis.check_circuit(memory)["issues"][0]
    r = analysis.read_circuit(led)
    assert r["unsupported"] == [] and r["displays"][0]["type"] == "Test LED (Red)" and r["displays"][0]["pins"] == {0: "A"}
    assert analysis.truth_table(led)[0]["minterms"] == [1]
