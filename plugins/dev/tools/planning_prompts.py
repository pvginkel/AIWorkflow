#!/usr/bin/env python3
"""What the plan loop says to its sessions: the prompt of each pass and of each nudge, and the
lines a dispatch carries beside it, which are the project's change-discipline doc, the skills that
the slice names and, for the reviewer, the push holds of the other slices in flight.

Rulings reach agents through plan.md only: a prompt carries pointers, not relayed content.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import re
from pathlib import Path

import project_config
from plan_rulings import parse_push_holds
from plugin_install import resolve_skills
from run_prompts import PHILOSOPHY_LINE, skill_line, skills_named

# A slice folder's name — its number, then its slug (`NNN_slug`).
SLICE_FOLDER_RE = re.compile(r"^\d{3,}_")


# ---------------------------------------------------------------------------
# Dispatch prompts. Role contracts live in the agent definitions; prompts
# carry only instance data — pointers into the slice folder, never relayed
# rulings or findings.
# ---------------------------------------------------------------------------

WRITER_INITIAL_PROMPT = """\
You are completing the plan for slice {slice_name}.
Slice folder: {slice_dir}

Read slice.md and plan.md there. plan.md's requirements/rulings section is
the operator's settled input — keep the operator's words in it verbatim.
Complete the plan per your contract: the phases (each opening with its
`Target:` line), ordering constraints, not-in-scope, attachments/ only where
an executor genuinely cannot derive the design, and verification.json's
outcome-level acceptance criteria.
{philosophy_line}{skill_line}{close_out_line}
Write your verdict to {verdict_path}, then commit everything to the spec
repo, the verdict with it (stage by name). Questions only the operator can
rule go to {questions_path} before the commit, shaped as your hand-back
section says, with verdict `questions`.
"""

WRITER_FIX_PROMPT = """\
{opening} Slice folder: {slice_dir}

Read {review_path} and plan.md — the rulings recorded in plan.md supersede
the review where they speak. Apply every ruling the plan does not yet
reflect and resolve every blocking finding the rulings do not overrule —
the reviewer and the operator state problems; the fix design is yours. This
is the only fix pass: no review follows it.
{philosophy_line}{skill_line}{close_out_line}
Write your verdict to {verdict_path}, then commit everything, the verdict
with it (stage by name). A finding the rulings leave genuinely unresolved
goes to {questions_path} before the commit, shaped as your hand-back section
says, with verdict `questions`.
"""

# The fix pass's opening: after the operator ruled on the review, or after a
# review of gaps alone, which reach the writer with no ruling
# (plan_state.json's `review_ruled`).
FIX_OPENING_RULED = """\
The operator has ruled on the plan-reviewer's findings on slice
{slice_name}'s plan."""
FIX_OPENING_GAPS = """\
The plan-reviewer's findings on slice {slice_name}'s plan are gaps that
need no ruling: they come to you without going to the operator."""
# The pass after rulings another slice's planning sent were folded in once
# the review was behind the plan (plan_state.json's `fold_pass`).
FIX_OPENING_FOLDED = """\
Rulings another slice's planning sent were folded into the rulings section
of slice {slice_name}'s plan.md after its review."""

WRITER_RESUME_NOTE = """\
An earlier pass paused on the questions in {questions_file}; plan.md's
rulings section now holds the answers. Continue that pass with them applied.
"""

REVIEWER_PROMPT = """\
Review the plan for slice {slice_name} — the full plan, in your one and
only round: no fix-verify loop follows; a finding with options goes to the
operator, a blocking gap straight to the one writer fix pass.
Slice folder: {slice_dir}
{philosophy_line}{skill_line}{close_out_line}{other_holds_line}

Write your review to {review_path}, the findings that need a ruling to
{findings_path}, shaped as your output section says, and your verdict to
{verdict_path}.
"""

# The reviewer's alone: the push holds the other slices in flight declare
# (PlanLoop._other_holds_line), one row per hold.
OTHER_HOLDS_LINE = """\
Push holds of the other slices in flight (each plan's `## Push holds`) —
commits each keeps unpushed in that repo until the operator pushes it:
{rows}"""

VERDICT_NUDGE_PROMPT = """\
Your session ended without writing a valid verdict file. Do not start new
work: if any of your work is uncommitted, commit it, then write your verdict
now to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}; outcome
must be one of {outcomes}).
"""

# A `questions` or `issues` hand-back that cannot go to the operator as it
# stands: its faults, for the one nudge before the bail.
HANDBACK_NUDGE_PROMPT = """\
Your hand-back {path} cannot go to the operator as it stands:
{faults}
Do not start new work: rewrite that file as your contract's hand-back
section shapes it, commit it (stage by name), and end.
"""

