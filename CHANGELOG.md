# Changelog

## 0.5.0

- New layout for created and edited circuits. They are much more compact and read left to right: a 4-bit
  adder/subtractor went from 598 x 544 grid units to 350 x 148, and a 16-bit adder now fits the default A4 page.
  Circuits that are too wide continue in a second row. Switches now always stand on the left.
- `create_circuit`, `edit_circuit` and `minimize` return `names_in_file`, which maps your gate and flip-flop names to
  the names the other tools use (`g1`, `ff1`, ...).

## 0.4.0

- New `minimize` tool: the smallest SOP and POS of a function of up to 8 variables, with don't-cares, from minterms,
  maxterms, a truth table or an existing circuit. It lists the prime implicants, draws the Karnaugh map (2 to 4
  variables) and can create the circuit with AND-OR, OR-AND, NAND-only or NOR-only gates.
- Fixed: `deeds_report` timed out, because DEEDS rejects the output path it was given.
- Fixed: `export_verilog` wrote `1'bx` for signals driven by library parts. It now reports that they are not supported.

## 0.3.2

- Added an icon, and screenshots for the Claude Desktop extension.
- The server now sends its version, icon, website and usage instructions. Every tool has a title and hints that say
  whether it only reads or writes a new file, so clients can ask for approval sensibly.
- Added links and settings to the extension manifest, the MCP registry listing and the PyPI page.
- Now needs `mcp` 1.23 or newer. Several older versions fail to start with current `pydantic` releases.

## 0.3.1

- `create_circuit` and `edit_circuit` report the circuit size and warn when it will not fit DEEDS's default A4 vertical
  work area, naming the smallest page that does (File > Work Area Setup).
- The code is now a package (`src/deeds_mcp/`) with a `deeds-mcp` console script, a test suite, a bundle build script
  and CI. Tool behaviour is unchanged: the new package gave identical results to the previous single-file server on
  353 calls over 50 circuits.
- Released under the MIT License.
- The Claude Desktop extension has a setting for the location of `DeedsDCS.exe`.

## 0.3.0

- Library parts (decoders 2-4 and 3-8, multiplexers 2-1 and 4-1, UCnt4, Cnt4/Cnt8 counters, Univ4/Univ8 registers):
  read, draw and simulate. Behaviour of Cnt4, Univ4, the 3-8 decoder and the 4-1 multiplexer was measured in DEEDS.
- `render_circuit`: SVG/PNG schematics of any `.pbs` file.

## 0.2.x

- Flip-flops (D, JK, T), clocks, saved test sequences and timing diagrams; `create_circuit` writes them.

## 0.1.x

- Read, check, simulate, compare and export circuits made of gates.
