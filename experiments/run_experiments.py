"""Paper experiments for the SoC DFx agentic-AI architecture.

Self-contained (imports only ai_agent.*).  Reproduces every number in
paper/main.tex:

  E1  Exhaustive fault-sim correctness over all 2^8 patterns (length 8):
      fault-free readout == pattern; per-fault detection counts.
  E2  Pattern efficiency: fault coverage vs. #patterns applied for
      directed, seeded-random, and greedy-compacted (fault-sim) sets.
  E3  Targeted generation: the pattern crafted for each undetected
      fault id detects that fault (18/18).
  E4  Diagnosis: deposit-model exact-flop accuracy; persistent-model
      candidate-set size / truth-in-set (polarity-class property).
  E5  Scalability: chain lengths 8..64 — greedy compaction runtime and
      selected-pattern count.
  E6  Integration (optional): if results.xml / coverage.json exist at
      the repo root (after `make agent`), summarise the cocotb run.

Outputs: experiments/results/{summary.json,experiments.csv},
paper/figs/{fig_strategies,fig_scalability}.{pdf,png}

Run:  /usr/bin/python3 experiments/run_experiments.py
"""
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_agent import fault_sim, pattern_agent, tools          # noqa: E402
from ai_agent.diagnosis_agent import DiagnosisAgent           # noqa: E402

OUT = ROOT / "experiments" / "results"
FIGS = ROOT / "paper" / "figs"
OUT.mkdir(parents=True, exist_ok=True)
FIGS.mkdir(parents=True, exist_ok=True)
ROWS = []


def row(exp, **kw):
    kw = {"experiment": exp, **kw}
    ROWS.append(kw)
    print(kw)
    return kw


def e1_exhaustive(length=8):
    faults = fault_sim.fault_list(length)
    identity_ok = all(fault_sim.readout_value(p, length) == p
                      for p in range(1 << length))
    det_counts = {f.id: 0 for f in faults}
    best = []
    for p in range(1 << length):
        ev = fault_sim.evaluate([p], length)
        for fid in range(len(faults)):
            pass
        # count detections per fault for this pattern
        detected = [f for f in faults if fault_sim.detects(p, f, length)]
        for f in detected:
            det_counts[f.id] += 1
        if len(detected) == len(faults):
            best.append(p)
    row("E1", all_patterns_identity=identity_ok, patterns_checked=1 << length,
        faults_total=len(faults),
        min_patterns_detecting_all=len(det_counts),
        faults_detectable_by_all_patterns_with_100pct=best,
        pattern_0x55_detects_all=0x55 in best,
        per_fault_min_detection_count=min(det_counts.values()),
        per_fault_max_detection_count=max(det_counts.values()))
    return {"identity_ok": identity_ok, "best_patterns": best,
            "det_counts": det_counts}


def e2_strategies(length=8, seed=42):
    pool = pattern_agent.candidate_patterns(length, seed=seed, n_random=64)
    greedy_sel = fault_sim.compact(pool, length=length, target=1.0)
    directed = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x3C, 0x01, 0x80]
    import random as _r
    rng = _r.Random(seed)
    random_pats = []
    while len(random_pats) < 16:
        v = rng.randrange(1 << length)
        if v not in random_pats:
            random_pats.append(v)

    def prefix_curve(seq, kmax=8):
        return [fault_sim.evaluate(seq[:k], length)["fault_coverage"]
                for k in range(1, kmax + 1)]

    curves = {
        "greedy_compacted": prefix_curve(
            (greedy_sel + [0x55, 0xAA, 0x00, 0xFF] * 2)[:16]),
        "directed": prefix_curve(directed),
        "seeded_random": prefix_curve(random_pats),
    }
    for name, seq in (("greedy_compacted", greedy_sel),
                      ("directed", directed[:8]),
                      ("seeded_random", random_pats[:8])):
        ev = fault_sim.evaluate(seq, length)
        row("E2", strategy=name, patterns_applied=len(seq),
            fault_coverage=ev["fault_coverage"],
            scan_cycles_applied=len(seq) * 2 * length)
    row("E2", strategy="greedy_pool_size", patterns_applied=len(pool),
        fault_coverage=fault_sim.evaluate(greedy_sel, length)["fault_coverage"],
        patterns_selected=len(greedy_sel))
    return {"curves": curves, "pool_size": len(pool),
            "greedy_selected": greedy_sel}


