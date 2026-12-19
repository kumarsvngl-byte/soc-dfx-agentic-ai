"""IEEE 1149.1 full-TAP tests for dfx_jtag_soc (jtag_tap_full).

Covers: all-16-state navigation (FSM model checked every cycle),
Capture-IR ...01 pattern, IDCODE readback + field decode
(VERSION/PARTNO/MANID/bit0), BYPASS latency,
SAMPLE (capture pins) / EXTEST (drive pins), Pause-IR/DR resume,
and Test-Logic-Reset reachability via 5x TMS=1 from sampled states.

Waveform dump: set WAVES=1 at make time (FST), or DUMP_WAVES=1 here
to dump VCD from the testbench ($dumpfile/$dumpvars).
"""
import os

import cocotb
from cocotb.triggers import Timer

from cocotb_tb.scoreboard import sig_int
from dfx_tb.agents.jtag_full_agent import (CAPDR, CAPIR, EXIT1DR, EXIT2DR,
                                           EXIT1IR, PAUSEDR, PAUSEIR, RTI,
                                           SELDR, SELIR, SHIFTDR, SHIFTIR,
                                           TLR, UPDTDR, UPDTIR,
                                           IR_BYPASS, IR_EXTEST, IR_IDCODE,
                                           IR_SAMPLE, JtagFullAgent)

# field parameters of dfx_jtag_soc defaults (jtag_tap_full params):
# VERSION=0x0 [31:28], PARTNO=0x1234 [27:12], MANID=0x3B3 [11:1], bit0=1
EXP_VERSION, EXP_PARTNO, EXP_MANID = 0x0, 0x1234, 0x3B3
IDCODE_EXPECTED = (EXP_VERSION << 28) | (EXP_PARTNO << 12) | (EXP_MANID << 1) | 1


def decode_idcode(code):
    return {
        "version": (code >> 28) & 0xF,
        "part_number": (code >> 12) & 0xFFFF,
        "manufacturer_id": (code >> 1) & 0x7FF,
        "bit0_must_be_1": code & 1,
    }


class _Env:
    """Minimal env: SocEnv pieces JtagFullAgent needs (coverage)."""

    def __init__(self, dut):
        from cocotb_tb.coverage import Coverage
        self.dut = dut
        self.coverage = Coverage()
        self.jtag = JtagFullAgent(dut, self.coverage)


async def start_tck(dut):
    async def _clk():
        while True:
            dut.tck.value = 0
            await Timer(10, unit="ns")
            dut.tck.value = 1
            await Timer(10, unit="ns")
    cocotb.start_soon(_clk())


async def setup(dut, env):
    if os.environ.get("DUMP_WAVES") == "1":
        # VCD dump for offline waveform analysis (waveform_analysis.py)
        try:
            from cocotb.handle import SimHandle
            dut._sim.dumpfile("waves.vcd")
            dut._sim.dumpvars(0, dut)
            env.jtag.logger.info("VCD dump enabled -> waves.vcd")
        except Exception as exc:
            env.jtag.logger.warning(f"wave dump unavailable: {exc}")
    dut.clk.value = 0
    dut.rst.value = 1
    dut.uart_rx.value = 1
    dut.spi_mosi.value = 0
    dut.tck.value = 0
    dut.tms.value = 1
    dut.tdi.value = 0
    dut.trst_n.value = 1
    dut.b_p.value = 0
    dut.scan_clk.value = 0
    dut.scan_en.value = 0
    dut.scan_in.value = 0
    dut.test_mode.value = 0
    await start_tck(dut)
    env.jtag.model_state = TLR
    await Timer(50, unit="ns")
    await env.jtag.reset_tap()  # ends in RTI (TLR --TMS0--> RTI)
    assert env.jtag.state() == RTI, f"state={env.jtag.state()} want RTI"


