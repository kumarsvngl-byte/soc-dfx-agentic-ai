#!/usr/bin/env bash
# restore_opencode.sh — source me to reopen this project in OpenCode
# with ALL saved data restored (blackboard savepoint + history recap).
#
# Usage (from anywhere):
#   source /path/to/soc-dfx-agentic-ai/restore_opencode.sh
#   source ./restore_opencode.sh --continue     # also resume last OpenCode session (-c)
#   source ./restore_opencode.sh --no-launch    # only restore env + print recap, don't open OpenCode
#
# Sourcing (not executing) matters: cd/env/venv changes persist in your
# shell after OpenCode exits. If you run it as ./restore_opencode.sh the
# recap still prints, but cd/env cannot persist (subshell) — it warns you.
#
# What it restores/enables:
#   1. cd to repo root, venv (.venv/ or venv/) if present, PYTHONPATH, SEED
#   2. Blackboard savepoint recap: python3 -m ai_agent.orchestrator --history
#      (iterations, fault coverage, patterns, gaps, triage — limited scope)
#   3. State-file inventory (blackboard, history/, report, patterns, coverage)
#   4. Launches: opencode <repo-root>   (AGENTS.md there auto-loads as context)
#      with --continue: opencode --continue <repo-root>  (last session)
# See OPENCODE_README.md for the manual equivalent and troubleshooting.

_soc_dfx_no_launch=0
_soc_dfx_continue=0
for _soc_dfx_arg in "$@"; do
  case "$_soc_dfx_arg" in
    --no-launch) _soc_dfx_no_launch=1 ;;
    --continue|-c) _soc_dfx_continue=1 ;;
    *) echo "restore_opencode: ignoring unknown arg '$_soc_dfx_arg' (use --no-launch / --continue)" ;;
  esac
done

# --- locate repo root (works when sourced from any cwd) --------------------
_soc_dfx_src="${BASH_SOURCE[0]:-$0}"
SOC_DFX_ROOT="$(cd -- "$(dirname -- "$_soc_dfx_src")" >/dev/null 2>&1 && pwd)"
export SOC_DFX_ROOT
cd "$SOC_DFX_ROOT" || { echo "restore_opencode: cannot cd to $SOC_DFX_ROOT"; return 1 2>/dev/null || exit 1; }

# Detect executed-instead-of-sourced (cd/env cannot persist then).
_soc_dfx_sourced=0
[ "${BASH_SOURCE[0]:-}" != "$0" ] && _soc_dfx_sourced=1
if [ "$_soc_dfx_sourced" != "1" ]; then
  echo "WARNING: executed, not sourced — cd/env will NOT persist after exit."
  echo "         Re-run as:  source $SOC_DFX_ROOT/restore_opencode.sh"
fi

# --- environment ------------------------------------------------------------
if [ -f "$SOC_DFX_ROOT/.venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$SOC_DFX_ROOT/.venv/bin/activate"
elif [ -f "$SOC_DFX_ROOT/venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$SOC_DFX_ROOT/venv/bin/activate"
fi
export PYTHONPATH="$SOC_DFX_ROOT:$SOC_DFX_ROOT/tb:$SOC_DFX_ROOT/tb/tests${PYTHONPATH:+:$PYTHONPATH}"
export SEED="${SEED:-42}"
_SOC_PY="/usr/bin/python3"
[ -x "$_SOC_PY" ] || _SOC_PY="$(command -v python3 || echo python3)"

echo "=================================================================="
echo " SoC DFX Agentic AI — restore savepoint"
echo " root : $SOC_DFX_ROOT"
echo " python: $_SOC_PY   SEED=$SEED"
echo "=================================================================="

# --- restore blackboard history (limited-scope recap) -----------------------
if [ -f "$SOC_DFX_ROOT/results/blackboard.json" ]; then
  echo "--- Restored blackboard history (--history) ---"
  "$_SOC_PY" -m ai_agent.orchestrator --history || \
    echo "(recap failed — savepoint may be corrupt; see OPENCODE_README.md)"
else
  echo "--- No savepoint yet (results/blackboard.json missing) ---"
  echo "Create one first:  make agent-skip-sim   (fast, offline)"
  echo "              or:  make agent           (full cocotb agentic loop)"
fi

echo "--- Saved state files ---"
for _f in results/blackboard.json results/dfx_report.md patterns.json coverage.json results.xml; do
  [ -f "$SOC_DFX_ROOT/$_f" ] && echo "  $_f"
done
if [ -d "$SOC_DFX_ROOT/results/history" ]; then
  ls "$SOC_DFX_ROOT/results/history" 2>/dev/null | sed 's/^/  results\/history\//'
fi

# git state (informational only)
if command -v git >/dev/null 2>&1 && git -C "$SOC_DFX_ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  echo "--- Git ---"
  git -C "$SOC_DFX_ROOT" status --short | head -20
fi

# --- launch OpenCode ----------------------------------------------------------
if [ "$_soc_dfx_no_launch" = "1" ]; then
  echo ""
  echo "Ready (no-launch). Open OpenCode with all data enabled by:"
  if [ "$_soc_dfx_continue" = "1" ]; then
    echo "  opencode --continue \"$SOC_DFX_ROOT\""
  else
    echo "  opencode \"$SOC_DFX_ROOT\""
  fi
  echo "Suggested first prompt inside OpenCode:"
  echo "  'Restore context: run python3 -m ai_agent.orchestrator --history, read AGENTS.md + results/dfx_report.md, then continue --resume work. Do not rerun full sim unless I ask.'"
  return 0 2>/dev/null || exit 0
fi

if command -v opencode >/dev/null 2>&1; then
  echo ""
  echo "Opening OpenCode in $SOC_DFX_ROOT (AGENTS.md auto-loads as context) ..."
  echo "Suggested first prompt: 'Restore context: run --history recap (see AGENTS.md), then continue.'"
  if [ "$_soc_dfx_continue" = "1" ]; then
    opencode --continue "$SOC_DFX_ROOT"
  else
    opencode "$SOC_DFX_ROOT"
  fi
else
  echo ""
  echo "opencode not found on PATH. Install it (see https://opencode.ai/docs/cli/)"
  echo "or add ~/.opencode/bin to PATH, then run:"
  echo "  opencode \"$SOC_DFX_ROOT\"        # fresh session, AGENTS.md auto-loaded"
  echo "  opencode --continue \"$SOC_DFX_ROOT\"   # resume last session"
  echo "  opencode session list          # list sessions in this project"
  return 1 2>/dev/null || exit 1
fi

# cleanup temp vars (SOC_DFX_ROOT, PYTHONPATH, SEED intentionally persist)
unset _soc_dfx_no_launch _soc_dfx_continue _soc_dfx_src _soc_dfx_arg _f _SOC_PY _soc_dfx_sourced
