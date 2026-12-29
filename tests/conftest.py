"""Shared helpers. Tests build their circuits with the tools themselves, so no DEEDS install or course files are needed."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
os.environ["DEEDS_CHECK"] = "0"  # the tests create many circuits and must not start DEEDS for each
sys.path.insert(0, str(ROOT / "tools"))  # gen_lib: probe circuits for library parts

from deeds_mcp import analysis, writer  # noqa: E402


@pytest.fixture
def make(tmp_path):
    """make(name, inputs, gates, outputs, **kw) -> path of a new circuit made by create_circuit."""
    def _make(name, inputs, gates, outputs, **kw):
        path = str(tmp_path / f"{name}.pbs")
        writer.create_circuit(path, inputs, gates, outputs, **kw)
        return path
    return _make


def run(path, steps, initial=None):
    """simulate() and return the outputs of each step."""
    return [s["outputs"] for s in analysis.simulate(path, steps, initial or {})]


def bits(outputs, prefix, n):
    """Read an n-bit bus such as S0..S3 (as strings '0'/'1') into an integer, or None if any bit is unknown."""
    vals = [outputs[f"{prefix}{i}"] for i in range(n)]
    return None if "X" in vals else sum(int(v) << i for i, v in enumerate(vals))


def edge(clock):
    """Steps that give a clock one rising edge followed by the falling edge."""
    return [{clock: 1}, {clock: 0}]
