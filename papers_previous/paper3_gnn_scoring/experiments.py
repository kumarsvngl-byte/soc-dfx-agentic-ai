"""Paper 3 experiments: graph-based root-cause ranking.

Cycle-accurate Python model of the 3-state FSM DUT from the original
manuscript (Listing 1 there): state0 ready=1 (valid&&tlp==0xAA ->2,
valid&&tlp!=0xAA ->1), state1 idle, state2 error pulse.  Signal
dependency graph + one fixed mean-aggregation propagation round
(GNN-style, untrained) + weighted score
Score = .4E + .25B + .2T + .15C  (E expectation-mismatch per node,
B backpressure, T temporal-anomaly z-score vs normal baseline
after one mean-aggregation round, C centrality).
Faults injected per signal (6 types x 30 cases).  Baselines: random,
toggle-count, centrality-only.  All seeded/synthetic; see paper text.
"""
import json
import random
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

ROOT = Path(__file__).resolve().parent
RES = ROOT / "results"; FIGS = ROOT / "figs"
RES.mkdir(parents=True, exist_ok=True); FIGS.mkdir(parents=True, exist_ok=True)
SEED = 42
NODES = ["clk", "rst", "valid", "ready", "error", "tlp_eq", "state0", "state1"]
EDGES = [("clk", "state0"), ("clk", "state1"), ("rst", "state0"),
         ("rst", "state1"), ("rst", "ready"), ("rst", "error"),
         ("valid", "state0"), ("valid", "state1"), ("tlp_eq", "state0"),
         ("state0", "ready"), ("state0", "error"), ("state1", "error"),
         ("state1", "ready"), ("ready", "valid")]
FAULTS = ["ready_sa0", "valid_sa1", "error_sa0", "clk_stop",
          "rst_sa1", "tlp_eq_sa0"]
FAULT_NODE = {"ready_sa0": "ready", "valid_sa1": "valid",
              "error_sa0": "error", "clk_stop": "clk",
              "rst_sa1": "rst", "tlp_eq_sa0": "tlp_eq"}
W = {"E": 0.40, "B": 0.25, "T": 0.20, "C": 0.15, "M": 0.0}  # E := mismatch


def simulate(rng, fault=None, cycles=120):
    tr = {s: [0] * cycles for s in NODES}
    tr["tlp"] = [0] * cycles  # raw stimulus (not a graph node)
    state = 0
    prev_ready = prev_err = 0
    clk_frozen_from = rng.randint(30, 80) if fault == "clk_stop" else None
    for t in range(cycles):
        frozen = clk_frozen_from is not None and t >= clk_frozen_from
        clk = tr["clk"][clk_frozen_from - 1] if frozen else t % 2
        rst = 1 if t < 3 else 0
        valid = 1 if rng.random() < 0.7 else 0
        tlp = rng.choice([0x10, 0x20, 0xAA, 0xAA, rng.randint(0, 255)])
        tlp_eq = 1 if tlp == 0xAA else 0
        if frozen:
            # clock stopped: DUT state/outputs hold; stimulus still recorded
            ready, err, nxt = prev_ready, prev_err, state
        elif rst:
            ready, err, nxt = 0, 0, 0
        elif state == 0:
            ready, err = 1, 0
            nxt = (2 if tlp_eq else 1) if valid else 0
        elif state == 1:
            ready, err, nxt = 0, 0, 0
        else:
            ready, err, nxt = 0, 1, 0
        # fault injection (recorded-signal level, persistent)
        if fault == "ready_sa0":
            ready = 0
        elif fault == "valid_sa1":
            valid = 1
        elif fault == "error_sa0":
            err = 0
        elif fault == "rst_sa1":
            rst = 1; ready, err, nxt = 0, 0, 0
        elif fault == "tlp_eq_sa0":
            tlp_eq = 0
            if state == 0 and valid:
                nxt = 1
        tr["clk"][t], tr["rst"][t] = clk, rst
        tr["valid"][t], tr["ready"][t] = valid, ready
        tr["error"][t], tr["tlp_eq"][t] = err, tlp_eq
        tr["tlp"][t] = tlp
        tr["state0"][t] = state & 1
        tr["state1"][t] = (state >> 1) & 1
        prev_ready, prev_err = ready, err
        state = nxt
    return tr


def node_features(tr, baseline):
    n = len(tr["clk"])
    err = tr["error"]
    stall = [1 if (tr["valid"][t] and not tr["ready"][t]) else 0
             for t in range(n)]
    stall_frac = sum(stall) / n
    feats = {s: {} for s in NODES}
    idx_err = [t for t in range(n) if err[t]]
    idx_ok = [t for t in range(n) if not err[t]]
    # expectation-mismatch defines per node (protocol/DUT model)
    def mismatch(s):
        if s == "clk":
            return sum(1 for t in range(1, n)
                       if tr["clk"][t] == tr["clk"][t - 1]) / n
        if s == "rst":
            return sum(1 for t in range(3, n) if tr["rst"][t]) / n
        if s == "ready":
            # expected ready=1 iff FSM state==0 (state bits both 0), rst=0
            return sum(1 for t in range(n)
                       if tr["state0"][t] == 0 and tr["state1"][t] == 0
                       and not tr["rst"][t] and not tr["ready"][t]) / n
        if s == "error":
            return sum(1 for t in range(n)
                       if bool(tr["state1"][t]) != bool(tr["error"][t])) / n
        if s == "tlp_eq":
            return sum(1 for t in range(n)
                       if bool(tr["tlp_eq"][t]) != (tr["tlp"][t] == 0xAA)) / n
        return 0.0  # valid (external stimulus), state bits: no simple model

    for s in NODES:
        trans = sum(1 for t in range(1, n) if tr[s][t] != tr[s][t - 1]) / n
        e = mismatch(s)  # E := expectation mismatch (see mismatch())
        b_involve = {"valid": 1.0, "ready": 1.0, "state0": 0.5,
                     "state1": 0.5}.get(s, 0.0)
        mu, sd = baseline[s]
        t_anom = abs(trans - mu) / (sd + 1e-9)
        feats[s] = {"E": float(e), "B": float(b_involve * stall_frac),
                    "T": float(t_anom), "M": float(mismatch(s)),
                    "trans": float(trans)}
    return feats


