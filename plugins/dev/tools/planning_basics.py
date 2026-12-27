#!/usr/bin/env python3
"""What the parts of the plan loop share: its bail, and for each of its two roles the model and
effort it runs on, its timeout and the outcomes its verdict may have.

A leaf: stdlib only, and it imports nothing of the plugin's.
"""

TIMEOUTS = {"plan-writer": 7200, "plan-reviewer": 3600}
NUDGE_TIMEOUT = 900

# Model/effort per role, passed explicitly on every dispatch (sub-agents
# inherit from the dispatching session).
MODELS: dict[str, tuple[str, str | None]] = {
    "plan-writer": ("opus", "xhigh"),
    "plan-reviewer": ("opus", "xhigh"),
}

VERDICTS = {
    "plan-writer": {"done", "questions", "blocked"},
    "plan-reviewer": {"go", "issues", "questions"},
}


class Bailout(Exception):
    def __init__(self, reason: str, details: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.details = details
