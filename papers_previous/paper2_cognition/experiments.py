"""Paper 2 experiments: semantic RTL parse, graph, anomaly AI, tokenizer.

E1 Semantic RTL parse of this repo's rtl/*.v with PyVerilog
   (regex fallback per file): modules, signals, always blocks,
   sequential/combinational split.
E2 Module dependency graph (instantiations in soc_top/dfx_wrapped_soc)
   via NetworkX: nodes/edges/degrees.
E3 Temporal features + IsolationForest: train on normal traces only,
   test normals vs injected anomalies; AUC + detection@threshold.
E4 RTL BPE tokenizer (tokenizers): train on Verilog corpus, report
   vocab size, compression vs raw bytes, decode round-trip exactness.
All seeded/synthetic except E1/E2/E4 corpus (this repo's RTL).
No transformer/GNN training is claimed (tokenizer only).
"""
import json
import random
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
RES = ROOT / "results"; FIGS = ROOT / "figs"
RES.mkdir(parents=True, exist_ok=True); FIGS.mkdir(parents=True, exist_ok=True)
SEED = 42
RTL_FILES = sorted((REPO / "rtl").glob("*.v"))


def parse_file_py(path):
    """PyVerilog parse -> (modules, signals, always_blocks)."""
    from pyverilog.vparser.parser import VerilogParser
    parser = VerilogParser()
    ast, _ = parser.parse([str(path)])
    modules, signals, always = [], 0, 0
    seq = comb = 0
    for node in ast.children():
        # ModuleDef objects live one level down depending on version
        candidates = [node] + list(node.children()) \
            if hasattr(node, "children") else [node]
        for m in candidates:
            if m.__class__.__name__ in ("ModuleDef", "Module"):
                modules.append(getattr(m, "name", "?"))
                for ch in m.children():
                    cn = ch.__class__.__name__
                    if cn in ("Decl", "Port"):
                        signals += 1
                    if "Always" in cn:
                        always += 1
    text = path.read_text()
    seq = len(re.findall(r"always\s*@\s*\(\s*posedge", text))
    comb = max(0, len(re.findall(r"always\s*@\s*\(", text)) - seq)
    return modules, signals, seq, comb


def parse_file_regex(path):
    text = path.read_text()
    modules = re.findall(r"module\s+(\w+)", text)
    signals = len(re.findall(r"\b(?:input|output|inout|wire|reg)\b", text))
    seq = len(re.findall(r"always\s*@\s*\(\s*posedge", text))
    comb = max(0, len(re.findall(r"always\s*@\s*\(", text)) - seq)
    return modules, signals, seq, comb


def e1_semantic_parse():
    rows = {}
    for p in RTL_FILES:
        try:
            mods, sigs, seq, comb = parse_file_py(p)
            method = "pyverilog"
            if not mods:
                raise ValueError("no modules parsed")
        except Exception as exc:
            mods, sigs, seq, comb = parse_file_regex(p)
            method = f"regex-fallback ({type(exc).__name__})"
        rows[p.name] = {"modules": mods, "signal_decls": sigs,
                        "always_sequential": seq, "always_combinational": comb,
                        "method": method}
    totals = {"files": len(rows),
              "modules": sum(len(r["modules"]) for r in rows.values()),
              "signal_decls": sum(r["signal_decls"] for r in rows.values()),
              "always_sequential": sum(r["always_sequential"] for r in rows.values()),
              "always_combinational": sum(r["always_combinational"] for r in rows.values())}
    print("E1:", totals)
    return {"per_file": {k: {**v, "modules": v["modules"]} for k, v in rows.items()},
            "totals": totals}


def e2_dependency_graph():
    import networkx as nx
    g = nx.DiGraph()
    for p in RTL_FILES:
        text = p.read_text()
        parent_m = re.search(r"module\s+(\w+)", text)
        parent = parent_m.group(1) if parent_m else p.stem
        g.add_node(parent)
        # crude instantiation detection: known module names instantiated
        known = {q.stem for q in RTL_FILES}
        for m in known:
            if m != parent and re.search(rf"\b{m}\b\s+#?\(?\s*\w+\s*\(", text):
                g.add_edge(parent, m)
    deg = dict(g.degree())
    return {"nodes": g.number_of_nodes(), "edges": g.number_of_edges(),
            "top_degree": sorted(deg.items(), key=lambda kv: -kv[1])[:5],
            "edges_list": sorted([list(e) for e in g.edges()])}


def gen_trace(rng, anomaly=None, cycles=200):
    """signals clk rst valid ready err per cycle (compact model)."""
    tr = {s: [0] * cycles for s in ("clk", "rst", "valid", "ready", "err")}
    freeze = rng.randint(60, 120) if anomaly == "clock" else None
    stall_from = rng.randint(50, 100) if anomaly == "deadlock" else None
    rst_from = rng.randint(60, 120) if anomaly == "reset" else None
    rst_len = rng.randint(30, 70) if anomaly == "reset" else 0
    prev_ready = prev_err = 0
    for t in range(cycles):
        frozen = freeze is not None and t >= freeze
        clk = tr["clk"][freeze - 1] if frozen else t % 2
        rst = 1 if (t < 3 or (rst_from is not None and rst_from <= t < rst_from + rst_len)) else 0
        valid = 0 if (rst or frozen and rng.random() < 0.0) else (1 if rng.random() < 0.65 else 0)
        if rst:
            ready, err = 0, 0
        elif frozen:
            ready, err = prev_ready, prev_err
        elif anomaly == "deadlock" and t >= stall_from:
            valid, ready, err = 1, 0, (1 if t == cycles - 1 else 0)
        elif anomaly == "handshake":
            ready = 1 if (valid and rng.random() < 0.8) else 0
            if t % 37 == 20:  # dropped valid before ready, spurious ready
                valid, ready = 0, 1
            err = 0
        else:
            ready = 1 if (valid and rng.random() < 0.8) else 0
            err = 0
        if anomaly == "handshake" and t % 37 == 20:
            valid = 0
            ready = 1
        tr["clk"][t], tr["rst"][t] = clk, rst
        tr["valid"][t], tr["ready"][t] = valid, ready
        tr["err"][t] = err
        prev_ready, prev_err = ready, err
    return tr


