#!/usr/bin/env python3
"""The push check, where the acceptance session makes the pushes: every repo that the slice touched
is on its origin, or is held by the plan, which the close-out report then says.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import by_hand
import delivery_rounds
from close_out_edits import add_note
from close_out_store import ReportError, find_by_headline
from driver_config import PUSH_NUDGE_CAP
from loop_basics import _read_json
from loop_errors import Bailout
from tail_prompts import PUSH_NUDGE_PROMPT


class RunPushCheck:
    """How `RunLoop` checks that the slice was pushed."""

    def _pushed_and_recorded(self, session: str | None, verdict_path: Path,
                             record: dict, verdict: dict) -> None:
        """The acceptance round's push check (`_assert_pushed`), then the
        round's `commits` taken again from its verdict file, `verdict` — what
        the spawn returned — where the file carries none: a push nudge resumes
        the round's session, and a commit it makes there, a rebase's or a
        fix's, is the round's too. PilotApp slice 069's rebase and its
        follow-up commits were the test round's (AIWF-285). Taken however
        the check ends, a bail included."""
        try:
            self._assert_pushed(session, verdict_path)
        finally:
            fresh = _read_json(verdict_path)
            self._record_commits(
                record, fresh if isinstance(fresh, dict) and "commits" in fresh
                else verdict)

    def _push_check(self) -> tuple[list[str], list[tuple[Path, str]]]:
        """What the push check sees: one description per repo this slice
        touched whose base branch holds commits `origin` does not, and —
        separately, never in that list — the repos the plan holds that are
        ahead of their origin in exactly the same way, with its reason. A held repo's work
        is meant to stay local, so it is reported, never nudged.

        Re-fetched here rather than trusted from Acceptance's dispatch:
        that session has been pushing since. A stale ref would report pushed
        work as missing."""
        held_why = self._held_roots()
        unpushed: list[str] = []
        held: list[tuple[Path, str]] = []
        for root, base in self._touched_roots():
            self._fetch_origin(root)
            if not self.git("rev-parse", "--verify", "--quiet",
                            f"origin/{base}", root=root, check=False):
                note = f"{root}: no origin/{base} at all"
            else:
                count = self.git("rev-list", "--count",
                                 f"origin/{base}..{base}", root=root)
                if count in ("", "0"):
                    continue
                note = (f"{root}: {count} commit(s) on {base} that "
                        f"origin/{base} does not have")
            why = held_why.get(str(root))
            if why is None:
                unpushed.append(note)
            else:
                held.append((root, why))
        return unpushed, held

    def _report_hold(self, root: Path, why: str) -> None:
        """A held repo, entered in the close-out report once per run: the
        slice's commits stay local, so the push is a keystroke only the
        operator can make. Marked in state.json once the write is over, so a
        write an operator's edit stopped is the resume's to make. Which checks
        have not read those commits is brought up to date each time (by_hand.py),
        since a later phase can change the table."""
        key = str(root)
        reported = self.state.setdefault("holds_reported", [])
        headline = f"Push {root.name} by hand when its hold lifts"
        unread = by_hand.in_run(self, root)
        if key not in reported:
            self.log(f"[push-check] {root.name} is held by the plan ({why}) — "
                     "reported, not nudged")
        where = (f"The slice's commits sit on `{self._base_branch(root)}` in "
                 "that repo and nowhere else; every repo the plan does not "
                 "hold was pushed as usual.")
        # The plan loop seeds this entry at planning's exit 0, under this
        # headline: the run confirms it with a note rather than a second one.
        try:
            eid = find_by_headline(self.slice_dir, "Outstanding actions",
                                   headline)
            if eid is not None:
                by_hand.bring(self, eid, unread)
                if key not in reported:
                    add_note(self.slice_dir, eid, "driver, push check",
                             f"held as planned. {where}")
                    self.log(f"close-out {eid} noted: {headline}")
                    reported.append(key)
                    self._save_state()
                return
        except ReportError as e:
            self.log(f"close-out not searched for the seeded hold ({e})")
        if key in reported:
            return
        self._report(
            "Outstanding actions", headline,
            f"`plan.md`'s `## Push holds` section holds `{root}`: {why}\n\n"
            f"{where}\n\n{unread}",
            consequence="none in this run — the driver took the hold as the "
                        "ruling it is; nothing this repo deploys carries the "
                        "slice until you push it.",
            provenance="witnessed — the driver's push check, against "
                       "`plan.md`'s `## Push holds` section",
            proposal="Push it when the hold lifts.")
        reported.append(key)
        self._save_state()

    def _assert_pushed(self, session: str | None,
                       verdict_path: Path) -> None:
        """Acceptance over: every repo the slice touched is on its
        origin. Where the driver delivers (delivery.py), as it always does in a
        project with `test_phase` off, it knows, and what was committed
        since has another round. Where it left the push to the
        acceptance session, per its procedure doc, this is the check that it
        happened. An unpushed repo nudges that session, capped, then bails:
        the driver never pushes another
        repo's work itself, because a multi-repo slice may need an order only
        the agent running the verification knows. A repo the plan holds is
        neither nudged nor bailed on — `_report_hold` puts it in the
        close-out report and the run carries on.

        A hold is per-slice and exceptional; `push.enabled = false` is the
        project saying its runs never reach origin at all. That one is its
        standing mode, not an outstanding keystroke, so it returns here
        without reporting anything.

        A nudge names the round's `verdict_path`: a commit the push makes
        the session take — a rebase's, a fix's — goes into its `commits`
        there, the only record the doc diff credits it from (AIWF-285)."""
        if (delivery_rounds.by_driver(self) or not self.cfg.test_phase
                or not self._push_on()):
            return
        nudges = 0
        while True:
            unpushed, held = self._push_check()
            if not unpushed:
                # reported only once the rest is pushed, so the entry's
                # "every repo the plan does not hold was pushed" holds
                for root, why in held:
                    self._report_hold(root, why)
                return
            self.log("[acceptance] unpushed work: " + "; ".join(unpushed))
            if nudges >= PUSH_NUDGE_CAP or not session:
                raise Bailout(
                    "unpushed",
                    details="acceptance left this slice's work unpushed"
                            + (f" after {nudges} nudge(s)" if nudges
                               else "; no session to nudge")
                            + " — " + "; ".join(unpushed)
                            + ". Push it (or resolve why it cannot be "
                              "pushed), then resume.")
            nudges += 1
            self._nudge(
                PUSH_NUDGE_PROMPT.format(
                    repos="\n".join(f"- {u}" for u in unpushed),
                    nudge=nudges, cap=PUSH_NUDGE_CAP,
                    verdict_path=verdict_path),
                self.repo_root, session, "[acceptance]", "test-agent")
