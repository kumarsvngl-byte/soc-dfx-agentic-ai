"""Protocol checkers / assertion monitors.

These run independently of the agents' scoreboards (defence in depth):
reset values, X-propagation, clock period, GPIO increment, timer IRQ
width/period and JTAG FSM sanity.  Errors are collected and reported by
the environment at shutdown; known stub-RTL limitations are warnings.
"""
import logging

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge
from cocotb.utils import get_sim_time

from cocotb_tb.scoreboard import resolve, sig_int, sig_is_x

CLK_PERIOD_NS = 10


class CheckerBase:
    def __init__(self, name, dut):
        self.name = name
        self.dut = dut
        self.logger = logging.getLogger(f"checker_{name}")
        self.errors = []
        self.warnings = []
        self.checks = 0
        self._warned = set()

    def check(self, condition, message):
        self.checks += 1
        if not condition:
            self.errors.append(message)
            self.logger.error(f"[checker:{self.name}] {message}")
        return bool(condition)

    def warn_once(self, key, message):
        if key not in self._warned:
            self._warned.add(key)
            self.warnings.append(message)
            self.logger.warning(f"[checker:{self.name}] {message}")


class ResetChecker(CheckerBase):
    """During rst=1 (after a full reset cycle): tx=1, miso=0, gpio=0, irq=0."""

    def __init__(self, dut, coverage):
        super().__init__("reset", dut)
        self.coverage = coverage
        self.gpio_data = resolve(dut, "gpio_data", "u_soc.gpio_data")
        self.timer_irq_int = resolve(dut, "u_timer.irq", "u_soc.u_timer.irq")

    async def run(self):
        prev_rst = 0
        while True:
            await FallingEdge(self.dut.clk)
            rst = sig_int(self.dut.rst)
            if rst == 1 and prev_rst == 1:
                self.check(sig_int(self.dut.uart_tx) == 1,
                           f"reset: uart_tx={self.dut.uart_tx} expected 1")
                self.check(sig_int(self.dut.spi_miso) == 0,
                           f"reset: spi_miso={self.dut.spi_miso} expected 0")
                self.check(sig_int(self.gpio_data) == 0,
                           f"reset: gpio_data={self.gpio_data} expected 0")
                try:
                    irq = sig_int(self.timer_irq_int)
                except Exception:
                    irq = None
                self.check(irq == 0, f"reset: timer irq={irq} expected 0")
                self.coverage.hit("reset_values_checked")
            prev_rst = rst if rst is not None else 0


class XPropagationChecker(CheckerBase):
    """No X/Z on primary outputs once running."""

    def __init__(self, dut):
        super().__init__("xprop", dut)
        self.gpio_data = resolve(dut, "gpio_data", "u_soc.gpio_data")

    async def run(self):
        while True:
            await FallingEdge(self.dut.clk)
            if sig_int(self.dut.rst) == 1:
                continue
            self.check(not sig_is_x(self.dut.uart_tx),
                       f"xprop: uart_tx is X/Z ({self.dut.uart_tx})")
            self.check(not sig_is_x(self.dut.spi_miso),
                       f"xprop: spi_miso is X/Z ({self.dut.spi_miso})")
            self.check(not sig_is_x(self.gpio_data),
                       f"xprop: gpio_data is X/Z ({self.gpio_data})")


class ClockChecker(CheckerBase):
    """System clock period must stay at CLK_PERIOD_NS."""

    def __init__(self, dut):
        super().__init__("clock", dut)

    async def run(self):
        prev = None
        while True:
            await RisingEdge(self.dut.clk)
            now = get_sim_time(unit="ns")
            if prev is not None:
                delta = now - prev
                self.check(abs(delta - CLK_PERIOD_NS) < 0.01,
                           f"clock: period {delta} ns expected {CLK_PERIOD_NS} ns")
            prev = now


class GpioChecker(CheckerBase):
    """gpio_data increments by exactly 1 per clk (mod 256), 0 in reset."""

    def __init__(self, dut):
        super().__init__("gpio", dut)
        self.gpio_data = resolve(dut, "gpio_data", "u_soc.gpio_data")

    async def run(self):
        expected = 0
        resync = True   # first sample after reset deassert is re-synced
        while True:
            await FallingEdge(self.dut.clk)
            if sig_int(self.dut.rst) == 1:
                resync = True
                continue
            value = sig_int(self.gpio_data)
            if value is None:
                self.check(False, "gpio: X/Z on gpio_data")
                resync = True
                continue
            if resync:
                expected = (value + 1) & 0xFF
                resync = False
                continue
            self.check(value == expected,
                       f"gpio: gpio_data={value} expected {expected}")
            expected = (value + 1) & 0xFF


class TimerChecker(CheckerBase):
    """irq: 1-clk pulse, period 256 cycles, only when counter wraps from 0xFF."""

    def __init__(self, dut, coverage):
        super().__init__("timer", dut)
        self.coverage = coverage
        self.timer_irq = resolve(dut, "timer_irq", "u_soc.timer_irq")
        self.counter = resolve(dut, "u_timer.counter", "u_soc.u_timer.counter")

    async def run(self):
        prev_irq = 0
        cycles = None       # cycles since reset deassert / last pulse
        pulses = 0
        while True:
            await FallingEdge(self.dut.clk)
            if sig_int(self.dut.rst) == 1:
                prev_irq = 0
                cycles = None
                continue
            irq = sig_int(self.timer_irq)
            if irq is None:
                self.check(False, "timer: X/Z on timer_irq")
                continue
            if cycles is None:
                cycles = 0
                prev_irq = irq
                continue
            cycles += 1
            if irq == 1 and prev_irq == 0:
                pulses += 1
                try:
                    counter = sig_int(self.counter)
                except Exception:
                    counter = None
                self.check(counter == 0,
                           f"timer: at irq pulse counter={counter} expected 0 (wrapped from 0xFF)")
                if pulses >= 2:
                    self.check(cycles == 256,
                               f"timer: irq period {cycles} cycles expected 256")
                    if cycles == 256:
                        self.coverage.hit("timer_256_cycle_period")
                cycles = 0
            elif irq == 1 and prev_irq == 1:
                self.check(False, "timer: irq pulse wider than 1 clk cycle")
            prev_irq = irq


class JtagChecker(CheckerBase):
    """TAP state sanity; warns (not errors) about known stub limitations."""

    def __init__(self, dut):
        super().__init__("jtag", dut)
        self.tap_state = resolve(dut, "u_jtag.state", "u_soc.u_jtag.state")

    async def run(self):
        shift_cycles = 0
        while True:
            await FallingEdge(self.dut.tck)
            try:
                state = sig_int(self.tap_state)
            except Exception:
                state = None
            if state is None:
                self.warn_once("x_state", "jtag: TAP state is X (uninitialized reg / missing reset in rtl/jtag_tap.v)")
                shift_cycles = 0
                continue
            self.check(state in (0, 1, 2), f"jtag: illegal TAP state {state}")
            if state == 2:
                shift_cycles += 1
                if shift_cycles == 1000:
                    self.warn_once(
                        "stuck_shift_dr",
                        "jtag: TAP stuck in SHIFT_DR for 1000 tck cycles - "
                        "rtl/jtag_tap.v has no SHIFT_DR exit (known stub limitation)")
            else:
                shift_cycles = 0
