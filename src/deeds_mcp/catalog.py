"""The components in the menus of DEEDS: part code and the name DEEDS gives it in its report.

Each was placed from its menu and saved by DEEDS. Missing are three large 32-bit PROMs, whose codes could not be read.
"""

NAMES = {int(line[:4], 16): line[5:] for line in """\
03A0 Clock Generator
03B0 Input Switch
03C0 High Level (Logic '1')
03D0 Low Level (Logic '0')
03E0 Output (1-bit)
0400 One Digit, Seven Segments Hex Display
0410 Test LED (Blue)
0420 Test LED (Red)
0430 Test LED (Green)
0440 Test LED (Yellow)
0450 Test LED (White)
0480 Seven Segments Display, Undecoded
0500 Open-drain Output (1-bit)
0510 3-state Output (1-bit)
0A20 Pulse Width Modulator, 8-bit
0A30 Pulse Width Modulator, 8-bit, bus version
0A50 One-Shot Counter/Timer
0A60 Cyclic Counter/Timer
0A90 Output Array (4-LED)
0AA0 Interrupt Timer
0AB0 Input Dip-Switches (8-bit)
0AC0 Output Array (8-LED)
0AD0 Two Digit, Seven Segments Hex Display
0AF0 Input Dip-Switches (4-bit)
0F10 Input Dip-Switches (4-bit), bus version
0F20 Input Dip-Switches (8-bit), bus version
0F30 Output Array (4-LED), bus version
0F40 Output Array (8-LED), bus version
0F50 One Digit, Seven Segments Hex Display, bus version
0F60 Two Digit, Seven Segments Hex Display, bus version
0F70 Input Dip-Switches (16-bit), bus version
0F80 Output Array (16-LED), bus version
0FA0 Input Push-Button
0FB0 Reset Generator
1000 BUFFER
1010 NOT
1120 AND (2 Inputs)
1130 AND (3 Inputs)
1140 AND (4 Inputs)
1150 AND (5 Inputs)
1160 AND (6 Inputs)
1180 AND (8 Inputs)
1220 NAND (2 Inputs)
1230 NAND (3 Inputs)
1240 NAND (4 Inputs)
1250 NAND (5 Inputs)
1260 NAND (6 Inputs)
1280 NAND (8 Inputs)
1320 OR (2 Inputs)
1330 OR (3 Inputs)
1340 OR (4 Inputs)
1350 OR (5 Inputs)
1360 OR (6 Inputs)
1380 OR (8 Inputs)
1420 NOR (2 Inputs)
1430 NOR (3 Inputs)
1440 NOR (4 Inputs)
1450 NOR (5 Inputs)
1460 NOR (6 Inputs)
1480 NOR (8 Inputs)
1520 XOR (2 Inputs)
1530 XOR (3 Inputs)
1540 XOR (4 Inputs)
1550 XOR (5 Inputs)
1560 XOR (6 Inputs)
1580 XOR (8 Inputs)
1700 3-State Buffer (1-bit)
1710 3-State Buffer (4-bit)
1720 3-State Buffer (8-bit)
1740 3-State Buffer (16-bit)
1760 3-State Buffer (32-bit)
1800 3-State Inverting Buffer (1-bit)
1810 3-State Inverting Buffer (4-bit)
1820 3-State Inverting Buffer (8-bit)
1840 3-State Inverting Buffer (16-bit)
1860 3-State Inverting Buffer (32-bit)
1900 3-State Bidirectional Buffer (1-bit)
1910 3-State Bidirectional Buffer (4-bit)
1920 3-State Bidirectional Buffer (8-bit)
1940 3-State Bidirectional Buffer (16-bit)
1960 3-State Bidirectional Buffer (32-bit)
2100 Flip-flop D (Pet)
2110 Flip-flop D (Net)
2120 Flip-flop E (Pet)
2130 Flip-flop E (Net)
2150 Flip-flop JK (Pet)
2160 Flip-flop JK (Net)
2220 Flip-flop SR
2230 Flip-flop SR-Latch
2250 Flip-flop D-Latch
2600 Up Counter, 4-bit
2610 Up Counter with Enable, 4-bit
2620 Up/Down Counter with Enable, 4-bit
2680 Up/Down Counter with Enable, 8-bit
2690 Up/Down Counter with Enable, 8-bit, bus version
2710 Universal Presettable Up/Down Binary Counter, 4-bit
2720 Universal Presettable Up/Down Binary Counter, 8-bit
2750 Decade Counter BCD 8421
2760 Decade Counter BCD 5421 (bi-quinary)
2810 Universal Presettable Up/Down Binary Counter, 4-bit, bus version
2820 Universal Presettable Up/Down Binary Counter, 8-bit, bus version
2830 Universal Presettable Up/Down Binary Counter, 16-bit, bus version
2840 Universal Presettable Up/Down Binary Counter, 32-bit, bus version
3310 Universal Register, 4-bit
3320 Universal Register, 8-bit
3390 Universal Register, 4-bit, bus version
33A0 Universal Register, 8-bit, bus version
33B0 Universal Register, 16-bit, bus version
33D0 Universal Register, 32-bit, bus version
3510 P.I.P.O. Register, 4-bit
3520 P.I.P.O. Register, 8-bit
3590 P.I.P.O. Register, 4-bit, bus version
35A0 P.I.P.O. Register, 8-bit, bus version
35B0 P.I.P.O. Register, 16-bit, bus version
35D0 P.I.P.O. Register, 32-bit, bus version
3610 P.I.S.O. Register, 4-bit
3620 P.I.S.O. Register, 8-bit
3690 P.I.S.O. Register, 4-bit, bus version
36A0 P.I.S.O. Register, 8-bit, bus version
36B0 P.I.S.O. Register, 16-bit, bus version
36D0 P.I.S.O. Register, 32-bit, bus version
3710 S.I.P.O. Register, 4-bit
3720 S.I.P.O. Register, 8-bit
3790 S.I.P.O. Register, 4-bit, bus version
37A0 S.I.P.O. Register, 8-bit, bus version
37B0 S.I.P.O. Register, 16-bit, bus version
37D0 S.I.P.O. Register, 32-bit, bus version
3A00 Digital to Analog Converter, 4-bit
3A20 Digital to Analog Converter, 8-bit
3A30 Digital to Analog Converter, 8-bit, bus version
3A50 Digital to Analog Converter, 12-bit, bus version
3A70 Digital to Analog Converter, 16-bit, bus version
3B00 Analog to Digital Converter, 4-bit
3B20 Analog to Digital Converter, 8-bit
3B30 Analog to Digital Converter, 8-bit, bus version
3B50 Analog to Digital Converter, 12-bit, bus version
3B70 Analog to Digital Converter, 16-bit, bus version
4010 Multiplexer 2->1
4020 Multiplexer 4->1
4030 Multiplexer 8->1
4040 Multiplexer 16->1
4050 Multiplexer 32->1
4110 De-Multiplexer, 1 -> 2
4120 De-Multiplexer, 1 -> 4
4130 De-Multiplexer, 1 -> 8
4140 De-Multiplexer, 1 -> 16
4150 De-Multiplexer, 1 -> 32
4220 Decoder, 2 -> 4
4230 Decoder, 3 -> 8
4240 Decoder, 4 -> 16
4250 Decoder, 5 -> 32
42F0 Decoder, '138 style
43F0 Priority Encoder, '147 style
4400 Multiplexer 2->1 (bus version, 4 wires)
4410 Multiplexer 2->1 (bus version, 8 wires)
4420 Multiplexer 2->1 (bus version, 16 wires)
4440 Multiplexer 2->1 (bus version, 32 wires)
4500 Multiplexer 4->1 (bus version, 4 wires)
4510 Multiplexer 4->1 (bus version, 8 wires)
4520 Multiplexer 4->1 (bus version, 16 wires)
4540 Multiplexer 4->1 (bus version, 32 wires)
4560 Multiplexer 8->1 (bus version, 4 wires)
4570 Multiplexer 8->1 (bus version, 8 wires)
4580 Multiplexer 8->1 (bus version, 16 wires)
4590 Multiplexer 8->1 (bus version, 32 wires)
4610 Adder (4-bit)
4620 Adder (4-bit), bus version
4630 Adder (8-bit), bus version
4650 Adder (16-bit), bus version
4660 Adder (32-bit), bus version
46E0 Half Adder (1-bit)
46F0 Full Adder (1-bit)
4700 Ones' or Two's Complementer (4-bit)
4710 Ones' or Two's Complementer (8-bit), bus version
4720 Ones' or Two's Complementer (16-bit), bus version
4730 Ones' or Two's Complementer (32-bit), bus version
4750 Ones' or Two's Complementer (4-bit), bus version
4780 Arithmetic Logic Unit (8-bit), bus version
4790 Arithmetic Logic Unit (16-bit), bus version
47A0 Arithmetic Logic Unit (32-bit), bus version
4800 Magnitude Comparator (4-bit)
4810 Magnitude Comparator (4-bit), bus version
4840 Magnitude Comparator (8-bit), bus version
4850 Magnitude Comparator (16-bit), bus version
4860 Magnitude Comparator (32-bit), bus version
48A0 Equality Detector (4-bit)
48B0 Equality Detector (4-bit), bus version
48C0 Equality Detector (8-bit), bus version
48D0 Equality Detector (16-bit), bus version
48E0 Equality Detector (32-bit), bus version
4940 Barrel Shifter (8-bit), bus version
4950 Barrel Shifter (16-bit), bus version
4960 Barrel Shifter (32-bit), bus version
4B00 Multiplier (2 x 2-bit)
4B20 Multiplier (4 x 4-bit)
4B30 Multiplier (4 x 4-bit), bus version
4B60 Multiplier (8 x 8-bit), bus version
4B70 Multiplier (16 x 16-bit), bus version
4BA0 Attenuator 8-bit, bus version
4BB0 Attenuator 16-bit, bus version
4BC0 Attenuator 32-bit, bus version
5010 Asynchronous Static RAM 16 x 4
5030 Asynchronous Static RAM 64 x 4
5050 Asynchronous Static RAM 256 x 4
5110 Asynchronous Static RAM 16 x 8, bus version
5130 Asynchronous Static RAM 64 x 8, bus version
5150 Asynchronous Static RAM 256 x 8, bus version
5250 Synchronous Static RAM 256 x 8, bus version
5270 Synchronous Static RAM 1K x 8, bus version
5290 Synchronous Static RAM 4K x 8, bus version
52B0 Synchronous Static RAM 16K x 8, bus version
5350 Synchronous Static RAM 256 x 16, bus version
5370 Synchronous Static RAM 1K x 16, bus version
5390 Synchronous Static RAM 4K x 16, bus version
53B0 Synchronous Static RAM 16K x 16, bus version
5450 Synchronous Static RAM 256 x 32, bus version
5470 Synchronous Static RAM 1K x 32, bus version
5490 Synchronous Static RAM 4K x 32, bus version
54B0 Synchronous Static RAM 16K x 32, bus version
5570 Synchronous Static RAM 1K x 8, bidirectional data bus
5590 Synchronous Static RAM 4K x 8, bidirectional data bus
55B0 Synchronous Static RAM 16K x 8, bidirectional data bus
5670 Synchronous Static RAM 1K x 16, bidirectional data bus
5690 Synchronous Static RAM 4K x 16, bidirectional data bus
56B0 Synchronous Static RAM 16K x 16, bidirectional data bus
5770 Synchronous Static RAM 1K x 32, bidirectional data bus
5790 Synchronous Static RAM 4K x 32, bidirectional data bus
57B0 Synchronous Static RAM 16K x 32, bidirectional data bus
5810 Programmable ROM 16 x 4
5830 Programmable ROM 64 x 4
5850 Programmable ROM 256 x 4
5860 Programmable ROM 16 x 8
5870 Programmable ROM 64 x 8
5880 Programmable ROM 256 x 8
5890 Programmable ROM 16 x 16
58A0 Programmable ROM 64 x 16
58B0 Programmable ROM 256 x 16
5950 Programmable ROM 256 x 8
5970 Programmable ROM 1K x 8
5990 Programmable ROM 4K x 8
5A50 Programmable ROM 256 x 16
5A70 Programmable ROM 1K x 16
5A90 Programmable ROM 4K x 16
5B50 Programmable ROM 256 x 32
5B70 Programmable ROM 1K x 32
5F00 Bus Constant, Bin (4-bit)
5F10 Bus Constant, Bin (8-bit)
5F20 Bus Constant, Bin (16-bit)
5F30 Bus Constant, Bin (32-bit)
5F40 Bus Constant, Hex (4-bit)
5F50 Bus Constant, Hex (8-bit)
5F60 Bus Constant, Hex (16-bit)
5F70 Bus Constant, Hex (32-bit)
6000 Input One Hex Digit
6010 Input One Hex Digit, bus version
6020 Input Dual Hex Digit
6030 Input Dual Hex Digit, bus version
6300 Rotary Potenziometer (8-bit), bus version
6310 Rotary Potenziometer (8-bit), zero centered, bus version
6D70 Programmable ROM 1K x 8, 3-state data bus
6D90 Programmable ROM 4K x 8, 3-state data bus
6E70 Programmable ROM 1K x 16, 3-state data bus
6E90 Programmable ROM 4K x 16, 3-state data bus
7000 Test Point (1-bit)
7040 Test Point (4-bit), bus
7060 Test Point (6-bit), bus
7080 Test Point (8-bit), bus
70C0 Test Point (12-bit), bus
7100 Test Point (16-bit), bus
7140 Test Point (20-bit), bus
7180 Test Point (24-bit), bus
7200 Test Point (32-bit), bus
7300 NOT (bus version, 4 wires)
7320 NOT (bus version, 8 wires)
7340 NOT (bus version, 16 wires)
7380 NOT (bus version, 32 wires)
7400 AND (2 inputs, bus version, 4 wires)
7420 AND (2 inputs, bus version, 8 wires)
7440 AND (2 inputs, bus version, 16 wires)
7480 AND (2 inputs, bus version, 32 wires)
7500 OR (2 inputs, bus version, 4 wires)
7520 OR (2 inputs, bus version, 8 wires)
7540 OR (2 inputs, bus version, 16 wires)
7580 OR (2 inputs, bus version, 32 wires)
7600 XOR (2 inputs, bus version, 4 wires)
7620 XOR (2 inputs, bus version, 8 wires)
7640 XOR (2 inputs, bus version, 16 wires)
7680 XOR (2 inputs, bus version, 32 wires)
7700 Output Linear Gauge (4-bit)
7710 Output Linear Gauge (4-bit), bus version
7750 Output Linear Gauge (8-bit), bus version
7820 XNOR (2 Inputs)
7830 XNOR (3 Inputs)
7840 XNOR (4 Inputs)
7850 XNOR (5 Inputs)
7860 XNOR (6 Inputs)
7880 XNOR (8 Inputs)
7900 LED Matrix Display (8x8)
7910 LED Matrix Display (8x16)
7920 LED Matrix Display (8x32)
7930 LED Matrix Display (8x64)
""".splitlines()}

# Parts that only show values. They drive nothing, so a circuit works the same without them.
DISPLAYS = {code for code, name in NAMES.items() if name.startswith(("Test LED", "Test Point", "Output Array", "Output Linear Gauge", "LED Matrix"))
            or "Display" in name}
