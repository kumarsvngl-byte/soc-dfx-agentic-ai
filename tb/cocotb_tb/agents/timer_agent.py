"""Timer agent (monitor-only) for rtl/timer.v + soc_top.timer_irq / u_timer.

RTL reality (rtl/timer.v): 8-bit counter increments every clk; irq pulses
high for exactly 1 clk when the counter reaches 0xFF (every 256 cycles).
The strict pulse-width/period assertions live in checkers.TimerChecker;
this agent counts pulses and records periods for coverage.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge

from cocotb_tb.scoreboard import Scoreboard, resolve, sig_int


class TimerAgent:
    def __init__(self, dut, coverage):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("timer_agent")
        self.irq = resolve(dut, "timer_irq", "u_soc.timer_irq")
        self.clk = dut.clk
        self.rst = dut.rst
        self.sb = Scoreboard("timer_monitor", self.logger)
        self.scoreboards = [self.sb]
        self.pulse_count = 0
        self.periods = []

    def start(self, start_fn):
        start_fn(self._monitor())

    async def _monitor(self):
        prev_irq = 0
        cycles_since_pulse = None
        while True:
            await FallingEdge(self.clk)
            if sig_int(self.rst) == 1:
                prev_irq = 0
                cycles_since_pulse = None
                continue
            irq = sig_int(self.irq)
            if irq is None:
                self.sb.check(False, f"timer: X/Z on irq ({self.irq})")
                continue
            if cycles_since_pulse is not None:
                cycles_since_pulse += 1
            if irq == 1 and prev_irq == 0:              # rising pulse edge
                self.pulse_count += 1
                self.coverage.sample_timer_irq(self.pulse_count)
                if cycles_since_pulse is not None:
                    self.periods.append(cycles_since_pulse)
                cycles_since_pulse = 0
            prev_irq = irq