def e3_targeted(length=8):
    faults = fault_sim.fault_list(length)
    ok = 0
    for f in faults:
        cands = pattern_agent.targeted_candidates([f.id], length)
        if cands and fault_sim.detects(cands[0], f, length):
            ok += 1
    row("E3", faults_total=len(faults), targeted_detects=ok,
        targeted_success_rate=ok / len(faults))
    return ok


def e4_diagnosis(length=8):
    agent = DiagnosisAgent()
    pats = [0x00, 0xFF, 0x55, 0xAA, 0xA5, 0x3C, 0x01, 0x80]
    total = exact = in_set = 0
    dep_sizes = []
    for pat in pats:
        for bit in range(length):
            stuck = 1 - ((pat >> bit) & 1)
            observed = pat ^ (1 << bit)
            r = agent.diagnose(pat, observed, length)
            total += 1
            dep_sizes.append(len(r["primary_suspects"]))
            if r["primary_suspects"] == [f"q{bit}_sa{stuck}"]:
                exact += 1
            if f"q{bit}_sa{stuck}" in r["primary_suspects"]:
                in_set += 1
    row("E4", model="deposit", cases=total,
        truth_in_suspect_set_rate=in_set / total,
        singleton_exact_rate=exact / total,
        avg_suspect_set_size=sum(dep_sizes) / len(dep_sizes))

    faults = fault_sim.fault_list(length)
    truth_in = 0
    sizes = []
    for f in faults:
        pat = pattern_agent.targeted_candidates([f.id], length)[0]
        observed = fault_sim.readout_value(pat, length, f)
        r = agent.diagnose(pat, observed, length)
        sizes.append(len(r["primary_suspects"]))
        if f.id in r["primary_suspects"]:
            truth_in += 1
    row("E4", model="persistent", cases=len(faults),
        truth_in_candidate_set_rate=truth_in / len(faults),
        avg_candidate_set_size=sum(sizes) / len(sizes),
        candidate_set_size=min(sizes), candidate_set_size_max=max(sizes))
    return {"deposit_truth_in_set": in_set / total,
            "deposit_singleton": exact / total,
            "persistent_truth_rate": truth_in / len(faults),
            "persistent_avg_set": sum(sizes) / len(sizes)}


def e5_scalability():
    """E5: reference vs bit-parallel compaction runtime, n=8..128.

    Reference engine is timed only for n<=32 (n=64 takes ~56 s);
    bit-parallel engine (compact_fast) is timed at all lengths.
    Equivalence of selection/coverage is unit-tested separately.
    """
    results = []
    for length in (8, 16, 32, 64, 128):
        pool = pattern_agent.candidate_patterns(
            length, seed=42, n_random=max(64, 2 * length))
        ref_s = None
        if length <= 32:
            t0 = time.perf_counter()
            sel_ref = fault_sim.compact(pool, length=length, target=1.0)
            ref_s = time.perf_counter() - t0
            assert sel_ref == fault_sim.compact_fast(
                pool, length=length, target=1.0)
        t0 = time.perf_counter()
        sel = fault_sim.compact_fast(pool, length=length, target=1.0)
        fast_s = time.perf_counter() - t0
        ev = fault_sim.evaluate_fast(sel, length)
        row("E5", chain_length=length, faults_total=2 * length + 2,
            pool_size=len(pool), patterns_selected=len(sel),
            fault_coverage=ev["fault_coverage"],
            runtime_reference_s=(round(ref_s, 4) if ref_s is not None else ""),
            runtime_bitparallel_s=round(fast_s, 4),
            speedup_vs_reference=(round(ref_s / fast_s, 1)
                                  if ref_s is not None else ""))
        results.append({"length": length, "reference_s": ref_s,
                        "bitparallel_s": fast_s, "selected": len(sel),
                        "coverage": ev["fault_coverage"]})
    return results


