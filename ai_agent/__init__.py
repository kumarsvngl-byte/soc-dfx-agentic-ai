"""Agentic AI DFx verification (v2).

Architecture (see docs/dfx_agentic_architecture.md):
  tools.py            pure JSON-in/out helpers (results XML, coverage, diff)
  llm.py              optional Gemini advisory — the only LLM-calling module
  blackboard.py       shared agent memory, persisted per iteration
  planner.py          PlannerAgent: RTL -> DFx plan (+ limitations, access)
  pattern_agent.py    PatternAgent: candidates + targeted gen + compaction
  fault_sim.py        deterministic stuck-at fault simulator (exact vs RTL)
  executor_agent.py   ExecutorAgent: cocotb run on AI patterns
  coverage_agent.py   CoverageAgent: DFx/functional coverage gaps
  diagnosis_agent.py  DiagnosisAgent: readback diff + signature matching
  triage_agent.py     TriageAgent: rules (+ optional LLM via llm.py)
  orchestrator.py     loop controller: plan->pattern->execute->closure
"""
