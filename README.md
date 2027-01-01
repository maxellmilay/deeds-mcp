# DEEDS MCP

<!-- mcp-name: io.github.maxellmilay/deeds-mcp -->

<img src="https://raw.githubusercontent.com/maxellmilay/deeds-mcp/main/mcpb/icon.png" alt="DEEDS MCP icon: an AND gate" width="96">

An MCP server that lets an AI assistant (Claude Desktop, Claude Code, or any MCP client) read, check, simulate,
draw and create circuits for **DEEDS (Deeds-DcS)**, the digital circuit simulator used in logic design courses.

DEEDS has no public source or automation interface. This server reads and writes the `.pbs` circuit files
directly and evaluates the logic with its own engine. Anything it does not recognise is reported as unsupported
rather than guessed. **It is an unofficial tool and is not affiliated with DEEDS or its authors.**

## What it can do

| Tool | What it does | Needs DEEDS installed? |
|---|---|---|
| `list_circuits` | List `.pbs` files under a folder | No |
| `read_circuit` | Inputs, outputs, gates, connections, notes, library parts | No |
| `check_circuit` | Find unconnected pins, shorted outputs, dangling wires, unsupported parts | No |
| `truth_table` | Truth table per output | No |
| `simulate` | Step through input values; supports flip-flops, clocks and the library parts listed below | No |
| `compare_circuits` | Check two circuits behave the same, matching inputs by name | No |
| `timing_diagram`, `run_test_sequence`, `device_timing` | DEEDS-style timing diagrams (PNG) | No |
| `render_circuit` | Draw a `.pbs` as an SVG (and PNG) schematic | No |
| `minimize` | Smallest SOP and POS of a function (up to 8 variables), Karnaugh map, and an optional AND-OR, OR-AND, NAND-only or NOR-only circuit | No |
| `synthesize_fsm` | Moore or Mealy state table to state codes, D/JK/T flip-flop equations and a finished, checked circuit | No |
| `export_verilog` | Verilog of the circuit, including flip-flops, latches, counters and registers | No |
| `create_circuit` | Create a circuit from gates, D/JK/T flip-flops, library parts, clocks, push-buttons, dip switches and test sequences; auto-placed and wired | No |
| `edit_circuit` | Change gates, flip-flops, library parts, inputs or outputs in a copy of a circuit that the server created | No |
| `set_test_sequence`, `rename_labels` | Write modified copies of a circuit | No |
| `open_in_deeds` | Open a circuit in the DEEDS window | **Yes (Windows)** |
| `deeds_report` | Run DEEDS's batch mode and return its component/authorship report | **Yes (Windows)** |
| `verify_in_deeds` | Test a circuit in the real DEEDS program, out of sight: opens it, flips the switches, steps the clock and compares every output with the simulator. Returns pass, fail or incomplete | **Yes (Windows)** |

Only the last three need DEEDS. Everything else works anywhere Python runs, with no DEEDS installation.

**Parts that can be read, drawn, simulated and created:**

- Inputs: switches, clocks, push-buttons (1 while held down) and dip switches with 4 or 8 switches. The switches of a dip
  switch `SW` are `SW.0` (the top one), `SW.1` and so on.
- Gates: NOT, buffer, and AND, NAND, OR, NOR, XOR and XNOR with 2, 3, 4, 5, 6 or 8 inputs (`create_circuit`
  builds wider ones from several gates); the fixed High Level and Low Level.
- Flip-flops and latches: D, JK, T (made from a JK), E, SR, SR-latch and D-latch.
- Counters: UCnt4, ECnt4, DCnt4, DCnt8, CntBCD, CntBQN (bi-quinary), Cnt4 and Cnt8.
- Registers: PiPo, PiSo, SiPo and Univ, with 4 or 8 bits.
- Decoders 2-4 to 5-32 and '138, encoder '147, multiplexers 2-1 to 32-1, demultiplexers 1-2 to 1-32.
- Arithmetic: half, full and 4-bit adder, 4-bit complementer, comparator and equality detector, 2x2 and 4x4 multiplier.

<details>
<summary>Names and pins of the 45 library parts, for <code>parts</code> in <code>create_circuit</code></summary>

