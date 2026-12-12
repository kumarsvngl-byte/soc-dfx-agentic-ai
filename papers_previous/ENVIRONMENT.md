# Environment — previous papers (Paper 1/2/3 rewrites)

All experiments for the three revised conference papers live in this
folder and are fully reproducible from the public GitHub repository:

- Paper 1 (DFX diagnosis): https://github.com/kumarsvngl-byte/soc-dfx-agentic-ai/tree/main/papers_previous/paper1_dfx_diagnosis
- Paper 2 (cognition platform): https://github.com/kumarsvngl-byte/soc-dfx-agentic-ai/tree/main/papers_previous/paper2_cognition
- Paper 3 (GNN/graph scoring): https://github.com/kumarsvngl-byte/soc-dfx-agentic-ai/tree/main/papers_previous/paper3_gnn_scoring

## Setup (Linux)

```bash
sudo apt-get install -y iverilog        # Icarus Verilog 11 (external)
git clone https://github.com/kumarsvngl-byte/soc-dfx-agentic-ai.git
cd soc-dfx-agentic-ai
/usr/bin/python3 -m venv .venv
source .venv/bin/activate
pip install -r papers_previous/requirements.txt
pip install -r requirements.txt          # main repo deps (cocotb etc.)
```

Tested versions: Python 3.10.12, scikit-learn 1.7.2, numpy 2.2.6,
pandas 2.3.3, matplotlib 3.10.9, cocotb 2.0.1, vcdvcd 2.6.0,
networkx 3.4.2, pyverilog 1.3.0, tokenizers 0.22.2.

## Run experiments (per paper, deterministic seeds)

```bash
python3 papers_previous/paper1_dfx_diagnosis/experiments.py   # -> results/summary.json, figs/
python3 papers_previous/paper3_gnn_scoring/experiments.py     # -> results/summary.json, figs/
python3 papers_previous/paper2_cognition/experiments.py       # -> results/summary.json, figs/
```

## Build papers (tectonic or pdflatex)

```bash
cd papers_previous/paper1_dfx_diagnosis && tectonic main.tex   # or: pdflatex main.tex
cd ../paper3_gnn_scoring            && tectonic main.tex
cd ../paper2_cognition              && tectonic main.tex
# main repo (TCAD + IEEE Access):
cd ../.. && make paper paper-access
```

## Paper-code mapping

| Paper | Entry point | Key outputs |
|---|---|---|
| Paper 1 DFX diagnosis | `paper1_dfx_diagnosis/experiments.py` | `results/summary.json`, `figs/confusion_*.pdf`, `figs/learning_curve.pdf` |
| Paper 3 GNN scoring | `paper3_gnn_scoring/experiments.py` | `results/summary.json`, `figs/ranking_curves.pdf` |
| Paper 2 cognition | `paper2_cognition/experiments.py` | `results/summary.json`, `figs/anomaly_scores.pdf` |

Generated datasets are synthetic and seeded (see each paper's
Limitations); no unpublished or third-party data is redistributed.
Code: MIT. Manuscripts: CC BY 4.0 (see root `NOTICE`).
