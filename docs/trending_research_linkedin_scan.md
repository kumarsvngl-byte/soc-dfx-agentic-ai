# Trending-research scan (LinkedIn + industry) — 2026-12-12

Living scan for our requirement: *agentic AI for SoC DFx verification*.
Re-run the queries below periodically (monthly suggested) and append
dated findings. Sources are public snippets; LinkedIn is login-walled,
so treat counts/claims as directional, never as benchmark data.

## Repeat queries

```
site:linkedin.com LLM agents EDA hardware verification
site:linkedin.com "design for testability" DFT AI scan
site:linkedin.com agentic AI semiconductor chip design verification
LinkedIn trending hardware verification AI agents Cadence Synopsys
```

## Findings (2026-12-12)

### Theme 1 — "Agents propose, deterministic tools dispose" (our thesis, industry-wide)
- **Cogita EDA** (LinkedIn): agents read spec/build TB/run regression/report
  TEST PASSED, but pass/fail hides coverage/performance evidence; tools must
  live "inside the agent" with "a deterministic check after every session".
  https://linkedin.com/company/cogita-eda
- **keplertech.io** (LinkedIn): "deterministic, AI-free building blocks that
  complement agent capabilities… How do we verify their work and help AI
  agents converge toward correct, reliable solutions?" — scaling verification
  of thousands of agent micro-changes without license-heavy legacy flows.
  https://linkedin.com/company/keplertech-io
- **Simra AI / OpenADA** (LinkedIn): open contract between agent harnesses and
  *deterministic* EDA tools — agent states intent, receives structured evidence.
  https://linkedin.com/company/simra-tech
- **VerifAIX** (LinkedIn): "pairing LLM reasoning with deterministic proof
  techniques in a verification trust layer"; debug agent: root-cause → fix →
  re-run to closure, engineer approves.
  https://linkedin.com/company/verifaix-inc
- **Vectis.ai** (LinkedIn): "a language model can propose; it can't verify."

→ Our architecture (deterministic fault-sim gating, LLM advisory only,
pure JSON tool contracts) matches this emerging consensus exactly.

### Theme 2 — Vendor agentic platforms 2026 (claims = vendor-reported)
- **Cadence ChipStack AI Super Agent** (Feb–Jun 2026): "Level-5" bounded
  autonomy in one domain; >40× faster RTL validation, 5-week loop → <1 day;
  grounded in Xcelium/Jasper signoff engines. Cadence press/blog 2026.
- **Synopsys AgentEngineer / DV Agent** (Sep 2026): up to 50× faster
  verification closure, +20% coverage (vendor-reported); DV demo: 12k-line RTL
  IP +12% functional/+26% code coverage (>95% total), 285k-line SoC
  +8% code/+4% functional. Synopsys blog, 2026-09-10.
- **Siemens Fuse EDA AI**: self-verifying loops (2026 announcements).
- Market framing (Tom's Hardware, 2026-09-30): claims are specific, but
  "*what they have measured is not*" independently verified — exactly why
  open reproducible artifacts (ours: MIT code + E1–E8) matter.

### Theme 3 — Benchmarks & proof-over-demos
- **Moores Lab AI**: NVIDIA CVDP benchmark — 93% pass across 56 problems
  (their harness), methodology/limitations shared; "AI needs proof, not demos".
- **Agentrys**: CVDP verification tasks — 90.4% testbench stimulus,
  95.8% checker generation, 95.8% SVA generation (self-learning agents).
- **ARL/ARTL veriRCA**: root-cause-analysis benchmark for Verilog agents.
- Siemens/Wilson 2026 study cited repeatedly: first-silicon success ~5%
  (down from 14.4% in 2024) — verification effectiveness, not just speed.

→ Our E1–E8 + `experiments/check_paper.py` align with "measure, don't demo".

### Theme 4 — Multi-agent verification companies/products
ChipAgents (RTL/testcase/debug agents, DFT named among agent domains),
Agnisys IDS-AI (9-agent SV assertion architecture), Moores Lab verification
benchmarking platform, AIDAChip (cross-discipline intent/knowledge/execution
engines), Chipmind (self-learning agents on open-source EDA).

### Theme 5 — DFT practitioner activity (LinkedIn profiles/posts)
Active hiring/posting around scan insertion, compression, ATPG
(TetraMAX), MBIST/LBIST, IEEE 1500/IJTAG, fault-coverage analysis —
practitioners report e.g. 100% stuck-at with heavily compacted pattern
counts (cf. our E1 structural finding). DFx remains a distinct,
expertise-heavy niche *inside* the agentic-verification wave — vendor
agents currently center DV/formal/RTL, not scan/ATPG depth: our gap.

## Implications adopted in the paper (2026-12-12)

1. Intro/discussion cite 2026 vendor deployments (Cadence/Synopsys) as
   motivation/context — explicitly flagged vendor-reported.
2. Keyword "autonomous agents" → "agentic AI" (trending terminology).
3. Deterministic-gating positioning strengthened with industry convergence.
4. No LinkedIn posts cited as scholarly references (weak provenance);
   company blogs/press only, for industry context.
5. Open artifact + E1–E8 measured results retained as the differentiator
   vs. closed vendor claims.