| Part | Type | Inputs | Outputs |
|---|---|---|---|
| Up counter, 4-bit | `UCNT4` | Ck, CL | Q3..Q0, TC |
| Up counter with enable, 4-bit | `ECNT4` | Ck, CL, En | Q3..Q0, TC |
| Up/down counter with enable (UD: 1 = up) | `DCNT4`, `DCNT8` | Ck, CL, En, UD | Q3..Q0 or Q7..Q0, TC |
| Decade counter, BCD or bi-quinary | `BCD`, `BIQUINARY` | Ck, CL, Et | Q3..Q0, TC |
| Universal counter | `CNT4`, `CNT8` | Ck, CL, LD, UD, En, Et, P3..P0 or P7..P0 | Q3..Q0 or Q7..Q0, TC |
| Universal register (S1 S0: 00 hold, 01 right, 10 left, 11 load) | `UNIV4`, `UNIV8` | Ck, CL, S1, S0, InR, InL, P3..P0 or P7..P0 | Q3..Q0 or Q7..Q0 |
| Parallel in, parallel out register | `PIPO4`, `PIPO8` | Ck, CL, E, P3..P0 or P7..P0 | Q3..Q0 or Q7..Q0 |
| Parallel in, serial out register | `PISO4`, `PISO8` | Ck, CL, E, LD, P3..P0 or P7..P0 | Q0 |
| Serial in, parallel out register | `SIPO4`, `SIPO8` | Ck, CL, E, In | Q3..Q0 or Q7..Q0 |
| E flip-flop, rising or falling edge | `E_PET`, `E_NET` | Ck, D, E, PR, CL | Q, QN |
| SR flip-flop without a clock | `SR` | S, R, PR, CL | Q, QN |
| SR latch with enable | `SR_LATCH` | En, S, R, PR, CL | Q, QN |
| D latch | `D_LATCH` | En, D, PR, CL | Q, QN |
| Decoder | `DEC2_4`, `DEC3_8`, `DEC4_16`, `DEC5_32` | A0, A1, ..., EN | Y0, Y1, ... |
| '138 decoder (S1, S2 active low) | `DEC138` | A2..A0, S0, S1, S2 | Y0'..Y7' |
| '147 priority encoder (all pins active low) | `ENC147` | I1..I9 | Q3'..Q0' |
| Multiplexer | `MUX2_1`, `MUX4_1`, `MUX8_1`, `MUX16_1`, `MUX32_1` | I0, I1, ..., S0, S1, ... | Q |
| Demultiplexer | `DEMUX1_2`, `DEMUX1_4`, `DEMUX1_8`, `DEMUX1_16`, `DEMUX1_32` | IN, S0, S1, ... | Q0, Q1, ... |
| Half adder | `HALF_ADDER` | A, B | S, Co |
| Full adder | `FULL_ADDER` | A, B, Ci | S, Co |
| Adder, 4-bit (Ov: signed overflow) | `ADDER4` | A3..A0, B3..B0, Ci | S3..S0, Co, Ov |
| Complementer, 4-bit (Cpl: invert, Two: also add 1) | `COMPLEMENTER4` | D3..D0, Cpl, Two | C3..C0 |
| Comparator, 4-bit | `COMPARATOR4` | A3..A0, B3..B0 | LT, EQ, GT |
| Equality detector, 4-bit | `EQUALITY4` | A3..A0, B3..B0 | EQ |
| Multiplier, 2 x 2 bits | `MULTIPLIER2` | A1, A0, B1, B0 | M3..M0 |
| Multiplier, 4 x 4 bits (sA, sB: 1 = signed) | `MULTIPLIER4` | A3..A0, B3..B0, sA, sB | M7..M0 |

P3..P0 means P3, P2, P1 and P0. CL and PR are active low and act at once. Every input must be connected, except PR and CL of
the flip-flops and latches; use `HIGH` or `LOW` for a fixed level. Outputs are used as sources, for example `u1.Q3`. Gates
have the types `NOT`, `BUF`, `AND`, `NAND`, `OR`, `NOR`, `XOR` and `XNOR`. D, JK and T flip-flops go in `flipflops`.

