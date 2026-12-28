#!/usr/bin/env python3
"""The plan as a run reads and stamps it: each load of plan.md, with the nudge to the
session that broke it, the phases and the repos the run knows from it, and the `✅ DONE` stamp.
Its parse is plan_phases.py's, and what a phase's `Target:` stands for run_targets.py's.

Every agent in the loop may write the plan, deliberately, and the driver keeps it readable: a
parse error, a phase that vanished, or a Target that is missing or unknown goes back to the
session that made it, and stops the run only where no session can fix it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import delivery_order
import kc_environment
import slice_commits
from loop_basics import _today
from loop_errors import Bailout
from plan_phases import Phase, parse_plan, stamp_phase
from run_prompts import PLAN_DOC_NUDGE_PROMPT


class RunPlan:
    """`RunLoop`'s plan."""

    def _load_plan(self) -> list[Phase]:
        """Parse the plan; on structure errors, nudge the session that
        produced them, then re-parse. A plan still broken after the nudge —
        or broken with no session to nudge (the operator's own edit) — is an
        operator question, not a crash. A pending phase's Target that the
        environment declares and has not cloned is neither: it bails
        `target_not_cloned` at once, an error the launching session can fix
        (clone, `kc project setup`, `--resume`) without touching the plan.

        The component set is re-read first, every load. A phase may register
        a NEW component in the manifest, and the run's opening snapshot would
        call that name invalid for the rest of the run — every re-parse
        re-resolves every `Target:` against it. Slice 181 stood up a second
        Node project and had to fake its phases onto an existing component
        with hand-run gates (#746). This method runs at every `_run_phases`
        iteration, i.e. after every phase merge, so resolution sees the
        manifest as it stands. A failing load bails exactly as run()'s
        opening one does. The sibling repos' sets are dropped with it and
        re-read on the first Target that needs them — a phase may register
        a component in a sibling just the same."""
        self.project_dirs = kc_environment.load_project_dirs(self.repo_root)
        self._sibling_owners = None
        for attempt in (1, 2):
            try:
                text = self.plan_path.read_text()
            except OSError as e:
                raise Bailout("plan_unreadable", details=str(e)) from None
            phases, errors = parse_plan(text)
            errors.extend(self._vanished_phases(phases))
            roots, target_errors, not_cloned = self._plan_targets(phases)
            if not_cloned:
                # Before the nudge, whatever else is wrong: no session can
                # clone the repo, and asked to fix the plan it would edit a
                # Target that was right.
                raise Bailout(
                    "target_not_cloned",
                    details="the plan is fine, but a Target names a repo "
                            "this environment declares and has not cloned:\n"
                            + "\n".join(f"- {e}" for e in not_cloned))
            errors.extend(target_errors)
            errors.extend(self._push_holds(text)[1])
            errors.extend(self._extra_apps(text)[1])
            errors.extend(delivery_order.read_order(self, text).errors)
            errors.extend(self._rulings(text)[1])
            if not errors:
                self._track_phases(phases)
                self._sync_progress(phases)
                self._track_target_roots(roots)
                return phases
            session, role = self._last_session()
            if attempt == 1 and session:
                self.log("plan doc unparseable — nudging the session that "
                         f"last edited it ({session}): " + "; ".join(errors))
                self._nudge(
                    PLAN_DOC_NUDGE_PROMPT.format(
                        plan_path=self.plan_path,
                        problems="\n".join(f"- {e}" for e in errors)),
                    self.repo_root, session, "[plan-doc]", role)
                continue
            raise Bailout(
                "plan_doc", question=True,
                details="the plan doc needs a fix only you can make:\n"
                        + "\n".join(f"- {e}" for e in errors))
        raise AssertionError("unreachable")

    def _vanished_phases(self, phases: list[Phase]) -> list[str]:
        present = {p.id for p in phases}
        return [f"phase P{pid} vanished from the plan (it is tracked in "
                "state.json; restore it or its heading)"
                for pid in self.state.get("known_phases", [])
                if pid not in present]

    def _track_phases(self, phases: list[Phase]) -> None:
        known = [p.id for p in phases]
        if known != self.state.get("known_phases"):
            split = self._split_ids()
            fresh = [pid for pid in known
                     if pid not in self.state.get("known_phases", [])
                     and pid not in split]
            if fresh and self.state.get("known_phases"):
                # Phases the plan gained after the run started — appended
                # by the driver, Acceptance, or the operator; the
                # close-out header reads planned vs appended off this. A
                # split phase is Refactoring's record instead
                # (`refactor`): a phase here is rework to the labeller.
                self.log(f"new phase(s) in the plan: {', '.join(fresh)}")
                self.state.setdefault("appended_phases", []).extend(fresh)
            self.state["known_phases"] = known
            self._save_state()

    def _track_target_roots(self, roots: list[str]) -> None:
        """The repos the plan's pending phases target, as this load resolved
        them — replaced every load, never accumulated: a phase done since
        stands in `landed`, and one the plan dropped is no repo of the
        slice's. The close-out routes read them with the landed roots
        (`close_out_slices.touched_repos`), so an entry naming the repo a phase
        still in its rounds targets is not elsewhere. Where each stands as the
        run first sees it is what a commit nobody reported is told by
        (`slice_commits.watch`)."""
        slice_commits.watch(self, [
            *map(Path, self.state.get("bases", ())), *map(Path, roots)])
        if roots != self.state.get("target_roots"):
            self.state["target_roots"] = roots
            self._save_state()

    def _last_session(self) -> tuple[str | None, str | None]:
        """The last recorded session and its role — the one that last
        edited the plan, for the plan-doc nudge."""
        for entry in reversed(self.state.get("history", [])):
            if entry.get("session"):
                return entry["session"], entry.get("role")
        return None, None

    def _stamp_done(self, phase_id: str) -> None:
        """The driver's mechanical `✅ DONE` stamp, committed in the specs
        repo by name, on its base. Agents never stamp. Called after the phase
        merged — into that very base, when the specs repo is the target."""
        if not stamp_phase(self.plan_path, phase_id, _today()):
            raise Bailout(
                "plan_doc", question=True,
                details=f"phase P{phase_id} merged but its heading is gone "
                        "from the plan — restore it so the stamp can land")
        self._assert_spec_on_base()
        self.specs_git("add", str(self.plan_path))
        self.specs_git("commit", "-m",
                       f"slice {self.slice_num}: stamp P{phase_id} done")
        self.log(f"[P{phase_id}] stamped ✅ DONE")
        self._push_spec()
