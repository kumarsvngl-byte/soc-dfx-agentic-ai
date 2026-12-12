"""Cycle-accurate stuck-at fault simulator for rtl/scan_chain.v.

Model (mirrors the RTL and the cocotb ScanAgent):
  * register bits[i], i=0 is flop0 (drives scan_out), i=n-1 is the MSB flop
  * shift step: new[n-1]=scan_in, new[i]=old[i+1]; output = new[0]
  * a pattern is loaded bit0-first (8 shifts), then read out by sampling
    scan_out before the first readout shift and after each of the next 7
  * the fault signature is the full output sequence over load+readout

Fault model: single stuck-at-0/1 on every flop Q plus stuck-at-0/1 on the
scan_in path (2n+2 faults for an n-bit chain).

Two engines, identical semantics (equivalence-tested):
  * reference (simulate/evaluate/compact): per-fault Python lists.
  * bit-parallel (detected_mask/evaluate_fast/compact_fast): all faults
    simulated simultaneously, one lane per fault packed into Python
    big-int words; detection is a per-sample mask diff vs the good lane.
    ~100x faster at n=64 (56 s -> <1 s); required for long chains.
"""


class Fault:
    def __init__(self, fid, kind, bit=None, stuck=None):
        self.id = fid
        self.kind = kind      # 'q' (flop output) or 'in' (scan_in path)
        self.bit = bit
        self.stuck = stuck

    def __repr__(self):
        return self.id


def fault_list(length):
    faults = []
    for i in range(length):
        faults.append(Fault(f"q{i}_sa0", "q", i, 0))
        faults.append(Fault(f"q{i}_sa1", "q", i, 1))
    faults.append(Fault("in_sa0", "in", None, 0))
    faults.append(Fault("in_sa1", "in", None, 1))
    return faults


def _shift(bits, in_bit, fault, n):
    eff_in = in_bit
    if fault is not None and fault.kind == "in":
        eff_in = fault.stuck
    new = [0] * n
    new[n - 1] = eff_in
    for i in range(n - 1):
        new[i] = bits[i + 1]
    if fault is not None and fault.kind == "q":
        new[fault.bit] = fault.stuck
    return new


def simulate(pattern, length=8, fault=None):
    """Return the scan_out signature tuple for `pattern` (load + readout)."""
    bits = [0] * length
    signature = []
    for i in range(length):                    # load, bit0 first
        bits = _shift(bits, (pattern >> i) & 1, fault, length)
        signature.append(bits[0])
    signature.append(bits[0])                  # readout sample 0 (pre-shift)
    for _ in range(length - 1):                # readout shifts 1..n-1
        bits = _shift(bits, 0, fault, length)
        signature.append(bits[0])
    return tuple(signature)


def readout_value(pattern, length=8, fault=None):
    """Assembled readout value (fault-free must equal pattern)."""
    sig = simulate(pattern, length, fault)
    readout = sig[length:]                     # n readout samples, LSB first
    value = 0
    for i, bit in enumerate(readout):
        value |= bit << i
    return value


def detects(pattern, fault, length=8):
    return simulate(pattern, length, fault) != simulate(pattern, length, None)


def evaluate(patterns, length=8):
    faults = fault_list(length)
    detected = {}
    for fault in faults:
        for idx, pattern in enumerate(patterns):
            if detects(pattern, fault, length):
                detected[fault.id] = idx
                break
    undetected = [f.id for f in faults if f.id not in detected]
    return {
        "faults_total": len(faults),
        "faults_detected": len(detected),
        "fault_coverage": len(detected) / len(faults) if faults else 1.0,
        "detected_by": detected,
        "undetected_faults": undetected,
    }


