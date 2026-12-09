"""Coverage agent: turns the merged tb_soc+dfx coverage.json into DFx gaps.

Reads the Coverage file written by the cocotb env (shared by the
functional tb_soc agents and the DFx ScanAgent) and splits bins into
DFx-relevant (``scan_*`` / ``jtag_*``) and functional.  DFx gaps become
advisory recommendations; functional gaps are *reported* but never gate
DFx closure, because the DFx suite intentionally does not exercise every
functional bin (e.g. ``spi_byte_0x00``) — those belong to tb_soc.

Deterministic only; a missing file (e.g. ``--skip-sim`` before any run)
yields ``status="unavailable"`` instead of an exception.
"""
from ai_agent import tools

DFX_PREFIXES = ("scan_", "jtag_")


def _is_dfx(bin_name):
    return bin_name.startswith(DFX_PREFIXES)


def analyze(coverage_path, plan=None):
    cov = tools.read_coverage_file(coverage_path)
    if cov["status"] != "ok":
        return {"status": "unavailable", "source": str(coverage_path),
                "dfx_hit": [], "dfx_gaps": [], "functional_gaps_count": 0,
                "percent_registered": None, "recommendations": [
                    "No coverage.json found: run without --skip-sim first."]}

    hits = cov["hits"]
    # Bin universe = registered ∪ hit: some bins (e.g. scan_fault_detected)
    # are hit by agents that never formally register them, and they must
    # still count as covered rather than vanish from the analysis.
    registered = list(dict.fromkeys(
        list(cov["registered"]) + [b for b in hits if hits.get(b, 0) > 0]))
    dfx_registered = [b for b in registered if _is_dfx(b)]
    dfx_hit = [b for b in dfx_registered if hits.get(b, 0) > 0]
    dfx_gaps = [b for b in dfx_registered if hits.get(b, 0) == 0]
    functional_gaps = [b for b in registered
                       if not _is_dfx(b) and hits.get(b, 0) == 0]

    recommendations = []
    if hits.get("scan_fault_injected", 0) > 0 and \
            hits.get("scan_fault_detected", 0) == 0:
        recommendations.append(
            "Faults were injected but none detected: inspect scan readout "
            "path / ScanAgent scoreboard (see DiagnosisAgent).")
    if "scan_pattern_executed" in dfx_gaps:
        recommendations.append(
            "No scan pattern executed yet: check DFX_PATTERNS_JSON wiring "
            "in the ExecutorAgent run.")
    if "jtag_state_shift_dr" in dfx_gaps:
        recommendations.append(
            "JTAG never reached SHIFT_DR: check TAP deposit/navigation in "
            "tb_soc env (jtag_tap.v has no initial state).")
    for gap in dfx_gaps:
        if not any(gap in r for r in recommendations):
            recommendations.append(
                f"DFx coverage gap '{gap}' never hit: add/extend a DFx "
                "test or pattern exercising it.")

    return {
        "status": "ok",
        "source": str(coverage_path),
        "percent_registered": cov["percent_registered"],
        "dfx_registered": dfx_registered,
        "dfx_hit": dfx_hit,
        "dfx_gaps": dfx_gaps,
        "dfx_coverage": (len(dfx_hit) / len(dfx_registered)
                         if dfx_registered else 1.0),
        "functional_gaps": functional_gaps,
        "functional_gaps_count": len(functional_gaps),
        "recommendations": recommendations,
    }


class CoverageAgent:
    """Thin agent wrapper: analyze() reads the blackboard outputs."""

    name = "CoverageAgent"

    def run(self, coverage_path, plan=None):
        return analyze(coverage_path, plan)
