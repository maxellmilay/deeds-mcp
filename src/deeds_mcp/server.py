"""Registers every tool on the shared FastMCP app and runs it over stdio."""
from __future__ import annotations

from . import analysis, animate, compare_export, desktop, fsm, minimize, render, writer  # noqa: F401  (importing registers the tools)
from .app import mcp


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
