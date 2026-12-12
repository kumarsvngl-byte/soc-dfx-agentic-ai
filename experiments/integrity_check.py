"""Preliminary integrity self-screen for paper/main.pdf.

NOT Turnitin/iThenticate and NOT a commercial AI-detector verdict.
What it does, reproducibly:
  * Text-similarity: word 5-gram / 8-gram shingle overlap of the paper
    (pre-references) against (a) this repo's own docs (self-overlap) and
    (b) open-access PDFs of cited comparators dropped in
    $INTEGRITY_SRC_DIR (default /tmp/opencode/integrity_src).
  * Authorship heuristics (weak signals only): sentence-length stats,
    lexical diversity, repeated-phrase counts -- paper vs comparators.
  * Prints numbers consumed by docs/integrity_check_report.md.

Run:  python3 experiments/integrity_check.py [--src-dir DIR]
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "experiments" / "results" / "integrity_summary.json"


def pdf_text(path):
    r = subprocess.run(["pdftotext", str(path), "-"], capture_output=True,
                       text=True, timeout=120)
    return r.stdout if r.returncode == 0 else ""


def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def shingles(toks, n):
    return {" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def overlap(paper_sh, src_sh):
    hit = paper_sh & src_sh
    return hit, (len(hit) / len(paper_sh) * 100 if paper_sh else 0.0)


def heuristic_stats(text):
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 3]
    lens = [len(s.split()) for s in sentences]
    toks = tokens(text)
    mean = sum(lens) / len(lens) if lens else 0
    var = sum((x - mean) ** 2 for x in lens) / len(lens) if lens else 0
    tri = Counter(tuple(toks[i:i + 3]) for i in range(len(toks) - 2))
    repeated = sum(1 for _, c in tri.items() if c >= 5)
    return {"sentences": len(sentences), "mean_sent_len": round(mean, 1),
            "std_sent_len": round(var ** 0.5, 1),
            "lexical_diversity": round(len(set(toks)) / max(len(toks), 1), 3),
            "repeated_trigrams_ge5": repeated}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default="/tmp/opencode/integrity_src")
    args = ap.parse_args()

    paper_full = pdf_text(ROOT / "paper" / "main.pdf")
    # exclude references section (reference lists legitimately share phrases)
    paper = paper_full.split("REFERENCES")[0]
    ptoks = tokens(paper)
    print(f"paper tokens (pre-references): {len(ptoks)}")

    sources = {}
    for md in [ROOT / "README.md", ROOT / "OPENCODE_README.md",
               ROOT / "AGENTS.md", *sorted((ROOT / "docs").glob("*.md"))]:
        if md.exists() and "integrity" not in md.name:
            sources[f"self:{md.name}"] = md.read_text(errors="ignore")
    src_dir = Path(args.src_dir)
    if src_dir.exists():
        for pdf in sorted(src_dir.glob("*.pdf")):
            txt = pdf_text(pdf)
            if txt:
                sources[pdf.stem] = txt
    if not sources:
        print("no sources found; download comparator PDFs first")
        return 1

    results = {}
    for name, text in sorted(sources.items()):
        stoks = tokens(text)
        row = {"source_tokens": len(stoks)}
        for n in (5, 8):
            hit, pct = overlap(shingles(ptoks, n), shingles(stoks, n))
            row[f"overlap_{n}gram_pct"] = round(pct, 3)
            if n == 8:
                row["example_matches"] = sorted(hit)[:5]
        results[name] = row
        print(f"{name}: 5g={row['overlap_5gram_pct']}% 8g={row['overlap_8gram_pct']}%")

    stats = {"paper": heuristic_stats(paper)}
    for name, text in sorted(sources.items()):
        if not name.startswith("self:"):
            stats[name] = heuristic_stats(text[:40000])
    print("\nheuristic stats (weak signals, not a verdict):")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    summary = {"paper_tokens_pre_refs": len(ptoks), "sources": results,
               "heuristic_stats": stats}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2))
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
