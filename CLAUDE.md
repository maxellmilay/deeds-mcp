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
- Before giving a user a `.pbs` file, load it in DEEDS and check what it does, not only with our own simulator. Tools that
  write a file must return `file_checks()` (in `writer.py`). For a new kind of circuit, also run its animation in DEEDS
  (see "Automating the DEEDS window").
- Report unsupported parts as unsupported; do not guess their behaviour.
- Say which behaviour was measured in DEEDS and which is assumed (README, "Verification").
- A new tool needs a title and annotations (`READS`, `WRITES_NEW_FILE` or `RUNS_DEEDS` from `app.py`), an entry in
  `mcpb/manifest.json`, an entry in `EXPECTED` in `tests/test_server.py`, and a row in the README table.

## Gotchas

**Names.** The reader renames gates `g1, g2, ...` and flip-flops `ff1, ff2, ...` in placement order. `edit_circuit` and
`simulate(initial=...)` use those names, not the ones given to `create_circuit`, whose result maps between them
(`names_in_file`).

**Page size.** Files are written in the unstamped 1.036 format, which has no page field, so the server can only warn
(`summary()["page"]`). In DEEDS-saved 1.043 files, dword index 3 is the page (0 = A4 vertical, 2 = A3 horizontal) and
index 4 is the simulation speed. The user has to change the page in DEEDS (File > Work Area Setup) and Save As.

**Imports.** `evaluate`, `show` and `lib_def` live in `pbs.py` to avoid circular imports.

**Extension bundle.** It uses `server.type = "uv"`. The bundled `pyproject.toml` lists dependencies only, and the
`server/main.py` shim adds `../src` to `sys.path`. The shim must not have a PEP 723 header, which would make `uv run`
ignore that `pyproject.toml`. Do not ship `server/lib` or `server/venv`.

**Tests.** Gates take at most 4 inputs, so helpers must split wider ORs. The handshake test has to read each reply
before closing stdin, or it is flaky. `python -m deeds_mcp` subprocess tests need `src` on `PYTHONPATH`.

**Unconnected flip-flop pins.** DEEDS reads an unconnected `PR` or `CLR` as unknown, and then `Q` too. Opening a circuit
does not show this; only running the animation does.

**New parts.** A part code that our own reader accepts can still be wrong: XNOR was, up to 0.3.2. Load a file with every new
part in DEEDS (`-r`, below) before shipping it. To learn the code of DEEDS's XNOR, read a file saved in DEEDS that has one.

**DEEDS command line.** `DeedsDCS.exe -r <circuit>` writes `<circuit name>.txt` next to the circuit and exits. Adding an
output path makes it stop at an "Invalid filename" message box. `DeedsDCS.exe <circuit>` opens the window, which can be
captured with `PrintWindow` without touching the mouse or focus.

**Automating the DEEDS window.** DEEDS has no classic menu bar and refuses background clicks on its menus and status
bar. On the user's screen it must be brought to the front first, so do not do that without asking. Instead start it on its
own invisible desktop (`run_hidden` in `desktop.py` shows how; call `SetThreadDesktop` first in the driving thread). There
`PostMessageW` mouse messages to the smallest visible child window under a point work, and `PrintWindow` with flag 2
captures the window. At 1936 x 1048: the animation button is at (418, 74), the automatic clock button at (439, 997), and
a part at grid (x, y) has its icon at about (5x + 98, 5y + 164). With the automatic clock off, clicking a clock toggles it.

**Layout.** `layout.py` places and routes every new circuit; its docstring explains how. The reader takes connections from
stored links, not wire coordinates, so `tests/geometry.py` checks what is drawn: nets that touch, wires through parts,
overlapping parts and misplaced wire ends. Run it on anything that writes a circuit. A pin on the top, the bottom or the
"wrong" side of a part needs a `Pin.row`, the height at which its wire leaves (see `lib_node` in `writer.py`).

**Minimiser.** `qm.py` has no file access and is shared by `minimize` and `synthesize_fsm`. Its answers are proven minimal
unless `proven_minimal` is false, which happens for some dense functions of 8 variables.

## Roadmap

1. **Measure the assumed behaviour in DEEDS and add tests**: Cnt8, Univ8, the 2-4 decoder, the 2-1 multiplexer, UCnt4,
   terminal count with `Et` low, the register's clear, and unconnected inputs. Run the probe circuits from
   `tools/gen_lib.py` in DEEDS on an invisible desktop (see "Automating the DEEDS window"). Then update `LIB_TYPES`
   in `writer.py`, `LIB_BEHAVIOUR` in `pbs.py` and "Verification" in the README.
2. Ideas, not agreed: `edit_circuit` for circuits with flip-flops and library parts, Verilog for sequential circuits,
   splitting gates with more than 4 inputs in `create_circuit`, merging equivalent states, state diagrams.
