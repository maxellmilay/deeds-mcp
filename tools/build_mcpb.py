"""Build dist/deeds-mcp-<version>.mcpb for Claude Desktop.

A .mcpb is a zip with manifest.json at its root. This one uses the "uv" server type: Claude Desktop runs the server
with uv, which installs the dependencies named in the bundle's pyproject.toml. The bundle's pyproject has no build
backend on purpose, so uv only installs dependencies and does not try to build the package; server/main.py puts
the bundled src/ folder on the import path instead.

    python tools/build_mcpb.py
"""
from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHIM = '''"""Entry point for the Claude Desktop extension: run the bundled package."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from deeds_mcp.server import main  # noqa: E402

if __name__ == "__main__":
    main()
'''


def project_field(text: str, key: str) -> str:
    return re.search(rf'^{key}\s*=\s*"(.*)"', text, re.M).group(1)


def main() -> Path:
    pyproject = (ROOT / "pyproject.toml").read_text()
    version = project_field(pyproject, "version")
    manifest = json.loads((ROOT / "mcpb" / "manifest.json").read_text())
    if manifest["version"] != version:
        sys.exit(f"manifest.json version {manifest['version']} does not match pyproject.toml version {version}")
    deps = re.search(r"^dependencies\s*=\s*(\[.*\])", pyproject, re.M).group(1)
    requires = project_field(pyproject, "requires-python")
    bundle_pyproject = f'[project]\nname = "deeds-mcp-bundle"\nversion = "{version}"\nrequires-python = "{requires}"\ndependencies = {deps}\n'

    out = ROOT / "dist" / f"deeds-mcp-{version}.mcpb"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "mcpb" / "manifest.json", "manifest.json")
        z.writestr("pyproject.toml", bundle_pyproject)
        z.writestr("server/main.py", SHIM)
        z.write(ROOT / "README.md", "README.md")
        z.write(ROOT / "LICENSE", "LICENSE")
        for f in [ROOT / "mcpb" / "icon.png", *sorted((ROOT / "mcpb" / "screenshots").glob("*.png"))]:
            z.write(f, f.relative_to(ROOT / "mcpb").as_posix())
        z.write(ROOT / "src" / "deeds_mcp" / "icon.png", "src/deeds_mcp/icon.png")
        for f in sorted((ROOT / "src" / "deeds_mcp").rglob("*.py")):
            z.write(f, f.relative_to(ROOT).as_posix())
    print(out)
    return out


if __name__ == "__main__":
    main()
