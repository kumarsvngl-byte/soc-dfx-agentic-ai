"""SoC environment: clock/reset generation, agent + checker startup,
coverage merge, and the shutdown pass/fail verdict for a test.
"""
import logging
import os

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.agents.gpio_agent import GpioAgent
from cocotb_tb.agents.jtag_agent import JtagAgent
from cocotb_tb.agents.spi_agent import SpiAgent
from cocotb_tb.agents.timer_agent import TimerAgent
from cocotb_tb.agents.uart_agent import UartAgent
from cocotb_tb.checkers import (ClockChecker, GpioChecker, JtagChecker,
                                ResetChecker, TimerChecker, XPropagationChecker)
from cocotb_tb.coverage import Coverage


class SocEnv:
    def __init__(self, dut):
        self.dut = dut
        self.logger = logging.getLogger("soc_env")
        self.coverage = Coverage()

        self.uart = UartAgent(dut, self.coverage)
        self.spi = SpiAgent(dut, self.coverage)
        self.gpio = GpioAgent(dut, self.coverage)
        self.timer = TimerAgent(dut, self.coverage)
        self.jtag = JtagAgent(dut, self.coverage)
        self.agents = [self.uart, self.spi, self.gpio, self.timer, self.jtag]

        self.checkers = [
            ResetChecker(dut, self.coverage),
            XPropagationChecker(dut),
            ClockChecker(dut),
            GpioChecker(dut),
            TimerChecker(dut, self.coverage),
            JtagChecker(dut),
        ]
        self._tasks = []

    # ---- lifecycle ---------------------------------------------------------
    def _start(self, coro):
        task = cocotb.start_soon(coro)
        self._tasks.append(task)
        return task

    async def _clock_loop(self):
        while True:
            self.dut.clk.value = 0
            await Timer(5, unit="ns")
            self.dut.clk.value = 1
            await Timer(5, unit="ns")

    async def start(self):
        dut = self.dut
        dut.clk.value = 0
        dut.rst.value = 1
        dut.uart_rx.value = 1     # UART idle
        dut.spi_mosi.value = 0    # SPI idle
        dut.tck.value = 0
        dut.tms.value = 1
        dut.tdi.value = 0

        # rtl/jtag_tap.v never initializes its state/tdo registers (they are
        # X in simulation and the FSM could never leave X).  Deposit the
        # power-on state here so the TAP is testable; flagged in README.
        try:
            from cocotb_tb.scoreboard import resolve
            resolve(dut, "u_jtag.state", "u_soc.u_jtag.state").value = 0
            resolve(dut, "u_jtag.tdo", "u_soc.u_jtag.tdo").value = 0
            self.logger.warning(
                "Deposited initial JTAG state RESET/tdo=0 (rtl/jtag_tap.v "
                "has no initial/reset value for these registers)")
        except Exception as exc:  # pragma: no cover - simulator dependent
            self.logger.warning(f"Could not deposit JTAG initial state: {exc}")

        self._start(self._clock_loop())
        for agent in self.agents:
            agent.start(self._start)
        for checker in self.checkers:
            self._start(checker.run())

        # Reset pulse: hold rst for 3 rising edges, deassert on falling edge.
        for _ in range(3):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.rst.value = 0
        self.coverage.hit("reset_asserted")
        self.logger.info("SoC environment started, reset released")

    async def shutdown(self, settle_ns=2500):
        """Let in-flight decodes finish, stop TB processes, verdict."""
        await Timer(settle_ns, unit="ns")

        scoreboards = [sb for agent in self.agents for sb in agent.scoreboards]
        for sb in scoreboards:
            sb.finish()

        for task in self._tasks:
            try:
                task.kill()
            except Exception:
                try:
                    task.cancel()
                except Exception:
                    pass

        errors = []
        for sb in scoreboards:
            self.logger.info(sb.report())
            errors.extend(f"{sb.name}: {e}" for e in sb.errors)
        for checker in self.checkers:
            self.logger.info(f"checker {checker.name}: {checker.checks} checks, "
                             f"{len(checker.errors)} errors, {len(checker.warnings)} warnings")
            errors.extend(f"checker:{checker.name}: {e}" for e in checker.errors)
            for w in checker.warnings:
                self.logger.warning(w)

        self.logger.info("\n" + self.coverage.report_text())
        cov_path = os.environ.get("COVERAGE_FILE") or os.path.join(os.getcwd(), "coverage.json")
        self.coverage.write_json(cov_path)
        self.logger.info(f"Coverage merged into {cov_path}")

        assert not errors, "SoC test FAILED with errors:\n" + "\n".join(errors)
        self.logger.info("SoC test PASSED (all scoreboards/checkers clean)")

    # ---- stimulus helpers ----------------------------------------------------
    async def wait_cycles(self, n):
        for _ in range(n):
            await RisingEdge(self.dut.clk)

    async def apply_reset(self):
        """Mid-simulation reset (call while buses are idle)."""
        dut = self.dut
        await FallingEdge(dut.clk)
        dut.rst.value = 1
        self.coverage.hit("reset_mid_simulation")
        for _ in range(5):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.rst.value = 0
        self.logger.info("Mid-simulation reset applied and released")
