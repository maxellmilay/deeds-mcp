# DEEDS MCP: notes for developers and Claude Code

MCP server (Python, FastMCP, stdio) that reads, simulates, renders and writes DEEDS `.pbs` circuit files. See
`README.md` for the tools and repository layout, and `docs/pbs-format.md` for the file format.

This repository is public. Do not commit personal paths, course files or other personal data.

## Commands

```
uv run --extra dev pytest -q         # tests; no DEEDS or course files needed
uv build                             # wheel and sdist
uv run python tools/build_mcpb.py    # Claude Desktop bundle into dist/
uv run python tools/make_images.py   # regenerate the icon and screenshots
```

## Releasing

1. Set the same version in `pyproject.toml`, `src/deeds_mcp/__init__.py`, `mcpb/manifest.json` and `server.json`
   (twice), and in the version assertion in `tests/test_server.py`. Add a `## x.y.z` section to `CHANGELOG.md`, then
   run `uv lock`. `tests/test_packaging.py` checks that the versions agree.
2. Merge to `main` with CI green, then push a `vx.y.z` tag. `release.yml` publishes to PyPI and creates the GitHub
   release. Do not create the release by hand: that workflow step fails if it already exists.
3. When the version is on PyPI, the owner runs `mcp-publisher publish` to update the MCP registry.

A PyPI version cannot be replaced, so never tag without the owner's approval.

## Rules to keep

- Tools never overwrite a file, and never create, alter or remove DEEDS authorship stamps.
- Report unsupported parts as unsupported; do not guess their behaviour.
- Say which behaviour was measured in DEEDS and which is assumed (README, "Verification").
- A new tool needs a title and annotations (`READS`, `WRITES_NEW_FILE` or `RUNS_DEEDS` from `app.py`), an entry in
  `mcpb/manifest.json`, an entry in `EXPECTED` in `tests/test_server.py`, and a row in the README table.

## Gotchas

**Names.** The reader renames gates `g1, g2, ...` and flip-flops `ff1, ff2, ...` in placement order. `edit_circuit` and
`simulate(initial=...)` use those names, not the ones given to `create_circuit`.

**Page size.** Files are written in the unstamped 1.036 format, which has no page field, so the server can only warn
(`summary()["page"]`). In DEEDS-saved 1.043 files, dword index 3 is the page (0 = A4 vertical, 2 = A3 horizontal) and
index 4 is the simulation speed. The user has to change the page in DEEDS (File > Work Area Setup) and Save As.

**Imports.** `evaluate`, `show` and `lib_def` live in `pbs.py` to avoid circular imports.

**Extension bundle.** It uses `server.type = "uv"`. The bundled `pyproject.toml` lists dependencies only, and the
`server/main.py` shim adds `../src` to `sys.path`. The shim must not have a PEP 723 header, which would make `uv run`
ignore that `pyproject.toml`. Do not ship `server/lib` or `server/venv`.

**Tests.** Gates take at most 4 inputs, so helpers must split wider ORs. The handshake test has to read each reply
before closing stdin, or it is flaky. `python -m deeds_mcp` subprocess tests need `src` on `PYTHONPATH`.

**DEEDS command line.** `DeedsDCS.exe -r <circuit>` writes `<circuit name>.txt` next to the circuit and exits. Adding an
output path makes it stop at an "Invalid filename" message box. `DeedsDCS.exe <circuit>` opens the window, which can be
captured with `PrintWindow` without touching the mouse or focus.

**Automating the DEEDS window.** DEEDS has no classic menu bar and refuses background clicks on its menus and status
bar. It must be brought to the front first. Ask before taking control of the user's screen, and release it when done.

## Roadmap

In this order; the reasons matter more than the version numbers.

1. **`minimize` (0.4.0, done).** The minimiser itself is `qm.py`, which has no file access so that FSM synthesis can use
   it for next-state and output equations.
2. **One compact layout engine (0.5.0).** Merge `layout` and `layout_seq` in `writer.py`, then compact, so that the
   4-bit adder/subtractor (about 598 x 544) fits A4 vertical (400 x 567).
   - The reader takes connections from stored links, not wire coordinates, so a read-back test cannot see nets that
     overlap on the page. Test the wire geometry too.
   - Gate names (`g1, g2, ...`) follow position, so compacting renumbers them. Return a map from the caller's names.
   - Design it for rows of pins on the top and bottom of a part; the current router only suits pins on the sides.
3. **Library parts in `create_circuit` (0.6.0).** Start with the measured ones (Cnt4, Univ4, 3-8 decoder, 4-1
   multiplexer); warn for the others. `tools/gen_lib.py` already writes probe circuits containing them. Also let
   `truth_table`, `compare_circuits` and `export_verilog` handle decoders and multiplexers.
4. **`synthesize_fsm` (0.7.0)**: Moore or Mealy state table to equations to circuit. Let the user choose whether unused
   states are don't-cares or go to reset. It needs a reset input, since flip-flops start unknown.
5. **Any time DEEDS is available: measure the assumed behaviour and add tests.** Cnt8, Univ8, the 2-4 decoder, the 2-1
   multiplexer, UCnt4, terminal count with `Et` low, the register's clear, and unconnected inputs.