@cocotb.test()
async def test_jtag_full_state_coverage(dut):
    env = _Env(dut)
    await setup(dut, env)
    j = env.jtag
    # full tour: DR path with Pause, IR path with Pause, back to RTI
    await j.cycle(0, 0)                       # TLR->RTI (held)
    await j.goto_shift_dr()
    for _ in range(3):
        await j.cycle(0, 0)                   # shift DR
    await j.cycle(1, 0)                       # EXIT1-DR
    await j.cycle(0, 0)                       # PAUSE-DR
    await j.cycle(1, 0)                       # EXIT2-DR
    await j.cycle(0, 0)                       # back to SHIFT-DR
    await j.cycle(1, 0)                       # EXIT1-DR
    await j.cycle(1, 0)                       # UPDATE-DR
    await j.cycle(0, 0)                       # RTI
    await j.goto_shift_ir()
    for _ in range(2):
        await j.cycle(0, 0)
    await j.cycle(1, 0)                       # EXIT1-IR
    await j.cycle(0, 0)                       # PAUSE-IR
    await j.cycle(1, 0)                       # EXIT2-IR
    await j.cycle(0, 0)                       # SHIFT-IR
    await j.cycle(1, 0)                       # EXIT1-IR
    await j.cycle(1, 0)                       # UPDATE-IR
    await j.cycle(0, 0)                       # RTI
    visited = j.visited | {TLR}
    assert len(visited) == 16, f"visited {len(visited)}/16: {sorted(visited)}"
    j.sb.finish()
    assert not j.sb.errors, j.sb.errors


@cocotb.test()
async def test_jtag_full_idcode_and_capture_ir(dut):
    env = _Env(dut)
    await setup(dut, env)
    j = env.jtag
    dark = await j.shift_ir(IR_IDCODE)
    assert dark & 0b11 == 0b01, f"capture-IR low bits {dark:05b} != xx01 (state={j.state()} model={j.model_state})"
    # re-enter Capture-IR: shift out the fixed pattern again
    # (shift_ir reloads via CAPIR, so second read must also be 11101)
    dark2 = await j.shift_ir(IR_IDCODE)
    assert dark2 == 0b11101, f"capture-IR2 {dark2:05b} != 11101 (state={j.state()} model={j.model_state})"
    code = await j.read_idcode()
    assert code == IDCODE_EXPECTED, f"IDCODE {code:#010x} != {IDCODE_EXPECTED:#010x}"
    fields = decode_idcode(code)
    assert fields["version"] == EXP_VERSION, fields
    assert fields["part_number"] == EXP_PARTNO, fields
    assert fields["manufacturer_id"] == EXP_MANID, fields
    assert fields["bit0_must_be_1"] == 1, f"IDCODE bit0 must be 1: {fields}"
    j.sb.finish()
    assert not j.sb.errors, j.sb.errors


@cocotb.test()
async def test_jtag_full_bypass_latency(dut):
    env = _Env(dut)
    await setup(dut, env)
    j = env.jtag
    # 1-bit BYPASS register: readback is the input delayed by one bit
    shifted = ((0xA5 << 1) & 0xFF) | 0
    got = await j.bypass_cycle(0xA5)
    assert got == shifted, f"bypass echo {got:#04x} != latency-model {shifted:#04x}"
    j.sb.finish()
    assert not j.sb.errors, j.sb.errors


@cocotb.test()
async def test_jtag_full_sample_extest(dut):
    env = _Env(dut)
    await setup(dut, env)
    j = env.jtag
    dut.b_p.value = 0x3C
    await Timer(20, unit="ns")
    sampled = await j.sample_bsr()
    assert sampled == 0x3C, f"SAMPLE {sampled:#04x} != driven PI 0x3C"
    # EXTEST drives pin outputs from update latch
    driven = await j.extest_drive(0xC3)
    assert driven is not None
    await Timer(20, unit="ns")
    assert int(dut.b_po.value) == 0xC3, f"EXTEST PO {int(dut.b_po.value):#04x} != 0xC3"
    j.sb.finish()
    assert not j.sb.errors, j.sb.errors


@cocotb.test()
async def test_jtag_full_tlr_reachability(dut):
    env = _Env(dut)
    await setup(dut, env)
    j = env.jtag
    # wander to a deep state (PAUSE-DR), then 5x TMS=1 must reach TLR
    await j.goto_shift_dr()
    await j.cycle(1, 0)   # EXIT1-DR
    await j.cycle(0, 0)   # PAUSE-DR
    assert j.state() == PAUSEDR
    for _ in range(5):
        await j.cycle(1, 0)
    assert j.state() == TLR, f"after 5xTMS=1 state={j.state()} want TLR"
    await j.cycle(0, 0)
    assert j.state() == RTI
    j.sb.finish()
    assert not j.sb.errors, j.sb.errors
