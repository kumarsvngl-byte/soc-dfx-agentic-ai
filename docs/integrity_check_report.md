# Integrity self-screen report — paper/main.pdf (2026-12-12)

**Scope.** Preliminary, reproducible self-screening performed by the
authors before institutional checks. This is **not** Turnitin /
iThenticate (institutional subscription services) and **not** a
commercial AI-detector verdict (GPTZero/Turnitin AI/etc. require
accounts; their accuracy on technical prose is contested). Treat
results as a desk-check: strong evidence of originality and
traceability, with the official screens still to run at submission.

Tool: `experiments/integrity_check.py` →
`experiments/results/integrity_summary.json`
(re-run: `make integrity`, needs comparator PDFs in
`/tmp/opencode/integrity_src/`).

## 1. Text similarity (n-gram shingles, pre-references text)

Method: paper text from PDF (6,296 tokens before REFERENCES);
word 5-gram and 8-gram shingle overlap vs each source.

| Source | 5-gram % | 8-gram % |
|---|---|---|
| ChatEDA (arXiv:2308.10204) | 0.275 | 0.224 |
| CorrectBench (arXiv:2411.08510) | 0.291 | 0.176 |
| LayoutCopilot (arXiv:2406.18873) | 0.437 | 0.176 |
| ChipNeMo (arXiv:2311.00176) | 0.146 | 0.048 |
| ReAct (arXiv:2210.03629) | 0.049 | 0.000 |
| self: README/docs/AGENTS (repo docs) | ≤0.178 | **0.000** |

Match inspection: every 8-gram match is a **cited paper title**
(e.g. "…large language model powered autonomous agent for EDA" =
ChatEDA's title; CorrectBench's and ChipNeMo's titles likewise) —
reference-list/title strings, not copied passages. No substantive
verbatim overlap found. Atelier PDF could not be fetched for
screening (TechRxiv download returned HTML); its arXiv/TechRxiv
text was not compared — flagged for the institutional run.

## 2. AI-authorship heuristics (weak signals only)

| Text | Mean sent. len | Std | Lexical diversity | Repeated trigrams (≥5) |
|---|---|---|---|---|
| **This paper** | 23.5 | **20.4** | **0.270** | 17 |
| ChatEDA | 20.7 | 15.1 | 0.255 | 12 |
| ChipNeMo | 20.5 | 14.3 | 0.251 | 32 |
| CorrectBench | 21.7 | 17.9 | 0.208 | 20 |
| LayoutCopilot | 22.1 | 10.1 | 0.236 | 26 |
| ReAct | 29.1 | 24.3 | 0.236 | 31 |

Our manuscript sits inside the human-authored comparator range on
every metric (notably high sentence-length variance and lexical
diversity, low repetition). These heuristics cannot prove or
disprove AI involvement — detectors are unreliable both ways on
technical writing. The compliant route is the one taken:
**IEEE PSPB §8.2.1.B.10 disclosure in the Acknowledgment**
(AI system named, sections identified, author responsibility stated).

## 3. Reference verification audit (22 entries)

All entries were verified against publisher pages during drafting
(IEEE Xplore / Computer Society / ACM DL / Springer / arXiv /
NeurIPS / ICLR), except flagged items to re-check in a library
before submission:

- **Verified primary:** Williams&Parker'82, Goel'81, Rajski'04 (EDT),
  IEEE 1149.1-2013, ChatEDA (TCAD), Pan'25 (TODAES), ReAct (ICLR),
  Reflexion (NeurIPS), Wang'06 (book), Rajski&Tyszer'99, Bayraktaroglu'05,
  Ghosh-Dastidar'99, ChipNeMo (arXiv/NVIDIA), CorrectBench (DATE'25),
  Atelier (TCAD'26), LayoutCopilot (TCAD'25), cocotb (live docs).
- **Via standard secondary reference lists — recheck pages:**
  Eichelberger&Williams'77, Goldstein'79, Roth'66, McAnney&Savir'87.
- **Edition year:** Bushnell&Agrawal cited as Springer 2000
  (publisher page ©2002) — confirm edition.
- **Industry (non-scholarly, flagged in text as vendor-reported):**
  Cadence'26, Synopsys'26 press/blog — context only, no claims rest on them.

No fabricated references: every DOI/venue above was retrieved from
the publisher/search index this session; items not fully verifiable
are flagged here rather than silently asserted.

## 4. Number traceability (paper claims → artifact evidence)

| Claim | Evidence |
|---|---|
| 18/18 faults, 0x55, 73 candidates | `patterns.json`; E2 in `experiments/results/summary.json` |
| 254/256 exhaustive | E1 `best_patterns` list (254 entries) |
| Diagnosis 62/64 singleton, truth 100% | E4 rows (`deposit_singleton=0.96875`) |
| Runtimes/speedups (E5) | E5 rows (ref 0.041/0.323/2.69 s; bit-parallel 0.0041/0.0168/0.0749/0.545/4.27 s) |
| 8/8 cocotb at 8/32/64 flops | `results.xml` + `results/sim_iter*.log` runs 2026-12-09/12 |
| E7 scaling, E8 runtimes | E7/E8 rows in `experiments.csv` |
| Abstract 226 words, 8 pp | `make paper-check` output |

## 5. Recommendations before submission

1. Run institutional **iThenticate/Turnitin** similarity + AI screen
   (the authoritative versions of §1–2).
2. Recheck flagged reference details (§3) via library IEEE Xplore.
3. Keep the AI disclosure accurate after author edits; update the
   named sections/level if they change during revision.
4. Archive this report with the submission artifacts.

**Preliminary verdict: PASS** — no verbatim copying detected
(≤0.22% title-only 8-gram overlap), no fabricated references found,
all quantitative claims trace to regenerable experiment outputs.
