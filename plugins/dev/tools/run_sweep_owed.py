#!/usr/bin/env python3
"""Whether the full test run has to be made, or made again: for a red that was seen to, for
origin's commits taken in since, which stand on its record, for a waiver withdrawn, for an app
that it left out and the plan names by now, or for a red of an app that a merge left as it was and
that no ruling covers any more; in which repos, and why.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from collections.abc import Callable
from pathlib import Path

import delivery_repos
import red_run
import slice_commits
from close_out_text import _join
from gate_commands import gate_cmd_key, sweep_row_outcome


class RunSweepOwed:
    """What `RunLoop` owes a full test run for."""

    def _owed_again_in(self) -> set[str] | None:
        """The repos a full test run that holds a red is made again in, None
        for every one. One made for origin's commits ran in the repos they
        came into alone (`_full_run_for_push`), and so does the run after its
        red is seen to: there, in a repo origin has come into since, and in
        any whose own rows are red. One made for a red the wrap-up's gate met
        (`_owe_full_run`) runs in that red's repo and in each that moved since
        the run before it, the only ones it could tell anything new of; and
        one made for an app that the plan names by now (`_asked_since`), over
        a run with nothing red, in that app's repo. The others' rows stand as
        they did."""
        sweep = self.state.get("gate_sweep") or {}
        if self._unruled_waivers(sweep):
            return None
        asked = self._asked_since()
        if reds := sweep.get("red_since"):
            again = {red["repo"] for red in reds} | set(
                self._moved_since_sweep(
                    self._sweep_heads(self._sweep_targets())))
        elif "since" in sweep:
            again = {repo for repo in sweep["commits"]
                     if str(Path(repo).resolve()) not in sweep["since"]}
        elif asked and not self._sweep_unsettled(sweep):
            again = set()
        else:
            return None
        return (again | asked | set(sweep.get("origin_since") or ())
                | {red_run.home(row) for row in self._sweep_reds(sweep)})

    def _moved_since_sweep(self, heads: dict[str, str]) -> list[str]:
        """The repos of `heads` that stood elsewhere as the full test run on
        record was made, one it never swept among them."""
        sweep = self.state.get("gate_sweep") or {}
        was = sweep.get("heads") or sweep.get("commits") or {}
        return [repo for repo, sha in heads.items() if was.get(repo) != sha]

    def _full_run_owed(self) -> bool:
        """Whether the full test run has to be made: none is on record, or a
        waiver it took was withdrawn, or it holds a red (`_sweep_reds`) and
        something was done about it — a swept repo's HEAD moved since it was
        made (`heads`: a repo it kept the rows of had moved before), but for
        another session's commit in a shared repo that has no red of it, or a red
        phase it had appended merged, which may have changed nothing. A run
        that holds no red stands, whatever moved since (tail redesign §2.2):
        re-running it for every commit had the suites run whole some five
        times a slice. One in which nothing ran is no green run and stands for
        nothing: it is made again once a HEAD moved, in case something runs
        now; one that left every app out had nothing to run, and stands. And
        one is made again for a red the wrap-up's gate met once a
        base had moved since it (`_owe_full_run`), for an app it left out
        that the plan names by now (`_asked_since`), and for a red that a
        ruling no longer covers in an app that a merge left as it was
        (`_kept_open`)."""
        sweep = self.state.get("gate_sweep")
        if not sweep or self._unruled_waivers(sweep) \
                or sweep.get("red_since") or self._asked_since() \
                or self._kept_open(sweep):
            return True
        reds = {repo for row in self._sweep_reds(sweep)
                for repo in (row["repo"], red_run.home(row))}
        if not self._sweep_unsettled(sweep):
            return False
        moved = self._moved_since_sweep(self._sweep_heads(
            self._sweep_targets()))
        return red_run.spent(self.state, sweep["run"]) or any(
            repo in reds or not reds or not self._is_shared(Path(repo))
            for repo in moved)

    def _sweep_unsettled(self, sweep: dict) -> bool:
        """Whether a full test run stands for nothing once a repo moved: it
        holds a red, or nothing in it ran."""
        return bool(self._sweep_reds(sweep)) \
            or sweep.get("outcome") == "nothing_ran"

    def _sweep_reds(self, sweep: dict) -> list[dict]:
        """The rows of a full test run still red as the plan's rulings and the
        noted reds leave them now (`_ruled_rows`), those of an app that a merge
        left as it was among them, each on the commit it ran on."""
        return [row for rows, commits in self._rows_on_record(sweep)
                for row, (outcome, _) in zip(
                    rows, self._ruled_rows(rows, commits), strict=True)
                if outcome == "red"]

    def _note_origin(self, root: Path) -> bool:
        """Origin's commits about to be taken into the base of `root`, on the
        full test run's record (`origin_since`): that run did not have them,
        so it is made again before the push (`_full_run_for_push`). So it is
        for a repo the run never swept, which a later phase was the first to
        touch. On disk before the base moves, since a stop between the two
        would lose it and send origin's commits out untested; a base git then
        did not move is taken off (`_forget_origin`). True where this put it
        there."""
        sweep = self.state.get("gate_sweep")
        if not sweep:
            return False
        here = Path(root).resolve()
        repo = next((str(touched) for touched, _ in self._touched_roots()
                     if Path(touched).resolve() == here), None)
        if repo is None or repo in sweep.get("origin_since", ()):
            return False
        sweep.setdefault("origin_since", []).append(repo)
        self._save_state()
        return True

    def _note_origin_come(self, root: Path, base: str) -> None:
        """Origin's commits that the base of `root` holds, that the full test
        run did not have and that nobody of this run put there, on that run's
        record (`_note_origin`): somebody brought the base onto a moved origin
        by hand, an operator over a stop or a session that delivers. What
        origin has of the base is the slice's own by the driver's pushes, by
        what the driver saw unpushed there (`delivery_repos.note`), by what was
        pushed out of this checkout and by what its phases and sessions
        reported (slice_commits.py), and anything else is origin's.

        Not in a repo that sessions share, where other sessions' commits come
        and go the whole time: the gate takes what changed there."""
        ran_on = ((self.state.get("gate_sweep") or {}).get("commits")
                  or {}).get(str(root))
        if not ran_on or self._is_shared(root):
            return
        fork = self.git("merge-base", f"refs/remotes/origin/{base}", base,
                        root=root, check=False)
        if not fork or self.git_ok("merge-base", "--is-ancestor", fork, ran_on,
                                   root=root):
            return
        seen = [sha for sha in (ran_on, *delivery_repos.seen(self, root))
                if self.git_ok("cat-file", "-e", f"{sha}^{{commit}}",
                               root=root)]
        came = set(self.git("rev-list", "--no-merges", fork, "--not", *seen,
                            root=root).split()) \
            - slice_commits.sent(self, root, base)
        came -= slice_commits.mine(self, root, came)
        if came and self._note_origin(root):
            self.log(f"[origin] {base} in {root.name} holds {len(came)} "
                     f"commit(s) of origin/{base}'s that the full test run did "
                     "not have and the driver did not take in: it is made "
                     "again there before the push")

    def _forget_origin(self, root: Path) -> None:
        """`root` off the record `_note_origin` just put it on."""
        sweep = self.state["gate_sweep"]
        since = [repo for repo in sweep.pop("origin_since")
                 if Path(repo).resolve() != Path(root).resolve()]
        if since:
            sweep["origin_since"] = since
        self._save_state()

    def _resweep_why(self, heads: dict) -> str | None:
        """The loop's own words for a sweep run again that no red says why of:
        what the wrap-up's gate met red since the recorded sweep, the repos
        origin was taken in, the apps the plan names since, the repos that
        moved, or the waiver withdrawn since it. None with no sweep on
        record."""
        prev = self.state.get("gate_sweep")
        if not prev:
            return None
        if reds := prev.get("red_since"):
            names = [f"{name} {verb}" for name, verb in
                     map(self._base_red_name, reds)]
            return (f"The wrap-up's gate met {_join(names)} red without the "
                    "wrap-up's commits, "
                    + ("in an app that " if any(red.get("left_out")
                                                for red in reds)
                       else "on bases ")
                    + f"full test run {prev.get('run')} never ran on")
        if took := prev.get("origin_since"):
            return ("Origin was taken in "
                    f"{', '.join(Path(repo).name for repo in took)} since "
                    f"full test run {prev.get('run')}")
        if self._asked_since():
            return ("The plan has an app run that full test run "
                    f"{prev.get('run')} left out")
        if self._kept_open(prev) and not self._unruled_waivers(prev):
            return ("No ruling covers a red any more in an app that full test "
                    f"run {prev.get('run')} left as it was")
        moved = [Path(repo).name for repo in self._moved_since_sweep(heads)]
        if moved:
            return (f"The tree moved in {', '.join(moved)} since full test run "
                    f"{prev.get('run')}")
        return f"A gate ruling full test run {prev.get('run')} waived was withdrawn"

    def _unruled_waivers(self, sweep: dict) -> bool:
        """Whether the record holds a WAIVED row no gate ruling covers any
        more — the operator withdrew it, so that suite is owed a run."""
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        return any(sweep_row_outcome(row) == "waived"
                   and self._covering(gates, row["repo"],
                                      row["component"]) is None
                   for rows, _ in self._rows_on_record(sweep) for row in rows)

    def _full_run_for_push(self) -> bool:
        """The full test run as the push needs it: made again in each repo
        origin's commits came into since (`_note_origin`), by the driver's
        take or at the start of a phase, and for a repo with no manifest that
        holds another's component, that component's suites; and for each app
        that it left out and the plan names by now. Where a project says what
        its apps use, it is of those that origin's commits touch
        (`_apps_again`). Every other repo's rows stand: what
        the slice wrote there since has the gates it was merged through and
        Delivery's, and PilotDeploy's origin moves with every green build of
        PilotApp's, whose suites have nothing to say of it. True where the run
        stands; False where it holds a red, which the loop's next pass routes
        (`_full_test_run`), a resume's first one included: `run_phase` says
        `sweep` until then."""
        sweep = (self._sweep_aside(self._ensure_gate_sweep)
                 if self._asked_since() else self._ensure_gate_sweep())
        targets = self._sweep_targets()
        heads = self._sweep_heads(targets) if sweep.get("origin_since") else {}
        came = set(sweep.get("origin_since") or ()) & heads.keys()
        if came:
            sweep = self._sweep_aside(
                lambda: self._run_gate_sweep(targets, heads, only=came,
                                             origin=True))
        return not self._sweep_reds(sweep)

    def _sweep_aside(self, made: Callable[[], dict]) -> dict:
        """The full test run that `made` makes inside another step, under one
        of its own. `run_phase` says `sweep` meanwhile, and goes on saying so
        where the run holds a red."""
        at = self.state.get("run_phase")
        self.state["run_phase"] = "sweep"
        with self._step_aside():
            sweep = made()
        if not self._sweep_reds(sweep):
            self.state["run_phase"] = at
            self._save_state()
        return sweep

    def _owe_full_run(self, red: dict) -> None:
        """A red of the base's once a base has moved since the full test run,
        the red's own or another's its suite reads: the slice's own later
        phase can have made it, and nothing has run the
        suites whole on those trees. Or one in an app that the run left out,
        which nothing has run at all. So it goes on that run's record
        (`red_since`), which has the run made again, on the base as the
        wrap-up leaves it, before the docs are written, and what that run
        finds is routed as any red of it is (red_run.py)."""
        since = (self.state.get("gate_sweep") or {}).setdefault(
            "red_since", [])
        if red not in since:
            since.append(red)
            name, verb = self._base_red_name(red)
            self.log(f"[wrap-up] {name}'s {verb} is red on {red['head'][:12]},"
                     + (" in an app that the full test run left out"
                        if red.get("left_out") else " with "
                        + _join([Path(repo).name for repo in red["moved"]])
                        + " not as the full test run had it")
                     + " — the run is made again before the docs")

    @staticmethod
    def _base_red_name(red: dict) -> tuple[str, str]:
        """(`<Repo>/<component>`, the verb) of a `base_reds` record."""
        component, verb = gate_cmd_key(red["cmd"].split())
        return f"{Path(red['repo']).name}/{component}", verb