COMMIT_NUDGE_PROMPT = """\
Your session ended leaving uncommitted changes in the slice folder. Commit
them now (stage by name — the spec repo is a shared working tree). Do not
start new work.
"""

# Criteria owed after an act nobody worded for the operator (owed_faults):
# one nudge, and what is left is seeded from the `owed_after`.
OWED_NUDGE_PROMPT = """\
These criteria in {path} do not say what the operator is to do:
{faults}
Their words become the operator's action in the close-out report as you write
them. {contract} § verification.json says what `owed_act`, `owed_how` and
`owed_work` hold and which criteria carry them. Do not start new work: edit
only the `owed_` keys, commit the file (stage by name), and end.
"""

# A completed plan citing a scratch clone (scratch_citations): its lines,
# for the one nudge before the bail.
SCRATCH_NUDGE_PROMPT = """\
plan.md cites a scratch clone on these lines:
{lines}
A plan never cites a clone by its path, `/work/scratch/` or `../scratch/` and
the clone's name, with or without a path in it: those clones are this
environment's, and the run may start in another. Cite another
repository as `github:<owner>/<Repo>` — in a `Target:`, a push hold, a
driver ruling and prose alike — and a file in it as that plus its path in
the repo. Do not start new work: edit only those references in plan.md,
commit the slice folder (stage by name), and end.
"""


class PlanningPrompts:
    """The lines a dispatch of `PlanLoop`'s carries beside its prompt."""

    def _philosophy_line(self) -> str:
        """The project's change-discipline pointer, carried by every
        dispatch the way the run loop's dispatches carry it (PHILOSOPHY_LINE)
        — the planners bind phases and criteria to the same rules execution
        is held to. The loop reads the config for nothing else, and
        preflight owns validating it, so a missing or broken config degrades
        to no line rather than a dead planning loop."""
        if self._philosophy is None:
            try:
                doc = project_config.load(self.repo_root).design_philosophy
            except project_config.ConfigError:
                doc = None
            self._philosophy = (
                PHILOSOPHY_LINE.format(philosophy=doc) if doc else "")
        return self._philosophy

    def _skill_line(self, label: str) -> str:
        """The skills slice.md and plan.md name, resolved to their installed
        files (SKILL_LINE, the run loop's) — the planners see no skill
        listing either. Read at each dispatch: the writer may name one the
        reviewer then needs. This loop's close-out line carries no newline of
        its own, so a blank line closes the list before it."""
        text = ""
        for name in ("slice.md", "plan.md"):
            try:
                text += (self.slice_dir / name).read_text() + "\n"
            except OSError:
                pass
        skills = resolve_skills(text)
        if not skills:
            return ""
        self.log(f"{label} {skills_named(skills)}")
        return skill_line(skills, "this slice") + "\n"

    def _other_holds_line(self, label: str) -> str:
        """The push holds of every other slice in flight — pending
        (`slices/NNN_slug`) or being planned (`slices/backlog/NNN_slug`) —
        for the review. A scratch clone is one per repo, shared by every
        slice that targets it; another slice's held commits sit in it
        unpushed, so a plan that targets or holds that clone without an
        ordering constraint builds on them. The reviewer is the one check
        that sees this plan and the others together. A plan's malformed
        holds are its own loops' to report; this lists what parses. The
        close-out line carries no newline of its own, so a blank line opens
        the block."""
        slices = self.slice_dir.parent
        if slices.name == "backlog":
            slices = slices.parent
        folders: list[Path] = []
        for parent in (slices, slices / "backlog"):
            try:
                folders += [d for d in parent.iterdir()
                            if SLICE_FOLDER_RE.match(d.name) and d.is_dir()
                            and d != self.slice_dir]
            except OSError:
                pass
        rows: list[str] = []
        holders = 0
        for folder in sorted(folders,
                             key=lambda d: d.relative_to(slices).as_posix()):
            try:
                holds, _ = parse_push_holds((folder / "plan.md").read_text())
            except (OSError, UnicodeDecodeError):
                continue
            name = folder.relative_to(slices).as_posix()
            rows += [f"- {name}: {target} — {why}" for target, why in holds]
            holders += bool(holds)
        if not rows:
            return ""
        self.log(f"{label} other slices' push holds — {len(rows)} from "
                 f"{holders} slice(s)")
        return "\n\n" + OTHER_HOLDS_LINE.format(rows="\n".join(rows))
