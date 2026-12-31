#!/usr/bin/env python3
"""The full test run, once the plan's last phase has merged: `kc project lint`, `build` and
`test` for each component of every repo the run touched, but for the apps that one with several
leaves out (run_sweep_apps.py), the greens it takes from the gates before it, and its record.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import kc_environment
import loop_basics
import pilot_steps
import red_run
import run_tail
from failed_tests import failed_tests_path, read_failed_tests
from gate_commands import (
    GATE_OUTCOME_LABELS,
    REPO_GATE_ARGV,
    SWEEP_VERBS,
    _ticked,
    component_gate_argv,
    gate_cmd_key,
    sweep_row_outcome,
)
from plan_rulings import Ruling
from repo_apps import app_of
from run_sweep_merge import AppsAgain


@dataclass
class SweepRun:
    """One full test run (`_run_gate_sweep`): what it goes by, and what it
    holds, repo by repo in the order they ran."""
    n: int
    heads: dict[str, str]           # where every repo stood as it was made
    out_dir: Path
    gates: list                     # the gate rulings
    prev: dict                      # the record before it, empty for none
    results: list[dict] = field(default_factory=list)
    commits: dict[str, str] = field(default_factory=dict)
    trees: dict[str, str] = field(default_factory=dict)
    left_out: list[dict] = field(default_factory=list)  # `_sweep_leaves_out`
    # what it does with the apps of a repo that says what they use, and those
    # that it leaves as an earlier run had them (`_apps_again`)
    again: dict[str, AppsAgain] = field(default_factory=dict)
    kept: list[dict] = field(default_factory=list)
    # the run that a repo's rows are of, where they are kept from another
    since: dict[str, int] = field(default_factory=dict)
    # the repos that hold the files of a component that ran in this one, or of
    # an app that it left out or as it was
    fresh: set[str | None] = field(default_factory=set)

    def stands(self, key: str) -> None:
        """The repo `key` as the record before this one has it."""
        self.commits[key] = self.prev["commits"][key]
        resolved = str(Path(key).resolve())
        if tree := (self.prev.get("trees") or {}).get(resolved):
            self.trees[resolved] = tree
        self.since[resolved] = (self.prev.get("since") or {}).get(
            resolved, self.prev["run"])

    @property
    def outcome(self) -> str:
        """What the run came to: red only on a red row, since one that ran
        nothing is not a failure, and green only on a green one. Where every
        row ran nothing it proved nothing. Where it has no row since it left
        every app out, or as an earlier run had it, there was nothing for it to
        prove."""
        outcomes = {sweep_row_outcome(row) for row in self.results}
        return ("red" if "red" in outcomes
                else "green" if "green" in outcomes
                else "left_out" if (self.left_out or self.kept)
                and not outcomes
                else "nothing_ran")


class RunSweep:
    """`RunLoop`'s full test run."""

    # -- the full test run ----------------------------------------------------
    # Slice 152 reached the end of its phases with a manual known-red ("owed to
    # the doc phase"), the test phase pushed to confirm, and CI failed a build
    # the tree could never pass. The run makes the tree's whole gate state a
    # driver-run fact BEFORE the slice review and the push, so a red is routed
    # (red_run.py) where it costs nothing, never at push time. Once it is green
    # it stands for the run: what is written after it has the gate of its own
    # phase, and only origin's commits, taken in since, have it run again
    # before the push.

    def _sweep_targets(self) -> list[Path]:
        """The repos the full test run covers: every repo in the run's
        `bases` record (spec repo excluded — nothing deploys from it) that
        carries a kc manifest. A repo without one has no deterministic
        gates to run."""
        return [root for root, _ in self._touched_roots()
                if (root / ".kubecoder" / "project.yaml").is_file()]

    def _ensure_gate_sweep(self) -> dict:
        """The full test run on record, made where one is owed
        (`_full_run_owed`). Interrupted in the middle of one there is simply
        no record yet; the next call makes it."""
        if not self._full_run_owed():
            return self.state["gate_sweep"]
        targets = self._sweep_targets()
        return self._run_gate_sweep(targets, self._sweep_heads(targets),
                                    only=self._owed_again_in())

    @staticmethod
    def _sweep_label(n: int) -> str:
        """Sweep `n`'s step as Pilot shows it."""
        return run_tail.label("sweep", n)

    def _sweep_heads(self, targets: list[Path]) -> dict[str, str]:
        """Each sweep target's HEAD, keyed as a sweep record's `commits`
        keys it, and that of each repo that holds the files of a component one
        of them lists (`_held_elsewhere`): its commits move that component's
        suites, manifest of its own or not."""
        repos = [str(root) for root in targets]
        repos += [repo for root in targets
                  for repo in self._held_elsewhere(root).values() if repo]
        return {repo: self.git("rev-parse", "HEAD", root=Path(repo))
                for repo in dict.fromkeys(repos)}

    def _run_in(self, targets: Sequence[Path], only: Collection[str] | None
                ) -> list[tuple[Path, set[str] | None]]:
        """What a full test run, or a gate, runs of `targets` where it is made
        for the repos in `only` alone (None: for every one): each repo with
        those of its components that run, None for all of them. A component
        runs with the repo that holds its files (`_held_elsewhere`), so one of
        a repo that is not in `only` may run by itself, or with the rest of
        its app where the full test run left that out (`_whole_apps`)."""
        out: list[tuple[Path, set[str] | None]] = []
        for root in targets:
            if only is None or str(root) in only:
                out.append((root, None))
            else:
                out.append((root, self._whole_apps(root, {
                    name for name, repo in self._held_elsewhere(root).items()
                    if repo in only})))
        return out

    def _run_gate_sweep(self, targets: list[Path], heads: dict,
                        only: set[str] | None = None,
                        origin: bool = False) -> dict:
        """The sweep, run: its record set as `gate_sweep`, and kept whole in
        the run records as `sweeps/r<run>.json`.

        Given `only`, it runs in those repos alone, and every other repo keeps
        what the record before it says: its rows, the commit they were run on,
        and the run they are of (`since`), `heads` then saying where every
        repo stood as it was made. That is a run made again for
        origin's commits, which came into those repos, or for a red of the
        wrap-up's gate (`_owed_again_in`). A component whose files one of those
        repos holds runs too, whichever repo lists it, and by itself where that
        one is not among them (`_run_in`). Its rows say so as `held`, the repo
        that holds them, which `commits` has as well. What another repo's
        commits do to a suite is not told apart by any green here: one on the
        same tree stands whatever its siblings hold (`_earlier_green`).

        In a repo with several apps it is of those that `_apps_to_run` names,
        each run whole, and the record has the others as `left_out`. In one
        whose project says what they use, a run made again for `origin`'s
        commits is of those they touch (`_apps_again`), and the record has the
        slice's others as `kept`: with the run, the commits and the rows of the
        last one that ran them, which are none of this run's."""
        n = self.state["sweep_runs"] = self.state.get("sweep_runs", 0) + 1
        self._save_state()
        started = loop_basics._now_iso()
        self._progress_start("sweep", n, self._sweep_label(n),
                             track="check", why=self._resweep_why(heads))
        out_dir = self.slice_dir / "sweeps" / f"r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.announce(f"full test run r{n} (lint+build+test, "
                      f"{len(targets)} repo(s))")
        t0 = time.monotonic()
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        sweep = SweepRun(n, heads, out_dir, gates,
                         self.state.get("gate_sweep") or {},
                         again=self._apps_again(targets, only, origin))
        only = self._only_in(targets, only, sweep.again)
        for root, within in self._run_in(targets, only):
            self._sweep_repo(sweep, root, within)
        self._sweep_held_commits(sweep)
        duration_s = int(time.monotonic() - t0)
        outcomes = [sweep_row_outcome(r) for r in sweep.results]
        outcome = sweep.outcome
        self._report_reds_gone(sweep, outcomes)
        self.state["gate_sweep"] = {
            "run": n, "commits": sweep.commits, "outcome": outcome,
            "green": outcome == "green", "ran_at": loop_basics._now_iso(),
            "trees": sweep.trees, "results": sweep.results,
            **({"left_out": sweep.left_out} if sweep.left_out else {}),
            **({"kept": sweep.kept} if sweep.kept else {}),
            **({"since": sweep.since, "heads": heads}
               if only is not None else {}),
        }
        self.state.pop("sweep_dropped", None)
        for row in sweep.results:
            if str(Path(row["repo"]).resolve()) not in sweep.since:
                self._note_selection_red(n, row)
        for row in self.state.get("test_origin") or ():
            if row.get("sweep", 0) is None \
                    and heads.get(row["repo"]) == row["head"]:
                row["sweep"] = n
        self._run_records().write(f"sweeps/r{n}.json",
                                  self.state["gate_sweep"])
        self._close_sweep(sweep, outcomes, outcome, duration_s, started)
        return self.state["gate_sweep"]

    def _sweep_repo(self, sweep: SweepRun, root: Path,
                    within: set[str] | None) -> None:
        """One repo's part of the full test run (`_run_in`): the rows of each
        of its components but those of the apps that are left out or stay as
        they were, or of those in `within`, its other rows and the apps left out
        then as the record before this one has them."""
        away = self._held_elsewhere(root)
        if within is None:
            sweep.commits[str(root)] = sweep.heads[str(root)]
        else:
            within = self._sweep_kept(sweep, root, within)
            if not within:
                return
        # Read every root's manifest here, the invoking repo included:
        # a phase may have registered a component since the run started,
        # and a sweep that skipped it would leave it untested (#746).
        components = kc_environment.load_project_dirs(root)
        # A command a green of this run stands for is not run again
        # (AIWF-142): in the sweep after a red's fix, above all.
        tree = self._tree_now(root)
        if within is None:
            if tree:
                sweep.trees[str(Path(root).resolve())] = tree
            apps = self._again_or_out(sweep, root, components, tree)
            within = {name for name in components if app_of(name) not in apps}
        ran: list[tuple[list[str], str, str]] = []
        for component, component_dir in components.items():
            if component not in within:
                continue
            for verb in SWEEP_VERBS:
                row = self._sweep_row(sweep, root, component, component_dir,
                                      verb, tree, ran)
                if component in away:
                    row["held"] = away[component]
                    sweep.fresh.add(away[component])
                sweep.results.append(row)
        self._note_greens(root, tree, ran, f"sweep r{sweep.n}")

    def _sweep_kept(self, sweep: SweepRun, root: Path,
                    within: set[str]) -> set[str]:
        """What `sweep` takes over of the repo at `root`, which it is not made
        again in: the rows of the record before it but for the components
        `within`, and the apps that it left out or as they were, but for one
        left as it was that has a component in `within`: it runs whole. Returns
        the components that run there, none in a repo that no run took in: its
        first gate is Delivery's."""
        key = str(root)
        if key not in (sweep.prev.get("commits") or {}):
            return set()
        kept = self._left_out_rows(sweep.prev, root)
        apps = {row["app"] for row in kept}
        within = {name for name in within if app_of(name) not in apps}
        sweep.left_out += kept
        for row in self._kept_rows(sweep.prev, root):
            if within.isdisjoint(row["components"]):
                sweep.kept.append(row)
            else:
                within |= set(row["components"])
        sweep.results += [row for row in sweep.prev["results"]
                          if row["repo"] == key
                          and row["component"] not in within]
        sweep.stands(key)
        return within

    def _sweep_row(self, sweep: SweepRun, root: Path, component: str,
                   component_dir: Path, verb: str, tree: str | None,
                   ran: list[tuple[list[str], str, str]]) -> dict:
        """The row of one command, `verb` for `component`: waived by a gate
        ruling, taken from an earlier green on `tree`, or run, and then in
        `ran` too, for `_note_greens`."""
        ruling = (self._covering(sweep.gates, root, component)
                  if verb == "test" else None)
        if ruling is not None:
            return self._waived_row(root, component, ruling)
        argv = ["kc", "project", verb, "--project", component]
        found = self._earlier_green(root, argv, tree)
        if found is not None:
            return self._reused_sweep_row(root, component, verb, found)
        row = self._run_sweep_cmd(root, component, verb, sweep.out_dir,
                                  component_dir)
        ran.append((argv, sweep_row_outcome(row), row.get("log")))
        return row

    @staticmethod
    def _sweep_held_commits(sweep: SweepRun) -> None:
        """The commit of each repo that is swept through another's component
        alone: the one those rows ran on, now or in the run they are kept
        from; and so of one whose app was left out, which is held against
        it, or left as it was, whose own rows' commits its record has."""
        for repo in dict.fromkeys([
                *(row["held"] for row in sweep.results if row.get("held")),
                *(repo for row in sweep.left_out
                  for repo in row.get("held") or ()),
                *(repo for row in sweep.kept for repo in row["commits"])]):
            if repo in sweep.fresh:
                sweep.commits.setdefault(repo, sweep.heads[repo])
            elif repo not in sweep.commits \
                    and repo in (sweep.prev.get("commits") or {}):
                sweep.stands(repo)

    def _report_reds_gone(self, sweep: SweepRun, outcomes: list[str]) -> None:
        """The close-out's word on each red that the wrap-up's gate met and
        this run has green. Green here, it had no work of the slice's behind
        it; red here, the row's own road says whose it is."""
        for red in (self.state.get("gate_sweep") or {}).get("red_since") or ():
            key = (red["repo"], *gate_cmd_key(red["cmd"].split()))
            for row, o in zip(sweep.results, outcomes, strict=True):
                if (row["repo"], row["component"], row["verb"]) == key \
                        and o == "green":
                    self._report_base_red(red,
                                          after=(sweep.n, row.get("reused")))

    def _close_sweep(self, sweep: SweepRun, outcomes: list[str], outcome: str,
                     duration_s: int, started: str) -> None:
        """The run's history row, its debrief, its step's end and its
        announcement."""
        n = sweep.n
        by_repo = self._left_out_by_repo(sweep.left_out)
        left_out = "; ".join(f"{Path(repo).name}'s {', '.join(apps)}"
                             for repo, apps in by_repo.items())
        spared = [*([f"left out: {left_out}"] if left_out else ()),
                  *([self._kept_said(sweep.kept, named=True)]
                    if sweep.kept else ())]
        reds = [self._red_name(r)
                for r, o in zip(sweep.results, outcomes, strict=True)
                if o == "red"]
        reused = {f"{Path(r['repo']).name}/{r['component']} {r['verb']}":
                  r["reused"] for r in sweep.results if r.get("reused")}
        self._record(None, "sweep", n, outcome,
                     self._sweep_summary(reds, outcomes, len(reused))
                     + "".join(f" ({said})" for said in spared),
                     None, duration_s,
                     extra={**({"reused": reused} if reused else {}),
                            **({"left_out": by_repo} if by_repo else {}),
                            **({"kept": self._kept_by_repo(sweep.kept)}
                               if sweep.kept else {})},
                     started_at=started)
        self._debrief("sweep", None, n, duration_s,
                      passed={"green": True, "red": False}.get(outcome))
        self._progress_done(pilot_steps.step_code("sweep", n))
        self.announce(f"full test run r{n} → "
                      + ("RED (" + ", ".join(reds) + ")" if reds
                         else "nothing to run" if sweep.kept
                         and not sweep.results
                         else GATE_OUTCOME_LABELS[outcome].lower())
                      + f" ({duration_s}s)"
                      + "".join(f", {said}" for said in spared))

    @staticmethod
    def _sweep_summary(reds: list[str], outcomes: list[str],
                       reused: int) -> str:
        """The summary on the run's history row: its reds, or how many
        commands it holds, and how many of them did not run here."""
        empty = outcomes.count("nothing_ran")
        waived = outcomes.count("waived")
        unrunnable = outcomes.count("unrunnable")
        summary = "; ".join(reds) or (
            f"{len(outcomes)} command(s)"
            + (f", {empty} of them ran nothing" if empty else ""))
        if waived:
            summary += f" ({waived} waived by ruling)"
        if unrunnable:
            summary += f" ({unrunnable} unrunnable — tool missing)"
        if reused:
            summary += f" ({reused} reused from an earlier run)"
        return summary

    def _note_selection_red(self, n: int, row: dict) -> None:
        """A red `test` row of sweep `n`, in a repo whose phase gates select
        (AIWF-318), logged and kept in the state's `selection_reds`, which
        no later sweep replaces: `sweep`, `repo`, `cmd`, the `tests` it listed
        (null where it left no list), the `gates` of this run that ran that
        suite over a selection, empty where none did, and its `rerun`'s
        outcome, which tells a flake; `fixer` joins them where a test-fixer
        took it (`_fix_sweep_red`). It is what the choice to select is
        judged by: how often a red the phase gates did not run shows first
        here. A row a container's kill cut short is no such red."""
        root = Path(row["repo"])
        if row["verb"] != "test" or sweep_row_outcome(row) != "red" \
                or row.get("killed") or not self._gate_selects(root):
            return
        argv = component_gate_argv(row["component"])
        cmds = {" ".join(argv), " ".join(REPO_GATE_ARGV)}
        repo = str(root.resolve())
        gates = [f"P{h.get('phase')} gate r{h.get('round')}"
                 for h in self.state.get("history") or ()
                 if h.get("role") == "gate"
                 and (over := h.get("selection") or {}).get("repo") == repo
                 and cmds & set(over.get("cmds") or ())]
        tests = read_failed_tests(
            failed_tests_path(Path(row["log"]), row["component"]))
        self.state.setdefault("selection_reds", []).append({
            "sweep": n, "repo": row["repo"], "cmd": " ".join(argv),
            "tests": tests, "gates": gates,
            "rerun": (row.get("rerun") or {}).get("outcome")})
        self.log(f"[full test run] {root.name}/{row['component']} test went red "
                 + ("after phase gates over a selection of it "
                    f"({', '.join(gates)})" if gates
                    else "and no phase gate ran a selection of it")
                 + ": " + (_ticked(tests) if tests else "it listed no tests"))

    def _reused_sweep_row(self, root: Path, component: str, verb: str,
                          found: dict) -> dict:
        """A sweep row an earlier green of this run stands for
        (`_earlier_green`, AIWF-142): not run — its outcome and log those of
        the run it names in `reused`."""
        self.log(f"[full test run] {Path(root).name}/{component} {verb} → not run: "
                 f"{self._earlier_said(found)}")
        return {"repo": str(root), "component": component, "verb": verb,
                "outcome": found["outcome"],
                "green": found["outcome"] == "green", "log": found["log"],
                "duration_s": 0, "reused": found["run"]}

    def _waived_row(self, root: Path, component: str,
                    ruling: Ruling) -> dict:
        """A sweep `test` row a gate ruling covers: not run, recorded with
        the substitute the ruling names — neither green nor red."""
        self.log(f"[full test run] {root.name}/{component} test → WAIVED by plan.md's "
                 f"`## Driver rulings` (substitute: {ruling.substitute_text})")
        self._report_ruling(ruling, "sweep")
        return {"repo": str(root), "component": component, "verb": "test",
                "outcome": "waived", "green": False,
                "substitute": ruling.substitute, "why": ruling.why,
                "log": None, "duration_s": 0}

    def _full_test_run(self) -> bool:
        return red_run.full_test_run(self)
