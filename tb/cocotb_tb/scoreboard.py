"""Scoreboards + signal helpers shared by all agents and checkers."""
from collections import deque


def sig_int(value):
    """int(value) or None if the value contains X/Z (unresolvable)."""
    try:
        return int(value)
    except Exception:
        return None


def resolve(obj, *paths):
    """Resolve a hierarchical signal handle trying several paths.

    Lets the same agents/checkers run against ``soc_top`` directly
    (``gpio_data``, ``u_timer.irq``, ``u_jtag.state``) or against a
    wrapper top that instantiates it (``u_soc.gpio_data`` ...).
    """
    last_exc = None
    for path in paths:
        try:
            cur = obj
            for part in path.split("."):
                cur = getattr(cur, part)
            return cur
        except Exception as exc:  # AttributeError on missing handle
            last_exc = exc
    raise AttributeError(f"none of {paths} found under {obj}") from last_exc


def sig_is_x(value):
    """True if a cocotb Logic/LogicArray value contains X or Z bits."""
    s = str(value).lower()
    return ("x" in s) or ("z" in s)


class Scoreboard:
    """Expected/actual queue scoreboard plus immediate check() assertions.

    Cycle-accurate monitors use :meth:`check`; byte/protocol monitors use
    :meth:`expect`/:meth:`got`.  ``finish()`` must be called at shutdown
    to flag any unmatched (missing/unexpected) transactions.
    """

    def __init__(self, name, logger):
        self.name = name
        self.logger = logger
        self.errors = []
        self.checks = 0
        self._expected = deque()
        self._actual = deque()

    def check(self, condition, message):
        self.checks += 1
        if not condition:
            self.errors.append(message)
            self.logger.error(f"[{self.name}] {message}")
        return bool(condition)

    def expect(self, item):
        if self._actual:
            self._compare(item, self._actual.popleft())
        else:
            self._expected.append(item)

    def got(self, item):
        if self._expected:
            self._compare(self._expected.popleft(), item)
        else:
            self._actual.append(item)

    def _compare(self, expected, actual):
        self.check(expected == actual,
                   f"expected {expected!r} but got {actual!r}")

    @property
    def pending(self):
        return len(self._expected) + len(self._actual)

    def finish(self):
        if self._expected:
            self.check(False, f"missing actual for expected: {list(self._expected)}")
        if self._actual:
            self.check(False, f"unexpected unmatched actual: {list(self._actual)}")

    def report(self):
        return (f"{self.name}: {self.checks} checks, "
                f"{len(self.errors)} errors, pending={self.pending}")
