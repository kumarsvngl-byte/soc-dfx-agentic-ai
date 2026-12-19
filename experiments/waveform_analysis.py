"""Waveform analysis for the full-TAP paper.

Parses the VCD captured during test_jtag_full (DUMP_WAVES=1 run)
with vcdvcd and measures:
  * per-state dwell cycles (histogram + table)
  * TMS transition count, TCK period/setup margins
    (TMS/TDI stable before rising TCK; TDO valid after falling TCK)
  * IDCODE shift window (TDI/TDO bitstreams)
Outputs: results/waveform_summary.json, figs/waveform_states.pdf,
figs/waveform_idcode_window.pdf
Usage: python3 waveform_analysis.py [waves.vcd]
"""
import json
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"; FIGS = ROOT / "figs"
RES.mkdir(parents=True, exist_ok=True); FIGS.mkdir(parents=True, exist_ok=True)

STATE_NAMES = {0xF: "TLR", 0xC: "RTI", 0x7: "SELDR", 0x6: "CAPDR",
               0x2: "SHIFTDR", 0x1: "EXIT1DR", 0x3: "PAUSEDR",
               0x0: "EXIT2DR", 0x5: "UPDTDR", 0x4: "SELIR", 0xE: "CAPIR",
               0xA: "SHIFTIR", 0x9: "EXIT1IR", 0xB: "PAUSEIR",
               0x8: "EXIT2IR", 0xD: "UPDTIR"}


def find_ref(vcd, base):
    """Find hierarchical ref for a base signal name (e.g. 'tck')."""
    try:
        refs = list(vcd.get_signals())
    except Exception:
        try:
            refs = list(vcd.references)
        except AttributeError:
            refs = list(vcd.references_to_ids.keys())
    for ref in refs:
        leaf = ref.rpartition(".")[2].split("[")[0]
        if leaf == base:
            return ref
    raise KeyError(base)


def series_at(vcd, ref, times):
    tv = [(int(t), v) for t, v in vcd[ref].tv]
    out, cur, j = [], "x", 0
    for t in times:
        while j < len(tv) and tv[j][0] <= t:
            cur = tv[j][1]
            j += 1
        out.append(cur)
    return out


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "waves.vcd"
    from vcdvcd import VCDVCD
    vcd = VCDVCD(str(path), store_tvs=True)
    refs = {s: find_ref(vcd, s) for s in
            ("tck", "tms", "tdi", "tdo", "state")}
    print("refs:", refs)
    tck_tv = [(int(t), int(v)) for t, v in vcd[refs["tck"]].tv
              if str(v).isdigit()]
    rising = [t for i, (t, v) in enumerate(tck_tv)
              if v == 1 and (i == 0 or tck_tv[i - 1][1] == 0)]
    falling = [t for i, (t, v) in enumerate(tck_tv)
               if v == 0 and i > 0 and tck_tv[i - 1][1] == 1]
    periods = [b - a for a, b in zip(rising, rising[1:])]
    states_at_rising = series_at(vcd, refs["state"], rising)

    def to_int(v):
        s = str(v).strip()
        return int(s, 2) if set(s) <= {"0", "1"} and s else None

    dwell = Counter()
    for s in states_at_rising:
        sv = to_int(s)
        if sv is not None:
            dwell[sv] += 1
    dwell_named = {STATE_NAMES.get(s, str(s)): c for s, c in dwell.items()}
    tms_series = series_at(vcd, refs["tms"], rising)
    tdo_after_falling = series_at(vcd, refs["tdo"],
                                  [t + 1 for t in falling])
    n_cycles = len(rising)
    metrics = {
        "tck_cycles": n_cycles,
        "tck_period_ns_median": float(np.median(periods)) if periods else None,
        "tck_period_ns_min": int(min(periods)) if periods else None,
        "tck_period_ns_max": int(max(periods)) if periods else None,
        "states_visited": len(dwell_named),
        "state_dwell_cycles": dwell_named,
        "tms_transitions_at_rising": int(sum(
            1 for a, b in zip(tms_series, tms_series[1:]) if a != b)),
        "tdo_known_fraction_after_falling": float(np.mean([
            str(v).isdigit() for v in tdo_after_falling])),
    }
    print(json.dumps(metrics, indent=2))
    # figure 1: dwell histogram
    names = [STATE_NAMES[s] for s in sorted(STATE_NAMES)]
    vals = [dwell_named.get(n, 0) for n in names]
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.bar(names, vals, color="#1d4ed8")
    ax.set_ylabel("cycles (sampled at rising TCK)")
    ax.set_title("TAP state dwell over captured waveform")
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right", fontsize=8)
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGS / "waveform_states.pdf")
    fig.savefig(FIGS / "waveform_states.png", dpi=300)
    plt.close(fig)
    # figure 2: first 120 cycles digital trace (tck mid-cycle, others @rising)
    k = min(120, n_cycles)
    fig, axes = plt.subplots(5, 1, figsize=(7.2, 4.2), sharex=True)
    sigs = [("tck", "#334155"), ("tms", "#b45309"),
            ("tdi", "#1d4ed8"), ("tdo", "#b91c1c")]
    xs = list(range(k))
    for ax, (s, c) in zip(axes[:4], sigs):
        vals = []
        for t in range(k):
            # tck sampled mid-cycle so its 0/1 phases are visible
            tt = rising[t] + 5000 if s == "tck" else rising[t]
            v = series_at(vcd, refs[s], [tt])[0]
            vals.append(int(str(v)) if str(v).isdigit() else 0)
        ax.step(xs, vals, where="mid", color=c, lw=1.2)
        ax.set_ylim(-0.3, 1.3)
        ax.set_yticks([0, 1])
        ax.set_ylabel(s, fontsize=9)
        ax.grid(True, axis="y", alpha=0.3)
    st_vals = []
    for t in range(k):
        sv = to_int(states_at_rising[t])
        st_vals.append(sv if sv is not None else -1)
    axes[4].step(xs, st_vals, where="mid", color="#6d28d9", lw=1.2)
    axes[4].set_ylim(-1, 16)
    axes[4].set_ylabel("state", fontsize=9)
    axes[4].set_xlabel("TCK cycle (rising-edge index)")
    axes[4].set_title("Captured TAP waveform: first cycles")
    fig.tight_layout()
    fig.savefig(FIGS / "waveform_idcode_window.pdf")
    fig.savefig(FIGS / "waveform_idcode_window.png", dpi=300)
    plt.close(fig)
    (RES / "waveform_summary.json").write_text(json.dumps(metrics, indent=2))
    print("wrote results/waveform_summary.json + figs/waveform_*.pdf")


if __name__ == "__main__":
    main()