def trace_features(tr):
    n = len(tr["clk"])
    trans = {s: sum(1 for t in range(1, n) if tr[s][t] != tr[s][t - 1]) / n
             for s in tr}
    stall = [1 if (tr["valid"][t] and not tr["ready"][t]) else 0
             for t in range(n)]
    max_run = cur = 0
    for v in stall:
        cur = cur + 1 if v else 0
        max_run = max(max_run, cur)
    hs_wo_valid = sum(1 for t in range(1, n)
                      if tr["ready"][t] and not tr["valid"][t]
                      and not tr["ready"][t - 1])
    return [trans["clk"], trans["rst"], trans["valid"], trans["ready"],
            trans["err"], sum(tr["rst"]) / n, sum(stall) / n, max_run / n,
            hs_wo_valid / n, sum(tr["err"]) / n]


def e3_anomaly():
    from sklearn.ensemble import IsolationForest
    from sklearn.metrics import roc_auc_score
    rng = random.Random(SEED)
    X_normal_train = [trace_features(gen_trace(rng)) for _ in range(200)]
    X_normal_test = [trace_features(gen_trace(rng)) for _ in range(100)]
    kinds = ["deadlock", "clock", "reset", "handshake"]
    X_anom, y_anom = [], []
    for k in kinds:
        for _ in range(50):
            X_anom.append(trace_features(gen_trace(rng, anomaly=k)))
            y_anom.append(k)
    clf = IsolationForest(n_estimators=200, contamination=0.05,
                          random_state=SEED)
    clf.fit(X_normal_train)
    train_scores = -clf.score_samples(X_normal_train)
    thr = float(np.percentile(train_scores, 95))
    s_norm = -clf.score_samples(X_normal_test)
    s_anom = -clf.score_samples(X_anom)
    y_true = [0] * len(s_norm) + [1] * len(s_anom)
    y_score = list(s_norm) + list(s_anom)
    auc = float(roc_auc_score(y_true, y_score))
    det = float(np.mean([s > thr for s in s_anom]))
    fpr = float(np.mean([s > thr for s in s_norm]))
    per_kind = {}
    for i, k in enumerate(kinds):
        scores = s_anom[i * 50:(i + 1) * 50]
        per_kind[k] = float(np.mean([s > thr for s in scores]))
    fig, ax = plt.subplots(figsize=(6.2, 3.8))
    ax.hist(s_norm, bins=25, alpha=0.6, label="normal (test)")
    ax.hist(s_anom, bins=25, alpha=0.6, label="anomalous")
    ax.axvline(thr, color="red", linestyle="--",
               label="95th-pct normal threshold")
    ax.set_xlabel("IsolationForest anomaly score (negated)")
    ax.set_ylabel("traces")
    ax.set_title("Waveform anomaly scores: normal vs injected anomalies")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGS / "anomaly_scores.pdf")
    fig.savefig(FIGS / "anomaly_scores.png", dpi=300)
    plt.close(fig)
    print(f"E3 AUC={auc:.3f} det={det:.3f} fpr={fpr:.3f} per_kind={per_kind}")
    return {"auc": auc, "detection_rate_at_95pct": det,
            "false_positive_rate": fpr, "per_kind_detection": per_kind,
            "n_normal_train": len(X_normal_train),
            "n_normal_test": len(X_normal_test), "n_anomalous": len(X_anom)}


def e4_tokenizer():
    from tokenizers import Tokenizer
    from tokenizers.models import BPE
    from tokenizers.pre_tokenizers import Whitespace
    from tokenizers.trainers import BpeTrainer
    corpus_files = RTL_FILES
    corpus_text = "\n".join(p.read_text() for p in corpus_files)
    tok = Tokenizer(BPE(unk_token="[UNK]"))
    tok.pre_tokenizer = Whitespace()
    trainer = BpeTrainer(vocab_size=1000, min_frequency=2,
                         special_tokens=["[UNK]"])
    tok.train([str(p) for p in corpus_files], trainer)
    enc = tok.encode(corpus_text)
    dec = tok.decode(enc.ids)
    # whitespace pretokenizer decode may normalize spacing; measure token-level
    roundtrip_ok = tok.encode(dec).ids == enc.ids
    return {"corpus_files": len(corpus_files),
            "corpus_bytes": len(corpus_text.encode()),
            "vocab_size": tok.get_vocab_size(),
            "corpus_tokens": len(enc.ids),
            "compression_tokens_per_byte": len(enc.ids) / max(len(corpus_text.encode()), 1),
            "roundtrip_token_stable": bool(roundtrip_ok)}


def main():
    e1 = e1_semantic_parse()
    e2 = e2_dependency_graph()
    e3 = e3_anomaly()
    e4 = e4_tokenizer()
    out = {"E1": e1, "E2": e2, "E3": e3, "E4": e4, "seed": SEED}
    (RES / "summary.json").write_text(json.dumps(out, indent=2))
    print(json.dumps({"E1_totals": e1["totals"], "E2_nodes_edges": [e2["nodes"], e2["edges"]],
                      "E3_auc": e3["auc"], "E4": e4}, indent=2))


if __name__ == "__main__":
    main()