</details>

LEDs, LED arrays and matrices, linear gauges, test points, and seven-segment and hexadecimal displays are recognised and ignored in simulation, because they drive nothing. **The other
DEEDS components are only recognised by name**: bus versions, 3-state buffers, memories, converters, timers and
the like. A circuit with one of them can be read and drawn, but not simulated or created.

![A full adder drawn by render_circuit](https://raw.githubusercontent.com/maxellmilay/deeds-mcp/main/mcpb/screenshots/full-adder.png)

## Verification: what is checked and what is assumed

- **Assumed, not checked against DEEDS:** what an unknown (`X`) input does to counters, registers, latches and the E flip-flop.
- **Measured in DEEDS:** what an unknown input does to decoders, multiplexers, demultiplexers and arithmetic parts, and that an
  unconnected flip-flop preset (`PR`) makes `Q` unknown as soon as the clear is released. `create_circuit` therefore connects
  an unused `PR` or `CLR` to High Level.
- **Every file the server writes is checked first:** it is loaded in DEEDS, out of sight, if DEEDS is installed
  (`opens_in_deeds`; takes about a second), and its wiring is checked (`wiring_problems`). Set the environment variable
  `DEEDS_CHECK=0` to skip the DEEDS part.
- **Run in DEEDS's animation and compared with the simulator** (`verify_in_deeds`): every gate kind and size, every part in the
  list above, push-buttons, dip switches, state machines with D, JK and T flip-flops, a 4-bit adder/subtractor and a ripple counter. Parts with many
  inputs were tried with a sample of the input combinations, not all. `DEEDS_LIVE=1 pytest tests/test_animate.py` repeats most
  of this.
- **Read from files saved by DEEDS:** the part code of each component and every pin position. Three large 32-bit PROMs are
  missing from the list of names.
- **Verilog of circuits with memory** was run in Icarus Verilog for 160 random circuits and compared with the simulator. An
  unknown enable, load or select input can give a known value in Verilog where the simulator says unknown.
- Simulation is zero-delay: no gate timing or glitches.
- The test suite builds circuits with the tools themselves (an adder/subtractor checked over all 512 input
  combinations, a BCD-to-7-segment decoder, latches and flip-flops) and needs no DEEDS installation.

## Prerequisites

Required:
- **Python 3.10 or newer**
- **[uv](https://docs.astral.sh/uv/)**, which runs the server and installs its dependencies (`mcp>=1.23,<2` and
  `pillow>=10`)
- An **MCP client**: Claude Desktop, Claude Code, or another client that supports stdio servers

Optional:
- **Windows with DEEDS installed**, for `open_in_deeds`, `deeds_report` and `verify_in_deeds`, and to check every new file (see
  [Verification](#verification-what-is-checked-and-what-is-assumed)). The default path is
  `C:\Program Files (x86)\DeedsSuite\DeedsDCS.exe`. If DEEDS is elsewhere, set the `DEEDS_EXE` environment variable.

Install uv (Windows PowerShell): `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
On macOS or Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`. Check with `uv --version`.

## Install

Pick one option.

### Option A: Claude Desktop extension (one click)

Download `deeds-mcp-<version>.mcpb` from the [latest release](https://github.com/maxellmilay/deeds-mcp/releases/latest). In Claude Desktop open
**Settings → Extensions**, drag the file onto the page and click **Install**. Start a new chat; the DEEDS tools
should be listed. If DEEDS is not in its default folder, set its path in the extension's settings.

### Option B: any MCP client, from the source folder

Clone or download [the repository](https://github.com/maxellmilay/deeds-mcp) first (for example to `C:\Tools\deeds-mcp`).

The command is `uv run --directory <this folder> deeds-mcp`. For Claude Desktop, add this to
`claude_desktop_config.json` (**Settings → Developer → Edit Config**), using your own path with doubled backslashes:

```json
{
  "mcpServers": {
    "deeds": {
      "command": "uv",
      "args": ["run", "--directory", "C:\\Tools\\deeds-mcp", "deeds-mcp"]
    }
  }
}
```

To point at a DEEDS install in another place, add `"env": { "DEEDS_EXE": "D:\\DeedsSuite\\DeedsDCS.exe" }`.
Restart Claude Desktop. For Claude Code:

```
claude mcp add deeds -- uv run --directory C:\Tools\deeds-mcp deeds-mcp
```

### Option C: any MCP client, from PyPI

```
uvx deeds-mcp
```

Use `"command": "uvx", "args": ["deeds-mcp"]` in a client config.

### Check it works

Ask your assistant: *"List the circuits in `C:\Users\<you>\Documents\DEEDS`"*. Or start the server by hand with
`uv run deeds-mcp`; it waits silently for an MCP client on standard input (Ctrl+C stops it).

## Using it with DEEDS

**Work area size.** DEEDS opens files on an A4 vertical page (about 400 × 567 grid units). Larger circuits are cut
off at the page edge. The page size is stored only in DEEDS's newer stamped file format, so this server cannot set
it. `create_circuit` reports the circuit size and warns when it will not fit, naming the smallest page that does. In
DEEDS choose **File → Work Area Setup**, pick the page, then Save As.

**Unstamped files.** `create_circuit` writes DEEDS file format 1.036, which predates DEEDS's authorship stamps, so a
generated file makes no authorship claim. The server never creates, alters or removes stamps. DEEDS converts and
stamps the file when you Save As. If you hand in graded work, check your course's rules on generated or
assistant-built files.

**Existing files are never overwritten.** Tools that write files always create a new file.

## Repository layout

```
src/deeds_mcp/
  pbs.py             .pbs format: part codes, library part pin maps, the Circuit reader
  sim.py             zero-delay simulation: gates, flip-flops, clocks, library parts
  common.py          shared helpers (waveform drawing, output-path checks, truth-table cones)
  analysis.py        tools: list/read/check/truth_table/simulate/timing diagrams/test sequences
  render.py          tool: schematic drawing (SVG/PNG)
  compare_export.py  tools: compare_circuits, export_verilog
  qm.py              exact two-level minimisation (Quine-McCluskey)
  minimize.py        tool: minimize, with the Karnaugh map drawing
  layout.py          places the parts and routes the wires of new circuits
  fsm.py             tool: synthesize_fsm
  writer.py          tools: create/edit/rename; the .pbs writer and the page-size check
  desktop.py         tools that need DEEDS on Windows: open_in_deeds, deeds_report
  animate.py         tool: verify_in_deeds
  app.py, server.py  the FastMCP app and the `deeds-mcp` entry point
tests/               pytest suite (no DEEDS install needed)
tools/               build_mcpb.py (Claude Desktop bundle), gen_lib.py (probe circuits for library parts),
                     make_images.py (icon and screenshots)
mcpb/                Claude Desktop extension manifest, icon and screenshots
docs/pbs-format.md   notes on the reverse-engineered .pbs format
server.json          MCP registry listing
```

## Development

```
uv run --extra dev pytest -q          # tests
uv build                              # wheel and sdist into dist/
python tools/build_mcpb.py            # Claude Desktop extension into dist/
```

Releasing: bump the version in `pyproject.toml`, `src/deeds_mcp/__init__.py`, `mcpb/manifest.json` and `server.json`
(a test checks they agree), add a `## <version>` section to `CHANGELOG.md`, then push a `v<version>` tag. The
release workflow publishes to PyPI (using trusted publishing) and attaches the `.mcpb` to a GitHub release. It then
publishes `server.json` to the MCP registry, logged in as this repository. The registry
checks that the `mcp-name` comment at the top of this README matches the name in `server.json`.

## Known limits

- DEEDS parts that are not in the list above are drawn as labelled boxes and reported as unsupported.
- `edit_circuit` only changes files that DEEDS has not saved yet, because DEEDS puts authorship stamps in the files it saves.
- Parts rotated by DEEDS (orientation 2 or 3) are drawn as plain boxes in schematics.
- Layouts are automatic. Very large circuits (more than about 40 switches, or hundreds of gates) need a larger work area.
- The `.pbs` format notes come from reverse engineering sample files. Other DEEDS versions may differ.

## License

[MIT](https://github.com/maxellmilay/deeds-mcp/blob/main/LICENSE)
