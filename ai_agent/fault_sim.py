"""Cycle-accurate stuck-at fault simulator for rtl/scan_chain.v.

Model (mirrors the RTL and the cocotb ScanAgent):
  * register bits[i], i=0 is flop0 (drives scan_out), i=n-1 is the MSB flop
  * shift step: new[n-1]=scan_in, new[i]=old[i+1]; output = new[0]
  * a pattern is loaded bit0-first (8 shifts), then read out by sampling
    scan_out before the first readout shift and after each of the next 7
  * the fault signature is the full output sequence over load+readout

Fault model: single stuck-at-0/1 on every flop Q plus stuck-at-0/1 on the
scan_in path (2n+2 faults for an n-bit chain).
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
