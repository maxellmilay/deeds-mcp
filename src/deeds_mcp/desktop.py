"""Tools that need the DEEDS program on Windows."""
from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

from .app import RUNS_DEEDS, mcp


def deeds_exe() -> str:
    if sys.platform != "win32":
        raise ValueError("This tool needs Windows with DEEDS installed.")
    exe = os.environ.get("DEEDS_EXE", r"C:\Program Files (x86)\DeedsSuite\DeedsDCS.exe")
    if not Path(exe).is_file():
        raise ValueError(f"DeedsDCS.exe not found at {exe}. Set the DEEDS_EXE environment variable.")
    return exe


def circuit_file(path: str) -> str:
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() not in (".pbs", ".cbe") or not p.is_file():
        raise ValueError("Expected an existing .pbs or .cbe file")
    return str(p)


@mcp.tool(title="Open in DEEDS", annotations=RUNS_DEEDS)
def open_in_deeds(path: str) -> str:
    """Open a circuit in the DEEDS window on this computer (Windows)."""
    exe, target = deeds_exe(), circuit_file(path)
    subprocess.Popen([exe, target], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Asked DEEDS to open {target}"


@mcp.tool(title="DEEDS report", annotations=RUNS_DEEDS)
def deeds_report(path: str) -> str:
    """Run DEEDS's documented batch mode (-r) and return its component/authorship report (Windows)."""
    exe, target = deeds_exe(), circuit_file(path)
    with tempfile.TemporaryDirectory() as tmp:
        # DEEDS writes <circuit name>.txt next to the circuit and rejects an output path, so give it a copy.
        copy = Path(shutil.copy(target, tmp))
        out = copy.with_suffix(".txt")
        try:
            subprocess.run([exe, "-r", str(copy)], timeout=30, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise ValueError("DEEDS did not finish the report; it may have been showing an error message.") from None
        if not out.is_file():
            raise ValueError("DEEDS did not produce a report.")
        text = out.read_bytes().decode("utf-8", "replace")
    return text[:60000]
