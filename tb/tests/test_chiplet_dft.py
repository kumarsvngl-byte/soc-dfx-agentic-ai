"""Chiplet DFT tests for chiplet_dft_top (1838 PTAP/STAP concept model).

Covers: die1 TAP unreachable when wrapper disabled (parked in TLR,
TDO silent), reachable + IDCODE read when enabled, per-die locked
segments independent (die0 unlock does not open die1), packetized
delivery accepted only for unlocked+reachable addressed die.
"""
import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.coverage import Coverage
from cocotb_tb.scoreboard import resolve, sig_int
from dfx_tb.agents.jtag_full_agent import TLR, JtagFullAgent

DIE1_IDCODE = (0x0 << 28) | (0x5678 << 12) | (0x3B3 << 1) | 1
KEY = 0xA5


class _Env:
    def __init__(self, dut):
        self.dut = dut
        self.coverage = Coverage()
        self.tap0 = JtagFullAgent(dut, self.coverage, instance="u_tap0")


async def start_clocks(dut):
    async def _loop():
        while True:
            dut.tck.value = 0
            dut.d1_tck.value = 0
            dut.clk.value = 0
            dut.d0_scan_clk.value = 0
            dut.d1_scan_clk.value = 0
            await Timer(10, unit="ns")
            dut.tck.value = 1
            dut.d1_tck.value = 1
            dut.clk.value = 1
            dut.d0_scan_clk.value = 1
            dut.d1_scan_clk.value = 1
            await Timer(10, unit="ns")
    cocotb.start_soon(_loop())


async def setup(dut, env):
    for s in ("clk", "scan_clk", "d0_scan_clk", "d1_scan_clk"):
        try:
            getattr(dut, s).value = 0
        except Exception:
            pass
    dut.rst.value = 1
    dut.tck.value = 0
    dut.tms.value = 1
    dut.tdi.value = 0
    dut.trst_n.value = 1
    dut.d1_tck.value = 0
    dut.d1_tms.value = 1
    dut.d1_tdi.value = 0
    dut.die1_stap_en.value = 0
    dut.die1_explicit_en.value = 0
    dut.d0_b_p.value = 0
    dut.d1_b_p.value = 0
    dut.d0_scan_en.value = 0
    dut.d1_scan_en.value = 0
    dut.d0_key_valid.value = 0
    dut.d1_key_valid.value = 0
    dut.d0_lock_cmd.value = 0
    dut.d1_lock_cmd.value = 0
    dut.pkt_valid.value = 0
    dut.pkt_dest.value = 0
    dut.pkt_len.value = 0
    dut.pkt_data.value = 0
    await start_clocks(dut)
    env.tap0.model_state = TLR
    await Timer(50, unit="ns")
    await env.tap0.reset_tap()
    # release packet-logic reset and let one clk edge land
    dut.rst.value = 0
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")


class Die1Agent(JtagFullAgent):
    """JtagFullAgent bound to die1 signals/state inside chiplet top."""

    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        import logging
        self.logger = logging.getLogger("die1_tap")
        self.tck = dut.d1_tck
        self.tms = dut.d1_tms
        self.tdi = dut.d1_tdi
        self.tdo = dut.d1_tdo
        self.state_reg = resolve(dut, "u_tap1.state")
        from cocotb_tb.scoreboard import Scoreboard
        self.sb = Scoreboard("die1_tap_fsm", self.logger)
        self.scoreboards = [self.sb]
        self.model_state = TLR
        self.visited = set()


async def die_unlock(dut, prefix):
    """Pulse correct key on die prefix ('d0'/'d1') — scan clock is
    already running from start_clocks(); drive on falling edge."""
    clk = getattr(dut, f"{prefix}_scan_clk")
    key_in = getattr(dut, f"{prefix}_key_in")
    key_valid = getattr(dut, f"{prefix}_key_valid")
    await FallingEdge(clk)
    key_in.value = KEY
    key_valid.value = 1
    await RisingEdge(clk)
    await Timer(1, unit="ns")
    key_valid.value = 0


@cocotb.test()
async def test_chiplet_die1_gated_by_wrapper(dut):
    env = _Env(dut)
    await setup(dut, env)
    d1 = Die1Agent(dut, env.coverage)
    # wrapper disabled: die1 TAP parked in TLR (internal TMS forced 1),
    # so the agent model must stay in TLR too (no cycles advance it)
    assert d1.state() == TLR, f"die1 state {d1.state()} != TLR while gated"
    for _ in range(5):
        await FallingEdge(dut.d1_tck)
    assert d1.state() == TLR, "gated die1 left TLR!"
    # enable wrapper -> reachable, IDCODE readable
    dut.die1_stap_en.value = 1
    dut.die1_explicit_en.value = 1
    await Timer(40, unit="ns")
    d1.model_state = TLR  # TAP was parked in TLR while gated; resync model
    await d1.reset_tap()
    code = await d1.read_idcode()
    assert code == DIE1_IDCODE, f"die1 IDCODE {code:#010x} != {DIE1_IDCODE:#010x}"
    d1.sb.finish()
    assert not d1.sb.errors, d1.sb.errors


@cocotb.test()
async def test_chiplet_per_die_locks_independent(dut):
    env = _Env(dut)
    await setup(dut, env)
    assert int(dut.d0_locked.value) == 1 and int(dut.d1_locked.value) == 1
    await die_unlock(dut, "d0")
    assert int(dut.d0_locked.value) == 0, "die0 did not unlock"
    assert int(dut.d1_locked.value) == 1, "die1 unlocked by die0 key!"
    await die_unlock(dut, "d1")
    assert int(dut.d1_locked.value) == 0, "die1 did not unlock"


async def relock(dut, prefix):
    clk = getattr(dut, f"{prefix}_scan_clk")
    cmd = getattr(dut, f"{prefix}_lock_cmd")
    await FallingEdge(clk)
    cmd.value = 1
    await RisingEdge(clk)
    await Timer(1, unit="ns")
    cmd.value = 0


@cocotb.test()
async def test_chiplet_packet_delivery_gating(dut):
    env = _Env(dut)
    await setup(dut, env)
    # previous test unlocked both dies; relock for a clean slate
    await relock(dut, "d0")
    await relock(dut, "d1")
    dut.die1_stap_en.value = 0
    dut.die1_explicit_en.value = 0
    await Timer(20, unit="ns")

    async def _mon():
        while True:
            await RisingEdge(dut.clk)
            pass  # sequencing only; values sampled in send()

    async def send(dest):
        await FallingEdge(dut.clk)
        dut.pkt_dest.value = dest
        dut.pkt_len.value = 8
        dut.pkt_data.value = 0x5A
        dut.pkt_valid.value = 1
        await Timer(1, unit="ns")  # let assignments settle (delta-cycle readback)
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        accepted = int(dut.pkt_accepted.value)  # registered output, this edge
        dut.pkt_valid.value = 0
        return accepted

    # locked dies reject packets
    assert await send(0) == 0
    assert await send(1) == 0
    assert int(dut.pkt_count_d0.value) == 0
    # unlock die0 only: die0 accepts, die1 still rejects
    await die_unlock(dut, "d0")
    assert await send(0) == 1
    assert await send(1) == 0
    assert int(dut.pkt_count_d0.value) == 1
    # enable wrapper + unlock die1: die1 accepts
    dut.die1_stap_en.value = 1
    dut.die1_explicit_en.value = 1
    await die_unlock(dut, "d1")
    assert await send(1) == 1
    assert int(dut.pkt_count_d1.value) == 1
