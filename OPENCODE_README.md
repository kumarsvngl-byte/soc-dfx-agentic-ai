# Open OpenCode with save/restore — steps

Goal: reopen this project in [OpenCode](https://opencode.ai/docs/cli/)
with **all saved data enabled** — blackboard savepoint history
recapped, environment set, project context (`AGENTS.md`) auto-loaded,
and optionally the last OpenCode session resumed. No need to recap
the whole project from memory.

## One command (recommended)

From any directory, in **bash**:

```bash
source /path/to/soc-dfx-agentic-ai/restore_opencode.sh
# same, resuming your last OpenCode session in this project:
source ./restore_opencode.sh --continue
# restore env + print history recap only, do not launch OpenCode:
source ./restore_opencode.sh --no-launch
```

`source` (not `./restore_opencode.sh`) is required so `cd`, venv,
`PYTHONPATH`, and `SEED` persist in your shell after OpenCode exits.
The script:

1. `cd`s to the repo root and activates `.venv/`/`venv/` if present.
2. Exports `PYTHONPATH=<root>:<root>/tb:<root>/tb/tests`, `SEED=42`.
3. Restores and prints the blackboard recap
   (`python3 -m ai_agent.orchestrator --history`): iterations,
   fault coverage, pattern count, undetected faults, DFx coverage
   gaps, diagnosis, top triage issue, archived-run count.
4. Lists saved state files (see table below).
5. Launches `opencode <repo-root>` (or `opencode --continue <root>`
   with `--continue`). Plain `opencode <dir>` starts/continues in that
   directory; `--continue`/`-c` resumes the last session;
   `-s/--session <id>` resumes a specific session.

Inside OpenCode, paste this first prompt if you want the agent to
re-derive the limited-scope recap explicitly:

> Restore context: run `python3 -m ai_agent.orchestrator --history`,
> read `AGENTS.md` + `results/dfx_report.md`, then continue with
> `--resume` work. Do not rerun the full sim unless I ask.

(`AGENTS.md` at the repo root auto-loads on open, so the agent
already knows the save/restore protocol; the recap above is the
live numbers.)

## Manual equivalent (no script)

```bash
cd /path/to/soc-dfx-agentic-ai
source .venv/bin/activate                 # optional, if you made a venv
export PYTHONPATH="$PWD:$PWD/tb:$PWD/tb/tests"
export SEED=42

python3 -m ai_agent.orchestrator --history    # recap saved run (limited scope)
opencode .                                    # fresh session in this dir
# or: opencode --continue .                 # resume last session here
# or: opencode session list                 # see sessions (newest first)
# or: opencode --session <session-id> .     # resume a specific session
```

If `opencode` is not found: install per
<https://opencode.ai/docs/cli/> or add `~/.opencode/bin` to `PATH`
(`export PATH="$HOME/.opencode/bin:$PATH"`), then retry.

## Save / restore files

| File | What it is | Restored by |
|---|---|---|
| `results/blackboard.json` | Live savepoint: plan, iterations, coverage, diagnosis, triage, history summaries. Written after **every** iteration. | `--history` recap / `--resume` continuation |
| `results/history/run_*.json` | Archived snapshot per completed run (previous savepoint archived on fresh runs, never overwritten silently) | inspect manually; copy over `blackboard.json` to roll back |
| `results/dfx_report.md` / `.json` | Human/agent report of the last run (incl. `recap`) | read on open |
| `patterns.json` | Selected scan patterns + fault-sim meta | consumed via `DFX_PATTERNS_JSON` |
| `coverage.json`, `results.xml` | Last cocotb run coverage/JUnit results | CoverageAgent / `--history` context |

Commands:

```bash
python3 -m ai_agent.orchestrator --history   # recap only, exits, no sim
python3 -m ai_agent.orchestrator --resume    # continue: iteration numbering
                                             # and history carry over; pool
                                             # seeded with prior patterns +
                                             # targeted candidates
python3 -m ai_agent.orchestrator             # fresh run (archives old savepoint)
```

First savepoint ever:

```bash
make agent-skip-sim    # fast/offline, creates results/blackboard.json
make agent             # full loop incl. cocotb sim
```

## OpenCode session save/restore (separate from blackboard)

OpenCode sessions themselves are managed by OpenCode:

```bash
opencode session list        # top-level sessions in current project, newest first
opencode --continue .        # resume the last session in this directory
opencode --session <id> .    # resume a specific session
opencode session export <id> # dump session JSON (backup/share)
```

The blackboard restore above is project data; session restore is
conversation data. Use both: `--continue` for the conversation,
`--history`/`--resume` for the verification state.

## Troubleshooting

- **"No savepoint yet"** — run `make agent-skip-sim` (or `make agent`) once.
- **Recap fails / corrupt savepoint** — restore the latest archive:
  `cp results/history/run_<timestamp>.json results/blackboard.json`,
  then re-run `--history`. (Loader tolerates older savepoints missing
  the `history` field.)
- **Script printed recap but `cd`/env did not persist** — you executed
  it (`./restore_opencode.sh`) instead of sourcing it
  (`source ./restore_opencode.sh`). Re-run with `source`.
- **`opencode: command not found`** — see PATH note above; the script
  still restores env + recap and prints the exact launch command.
- **Wrong session resumed** — `opencode session list` in this directory,
  then `opencode --session <id> .`.
- **zsh users** — `source` works the same; the script resolves its own
  directory via `BASH_SOURCE`/`$0`. If it lands in the wrong directory,
  `cd` to the repo root first, then source with a relative path.
