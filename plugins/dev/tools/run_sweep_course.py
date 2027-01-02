#!/usr/bin/env python3
"""A full test run under way: what it holds, its commands, each run after a look for Pilot's
halt and its green noted before the next, and how one that the halt stopped goes on.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import time
from dataclasses import dataclass, field
from pathlib import Path

import same_red
from gate_commands import GATE_OUTCOME_LABELS, sweep_row_outcome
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
    started_at: str                 # before the halt, where one stopped it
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
    # where Pilot's halt stopped it, empty where none did (`_sweep_taken_up`)
    halted: dict = field(default_factory=dict)
    began: float = field(default_factory=time.monotonic)
    # the rows of the commands that it ran itself, before that halt too
    ran: list[dict] = field(default_factory=list)
    # the tree of the repo it is in, as its last command there left it
    tree: str | None = None

    def stands(self, key: str) -> None:
        """The repo `key` as the record before this one has it."""
        self.commits[key] = self.prev["commits"][key]
        resolved = str(Path(key).resolve())
        if tree := (self.prev.get("trees") or {}).get(resolved):
            self.trees[resolved] = tree
        self.since[resolved] = (self.prev.get("since") or {}).get(
            resolved, self.prev["run"])

    @property
    def name(self) -> str:
        """The run as its greens name it (`gate_greens`)."""
        return f"sweep r{self.n}"

    @property
    def spent_s(self) -> float:
        """The seconds it has run, those before the halt among them."""
        return round(self.halted.get("spent_s", 0)
                     + time.monotonic() - self.began, 3)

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


class RunSweepCourse:
    """`RunLoop`'s full test run under way."""

    # -- Pilot's halt ----------------------------------------------------------
    #
    # Pilot paused PilotApp's slice 089 while a test-fixer worked (AIWF-443),
    # and the run went on into the next full test run, 20 minutes to two and a
    # half hours long there. It was interrupted by hand, which left test
    # databases behind and lost what the run had found.

    def _halt_sweep(self, sweep: SweepRun) -> None:
        """Pilot's halt stopped `sweep` before one of its commands: what it
        goes on with is kept as `sweep_halted`. That is its number, `run`; the
        `heads` of its repos; `started_at`; `spent_s`, the time it ran; and the
        `rows` of the commands it ran."""
        self.state["sweep_halted"] = {
            "run": sweep.n, "heads": sweep.heads,
            "started_at": sweep.started_at, "spent_s": sweep.spent_s,
            "rows": sweep.ran}
        self._save_state()

    def _sweep_taken_up(self, heads: dict[str, str]) -> dict:
        """What the full test run about to be made goes on with, off the
        record: one that Pilot's halt stopped, under the number it had, while
        no repo moved. Empty where there is none, and the run is a new one.
        Once a repo moved it is that too: a red may have been seen to, as over
        a run that is done (`_full_run_owed`), and the greens that still stand
        are taken as any are. So it is after any other stop, which keeps the
        greens alone: whoever resumes may have put right what a red came
        from."""
        halted = self.state.pop("sweep_halted", None) or {}
        return halted if halted.get("heads") == heads else {}

    def _halted_results_stand(self) -> bool:
        """Whether Pilot's halt stopped a full test run that has results in a
        repo that did not move since. Origin is not taken before that run goes
        on, which would leave nothing of them: it comes in before the push,
        like what reaches origin while a run is made."""
        halted = self.state.get("sweep_halted")
        if not halted:
            return False
        heads = self._sweep_heads(self._sweep_targets())
        return any(heads.get(row["repo"]) == halted["heads"].get(row["repo"])
                   for row in halted["rows"])

    # -- its commands ----------------------------------------------------------

    def _row_before_halt(self, sweep: SweepRun, root: Path, component: str,
                         verb: str, green: dict | None) -> dict | None:
        """The row of a command that `sweep` ran before Pilot's halt, where it
        stands: a red one, and one whose green is the `green` that stands for
        the command now (`_earlier_green`). None for any other, which runs."""
        key = (str(root), component, verb)
        row = next((row for row in sweep.halted.get("rows") or ()
                    if same_red.key(row) == key), None)
        if row is None or not (sweep_row_outcome(row) == "red"
                               or (green or {}).get("run") == sweep.name):
            return None
        self.log(f"[full test run] {root.name}/{component} {verb} → not run "
                 f"again: {GATE_OUTCOME_LABELS[sweep_row_outcome(row)]} "
                 "before the halt")
        sweep.ran.append(row)
        return row

    def _run_in_sweep(self, sweep: SweepRun, root: Path, component: str,
                      component_dir: Path, argv: list[str]) -> dict:
        """The row of the command `argv`, run, unless Pilot's halt stops the
        run before it. Its green is on record before the next command, for
        whatever stops the run there (`_note_greens`). That goes by the tree
        the command began on, which is the one the command before it left, so
        a suite that changes the tree costs no other its green."""
        verb = argv[2]
        self._halt_point(f"in full test run r{sweep.n}, before "
                         f"{root.name}/{component} {verb}")
        row = self._run_sweep_cmd(root, component, verb, sweep.out_dir,
                                  component_dir)
        sweep.ran.append(row)
        began, sweep.tree = sweep.tree, self._tree_now(root)
        self._note_greens(
            root, began, [(argv, sweep_row_outcome(row), row.get("log"))],
            sweep.name, ended=sweep.tree)
        return row
