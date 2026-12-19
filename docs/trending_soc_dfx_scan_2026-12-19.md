# Trending SoC DFX — LinkedIn + industry scan (2026-12-19)

Repeatable queries in `docs/trending_research_linkedin_scan.md`.
Headlines below are vendor-reported claims (not independently benchmarked).

## 1. Agentic DFT is now a product category
- **Siemens Fuse EDA AI + Tessent** (LinkedIn, Jun 2026 analysis + ITC/GTC demos):
  autonomous DFT flow — RTL insertion/editing → DRC → debug → pattern
  generation; SSN packet bus + agentic diagnosis of DFT violations.
  DFT value = fewer failed iterations, DRC closure, ATPG convergence,
  traceability — not "AI writes DFT".
- **Synopsys TSO.ai / TestMAX**: AI-driven ATPG parameter optimization;
  ATS 2026: >50% test-time reduction on large SoCs (vendor-reported).
  Streaming Fabric + Unified Compression for AI/HPC test lifecycle.
- **Cadence Modus + InnoStack AI**: physically-aware DFT, 2D Elastic
  Compression (>400× claimed), AI-driven DFT workflows (ITC 2026).
- **Questa One DFT Verification** (Siemens, Apr 2026): DFT signoff is a
  tapeout-schedule bottleneck; Tessent ATPG + Questa Sim/FX merge
  structural+functional coverage to compress signoff runtime.

## 2. Architecture shifts we can actually build toward
- **Streaming Scan Network (SSN) / packetized scan**: flexible n-bit bus,
  in-system test over functional interfaces (PCIe/USB/AXI), high-speed
  scan delivery (200 MHz SSN → DDR Fast IO demos, multi-die DFT).
- **Chiplet / 3D DFT**: IEEE 1838-2019 test access for stacked dies,
  UCIe 2.0/3.0/4.0 manageability, Synopsys+TSMC multi-die demo vehicle
  (pre/post-bond, in-field test/debug/repair), die-to-die DFT gaps.
- **Standards stack**: 1149.1 (TAP/boundary scan), 1149.6 (AC boundary),
  1500 (core wrapper), 1687/IJTAG (embedded instruments), 1838 (3D).
  Hiring (Synopsys/SambaNova) explicitly demands 1500+1687+1838 depth.

## 3. Security + safety are now DFT requirements
- IEEE HIR security roadmap: scan/JTAG as attack surface; locking SIBs
  for iJTAG; keyed fuse-override; die isolation via 1838.
- JETCAS Sep 2025 + ETS 2024: scan encryption + message integrity for
  1838 DFT networks (<1% area, <1% test-time overhead on >5M-gate designs).

## 4. Persistent practitioner themes (LinkedIn)
- DFT signoff threatens tapeout; pattern simulation bottleneck at scale.
- DFT→ATE handoff gap (logical patterns vs physical tester execution).
- Generative-AI pattern synthesis buzz (GAN/VAE claims — treat skeptically;
  no peer-reviewed ATPG-beating results found).
- Shift-left DFT at RTL; physically-aware insertion; compression PPA.

## Gap map → implementable builds in our joint repos

| Trend | Our current state | Concrete next build (measurable) |
|---|---|---|
| SSN-style packetized scan delivery | Serial single-chain only | Packetized scan fabric model in main repo: n-bit bus, core-level configs, test-time model vs parallel chains |
| 1838 multi-die access | Single-die wrapper | 2-die stacked wrapper (PTAP/STAP concept model) + known-good-die test sequence in cocotb |
| Scan security | None (test_mode open) | Locked scan segment: key-gated scan_en + wrong-key detection test; overhead vs open scan (JETCAS-style <1% claim testable at our scale) |
| DFT verification signoff bottleneck | 8 DFx tests, fast | Signoff dashboard: coverage + runtime + pattern-count report generator (Questa-One-style metrics) from existing coverage.json |
| Agentic DFT orchestration | Deterministic agents | Fuse-style tool-contract log: every agent action emits structured evidence (intent→tool→evidence), matching OpenADA/vendor pattern |
| ATPG quality metrics | Fault coverage only | Add test-time/power proxies: scan cycles, toggle-count per pattern, pattern-count vs chain length (E-tables) |

## Recommended first build (highest novelty/effort ratio)
**Locked-scan security prototype** in main repo: key-gated segment with
brute-force/key-recovery experiments + overhead measurement — directly
citable against JETCAS'25/ETS'24 and IEEE 1687 SIB literature, fully
simulatable in cocotb, and a clean new table for the TCAD paper.
Second: SSN packetized-delivery timing model (test-time equations +
simulation), feeding a chiplet-ready architecture section.