def build_graph():
    g = nx.Graph()
    g.add_nodes_from(NODES)
    g.add_edges_from(EDGES)
    return g


def rank_scores(tr, baseline, graph):
    feats = node_features(tr, baseline)
    cent = nx.degree_centrality(graph)
    # one mean-aggregation propagation round on T (fixed, untrained)
    tprop = {}
    for s in NODES:
        neigh = list(graph.neighbors(s))
        tprop[s] = 0.5 * feats[s]["T"] + 0.5 * (
            np.mean([feats[u]["T"] for u in neigh]) if neigh else 0.0)
    raw = {s: {"E": feats[s]["E"], "B": feats[s]["B"],
               "T": float(tprop[s]), "C": cent[s], "M": feats[s]["M"]}
           for s in NODES}
    norm = {}
    for k in ("E", "B", "T", "C", "M"):
        vals = [raw[s][k] for s in NODES]
        lo, hi = min(vals), max(vals)
        norm[k] = {s: ((raw[s][k] - lo) / (hi - lo) if hi > lo else 0.0)
                   for s in NODES}
    score = {s: W["E"] * norm["E"][s] + W["B"] * norm["B"][s] +
             W["T"] * norm["T"][s] + W["C"] * norm["C"][s] +
             W["M"] * norm["M"][s] for s in NODES}
    ranking = sorted(NODES, key=lambda s: -score[s])
    toggle_rank = sorted(NODES, key=lambda s: -feats[s]["trans"])
    cent_rank = sorted(NODES, key=lambda s: -cent[s])
    return ranking, toggle_rank, cent_rank


def evaluate():
    rng = random.Random(SEED)
    graph = build_graph()
    # normal baseline transition rates
    normals = [simulate(rng) for _ in range(60)]
    baseline = {}
    for s in NODES:
        rates = []
        for tr in normals:
            rates.append(sum(1 for t in range(1, len(tr[s]))
                             if tr[s][t] != tr[s][t - 1]) / len(tr[s]))
        baseline[s] = (float(np.mean(rates)), float(np.std(rates)))
    methods = ["proposed_score", "toggle_count", "centrality_only", "random"]
    stats = {m: {"top1": 0, "top3": 0, "n": 0} for m in methods}
    per_fault = {}
    rng_rank = random.Random(123)
    for fault in FAULTS:
        f_stats = {"top1": 0, "n": 0}
        for _ in range(30):
            tr = simulate(rng, fault=fault)
            ranking, toggle_rank, cent_rank = rank_scores(tr, baseline, graph)
            truth = FAULT_NODE[fault]
            rand_rank = NODES[:]
            rng_rank.shuffle(rand_rank)
            for name, rk in (("proposed_score", ranking),
                             ("toggle_count", toggle_rank),
                             ("centrality_only", cent_rank),
                             ("random", rand_rank)):
                stats[name]["n"] += 1
                if rk.index(truth) == 0:
                    stats[name]["top1"] += 1
                if rk.index(truth) < 3:
                    stats[name]["top3"] += 1
            f_stats["n"] += 1
            if ranking.index(truth) == 0:
                f_stats["top1"] += 1
        per_fault[fault] = f_stats
    for m in methods:
        stats[m]["top1_rate"] = stats[m]["top1"] / stats[m]["n"]
        stats[m]["top3_rate"] = stats[m]["top3"] / stats[m]["n"]
    # figure
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    x = np.arange(len(methods))
    ax.bar(x - 0.2, [stats[m]["top1_rate"] * 100 for m in methods],
           width=0.4, label="Top-1")
    ax.bar(x + 0.2, [stats[m]["top3_rate"] * 100 for m in methods],
           width=0.4, label="Top-3")
    ax.set_xticks(x)
    ax.set_xticklabels(methods, rotation=18, ha="right", fontsize=9)
    ax.set_ylabel("localization rate (%)")
    ax.set_ylim(0, 105)
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend()
    ax.set_title("Root-cause signal localization by ranking method")
    fig.tight_layout()
    fig.savefig(FIGS / "ranking_curves.pdf")
    fig.savefig(FIGS / "ranking_curves.png", dpi=300)
    plt.close(fig)
    return {"methods": stats, "per_fault_top1": per_fault,
            "graph_nodes": len(graph.nodes), "graph_edges": len(graph.edges),
            "weights": W, "n_fault_cases": stats["random"]["n"]}


def main():
    out = evaluate()
    (RES / "summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({m: (round(v["top1_rate"], 3), round(v["top3_rate"], 3))
                      for m, v in out["methods"].items()}, indent=2))
    print("per-fault top1:", {k: f"{v['top1']}/{v['n']}"
                               for k, v in out["per_fault_top1"].items()})


if __name__ == "__main__":
    main()
