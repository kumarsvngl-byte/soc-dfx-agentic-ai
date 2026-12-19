"""Full IEEE 1149.1 TAP driver for jtag_tap_full (inside dfx_jtag_soc).

TDO is driven on falling TCK and sampled just before rising TCK.
Navigation helpers use the standard TMS sequences; every step also
checks the observed state against a Python TAP model (16 states,
encodings from the standard's state-assignment table).
"""
import logging

from cocotb.triggers import FallingEdge, RisingEdge, Timer

from cocotb_tb.scoreboard import Scoreboard, resolve, sig_int

# standard state encodings (DCBA)
TLR, RTI, SELDR, CAPDR, SHIFTDR = 0xF, 0xC, 0x7, 0x6, 0x2
EXIT1DR, PAUSEDR, EXIT2DR, UPDTDR = 0x1, 0x3, 0x0, 0x5
SELIR, CAPIR, SHIFTIR, EXIT1IR = 0x4, 0xE, 0xA, 0x9
PAUSEIR, EXIT2IR, UPDTIR = 0xB, 0x8, 0xD

# TMS -> next state per current state (standard transitions)
NEXT = {
    TLR:     {0: RTI, 1: TLR},
    RTI:     {0: RTI, 1: SELDR},
    SELDR:   {0: CAPDR, 1: SELIR},
    CAPDR:   {0: SHIFTDR, 1: EXIT1DR},
    SHIFTDR: {0: SHIFTDR, 1: EXIT1DR},
    EXIT1DR: {0: PAUSEDR, 1: UPDTDR},
    PAUSEDR: {0: PAUSEDR, 1: EXIT2DR},
    EXIT2DR: {0: SHIFTDR, 1: UPDTDR},
    UPDTDR:  {0: RTI, 1: SELDR},
    SELIR:   {0: CAPIR, 1: TLR},
    CAPIR:   {0: SHIFTIR, 1: EXIT1IR},
    SHIFTIR: {0: SHIFTIR, 1: EXIT1IR},
    EXIT1IR: {0: PAUSEIR, 1: UPDTIR},
    PAUSEIR: {0: PAUSEIR, 1: EXIT2IR},
    EXIT2IR: {0: SHIFTIR, 1: UPDTIR},
    UPDTIR:  {0: RTI, 1: SELDR},
}

IR_EXTEST, IR_IDCODE, IR_SAMPLE, IR_BYPASS = 0b00000, 0b00001, 0b00010, 0b11111


