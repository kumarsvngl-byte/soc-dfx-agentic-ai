"""JTAG agent for rtl/jtag_tap.v + soc_top.tck/tms/tdi/tdo.

RTL reality (rtl/jtag_tap.v) - a 3-state stub TAP clocked by tck:
  RESET(0) --tms=0--> IDLE(1) --tms=1--> SHIFT_DR(2), and in SHIFT_DR
  ``tdo <= tdi`` every tck.  There is NO exit from SHIFT_DR and the state
  register has no initial/reset value (the environment deposits the
  initial state; see env.py and README "Known RTL issues").

Driver API: reset_tap() navigates RESET->IDLE->SHIFT_DR using the stub's
own transitions, shift_bit()/shift_byte() drive tdi on falling tck and
sample tdo just after the rising tck (in SHIFT_DR tdo must equal the bit
just driven).  A background monitor samples the FSM state for coverage.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.scoreboard import Scoreboard, resolve, sig_int

TCK_HALF_NS = 10   # tck period = 20 ns

STATE_RESET, STATE_IDLE, STATE_SHIFT_DR = 0, 1, 2


class JtagAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("jtag_agent")
        self.tck = dut.tck
        self.tms = dut.tms
        self.tdi = dut.tdi
        self.tdo = dut.tdo
        try:
            self.tap_state = resolve(dut, "u_jtag.state", "u_soc.u_jtag.state")
        except AttributeError:
            self.tap_state = None
        self.byte_sb = Scoreboard("jtag_byte", self.logger)
        self.state_sb = Scoreboard("jtag_state_monitor", self.logger)
        self.scoreboards = [self.byte_sb, self.state_sb]
        self.bits_shifted = 0

    def start(self, start_fn):
        start_fn(self._tck_clock())
        start_fn(self._state_monitor())

    # ---- clock + monitor ---------------------------------------------------
    async def _tck_clock(self):
        while True:
            self.tck.value = 0
            await Timer(TCK_HALF_NS, unit="ns")
            self.tck.value = 1
            await Timer(TCK_HALF_NS, unit="ns")

    async def _state_monitor(self):
        while True:
            await FallingEdge(self.tck)
            try:
                state = sig_int(self.tap_state) if self.tap_state is not None else None
            except Exception:
                state = None
            if state is None:
                self.state_sb.check(False, "jtag: TAP state is X/Z")
                continue
            self.coverage.sample_jtag_state(state)

    def state(self):
        try:
            return sig_int(self.tap_state) if self.tap_state is not None else None
        except Exception:
            return None

    # ---- driver -------------------------------------------------------------
    async def cycle(self, tms, tdi):
        """Drive tms/tdi for one tck; return tdo sampled just after rising tck."""
        await FallingEdge(self.tck)
        self.tms.value = tms
        self.tdi.value = tdi
        await RisingEdge(self.tck)
        await Timer(1, unit="ns")
        return sig_int(self.tdo)

    async def reset_tap(self):
        """Navigate the stub TAP to SHIFT_DR (RESET->IDLE->SHIFT_DR)."""
        for _ in range(5):            # real TAP reset pattern (stays in RESET here)
            await self.cycle(tms=1, tdi=0)
        await self.cycle(tms=0, tdi=0)   # RESET -> IDLE
        await self.cycle(tms=1, tdi=0)   # IDLE  -> SHIFT_DR

    async def shift_bit(self, bit):
        tdo = await self.cycle(tms=0, tdi=bit & 1)
        self.bits_shifted += 1
        if self.bits_shifted == 8:
            self.coverage.hit("jtag_shifted_8_bits")
        if self.bits_shifted == 32:
            self.coverage.hit("jtag_shifted_32_bits")
        return tdo

    async def shift_byte(self, value):
        value &= 0xFF
        self.byte_sb.expect(value)
        result = 0
        for i in range(7, -1, -1):    # MSB first
            bit = await self.shift_bit((value >> i) & 1)
            self.byte_sb.check(bit is not None, "jtag: X on tdo in SHIFT_DR")
            result = (result << 1) | ((bit or 0) & 1)
        self.byte_sb.got(result)
        return result

    async def shift_bytes(self, values):
        return [await self.shift_byte(v) for v in values]
