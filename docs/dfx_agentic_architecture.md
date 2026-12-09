# SoC DFx Verification — Agentic AI Architecture (v2)

Multi-agent system for DFx (scan / JTAG / test-mode) verification of
`rtl/soc_top.v` wrapped as `dfx_verification/rtl/dfx_wrapped_soc.v`
(functional SoC + `u_scan` scan chain), on the cocotb testbench in
`dfx_verification/` (reusing `tb_soc/` agents/checkers/coverage via
`PYTHONPATH`). Deterministic by default; an LLM is an *optional
advisory* that never gates the loop (offline-safe).

## Layered architecture

```
┌──────────────────────────────────────────────────────────────────┐
│ Entry points                                                     │
│  ai_agent.orchestrator (CLI) · agent_core/ (fixed front-end)    │
├──────────────────────────────────────────────────────────────────┤
│ Orchestrator  — loop controller / closure decision               │
│  plan → [pattern → execute → diagnose]×N → coverage → triage     │
├──────────────────────────────────────────────────────────────────┤
│ Blackboard (shared memory, results/blackboard.json)              │
│  plan · iterations[] · coverage · diagnosis · triage · events    │
├──────────────┬──────────────┬──────────────┬─────────────────────┤
│ PlannerAgent │ PatternAgent │ ExecutorAgent│ CoverageAgent       │
│ RTL → plan   │ candidates + │ cocotb run   │ coverage.json gaps  │
│ +limitations │ targeted gen │ on patterns  │ (advisory)          │
├──────────────┴──────────────┴──────────────┴─────────────────────┤
│ DiagnosisAgent (readback diff + signature matching)             │
│ TriageAgent    (rules first; LLM text only as enrichment)       │
├──────────────────────────────────────────────────────────────────┤
│ Tools (pure, JSON in/out): results-XML parse · coverage read ·   │
│ xor-diff · fault_sim (stuck-at sim + greedy compaction)          │
│ LLM module (llm.py): the ONLY module that calls an LLM API       │
├──────────────────────────────────────────────────────────────────┤
│ DUT / TB: rtl/{soc_top,scan_chain,jtag_tap}.v · dfx_wrapped_soc  │
│ tb_soc agents/checkers · dfx_tb ScanAgent · tests/test_dfx.py    │
└──────────────────────────────────────────────────────────────────┘
```

## Agents

| Agent | File | Input → Output |
|---|---|---|
| PlannerAgent | `ai_agent/planner.py` | `rtl/{scan_chain,jtag_tap,soc_top}.v` → plan: chains, flops, controllability/observability, fault sites, JTAG states, structured `limitations[]`, `access_points[]` |
| PatternAgent | `ai_agent/pattern_agent.py` | plan + seed (+ previous patterns & targeted candidates) → directed+random pool → `fault_sim` greedy compaction → `patterns.json` + meta (fault coverage, undetected) |
| ExecutorAgent | `ai_agent/executor_agent.py` | patterns file, seed, optional `--test-filter`/`--waves` → runs cocotb DFx suite (`DFX_PATTERNS_JSON` env) → `{passed, tests_run, tests, errors, log}` |
| CoverageAgent | `ai_agent/coverage_agent.py` | merged `coverage.json` (bin universe = registered ∪ hit) → DFx bins hit/gaps, functional gaps (advisory), recommendations |
| DiagnosisAgent | `ai_agent/diagnosis_agent.py` | pattern + observed readout → candidate flops (diff model) / matching-fault candidate set (persistent-signature model); undetected faults → per-fault advice + suggested patterns |
| TriageAgent | `ai_agent/triage_agent.py` | exec result + plan + pattern meta + sim log → rule-classified issues (severity-sorted); optional LLM root-cause text via `llm.py` |
| Orchestrator | `ai_agent/orchestrator.py` | CLI args → loop + blackboard persistence + `results/dfx_report.{md,json}` |

