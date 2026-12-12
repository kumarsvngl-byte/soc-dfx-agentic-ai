# IEEE Access version

`main_access.tex` is the same manuscript as `../main.tex` (TCAD format)
converted to the official IEEE Access template (`ieeeaccess.cls`):
history/DOI front matter, INDEX TERMS via `keywords` environment,
author biographies for all authors below the references, `\EOD` ending.

## Build

1. Download the official template (fonts/class/logos are IEEE-distributed
   and intentionally **not** committed to this GitHub repo):
   https://ieeeaccess.ieee.org/wp-content/uploads/2026/05/ACCESS_latex_template_20260513-1-1.zip
2. Copy from the extracted template into this directory (already done
   locally): `ieeeaccess.cls`, `IEEEtran.cls/.bst`, `spotcolor.sty`,
   `logo.png`, `notaglinelogo.png`, `bullet.png`, `t1-*` font files.
3. Compile:
   - Production (IEEE): pdfLaTeX on the unpatched template files.
   - Draft (this repo): `make paper-access` uses tectonic (XeTeX), which
     needs the two local XeTeX patches (spot-color stubs in
     `spotcolor.sty` and the CMYK fallback in `ieeeaccess.cls`,
     both marked `LOCAL PATCH`). Revert them for pdfLaTeX submission.
4. Before submission: replace the DOI/history placeholders, add
   Sandeep Kumar Vangala's e-mail to `\corresp`, and confirm bios.

Regenerate `main_access.tex` from `../main.tex` by keeping the Access
front matter above and copying the body (Introduction → references)
with figure paths rewritten to `../figs/`.
