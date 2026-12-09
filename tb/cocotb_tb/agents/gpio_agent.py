"""GPIO agent (monitor-only) for rtl/gpio.v + soc_top.gpio_data (internal wire).

RTL reality (rtl/gpio.v): gpio_data increments by 1 every clk, 0 in reset,
wraps 0xFF -> 0x00.  The signal is internal to soc_top, so the monitor
reads it hierarchically (dut.gpio_data) and feeds coverage.  The strict
increment assertion lives in checkers.GpioChecker.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge

from cocotb_tb.scoreboard import Scoreboard, resolve, sig_int


class GpioAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("gpio_agent")
        self.data = resolve(dut, "gpio_data", "u_soc.gpio_data")
        self.clk = dut.clk
        self.rst = dut.rst
        self.sb = Scoreboard("gpio_monitor", self.logger)
        self.scoreboards = [self.sb]
        self.samples = 0
        self.wraps = 0

    def start(self, start_fn):
        start_fn(self._monitor())

    async def _monitor(self):
        prev = None
        while True:
            await FallingEdge(self.clk)
            if sig_int(self.rst) == 1:
                prev = sig_int(self.data)   # may still be X before 1st reset edge
                continue
            value = sig_int(self.data)
            if value is None:
                self.sb.check(False, f"gpio: X/Z on gpio_data ({self.data})")
                continue
            self.samples += 1
            wrapped = (prev == 0xFF and value == 0x00)
            if wrapped:
                self.wraps += 1
            self.coverage.sample_gpio_value(value, wrapped=wrapped)
            prev = value