Undetected faults feed forward: DiagnosisAgent advice →
`pattern_agent.targeted_candidates()` (e.g. `q5_sa0` → walking-1 at bit 5)
→ included in the next iteration's candidate pool with a fresh seed.

## Blackboard schema (`results/blackboard.json`)

```json
{ "created_at": "...", "target_coverage": 0.95, "seed": 42,
  "plan": { ...planner output... },
  "iterations": [ {"iteration":1, "patterns":[85], "fault_coverage":1.0,
                   "undetected_faults":[], "targeted_candidates_next":[],
                   "sim_passed":true, "tests_run":8} ],
  "coverage": { ...CoverageAgent output... },
  "diagnosis": { ... }, "triage": { ... },
  "events": [ {"time":"..","agent":"PlannerAgent","msg":".."} ] }
```

Persisted after **every** iteration, so runs are inspectable and a
later iteration (or a resumed run) learns from earlier gaps.

## Closure criteria

Loop closes when **sim passed AND stuck-at fault coverage ≥ target**
(default 0.95), or `--max-iter` (default 3) is exhausted (exit 1).
CoverageAgent gaps and DiagnosisAgent advice are recorded in the
report/blackboard but do **not** block closure: functional bins from
`tb_soc` (e.g. `spi_byte_0x00`) are legitimately unhit by the DFx
suite, and DFx gaps like `jtag_shifted_32_bits` are test-scope
decisions, not scan failures.

## LLM policy (offline-safe)

- Only `ai_agent/llm.py` talks to an LLM (Gemini via `requests`,
  `GEMINI_API_KEY` / `GEMINI_MODEL` env). No key, no network, or a bad
  response → `(None, status)` and the deterministic pipeline proceeds.
- Used today only by TriageAgent for free-text root-cause enrichment.
- The deterministic core (fault sim is *exact* vs the RTL model;
  planner/triage rules) is the source of truth — LLM output is
  advisory text in the report, never a pass/fail input.

## Known RTL limitations (auto-detected by Planner, triaged)

1. `scan_chain.v`: `scan_reg` has no initial/reset — TB deposits 0 at t=0.
2. `jtag_tap.v`: no SHIFT_DR exit states (no UPDATE_DR/EXIT1_DR) and
   uninitialised `state`/`tdo` — TB deposits `state=RESET, tdo=0`.
3. `dfx_wrapped_soc.v`: scan chain on dedicated ports; `test_mode` is
   TB-visible only (production would mux functional flops into scan).

## Run

```bash
cd dfx_verification
/usr/bin/python3 -m ai_agent.orchestrator --target 0.95 --seed 42   # full loop
/usr/bin/python3 -m ai_agent.orchestrator --no-llm --skip-sim       # offline, fast
make WAVES=0                                                        # cocotb DFx suite (8 tests)
python3 ../agent_core/main.py --no-llm --skip-sim                   # fixed agent_core front-end
```

Verified baseline (2026-12-09): 1 pattern (`0x55`) from 73 candidates →
18/18 stuck-at faults (100%); cocotb 8/8 pass; DFx coverage bins 11/12
(gap: `jtag_shifted_32_bits`, advisory).

## Extension points

- **Multi-chain / longer chains:** planner already emits
  `access_points`; PatternAgent targeted generation is what scales
  (exhaustive random cannot). Add per-chain fault lists in `fault_sim`.
- **Diagnosis narrowing:** intersect signature candidate sets across
  patterns / deposit-model readouts (see `diagnosis_agent.py` docstring
  for why one persistent-fault readout only gives a polarity class).
- **LLM planner:** call the same `tools.py` functions from an LLM plan
  step; keep the deterministic planner as validator/fallback.
- **Functional↔DFx co-verification:** CoverageAgent already merges
  `tb_soc` bins; a future agent can schedule `tb_soc` tests for
  functional gaps the DFx suite surfaces.
