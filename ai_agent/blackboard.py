"""Blackboard: the shared memory every DFx agent reads from / writes to.

Replaces ad-hoc dicts passed between orchestrator locals.  One blackboard
per run holds the plan, per-iteration history, coverage analysis,
diagnosis and triage, and is persisted to ``results/blackboard.json``
after every iteration so a run is inspectable/resumable and the next
iteration's PatternAgent can learn from the previous one's gaps
(undetected faults -> targeted candidates).

Everything stored must be JSON-serialisable; ``snapshot()`` returns a
plain dict safe to hand to the report writer or an LLM.
"""
import copy
import json
import time
from pathlib import Path


class DfxBlackboard:
    def __init__(self, target_coverage=0.95, seed=42):
        self.state = {
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "target_coverage": target_coverage,
            "seed": seed,
            "plan": None,
            "iterations": [],
            "coverage": None,
            "diagnosis": None,
            "triage": None,
            "events": [],
            "history": [],   # summaries of archived completed runs
        }

    # ---- writers (agents) ---------------------------------------------------
    def log_event(self, agent, msg):
        self.state["events"].append(
            {"time": time.strftime("%H:%M:%S"), "agent": agent, "msg": msg})

    def set_plan(self, plan):
        self.state["plan"] = copy.deepcopy(plan)

    def record_iteration(self, entry):
        self.state["iterations"].append(copy.deepcopy(entry))

    def record_coverage(self, coverage):
        self.state["coverage"] = copy.deepcopy(coverage)

    def record_diagnosis(self, diagnosis):
        self.state["diagnosis"] = copy.deepcopy(diagnosis)

    def record_triage(self, triage):
        self.state["triage"] = copy.deepcopy(triage)

    # ---- readers (agents / orchestrator) ------------------------------------
    def undetected_faults(self):
        """Undetected faults from the latest iteration (or [])."""
        if self.state["iterations"]:
            return list(self.state["iterations"][-1]
                        .get("undetected_faults") or [])
        return []

    def patterns_so_far(self):
        if self.state["iterations"]:
            return list(self.state["iterations"][-1].get("patterns") or [])
        return []

    def snapshot(self):
        return copy.deepcopy(self.state)

    def save(self, path):
        Path(path).write_text(json.dumps(self.snapshot(), indent=2))
        return Path(path)

    @classmethod
    def load(cls, path):
        """Restore a saved blackboard (save/restore across runs)."""
        data = json.loads(Path(path).read_text())
        bb = cls(target_coverage=data.get("target_coverage", 0.95),
                 seed=data.get("seed", 42))
        bb.state = data
        bb.state.setdefault("history", [])
        bb.state.setdefault("iterations", [])
        bb.state.setdefault("events", [])
        return bb

    def recap(self):
        """Limited-scope summary of restored history (no full re-read)."""
        its = self.state.get("iterations", [])
        last = its[-1] if its else {}
        cov = self.state.get("coverage") or {}
        tri = self.state.get("triage") or {}
        issues = tri.get("issues", [])
        return {
            "created_at": self.state.get("created_at"),
            "target_coverage": self.state.get("target_coverage"),
            "seed": self.state.get("seed"),
            "iterations": len(its),
            "last_fault_coverage": last.get("fault_coverage"),
            "last_sim_passed": last.get("sim_passed"),
            "patterns_total": sum(len(i.get("patterns") or []) for i in its),
            "undetected_faults": last.get("undetected_faults"),
            "dfx_coverage": cov.get("dfx_coverage"),
            "dfx_gaps": cov.get("dfx_gaps", []),
            "diagnosis_summary": (self.state.get("diagnosis") or {}).get("summary"),
            "triage_issues": len(issues),
            "triage_top_issue": issues[0]["category"] if issues else None,
            "events": len(self.state.get("events", [])),
            "archived_runs": len(self.state.get("history", [])),
        }
