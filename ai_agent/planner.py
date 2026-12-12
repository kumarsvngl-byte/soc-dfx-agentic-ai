"""Planner agent: static RTL analysis -> DFx plan.

Parses the scan chain and JTAG TAP RTL (ports, registers, TAP states) and
derives the DFx structure: chains, flop count, controllability /
observability, fault sites, and known structural limitations.  Output is
the plan dict consumed by the pattern agent and the triage agent.
"""
import os
import re
from pathlib import Path


def _parse_ports(header):
    ports = []
    for m in re.finditer(r"(input|output|inout)\s+(?:wire|reg)?\s*"
                         r"(\[[^\]]+\])?\s*([A-Za-z_]\w*)", header):
        ports.append({"name": m.group(3), "direction": m.group(1),
                      "range": m.group(2)})
    return ports


def _parse_regs(text):
    regs = []
    for m in re.finditer(r"\breg\s+(?:\[(\d+)\s*:\s*(\d+)\])?\s*([A-Za-z_]\w*)", text):
        hi, lo, name = m.group(1), m.group(2), m.group(3)
        width = int(hi) - int(lo) + 1 if hi is not None else 1
        regs.append({"name": name, "width": width})
    return regs


def parse_rtl(path):
    text = Path(path).read_text()
    m = re.search(r"module\s+(\w+)\s*\((.*?)\)\s*;", text, re.S)
    module = m.group(1) if m else Path(path).stem
    header = m.group(2) if m else ""
    params = {name: int(val) for name, val in
              re.findall(r"([A-Z_]\w*)\s*=\s*(\d+)", text)}
    return {
        "module": module,
        "file": str(path),
        "ports": _parse_ports(header),
        "registers": _parse_regs(text),
        "parameters": params,
        "has_initial": "initial" in text,
        "text": text,
    }


def build_plan(rtl_dir):
    rtl_dir = Path(rtl_dir)
    scan = parse_rtl(rtl_dir / "scan_chain.v")
    jtag = parse_rtl(rtl_dir / "jtag_tap.v")
    soc = parse_rtl(rtl_dir / "soc_top.v")

    scan_reg = next((r for r in scan["registers"] if r["name"] == "scan_reg"),
                    {"name": "scan_reg", "width": 8})  # [WIDTH-1:0] symbolic
    # Chain length precedence: env override (DFX_CHAIN_LENGTH, set by
    # `make CHAIN_LEN=<n>`) > RTL WIDTH parameter > literal reg width.
    _env_len = os.environ.get("DFX_CHAIN_LENGTH")
    if _env_len:
        length, length_source = int(_env_len), "env DFX_CHAIN_LENGTH"
    elif "WIDTH" in scan["parameters"]:
        length, length_source = scan["parameters"]["WIDTH"], "rtl WIDTH param"
    else:
        length, length_source = scan_reg["width"], "reg width"
    # bit i needs i readout shifts to reach scan_out (sample-then-shift);
    # every flop is controllable (shift-in) and observable (serial out).
    flops = [{"name": f"scan_reg[{i}]", "position": i,
              "shifts_to_observe": i} for i in range(length)]

    tap_states = jtag["parameters"] or {"RESET": 0, "IDLE": 1, "SHIFT_DR": 2}
    has_shift_exit = any(s in jtag["text"] for s in
                         ("UPDATE_DR", "SELECT_DR", "EXIT1_DR", "RESET") if s != "RESET")

    # Structured known-limitations: consumed by TriageAgent (and recorded
    # on the blackboard) instead of re-deriving prose checks downstream.
    limitations = []
    if not scan["has_initial"]:
        limitations.append({
            "id": "scan_no_initial",
            "severity": "info",
            "evidence": "scan_chain.v scan_reg has no initial/reset value",
            "recommendation": "TB deposits scan_reg=0 at t=0; add an "
                              "initial block or scan reset in RTL.",
        })
    if not has_shift_exit:
        limitations.append({
            "id": "jtag_no_shift_dr_exit",
            "severity": "info",
            "evidence": "jtag_tap.v has no SHIFT_DR exit states "
                        "(no UPDATE_DR/SELECT_DR/EXIT1_DR)",
            "recommendation": "Documented stub limitation; TB deposits "
                              "state=RESET at t=0 and operates only "
                              "RESET->IDLE->SHIFT_DR.",
        })
    if not jtag["has_initial"]:
        limitations.append({
            "id": "jtag_no_initial",
            "severity": "info",
            "evidence": "jtag_tap.v state/tdo have no initial/reset value",
            "recommendation": "TB deposits state=RESET, tdo=0 at t=0 "
                              "(see tb_soc env); add power-on reset in RTL.",
        })

    return {
        "limitations": limitations,
        # DFx access points of the wrapped SoC (scan ports + JTAG TAP):
        # where a future multi-chain / boundary-scan planner would attach.
        "access_points": scan["ports"] + [
            {"name": p["name"], "direction": p["direction"],
             "range": p["range"], "via": "jtag_tap"}
            for p in jtag["ports"] if p["name"] in ("tck", "tms", "tdi", "tdo")],
        "scan_chain": {
            "name": "chain_0",
            "module": scan["module"],
            "length": length,
            "register": scan_reg["name"],
            "flops": flops,
            "ports": scan["ports"],
            "controllable_flops": length,
            "observable_flops": length,
            "controllability": 1.0,
            "observability": 1.0,
            "max_observability_latency_cycles": length - 1,
            "fault_sites": 2 * length + 2,
            "length_source": length_source,
            "has_initial_value": scan["has_initial"],
        },
        "jtag_tap": {
            "module": jtag["module"],
            "states": tap_states,
            "has_shift_dr_exit": has_shift_exit,
            "has_initial_value": jtag["has_initial"],
        },
        "soc_top": {"module": soc["module"], "ports": soc["ports"]},
    }
