#!/usr/bin/env python3
"""What the plan rules for a run: its `## Push holds` and its `## Driver rulings`, read from
plan.md again at every point of use, and the words a dispatch and the close-out report give
them. plan_rulings.py parses both.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import kc_environment
from gate_commands import ResolvedTarget, component_gate_argv
from loop_errors import Bailout
from plan_phases import is_repo_path
from plan_rulings import Ruling, parse_push_holds, parse_rulings
from run_prompts import GATE_WAIVED_NOTE
from tail_prompts import HOLD_BLOCK, PRD_LINE, PRD_RULINGS_LINE, RULINGS_BLOCK, RULINGS_PUSH


class RunRulings:
    """`RunLoop`'s reading of the operator's rulings in the plan."""

    def _push_holds(self, text: str) -> tuple[dict[str, str], list[str]]:
        """(repo root → why the plan holds its push, structure errors).
        Roots are keyed as `state["bases"]` keys them, so the push check and
        the doc phase can look a repo up directly."""
        holds, errors = parse_push_holds(text)
        resolved: dict[str, str] = {}
        for target, why in holds:
            try:
                root = self._resolve_target(target, held=True).git_root
            except ValueError as e:
                errors.append(f"push hold `{target}`: {e}")
                continue
            resolved[str(root)] = why
        return resolved, errors

    def _held_roots(self) -> dict[str, str]:
        """The holds as the plan stands right now — re-read per call, so a
        hold the operator adds while the run sits at a bail takes effect on
        resume. Unresolvable entries drop out here and come back as plan
        structure errors from `_load_plan`."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return {}
        return self._push_holds(text)[0]

    def _hold_block(self, template: str = HOLD_BLOCK) -> str:
        """The held repos as Acceptance's dispatch carries them. The
        plan says it too, but the procedure doc that dispatch executes says
        `push`, and a deterministic fact outranks a section the agent has to
        find. The wrap-up's dispatch names the same rows in its own words
        (`WRAP_UP_HOLD_BLOCK`)."""
        try:
            holds, _ = parse_push_holds(self.plan_path.read_text())
        except OSError:
            return ""
        if not holds:
            return ""
        return template.format(
            rows="\n".join(f"  - {t} — {why}" for t, why in holds))

    # -- driver rulings --------------------------------------------------------
    # `## Driver rulings` is the operator overriding one of the loop's fixed
    # rules for one target — a gate the environment cannot run, a red that
    # predates the slice, prd for a repo the slice must roll. Read like the
    # push holds: re-read from the plan at every point of use, so a ruling
    # added while the run sits at a bail takes effect on resume.

    def _rulings(self, text: str
                 ) -> tuple[list[tuple[Ruling, ResolvedTarget]], list[str]]:
        """(each ruling with its resolved target, structure errors) — an
        unresolvable target is an error, as for a push hold. One that names a
        slice review and no target is in neither list (`_review_ruling` reads
        it)."""
        rulings, errors = parse_rulings(text)
        resolved: list[tuple[Ruling, ResolvedTarget]] = []
        for ruling in rulings:
            if ruling.review is not None:
                continue
            try:
                resolved.append((ruling, self._ruled_target(ruling.target)))
            except ValueError as e:
                errors.append(f"driver ruling `{ruling.key}`: {e}")
        return resolved, errors

    def _ruled_target(self, target: str) -> ResolvedTarget:
        """What a ruling's target covers: a phase's `Target:`, or one
        component of a repo, `../Repo:component`, which a `Target:` never
        needs. A component whose name another repo has too can otherwise be
        ruled on only with every suite of its repo (`_row_ruled`)."""
        path, _, component = target.rpartition(":")
        if not path or not is_repo_path(path):
            return self._resolve_target(target, ruled=True)
        root = self._resolve_target(path).git_root
        try:
            listed = kc_environment.load_project_dirs(root)
        except Bailout as e:
            raise ValueError(e.details) from None
        if component not in listed:
            raise ValueError(f"`{component}` is no `kc project list` "
                             f"component of {root}")
        return ResolvedTarget(component, "project", root,
                              component_gate_argv(component), root)

    def _current_rulings(self) -> list[tuple[Ruling, ResolvedTarget]]:
        """The rulings as the plan stands right now. Unresolvable entries
        drop out here and come back as plan structure errors from
        `_load_plan`. An accept ruling has no say in the fixes pass: the
        operator let the slice go on to its push with that red, and a red of
        that suite behind it is another."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return []
        return [(r, t) for r, t in self._rulings(text)[0]
                if self._pass_repos is None or r.kind != "accept"]

    def _review_ruling(self, kind: str, review: int) -> Ruling | None:
        """The ruling of `kind` for slice review `review` as the plan stands
        right now, if any. With a `proceed` the slice goes on, its findings
        recorded, where that review would ask the operator; a `rewrite` says
        which of them were taken out of their commits. Read at every
        point of use, so the answer the run-slice session writes while the
        run sits at the question takes effect on resume — and a `proceed`
        written before the review ran answers it before it is asked."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return None
        return next((r for r in parse_rulings(text)[0]
                     if r.kind == kind and r.review == review), None)

    @staticmethod
    def _covering(rulings: list[tuple[Ruling, ResolvedTarget]], root,
                  component: str | None) -> Ruling | None:
        """The ruling among `rulings` that covers `component` of the repo at
        `root` — one naming that component first, then a repo-level one. A
        None component is the whole repo, which any ruling in it covers: its
        gate runs every component's tests, so a component's waiver cannot be
        isolated from it, and running it anyway would redden on exactly the
        red the operator ruled on."""
        here = Path(root).resolve()
        matches = [(r, t) for r, t in rulings
                   if Path(t.git_root).resolve() == here
                   and (t.kind == "sibling" or component is None
                        or t.name == component)]
        named = [r for r, t in matches if t.kind == "project"]
        return (named or [r for r, _ in matches] or [None])[0]

    def _gate_ruling(self, target: ResolvedTarget) -> Ruling | None:
        """The gate ruling that waives this phase target's gate, if any."""
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        return self._covering(
            gates, target.git_root,
            target.name if target.kind == "project" else None)

    def _gate_waived_note(self, target: ResolvedTarget) -> str:
        """The executor's line when its target's gate is waived — empty
        otherwise."""
        ruling = self._gate_ruling(target)
        if ruling is None:
            return ""
        return GATE_WAIVED_NOTE.format(target=target.name,
                                       substitute=ruling.substitute_text,
                                       why=ruling.why)

    def _rulings_block(self, pushes: bool) -> str:
        """The gate rulings as Acceptance's dispatch carries them: the
        substitute is the evidence it cites, and it is the one to find out
        whether that substitute ran. `pushes` says that a push one needs is
        that session's."""
        gates = [r for r, _ in self._current_rulings() if r.kind == "gate"]
        if not gates:
            return ""
        return RULINGS_BLOCK.format(
            push=RULINGS_PUSH if pushes else "", rows="\n".join(
                f"  - {r.target} — substitute: {r.substitute_text} — {r.why}"
                for r in gates))

    def _prd_line(self) -> tuple[str, list[Ruling]]:
        """Acceptance's prd line, and the prd rulings it states."""
        prd = [r for r, _ in self._current_rulings() if r.kind == "prd"]
        if not prd:
            return PRD_LINE, []
        return PRD_RULINGS_LINE.format(rows="\n".join(
            f"  - {r.target} — {r.why}" for r in prd)), prd

    def _report_ruling(self, ruling: Ruling, where: str) -> None:
        """A ruling the run applied, entered in the close-out report once per
        run — the first time it changed what the driver did. Deduped across
        resumes in state.json, as `_report_hold` dedupes holds — marked once
        the write is over, so a write an operator's edit stopped is the
        resume's to make."""
        reported = self.state.setdefault("rulings_reported", [])
        if ruling.key in reported:
            return
        body = f"`plan.md`'s `## Driver rulings` section: `{ruling.text}`"
        if ruling.kind == "gate":
            headline = (f"Gate waived by ruling: {ruling.target} — "
                        f"{ruling.substitute_text}")
            consequence = (f"the driver never verified {ruling.target}'s "
                           "tests in this run; "
                           + ("the substitute's result is the only evidence."
                              if ruling.substitute else
                              "the ruling names no substitute, so nothing "
                              "did."))
        elif ruling.kind == "accept":
            headline = (f"Red row accepted by ruling: {ruling.target} "
                        f"{ruling.verb}")
            # First met at a phase gate, the lint was not run (AIWF-105):
            # nothing has shown it red, nor clean.
            consequence = (
                f"`kc project {ruling.verb}` for {ruling.target} was not run "
                "at the phase gate, on the ruling; nothing in this run has "
                "shown it clean." if where == "phase gate" else
                f"`kc project {ruling.verb}` is red for {ruling.target} in "
                "the tree this slice leaves; the driver let it through on "
                "the ruling.")
        else:
            headline = f"prd authorized by ruling: {ruling.target}"
            consequence = ("the acceptance session was told that running "
                           f"{ruling.target}'s promotion pipeline is its own; "
                           "what it did there is in its verdict and "
                           "verification.json.")
        self._report("Notable events", headline, body,
                      consequence=consequence,
                      provenance=f"witnessed — the driver's {where}, against "
                                 "`plan.md`'s `## Driver rulings`")
        reported.append(ruling.key)
        self._save_state()
