"""The version, tool list and bundle stay consistent across pyproject, manifest, server.json and the code."""
import json
import re
import zipfile
from pathlib import Path

import deeds_mcp

from test_server import EXPECTED

ROOT = Path(__file__).resolve().parent.parent


def pyproject_version():
    return re.search(r'^version\s*=\s*"(.*)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)


def test_versions_agree_everywhere():
    v = deeds_mcp.__version__
    assert pyproject_version() == v
    assert json.loads((ROOT / "mcpb/manifest.json").read_text())["version"] == v
    server = json.loads((ROOT / "server.json").read_text())
    assert server["version"] == v and server["packages"][0]["version"] == v
    assert f"## {v}" in (ROOT / "CHANGELOG.md").read_text()


def test_readme_carries_the_mcp_registry_name():
    name = json.loads((ROOT / "server.json").read_text())["name"]
    assert f"mcp-name: {name} " in (ROOT / "README.md").read_text(encoding="utf-8")


def test_manifest_lists_exactly_the_registered_tools():
    manifest = json.loads((ROOT / "mcpb/manifest.json").read_text())
    assert {t["name"] for t in manifest["tools"]} == EXPECTED
    assert manifest["server"]["type"] == "uv" and manifest["manifest_version"] == "0.4"


def test_built_bundle_contains_the_package_and_a_dependency_only_pyproject(tmp_path, monkeypatch):
    import runpy
    monkeypatch.chdir(ROOT)
    out = runpy.run_path(str(ROOT / "tools/build_mcpb.py"))["main"]()
    names = set(zipfile.ZipFile(out).namelist())
    assert {"manifest.json", "LICENSE", "pyproject.toml", "server/main.py", "src/deeds_mcp/server.py", "src/deeds_mcp/pbs.py"} <= names
    manifest = json.loads(zipfile.ZipFile(out).read("manifest.json"))
    assert {manifest["icon"], *manifest["screenshots"], "src/deeds_mcp/icon.png"} <= names
    pyproject = zipfile.ZipFile(out).read("pyproject.toml").decode()
    assert "build-system" not in pyproject and "mcp>=" in pyproject and "pillow" in pyproject
    assert not any(n.startswith(("tests/", "server/lib", "server/venv")) for n in names)
