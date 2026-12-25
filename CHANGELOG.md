# Changelog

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
