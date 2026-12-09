"""SPI agent for rtl/spi.v + soc_top.spi_mosi/spi_miso.

RTL reality (rtl/spi.v): ``miso <= mosi`` every clk (1-cycle pipeline).
Checked at two levels:
  * cycle level - miso (falling-edge sample) == mosi sampled previous cycle
  * byte level  - driver queues each expected byte; the monitor collects
                  the 8 miso bits (MSB first, offset by the 1-cycle delay)
                  and compares the assembled byte.
Bits are driven on falling clk edges, idle mosi = 0.  One driver task at a
time (send_byte/send_bytes must not be called concurrently).
"""
import logging

import cocotb
from cocotb.queue import Queue
from cocotb.triggers import FallingEdge, Timer

from cocotb_tb.scoreboard import Scoreboard, sig_int


class SpiAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("spi_agent")
        self.mosi = dut.spi_mosi
        self.miso = dut.spi_miso
        self.clk = dut.clk
        self.rst = dut.rst
        self.cycle_sb = Scoreboard("spi_cycle", self.logger)
        self.byte_sb = Scoreboard("spi_byte", self.logger)
        self.scoreboards = [self.cycle_sb, self.byte_sb]
        self._byte_queue = Queue(maxsize=0)
        self.is_random = False

    def start(self, start_fn):
        start_fn(self._cycle_monitor())
        start_fn(self._byte_monitor())

    # ---- monitors ---------------------------------------------------------
    async def _cycle_monitor(self):
        prev_mosi = None
        while True:
            await FallingEdge(self.clk)
            await Timer(1, unit="ns")   # sample after driver has assigned mosi
            if sig_int(self.rst) == 1:
                prev_mosi = None
                continue
            cur_mosi = sig_int(self.mosi)
            if prev_mosi is not None:
                self.cycle_sb.check(sig_int(self.miso) == prev_mosi,
                                    f"cycle: miso={self.miso} expected prev mosi={prev_mosi}")
            prev_mosi = cur_mosi

    async def _byte_monitor(self):
        while True:
            expected = await self._byte_queue.get()
            # Driver drives bit7 at the next falling edge; miso reflects it
            # one cycle later. Skip the first (idle) sample, collect 8 bits.
            await FallingEdge(self.clk)
            await Timer(1, unit="ns")
            value = 0
            for _ in range(8):
                await FallingEdge(self.clk)
                await Timer(1, unit="ns")
                bit = sig_int(self.miso)
                if bit is None:
                    self.byte_sb.check(False, "spi: X on miso during byte transfer")
                    bit = 0
                value = (value << 1) | (bit & 1)
            self.coverage.sample_spi_byte(value, is_random=self.is_random)
            self.byte_sb.expect(expected)
            self.byte_sb.got(value)

    # ---- driver -----------------------------------------------------------
    async def send_byte(self, value):
        value &= 0xFF
        self._byte_queue.put_nowait(value)
        for i in range(7, -1, -1):                      # MSB first
            await FallingEdge(self.clk)
            self.mosi.value = (value >> i) & 1
        await FallingEdge(self.clk)
        self.mosi.value = 0                             # idle

    async def send_bytes(self, values):
        for value in values:
            await self.send_byte(value)
