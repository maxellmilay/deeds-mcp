"""The MCP server exposes the documented tools, and the console script and module entry point exist."""
import asyncio
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

EXPECTED = {
    "check_circuit", "compare_circuits", "create_circuit", "deeds_report", "device_timing", "edit_circuit", "export_verilog",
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
    import pytest
    from deeds_mcp import desktop
    monkeypatch.setenv("DEEDS_EXE", str(tmp_path / "missing.exe"))
    f = tmp_path / "c.pbs"
    f.write_bytes(b"x")
    with pytest.raises(ValueError):
        desktop.open_in_deeds(str(f))


def test_deeds_report_runs_on_a_copy_and_leaves_no_file_behind(tmp_path, monkeypatch):
    from deeds_mcp import desktop
    f = tmp_path / "c.pbs"
    f.write_bytes(b"x")
    seen = []

    def fake_run(cmd, **kw):  # DEEDS takes only the circuit and writes <name>.txt next to it
        seen.append(cmd)
        Path(cmd[2]).with_suffix(".txt").write_text("report")

    monkeypatch.setattr(desktop, "deeds_exe", lambda: "deeds.exe")
    monkeypatch.setattr(desktop.subprocess, "run", fake_run)
    assert desktop.deeds_report(str(f)) == "report"
    assert seen[0][:2] == ["deeds.exe", "-r"] and len(seen[0]) == 3 and Path(seen[0][2]).parent != tmp_path
    assert [p.name for p in tmp_path.iterdir()] == ["c.pbs"]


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