class JtagFullAgent:
    def __init__(self, dut, coverage, instance="u_jtag_full"):
        self.dut = dut
        self.coverage = coverage
        self.logger = logging.getLogger("jtag_full_agent")
        self.tck = dut.tck
        self.tms = dut.tms
        self.tdi = dut.tdi
        self.tdo = dut.tdo
        self.state_reg = resolve(dut, f"{instance}.state")
        self.sb = Scoreboard("jtag_tap_fsm", self.logger)
        self.scoreboards = [self.sb]
        self.model_state = TLR
        self.visited = set()

    def start(self, start_fn):
        pass  # test drives TCK explicitly via cycle()

    def state(self):
        return sig_int(self.state_reg)

    async def cycle(self, tms, tdi=0):
        """Advance one TCK cycle. TDO of the *current* (pre-advance) state
        is sampled just after the falling edge (TDO updates there);
        returns it. Post-rise state is model-checked."""
        await FallingEdge(self.tck)
        await Timer(1, unit="ns")
        tdo_now = sig_int(self.tdo)
        self.tms.value = tms
        self.tdi.value = tdi & 1
        await RisingEdge(self.tck)
        await Timer(1, unit="ns")
        self.model_state = NEXT[self.model_state][tms]
        actual = self.state()
        self.sb.check(actual == self.model_state,
                      f"TAP state mismatch: got {actual} model {self.model_state}")
        self.visited.add(self.model_state)
        self.coverage.hit(f"jtag_state_{self.model_state:x}")
        return tdo_now

    async def sample_now(self):
        """Sample TDO in the current state without advancing (call right
        after entering a shift state, before its falling edge drives)."""
        await FallingEdge(self.tck)
        await Timer(1, unit="ns")
        return sig_int(self.tdo)

    async def reset_tap(self):
        self.dut.trst_n.value = 0
        await Timer(30, unit="ns")
        self.dut.trst_n.value = 1
        self.model_state = TLR
        for _ in range(5):
            await self.cycle(1, 0)
        await self.cycle(0, 0)  # TLR -> RTI
        await Timer(20, unit="ns")

    async def goto_shift_dr(self):
        await self.cycle(1, 0)   # RTI -> SELDR
        await self.cycle(0, 0)   # SELDR -> CAPDR
        await self.cycle(0, 0)   # CAPDR -> SHIFTDR

    async def goto_shift_ir(self):
        await self.cycle(1, 0)   # RTI -> SELDR
        await self.cycle(1, 0)   # SELDR -> SELIR
        await self.cycle(0, 0)   # SELIR -> CAPIR
        await self.cycle(0, 0)   # CAPIR -> SHIFTIR

    async def exit_to_update(self):
        # Caller has already exited SHIFT on the last bit (now in EXIT1).
        await self.cycle(1, 0)   # EXIT1 -> UPDATE
        await self.cycle(0, 0)   # UPDATE -> RTI

    async def shift_ir(self, opcode):
        await self.goto_shift_ir()
        out = 0
        for i in range(5):
            # first cycle: we are already in SHIFT-IR; falling edge drives
            # ir[0], sample it, then advance with opcode bit i on TDI
            bit = await self.sample_now() if i == 0 else None
            if i == 0:
                self.tms.value = 0
                self.tdi.value = opcode & 1
                await RisingEdge(self.tck)
                await Timer(1, unit="ns")
                self.model_state = NEXT[self.model_state][0]
                self.sb.check(self.state() == self.model_state,
                              "TAP state mismatch in shift_ir")
                self.visited.add(self.model_state)
            else:
                bit = await self.cycle(1 if i == 4 else 0, (opcode >> i) & 1)
            out |= ((bit or 0) & 1) << i
        await self.exit_to_update()
        return out

    async def shift_dr_bits(self, bits):
        """bits: list LSB-first presented on TDI. Returns TDO bits."""
        await self.goto_shift_dr()
        out = []
        for i, b in enumerate(bits):
            last = (i == len(bits) - 1)
            if i == 0:
                bit = await self.sample_now()
                self.tms.value = 1 if last else 0
                self.tdi.value = b & 1
                await RisingEdge(self.tck)
                await Timer(1, unit="ns")
                self.model_state = NEXT[self.model_state][1 if last else 0]
                self.sb.check(self.state() == self.model_state,
                              "TAP state mismatch in shift_dr")
                self.visited.add(self.model_state)
                out.append(bit)
            else:
                out.append(await self.cycle(1 if last else 0, b))
        await self.exit_to_update()
        return out

    async def read_idcode(self):
        await self.shift_ir(IR_IDCODE)
        bits = await self.shift_dr_bits([0] * 32)
        val = 0
        for i, b in enumerate(bits):
            val |= ((b or 0) & 1) << i
        return val

    async def bypass_cycle(self, value):
        await self.shift_ir(IR_BYPASS)
        bits = await self.shift_dr_bits([(value >> i) & 1 for i in range(8)])
        val = 0
        for i, b in enumerate(bits):
            val |= ((b or 0) & 1) << i
        return val

    async def sample_bsr(self):
        await self.shift_ir(IR_SAMPLE)
        bits = await self.shift_dr_bits([0] * 8)
        val = 0
        for i, b in enumerate(bits):
            val |= ((b or 0) & 1) << i
        return val

    async def extest_drive(self, value):
        await self.shift_ir(IR_EXTEST)
        await self.shift_dr_bits([(value >> i) & 1 for i in range(8)])
        return sig_int(self.dut.b_po)
