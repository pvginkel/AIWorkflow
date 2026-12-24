#!/usr/bin/env python3
"""The tail a run takes after its last coding phase: its mark in state.json,
the refusal of a run whose tail began on another plugin, and the steps of it
Pilot is shown ahead (${CLAUDE_PLUGIN_ROOT}/docs/runner-state.md § Resume and
crash recovery).

Before the tail was rebuilt the docs and the wrap-up came after the push, and
a completion consult stood between. The records of the two orders carry the
same names and mean other things: `run_phase: docs` was a slice that is out,
and is one that nothing was pushed of. So a run marks its state before its
first step of the tail (`mark`), and a state that has such a step on record
and no mark is an older plugin's to finish (`begun_before`). A run that was
still in its coding phases has nothing on record that changed its meaning, and
goes on here, its list for Pilot brought to the steps it will take (`ahead`).

`refuse` and `mark` take the `RunLoop` they work for as `loop`; the rest reads
a state as it is on disk. Stdlib only.
"""

from __future__ import annotations

import pilot_progress
from loop_errors import Bailout

# state.json's `tail` in a run whose tail is this one.
TAIL = 2

# The steps after the phases, in the order they are taken: the name in the
# step's code, and the label.
STEPS = {"sweep": "Full test run", "review": "Slice review",
         "wrap-up": "Wrap-up", "docs": "Doc phase", "delivery": "Delivery",
         "acceptance": "Acceptance"}


def label(name: str, round_: int = 1) -> str:
    """The step `name` of the tail in round `round_`, as the operator reads
    it, in Pilot's list as in the log."""
    return STEPS[name] + (f" {round_}" if round_ >= 2 else "")


def mark(loop) -> None:
    """The run's tail begins, on this order. On disk before its first step."""
    if loop.state.get("tail") != TAIL:
        loop.state["tail"] = TAIL
        loop._save_state()


# -- a tail that began on an older plugin --------------------------------------

# What an older plugin's record of a step is called here, by the names its
# `run_phase`, the roles of its history rows of no phase and its step codes
# have. Refactoring is none of them: it is today what the split step was.
_OLD_STEPS = {
    "the full test run": ("sweep", "test-fixer"),
    "the slice review": ("review", "code-reviewer"),
    "the completion consult": ("consult",),
    "the test phase": ("test", "test-agent"),
    "the doc phase": ("docs", "doc-writer", "doc-gate"),
    "the wrap-up": ("wrap-up", "wrap-up-gate"),
    "the run's end": ("done", "fixes", "fixes-gate", "fixes-doc-gate"),
}

# The roles among them that work in a phase as well. The rows of the first
# plugins name no phase as one, so there these say nothing.
_OF_A_PHASE_TOO = ("code-reviewer", "consult", "test-fixer")


def _dicts(value) -> list[dict]:
    return [v for v in value or [] if isinstance(v, dict)] \
        if isinstance(value, list) else []


def begun_before(state: dict) -> list[str]:
    """The steps of the tail a state has on record that an older plugin took,
    in the old order; none for a run whose tail is this one, or that has not
    left its coding phases. Read off everything that names a step, since a run
    stops between two writes: the counts, the records, the history, the stage
    and the list for Pilot, which has a step begun before the first of its
    work is counted."""
    if state.get("tail") is not None:
        return []
    names = {state.get("run_phase")}
    names |= {row.get("role") for row in _dicts(state.get("history"))
              if row.get("phase") is None and (
                  "phase" in row or row.get("role") not in _OF_A_PHASE_TOO)}
    for step in _dicts(state.get("progress")):
        code = step.get("code")
        if step.get("state") in (pilot_progress.ACTIVE, pilot_progress.DONE) \
                and isinstance(code, str) and code:
            phase, name, _ = pilot_progress.split_code(code)
            names |= {name} if phase is None else set()
    review = state.get("review")
    for name, held in (
            ("sweep", state.get("sweep_runs") or state.get("gate_sweep")),
            # the record is there from the run's start, with nothing in it
            ("review", isinstance(review, dict) and review.get("runs")),
            ("consult", state.get("consult_complete")),
            ("test", state.get("test_rounds")),
            ("docs", state.get("doc_phase")),
            ("wrap-up", state.get("wrap_up"))):
        names |= {name} if held else set()
    return [said for said, known in _OLD_STEPS.items() if names & set(known)]


def _version(state: dict) -> str:
    """The plugin that ran the last of a state's rounds, which a resume may
    have made a later one than the run's first."""
    ran = [row["plugin_version"] for row in _dicts(state.get("history"))
           if row.get("plugin_version")]
    last = (ran or [state.get("plugin_version")])[-1]
    return f"plugin {last}" if last else "an older plugin"


def refuse(loop, began: list[str]) -> None:
    """The run stopped (`protocol_failure`, exit 3) over a tail that an older
    plugin began, before anything of it was looked at: no repo is touched, the
    session it stopped in stays on record, and that plugin finds the run as it
    left it but for this stop.

    That plugin is not to be installed again for it. The home is one for every
    environment, so it would come under every other run, whose records it does
    not know, and it cannot read an `.aiworkflowrc` that has the `[delivery]`
    table by now."""
    plugin = _version(loop.state)
    loop._bail(Bailout(
        "protocol_failure",
        details="this run was past its coding phases when it stopped, on "
                f"{plugin}, and has on record from there: "
                f"{', '.join(began)}. This plugin takes the steps after the "
                "coding in another order, with the docs and the wrap-up "
                "before the push and no consult, so what is on record would "
                "be read for something else, and no edit of state.json "
                "carries it over. Nothing of the slice was touched.\n\n"
                f"Do not install {plugin} again: the plugin home is one for "
                "every environment, so it would come under every other run. "
                "There are two ways to finish this one:\n\n"
                "- Where the project's `.aiworkflowrc` has no `[delivery]` "
                f"table, with a copy of {plugin}: its folder out of the plugin "
                "cache, or its commit out of the marketplace's clone, copied "
                "to a folder outside `~/.claude/plugins`, and that copy's "
                "`tools/run_loop.py run <slice> --resume --detach`. The "
                "sessions it starts load the installed plugin's agents.\n"
                f"- Where it has one, which {plugin} cannot read, by hand. A "
                "step named above was begun and may not be over: log.txt says. "
                "What is missing of these is to be done: green suites, the "
                "slice review and its fixes, the docs, the table's checks over "
                "what is to be pushed, the push and its build, a verdict on "
                "each criterion in verification.json, and the report's open "
                "entries. Then `close_slice.py <slice>` closes it, whatever "
                "state.json says."))


# -- what Pilot is shown ahead -------------------------------------------------

def closing_steps(docs: bool) -> list[dict]:
    """The steps after the phases, pending: every run takes each, but for the
    doc phase where the project runs none (`docs`)."""
    return [pilot_progress.make_step(name, label(name)) for name in STEPS
            if docs or name != "docs"]


def ahead(state: dict, docs: bool) -> list[dict] | None:
    """The list for Pilot of a run still in its coding phases, with the steps
    after them as this driver takes them, whichever plugin listed them: an
    older one has a consult among them, and the test phase before the docs.
    None where there is no such list to bring up to date."""
    steps = state.get("progress")
    if not isinstance(steps, list) or state.get("tail") is not None \
            or begun_before(state):
        return None

    def closing(step: dict) -> bool:
        code = step.get("code")
        return isinstance(code, str) and bool(code) \
            and pilot_progress.phase_of(code) is None
    return [dict(s) for s in _dicts(steps) if not closing(s)] \
        + closing_steps(docs)
