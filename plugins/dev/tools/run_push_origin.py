#!/usr/bin/env python3
"""Origin taken before the push: whether the project has it so, each take and each base left on
record by its acceptance round, the wait for the devlock in which it goes on, and what the
round's session is told of it. The take itself is run_origin.py's.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import dataclasses
from pathlib import Path

import kc_environment
from loop_errors import Bailout
from repo_apps import RepoApps
from run_prompts import ORIGIN_TAKEN_HOW
from tail_prompts import (
    TEST_ORIGIN_LEFT,
    TEST_ORIGIN_SWEPT,
    TEST_ORIGIN_SWEPT_IN_PART,
    TEST_ORIGIN_TAKEN,
    TEST_ORIGIN_UNSWEPT,
)


class RunPushOrigin:
    """How `RunLoop` takes a moved origin before a push, and says so."""

    # -- origin taken before the push (AIWF-319) -------------------------------
    #
    # The project's procedure had the test agent rebase what the slice
    # committed onto a moved origin and run the whole gate on the result,
    # under the lease, while the next slice waited: PilotApp slice 094 waited
    # 69 minutes for the lease with another slice's push already on origin,
    # and its own 41-minute gate after the rebase would have fitted inside
    # that wait. So where `[devlock] take_origin` is on, the driver takes
    # origin as a fresh phase's start does, and makes the full test run again
    # over the repos it came into, before it takes the lease, while it waits
    # for it, once it has it, and before each repo's push. Where a session
    # pushes, what the procedure orders under the lease stays the backstop,
    # for an origin that moves after that. Off by default: a project that has
    # not named its migrations would have a collision taken that its test
    # agent mends (`_migrations_on_both`).

    def _takes_origin(self) -> bool:
        """`ProjectConfig.takes_origin`, by `push.enabled` as it stands now
        where the pushes are the driver's own (`_push_on`)."""
        cfg = self.cfg
        if not cfg.test_phase:
            cfg = dataclasses.replace(cfg, push=self._push_on())
        return cfg.takes_origin

    def _test_round(self) -> int:
        """The number the next acceptance round runs under, before
        `_test_phase` draws it: the next, or the one an interrupted round
        banked."""
        pending = self._reattach_round("test-agent", None)
        return (self.state.get("test_rounds", 0) + 1 if pending is None
                else pending)

    def _test_origin(self, round_: int) -> list[dict]:
        """state.json's `test_origin` rows for acceptance round `round_`, in
        the order they were made."""
        return [row for row in self.state.get("test_origin") or []
                if row.get("round") == round_]

    def _take_test_origin(self) -> bool:
        """Fetch each code repo the run works in and take a moved origin into
        its base, every phase of the slice merged on it (`_onto_origin`):
        before a full test run is made (`red_run.full_test_run`), and before
        a push (delivery.py). True where a base moved, whose sweep the caller
        owes. A repo that
        took one is set up again, since origin's commits may have changed
        what it installs, and a sweep red on install state would reach the
        test agent as the slice's.

        Passed over: a repo the plan holds; one whose base has no commit
        origin lacks, which nothing here will push; and one left before on
        the same two commits. A fetch that fails is a log line, and the refs
        the last one left stand. Left for the test agent, with the reason, as
        `_onto_origin` leaves it, and where origin's commits and the slice's
        own both add migrations in one app (`_migrations_on_both`).

        Every take, and every base left, is a row of `test_origin`, on disk
        before the next repo: `round`, `repo`, `base`, `origin` (its commit),
        the `own` and `behind` counts, `how` (`rebased`, `merged` or `left`),
        `head` (the base's commit then) and, for one taken, the `sweep` that
        ran on it (`_run_gate_sweep`), for one left, `why`. Pilot's halt
        stops the run before a repo is touched."""
        round_, held = self._test_round(), self._held_roots()
        taken: list[Path] = []
        for root, base in self._touched_roots():
            if str(root) in held:
                continue
            try:
                self._fetch_origin(root)
            except Bailout as e:
                self.log(f"[origin] not fetched in {root.name}, "
                         "the refs it has stand — "
                         + " ".join(e.details.split())[:300])
            tip = self.git("rev-parse", "--verify", "--quiet",
                           f"refs/remotes/origin/{base}", root=root,
                           check=False)
            line = self._line(root, base)
            if not tip or self.git_ok("merge-base", "--is-ancestor", tip,
                                      line, root=root):
                continue
            own = self.git("rev-list", "--count", f"{tip}..{line}", root=root)
            head = self.git("rev-parse", f"refs/heads/{line}", root=root)
            if own in ("", "0") \
                    or self._origin_refused.get(str(root)) == (tip, head):
                continue
            self._halt_point("before taking origin")
            behind = self.git("rev-list", "--count", f"{line}..{tip}",
                              root=root)
            both = self._migrations_on_both(root, line, tip)
            record, why = (
                self._origin_left(None, root, base, tip, own, behind, both)
                if both else
                self._onto_origin(None, root, base, tip, own, behind))
            row = {"round": round_, "repo": str(root), "base": base,
                   "origin": tip, "own": int(own), "behind": int(behind)}
            if record is None:
                row.update(how="left", head=head, why=why)
                self._origin_refused[str(root)] = (tip, head)
            else:
                row.update(how=record["how"], sweep=None, head=self.git(
                    "rev-parse", f"refs/heads/{line}", root=root))
                taken.append(root)
            rows = self.state.setdefault("test_origin", [])
            if row not in rows:     # a resume leaves the same base again
                rows.append(row)
            self._save_state()
        self._setup_repos(taken)
        return bool(taken)

    def _migrations_on_both(self, root: Path, base: str,
                            tip: str) -> str:
        """Why the test agent is left a base where origin's commits and the
        slice's own both add migrations in one app of the repo, with those of
        such an app alone, empty where they do not: each app numbers its own.
        Read before anything moves, from both sides of the fork. At a phase's
        start the phase's gate owes the project's migration check and its
        writer mends a collision; here the only mend is the project's own
        procedure, which may order the slice's renumbered. Told only by
        `.aiworkflowrc`'s `[migrations]`, which describes the invoking repo:
        a project that names none has its origin taken whatever it brings."""
        if Path(root).resolve() != Path(self.repo_root).resolve() \
                or not self.cfg.migration_paths:
            return ""
        fork = self.git("merge-base", tip, base, root=root)
        theirs, ours = (self._added_migrations(root, f"{fork}..{end}")
                        for end in (tip, base))
        if not theirs or not ours:
            return ""
        apps = RepoApps(kc_environment.load_project_dirs(root), root)
        both = ({app for name in theirs for app in apps.apps_of(name)}
                & {app for name in ours for app in apps.apps_of(name)})
        if not both:
            return ""
        theirs, ours = ([name for name in side
                         if both.intersection(apps.apps_of(name))]
                        for side in (theirs, ours))
        return (f"both sides add migrations, origin {', '.join(theirs)} and "
                f"the slice {', '.join(ours)}")

    def _origin_while_waiting(self) -> bool:
        """The wait for the lease's work (`DevLock.acquire`): a moved origin
        taken, and swept before the polling goes on. True, which ends the
        wait, where that run holds a red: its fixer and its phase need no
        lease, and another slice's hold can last an hour and more."""
        return self._take_test_origin() and not self._full_run_for_push()

    def _test_origin_line(self, round_: int) -> str:
        """Acceptance's `{origin_line}` in round `round_`: the last
        `test_origin` row of each repo, told while it still holds. A base
        taken or put right by hand since, over a stop, is what the agent
        finds."""
        sweep, lines = self.state["gate_sweep"], []
        for root, row in {row["repo"]: row
                          for row in self._test_origin(round_)}.items():
            left = row["how"] == "left"
            if left == self.git_ok("merge-base", "--is-ancestor",
                                   row["origin"], row["base"],
                                   root=Path(root)):
                continue
            facts = {"root": root, "base": row["base"],
                     "behind": row["behind"], "origin": row["origin"][:12]}
            lines.append(
                TEST_ORIGIN_LEFT.format(why=row["why"], **facts) if left else
                TEST_ORIGIN_TAKEN.format(
                    how=ORIGIN_TAKEN_HOW[row["how"]].format(base=row["base"]),
                    swept=(TEST_ORIGIN_UNSWEPT if root not in sweep["commits"]
                           else TEST_ORIGIN_SWEPT_IN_PART
                           if self._kept_rows(sweep, root)
                           else TEST_ORIGIN_SWEPT), **facts))
        return "".join(lines)
