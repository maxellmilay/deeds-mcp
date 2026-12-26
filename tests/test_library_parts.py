"""Library parts. Expected behaviour was measured by running probe circuits in DEEDS (see README, 'Verification')."""
import pytest

import gen_lib
from conftest import bits, edge, run

CNT4, UNIV4, DEC38, MUX41 = 0x2710, 0x3310, 0x4230, 0x4020


@pytest.fixture
def probe(tmp_path):
    def _probe(code):
        path = tmp_path / f"probe_{code:04x}.pbs"
        path.write_bytes(gen_lib.build_lib_probe(code, {}))
        return str(path)
    return _probe


def count(out):
    return bits(out, "Q", 4)


def test_cnt4_counts_up_on_rising_edges_after_clear(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), *edge("Ck"), *edge("Ck")])
    assert count(out[0]) == 0                      # clear is asynchronous: no clock needed
    assert [count(out[i]) for i in (2, 4, 6)] == [1, 2, 3]


def test_cnt4_counts_down_and_flags_terminal_count_at_1111(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 1, "P2": 1, "P1": 1, "P0": 1, "Ck": 0}
    # load 1111, then count up once: wraps to 0000; TC is high at 1111 when counting up
    out = run(path, [base, {"CL'": 1, "LD": 1}, *edge("Ck"), {"LD": 0}])
    assert count(out[2]) == 15 and out[2]["TC"] == "1"
    out = run(path, [base, {"CL'": 1, "LD": 1}, *edge("Ck"), {"LD": 0, "U/D'": 0}, *edge("Ck")])
    assert count(out[5]) == 14


def test_cnt4_load_is_synchronous(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 1, "P2": 0, "P1": 1, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1, "LD": 1}, {"Ck": 1}])
    assert count(out[1]) == 0 and count(out[2]) == 10   # nothing until the clock edge


@pytest.mark.parametrize("off", ["En", "Et"])
def test_cnt4_stops_counting_when_enable_is_low(probe, off):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), {off: 0}, *edge("Ck"), *edge("Ck")])
    assert [count(out[i]) for i in (2, 4, 6)] == [1, 1, 1]


def test_cnt4_asynchronous_clear_mid_count(probe):
    path = probe(CNT4)
    base = {"CL'": 0, "En": 1, "Et": 1, "U/D'": 1, "LD": 0, "P3": 0, "P2": 0, "P1": 0, "P0": 0, "Ck": 0}
    out = run(path, [base, {"CL'": 1}, *edge("Ck"), *edge("Ck"), {"CL'": 0}])
    assert count(out[5]) == 2 and count(out[6]) == 0   # cleared at once, with no clock edge


def test_univ4_modes_hold_shift_and_load(probe):
    """S1S0: 00 hold, 01 shift right (InR enters Q3), 10 shift left (InL enters Q0), 11 parallel load."""
    path = probe(UNIV4)
    base = {"CL'": 0, "InR": 1, "InL": 1, "S1": 1, "S0": 1, "P3": 1, "P2": 0, "P1": 1, "P0": 1, "Ck": 0}
    steps = [base, {"CL'": 1}, *edge("Ck"),                    # load 1011
             {"S1": 0, "S0": 1}, *edge("Ck"), *edge("Ck"),      # shift right twice
             {"S1": 0, "S0": 0}, *edge("Ck"),                   # hold
             {"S1": 1, "S0": 0}, *edge("Ck"), *edge("Ck")]      # shift left twice
    out = run(path, steps)
    after_each_rising_edge = [bits(out[i], "Q", 4) for i in (2, 5, 7, 10, 13, 15)]
    assert after_each_rising_edge == [0b1011, 0b1101, 0b1110, 0b1110, 0b1101, 0b1011]


def test_decoder_3_to_8_is_active_high_with_active_high_enable(probe):
    path = probe(DEC38)
    for n in range(8):
        step = {"A0": n & 1, "A1": (n >> 1) & 1, "A2": (n >> 2) & 1, "EN": 1}
        out = run(path, [step])[0]
        assert [out[f"Y{i}"] for i in range(8)] == ["1" if i == n else "0" for i in range(8)]
    off = run(path, [{"A0": 1, "A1": 0, "A2": 1, "EN": 0}])[0]
    assert set(off.values()) == {"0"}


def test_mux_4_to_1_select_is_s1_s0_with_s1_the_left_pin(probe):
    path = probe(MUX41)
    for sel in range(4):
        data = {"I0": 0, "I1": 0, "I2": 0, "I3": 0}
        data[f"I{sel}"] = 1
        step = {**data, "S1": (sel >> 1) & 1, "S0": sel & 1}
        assert run(path, [step])[0]["Q"] == "1"
        other = {**data, "S1": ((sel + 1) % 4 >> 1) & 1, "S0": (sel + 1) % 4 & 1}
        assert run(path, [other])[0]["Q"] == "0"


def test_verilog_export_and_edit_refuse_library_parts(tmp_path):
    import gen_lib
    from deeds_mcp import compare_export, writer
    f = tmp_path / "mux.pbs"
    f.write_bytes(gen_lib.build_lib_probe(0x4020, {}))
    with pytest.raises(ValueError, match="library parts"):
        compare_export.export_verilog(str(f))
    with pytest.raises(ValueError, match="can't be rewritten"):
        writer.edit_circuit(str(f), str(tmp_path / "new.pbs"))
