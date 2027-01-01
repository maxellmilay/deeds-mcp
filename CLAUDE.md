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
3. The `registry` job of `release.yml` then updates the MCP registry, logged in through GitHub (OIDC). If only that job
   fails, run it again on its own.

A PyPI version cannot be replaced, so never tag without the owner's approval.

## Rules to keep

- Tools never overwrite a file, and never create, alter or remove DEEDS authorship stamps.
- Before giving a user a `.pbs` file, load it in DEEDS and check what it does, not only with our own simulator. Tools that
  write a file must return `file_checks()` (in `writer.py`). For the file itself, run
  `verify_in_deeds`; after changing the writer, the simulator or `animate.py`, run `DEEDS_LIVE=1 pytest tests/test_animate.py`.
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

**Imports.** `evaluate`, `show` and `lib_def` live in `pbs.py` to avoid circular imports. `library.py` (pins, behaviour and
Verilog of library parts) and `catalog.py` (names of all components) import nothing from the package.

**Extension bundle.** It uses `server.type = "uv"`. The bundled `pyproject.toml` lists dependencies only, and the
`server/main.py` shim adds `../src` to `sys.path`. The shim must not have a PEP 723 header, which would make `uv run`
ignore that `pyproject.toml`. Do not ship `server/lib` or `server/venv`.

**Tests.** The handshake test has to read each reply
before closing stdin, or it is flaky. `python -m deeds_mcp` subprocess tests need `src` on `PYTHONPATH`.

**Unconnected flip-flop pins.** DEEDS reads an unconnected `PR` or `CLR` as unknown, and then `Q` too. Opening a circuit
does not show this; only running the animation does.

**New parts.** A part code that our own reader accepts can still be wrong: XNOR was, up to 0.3.2. Learn codes and pins from DEEDS:
place the part from its menu on the invisible desktop, draw a wire from each pin, save, and read the file (DEEDS does not save
in Temp folders). Then add it to `library.py`; `test_live_library_part` compares it with DEEDS. In links, input pins must have
flag 4, or DEEDS takes them for outputs.

**Warnings in DEEDS.** An unknown signal at some parts opens a list of warnings that shrinks the drawing area. `animate.py`
makes the window larger again.

**DEEDS command line.** `DeedsDCS.exe -r <circuit>` writes `<circuit name>.txt` next to the circuit and exits. Adding an
output path makes it stop at an "Invalid filename" message box. `DeedsDCS.exe <circuit>` opens the window, which can be
captured with `PrintWindow` without touching the mouse or focus.

**Automating the DEEDS window.** DEEDS has no classic menu bar and refuses background clicks on its menus and status
bar. On the user's screen it must be brought to the front first, so do not do that without asking. `animate.py` starts it on its
own invisible desktop instead, where posted mouse messages work. `PrintWindow` with flag 0 also draws what lies beyond the
edge of the screen; flag 2 does not. The automatic clock must be off, so that clicking a clock toggles it.

**Layout.** `layout.py` places and routes every new circuit; its docstring explains how. The reader takes connections from
stored links, not wire coordinates, so `tests/geometry.py` checks what is drawn: nets that touch, wires through parts,
overlapping parts and misplaced wire ends. Run it on anything that writes a circuit. A pin on the top, the bottom or the
"wrong" side of a part needs a `Pin.row`, the height at which its wire leaves (see `lib_node` in `writer.py`).

**Gate sizes.** DEEDS has gates with 2, 3, 4, 5, 6 and 8 inputs, not 7. `split_wide` in `writer.py` builds the others for
`create_circuit` and `edit_circuit`; `layout()` itself refuses them.

**Dip switches.** The reader turns each switch of a dip switch into an input (`SW.0`, ...) with an id just above that of the
part, so the rest of the code sees plain inputs. `Circuit.dips` has the parts themselves. A push-button is an ordinary input
of kind `BUTTON`; `animate.py` holds the mouse button down on it while its value is 1. If something else is clicked meanwhile, DEEDS
keeps it at 1 and ignores the release, so it is pressed again before it is let go. DEEDS also ignores a release that comes right
after the press (a quick click leaves the button at 1; 20 ms is long enough).

**Verilog with memory.** Compare `export_verilog` with a real Verilog simulator after changing it (Icarus runs in WSL).
Change one input at a time: latches react to the order of changes.

**Minimiser.** `qm.py` has no file access and is shared by `minimize` and `synthesize_fsm`. Its answers are proven minimal
unless `proven_minimal` is false, which happens for some dense functions of 8 variables.

## Roadmap

1. Parts that are only recognised by name so far: bus versions (they need bus wires), 3-state buffers (they need a high-impedance
   value), memories.
2. Ideas, not agreed: merging equivalent states, state diagrams.