def e6_integration():
    tests = tools.parse_results_xml(ROOT / "results.xml")
    cov = tools.read_coverage_file(ROOT / "coverage.json")
    if tests:
        row("E6", cocotb_tests_run=len(tests),
            cocotb_passed=sum(t["status"] == "PASS" for t in tests))
    if cov["status"] == "ok":
        hits = cov["hits"]
        row("E6", coverage_status="ok",
            coverage_percent_registered=cov["percent_registered"],
            scan_patterns_executed=hits.get("scan_pattern_executed"),
            scan_faults_detected=hits.get("scan_fault_detected"))
    return {"tests": tests, "coverage_status": cov["status"]}


def make_figures(e2, e5):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # --- strategies ---
    fig, ax = plt.subplots(figsize=(6.2, 3.6))
    ks = list(range(1, 9))
    for name, curve in e2["curves"].items():
        ax.plot(ks, [c * 100 for c in curve], marker="o", ms=4, label=name)
    ax.set_xlabel("patterns applied")
    ax.set_ylabel("stuck-at fault coverage (%)")
    ax.set_ylim(0, 105)
    ax.set_xticks(ks)
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIGS / "fig_strategies.pdf")
    fig.savefig(FIGS / "fig_strategies.png", dpi=300)
    plt.close(fig)

    # --- scalability: reference vs bit-parallel runtime (log scale) ---
    fig, ax1 = plt.subplots(figsize=(6.2, 3.6))
    lens = [str(r["length"]) for r in e5]
    x = range(len(e5))
    ref = [r["reference_s"] if r["reference_s"] is not None else float("nan")
           for r in e5]
    fast = [r["bitparallel_s"] for r in e5]
    ax1.bar([i - 0.2 for i in x], ref, width=0.4, color="#94a3b8",
            label="reference (per-fault)")
    ax1.bar([i + 0.2 for i in x], fast, width=0.4, color="#1d4ed8",
            label="bit-parallel")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(lens)
    ax1.set_yscale("log")
    ax1.set_xlabel("scan chain length (flops)")
    ax1.set_ylabel("compaction runtime (s, log)")
    ax2 = ax1.twinx()
    ax2.plot(list(x), [r["selected"] for r in e5], color="#b45309",
             marker="o", ms=5, label="patterns selected")
    ax2.set_ylabel("patterns selected")
    ax1.grid(True, axis="y", alpha=0.3)
    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(handles1 + handles2, labels1 + labels2, fontsize=8,
               loc="upper left")
    fig.tight_layout()
    fig.savefig(FIGS / "fig_scalability.pdf")
    fig.savefig(FIGS / "fig_scalability.png", dpi=300)
    plt.close(fig)


def main():
    e1 = e1_exhaustive()
    e2 = e2_strategies()
    e3 = e3_targeted()
    e4 = e4_diagnosis()
    e5 = e5_scalability()
    e6 = e6_integration()
    make_figures(e2, e5)

    with open(OUT / "experiments.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=sorted({k for r in ROWS for k in r}))
        w.writeheader()
        w.writerows(ROWS)
    summary = {"E1_best_patterns_all_faults": e1["best_patterns"],
               "E2_pool_size": e2["pool_size"],
               "E2_greedy_selected": e2["greedy_selected"],
               "E2_curves": e2["curves"],
               "E3_targeted_detects": e3,
               "E4": e4, "E5": e5,
               "E6_tests": len(e6["tests"]),
               "E6_coverage": e6["coverage_status"]}
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print("Wrote", OUT / "summary.json", "and", FIGS / "fig_*.pdf")


if __name__ == "__main__":
    main()
