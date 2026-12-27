#!/usr/bin/env python3
"""The phases that the Refactoring step appends for what the refactor check finds, and the
labels of the decision on a file they leave over the limit. Stdlib only.
"""

import refactor_check

# -- Refactoring: what the run grew, split before the full test run -----------

def finding_record(finding: refactor_check.Finding) -> dict:
    """A refactor-check finding as state.json's `refactor` keeps it: the
    check's own record, so that no field of it is lost across a resume."""
    return refactor_check.record(finding)


def finding_of(record: dict) -> refactor_check.Finding:
    return refactor_check.of_record(record)


def split_section(pid: str, target: str,
                  findings: list[refactor_check.Finding]) -> str:
    """A split phase's section: the refactor check's title for its
    findings in `target`, its `Target:` line, and the check's text — the
    findings and their brief."""
    return (f"### P{pid} — {refactor_check.phase_title(target, findings)}\n\n"
            f"Target: {target}\n\n{refactor_check.phase_text(findings)}\n")


# The labels of the decision on a file left over the limit: every planning
# meets the refusal, which says so, and the recommended waiver is one edit to
# `.aiworkflowrc` (`repo` is added per entry: the stage repo, whose table
# holds the spec pages too). Its words are the check's (`left_over`).
LEFT_OVER_LABELS = {"trigger": "normal-use", "impact": "broken",
                    "signal": "loud", "fix": "one-edit", "area": "plain"}
