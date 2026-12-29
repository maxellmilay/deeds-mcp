"""verify_in_deeds. The live tests run the real DEEDS program out of sight: set DEEDS_LIVE=1 to include them."""
import contextlib
import os
import random

import pytest
from PIL import Image, ImageDraw

from deeds_mcp import animate, writer
from deeds_mcp.fsm import synthesize_fsm
from deeds_mcp.library import LIB, LIB_TYPES
from deeds_mcp.pbs import Circuit
from deeds_mcp.sim import run_circuit
from test_fsm import DETECTOR

AND = (["A", "B"], [{"name": "g", "type": "AND", "inputs": ["A", "B"]}], {"Y": "g"})


@pytest.fixture
def deeds(monkeypatch):
    """Replaces DEEDS: deeds["play"](steps, expected) gives the outputs it would show."""
    fake = {"report": "ok", "play": lambda steps, expected: expected}

    @contextlib.contextmanager
    def process(command):
        yield 0, 0, None

    monkeypatch.setattr(animate, "deeds_exe", lambda: "deeds.exe")
    monkeypatch.setattr(animate, "batch_report", lambda *a: fake["report"])
    monkeypatch.setattr(animate, "hidden_process", process)
    monkeypatch.setattr(animate, "Window", lambda *a: None)
    monkeypatch.setattr(animate, "play", lambda w, c, steps, expected, seconds, png: (fake["play"](steps, expected), fake.get("warned", False)))
    return fake


def test_agreement_is_a_pass_and_a_difference_is_a_fail(make, deeds):
    f = make("and", *AND)
    r = animate.verify_in_deeds(f)
    assert r["verdict"] == "pass" and r["steps_run"] == 4 and [o["outputs"]["Y"] for o in r["deeds_outputs"]] == list("00001")
    deeds["play"] = lambda steps, expected: expected[:-1] + [{"Y": "0"}]
    r = animate.verify_in_deeds(f)
    assert r["verdict"] == "fail" and r["mismatches"] == [{"step": 4, "applied": {"A": 1, "B": 1}, "deeds": {"Y": "0"}, "simulator": {"Y": "1"}}]
    deeds["play"] = lambda steps, expected: expected[:2]
    assert animate.verify_in_deeds(f)["verdict"] == "incomplete"


def test_refusals_and_failures_are_never_a_pass(make, deeds):
    f = make("and", *AND)

    def stop(error):
        def play(steps, expected):
            raise error
        return play

    deeds["play"] = stop(animate.Refused("refuses"))
    assert animate.verify_in_deeds(f)["verdict"] == "fail"
    deeds["play"] = stop(ValueError("no window"))
    r = animate.verify_in_deeds(f)
    assert r["verdict"] == "incomplete" and "no window" in r["why"]
    deeds["report"] = None
    r = animate.verify_in_deeds(f)
    assert r["verdict"] == "fail" and r["opens_in_deeds"] is False


def test_bad_steps_are_rejected(make, deeds):
    f = make("and", *AND)
    for steps in ([{"C": 1}], [{"A": 2}], [{"A": 1}] * 201):
        with pytest.raises(ValueError):
            animate.verify_in_deeds(f, steps)


def test_a_warning_from_deeds_is_reported(make, deeds):
    f = make("and", *AND)
    assert "deeds_warning" not in animate.verify_in_deeds(f)
    deeds["warned"] = True
    assert "invalid input" in animate.verify_in_deeds(f)["deeds_warning"]


def test_default_steps_release_the_reset_and_run_the_clock(tmp_path):
    f = str(tmp_path / "d.pbs")
    synthesize_fsm(**DETECTOR, out_pbs=f)
    steps = animate.default_steps(Circuit(f))
    assert steps[0] == {"X": 0, "nRESET": 0} and steps[1] == {"nRESET": 1}
    assert sum(s == {"CLK": 1} for s in steps) == 16 and all("nRESET" not in s or len(s) == 1 for s in steps[1:])


def test_digits_are_recognised():
    def box(draw_on):
        im = Image.new("RGB", (40, 40), (255, 255, 230))
        draw_on(ImageDraw.Draw(im))
        return animate.digit(im, 20, 20)
    blue = (0, 0, 255)
    assert box(lambda d: d.rounded_rectangle((14, 12, 26, 28), 3, outline=blue, width=4)) == "0"
    assert box(lambda d: d.rectangle((18, 12, 21, 28), fill=blue)) == "1"
    assert box(lambda d: (d.rectangle((14, 20, 18, 21), fill=(255, 150, 150)), d.rectangle((22, 20, 26, 21), fill=(255, 150, 150)))) == "X"
    assert box(lambda d: None) == "?"


def part_alone(make, kind):
    """A circuit with one library part, a switch on each input pin and an output on each output pin."""
    pins = [(nm, d) for nm, _, _, d in LIB[LIB_TYPES[kind]][4].values()]
    label = {nm: "".join(ch for ch in nm if ch.isalnum()) for nm, _ in pins}
    ins, clocks = [nm for nm, d in pins if d == "in" and nm != "Ck"], ["CLK"] if any(nm == "Ck" for nm, _ in pins) else []
    return make(kind, [label[n] for n in ins], [], {f"o{label[n]}": f"u.{n}" for n, d in pins if d == "out"}, clocks=clocks,
                parts=[{"name": "u", "type": kind, "pins": {**{n: label[n] for n in ins}, **({"Ck": "CLK"} if clocks else {})}}])


