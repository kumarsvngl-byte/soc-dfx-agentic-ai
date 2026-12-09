"""Scan-chain agent for rtl/scan_chain.v (inside dfx_wrapped_soc.u_scan).

RTL semantics modelled cycle-accurately in Python:
    scan_reg <= {scan_in, scan_reg[7:1]} when scan_en, else hold.
So a shifted-in bit enters bit 7 and ripples towards bit 0 = scan_out.

Driver API:
    load(value)          shift `value` in (bit0 first) -> scan_reg == value
    readout()            shift 8 zeros out, returns the value LSB-first
    run_pattern(value)   load+readout with byte scoreboard expect/got
    hold_cycles(n)       scan_en=0 capture/hold, scan_out must stay stable
    fault_inject_and_readout(value, bit, stuck)  deposit a stuck bit into
                         the RTL register, read back, report detection

Checks: per-cycle scan_out == model bit0 (after the 8-cycle X flush), an
X-propagation monitor, and byte-level pattern scoreboarding.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.scoreboard import Scoreboard, resolve, sig_int

SCAN_HALF_NS = 10      # scan_clk period = 20 ns
CHAIN_LENGTH = 8


class ScanAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("scan_agent")
        self.clk = dut.scan_clk
        self.en = dut.scan_en
        self.sin = dut.scan_in
        self.sout = dut.scan_out
        try:
            self.scan_reg = resolve(dut, "u_scan.scan_reg")
        except AttributeError:
            self.scan_reg = None
        self.cycle_sb = Scoreboard("scan_cycle", self.logger)
        self.byte_sb = Scoreboard("scan_byte", self.logger)
        self.state_sb = Scoreboard("scan_xprop", self.logger)
        self.scoreboards = [self.cycle_sb, self.byte_sb, self.state_sb]
        self.model = 0
        self.shifts_done = 0
        self.patterns_run = 0

    def start(self, start_fn):
        start_fn(self._clock_loop())
        start_fn(self._out_monitor())

    # ---- clock + monitor ----------------------------------------------------
    async def _clock_loop(self):
        while True:
            self.clk.value = 0
            await Timer(SCAN_HALF_NS, unit="ns")
            self.clk.value = 1
            await Timer(SCAN_HALF_NS, unit="ns")

    async def _out_monitor(self):
        while True:
            await FallingEdge(self.clk)
            await Timer(1, unit="ns")
            if self.shifts_done >= CHAIN_LENGTH:
                self.state_sb.check(sig_int(self.sout) is not None,
                                    f"scan: X/Z on scan_out ({self.sout.value})")

    # ---- driver primitives ---------------------------------------------------
    async def shift_bit(self, bit):
        """One en=1 shift cycle; returns scan_out sampled just after rising edge."""
        await FallingEdge(self.clk)
        self.en.value = 1
        self.sin.value = bit & 1
        await RisingEdge(self.clk)
        await Timer(1, unit="ns")
        self.model = (((bit & 1) << 7) | (self.model >> 1)) & 0xFF
        self.shifts_done += 1
        actual = sig_int(self.sout)
        if self.shifts_done >= CHAIN_LENGTH:
            self.cycle_sb.check(actual == (self.model & 1),
                                f"scan cycle: scan_out={self.sout.value} expected {self.model & 1}")
        return actual

    async def load(self, value):
        value &= 0xFF
        for i in range(CHAIN_LENGTH):       # bit0 first -> ends at bit0
            await self.shift_bit((value >> i) & 1)

    async def readout(self):
        # scan_out reflects scan_reg[0] *after* a shift, so the current
        # bit0 must be sampled before the first readout shift; each
        # following shift presents the next bit.  Sample immediately:
        # waiting for a clock edge here could straddle a rising edge
        # with scan_en still high and shift the register spuriously.
        value = (sig_int(self.sout) or 0) & 1
        for i in range(1, CHAIN_LENGTH):
            out = await self.shift_bit(0)
            value |= ((out or 0) & 1) << i
        return value

    async def hold_cycles(self, n):
        await FallingEdge(self.clk)
        self.en.value = 0
        for _ in range(n):
            await FallingEdge(self.clk)
            await Timer(1, unit="ns")
            self.cycle_sb.check(sig_int(self.sout) == (self.model & 1),
                                "scan hold: scan_out changed while scan_en=0")
        self.coverage.hit("scan_hold_cycles")

    # ---- pattern-level API ---------------------------------------------------
    async def run_pattern(self, value, source="directed"):
        value &= 0xFF
        self.byte_sb.expect(value)
        await self.load(value)
        got = await self.readout()
        self.byte_sb.got(got)
        self.patterns_run += 1
        self.coverage.hit("scan_pattern_executed")
        self.coverage.hit(f"scan_pattern_{source}")
        return got

    async def fault_inject_and_readout(self, value, bit, stuck):
        """Deposit stuck-at `stuck` on scan flop `bit`, read back, report detection."""
        value &= 0xFF
        await self.load(value)
        corrupted = (self.model & ~(1 << bit)) | ((stuck & 1) << bit)
        ok = self.scan_reg is not None
        self.cycle_sb.check(ok, "scan: u_scan.scan_reg handle not found for fault injection")
        if ok:
            self.scan_reg.value = corrupted
        self.model = corrupted & 0xFF
        await Timer(1, unit="ns")   # let continuous assign to scan_out settle
        self.coverage.hit("scan_fault_injected")
        got = await self.readout()
        detected = (got != value)
        if detected:
            self.coverage.hit("scan_fault_detected")
        self.logger.info(
            f"fault injection: pattern=0x{value:02X} bit{bit} stuck-at-{stuck} "
            f"readback=0x{got:02X} detected={detected}")
        return detected, got
