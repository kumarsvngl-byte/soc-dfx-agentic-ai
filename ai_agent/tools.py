"""Tool layer: pure, JSON-in/JSON-out helpers shared by all DFx agents.

Agents *decide*; tools *do*.  Every function here is stateless and returns
plain dicts/lists, so (a) agents stay unit-testable without a simulator,
and (b) a future LLM planner can call the same tools.  Simulation itself
is owned by ``executor_agent`` (it needs subprocess/env handling);
fault simulation lives in ``fault_sim`` and is re-exported conceptually
via ``pattern_agent``/``diagnosis_agent``.
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def parse_results_xml(xml_path):
    """cocotb JUnit XML -> [{name, status}] with status PASS/FAIL/SKIP."""
    tests = []
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return tests
    for tc in root.iter("testcase"):
        status = "PASS"
        for child in tc:
            if child.tag in ("failure", "error"):
                status = "FAIL"
            elif child.tag == "skipped":
                status = "SKIP"
        tests.append({"name": tc.get("name", "?"), "status": status})
    return tests


def read_json_file(path, default=None):
    """Best-effort JSON read; returns `default` on any failure."""
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return default


def read_coverage_file(path):
    """Normalise a cocotb coverage.json (tb_soc/dfx_tb Coverage.write_json).

    Format: {"hits": {bin: count}, "registered": [bin, ...],
             "percent_registered": float}.  Missing/corrupt file is a
    first-class result ({"status": "unavailable", ...}), never an exception.
    """
    data = read_json_file(path)
    if not isinstance(data, dict) or "hits" not in data:
        return {"status": "unavailable", "path": str(path),
                "hits": {}, "registered": [], "percent_registered": None}
    return {"status": "ok", "path": str(path),
            "hits": data.get("hits", {}),
            "registered": data.get("registered", []),
            "percent_registered": data.get("percent_registered")}


def xor_diff(expected, observed, length=8):
    """Bit positions where observed differs from expected (LSB = flop 0)."""
    mask = (1 << length) - 1
    diff = (expected ^ observed) & mask
    return {"expected": expected & mask, "observed": observed & mask,
            "diff": diff,
            "bits": [i for i in range(length) if (diff >> i) & 1],
            "detected": diff != 0}
