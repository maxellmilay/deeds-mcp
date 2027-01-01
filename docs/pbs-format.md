# `.pbs` format notes

Reverse-engineered from files saved by DEEDS and checked by opening generated files in DEEDS. Not an official
specification; other DEEDS versions may differ. Integers are little-endian.

## File header

- 40 bytes: `\x1f` + `d-DcS Circuit File (V= 1.036)` + `\r\n`, padded with zeros. Versions seen: 1.036 (what this
  server writes) and 1.043 (saved by current DEEDS, with authorship stamps).
- 1.036 then has 11 dwords: `0, 5, 20, 0, 0, 0, 0, 0, 0, 0, part_count`.
- 1.043 has a different dword block. Comparing files saved in DEEDS, two fields changed with the settings: one holds
  the simulation-speed selection (×1/×2/×5) and another changed from 0 (A4 vertical) to 2 (A3 horizontal) when the
  work area was changed. The page format is therefore only stored in the newer format, which is why this server
  cannot set it.

## Records

Each part is a record starting `ff 0f`, then:

| Offset | Meaning |
|---|---|
| +2 (u16) | part code |
| +4 (u32) | part id (the server uses 16, 32, 48, ...) |
| +41 (u32) | orientation |
| +45 (2 × u32) | x, y (a wire stores x1, y1, x2, y2; a junction stores a constant 7 then x, y) |
| then | label (length-prefixed), then the pin links, ending with `0xFFFFFFFF` |

A pin link maps a pin number to `(far pin, flag, far part code, far part id)`. The flag is 4 if the far pin is an input of a
part and 0 if it is an output or the end of a wire; DEEDS refuses to simulate a circuit in which an input is marked 0. A wire joins two pins; three
connections at one point use a junction part.

## Part codes

| Code | Part |
|---|---|
| 0x0380 / 0x0390 | wire / junction |
| 0x03B0 / 0x03A0 / 0x03E0 | input switch / clock / output |
| 0x0FA0 | push-button |
| 0x0AF0 / 0x0AB0 | dip switch with 4 / 8 switches |
| 0x0A00 | text note; 0x09F0 is an annotation box that only holds a name |
| 0x1000 / 0x1010 | buffer / NOT |
| 0x1100, 0x1200, 0x1300, 0x1400, 0x1500, 0x7800 | AND, NAND, OR, NOR, XOR, XNOR (+0x10 per input: 0x1120 has 2; DEEDS has 2, 3, 4, 5, 6 and 8). 0x16n0 is not XNOR: DEEDS refuses to load it |
| 0x03C0 / 0x03D0 | High Level / Low Level |
| 0x2100 / 0x2110 | D flip-flop, positive / negative edge |
| 0x2150 / 0x2160 | JK flip-flop, positive / negative edge |

The library parts are in `src/deeds_mcp/library.py`, with their pins. `src/deeds_mcp/catalog.py` lists the code and name of
the components in the menus of DEEDS. The type number in the report of `DeedsDCS.exe -r` is the part code without its last digit.

## Pin positions

Relative to the part's (x, y); the screen scale is 5 pixels per grid unit.

- Gate inputs at (x−2, y+dy); gate output at (x+14, y−4) (NOT and buffer: x+10). `GATE_PINS` in `writer.py` has the rows.
- The outputs of a dip switch with n switches: pin k at (x+12, y−2(n−k)), so pin 0 is the top one.
- Switch, push-button and clock outputs at (x+14, y−4); an output's pin end at (X−6, Y−4).
- Flip-flop pins: CLK (−2, −6), D or J (−2, −10), K (−2, −2), PR (+6, −14), CLR (+6, +2), Q (+14, −10), Q̄ (+14, −2).
- Library part pin maps are in `src/deeds_mcp/library.py` (`_parts`).

## Test sequences and clocks

- A switch or clock can carry a test sequence: segment durations in picoseconds, alternating from 0.
- A clock stores its period as `period_ns / 10 + 50`.
