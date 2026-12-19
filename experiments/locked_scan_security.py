"""Locked-scan security measurements (main repo paper §IX).

A1 brute-force expectation: attempts = ceil(2^K / M) lockouts; mean
   unlock latency = 2^(K-1) key trials; cycles = 2 cycles/trial.
A2 gate-count estimate: yosys-naive mapping (documented approximation:
   1 DFF = 6 GE, XOR2 = 2, AND2 = 1.5, comparator input bit ~4 GE,
   counter bit ~5 GE) for baseline chain vs locked wrapper logic.
A3 functional overhead: +unlock cycles per test session (K+1 trials
   worst case in trials, 2 cycles each) vs 2*WIDTH shift cycles.
Outputs experiments/results/security_summary.json (+ printed table).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "results" / "security_summary.json"


def brute_force(key_bits, max_attempts):
    space = 1 << key_bits
    trials_to_unlock = (space + max_attempts - 1) // max_attempts  # lockouts+1
    mean_trials = (space + 1) / 2.0
    return {
        "key_bits": key_bits, "key_space": space,
        "trials_for_unlock_exhaustive": trials_to_unlock,
        "mean_trials_random_key": mean_trials,
        "unlock_cycles_mean": 2 * mean_trials,
        "unlock_cycles_correct_first_try": 2,
    }


def gate_estimate(width, key_bits, max_attempts):
    # baseline: WIDTH DFFs @6 GE + output mux 2 GE
    base = width * 6
    # lock logic: key comparator ~4 GE/bit, counter bits=ceil(log2(max+1))+3
    import math
    counter_bits = max(1, math.ceil(math.log2(max_attempts + 1))) + 3
    lock = key_bits * 4 + counter_bits * 5 + 12  # FSM/mux/misc
    return {"width": width, "baseline_ge": base,
            "lock_logic_ge": lock, "total_ge": base + lock,
            "overhead_pct_of_chain": lock / base * 100 if base else 0.0}


def main():
    rows = {}
    for k in (8, 16, 32, 64):
        rows[f"K{k}"] = brute_force(k, 3)
    rows["gates_w8_k8_m3"] = gate_estimate(8, 8, 3)
    rows["gates_w32_k32_m1000"] = gate_estimate(32, 32, 1000)
    rows["gates_w1024_k32_m1000"] = gate_estimate(1024, 32, 1000)
    # unlock overhead vs shift cycles (correct key presented once)
    rows["unlock_overhead"] = {
        "unlock_cycles_correct_key": 2,
        "shift_cycles_w8": 16, "shift_cycles_w32": 64,
        "overhead_pct_w32": 2 / 64 * 100,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rows, indent=2))
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
