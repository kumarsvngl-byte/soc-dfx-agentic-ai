"""Executor agent: runs the cocotb DFx suite on AI-generated patterns.

Extracted from the old orchestrator-inline ``run_sim`` so execution is a
proper agent with a tool-like contract: in = patterns file + seed (+
optional single-test filter / waves), out = JSON-serialisable dict
{passed, returncode, tests_run, tests, errors, log}.  It owns the
subprocess + env wiring (DFX_PATTERNS_JSON, SEED, COVERAGE_FILE) and
delegates XML parsing to ``tools``.
"""
import os
import subprocess
from pathlib import Path

from ai_agent import tools


def _log(agent, msg):
    print(f"[{agent}] {msg}", flush=True)


class ExecutorAgent:
    name = "ExecutorAgent"

    def __init__(self, root, results_dir):
        self.root = Path(root)
        self.results_dir = Path(results_dir)

    def run_sim(self, patterns_path, iteration=1, seed=42, waves=False,
                test_filter=None):
        results_xml = self.results_dir / f"results_iter{iteration}.xml"
        log_path = self.results_dir / f"sim_iter{iteration}.log"
        env = dict(os.environ)
        env.update({
            "DFX_PATTERNS_JSON": str(patterns_path),
            "COVERAGE_FILE": str(self.root / "coverage.json"),
            "SEED": str(seed),
        })
        if test_filter:
            env["COCOTB_TEST_FILTER"] = test_filter
        if os.environ.get("DFX_CHAIN_LENGTH"):
            # propagate to the sub-make so RTL SCAN_WIDTH matches the
            # planner/fault-sim chain length (make CHAIN_LEN=<n>)
            env["CHAIN_LEN"] = os.environ["DFX_CHAIN_LENGTH"]
        cmd = ["make", f"WAVES={1 if waves else 0}",
               f"COCOTB_RESULTS_FILE={results_xml}"]
        _log(self.name, f"running {' '.join(cmd)} (iteration {iteration}"
                        f"{', filter=' + test_filter if test_filter else ''})")
        # cocotb's makefile does not track flag changes (e.g. CHAIN_LEN ->
        # SCAN_WIDTH override); clean first or a stale-width build is reused.
        subprocess.run(["make", "clean"], cwd=self.root, env=env,
                       capture_output=True, text=True, timeout=120)
        proc = subprocess.run(cmd, cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=900)
        output = (proc.stdout or "") + (proc.stderr or "")
        log_path.write_text(output)
        tests = tools.parse_results_xml(results_xml)
        executed = [t for t in tests if t["status"] != "SKIP"]
        errors = [ln.strip() for ln in output.splitlines()
                  if "ERROR" in ln or "AssertionError" in ln][:50]
        passed = proc.returncode == 0 and bool(executed) and \
            all(t["status"] == "PASS" for t in executed)
        return {"passed": passed, "returncode": proc.returncode,
                "tests_run": len(executed),
                "tests": executed, "errors": errors, "log": str(log_path)}

    # Agent-style alias.
    def run(self, *args, **kwargs):
        return self.run_sim(*args, **kwargs)
