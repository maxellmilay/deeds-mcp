"""Draw the icon (an AND gate) and make the screenshots with the server's own tools.

    uv run python tools/make_images.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from deeds_mcp import analysis, render, writer  # noqa: E402


def icon(size: int) -> Image.Image:
    n = 2048  # drawn large, then scaled down for smooth edges
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=440, fill=(24, 58, 99))
    white, green, w = (255, 255, 255), (74, 222, 128), 120
    for y in (780, 1268):
        d.line([(270, y), (700, y)], fill=white, width=w)
        d.ellipse([210, y - 60, 330, y + 60], fill=white)
    d.line([(1480, 1024), (1700, 1024)], fill=green, width=w)
    d.ellipse([1620, 914, 1840, 1134], fill=green)
    d.rectangle([640, 524, 1010, 1524], fill=white)
    d.pieslice([510, 524, 1510, 1524], -90, 90, fill=white)
    return img.resize((size, size), Image.LANCZOS)


def screenshots(folder: Path) -> None:
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        gate = lambda name, kind, *ins: {"name": name, "type": kind, "inputs": list(ins)}
        writer.create_circuit(str(t / "adder.pbs"), ["A", "B", "Cin"],
                              [gate("x1", "XOR", "A", "B"), gate("s", "XOR", "x1", "Cin"), gate("a1", "AND", "A", "B"),
                               gate("a2", "AND", "x1", "Cin"), gate("c", "OR", "a1", "a2")], {"Sum": "s", "Cout": "c"})
        render.render_circuit(str(t / "adder.pbs"), str(t / "adder.svg"), str(t / "adder.png"))
        analysis.device_timing("JK_PET", {"J": [[0, 1], [6, 0], [10, 1]], "K": [[0, 0], [4, 1], [14, 0]],
                                          "CLK": [[k, k % 2] for k in range(18)]}, 18, str(t / "timing.png"), initial_q=0)
        for name, src in (("full-adder", "adder"), ("jk-flip-flop-timing", "timing")):
            Image.open(t / f"{src}.png").convert("RGB").save(folder / f"{name}.png", optimize=True)


if __name__ == "__main__":
    icon(512).save(ROOT / "mcpb" / "icon.png", optimize=True)
    icon(128).save(ROOT / "src" / "deeds_mcp" / "icon.png", optimize=True)
    screenshots(ROOT / "mcpb" / "screenshots")