live = pytest.mark.skipif(os.environ.get("DEEDS_LIVE") != "1", reason="set DEEDS_LIVE=1 to run the real DEEDS program")


@live
@pytest.mark.parametrize("flipflop", ["D", "JK", "T"])
def test_live_state_machine(tmp_path, flipflop):
    f = str(tmp_path / "m.pbs")
    synthesize_fsm(**DETECTOR, flipflop=flipflop, style="NAND" if flipflop == "T" else "AND_OR", out_pbs=f)
    r = animate.verify_in_deeds(f)
    assert r["verdict"] == "pass", r


@live
@pytest.mark.parametrize("kind", ["AND", "NAND", "OR", "NOR", "XOR", "XNOR"])
def test_live_every_gate(make, kind):
    gates = [{"name": f"{kind}{n}", "type": kind, "inputs": list("ABCDEFGH")[:n]} for n in (2, 3, 4, 5, 6, 8)]
    gates += [{"name": "NOT1", "type": "NOT", "inputs": ["A"]}, {"name": "BUF1", "type": "BUF", "inputs": ["A"]}]
    outputs = {g["name"]: g["name"] for g in gates} | {"one": "HIGH", "zero": "LOW"}
    steps = [{x: int(x != y) for x in "ABCDEFGH"} for y in "ABCDEFGH"] + [{x: 1 for x in "ABCDEFGH"}] + [{x: int(x == y) for x in "ABCDEFGH"} for y in "ABCDEFGH"]
    r = animate.verify_in_deeds(make("gates", list("ABCDEFGH"), gates, outputs), steps)
    assert r["verdict"] == "pass" and r["steps_run"] == 17, r


@live
@pytest.mark.parametrize("kind", sorted(LIB_TYPES))
def test_live_library_part(make, kind):
    r = animate.verify_in_deeds(part_alone(make, kind), max_seconds=90)
    assert r["verdict"] == "pass", r


def counting(kind):
    """Count to the end, then change the enable pin there."""
    en = "En" if kind in ("ECNT4", "DCNT4") else "Et"
    more = {"DCNT4": {"UD": 1}, "CNT4": {"UD": 1, "En": 1}}.get(kind, {})
    steps = [{"CL": 0, en: 1, **more}, {"CL": 1}] + [{"CLK": 1}, {"CLK": 0}] * (9 if kind in ("BCD", "BIQUINARY") else 15)
    return steps + [{en: 0}, {"CLK": 1}, {"CLK": 0}, {en: 1}, {"CLK": 1}, {"CLK": 0}] + ([{"UD": 0}, {en: 0}, {en: 1}, {"CLK": 1}] if more else [])


PISO = [{"CL": 0, "E": 0, "LD": 1, "P3": 1, "P2": 0, "P1": 1, "P0": 1}, {"CL": 1}, {"CLK": 1}, {"CLK": 0}, {"LD": 0}, {"CLK": 1}, {"CLK": 0}, {"E": 1}] + [{"CLK": 1}, {"CLK": 0}] * 5


@live
@pytest.mark.parametrize("kind, steps", [(k, counting(k)) for k in ("ECNT4", "DCNT4", "CNT4", "BCD", "BIQUINARY")] + [("PISO4", PISO)])
def test_live_chosen_steps(make, kind, steps):
    r = animate.verify_in_deeds(part_alone(make, kind), steps, max_seconds=90)
    assert r["verdict"] == "pass", r


@live
@pytest.mark.parametrize("kind, pin", [("ADDER4", "B1"), ("COMPLEMENTER4", "D1"), ("COMPARATOR4", "B3"), ("EQUALITY4", "A1"), ("MULTIPLIER4", "A0"),
                                       ("ENC147", "I5'"), ("MUX4_1", "S0"), ("DEMUX1_4", "S0"), ("DEC138", "S0"), ("DEC2_4", "A0")])
def test_live_unknown_input(make, kind, pin):
    """One input comes from a flip-flop that was never clocked. Unknown outputs make the verdict incomplete, but nothing may differ."""
    pins = [(nm, d) for nm, _, _, d in LIB[LIB_TYPES[kind]][4].values()]
    label = {nm: "".join(ch for ch in nm if ch.isalnum()) for nm, _ in pins}
    ins = [nm for nm, d in pins if d == "in"]
    switches = [label[n] for n in ins if n != pin]
    f = make(kind, switches, [], {f"o{label[n]}": f"u.{n}" for n, d in pins if d == "out"}, clocks=["CLK"],
             flipflops=[{"name": "f", "type": "D", "D": "LOW", "CLK": "CLK"}],
             parts=[{"name": "u", "type": kind, "pins": {n: "f.Q" if n == pin else label[n] for n in ins}}])
    rnd = random.Random(kind)
    steps = [{s: rnd.getrandbits(1) for s in switches} for _ in range(10)]
    r = animate.verify_in_deeds(f, steps, max_seconds=90)
    simulated = [{k: "X" if v is None else str(v) for k, v in e["outputs"].items()} for e in run_circuit(Circuit(f), [{s: 0 for s in switches}, *steps])]
    assert [row["outputs"] for row in r["deeds_outputs"]] == simulated
