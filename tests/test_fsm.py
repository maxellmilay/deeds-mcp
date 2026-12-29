"""synthesize_fsm: the circuits behave like the state table, checked here by separate simulations."""
import random

import pytest

from conftest import run
from deeds_mcp import analysis
from deeds_mcp.fsm import synthesize_fsm
from deeds_mcp.pbs import Circuit
from geometry import problems

DETECT_1011 = [("S0", "0", "S0", "0"), ("S0", "1", "S1", "0"), ("S1", "0", "S2", "0"), ("S1", "1", "S1", "0"),
               ("S2", "0", "S0", "0"), ("S2", "1", "S3", "0"), ("S3", "0", "S2", "0"), ("S3", "1", "S1", "1")]
DETECTOR = dict(states=["S0", "S1", "S2", "S3"], inputs=["X"], outputs=["Z"],
                transitions=[dict(zip(("from", "in", "to", "out"), t)) for t in DETECT_1011])


def clocked(path, words, active=1):
    """Reset, then apply one input assignment per clock cycle. Returns the outputs just before each active edge."""
    steps = [{**words[0], "nRESET": 0, "CLK": 1 - active}, {"nRESET": 1}]
    for w in words:
        steps += [{**w, "CLK": 1 - active}, {"CLK": active}]
    return run(path, steps)[2::2]


@pytest.mark.parametrize("flipflop", ["D", "JK", "T"])
@pytest.mark.parametrize("style", ["AND_OR", "NAND"])
@pytest.mark.parametrize("encoding, edge", [("BINARY", "PET"), ("GRAY", "NET"), ("ONE_HOT", "PET")])
def test_1011_detector(tmp_path, flipflop, style, encoding, edge):
    f = str(tmp_path / "d.pbs")
    synthesize_fsm(**DETECTOR, flipflop=flipflop, style=style, encoding=encoding, edge=edge, out_pbs=f)
    assert problems(f) == [] and analysis.check_circuit(f)["ok"]
    if style == "NAND":
        assert {g.kind for g in Circuit(f).gates} == {"NAND"} and [u.name for u in Circuit(f).levels] == ["HIGH"]  # HIGH holds the unused PR pins
    stream = "1011011" + "".join(random.Random(3).choice("01") for _ in range(40)) + "1011"
    out = clocked(f, [{"X": int(b)} for b in stream], int(edge == "PET"))
    assert [o["Z"] for o in out] == ["1" if stream[:k + 1].endswith("1011") else "0" for k in range(len(stream))]


@pytest.mark.parametrize("reset_state", DETECTOR["states"])
def test_no_flip_flop_pin_is_left_unconnected(tmp_path, reset_state):
    """DEEDS reads an unconnected PR or CLR as unknown, and every output of the machine with it."""
    f = str(tmp_path / "d.pbs")
    synthesize_fsm(**DETECTOR, flipflop="JK", reset_state=reset_state, out_pbs=f)
    c = Circuit(f)
    assert all(c.ff_net(ff, pin) is not None for ff in c.ffs for pin in ("j", "k", "clk", "pr", "clr"))


def test_textbook_equations():
    r = synthesize_fsm(**DETECTOR)
    assert r["machine"] == "Mealy" and r["codes"] == {"S0": "00", "S1": "01", "S2": "10", "S3": "11"}
    assert r["output_equations"] == {"Z": "Q1·Q0·X"}
    assert r["flip_flop_equations"]["D0"] == "X"
    assert set(r["flip_flop_equations"]["D1"].split(" + ")) == {"Q0·X'", "Q1·Q0'·X"}


def mod_6(**kw):
    """Moore counter with an enable; two of the eight codes are unused."""
    s = [f"C{k}" for k in range(6)]
    return synthesize_fsm(s, [{"from": a, "in": "0", "to": a} for a in s] + [{"from": a, "in": "1", "to": s[(k + 1) % 6]} for k, a in enumerate(s)],
                          inputs=["EN"], outputs=["LAST"], state_outputs={a: str(int(a == "C5")) for a in s}, **kw)


@pytest.mark.parametrize("flipflop", ["D", "JK", "T"])
def test_moore_counter_and_unused_states_return_to_reset(tmp_path, flipflop):
    f = str(tmp_path / "c.pbs")
    r = mod_6(flipflop=flipflop, unused_states="RESET", reset_state="C2", out_pbs=f)
    assert r["machine"] == "Moore" and r["unused_codes"] == ["110", "111"]
    out = clocked(f, [{"EN": 1}] * 8)
    assert [int(o["Q2"] + o["Q1"] + o["Q0"], 2) for o in out] == [2, 3, 4, 5, 0, 1, 2, 3]
    assert [o["LAST"] for o in out] == list("00010000")
    names = r["circuit"]["names_in_file"]
    for code in ("110", "111"):
        start = {names[q]: int(b) for q, b in zip(("Q2", "Q1", "Q0"), code)}
        end = run(f, [{"nRESET": 1, "EN": 1, "CLK": 0}, {"CLK": 1}], start)[-1]
        assert (end["Q2"], end["Q1"], end["Q0"]) == ("0", "1", "0")


def test_random_machines(tmp_path):
    """The tool simulates each written circuit against its table and raises an error if they differ."""
    rnd = random.Random(11)
    for k in range(25):
        states = [f"S{i}" for i in range(rnd.randint(1, 7))]
        inputs, outputs = [f"I{i}" for i in range(rnd.randint(0, 2))], [f"O{i}" for i in range(rnd.randint(0, 2))]
        pick = lambda n: "".join(rnd.choice("01-") for _ in range(n))
        moore = bool(outputs) and rnd.random() < 0.5
        table = [{"from": s, "in": f"{v:0{len(inputs)}b}" if inputs else "", "to": rnd.choice(states), **({} if moore else {"out": pick(len(outputs))})}
                 for s in states for v in range(1 << len(inputs))]
        f = str(tmp_path / f"{k}.pbs")
        r = synthesize_fsm(states, table, inputs, outputs, state_outputs={s: pick(len(outputs)) for s in states} if moore else {},
                           flipflop=rnd.choice(["D", "JK", "T"]), encoding=rnd.choice(["BINARY", "GRAY"]), reset_state=rnd.choice(states),
                           unused_states=rnd.choice(["RESET", "DONT_CARE"]), style=rnd.choice(["AND_OR", "NAND"]), out_pbs=f)
        assert "every one matches" in r["circuit"]["verified"] and problems(f) == []


@pytest.mark.parametrize("change, message", [
    (dict(transitions=DETECTOR["transitions"][:-1]), "No transition given for state S3 with input 1"),
    (dict(transitions=DETECTOR["transitions"] + [{"from": "S0", "in": "-", "to": "S3", "out": "0"}]), "contradicts"),
    (dict(transitions=[{"from": "S0", "in": "1", "to": "S9", "out": "0"}]), "unknown state"),
    (dict(inputs=["Q0"]), "different names"), (dict(flipflop="SR"), "D, JK or T"), (dict(codes={"S0": "0"}), "every state"),
    (dict(state_outputs={s: "0" for s in DETECTOR["states"]}), "not both"), (dict(reset_state="S7"), "Unknown reset state"),
])
def test_bad_tables_are_rejected(change, message):
    with pytest.raises(ValueError, match=message):
        synthesize_fsm(**(DETECTOR | change))
