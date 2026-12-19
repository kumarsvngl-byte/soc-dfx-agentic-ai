# SoC DFx agentic-AI verification (cocotb + Icarus), DUT = dfx_wrapped_soc
#   make                        # all DFx tests, waveforms on (WAVES=0)
#   make WAVES=0                # faster, no waveforms
#   make agent                  # full agentic loop (plan->patterns->sim->closure)
#   make agent-skip-sim         # offline: patterns + fault-sim + triage only
#   make experiments            # reproduce paper experiments (CSV + figures)
#   make paper                  # build IEEE TCAD draft PDF (needs tectonic)
#   COCOTB_TEST_FILTER=test_scan_ai_patterns make WAVES=0
#   make CHAIN_LEN=32 WAVES=0   # bigger SoC: 32-flop scan chain (also 64,128)
#   CHAIN_LEN=32 make agent     # agentic loop end-to-end at 32 flops

TOPLEVEL_LANG = verilog
SIM          ?= icarus
WAVES        ?= 1
CHAIN_LEN    ?= $(if $(DFX_CHAIN_LENGTH),$(DFX_CHAIN_LENGTH),8)
export DFX_CHAIN_LENGTH := $(CHAIN_LEN)

VERILOG_SOURCES = \
    $(PWD)/rtl/dfx_wrapped_soc.v \
    $(PWD)/rtl/soc_top.v \
    $(PWD)/rtl/uart.v \
    $(PWD)/rtl/spi.v \
    $(PWD)/rtl/gpio.v \
    $(PWD)/rtl/timer.v \
    $(PWD)/rtl/jtag_tap.v \
    $(PWD)/rtl/scan_chain.v

TOPLEVEL      = dfx_wrapped_soc
COCOTB_TEST_MODULES = test_dfx

COCOTB_RESULTS_FILE ?= $(PWD)/results.xml
export COVERAGE_FILE ?= $(PWD)/coverage.json
export PYTHONPATH := $(PWD):$(PWD)/tb:$(PWD)/tb/tests:$(PYTHONPATH)

COMPILE_ARGS += -g2012 -Pdfx_wrapped_soc.SCAN_WIDTH=$(CHAIN_LEN) -Pdfx_locked_soc.SCAN_WIDTH=$(CHAIN_LEN)

include $(shell cocotb-config --makefiles)/Makefile.sim

# Alternate-DUT suites (invoked explicitly; defined after the include so
# bare `make` still runs the default dfx_wrapped_soc suite above).
jtagfull:
	rm -rf $(PWD)/sim_build
	$(MAKE) -f $(shell cocotb-config --makefiles)/Makefile.sim \
	    TOPLEVEL=dfx_jtag_soc COCOTB_TEST_MODULES=test_jtag_full \
	    VERILOG_SOURCES="$(PWD)/rtl/dfx_jtag_soc.v $(PWD)/rtl/jtag_tap_full.v $(PWD)/rtl/scan_chain.v $(PWD)/rtl/soc_top.v $(PWD)/rtl/uart.v $(PWD)/rtl/spi.v $(PWD)/rtl/gpio.v $(PWD)/rtl/timer.v $(PWD)/rtl/jtag_tap.v" \
	    WAVES=0

chiplet:
	rm -rf $(PWD)/sim_build
	$(MAKE) -f $(shell cocotb-config --makefiles)/Makefile.sim \
	    TOPLEVEL=chiplet_dft_top COCOTB_TEST_MODULES=test_chiplet_dft \
	    VERILOG_SOURCES="$(PWD)/rtl/chiplet_dft_top.v $(PWD)/rtl/jtag_tap_full.v $(PWD)/rtl/scan_chain_locked.v $(PWD)/rtl/scan_chain.v $(PWD)/rtl/soc_top.v $(PWD)/rtl/uart.v $(PWD)/rtl/spi.v $(PWD)/rtl/gpio.v $(PWD)/rtl/timer.v $(PWD)/rtl/jtag_tap.v" \
	    WAVES=0

locked:
	rm -rf $(PWD)/sim_build
	$(MAKE) -f $(shell cocotb-config --makefiles)/Makefile.sim \
	    TOPLEVEL=dfx_locked_soc COCOTB_TEST_MODULES=test_locked_scan \
	    VERILOG_SOURCES="$(PWD)/rtl/dfx_locked_soc.v $(PWD)/rtl/scan_chain_locked.v $(PWD)/rtl/soc_top.v $(PWD)/rtl/uart.v $(PWD)/rtl/spi.v $(PWD)/rtl/gpio.v $(PWD)/rtl/timer.v $(PWD)/rtl/jtag_tap.v" \
	    WAVES=0

agent:
	/usr/bin/python3 -m ai_agent.orchestrator --target 0.95 --seed 42

agent-skip-sim:
	/usr/bin/python3 -m ai_agent.orchestrator --no-llm --skip-sim --target 0.95 --seed 42

experiments:
	/usr/bin/python3 experiments/run_experiments.py

paper:
	cd paper && tectonic main.tex

paper-check:
	/usr/bin/python3 experiments/check_paper.py

paper-access:
	cd paper/access && tectonic main_access.tex

integrity:
	/usr/bin/python3 experiments/integrity_check.py

wave:
	fst2vcd $(PWD)/sim_build/$(TOPLEVEL).fst > $(PWD)/waves.vcd
	gtkwave $(PWD)/waves.vcd &

.PHONY: agent agent-skip-sim experiments paper paper-check paper-access integrity wave locked jtagfull chiplet
