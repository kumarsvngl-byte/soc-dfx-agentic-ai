"""Preliminary IEEE paper validation (desk-rejection screen).

Checks the manuscript for the mechanical faults that cause
administrative rejection before review: unresolved refs/citations,
missing figure files, undisclosed AI use (IEEE PSPB S8.2.1.B.10),
and unresolved author/funding placeholders.  This is NOT a
substitute for peer review or plagiarism screening; it makes the
pre-submission state explicit and reproducible.

Run:  /usr/bin/python3 experiments/check_paper.py
Exit: 0 = no failures (warnings allowed), 1 = failures present.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAPER = ROOT / "paper"
TEX = PAPER / "main.tex"
FAIL, WARN = [], []


def check(name, ok, detail="", fail=True):
    tag = "PASS" if ok else ("FAIL" if fail else "WARN")
    print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        (FAIL if fail else WARN).append(name)


def main():
    tex = TEX.read_text()
    labels = set(re.findall(r"\\label\{([^}]+)\}", tex))
    refs = set(re.findall(r"\\(?:ref|eqref)\{([^}]+)\}", tex))
    cites = set()
    for group in re.findall(r"\\cite\{([^}]+)\}", tex):
        cites.update(k.strip() for k in group.split(","))
    bibs = set(re.findall(r"\\bibitem\{([^}]+)\}", tex))

    missing_refs = sorted(refs - labels)
    check("all \\ref targets defined", not missing_refs,
          ", ".join(missing_refs))
    unused_labels = sorted(labels - refs)
    check("no orphan labels", not unused_labels,
          ", ".join(unused_labels), fail=False)
    missing_cites = sorted(cites - bibs)
    check("all \\cite keys in bibliography", not missing_cites,
          ", ".join(missing_cites))
    uncited = sorted(bibs - cites)
    check("no uncited bibliography entries", not uncited,
          ", ".join(uncited), fail=False)

    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex)
    missing_figs = [f for f in figs if not (PAPER / f).exists()]
    check("all figure files exist", not missing_figs,
          ", ".join(missing_figs))

    # TCAD regular-paper rules (CEDA): abstract 100-250 words,
    # 4-8 keywords, <=14 pages including future bios.
    abs_m = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S)
    abs_words = len(re.findall(r"[A-Za-z0-9'./-]+", abs_m.group(1))) if abs_m else 0
    check("TCAD abstract 100-250 words", 100 <= abs_words <= 250,
          f"{abs_words} words")
    kw_m = re.search(r"\\begin\{IEEEkeywords\}(.*?)\\end\{IEEEkeywords\}", tex, re.S)
    kw = [k for k in kw_m.group(1).split(",") if k.strip()] if kw_m else []
    check("TCAD keywords 4-8", 4 <= len(kw) <= 8, f"{len(kw)} keywords")

    ack = tex[tex.find("Acknowledgment"):] if "Acknowledgment" in tex else ""
    check("IEEE AI-use disclosure present (PSPB S8.2.1.B.10)",
          "AI-use disclosure" in ack and "PSPB" in ack
          and "Muse" in ack,
          "acknowledgment must name AI system + sections + level of use")
    todos = re.findall(r"TODO[^\n]{0,70}", tex)
    check("no TODO placeholders remain", not todos,
          f"{len(todos)} TODO(s): " + " | ".join(t.strip() for t in todos[:4]),
          fail=False)
    check("real author names present (not placeholder)",
          "Author~Name" not in tex, "replace Author Name(s) before submission",
          fail=False)

    summary = ROOT / "experiments" / "results" / "summary.json"
    ok_summary = summary.exists() and "E5" in summary.read_text()
    check("experiments summary.json present with E5", ok_summary,
          "run: make experiments")

    pdf = PAPER / "main.pdf"
    check("compiled PDF present", pdf.exists(), "run: make paper")
    if pdf.exists():
        try:
            info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True,
                                  text=True, timeout=30).stdout
            pages = re.search(r"Pages:\s*(\d+)", info)
            txt = subprocess.run(["pdftotext", str(pdf), "-"],
                                 capture_output=True, text=True,
                                 timeout=60).stdout
            check("no unresolved '??' in PDF text", "??" not in txt)
            if pages:
                print(f"[INFO] PDF pages: {pages.group(1)}, "
                      f"words~{len(txt.split())}")
                check("TCAD page limit <=14 (incl. future bios)",
                      int(pages.group(1)) <= 14, f"{pages.group(1)} pages")
        except Exception as exc:  # pdfinfo/pdftotext optional
            print(f"[WARN] pdf checks skipped: {exc}")
            WARN.append("pdf checks skipped")

    print(f"\n=== paper check: {len(FAIL)} FAIL, {len(WARN)} WARN ===")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
