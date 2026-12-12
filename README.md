# Soc DFX Agentic AI

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Paper: CC BY 4.0](https://img.shields.io/badge/Paper-CC%20BY%204.0-lightgrey.svg)](NOTICE)

Agentic-AI architecture for **SoC Design-for-X (DFx) verification** —
scan chains, JTAG TAP, and test-mode — with a deterministic
fault-simulation core, specialized agents sharing a persistent
**blackboard memory with save/restore**, and an *optional* (offline-safe)
LLM advisory path. Companion paper draft for **IEEE TCAD** is in
[`paper/`](paper/main.tex) (CC BY 4.0); code is MIT.

```
Entry → Planner → Pattern → Executor → Closure gate ──► report
                    ↑          │
        Diagnosis ──┘          ├─► CoverageAgent (advisory gaps)
        (targeted patterns)    └─► TriageAgent (rules + optional LLM)
Blackboard (saved every iteration) · Tools · llm.py · DUT/Testbench
```

![Full flow](docs/dfx_agentic_flow.png)

Full design: [`docs/dfx_agentic_architecture.md`](docs/dfx_agentic_architecture.md)
(regenerate the diagram from `docs/dfx_agentic_flow.svg`).

## Quickstart

Prerequisites: Icarus Verilog 11 (`iverilog`), Python 3 with cocotb
2.0 (`pip install -r requirements.txt`).

```bash
make WAVES=0                 # cocotb DFx suite: 8 tests on dfx_wrapped_soc
make agent                   # full agentic loop -> results/dfx_report.{md,json}
make agent-skip-sim          # offline fast path (no cocotb run)
make experiments             # reproduce paper experiments E1-E6 (CSV + figures)
make paper                   # build paper/main.pdf (needs tectonic or pdflatex)
```

Verified baseline: pattern `0x55` from 73 candidates → **18/18
stuck-at faults (100%)**, cocotb **8/8 PASS**, DFx coverage bins 11/12.

## Save / restore (no recap needed)

Every run persists a blackboard savepoint (`results/blackboard.json`)
after each iteration and archives dated copies under `results/history/`:

```bash
python3 -m ai_agent.orchestrator --history   # compact recap of saved run, exit
python3 -m ai_agent.orchestrator --resume    # restore savepoint, continue
                                             # iteration numbering + history,
                                             # reusing patterns & targeted
                                             # candidates for undetected faults
```

A fresh run (neither flag) archives the previous savepoint first —
history is never silently overwritten.

**Reopen in OpenCode with everything restored:** `source ./restore_opencode.sh`
(add `--continue` to resume your last OpenCode session, `--no-launch`
to only restore env + recap). Steps, manual equivalent, session
restore, and troubleshooting: [`OPENCODE_README.md`](OPENCODE_README.md).
`AGENTS.md` (repo root) auto-loads in OpenCode with this protocol.

## Agents

| Agent | File | Role |
|---|---|---|
| PlannerAgent | `ai_agent/planner.py` | RTL → chains, flops, C/O, fault sites, limitations |
| PatternAgent | `ai_agent/pattern_agent.py` | directed+random pool, fault-sim greedy compaction, targeted generation |
| ExecutorAgent | `ai_agent/executor_agent.py` | cocotb run on AI patterns (`DFX_PATTERNS_JSON`) |
| CoverageAgent | `ai_agent/coverage_agent.py` | DFx/functional coverage gaps (advisory, non-gating) |
| DiagnosisAgent | `ai_agent/diagnosis_agent.py` | readback-diff + signature matching → suspects, targeted advice |
| TriageAgent | `ai_agent/triage_agent.py` | rule-based triage; optional Gemini via `ai_agent/llm.py` |

Closure gate: sim passed **and** fault coverage ≥ `--target`.
LLM (if `GEMINI_API_KEY` set) only enriches triage text — it never
decides pass/fail, and the loop finishes offline without it.

## Experiments (paper)

`experiments/run_experiments.py` reproduces E1–E6 into
`experiments/results/` and `paper/figs/`:

- **E1** exhaustive fault-sim (256 patterns; 254 detect all 18 faults)
- **E2** directed vs random vs greedy-compacted coverage vs patterns
- **E3** targeted patterns detect their target fault (18/18)
- **E4** diagnosis: truth in suspect set 100% (both models);
  deposit-model singleton-exact 62/64, avg. suspects 1.03;
  persistent-model avg. candidate set 2.78 after fusion
- **E5** scalability 8→128 flops: 1 pattern selected throughout;
  bit-parallel fault-sim 36× faster than reference at 32 flops,
  0.55 s at 64, 4.3 s at 128 (remaining Python-loop limit discussed)
- **Bigger SoC:** `make CHAIN_LEN=32|64 WAVES=0` passes 8/8;
  full agent loop passes at 8 and 32 flops (run `make clean` when
  switching `CHAIN_LEN` — stale-parameter-build trap)
- **E6** cocotb integration summary (`results.xml`/`coverage.json`)

## Previous conference papers (separate repositories)

Three earlier IEEE-conference manuscripts by the same authors are
maintained as standalone repositories (code + measured experiments +
paper each):

- [ai-dfx-failure-diagnosis](https://github.com/kumarsvngl-byte/ai-dfx-failure-diagnosis) — AI-Driven DFX Failure Diagnosis (log classification + waveform RandomForest + adaptive memory)
- [ai-semiconductor-cognition](https://github.com/kumarsvngl-byte/ai-semiconductor-cognition) — Semantic RTL parsing, dependency graph, IsolationForest anomaly detection, RTL tokenizer
- [graph-based-soc-debugging](https://github.com/kumarsvngl-byte/graph-based-soc-debugging) — Graph-based scoring for root-cause signal localization (Top-1 91.1% / Top-3 100% on 180 injected-fault cases)

## Repository layout

```
rtl/            soc_top (UART/SPI/GPIO/Timer/JTAG) + scan_chain + dfx_wrapped_soc
tb/             cocotb_tb (functional agents/checkers), dfx_tb (ScanAgent), tests/
ai_agent/       planner, pattern, fault_sim, executor, coverage, diagnosis,
                triage, tools, llm, blackboard, orchestrator
tests/          simulator-free unit tests (tests/test_agents.py)
experiments/    run_experiments.py -> results/*.csv|json, paper/figs/*
paper/          IEEE TCAD draft: main.tex (+ compiled main.pdf)
docs/           architecture doc + flow diagram (svg/png)
```

## Limitations (known, auto-triaged)

- `scan_chain.v`: `scan_reg` has no initial/reset (TB deposits 0).
- `jtag_tap.v`: no SHIFT_DR exit states, uninitialised `state`/`tdo`
  (TB deposits RESET/0). PlannerAgent flags both; TriageAgent reports them.
- Default chain is 8 flops (parameterizable to 64+ via `CHAIN_LEN`);
  E5 quantifies scaling: bit-parallel engine included, but
  industrial chains still need compiled event-driven fault
  simulation or a commercial ATPG engine behind the same tools API.

## Citation

See `CITATION.cff`. Paper text CC BY 4.0, code MIT — see `NOTICE`.
