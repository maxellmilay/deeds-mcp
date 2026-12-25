import pytest

from deeds_mcp import analysis, render

from helpers_circuits import adder_subtractor, bcd_to_7seg


def test_render_draws_every_part_and_never_overwrites(make, tmp_path):
    inputs, gates, outputs = bcd_to_7seg()
    path = make("bcd", inputs, gates, outputs)
    svg = str(tmp_path / "bcd.svg")
    r = render.render_circuit(path, svg, str(tmp_path / "bcd.png"))
    assert r["unsupported_drawn_as_boxes"] == [] and r["parts_drawn"] > 50
    text = open(svg).read()
    assert text.lstrip().startswith("<") and "svg" in text
    assert (tmp_path / "bcd.png").stat().st_size > 1000
    with pytest.raises(ValueError):
        render.render_circuit(path, svg)


def test_render_handles_flip_flops_and_clocks(make, tmp_path):
    path = make("ff", ["D"], [], {"Q": "ff.Q"}, clocks=["CK"], flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK"}])
    r = render.render_circuit(path, str(tmp_path / "ff.svg"))
    assert r["unsupported_drawn_as_boxes"] == []


def test_timing_diagram_png_is_written_once(make, tmp_path):
    path = make("ff", ["D"], [], {"Q": "ff.Q"}, clocks=["CK"], flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK"}])
    png = str(tmp_path / "t.png")
    steps = [{"CK": 0, "D": 1}, {"CK": 1}, {"CK": 0}, {"D": 0}, {"CK": 1}]
    r = analysis.timing_diagram(path, steps, png, {"ff1": 0})
    assert (tmp_path / "t.png").stat().st_size > 1000 and r["created"] == png
    with pytest.raises(ValueError):
        analysis.timing_diagram(path, steps, png, {"ff1": 0})


def test_run_test_sequence_uses_the_saved_sequence(make, tmp_path):
    path = make("ff", ["D"], [], {"Q": "ff.Q"}, clocks=["CK"],
                flipflops=[{"name": "ff", "type": "D", "D": "D", "CLK": "CK"}], sequences={"D": [150, 400]})
    r = analysis.run_test_sequence(path, str(tmp_path / "run.png"), initial={"ff1": 0})
    assert (tmp_path / "run.png").exists() and r


def test_device_timing_without_a_file(tmp_path):
    png = str(tmp_path / "dev.png")
    analysis.device_timing("D_PET", {"D": [[0, 0], [50, 1]], "CLK": [[0, 0], [100, 1], [200, 0]]}, 400, png, initial_q=0)
    assert (tmp_path / "dev.png").stat().st_size > 1000


def test_render_of_the_adder_reports_its_size(make, tmp_path):
    inputs, gates, outputs = adder_subtractor()
    path = make("add", inputs, gates, outputs)
    r = render.render_circuit(path, str(tmp_path / "a.svg"))
    assert r["size_units"][0] > 400                              # wider than an A4 page, hence the page warning
