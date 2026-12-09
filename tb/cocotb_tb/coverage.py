"""Functional coverage model for the SoC testbench.

Dependency-free bin counting (no cocotb-coverage needed): each agent /
test calls ``hit()`` or a ``sample_*()`` helper, and the environment
merges the bins into ``coverage.json`` at shutdown so that
``report.py`` can build an HTML summary.
"""
import json
import os
from collections import defaultdict


class Coverage:
    REGISTERED_BINS = [
        "reset_asserted", "reset_mid_simulation", "reset_values_checked",
        "uart_byte_0x00", "uart_byte_0xFF", "uart_byte_0x55", "uart_byte_0xAA",
        "uart_ascii_printable", "uart_random_byte", "uart_framing_ok",
        "spi_byte_0x00", "spi_byte_0xFF", "spi_byte_0x55", "spi_byte_0xAA",
        "spi_byte_0xA5", "spi_random_byte",
        "gpio_range_00_3F", "gpio_range_40_7F", "gpio_range_80_BF",
        "gpio_range_C0_FF", "gpio_wrap_to_zero",
        "timer_irq_pulse", "timer_irq_second_pulse", "timer_256_cycle_period",
        "jtag_state_reset", "jtag_state_idle", "jtag_state_shift_dr",
        "jtag_shifted_8_bits", "jtag_shifted_32_bits",
        "soc_concurrent_random",
    ]

    def __init__(self):
        self.hits = defaultdict(int)
        self.registered = set(self.REGISTERED_BINS)

    def hit(self, name, n=1):
        self.hits[name] += n

    def get(self, name):
        return int(self.hits.get(name, 0))

    # ---- per-agent sampling helpers -------------------------------------
    def sample_uart_byte(self, value, is_random=False):
        self.hit(f"uart_byte_0x{value:02X}")
        if 0x20 <= value <= 0x7E:
            self.hit("uart_ascii_printable")
        if is_random:
            self.hit("uart_random_byte")

    def sample_spi_byte(self, value, is_random=False):
        self.hit(f"spi_byte_0x{value:02X}")
        if is_random:
            self.hit("spi_random_byte")

    def sample_gpio_value(self, value, wrapped=False):
        ranges = [(0x00, "gpio_range_00_3F"), (0x40, "gpio_range_40_7F"),
                  (0x80, "gpio_range_80_BF"), (0xC0, "gpio_range_C0_FF")]
        for base, name in ranges:
            if base <= value < base + 0x40:
                self.hit(name)
                break
        if wrapped:
            self.hit("gpio_wrap_to_zero")

    def sample_timer_irq(self, pulse_number):
        self.hit("timer_irq_pulse")
        if pulse_number >= 2:
            self.hit("timer_irq_second_pulse")

    def sample_jtag_state(self, state):
        names = {0: "jtag_state_reset", 1: "jtag_state_idle",
                 2: "jtag_state_shift_dr"}
        if state in names:
            self.hit(names[state])

    # ---- reporting --------------------------------------------------------
    def percent(self):
        if not self.registered:
            return 100.0
        hit = sum(1 for b in self.registered if self.hits.get(b, 0) > 0)
        return 100.0 * hit / len(self.registered)

    def report_text(self):
        lines = [f"Functional coverage: {self.percent():.1f}% "
                 f"({sum(1 for b in self.registered if self.hits.get(b,0)>0)}/"
                 f"{len(self.registered)} registered bins hit)"]
        for name in sorted(self.registered):
            mark = "HIT " if self.hits.get(name, 0) > 0 else "MISS"
            lines.append(f"  [{mark}] {name:<28} {self.hits.get(name, 0)}")
        extra = sorted(set(self.hits) - self.registered)
        if extra:
            lines.append("  (dynamic bins)")
            for name in extra:
                lines.append(f"  [HIT ] {name:<28} {self.hits[name]}")
        return "\n".join(lines)

    def write_json(self, path):
        """Merge this run's bins into `path` (summing with previous runs)."""
        merged = {}
        if os.path.exists(path):
            try:
                with open(path) as fh:
                    merged = dict(json.load(fh).get("hits", {}))
            except Exception:
                merged = {}
        for name, count in self.hits.items():
            merged[name] = merged.get(name, 0) + int(count)
        hit = sum(1 for b in self.registered if merged.get(b, 0) > 0)
        percent = 100.0 * hit / len(self.registered) if self.registered else 100.0
        data = {"hits": merged, "registered": sorted(self.registered),
                "percent_registered": percent}
        with open(path, "w") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
        return path
