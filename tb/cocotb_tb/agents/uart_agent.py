"""UART agent for rtl/uart.v + soc_top.uart_rx/uart_tx.

RTL reality (rtl/uart.v): ``tx <= rx`` every clk (1-cycle pipeline, idle 1).
The agent therefore checks the DUT at two levels:
  * cycle level  - tx sampled mid-cycle must equal rx sampled previous cycle
  * byte level   - a proper UART receiver (start/8-data-LSB-first/stop)
                   decodes tx; decoded bytes must match sent bytes and the
                   stop bit must be 1 (framing check).
Bit time is BIT_NS (10 clk cycles), driven on falling clk edges.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge, Timer

from cocotb_tb.scoreboard import Scoreboard, sig_int

CLK_NS = 10
BIT_NS = 100


class UartAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("uart_agent")
        self.rx = dut.uart_rx
        self.tx = dut.uart_tx
        self.clk = dut.clk
        self.rst = dut.rst
        self.cycle_sb = Scoreboard("uart_cycle", self.logger)
        self.byte_sb = Scoreboard("uart_byte", self.logger)
        self.scoreboards = [self.cycle_sb, self.byte_sb]
        self.is_random = False  # tests set this to hit random coverage bins

    def start(self, start_fn):
        start_fn(self._cycle_monitor())
        start_fn(self._decode_monitor())

    # ---- monitors ---------------------------------------------------------
    async def _cycle_monitor(self):
        prev_rx = None
        while True:
            await FallingEdge(self.clk)
            await Timer(1, unit="ns")   # sample after driver has assigned rx
            if sig_int(self.rst) == 1:
                prev_rx = None
                continue
            cur_rx = sig_int(self.rx)
            if prev_rx is not None:
                self.cycle_sb.check(sig_int(self.tx) == prev_rx,
                                    f"cycle: tx={self.tx} expected prev rx={prev_rx}")
            prev_rx = cur_rx

    async def _decode_monitor(self):
        while True:
            await FallingEdge(self.tx)
            await Timer(BIT_NS // 2, unit="ns")          # mid start bit
            if not self.byte_sb.check(sig_int(self.tx) == 0,
                                      "uart: start bit is not 0"):
                continue
            self.coverage.hit("uart_start_bit_ok")
            value = 0
            for i in range(8):                          # LSB first
                await Timer(BIT_NS, unit="ns")          # mid data bit i
                bit = sig_int(self.tx)
                if bit is None:
                    self.byte_sb.check(False, f"uart: X on tx at data bit {i}")
                    bit = 0
                value |= (bit & 1) << i
            await Timer(BIT_NS, unit="ns")              # mid stop bit
            framing_ok = self.byte_sb.check(sig_int(self.tx) == 1,
                                            f"uart: framing error, stop bit != 1 (byte 0x{value:02X})")
            if framing_ok:
                self.coverage.hit("uart_framing_ok")
            self.coverage.sample_uart_byte(value, is_random=self.is_random)
            self.byte_sb.got(value)

    # ---- driver -----------------------------------------------------------
    async def send_byte(self, value):
        value &= 0xFF
        self.byte_sb.expect(value)
        bits = [0] + [(value >> i) & 1 for i in range(8)] + [1]  # start,data,stop
        for bit in bits:
            await FallingEdge(self.clk)
            self.rx.value = bit
            # Hold for the full bit time: Timer lands on the next falling
            # edge, whose trigger then fires in the same time step.
            await Timer(BIT_NS, unit="ns")

    async def send_bytes(self, values):
        for value in values:
            await self.send_byte(value)
