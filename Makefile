# SoC DFx agentic-AI verification (cocotb + Icarus), DUT = dfx_wrapped_soc
#   make                        # all DFx tests, waveforms on (WAVES=1)
#   make WAVES=0                # faster, no waveforms
#   make agent                  # full agentic loop (plan->patterns->sim->closure)
#   make agent-skip-sim         # offline: patterns + fault-sim + triage only
#   make experiments            # reproduce paper experiments (CSV + figures)
#   make paper                  # build IEEE TCAD draft PDF (needs tectonic)
#   COCOTB_TEST_FILTER=test_scan_ai_patterns make WAVES=0

TOPLEVEL_LANG = verilog
SIM          ?= icarus
WAVES        ?= 1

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

COMPILE_ARGS += -g2012

include $(shell cocotb-config --makefiles)/Makefile.sim

agent:
	/usr/bin/python3 -m ai_agent.orchestrator --target 0.95 --seed 42

agent-skip-sim:
	/usr/bin/python3 -m ai_agent.orchestrator --no-llm --skip-sim --target 0.95 --seed 42

experiments:
	/usr/bin/python3 experiments/run_experiments.py

paper:
	cd paper && tectonic main.tex

wave:
	fst2vcd $(PWD)/sim_build/$(TOPLEVEL).fst > $(PWD)/waves.vcd
	gtkwave $(PWD)/waves.vcd &

.PHONY: agent agent-skip-sim experiments paper wave
