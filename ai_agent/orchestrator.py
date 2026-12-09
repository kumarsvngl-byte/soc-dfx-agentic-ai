"""Agentic DFx verification orchestrator (v2).

Loop: PlannerAgent (RTL -> DFx plan) -> PatternAgent (candidates +
fault-sim compaction, incl. targeted patterns for faults the
DiagnosisAgent flagged undetected) -> ExecutorAgent (cocotb run) ->
CoverageAgent (merged coverage.json gaps) -> DiagnosisAgent
(undetected-fault advice) -> TriageAgent (rule-based + optional Gemini
LLM).  If fault coverage is below target and iterations remain, the
pool expands (new seed + targeted candidates) and the loop repeats,
until coverage closure or --max-iter.

All agents share state through ``blackboard.DfxBlackboard``, persisted
to ``results/blackboard.json`` after every iteration.  Final outputs:
``results/dfx_report.{json,md}``.  Closure gate (unchanged): sim passed
AND fault coverage >= target; coverage/Diagnosis findings are advisory
and recorded, they do not block closure.

Usage (from dfx_verification/):
  /usr/bin/python3 -m ai_agent.orchestrator [--target 0.95] [--max-iter 3]
      [--seed 42] [--no-llm] [--skip-sim] [--waves] [--test-filter NAME]
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_agent import pattern_agent, planner, tools, triage_agent  # noqa: E402
from ai_agent.blackboard import DfxBlackboard  # noqa: E402
from ai_agent.coverage_agent import CoverageAgent  # noqa: E402
from ai_agent.diagnosis_agent import DiagnosisAgent  # noqa: E402
from ai_agent.executor_agent import ExecutorAgent  # noqa: E402

# Backward-compatible re-exports (v1 orchestrator CLI/tests may import these).
parse_results = tools.parse_results_xml


def run_sim(patterns_path, results_dir, iteration, seed, waves=False,
            test_filter=None):
    """v1-compatible wrapper around ExecutorAgent."""
    return ExecutorAgent(ROOT, results_dir).run_sim(
        patterns_path, iteration=iteration, seed=seed, waves=waves,
        test_filter=test_filter)


def log(agent, msg):
    print(f"[{agent}] {msg}", flush=True)


def archive_blackboard(results_dir, blackboard=None, source_path=None):
    """Copy a finished/previous blackboard into results/history/."""
    hist = Path(results_dir) / "history"
    hist.mkdir(parents=True, exist_ok=True)
    data = blackboard.snapshot() if blackboard is not None else \
        json.loads(Path(source_path).read_text())
    stamp = str(data.get("created_at", "run")).replace(":", "") \
        .replace("-", "").replace(" ", "_")
    dest = hist / f"run_{stamp}.json"
    dest.write_text(json.dumps(data, indent=2))
    return dest


def print_recap(blackboard, results_dir):
    """Limited-scope history recap restored from the savepoint."""
    r = blackboard.recap()
    hist_files = sorted((Path(results_dir) / "history").glob("run_*.json")) \
        if (Path(results_dir) / "history").exists() else []
    print("=== Restored DFX blackboard history (savepoint recap) ===")
    print(f"created={r['created_at']} target={r['target_coverage']} seed={r['seed']}")
    print(f"iterations={r['iterations']} patterns_total={r['patterns_total']} "
          f"last_fault_coverage={r['last_fault_coverage']} "
          f"last_sim_passed={r['last_sim_passed']}")
    print(f"undetected_faults={r['undetected_faults']}")
    print(f"dfx_coverage={r['dfx_coverage']} dfx_gaps={r['dfx_gaps']}")
    print(f"diagnosis={r['diagnosis_summary']}")
    print(f"triage_issues={r['triage_issues']} top={r['triage_top_issue']}")
    print(f"events={r['events']} archived_runs_in_state={r['archived_runs']} "
          f"history_files={len(hist_files)}")
    for bf in hist_files:
        print(f"  archived: {bf}")
    print("Resume with: --resume  (continues iteration numbering, "
          "reuses patterns + targeted candidates)")


def write_reports(report, results_dir):
    (results_dir / "dfx_report.json").write_text(json.dumps(report, indent=2))
    meta = report["pattern_meta"]
    lines = [
        "# DFx Verification Report (agentic AI)",
        "",
        f"- Target fault coverage: {report['target_coverage']:.1%}",
        f"- Achieved fault coverage: {meta.get('fault_coverage', 0):.1%} "
        f"({meta.get('faults_detected')}/{meta.get('faults_total')} faults, "
        f"{meta.get('patterns_selected')} pattern(s) from "
        f"{meta.get('candidates_evaluated')} candidates)",
        f"- Simulation passed: {report['sim_passed']} "
        f"({report['exec_result'].get('tests_run')} tests, "
        f"iterations: {len(report['iterations'])})",
        f"- LLM triage: {report['triage']['llm_status']}",
        "",
        "## Selected scan patterns",
        "",
        ", ".join(f"0x{p:02X}" for p in report["patterns"]),
        "",
        "## Deterministic fault coverage",
        "",
        f"- Undetected faults: {meta.get('undetected_faults') or 'none'}",
        f"- Scan controllability/observability: "
        f"{report['plan_summary']['controllability']:.0%} / "
        f"{report['plan_summary']['observability']:.0%} "
        f"({report['plan_summary']['length']} flops, chain "
        f"{report['plan_summary']['name']})",
        "",
        "## DFx coverage (merged tb_soc + dfx_tb coverage.json)",
        "",
    ]
    cov = report.get("coverage_analysis") or {}
    if cov.get("status") == "ok":
        lines.append(
            f"- DFx bins hit: {len(cov.get('dfx_hit', []))}/"
            f"{len(cov.get('dfx_registered', []))} "
            f"({cov.get('dfx_coverage', 0):.1%}); "
            f"functional gaps (advisory): "
            f"{cov.get('functional_gaps_count', 0)}")
        for gap in cov.get("dfx_gaps", []):
            lines.append(f"- DFx coverage gap (never hit): `{gap}`")
        for rec in cov.get("recommendations", []):
            lines.append(f"- {rec}")
    else:
        lines.append(f"- Coverage unavailable ({cov.get('status', 'n/a')}); "
                     "run without --skip-sim to populate coverage.json.")
    lines += ["", "## Diagnosis (undetected faults)", ""]
    diag = report.get("diagnosis") or {}
    if diag.get("advice"):
        for adv in diag["advice"]:
            lines.append(f"- **{adv['fault']}**: {adv.get('suggestion', '')} "
                         f"— {adv.get('reason', '')}")
    else:
        lines.append(f"- {diag.get('summary', 'none')}")
    lines += ["", "## Triage findings", ""]
    for issue in report["triage"]["issues"]:
        lines.append(f"- [{issue['severity']}] **{issue['category']}** — "
                     f"{issue['evidence']} → {issue['recommendation']}")
    if report["triage"]["llm_text"]:
        lines += ["", "## LLM root-cause analysis", "",
                  report["triage"]["llm_text"]]
    lines += ["", "## Reproduce", "",
              "```bash",
              "cd dfx_verification",
              "/usr/bin/python3 -m ai_agent.orchestrator "
              f"--target {report['target_coverage']} --seed {report['seed']}",
              "make WAVES=1   # waveforms: sim_build/dfx_wrapped_soc.fst",
              "```", "",
              f"Full agent memory: `{results_dir / 'blackboard.json'}`", ""]
    (results_dir / "dfx_report.md").write_text("\n".join(lines))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--target", type=float, default=0.95,
                    help="target stuck-at fault coverage (0..1)")
    ap.add_argument("--max-iter", type=int, default=3)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-llm", action="store_true",
                    help="skip the optional Gemini LLM triage pass")
    ap.add_argument("--skip-sim", action="store_true",
                    help="pattern generation + fault sim only, no cocotb run")
    ap.add_argument("--waves", action="store_true", help="keep sim waveforms")
    ap.add_argument("--test-filter", default=None,
                    help="run a single cocotb test (COCOTB_TEST_FILTER)")
    ap.add_argument("--resume", action="store_true",
                    help="restore results/blackboard.json savepoint and "
                         "continue iteration numbering/history")
    ap.add_argument("--history", action="store_true",
                    help="print a compact recap of the saved blackboard "
                         "history and exit (no planning/simulation)")
    args = ap.parse_args(argv)

    results_dir = ROOT / "results"
    results_dir.mkdir(exist_ok=True)
    bb_path = results_dir / "blackboard.json"

    if args.history:
        if not bb_path.exists():
            log("Orchestrator",
                f"--history: no savepoint at {bb_path} (run once first)")
            return 1
        print_recap(DfxBlackboard.load(bb_path), results_dir)
        return 0

    restored = bool(args.resume and bb_path.exists())
    if restored:
        blackboard = DfxBlackboard.load(bb_path)
        blackboard.log_event("Orchestrator",
                             f"restored savepoint: {blackboard.recap()}")
        log("Orchestrator",
            f"restored savepoint ({blackboard.recap()['iterations']} "
            "prior iteration(s)); continuing history")
    else:
        if bb_path.exists():  # never lose a previous run: archive it
            log("Orchestrator",
                f"archiving previous blackboard -> "
                f"{archive_blackboard(results_dir, source_path=bb_path)}")
        blackboard = DfxBlackboard(target_coverage=args.target, seed=args.seed)
    executor = ExecutorAgent(ROOT, results_dir)
    coverage_agent = CoverageAgent()
    diagnosis_agent = DiagnosisAgent()

    log("PlannerAgent", "parsing RTL -> DFx plan")
    plan = planner.build_plan(ROOT / "rtl")
    chain = plan["scan_chain"]
    blackboard.set_plan(plan)
    blackboard.log_event("PlannerAgent",
                         f"{chain['name']}: {chain['length']} flops, "
                         f"{chain['fault_sites']} fault sites, "
                         f"C={chain['controllability']:.0%} "
                         f"O={chain['observability']:.0%}, "
                         f"JTAG states={sorted(plan['jtag_tap']['states'])}, "
                         f"limitations={len(plan.get('limitations', []))}")
    log("PlannerAgent",
        f"{chain['name']}: {chain['length']} flops, "
        f"{chain['fault_sites']} fault sites, "
        f"C={chain['controllability']:.0%} O={chain['observability']:.0%}, "
        f"JTAG states={sorted(plan['jtag_tap']['states'])}")

    exec_result = {"passed": False, "tests_run": 0, "errors": []}
    pattern_meta = {}
    patterns = blackboard.patterns_so_far() if restored else []
    iterations = list(blackboard.state.get("iterations", [])) \
        if restored else []
    start_iter = len(iterations) + 1
    targeted_next = pattern_agent.targeted_candidates(
        blackboard.undetected_faults(), length=chain["length"]) \
        if restored else []
    if restored and targeted_next:
        log("Orchestrator",
            f"restored targeted candidates for undetected faults: "
            f"{[hex(p) for p in targeted_next]}")
    for iteration in range(start_iter, start_iter + args.max_iter):
        seed = args.seed + iteration - 1
        extra = None
        if iteration > start_iter or restored:
            extra = (patterns or []) + targeted_next
        pattern_meta, patterns = pattern_agent.generate(
            plan, ROOT / "patterns.json", seed=seed,
            target=args.target, extra_candidates=extra,
            n_random=64 if iteration == 1 else 128)
        cov = pattern_meta["fault_coverage"]
        log("PatternAgent",
            f"iter {iteration}: {pattern_meta['patterns_selected']} patterns "
            f"from {pattern_meta['candidates_evaluated']} candidates, "
            f"fault coverage {cov:.1%} (target {args.target:.1%})")

        # DiagnosisAgent: explain any undetected faults and craft the
        # targeted candidates the next iteration will feed back in.
        diagnosis = diagnosis_agent.advise_for_undetected(
            pattern_meta.get("undetected_faults"), length=chain["length"])
        targeted_next = pattern_agent.targeted_candidates(
            pattern_meta.get("undetected_faults"), length=chain["length"])
        if diagnosis["advice"]:
            log("DiagnosisAgent", diagnosis["summary"] +
                f"; targeted candidates for next iter: "
                f"{[hex(p) for p in targeted_next]}")
        blackboard.record_diagnosis(diagnosis)

        (results_dir / f"patterns_iter{iteration}.json").write_text(
            json.dumps({"patterns": patterns, "meta": pattern_meta}, indent=2))

        if args.skip_sim:
            exec_result = {"passed": True, "tests_run": 0, "errors": []}
        else:
            exec_result = executor.run_sim(
                ROOT / "patterns.json", iteration=iteration,
                seed=args.seed, waves=args.waves,
                test_filter=args.test_filter)
            log("ExecutorAgent",
                f"iter {iteration}: passed={exec_result['passed']} "
                f"tests={exec_result['tests_run']} "
                f"errors={len(exec_result['errors'])}")

        entry = {"iteration": iteration, "patterns": patterns,
                 "fault_coverage": cov,
                 "undetected_faults": pattern_meta.get("undetected_faults"),
                 "targeted_candidates_next": targeted_next,
                 "sim_passed": exec_result["passed"],
                 "tests_run": exec_result["tests_run"]}
        iterations.append(entry)
        blackboard.record_iteration(entry)
        blackboard.save(results_dir / "blackboard.json")
        if exec_result["passed"] and cov >= args.target:
            log("Orchestrator", "coverage target met, closing loop")
            break
        log("Orchestrator",
            "target not met - expanding candidate pool, next iteration")

    # CoverageAgent over the merged coverage.json (stale/absent under
    # --skip-sim is reported, not fatal).  Advisory only — see module doc.
    coverage_analysis = coverage_agent.run(ROOT / "coverage.json", plan)
    blackboard.record_coverage(coverage_analysis)
    if coverage_analysis["status"] == "ok":
        log("CoverageAgent",
            f"DFx bins {len(coverage_analysis['dfx_hit'])}/"
            f"{len(coverage_analysis['dfx_registered'])} hit "
            f"({coverage_analysis['dfx_coverage']:.1%}), "
            f"gaps={coverage_analysis['dfx_gaps'] or 'none'}")
    else:
        log("CoverageAgent", "no coverage.json yet (unavailable)")

    log_text = ""
    if not args.skip_sim and iterations:
        last_log = results_dir / f"sim_iter{iterations[-1]['iteration']}.log"
        if last_log.exists():
            log_text = last_log.read_text(errors="ignore")
    log("TriageAgent", "classifying results" +
        ("" if args.no_llm else " (+ optional LLM)"))
    triage = triage_agent.analyze(exec_result, plan, pattern_meta,
                                  log_text=log_text,
                                  use_llm=not args.no_llm)
    log("TriageAgent", f"llm: {triage['llm_status']}, "
                       f"issues={len(triage['issues'])}")
    blackboard.record_triage(triage)
    # Savepoint: append this run to the blackboard's own history, persist
    # the live savepoint, and archive a dated copy under results/history/.
    blackboard.state.setdefault("history", []).append(
        {"finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
         "restored_from_savepoint": restored,
         "recap": blackboard.recap()})
    blackboard.save(results_dir / "blackboard.json")
    archive_blackboard(results_dir, blackboard=blackboard)

    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "target_coverage": args.target,
        "seed": args.seed,
        "sim_passed": bool(exec_result["passed"]),
        "patterns": patterns,
        "pattern_meta": pattern_meta,
        "plan_summary": chain,
        "iterations": iterations,
        "coverage_analysis": coverage_analysis,
        "diagnosis": blackboard.state["diagnosis"],
        "blackboard": str(results_dir / "blackboard.json"),
        "restored_from_savepoint": restored,
        "recap": blackboard.recap(),
        "exec_result": {k: exec_result.get(k) for k in
                        ("passed", "returncode", "tests_run", "errors", "log")},
        "triage": triage,
    }
    write_reports(report, results_dir)
    ok = report["sim_passed"] and pattern_meta.get("fault_coverage", 0) >= args.target
    log("Orchestrator",
        f"done: sim_passed={report['sim_passed']} "
        f"fault_coverage={pattern_meta.get('fault_coverage', 0):.1%} -> "
        f"{results_dir / 'dfx_report.md'} (exit {'0' if ok else '1'})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
