"""Pattern generation agent: candidate pool -> fault-sim compaction.

Candidates combine directed DFx patterns (all-0/all-1, checkerboards,
walking-1/0) with seeded random patterns.  The agent then runs the
stuck-at fault simulator over the pool and greedily compacts it to the
smallest pattern set meeting the coverage target.
"""
import json
import random
import re
from pathlib import Path

from ai_agent import fault_sim

_Q_FAULT = re.compile(r"q(\d+)_sa([01])$")


def _all_ones(length):
    return (1 << length) - 1


def candidate_patterns(length, seed=42, n_random=64):
    pool = []

    def add(v):
        v &= _all_ones(length)
        if v not in pool:
            pool.append(v)

    add(0)
    add(_all_ones(length))
    add(sum(1 << i for i in range(0, length, 2)))          # 0101...
    add(sum(1 << i for i in range(1, length, 2)))          # 1010...
    for i in range(length):                                # walking-1 / walking-0
        add(1 << i)
        add(_all_ones(length) ^ (1 << i))
    rng = random.Random(seed)
    for _ in range(n_random):
        add(rng.randrange(1 << length))
    return pool


def targeted_candidates(undetected_ids, length=8):
    """Deterministic patterns crafted to detect specific undetected faults.

    A flop stuck-at-0 is only detected by a pattern holding 1 in that bit
    (and vice versa); scan_in stuck-at-0/1 needs all-1/all-0.  The
    DiagnosisAgent explains *why* each fault escaped; this generates the
    fix.  (For this 8-bit chain the directed+random pool already covers
    everything — targeted generation is what scales to long chains where
    random sampling cannot be exhaustive.)
    """
    pool = []

    def add(v):
        v &= _all_ones(length)
        if v not in pool:
            pool.append(v)

    for fid in undetected_ids or []:
        m = _Q_FAULT.match(fid)
        if m:
            bit, stuck = int(m.group(1)), int(m.group(2))
            add((1 << bit) if stuck == 0 else (_all_ones(length) ^ (1 << bit)))
        elif fid == "in_sa0":
            add(_all_ones(length))
        elif fid == "in_sa1":
            add(0)
    return pool


def generate(plan, out_path, seed=42, target=1.0, extra_candidates=None, n_random=64):
    length = plan["scan_chain"]["length"]
    pool = candidate_patterns(length, seed=seed, n_random=n_random)
    if extra_candidates:
        for v in extra_candidates:
            if v not in pool:
                pool.append(v & _all_ones(length))
    selected = fault_sim.compact_fast(pool, length=length, target=target)
    result = fault_sim.evaluate_fast(selected, length=length)
    meta = {
        "generator": "ai_pattern_agent (directed+random pool, greedy fault compaction)",
        "chain": plan["scan_chain"]["name"],
        "chain_length": length,
        "seed": seed,
        "candidates_evaluated": len(pool),
        "patterns_selected": len(selected),
        "faults_total": result["faults_total"],
        "faults_detected": result["faults_detected"],
        "fault_coverage": result["fault_coverage"],
        "target_coverage": target,
        "undetected_faults": result["undetected_faults"],
    }
    payload = {"patterns": selected, "meta": meta}
    Path(out_path).write_text(json.dumps(payload, indent=2))
    return meta, selected