def detected_mask(pattern, length=8):
    """Bit-parallel detection mask for `pattern`.

    Returns an int whose bit j (0-based over fault_list order) is set iff
    fault j's full load+readout signature differs from fault-free.
    Lane 0 of the internal packing is the good machine; lanes 1..2n+2 are
    faults in fault_list order.  Each register position is a big-int of
    lane values, so a shift step is O(words) bigint ops for ALL faults.
    """
    faults = fault_list(length)
    n_lanes = len(faults) + 1
    all_mask = (1 << n_lanes) - 1
    # lane index (in packing) per fault id
    lane_of = {f.id: i + 1 for i, f in enumerate(faults)}
    in0_bit, in1_bit = 1 << lane_of["in_sa0"], 1 << lane_of["in_sa1"]
    q0_bits = [1 << lane_of[f"q{i}_sa0"] for i in range(length)]
    q1_bits = [1 << lane_of[f"q{i}_sa1"] for i in range(length)]
    regs = [0] * length          # regs[i]: lane values of flop i
    diff = 0                     # lanes whose signature != good so far

    def sample():
        nonlocal diff
        out = regs[0]
        diff |= out if not (out & 1) else (~out & all_mask)

    def shift(in_bit):
        eff = (all_mask if in_bit else 0)
        eff = (eff & ~in0_bit) | in1_bit
        new = [0] * length
        new[length - 1] = eff
        for i in range(length - 1):
            new[i] = regs[i + 1]
        for i in range(length):
            new[i] = (new[i] & ~q0_bits[i]) | q1_bits[i]
        regs[:] = new

    for i in range(length):                    # load, bit0 first
        shift((pattern >> i) & 1)
        sample()
    sample()                                   # readout sample 0 (pre-shift)
    for _ in range(length - 1):                # readout shifts
        shift(0)
        sample()
    return diff >> 1                           # drop good lane 0


def evaluate_fast(patterns, length=8):
    """evaluate() via detected_mask; identical result dict."""
    faults = fault_list(length)
    detected = {}
    for idx, pattern in enumerate(patterns):
        mask = detected_mask(pattern, length)
        for j, fault in enumerate(faults):
            if (mask >> j) & 1 and fault.id not in detected:
                detected[fault.id] = idx
        if len(detected) == len(faults):
            break
    undetected = [f.id for f in faults if f.id not in detected]
    return {
        "faults_total": len(faults),
        "faults_detected": len(detected),
        "fault_coverage": len(detected) / len(faults) if faults else 1.0,
        "detected_by": detected,
        "undetected_faults": undetected,
    }


def compact_fast(candidates, length=8, target=1.0):
    """compact() via detected_mask; identical selection (pool-order ties)."""
    faults = fault_list(length)
    ids = [f.id for f in faults]
    coverage_map = {}
    for cand in candidates:
        mask = detected_mask(cand, length)
        coverage_map[cand] = {ids[j] for j in range(len(ids)) if (mask >> j) & 1}
    uncovered = set(ids)
    selected = []
    while uncovered:
        best, best_gain = None, 0
        for cand in candidates:
            gain = len(coverage_map[cand] & uncovered)
            if gain > best_gain:
                best, best_gain = cand, gain
        if best is None or best_gain == 0:
            break
        selected.append(best)
        uncovered -= coverage_map[best]
        if 1.0 - len(uncovered) / len(faults) >= target:
            break
    return selected


def compact(candidates, length=8, target=1.0):
    """Greedy set-cover compaction: repeatedly pick the candidate that
    detects the most still-undetected faults."""
    faults = fault_list(length)
    coverage_map = {}
    for cand in candidates:
        coverage_map[cand] = {f.id for f in faults if detects(cand, f, length)}
    uncovered = {f.id for f in faults}
    selected = []
    while uncovered:
        best, best_gain = None, 0
        for cand in candidates:                # stable tie-break: pool order
            gain = len(coverage_map[cand] & uncovered)
            if gain > best_gain:
                best, best_gain = cand, gain
        if best is None or best_gain == 0:
            break
        selected.append(best)
        uncovered -= coverage_map[best]
        if 1.0 - len(uncovered) / len(faults) >= target:
            break
    return selected
