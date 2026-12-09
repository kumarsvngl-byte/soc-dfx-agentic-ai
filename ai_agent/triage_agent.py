"""Triage agent: classify simulation failures + coverage gaps.

Deterministic rules run first (keyword classification over the sim log,
structural known-issue detection from the plan, fault-coverage gaps).
An optional LLM pass (Gemini, when GEMINI_API_KEY/GEMINI_MODEL are set)
adds a free-text root-cause analysis; any LLM failure falls back to the
rule-based result so the pipeline always completes offline.
"""
from ai_agent.llm import llm_analyze as _llm_analyze_impl

SEVERITY_ORDER = {"high": 0, "medium": 1, "info": 2}

_DFX_PROMPT = (
    "You are a senior DFx (DFT) verification engineer. Analyse the "
    "following scan/JTAG verification run summary. Give concise "
    "bullet points: likely root causes, which RTL files/lines to "
    "inspect, and concrete next actions. Do not invent signal "
    "names not present in the summary.\n\n")


def _classify_error(msg):
    low = msg.lower()
    if "x/z" in low or "still x" in low or "uninitial" in low:
        return ("x_propagation", "high",
                "Register/output is X: check for missing reset/initial value "
                "in the RTL (scan_chain.v scan_reg, jtag_tap.v state/tdo have none).")
    if "scan" in low:
        return ("scan_mismatch", "high",
                "scan_out disagrees with the golden shift model: check scan_en "
                "gating, shift direction ({scan_in, reg[7:1]}), and sampling phase.")
    if "framing" in low or "uart" in low:
        return ("uart_framing", "high",
                "UART framing error: verify bit period (100 ns) and stop-bit sampling.")
    if "expected" in low and "got" in low:
        return ("data_mismatch", "high",
                "Byte-level data mismatch between stimulus and DUT output.")
    if "shift_dr" in low or "stuck" in low:
        return ("jtag_tap_limitation", "medium",
                "TAP cannot leave SHIFT_DR: rtl/jtag_tap.v defines no "
                "UPDATE_DR/EXIT states (known stub limitation).")
    if "timeout" in low:
        return ("timeout", "medium", "Test timed out: check clock generation and handshakes.")
    return ("unknown", "medium", "Unclassified error: inspect the linked sim log.")


def rule_based_triage(exec_result, plan, pattern_meta, log_text=""):
    issues = []
    seen = set()

    def add(category, severity, evidence, recommendation):
        key = (category, evidence[:80])
        if key in seen:
            return
        seen.add(key)
        issues.append({"category": category, "severity": severity,
                       "evidence": evidence, "recommendation": recommendation})

    for err in exec_result.get("errors", []):
        cat, sev, rec = _classify_error(err)
        add(cat, sev, err.strip(), rec)
    if log_text and "SHIFT_DR" in log_text and "stuck" in log_text.lower():
        add("jtag_tap_limitation", "medium",
            "Checker warning: TAP stuck in SHIFT_DR",
            "Add UPDATE_DR/SELECT_DR states to rtl/jtag_tap.v or keep "
            "operating in SHIFT_DR only (current TB behaviour).")

    # Planner-derived structured limitations (v2); fall back to the
    # structural flags for plans built by older planner versions.
    limitations = plan.get("limitations")
    if limitations:
        for lim in limitations:
            add("known_rtl_limitation", lim.get("severity", "info"),
                lim["evidence"], lim["recommendation"])
    else:
        if not plan["jtag_tap"]["has_shift_dr_exit"]:
            add("known_rtl_limitation", "info",
                "jtag_tap.v has no SHIFT_DR exit states",
                "Documented stub limitation; TB deposits state=RESET at t=0 and "
                "operates only RESET->IDLE->SHIFT_DR.")
        if not plan["scan_chain"]["has_initial_value"]:
            add("known_rtl_limitation", "info",
                "scan_chain.v scan_reg has no initial/reset value",
                "TB deposits scan_reg=0 at t=0; add an initial block or scan reset in RTL.")

    if pattern_meta:
        undetected = pattern_meta.get("undetected_faults") or []
        if undetected:
            add("fault_coverage_gap", "high",
                f"Undetected faults: {', '.join(undetected)} "
                f"(coverage {pattern_meta.get('fault_coverage', 0):.1%})",
                "Generate more diverse candidates (walking/random with a new "
                "seed) and re-compact; check for uncontrollable/unobservable sites.")
        cov = pattern_meta.get("fault_coverage", 0)
        tgt = pattern_meta.get("target_coverage", 0)
        if cov < tgt:
            add("coverage_target_missed", "medium",
                f"Fault coverage {cov:.1%} below target {tgt:.1%}",
                "Run another closure iteration with an expanded candidate pool.")

    issues.sort(key=lambda i: SEVERITY_ORDER.get(i["severity"], 3))
    return issues


def llm_analyze(summary_text):
    """Optional Gemini analysis. Returns (text_or_None, status_string).

    Thin DFx-prompted wrapper over ``ai_agent.llm`` (kept for backward
    compatibility); all network/fallback handling lives there.
    """
    return _llm_analyze_impl(summary_text, system_prompt=_DFX_PROMPT)


def analyze(exec_result, plan, pattern_meta, log_text="", use_llm=True):
    issues = rule_based_triage(exec_result, plan, pattern_meta, log_text)
    summary_lines = [
        f"Simulation passed: {exec_result.get('passed')}",
        f"Tests: {exec_result.get('tests_run')} run, errors: {len(exec_result.get('errors', []))}",
    ]
    if pattern_meta:
        summary_lines.append(
            f"Fault coverage: {pattern_meta.get('fault_coverage', 0):.1%} "
            f"(target {pattern_meta.get('target_coverage', 0):.1%}), "
            f"patterns={pattern_meta.get('patterns_selected')}, "
            f"undetected={pattern_meta.get('undetected_faults')}")
    for issue in issues:
        summary_lines.append(
            f"[{issue['severity']}] {issue['category']}: {issue['evidence']} "
            f"-> {issue['recommendation']}")
    summary = "\n".join(summary_lines)

    llm_text, llm_status = (None, "skipped: --no-llm")
    if use_llm:
        llm_text, llm_status = llm_analyze(summary)
    return {"issues": issues, "summary": summary,
            "llm_text": llm_text, "llm_status": llm_status}
