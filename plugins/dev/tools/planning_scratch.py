#!/usr/bin/env python3
"""A plan never cites a scratch clone by its path. One that does goes back to its writer's session
once, and then bails; the exit-0 gate (planning_go.py) looks for such a line again.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import re

from plan_phases import SECTION_HEADING_RE, parse_plan
from planning_basics import Bailout
from planning_prompts import SCRATCH_NUDGE_PROMPT

# What marks a plan line as citing a scratch clone (AIWF-162): those clones
# are this environment's, and the run may start in another. A plan cites
# another repository as `github:<owner>/<Repo>`. The citation is a clone's
# path: `/work/scratch/` or `../scratch/` and a clone's real name, with or
# without a path in the clone after it. The scratch root named alone, or a
# `<placeholder>` or an ellipsis where the name goes, cites no clone
# (AIWF-252), so a plan can quote a record line that names the directory.
SCRATCH_CITATION_RE = re.compile(r"(?:/work|\.\.)/scratch/[A-Za-z0-9_]", re.ASCII)


def scratch_citations(text: str) -> list[tuple[int, str]]:
    """(1-based line number, the line stripped) of every plan line citing
    a scratch clone (SCRATCH_CITATION_RE), a done phase's section aside:
    its done-record cites the run's own work files there. The section runs
    from the phase's heading to the next heading at `###` or above, as
    plan_phases.phase_scope bounds it — parse_plan's body runs on through a
    `##` after the last phase, which is the plan's again. A plan that does
    not parse is scanned for the phases it yields, whole if none."""
    skip: set[int] = set()
    phases, _ = parse_plan(text)
    for phase in phases:
        if not phase.done:
            continue
        end = phase.line_no + 1
        for line in phase.body:
            if SECTION_HEADING_RE.match(line):
                break
            end += 1
        skip.update(range(phase.line_no, end))
    return [(n + 1, line.strip()) for n, line in enumerate(text.splitlines())
            if n not in skip and SCRATCH_CITATION_RE.search(line)]


def _cited_lines(hits: list[tuple[int, str]]) -> str:
    return "\n".join(f"- line {n}: {line}" for n, line in hits)


def scratch_details(lead: str, hits: list[tuple[int, str]]) -> str:
    """A `plan_doc` bail's details for a plan citing a scratch clone."""
    return (f"{lead} — another repository is cited as "
            "`github:<owner>/<Repo>`, never by a clone's path in "
            "`/work/scratch/` or `../scratch/`:\n" + _cited_lines(hits))


class PlanningScratch:
    """`PlanLoop`'s check for a scratch clone in the plan."""

    def _read_scratch(self) -> list[tuple[int, str]]:
        """plan.md's scratch citations; an unreadable plan is the GO
        check's to report."""
        try:
            return scratch_citations(self.plan_path.read_text())
        except OSError:
            return []

    def _check_scratch(self, round_: int) -> None:
        """A completed plan citing a scratch clone goes back to the writer's
        session once, then bails `plan_doc`. Run after the pass's state is
        saved: a rerun once plan.md is fixed by hand takes the next pass."""
        hits = self._read_scratch()
        if not hits:
            return
        label = f"[plan-writer r{round_}]"
        nudged = False
        if self._session:
            self.log(f"{label} plan.md cites a scratch path: {len(hits)} "
                     "line(s)")
            self._nudge(SCRATCH_NUDGE_PROMPT.format(lines=_cited_lines(hits)),
                        self._session, label, "plan-writer")
            nudged = True
            dirty = self._slice_dirty_paths()
            if dirty:
                raise Bailout(
                    "protocol_failure",
                    details="plan-writer left the slice folder uncommitted "
                            "after its scratch nudge: " + ", ".join(dirty))
            hits = self._read_scratch()
        if hits:
            raise Bailout("plan_doc", details=scratch_details(
                "plan.md cites a scratch clone"
                + (" after a nudge" if nudged else ""), hits))
