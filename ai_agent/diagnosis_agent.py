"""Diagnosis agent: localise a scan failure to flop(s) / fault(s).

Two deterministic techniques, both exact against the RTL Python model
(``fault_sim`` mirrors ``rtl/scan_chain.v`` + the cocotb ScanAgent):

1. Readback diff — XOR expected vs observed readout; each differing bit
   nominates that flop stuck-at the observed value.  This is the model
   the cocotb fault-injection test uses (corrupted value deposited once,
   then read out), and it localises to the exact flop.
2. Signature matching — simulate every single *persistent* stuck-at
   fault for the failing pattern and keep faults whose faulty readout
   *equals* the observed readout.  Honest limitation of a serial chain:
   a persistent stuck-at-0 anywhere kills every bit that must pass it,
   so one readout identifies the polarity class (all sa0 -> 0x00,
   all sa1 -> 0xFF), not the exact flop.  ``primary_suspects`` therefore
   reports the full matching candidate set; the diff model above is
   what pinpoints a flop, and intersecting candidates across patterns
   with different load lengths is the way to narrow further.

It also advises on undetected faults from compaction: for each fault it
states the flavoured pattern needed to detect it (the PatternAgent's
``targeted_candidates`` generates them).  No LLM involved.
"""
import re

from ai_agent import fault_sim, tools

_Q_FAULT = re.compile(r"q(\d+)_sa([01])$")


def diagnose_readback(pattern, observed, length=8):
    diff = tools.xor_diff(pattern, observed, length)
    candidates = []
    for i in diff["bits"]:
        expected_bit = (pattern >> i) & 1
        observed_bit = (observed >> i) & 1
        candidates.append({
            "flop": f"scan_reg[{i}]",
            "position": i,
            "expected_bit": expected_bit,
            "observed_bit": observed_bit,
            "likely_fault": f"q{i}_sa{observed_bit}",
        })
    return {"expected": diff["expected"], "observed": diff["observed"],
            "diff": diff["diff"], "detected": diff["detected"],
            "candidate_flops": candidates}


def signature_diagnosis(pattern, observed, length=8):
    """Faults whose simulated faulty readout matches `observed` exactly."""
    mask = (1 << length) - 1
    observed &= mask
    if observed == (pattern & mask):
        return {"detected": False, "matching_faults": []}
    matches = [f.id for f in fault_sim.fault_list(length)
               if fault_sim.readout_value(pattern, length, f) == observed]
    return {"detected": True, "matching_faults": matches}


def undetected_advice(undetected_ids, length=8):
    """Per undetected fault: why it escaped + pattern flavour to catch it."""
    advice = []
    all_ones = (1 << length) - 1
    for fid in undetected_ids or []:
        m = _Q_FAULT.match(fid)
        if m:
            bit, stuck = int(m.group(1)), int(m.group(2))
            need = all_ones ^ (1 << bit) if stuck else (1 << bit)
            advice.append({
                "fault": fid,
                "reason": (f"flop {bit} stuck-at-{stuck} never held the "
                           f"opposite value {1 - stuck} during readout"),
                "suggested_pattern": need,
                "suggestion": (f"load 0x{need:02X} (bit {bit} = "
                               f"{1 - stuck}, others {'1' if stuck else '0'})"),
            })
        elif fid == "in_sa0":
            advice.append({"fault": fid, "suggested_pattern": all_ones,
                           "reason": "scan_in stuck-at-0 masks shifted-in 1s",
                           "suggestion": f"load 0x{all_ones:02X}"})
        elif fid == "in_sa1":
            advice.append({"fault": fid, "suggested_pattern": 0,
                           "reason": "scan_in stuck-at-1 masks shifted-in 0s",
                           "suggestion": "load 0x00"})
        else:
            advice.append({"fault": fid, "suggested_pattern": None,
                           "reason": "unknown fault id",
                           "suggestion": "inspect fault_sim.fault_list"})
    return advice


class DiagnosisAgent:
    name = "DiagnosisAgent"

    def diagnose(self, pattern, observed, length=8):
        result = diagnose_readback(pattern, observed, length)
        result.update(signature_diagnosis(pattern, observed, length))
        # Fuse the two models: persistent-signature matches (polarity
        # class) intersected with readback-diff candidates (exact bits).
        # An all-0/all-1 readout additionally nominates the scan_in path.
        # Intersection when non-empty (narrows e.g. 9-fault polarity class
        # to 2 suspects for targeted patterns), else signature set, else
        # diff candidates.  Truth is retained in the suspect set in all
        # single-fault cases under either model (verified in E4).
        mask = (1 << length) - 1
        diff_likely = [c["likely_fault"] for c in result["candidate_flops"]]
        if (observed & mask) == 0 and (pattern & mask) != 0:
            diff_likely.append("in_sa0")
        if (observed & mask) == mask and (pattern & mask) != mask:
            diff_likely.append("in_sa1")
        inter = [f for f in result["matching_faults"] if f in diff_likely]
        result["primary_suspects"] = inter or result["matching_faults"] \
            or diff_likely
        result["diff_likely_faults"] = diff_likely
        return result

    def advise_for_undetected(self, undetected_ids, length=8):
        if not undetected_ids:
            return {"undetected": [], "advice": [],
                    "summary": "no undetected faults"}
        advice = undetected_advice(undetected_ids, length)
        return {"undetected": list(undetected_ids), "advice": advice,
                "summary": (f"{len(advice)} undetected fault(s); "
                            "targeted patterns suggested for next iteration")}
