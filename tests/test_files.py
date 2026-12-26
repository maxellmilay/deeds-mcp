"""Writing, reading and editing .pbs files; the page-size check; refusing to overwrite."""
import struct

import pytest

from deeds_mcp import analysis, pbs, writer

from conftest import run
from helpers_circuits import adder_subtractor, bcd_to_7seg

AND = [{"name": "g", "type": "AND", "inputs": ["A", "B"]}]


def test_created_file_has_the_1_036_header_and_reads_back(make):
    path = make("t", ["A", "B"], AND, {"Y": "g"})
    data = open(path, "rb").read()
    assert data.startswith(b"\x1fd-DcS Circuit File (V= 1.036)\r\n")
    assert struct.unpack_from("<11I", data, 40)[:3] == (0, 5, 20)
    r = analysis.read_circuit(path)
    assert r["format_version"] == "1.036" and r["inputs"] == ["A", "B"]
    assert [o["name"] for o in r["outputs"]] == ["Y"] and r["warnings"] == []


def test_create_never_overwrites(make, tmp_path):
    path = make("t", ["A", "B"], AND, {"Y": "g"})
    with pytest.raises(ValueError):
        writer.create_circuit(path, ["A", "B"], AND, {"Y": "g"})


@pytest.mark.parametrize("gates, message", [
    ([{"name": "g", "type": "AND", "inputs": ["A", "B", "A", "B", "A"]}], "not supported"),   # 5 inputs
    ([{"name": "g", "type": "NOT", "inputs": ["A", "B"]}], "not supported"),
    ([{"name": "g", "type": "AND", "inputs": ["A", "nope"]}], "nknown"),
    ([{"name": "g", "type": "AND", "inputs": ["A", "B"]}, {"name": "g", "type": "OR", "inputs": ["A", "B"]}], "uplicate"),
])
def test_invalid_definitions_are_rejected(tmp_path, gates, message):
    with pytest.raises(ValueError, match=message):
        writer.create_circuit(str(tmp_path / "bad.pbs"), ["A", "B"], gates, {"Y": "g"})
    assert not (tmp_path / "bad.pbs").exists()


def test_check_circuit_reports_a_clean_circuit(make):
    inputs, gates, outputs = adder_subtractor()
    path = make("add", inputs, gates, outputs)
    r = analysis.check_circuit(path)
    assert r["ok"] is True and r["issues"] == []


def test_list_circuits_finds_pbs_files(make, tmp_path):
    make("one", ["A", "B"], AND, {"Y": "g"})
    make("two", ["A", "B"], AND, {"Y": "g"})
    names = sorted(x["path"].rsplit("\\", 1)[-1].rsplit("/", 1)[-1] for x in analysis.list_circuits(str(tmp_path)))
    assert names == ["one.pbs", "two.pbs"]


def test_page_fit_small_circuit_fits_default_page(make):
    path = make("small", ["A", "B"], AND, {"Y": "g"})
    fit = writer.page_fit(pbs.Circuit(path))
    assert fit["fits_default_a4_vertical"] is True and "warning" not in fit


def test_page_fit_warns_when_too_tall_and_names_the_page_that_fits(make, tmp_path):
    inputs = [f"I{k}" for k in range(45)]  # a column of 45 switches is taller than an A4 page
    gates = [{"name": f"g{k}", "type": "OR", "inputs": inputs[k:k + 3]} for k in range(0, 45, 3)]
    made = writer.create_circuit(str(tmp_path / "tall.pbs"), inputs, gates, {f"O{k}": f"g{k}" for k in range(0, 45, 3)})
    assert made["page"]["fits_default_a4_vertical"] is False
    assert made["page"]["smallest_work_area"] == "A3 vertical"
    assert "Work Area Setup" in made["page"]["warning"]


def test_bcd_decoder_fits_the_default_page(make):
    inputs, gates, outputs = bcd_to_7seg()
    path = make("bcd", inputs, gates, outputs)
    assert writer.page_fit(pbs.Circuit(path))["fits_default_a4_vertical"] is True


def test_edit_circuit_replaces_a_gate_and_keeps_the_original(make, tmp_path):
    path = make("t", ["A", "B"], AND, {"Y": "g"})
    new = str(tmp_path / "edited.pbs")
    # edit_circuit uses the gate names that read_circuit reports (g1, g2, ...)
    assert analysis.read_circuit(path)["gates"][0]["name"] == "g1"
    writer.edit_circuit(path, new, set_gates=[{"name": "g1", "type": "OR", "inputs": ["A", "B"]}])
    assert run(new, [{"A": 1, "B": 0}])[0]["Y"] == "1"
    assert run(path, [{"A": 1, "B": 0}])[0]["Y"] == "0"       # original untouched


def test_rename_labels_writes_a_copy(make, tmp_path):
    path = make("t", ["A", "B"], AND, {"Y": "g"})
    new = str(tmp_path / "renamed.pbs")
    writer.rename_labels(path, new, {"A": "X1", "Y": "OUT"})
    r = analysis.read_circuit(new)
    assert r["inputs"] == ["X1", "B"] and [o["name"] for o in r["outputs"]] == ["OUT"]
    assert run(new, [{"X1": 1, "B": 1}])[0]["OUT"] == "1"


def test_flip_flop_circuit_round_trips_with_clock_period_and_sequence(make):
    path = make("seq", ["D"], [], {"Q": "ff.Q"}, clocks=["CK"],
                flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK"}],
                sequences={"D": [300, 700]}, clock_period_ns=250)
    c = pbs.Circuit(path)
    assert [p.period_ns for p in c.clocks] == [250]
    assert next(i for i in c.inputs).seq[1] == [300000, 700000]      # stored in ps
