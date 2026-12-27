#!/usr/bin/env python3
"""What the run loop sets for the sessions it dispatches and for itself: a role's model,
effort and timeout, how often a round is taken again, and the stages of a run a stop is
named by. Stdlib only.
"""

# ---------------------------------------------------------------------------
# Configuration — the one place models and efforts are set. Every outer
# dispatch passes its model/effort explicitly (`kc session create-headless
# --model M --reasoning-effort E`); sub-agents inherit from the dispatching
# session, which is the intended mechanism. The always-Sonnet agents
# (test-agent, test-fixer) additionally pin `model:` in their own
# definitions, so they stay Sonnet even when dispatched as sub-agents.
# ---------------------------------------------------------------------------

MODELS: dict[str, tuple[str, str | None]] = {
    "code-writer": ("opus", "xhigh"),
    "code-reviewer": ("opus", "xhigh"),
    "doc-writer": ("opus", "xhigh"),
    "wrap-up": ("opus", "xhigh"),
    "test-agent": ("sonnet", None),
    # dispatched by the driver itself on a phase gate's red and on the full
    # test run's, and as a sub-agent by the test and doc phases
    "test-fixer": ("sonnet", None),
}

# Roles the driver dispatches with --agent, plus the sub-agents the procedure
# docs route to. `kc session create-headless --agent` does not validate the
# name — an unknown agent spawns a plain SDK session that answers anyway — so
# the driver asserts these definitions exist before any dispatch.
REQUIRED_AGENTS = ("code-writer", "code-reviewer", "doc-writer", "wrap-up",
                   "test-agent", "test-fixer")

TIMEOUTS = {
    "code-writer": 7200,
    # one review reads the whole slice's diff, not one phase's (AIWF-290)
    "code-reviewer": 7200,
    "test-agent": 14400,   # includes a CI build wait and live checks
    "test-fixer": 3600,
    "doc-writer": 7200,
    "wrap-up": 7200,
}

GATE_TIMEOUT = 3600
NUDGE_TIMEOUT = 900

# Gate-fix rounds against a red gate, per phase: each the driver's
# measurement of the red, the test-fixer, and — where it hands the red back —
# an executor fix round (`_gate_until_green`).
GATE_FIX_CAP = 3

# The files the slice changed in a repo that the wrap-up's dispatch names in
# its row; a longer list goes into a file of the slice folder.
SLICE_FILES_CAP = 40
# Nudges at the test session over a repo it committed to but never pushed.
# The driver checks rather than pushes: a slice touching several repos may
# need an order only the agent running the verification knows.
PUSH_NUDGE_CAP = 2
# A verdict nudge the harness swallows says the session was cut mid-wait,
# and is answered by resuming it to recover what it was waiting on.
LOST_WAIT_CAP = 2   # mid-wait recoveries per round: the doc-writer yields twice

# Append-phase generations (Acceptance's): the first
# absorbs in-scope touch-ups, the second appends blocking work only, a third
# pending generation bails to the operator.
GENERATION_CAP = 2
# A bail's details as its `bailouts` row keeps them for the close-out report's
# event entry: enough for the git error or the agent's summary,
# short of a whole log. bailout.json keeps them whole.
BAIL_DETAILS_CAP = 600
# Where a stop no phase owns happened, by the `run_phase` it left: the
# entry's headline. `phases` with no phase is between them, or before any.
BAIL_STAGES = {"review": "at the slice review",
               "sweep": "in the full test run",
               "wrap-up": "in the wrap-up", "docs": "in the doc phase",
               "delivery": "in the delivery", "acceptance": "at acceptance"}
# The `run_phase` values of the steps after the slice review: a resume that
# re-enters one of them owes neither the full test run nor the review again.
PAST_REVIEW = ("wrap-up", "docs", "delivery", "acceptance")
