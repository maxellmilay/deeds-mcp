"""The MCP server exposes the documented tools, and the console script and module entry point exist."""
import asyncio
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

EXPECTED = {
    "check_circuit", "verify_in_deeds", "compare_circuits", "create_circuit", "deeds_report", "device_timing", "edit_circuit", "export_verilog",
    "list_circuits", "minimize", "open_in_deeds", "read_circuit", "rename_labels", "render_circuit", "run_test_sequence",
    "set_test_sequence", "simulate", "synthesize_fsm", "timing_diagram", "truth_table",
}


def test_all_tools_are_registered_with_descriptions():
    from deeds_mcp import server
    tools = asyncio.run(server.mcp.list_tools())
    assert {t.name for t in tools} == EXPECTED
    assert all((t.description or "").strip() for t in tools)
    assert all(t.title and t.annotations and t.annotations.destructiveHint is False for t in tools)


def test_server_sends_its_version_icon_and_website():
    import base64
    from deeds_mcp import __version__, server
    options = server.mcp._mcp_server.create_initialization_options()
    assert options.server_version == __version__
    assert options.website_url and options.instructions
    assert base64.b64decode(options.icons[0].src.split(",", 1)[1]).startswith(b"\x89PNG")


def test_tools_that_need_deeds_fail_cleanly_without_it(tmp_path, monkeypatch):
    from deeds_mcp import desktop
    monkeypatch.setenv("DEEDS_EXE", str(tmp_path / "missing.exe"))
    f = tmp_path / "c.pbs"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        desktop.open_in_deeds(str(f))


@pytest.fixture
def fake_deeds(monkeypatch):
    """Replaces DEEDS. fake.loads says whether it accepts the circuit; fake.seen lists the circuits it was given."""
    from types import SimpleNamespace
    from deeds_mcp import desktop
    fake = SimpleNamespace(loads=True, seen=[])

    def run_hidden(command, seconds):  # DEEDS takes only the circuit and writes <name>.txt next to it
        exe, option, circuit = command.split(" ", 2)
        fake.seen.append(Path(circuit.strip('"')))
        assert (exe, option) == ("deeds.exe", "-r") and fake.seen[-1].is_file()
        if fake.loads:
            fake.seen[-1].with_suffix(".txt").write_text("report")
        return fake.loads

    monkeypatch.setattr(desktop, "deeds_exe", lambda: "deeds.exe")
    monkeypatch.setattr(desktop, "run_hidden", run_hidden)
    monkeypatch.setenv("DEEDS_CHECK", "1")
    return fake


def test_deeds_report_runs_on_a_copy_and_leaves_no_file_behind(tmp_path, fake_deeds):
    from deeds_mcp import desktop
    f = tmp_path / "c.pbs"
    f.write_bytes(b"x")
    assert desktop.deeds_report(str(f)) == "report"
    assert fake_deeds.seen[0].parent != tmp_path and [p.name for p in tmp_path.iterdir()] == ["c.pbs"]
    fake_deeds.loads = False
    with pytest.raises(ValueError, match="could not load"):
        desktop.deeds_report(str(f))


def test_every_written_file_is_loaded_in_deeds(tmp_path, fake_deeds, monkeypatch):
    from deeds_mcp import fsm, minimize, writer
    a, gate = str(tmp_path / "a.pbs"), [{"name": "g", "type": "AND", "inputs": ["A", "B"]}]
    states = [{"from": "S0", "in": "-", "to": "S1"}, {"from": "S1", "in": "-", "to": "S0"}]
    results = [writer.create_circuit(a, ["A", "B"], gate, {"Y": "g"}),
               writer.edit_circuit(a, str(tmp_path / "b.pbs")), writer.rename_labels(a, str(tmp_path / "c.pbs"), {"A": "K"}),
               fsm.synthesize_fsm(["S0", "S1"], states, ["E"], out_pbs=str(tmp_path / "d.pbs"))["circuit"],
               minimize.minimize(variables=["A", "B"], minterms=[3], out_pbs=str(tmp_path / "e.pbs"))["circuit"]]
    assert [r["opens_in_deeds"] for r in results] == [True] * 5 and [p.name for p in fake_deeds.seen] == [f"{n}.pbs" for n in "abcde"]
    assert [r["wiring_problems"] for r in results[:3]] == [[]] * 3
    fake_deeds.loads = False
    bad = writer.create_circuit(str(tmp_path / "f.pbs"), ["A", "B"], gate, {"Y": "g"})
    assert bad["opens_in_deeds"] is False and "do_not_use" in bad
    monkeypatch.setenv("DEEDS_CHECK", "0")
    assert "not checked" in writer.create_circuit(str(tmp_path / "h.pbs"), ["A", "B"], gate, {"Y": "g"})["opens_in_deeds"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_run_hidden_starts_and_stops_programs(tmp_path):
    from deeds_mcp.desktop import run_hidden
    out = tmp_path / "x.txt"
    assert run_hidden(f'"{sys.executable}" -c "open(r\'{out}\', \'w\').write(\'ok\')"', 30) and out.read_text() == "ok"
    assert not run_hidden(f'"{sys.executable}" -c "import time; time.sleep(60)"', 1)
    with pytest.raises(OSError):
        run_hidden(f'"{tmp_path / "missing.exe"}"', 1)


def test_entry_point_function_exists():
    server = importlib.import_module("deeds_mcp.server")
    assert callable(server.main)
    assert importlib.import_module("deeds_mcp").__version__ == "0.4.0"


def test_python_dash_m_starts_and_answers_an_mcp_request():
    src = str(Path(__file__).resolve().parent.parent / "src")
    env = {**os.environ, "PYTHONPATH": src + os.pathsep + os.environ.get("PYTHONPATH", "")}
    proc = subprocess.Popen([sys.executable, "-m", "deeds_mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True, env=env)

    def send(obj):
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def reply(msg_id):
        while True:                       # a hung server would be stopped by the pytest timeout / CI job limit
            line = proc.stdout.readline()
            assert line, "server exited before answering"
            msg = json.loads(line)
            if msg.get("id") == msg_id:
                return msg

    try:
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}})
        assert "serverInfo" in reply(1)["result"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert {t["name"] for t in reply(2)["result"]["tools"]} == EXPECTED
    finally:
        proc.kill()
        proc.wait()
