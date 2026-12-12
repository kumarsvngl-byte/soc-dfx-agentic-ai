# AGENTS.md — Soc DFX Agentic AI (OpenCode context)

You are working in the **soc-dfx-agentic-ai** repo: agentic-AI SoC
DFx (scan/JTAG/test-mode) verification + IEEE TCAD paper draft.
This file auto-loads when OpenCode opens here. **On session start,
restore context with limited scope — do not recap the whole repo:**

## Session-start restore protocol (save/restore)

1. If `results/blackboard.json` exists, get the limited-scope recap:
   `python3 -m ai_agent.orchestrator --history`
   (iterations, last fault coverage, patterns, undetected faults,
   DFx coverage/gaps, diagnosis, top triage issue, archived runs).
2. Skim `results/dfx_report.md` (last run) only if more detail is needed.
3. Continue work with savepoint semantics:
   - `--resume` — restore blackboard, continue iteration numbering,
     reuse prior patterns + targeted candidates for undetected faults.
   - fresh run (no flag) — previous savepoint is archived to
     `results/history/run_<timestamp>.json`, never silently lost.
   - `--history` — recap only, exits, no planning/simulation.
4. Full restore script: `source ./restore_opencode.sh [--continue|--no-launch]`
   (see `OPENCODE_README.md`). Ask the user before rerunning the full
   cocotb sim (`make agent`); `make agent-skip-sim` is the fast offline path.

## What this is

- `rtl/` — `soc_top` (UART/SPI/GPIO/Timer/JTAG) + `scan_chain` (8 flops)
  in `dfx_wrapped_soc`. Known stub limits (TB deposits around them):
  `scan_reg` no initial/reset; `jtag_tap` no SHIFT_DR exit, uninitialised
  `state`/`tdo`. Instance names (`u_soc.u_jtag`, `u_scan.scan_reg`, …)
  are a testbench contract — do not rename casually.
- `ai_agent/` — Planner, Pattern (+ `fault_sim`, exact vs RTL), Executor,
  Coverage, Diagnosis, Triage agents; `tools.py` (pure JSON helpers),
  `llm.py` (only LLM-calling module; optional Gemini, offline-safe),
  `blackboard.py` (shared memory + save/recap), `orchestrator.py` (loop).
  Closure gate: sim passed AND fault coverage ≥ target. LLM never gates.
- `tb/` — cocotb functional env (`cocotb_tb`: agents/checkers/coverage
  reused from the SoC testbench) + `dfx_tb` ScanAgent + `tests/test_dfx.py`
  (8 DFx tests). Run: `make WAVES=0`.
- `experiments/` — `run_experiments.py` regenerates paper E1–E6
  (`experiments/results/`, `paper/figs/`).
- `paper/` — IEEE TCAD draft `main.tex` (IEEEtran, CC BY 4.0; code MIT).
  Author/affiliation/funding are TODO placeholders — do not invent them.
- `docs/` — architecture doc + flow diagram (`dfx_agentic_flow.svg/png`).

## Verified baselines (regenerate, don't hand-edit artifacts)

- Pattern `0x55` (1 of 73 candidates) → 18/18 stuck-at faults, 100%.
- Exhaustive: 254/256 patterns detect all faults (all but `0x00`/`0xFF`).
- Cocotb DFx regression 8/8 PASS; DFx coverage bins 11/12
  (gap `jtag_shifted_32_bits`, advisory/non-gating).
- Diagnosis: truth-in-suspect-set 100% both models; deposit
  singleton-exact 62/64; persistent avg suspects 2.78 after fusion.
- Scalability: 1 pattern selected at n=8..128; bit-parallel fault-sim
  36× faster than reference at n=32, 0.55 s at n=64, 4.3 s at n=128.
- Bigger chains: `make CHAIN_LEN=32|64 WAVES=0` passes 8/8;
  full agent loop passes at 8 and 32 (`DFX_CHAIN_LENGTH=32 make agent`).
  Always `make clean` when switching CHAIN_LEN (stale-build trap;
  ExecutorAgent already cleans).

## Rules

- Generated outputs (`results/`, `coverage.json`, `patterns.json`,
  `sim_build/`, waves) are regenerable — never hand-edit; rerun instead.
  The blackboard savepoint is the exception: treat it as state,
  restore it with `--resume`, archive via the orchestrator.
- Determinism: fixed seeds (default 42); LLM path must stay optional
  and offline-safe (no key ⇒ deterministic verdicts unchanged).
- Prereqs: Icarus Verilog 11 + cocotb 2.0 under the project python;
  `pip install -r requirements.txt` for `requests`/`matplotlib`.
- User workflow: `make agent` (full), `make agent-skip-sim` (fast),
  `make experiments`, `make paper` (tectonic/pdflatex), unit tests
  `python3 tests/test_agents.py`.
