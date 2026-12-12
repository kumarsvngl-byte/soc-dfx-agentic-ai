"""Unit tests for the DFx agents (no simulator needed).

Run:  /usr/bin/python3 tests/test_agents.py     (or: pytest tests/)
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ai_agent import fault_sim, pattern_agent            # noqa: E402
from ai_agent.blackboard import DfxBlackboard            # noqa: E402
from ai_agent.coverage_agent import CoverageAgent        # noqa: E402
from ai_agent.diagnosis_agent import DiagnosisAgent      # noqa: E402


def _fault(fid):
    return [f for f in fault_sim.fault_list(8) if f.id == fid][0]


def test_fault_sim_identity_and_detection():
    for p in (0x00, 0x55, 0xFF, 0xA5):
        assert fault_sim.readout_value(p, 8) == p
    assert fault_sim.evaluate([0x55], 8)["fault_coverage"] == 1.0
    assert fault_sim.evaluate([0x00], 8)["fault_coverage"] < 1.0


def test_bitparallel_equivalence():
    # detected_mask must match per-fault reference detection (n=8 exhaustive)
    for p in range(256):
        mask = fault_sim.detected_mask(p, 8)
        for j, f in enumerate(fault_sim.fault_list(8)):
            assert bool((mask >> j) & 1) == fault_sim.detects(p, f, 8)
    # compact_fast must select exactly what reference compact selects (n=16)
    pool = pattern_agent.candidate_patterns(16, seed=42, n_random=32)
    assert fault_sim.compact_fast(pool, 16, 1.0) == \
        fault_sim.compact(pool, 16, 1.0)
    assert fault_sim.evaluate_fast([0x55], 8) == fault_sim.evaluate([0x55], 8)


def test_targeted_candidates_detect_their_faults():
    for f in fault_sim.fault_list(8):
        cands = pattern_agent.targeted_candidates([f.id], 8)
        assert cands and fault_sim.detects(cands[0], f, 8), f.id


def test_diagnosis_truth_in_suspect_set():
    agent = DiagnosisAgent()
    for pat in (0x00, 0xFF, 0x55, 0xA5):
        for bit in range(8):
            stuck = 1 - ((pat >> bit) & 1)
            r = agent.diagnose(pat, pat ^ (1 << bit), 8)
            assert f"q{bit}_sa{stuck}" in r["primary_suspects"]
    for f in fault_sim.fault_list(8):
        pat = pattern_agent.targeted_candidates([f.id], 8)[0]
        obs = fault_sim.readout_value(pat, 8, f)
        assert f.id in agent.diagnose(pat, obs, 8)["primary_suspects"]


def test_blackboard_save_restore_recap():
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "blackboard.json"
        bb = DfxBlackboard(target_coverage=0.95, seed=42)
        bb.record_iteration({"iteration": 1, "patterns": [0x55],
                             "fault_coverage": 1.0, "sim_passed": True,
                             "undetected_faults": []})
        bb.save(path)
        restored = DfxBlackboard.load(path)
        assert restored.patterns_so_far() == [0x55]
        recap = restored.recap()
        assert recap["iterations"] == 1
        assert recap["last_fault_coverage"] == 1.0
        assert recap["patterns_total"] == 1


def test_coverage_unavailable_is_not_an_exception():
    cov = CoverageAgent().run("/nonexistent/coverage.json")
    assert cov["status"] == "unavailable"


if __name__ == "__main__":
    test_fault_sim_identity_and_detection()
    test_bitparallel_equivalence()
    test_targeted_candidates_detect_their_faults()
    test_diagnosis_truth_in_suspect_set()
    test_blackboard_save_restore_recap()
    test_coverage_unavailable_is_not_an_exception()
    print("ALL AGENT TESTS PASS")
