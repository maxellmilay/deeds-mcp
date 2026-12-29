"""Latches and flip-flops: behaviour from the CMSC 130 worksheets (SR, gated SR/D, D, JK, T, PR/CLR)."""
from conftest import edge, run
from deeds_mcp.pbs import Circuit
from deeds_mcp.sim import run_circuit


def ff_circuit(make, kind, edge_kind="PET", **extra):
    pins = {"D": {"D": "D"}, "JK": {"J": "J", "K": "K"}, "T": {"T": "T"}}[kind]
    ins = list(pins.values())
    ff = {"name": "ff", "type": kind, "edge": edge_kind, "CLK": "CK", **pins, **extra}
    return make(f"{kind}_{edge_kind}", ins, [], {"Q": "ff.Q", "QN": "ff.QN"}, clocks=["CK"], flipflops=[ff])


def test_sr_nor_latch_set_reset_hold(make):
    gates = [{"name": "q", "type": "NOR", "inputs": ["R", "qb"]}, {"name": "qb", "type": "NOR", "inputs": ["S", "q"]}]
    path = make("srnor", ["S", "R"], gates, {"Q": "q", "QN": "qb"})
    out = run(path, [{"S": 1, "R": 0}, {"S": 0, "R": 0}, {"S": 0, "R": 1}, {"S": 0, "R": 0}])
    assert [o["Q"] for o in out] == ["1", "1", "0", "0"]
    assert [o["QN"] for o in out] == ["0", "0", "1", "1"]


def test_sr_nand_latch_is_active_low(make):
    gates = [{"name": "q", "type": "NAND", "inputs": ["Sn", "qb"]}, {"name": "qb", "type": "NAND", "inputs": ["Rn", "q"]}]
    path = make("srnand", ["Sn", "Rn"], gates, {"Q": "q", "QN": "qb"})
    out = run(path, [{"Sn": 0, "Rn": 1}, {"Sn": 1, "Rn": 1}, {"Sn": 1, "Rn": 0}, {"Sn": 1, "Rn": 1}])
    assert [o["Q"] for o in out] == ["1", "1", "0", "0"]


def test_gated_d_latch_is_transparent_only_while_enabled(make):
    gates = [
        {"name": "nd", "type": "NOT", "inputs": ["D"]},
        {"name": "s", "type": "NAND", "inputs": ["D", "E"]},
        {"name": "r", "type": "NAND", "inputs": ["nd", "E"]},
        {"name": "q", "type": "NAND", "inputs": ["s", "qb"]},
        {"name": "qb", "type": "NAND", "inputs": ["r", "q"]},
    ]
    path = make("gd", ["D", "E"], gates, {"Q": "q"})
    out = run(path, [{"E": 1, "D": 1}, {"E": 0}, {"D": 0}, {"E": 1}, {"E": 0}, {"D": 1}])
    assert [o["Q"] for o in out] == ["1", "1", "1", "0", "0", "0"]


def test_d_flip_flop_captures_on_rising_edge_only(make):
    path = ff_circuit(make, "D")
    out = run(path, [{"CK": 0, "D": 1}, {"CK": 1}, {"CK": 0, "D": 0}, {"D": 1}, {"CK": 1}], {"ff1": 0})
    assert [o["Q"] for o in out] == ["0", "1", "1", "1", "1"]
    out = run(path, [{"CK": 0, "D": 1}, {"CK": 1}, {"CK": 0}, {"D": 0}, {"CK": 1}], {"ff1": 0})
    assert [o["Q"] for o in out] == ["0", "1", "1", "1", "0"]


def test_negative_edge_flip_flop_captures_on_falling_edge(make):
    path = ff_circuit(make, "D", "NET")
    out = run(path, [{"CK": 1, "D": 1}, {"CK": 0}, {"D": 0}, {"CK": 1}], {"ff1": 0})
    assert [o["Q"] for o in out] == ["0", "1", "1", "1"]


def test_jk_flip_flop_truth_table(make):
    path = ff_circuit(make, "JK")
    seq = [(0, 0, None), (1, 0, 1), (0, 0, 1), (0, 1, 0), (1, 1, 1), (1, 1, 0)]  # J, K, expected Q after the edge
    steps = [{"CK": 0, "J": seq[0][0], "K": seq[0][1]}]
    expect = []
    for j, k, q in seq[1:]:
        steps += [{"J": j, "K": k}, {"CK": 1}, {"CK": 0}]
        expect.append(q)
    out = run(path, steps, {"ff1": 0})
    assert [out[3 * i + 2]["Q"] for i in range(len(expect))] == [str(q) for q in expect]


def test_t_flip_flop_toggles_when_t_is_high(make):
    path = ff_circuit(make, "T")
    steps = [{"CK": 0, "T": 1}, *edge("CK"), *edge("CK"), {"T": 0}, *edge("CK")]
    out = run(path, steps, {"ff1": 0})
    assert [out[i]["Q"] for i in (2, 4, 7)] == ["1", "0", "0"]


def test_preset_and_clear_are_active_low_and_asynchronous(make):
    path = make("pc", ["D", "PR", "CLR"], [], {"Q": "ff.Q"}, clocks=["CK"],
                flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK", "PR": "PR", "CLR": "CLR"}])
    out = run(path, [{"CK": 0, "D": 0, "PR": 1, "CLR": 1}, {"PR": 0}, {"PR": 1}, {"CLR": 0}, {"CLR": 1}], {"ff1": 0})
    assert [o["Q"] for o in out] == ["0", "1", "1", "0", "0"]


def test_ripple_counter_from_t_flip_flops_counts_up(make):
    """Two T flip-flops, the second clocked by Q-bar of the first (a 2-bit ripple up counter on falling-edge-style chaining)."""
    ffs = [{"name": "f0", "type": "T", "T": "one", "CLK": "CK"},
           {"name": "f1", "type": "T", "T": "one", "CLK": "f0.QN"}]
    path = make("ripple", ["one"], [], {"Q0": "f0.Q", "Q1": "f1.Q"}, clocks=["CK"], flipflops=ffs)
    steps = [{"CK": 0, "one": 1}]
    for _ in range(4):
        steps += edge("CK")
    out = run(path, steps, {"ff1": 0, "ff2": 0})
    counts = [int(out[1 + 2 * i]["Q0"]) + 2 * int(out[1 + 2 * i]["Q1"]) for i in range(4)]
    assert counts == [1, 2, 3, 0]


def test_unconnected_preset_makes_q_unknown_as_in_deeds(make):
    """Seen in DEEDS: with PR unconnected, CLR = 0 gives Q = 0, and Q is unknown once CLR = 1."""
    path = make("open", ["D", "CLR"], [], {"Q": "ff.Q"}, clocks=["CK"],
                flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK", "CLR": "CLR"}])
    steps = [{"CK": 0, "D": 1, "CLR": 0}, {"CLR": 1}, {"CK": 1}]
    assert [o["Q"] for o in run(path, steps)] == ["0", "0", "1"]  # create_circuit ties PR to 1
    c = Circuit(path)
    c.ff_net, connected = (lambda f, pin: None if pin == "pr" else connected(f, pin)), c.ff_net
    assert [e["outputs"]["Q"] for e in run_circuit(c, steps)] == [0, None, None]
