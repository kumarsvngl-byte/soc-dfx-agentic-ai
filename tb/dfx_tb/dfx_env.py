"""DFx environment: the SoC environment + scan agent on dfx_wrapped_soc."""
import cocotb

from cocotb_tb.env import SocEnv
from cocotb_tb.scoreboard import resolve
from dfx_tb.agents.scan_agent import ScanAgent


class DfxEnv(SocEnv):
    def __init__(self, dut):
        super().__init__(dut)
        self.scan = ScanAgent(dut, self.coverage)
        self.agents.append(self.scan)   # started + scoreboard-checked by SocEnv

    async def start(self):
        dut = self.dut
        dut.scan_clk.value = 0
        dut.scan_en.value = 0
        dut.scan_in.value = 0
        dut.test_mode.value = 0
        # scan_chain.v has no initial value; deposit 0 so the model matches
        # from cycle 0 (the X-flush handling in ScanAgent covers the rest).
        try:
            resolve(dut, "u_scan.scan_reg").value = 0
            self.scan.model = 0
            self.logger.warning(
                "Deposited initial scan_reg=0 (scan_chain.v has no initial value)")
        except Exception as exc:
            self.logger.warning(f"Could not deposit scan_reg initial value: {exc}")
        await super().start()
