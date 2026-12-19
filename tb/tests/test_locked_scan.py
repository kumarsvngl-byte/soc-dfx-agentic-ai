"""Locked-scan security tests for dfx_locked_soc (scan_chain_locked).

Verifies: power-up locked (no shift, scan_out=0), wrong keys rejected
with attempt counting, lockout after MAX_ATTEMPTS wrong tries (correct
key ignored), lock_cmd reset, correct-key unlock, shifted readout
integrity after unlock, relock blocks again.
"""
import os

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.scoreboard import resolve, sig_int
from dfx_tb.dfx_env import DfxEnv

KEY = int(os.environ.get("DFX_LOCK_KEY", "165"))          # 8'hA5
MAX_ATTEMPTS = int(os.environ.get("DFX_MAX_ATTEMPTS", "3"))
WIDTH = int(os.environ.get("DFX_CHAIN_LENGTH", "8"))
MASK = (1 << WIDTH) - 1


async def pulse_on_rising(dut, set_fn):
    """Drive signals on falling edge, hold through one rising edge."""
    await FallingEdge(dut.scan_clk)
    set_fn()
    await RisingEdge(dut.scan_clk)
    await Timer(1, unit="ns")


async def try_key(dut, key):
    def _set():
        dut.key_in.value = key
        dut.key_valid.value = 1
        dut.scan_en.value = 0
    await pulse_on_rising(dut, _set)
    dut.key_valid.value = 0
    await RisingEdge(dut.scan_clk)
    await Timer(1, unit="ns")


async def lock_cmd(dut):
    def _set():
        dut.lock_cmd.value = 1
        dut.scan_en.value = 0
    await pulse_on_rising(dut, _set)
    dut.lock_cmd.value = 0
    await RisingEdge(dut.scan_clk)
    await Timer(1, unit="ns")


@cocotb.test()
async def test_locked_powerup_blocks_shift(dut):
    env = DfxEnv(dut)
    await env.start()
    assert int(dut.locked.value) == 1, "must power up locked"
    assert int(dut.attempts.value) == 0
    # attempts to shift while locked must not change scan_out (reads 0);
    # drive scan_en/scan_in via the agent discipline (falling-edge setup)
    for _ in range(WIDTH):
        await pulse_on_rising(
            dut, lambda: (setattr(dut.scan_en, "value", 1),
                          setattr(dut.scan_in, "value", 1)))
    dut.scan_en.value = 0
    assert int(dut.scan_out.value) == 0, "locked scan_out must read 0"
    await env.shutdown()


@cocotb.test()
async def test_locked_wrong_key_lockout(dut):
    env = DfxEnv(dut)
    await env.start()
    wrong = (KEY + 1) & 0xFF
    for i in range(MAX_ATTEMPTS):
        await try_key(dut, wrong)
        assert int(dut.locked.value) == 1, f"wrong key #{i} unlocked!"
        assert int(dut.attempts.value) == i + 1
    assert int(dut.lockout.value) == 1, "lockout after MAX_ATTEMPTS"
    # correct key ignored during lockout
    await try_key(dut, KEY)
    assert int(dut.locked.value) == 1, "key accepted during lockout!"
    # lock_cmd (security controller) resets lockout + attempts
    await lock_cmd(dut)
    assert int(dut.lockout.value) == 0 and int(dut.attempts.value) == 0
    assert int(dut.locked.value) == 1
    await env.shutdown()


@cocotb.test()
async def test_locked_unlock_and_readout(dut):
    env = DfxEnv(dut)
    await env.start()
    await try_key(dut, KEY)
    assert int(dut.locked.value) == 0, "correct key did not unlock"
    pattern = 0xA5 & MASK if WIDTH == 8 else (0xA5A5A5A5 & MASK)
    got = await env.scan.run_pattern(pattern, source="locked_ok")
    assert got == pattern, f"post-unlock readout {got:#x} != {pattern:#x}"
    # relock blocks again
    await lock_cmd(dut)
    assert int(dut.locked.value) == 1
    await env.shutdown()
