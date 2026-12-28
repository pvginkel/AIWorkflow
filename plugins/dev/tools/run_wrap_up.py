#!/usr/bin/env python3
"""The wrap-up, after the slice review and before the docs: the stage from its work list to its
branches landed in the bases, the trees settled after its session, and a resume's way back into
one that a stop cut short.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import over_a_stop
import owed
import put_aside
import run_tail
import slice_commits
import take_back
from close_out_store import ReportError, has_live_entries
from close_out_worklist import owed_before_push, owed_before_test, worklist
from loop_errors import Bailout, WrapUpLeftOut


class RunWrapUp:
    """The wrap-up as `RunLoop` runs it."""

    def _wrap_up_waits(self) -> bool:
        """Whether the close-out report holds anything for the wrap-up: a
        live entry, since what it does first is reconcile the report. A
        report that cannot be read counts as holding one: the stage then
        records that as its soft failure, rather than the run passing it by
        without a word."""
        try:
            return has_live_entries(self.slice_dir)
        except ReportError as e:
            self.log(f"[wrap-up] the close-out report could not be read ({e})")
            return True

    def _wrap_up_branch(self) -> str:
        return f"phase/{self.slice_num}-wrap-up"

    def _wrap_up(self) -> None:
        """The wrap-up, once a run, after the slice review and before the doc
        phase: one `dev:wrap-up` session reconciles the close-out report and
        works through what it holds, its commits on branches of its own
        (`phase/<NNN>-wrap-up`) cut from each base; the driver gates them
        there and fast-forwards the bases, locally, or leaves them out whole.
        run-tail.md § Wrap-up is the contract, and
        `_wrap_up_run` and `_wrap_up_land` its steps.

        **The wrap-up is never a reason to stop a run.** A soft failure — the
        session timed out, wrote no verdict or an invalid one, answered
        `blocked`, left changes uncommitted or committed outside its
        branches, or a gate is red by its commits — and equally any error
        the driver meets on the way (a git call that fails, the spec tree
        off its base, a report that cannot be read, a bug here) ends the stage one
        way (`_wrap_up_leave_out`): no commit of it reaches a base, in any
        repo; the store and the criteria go back to where they stood; one
        event is entered; and the run goes on. What that leaves undecided of
        what is owed before the push, the driver holds (owed.py). No Bailout
        leaves this method but one: a gate's `service_oom_killed` (AIWF-259),
        since a container killed for memory under the wrap-up's gate is the
        operator's to give more, and leaving the commits out over it would
        lose them. An interrupt goes past it, as it does anywhere. Either way
        the state is left as it stood, and the resume starts the stage over
        (`_resume_wrap_up`).

        The record is state.json's `wrap_up`, whose `outcome` says the stage
        is over: `landed`, `left_out`, or `skipped` where the report held no
        live entry."""
        wu = self.state.get("wrap_up")
        wu = wu if isinstance(wu, dict) else {}
        if wu.get("outcome"):
            return
        fresh = {"outcome": None, "reason": None, "session": None,
                 "entries": [], "store": None, "repos": {},
                 "gate_runs": wu.get("gate_runs", 0)}
        if not self._wrap_up_waits():
            self.log("[wrap-up] the close-out report holds no live entry — "
                     "skipped")
            self.state["wrap_up"] = {**fresh, "outcome": "skipped"}
            self._save_state()
            self._finish_unrun("wrap-up")
            return
        self.state["wrap_up"] = fresh
        self.state["run_phase"] = "wrap-up"
        self._save_state()
        self._wrap_up_stage(fresh, {"watch": {}, "guard": {}})

    def _resume_wrap_up(self) -> None:
        """A resume's first work on a wrap-up a stop interrupted, before a
        phase the plan gained can run: one whose gates were green is landed,
        and any other is undone (`_wrap_up_clean_slate`), for the stage to
        start over when the run gets to it. First, so that the phase is cut
        from a base with no wrap-up checked out over it, and its agents read a
        report and criteria with no half of one in them."""
        wu = self.state.get("wrap_up")
        if not isinstance(wu, dict) or wu.get("outcome") or "store" not in wu:
            return
        self._assert_readable()
        if wu.get("green"):
            self.log("[wrap-up] its gates were green when the run stopped — "
                     "it lands")
            ctx: dict = {"watch": {}, "guard": {}}
            for key, info in wu["repos"].items():
                root = Path(key)
                base = self._base_branch(root)
                now = self.git("rev-parse", base, root=root)
                ctx["watch"][key] = {"root": root, "expected": base,
                                     "dirty": self._worktree_dirty(root)}
                # A leave-out undoes the wrap-up's own merge and nothing a
                # hand put on the base while the run stood stopped.
                ctx["guard"][(key, base)] = (
                    info["base"] if now == info["head"] else now)
            self._wrap_up_stage(wu, ctx)
            return
        self._wrap_up_clean_slate(wu)
        self.state["wrap_up"] = {"gate_runs": wu.get("gate_runs", 0)}
        self._save_state()

    def _assert_readable(self) -> None:
        """Stops a resume that would take back what an interrupted wrap-up
        wrote where the report's store or verification.json does not read. A
        hand edit over the stop does that with one comma, and to put the file
        back whole, as a broken one a wrap-up left at its own end is
        (`take_back`), would lose everything written there since."""
        broken = take_back.unreadable(self.slice_dir)
        if broken:
            raise Bailout(
                "protocol_failure",
                details=f"{broken}. An interrupted wrap-up wrote there too, "
                        "and its part cannot be told from what was written "
                        "over the stop until the file reads. Put it right by "
                        "hand, then resume: nothing in it was changed.")

    def _wrap_up_stage(self, wu: dict, ctx: dict) -> None:
        """The stage from where its record `wu` stands to its outcome
        (`_wrap_up` has the rule), then the report rendered and committed.
        `ctx` is what the leave-out needs to undo, filled in as the steps go:
        the branch each tree must stand on after the session (`watch`), and
        every ref no commit of the wrap-up may reach before it lands
        (`guard`)."""
        self._progress_start("wrap-up", 1, run_tail.label("wrap-up"))
        try:
            if not wu.get("green"):
                self._wrap_up_run(wu, ctx)
            self._wrap_up_land(wu)
        except Exception as e:
            if isinstance(e, Bailout) and e.reason == "service_oom_killed":
                self.log("[wrap-up] stopped for the operator, not left out: "
                         "the resume starts the stage over")
                raise
            reason = (e.reason if isinstance(e, WrapUpLeftOut)
                      else e.details if isinstance(e, Bailout)
                      else f"{type(e).__name__}: {e}")
            try:
                self._wrap_up_leave_out(wu, ctx, reason)
            except Exception as e2:
                self.log(f"[wrap-up] the leave-out did not finish "
                         f"({type(e2).__name__}: {e2})")
                if wu.get("outcome") is None:
                    wu["reason"] = wu.get("reason") or reason
                    self._wrap_up_decide(wu, "left_out")
        self._render_report()
        try:
            self._commit_report(f"slice {self.slice_num}: close-out report "
                                "after the wrap-up")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] close-out report not committed ({why})")
        owed.stamp(self)
        self._progress_done()

    def _wrap_up_run(self, wu: dict, ctx: dict) -> None:
        """The stage up to a green gate (`green`), in order; a soft failure
        raises WrapUpLeftOut for `_wrap_up_stage` to end the stage with."""
        label = "[wrap-up]"

        # 1. What it is given to answer for: its work list, and what is owed
        # before the push and Acceptance. The rest of the report it only
        # reconciles.
        try:
            wu["entries"] = list(dict.fromkeys(
                entry["id"] for entry, _ in (
                    *worklist(self.slice_dir),
                    *owed_before_push(self.slice_dir),
                    *owed_before_test(self.slice_dir))))
        except ReportError as e:
            raise WrapUpLeftOut(f"its work list could not be read ({e})") from None
        self._save_state()

        # 2. Where the store and the criteria stood: whatever they hold
        # uncommitted is committed first, so that one commit is what a soft
        # failure takes them back to — with every entry the run's agents
        # appended before the wrap-up in it.
        wu["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the wrap-up",
            also=(self.verification_path,))
        self._save_state()

        # 3. The branches, cut in trees that hold nothing of somebody else's,
        # which the wrap-up would carry into its commits or the driver discard
        # after it. Every base that is this run's alone is guarded
        # (`_unshared_roots`) — held repos too, since the wrap-up may not
        # touch them either — and each tree's post-session branch noted.
        over_a_stop.clear(self)
        branch = self._wrap_up_branch()
        repos = self._wrap_up_repos(self._held_roots())
        for root, base in self._unshared_roots():
            ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                       root=root)
        for root, base in repos:
            ctx["watch"][str(root)] = {"root": root, "expected": base,
                                       "dirty": self._worktree_dirty(root)}
        for root, _ in self._unshared_roots():
            ctx["watch"].setdefault(str(root), {
                "root": root, "expected": self._current_branch(root),
                "dirty": self._worktree_dirty(root)})
        for root, base in repos:
            # one the clean slate could not undo
            put_aside.leave(self, "wrap-up", root, branch, base, None)
            sha = self.git("rev-parse", base, root=root)
            self.git("checkout", "-b", branch, sha, root=root)
            wu["repos"][str(root)] = {"branch": branch, "base": sha,
                                      "head": None}
            self._save_state()
            self.log(f"{label} {branch} cut in {root.name} from {base} "
                     f"({sha[:12]})")

        # 4. The dispatch. The spec tree stands on its base, where the
        # session commits the store, as every agent does.
        verdict_path = self.slice_dir / "wrap_up_result.json"
        try:
            why = self._dispatch_wrap_up(
                self._wrap_up_prompt(repos, branch, verdict_path),
                verdict_path, wu)
        finally:
            # At a stop too: a criterion changed after this is not its own,
            # nor is a commit or an edit in a repo.
            for key, info in wu["repos"].items():
                info["own"] = put_aside.own(self, Path(key), branch,
                                            info["base"])
            self._note_criteria(wu)

        # 5. After the session, whatever its outcome.
        reasons = [r for r in (why, *self._wrap_up_settle(wu, ctx)) if r]
        if reasons:
            raise WrapUpLeftOut("; ".join(reasons))

        # 6. The gate, in every repo it committed to, the primary last.
        # Nothing has moved a base yet, so a red anywhere leaves it all out —
        # the repos already green included.
        carried = self._wrap_up_carried(wu)
        if not carried:
            self.log(f"{label} no commit on any wrap-up branch — nothing to "
                     "gate or land in a code repo")
        for root, base in sorted(repos, key=lambda r: self._is_primary(r[0])):
            if str(root) in carried:
                self._wrap_up_gate(wu, root, branch, base)
        wu["green"] = True
        self._save_state()

    def _unshared_roots(self) -> list[tuple[Path, str]]:
        """The touched repos whose base only this run moves, each with it:
        those a wrap-up's session is held to its branches in. A shared repo is
        every session's. A base there that moved while the session worked, or
        a tree that holds uncommitted work, says nothing of the wrap-up, and
        putting either back would take another session's work."""
        return [(root, base) for root, base in self._touched_roots()
                if not self._works_in_worktree(root)]

    @staticmethod
    def _wrap_up_carried(wu: dict) -> list[str]:
        """The repos whose wrap-up branch holds a commit, by its head as the
        settle read it."""
        return [key for key, info in wu["repos"].items()
                if info["head"] and info["head"] != info["base"]]

    def _wrap_up_land(self, wu: dict) -> None:
        """The gated branches taken into their bases, a fast-forward each,
        locally: the slice's push carries them. Their commits go on record as
        the wrap-up's round (`_base_dispatch`), for the doc phase's diff
        files. A repo that landed before a crash is passed over by the merge
        itself; a failure halfway is put back by the leave-out's guard."""
        made = []
        for key in self._wrap_up_carried(wu):
            root, info = Path(key), wu["repos"][key]
            base = self._base_branch(root)
            shas = self.git("rev-list", "--reverse",
                            f"{info['base']}..{info['head']}",
                            root=root).split()
            self.git("checkout", base, root=root)
            self.git("merge", "--ff-only", info["branch"], root=root)
            made += [{"repo": key, "sha": sha} for sha in shas]
            self.log(f"[wrap-up] {len(shas)} commit(s) of {info['branch']} "
                     f"taken into {base} in {root.name}")
            slice_commits.leave_base(self, root, base)
        if made:
            self._base_dispatch("wrap-up", 1)["commits"] = made
        self._wrap_up_decide(wu, "landed")
        self.announce("wrap-up landed")

    def _wrap_up_decide(self, wu: dict, outcome: str) -> None:
        """The stage's outcome, on disk once the reds its gate met that are
        not its commits' are settled: an entry for one that is nobody's, or
        that is the base's with every base where the full test run was made
        on, which did not leave it red; none for one that run noted; that run
        made again for any other, once a base moved since, or where it had
        left the red's app out."""
        for red in wu.get("base_reds") or ():
            if "flaky" in red or red.get("noted") or not (
                    red.get("moved") or red.get("left_out")):
                self._report_base_red(red)
            else:
                self._owe_full_run(red)
        wu["outcome"] = outcome
        self._save_state()

    def _wrap_up_settle(self, wu: dict, ctx: dict, branch: str | None = None,
                        label: str = "[wrap-up]") -> list[str]:
        """After the session, whatever its outcome: what is uncommitted, its
        own or somebody's who worked there beside it, put aside, the head of
        each wrap-up branch recorded,
        every tree back on the branch the stage expects, and a base that
        moved put back where it stood, its commits on a branch. Returns what
        it found,
        each a soft failure; where it is now is for the stage's report to say
        (`put_aside.untold`). Idempotent — the leave-out runs it again, over
        whatever a later step left half done, and a second pass over a
        settled tree finds nothing.

        A tree that held uncommitted work before the dispatch (a held repo:
        the wrap-up is not dispatched into a dirty repo it branches) is left
        as it is, but where its base is put back: a reset would drop that work.
        The fixes pass
        settles its own `branch` the same way, under its `label`."""
        problems: list[str] = []
        branch = branch or self._wrap_up_branch()
        step = "wrap-up" if branch == self._wrap_up_branch() else "fixes"
        for key, watch in ctx["watch"].items():
            root = watch["root"]
            if not watch["dirty"] and put_aside.tree(self, step, root):
                problems.append(
                    f"it left uncommitted changes in {root.name}, or somebody "
                    "made them there meanwhile (put aside, on "
                    f"{self._current_branch(root)})")
            info = wu["repos"].get(key)
            if info is not None and self.git("branch", "--list", branch,
                                             root=root):
                info["head"] = self.git("rev-parse", branch, root=root)
            if self._current_branch(root) != watch["expected"]:
                put_aside.head(self, step, root)
                self.git("checkout", watch["expected"], root=root)
        for (key, ref), sha in ctx["guard"].items():
            root = Path(key)
            now = self.git("rev-parse", ref, root=root)
            if now == sha:
                continue
            kept = ""
            # its own merge is on the branch, which stays
            if loose := put_aside.over(
                    self, root, sha, now, [branch] if self.git(
                        "branch", "--list", branch, root=root) else ()):
                kept = ", kept on `" + put_aside.keep(
                    self, step, root, loose, now)["branch"] + "`"
            if self._current_branch(root) == ref:
                # an edit from before the session too, which was to stay
                put_aside.tree(self, step, root)
                self.git("reset", "--hard", sha, root=root)
            else:
                self.git("branch", "-f", ref, sha, root=root)
            self.log(f"{label} {ref} in {root.name} was at {now[:12]} — put "
                     f"back to {sha[:12]}")
            problems.append(f"it committed outside its branches ({ref} in "
                            f"{root.name} moved to {now[:12]}{kept})")
        self._save_state()
        return problems

    def _wrap_up_clean_slate(self, wu: dict) -> None:
        """An interrupted wrap-up undone: each tree it left on its branch put
        back on its base, the wrap-up branches deleted, and what it wrote in
        the store and the criteria taken back; what was written there over the
        stop stays (`_wrap_up_restore_store`), and what is in a repo, which no
        verdict says is the session's, is put aside, or its base takes it
        (put_aside.py). Never a failure: what
        cannot be undone is logged, and the stage's own steps meet it
        again."""
        if self._reattach and self._reattach.get("role") == "wrap-up":
            self._drop_reattach()
        branch = self._wrap_up_branch()
        self.log("[wrap-up] the stage starts again from a clean slate")
        for key, info in (wu.get("repos") or {}).items():
            root = Path(key)
            try:
                put_aside.leave(self, "wrap-up", root, branch,
                                self._base_branch(root), info.get("own"),
                                cut=True)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] {root.name} not put back ({why})")
        if wu.get("store"):
            try:
                self._wrap_up_restore_store(wu)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")
        put_aside.report(self)
