"""DFx cocotb tests for dfx_wrapped_soc (SoC + scan chain + JTAG TAP).

Scan patterns can be supplied by the AI pattern agent via
DFX_PATTERNS_JSON (default: ../patterns.json if present).
"""
import json
import os
import random

import cocotb

from cocotb_tb.scoreboard import sig_is_x
from dfx_tb.dfx_env import DfxEnv

DEFAULT_PATTERNS = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x3C, 0x01, 0x80]
CHAIN_LENGTH = int(os.environ.get("DFX_CHAIN_LENGTH", "8"))
CHAIN_MASK = (1 << CHAIN_LENGTH) - 1


def load_ai_patterns():
    path = os.environ.get("DFX_PATTERNS_JSON") or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "..", "patterns.json")
    path = os.path.abspath(path)
    if os.path.exists(path):
        with open(path) as fh:
            data = json.load(fh)
        return [int(p) & CHAIN_MASK for p in data.get("patterns", [])], path
    return [p & CHAIN_MASK for p in DEFAULT_PATTERNS], "(built-in defaults)"


@cocotb.test()
async def test_scan_directed_patterns(dut):
    env = DfxEnv(dut)
    await env.start()
    for value in DEFAULT_PATTERNS:
        got = await env.scan.run_pattern(value)
        assert got == value, f"scan: expected 0x{value:02X} got 0x{got:02X}"
    await env.shutdown()


@cocotb.test()
async def test_scan_ai_patterns(dut):
    """Patterns generated/compacted by the AI pattern agent (fault-sim)."""
    env = DfxEnv(dut)
    await env.start()
    patterns, path = load_ai_patterns()
    env.logger.info(f"Running {len(patterns)} AI patterns from {path}")
    assert patterns, "no patterns in file"
    for value in patterns:
        got = await env.scan.run_pattern(value, source="ai_pattern")
        assert got == value, f"scan AI pattern: expected 0x{value:02X} got 0x{got:02X}"
    await env.shutdown()


@cocotb.test()
async def test_scan_random_patterns(dut):
    env = DfxEnv(dut)
    await env.start()
    rng = random.Random(int(os.environ.get("SEED", "42")))
    for _ in range(16):
        value = rng.randrange(1 << CHAIN_LENGTH)
        got = await env.scan.run_pattern(value, source="random")
        assert got == value, f"scan random: expected 0x{value:02X} got 0x{got:02X}"
    await env.shutdown()


@cocotb.test()
async def test_scan_fault_injection(dut):
    """In-sim stuck-at injection: corrupted flop must be detected on readout."""
    env = DfxEnv(dut)
    await env.start()
    cases = [(0xA5, 0, 0), (0xA5, 7, 0), (0x00, 3, 1), (0xFF, 5, 0)]
    if CHAIN_LENGTH > 8:  # top flop of larger chains (deposit stuck opposite bit)
        cases.append((0xA5, CHAIN_LENGTH - 1, 1))
    for value, bit, stuck in cases:
        detected, got = await env.scan.fault_inject_and_readout(value, bit, stuck)
        assert detected, (f"fault NOT detected: pattern=0x{value:02X} "
                          f"bit{bit} stuck-at-{stuck} readback=0x{got:02X}")
    await env.shutdown()


@cocotb.test()
async def test_scan_capture_hold(dut):
    """scan_en=0 (capture/hold): register and scan_out must be stable."""
    env = DfxEnv(dut)
    await env.start()
    await env.scan.load(0xA5)
    await env.scan.hold_cycles(16)
    got = await env.scan.readout()
    assert got == 0xA5, f"scan hold: expected 0xA5 got 0x{got:02X}"
    await env.shutdown()


@cocotb.test()
async def test_scan_xprop_after_flush(dut):
    env = DfxEnv(dut)
    await env.start()
    await env.scan.load(0x00)          # flush the chain
    assert not sig_is_x(dut.scan_out), f"scan_out still X after flush ({dut.scan_out})"
    await env.shutdown()


@cocotb.test()
async def test_jtag_dfx_boundary_shift(dut):
    """JTAG TAP as DFx access path: navigate to SHIFT_DR and shift patterns."""
    env = DfxEnv(dut)
    await env.start()
    await env.jtag.reset_tap()
    assert env.jtag.state() == 2, f"TAP state={env.jtag.state()} expected SHIFT_DR(2)"
    patterns, _ = load_ai_patterns()
    for value in patterns[:3]:
        # JtagAgent.shift_byte is an 8-bit DR stub: shift the low byte
        # (at CHAIN_LENGTH=8 the AI patterns are already single bytes).
        byte = value & 0xFF
        got = await env.jtag.shift_byte(byte)
        assert got == byte, f"jtag shift: expected 0x{byte:02X} got 0x{got:02X}"
    await env.shutdown()


@cocotb.test()
async def test_scan_concurrent_functional(dut):
    """DFx isolation: scanning while UART/SPI functional traffic runs."""
    env = DfxEnv(dut)
    await env.start()
    uart_task = cocotb.start_soon(env.uart.send_bytes([0x41, 0x42, 0x43]))
    spi_task = cocotb.start_soon(env.spi.send_bytes([0x11, 0x22, 0x33]))
    patterns, _ = load_ai_patterns()
    for value in patterns[:4]:
        got = await env.scan.run_pattern(value, source="ai_pattern")
        assert got == value, f"concurrent scan: expected 0x{value:02X} got 0x{got:02X}"
    await uart_task
    await spi_task
    await env.shutdown()
