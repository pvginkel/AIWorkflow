#!/usr/bin/env python3
"""A row of the full test run: its outcome as the plan's rulings leave it, the words a dispatch,
a red phase and the close-out report have of it, and the `Target:` that names it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

from pathlib import Path

import kc_environment
import red_run
import same_red
from close_out_text import _join
from failed_tests import failed_tests_path
from gate_commands import GATE_OUTCOME_LABELS, ROOT_COMPONENT, sweep_row_outcome
from kc_environment import kill_text, killed_label, oom_killed_bailout
from plan_phases import is_repo_path
from plan_rulings import Ruling
from red_measurement import FLAKE_LABELS, _ticked_some, rerun_mark, sweep_measurement
from sweep_prompts import (
    SWEEP_BLOCK,
    SWEEP_EVERY_ROW,
    SWEEP_EVERY_UNMARKED_ROW,
    SWEEP_EVERY_UNRULED_ROW,
    SWEEP_HERE,
    SWEEP_KEPT_NOTE,
    SWEEP_KEPT_ROW,
    SWEEP_LEFT_OUT_NOTE,
    SWEEP_MOVED_LINE,
    SWEEP_NOTED_NOTE,
    SWEEP_REBASE_NOTE,
    SWEEP_RULINGS_NOTE,
    SWEEP_STANCE_KEPT,
    SWEEP_STANCE_LEFT_OUT,
    SWEEP_STANCE_NO_GREEN,
    SWEEP_STANCE_NONE,
    SWEEP_UNRUNNABLE_NOTE,
)


class RunSweepRows:
    """The rows of `RunLoop`'s full test run, read."""

    def _ruled_rows(self, results: list[dict],
                    commits: dict | None = None
                    ) -> list[tuple[str, Ruling | None]]:
        """Each sweep row's effective outcome against the rulings as plan.md
        stands NOW, with the ruling behind it: a red `test` row a gate ruling
        covers is `waived`, any other red row an accept ruling covers is
        `accepted`. Judged at render time because the record outlives the
        rulings — it is reused while no head moves, and the operator may
        rule on a red after the sweep that found it. Given the sweep's
        `commits`, a red `test` row no ruling covers is `noted` where the
        driver noted its suite's red on that commit (`red_run.noted`)."""
        rulings = self._current_rulings()
        gates = [(r, t) for r, t in rulings if r.kind == "gate"]
        out: list[tuple[str, Ruling | None]] = []
        for row in results:
            raw = sweep_row_outcome(row)
            if raw in ("red", "waived") and row["verb"] == "test":
                ruling = self._covering(gates, row["repo"], row["component"])
                if ruling is not None or raw == "waived":
                    out.append(("waived", ruling))
                    continue
            if raw == "red":
                accepts = [(r, t) for r, t in rulings
                           if r.kind == "accept" and r.verb == row["verb"]]
                ruling = self._covering(accepts, row["repo"],
                                        row["component"])
                if ruling is not None:
                    out.append(("accepted", ruling))
                    continue
                if row["verb"] == "test" and red_run.noted(
                        self.state, row, commits) is not None:
                    out.append(("noted", None))
                    continue
            out.append((raw, None))
        return out

    @staticmethod
    def _row_label(row: dict, outcome: str, ruling: Ruling | None,
                   note: dict | None = None) -> str:
        """A row's label in the sweep block. A red row carries its re-run's
        mark — `RED (reproduced)`, `RED (flaky: passed on re-run)` — where
        it has one, under a ruling too; a row recorded before red rows
        re-ran reads plain `RED`. A red row a container's kill cut short
        reads the kill in place of a mark — `RED: postgres OOMKilled at
        512Mi`, `RED: modern-app tool container lost mid-run` (`killed_label`,
        AIWF-259). A `noted` row names the close-out entry its record
        (`note`) asks for the card in."""
        mark = rerun_mark(row)
        killed = row.get("killed")
        red = (killed_label(killed) if killed else
               GATE_OUTCOME_LABELS["red"] + (f" ({mark})" if mark else ""))
        if outcome == "accepted":
            return f"{red}, accepted by ruling ({ruling.why})"
        if outcome == "noted":
            entry = (note or {}).get("entry")
            return f"{red}, noted" + (f" (close-out {entry})" if entry else "")
        if outcome == "red":
            return red
        if outcome == "unrunnable":
            return (f"{GATE_OUTCOME_LABELS[outcome]} — cexec tool "
                    f"`{row.get('tool')}` is not in this environment")
        if outcome != "waived":
            return GATE_OUTCOME_LABELS[outcome] + (
                f" (reused from {row['reused']})" if row.get("reused") else "")
        substitute = (ruling.substitute_text if ruling is not None
                      else row.get("substitute") or "no substitute")
        why = ruling.why if ruling is not None else row.get("why", "")
        ran = ((f" (ran {red})" if killed
                else f" (ran RED, {mark})" if mark else " (ran RED)")
               if sweep_row_outcome(row) == "red" else "")
        return (f"WAIVED by ruling{ran} — substitute: {substitute}"
                + (f" ({why})" if why else ""))

    @staticmethod
    def _red_name(row: dict) -> str:
        """A red sweep row as the sweep's history summary and announce line
        name it, its re-run's short mark beside it: `PilotApp/frontend test
        (flaky)` — or, for a row a container's kill cut short, the kill:
        `PilotApp/frontend test (modern-app tool container lost mid-run)`."""
        killed = row.get("killed")
        mark = ("; ".join(kill_text(k) for k in killed) if killed
                else rerun_mark(row, short=True))
        return (f"{Path(row['repo']).name}/{row['component']} {row['verb']}"
                + (f" ({mark})" if mark else ""))

    def _sweep_block(self, sweep: dict, green_stance: str,
                     pushes: bool = False) -> str:
        """The report as a dispatch carries it — every row with its log
        path, the repos whose base moved since (SWEEP_MOVED_LINE), then the
        stance the caller's dispatch takes on it. A sweep with no green row
        takes the unverified stance, rows or none, but one that has none since
        it left every app out, or as an earlier run had it. No dispatch is
        handed a red row that no ruling covers and nobody noted: the review and
        Acceptance both wait until the full test run holds none
        (red_run.py). `pushes`, where the session it is for makes the slice's
        pushes, and so may rebase."""
        left_out, kept = sweep.get("left_out"), sweep.get("kept") or []
        if not sweep["results"] and not left_out and not kept:
            return SWEEP_BLOCK.format(rows="- (nothing ran)", moved="",
                                      stance=SWEEP_STANCE_NONE)
        commits = sweep["commits"]
        ruled = self._ruled_rows(sweep["results"], commits)
        its = [self._ruled_rows(app["results"], app["commits"])
               for app in kept]
        rows = "\n".join(self._sweep_lines(sweep, ruled, its))
        stance = self._sweep_stance(
            [outcome for outcome, _ in ruled], green_stance,
            None if not kept else [o for rows in its for o, _ in rows])
        if left_out:
            stance += "\n\n" + SWEEP_LEFT_OUT_NOTE
        if kept:
            stance += "\n\n" + SWEEP_KEPT_NOTE
        if pushes and (left_out or kept):
            stance += "\n\n" + SWEEP_REBASE_NOTE
        for o, ruling in (each for rows in (ruled, *its) for each in rows):
            if ruling is not None and o in ("waived", "accepted"):
                self._report_ruling(ruling, "sweep")
        now = self._sweep_heads([Path(repo) for repo in commits])
        gone_on = [Path(repo).name for repo, sha in commits.items()
                   if now[repo] != sha]
        moved = (SWEEP_MOVED_LINE.format(repos=_join(gone_on)) if gone_on
                 else "")
        return SWEEP_BLOCK.format(rows=rows, moved=moved, stance=stance)

    def _sweep_lines(self, sweep: dict, ruled: list[tuple[str, Ruling | None]],
                     its: list[list[tuple[str, Ruling | None]]]) -> list[str]:
        """The report's rows, each under its repo at the commit it ran on:
        its outcome as `ruled` has it (`_ruled_rows`), and its log. Behind
        those of a repo, the apps of it that were left as an earlier run had
        them, each with the run and the commit of its rows and those rows, by
        `its` as the others by `ruled`; then those that were left out."""
        commits, lines = sweep["commits"], []
        left_out, kept = sweep.get("left_out") or [], sweep.get("kept") or []
        through = ({r["held"] for r in sweep["results"] if r.get("held")}
                   | {repo for r in left_out for repo in r.get("held") or ()}
                   | {repo for r in kept for repo in r["commits"]}
                   ) - {r["repo"] for r in (*sweep["results"], *left_out,
                                            *kept)}
        for repo, sha in commits.items():
            if repo in through:     # by another repo's rows, which say so
                continue
            lines.append(f"- {Path(repo).name} @ {sha[:12]}:")
            lines += [self._sweep_line(r, outcome, ruling, commits)
                      for r, (outcome, ruling) in zip(sweep["results"], ruled,
                                                      strict=True)
                      if r["repo"] == repo]
            for app, own in zip(kept, its, strict=True):
                if app["repo"] == repo:
                    lines.append(SWEEP_KEPT_ROW.format(
                        app=app["app"], run=app["run"],
                        commit=app["commits"][repo][:12]))
                    lines += ["  " + self._sweep_line(
                                  r, outcome, ruling, app["commits"])
                              for r, (outcome, ruling) in zip(
                                  app["results"], own, strict=True)]
            lines += [f"  - {r['app']} → left out, not run "
                      f"({', '.join(r['components'])})"
                      for r in left_out if r["repo"] == repo]
        return lines

    def _sweep_line(self, row: dict, outcome: str, ruling: Ruling | None,
                    commits: dict) -> str:
        """One row of the report, `commits` those of its full test run."""
        note = (red_run.noted(self.state, row, commits)
                if outcome == "noted" else None)
        return (f"  - {row['component']} {row['verb']} → "
                f"{self._row_label(row, outcome, ruling, note)}"
                + (f", its files in {Path(row['held']).name} @ "
                   f"{commits.get(row['held'], '?')[:12]}"
                   if row.get("held") else "")
                + (f" — {row['log']}" if row.get("log") else ""))

    @staticmethod
    def _sweep_stance(outcomes: list[str], green_stance: str,
                      kept: list[str] | None = None) -> str:
        """The stance a dispatch takes on the report, by the rows' outcomes as
        the rulings leave them, and what it says of those that are neither
        green nor red. `kept` is the outcomes of the rows of an earlier run
        that an app was left with, None where none was: the stance is on none
        of them, and what is said of such a row holds for them too."""
        ruled_any = any(o in ("waived", "accepted") for o in outcomes)
        every_row = (SWEEP_EVERY_UNMARKED_ROW if "noted" in outcomes
                     else SWEEP_EVERY_UNRULED_ROW if ruled_any
                     else SWEEP_EVERY_ROW).format(
                         here="" if kept is None else SWEEP_HERE)
        said = [green_stance.format(every_row=every_row)
                if "green" in outcomes and "red" not in outcomes
                else SWEEP_STANCE_NO_GREEN
                if ruled_any or "noted" in outcomes
                else SWEEP_STANCE_NONE if outcomes
                else SWEEP_STANCE_LEFT_OUT if kept is None
                else SWEEP_STANCE_KEPT]
        either = {*outcomes, *(kept or ())}
        said += [note for note, of in (
            (SWEEP_RULINGS_NOTE, {"waived", "accepted"}),
            (SWEEP_NOTED_NOTE, {"noted"}),
            (SWEEP_UNRUNNABLE_NOTE, {"unrunnable"})) if either & of]
        return "\n\n".join(said)

    @staticmethod
    def _red_evidence(row: dict) -> list[str]:
        """A red sweep row's logs and kept files, as the test-fixer's
        dispatch, a red phase and the close-out entry list them, with the
        lists of failing tests its runs left; where those tests ran alone,
        those runs' logs too. Of a red of Delivery's: the gate's run, or what
        the project's command wrote of the build."""
        rerun = row.get("rerun") or {}

        def listed(log: str) -> Path:
            return failed_tests_path(Path(log), row["component"])

        build = row.get("build")
        ran = "gate's run" if row.get("delivery") else "full test run"
        lines = [f"- the {ran}: {row.get('log')}"]
        if build:
            lines = [f"- the build of `{build['commit']}`, as the project's "
                     f"command followed it: {row.get('log')}, and what it "
                     f"wrote in {build['dir']}"]
            if build["tests"]:
                lines.append("- the tests it listed as red: "
                             f"{_ticked_some(build['tests'])}, in "
                             f"{failed_tests_path(Path(row['log']), None)}")
            if build.get("stages"):
                lines.append("- the stages it named as failed: "
                             f"{_ticked_some(build['stages'])}")
            lines += [f"- those tests alone here, in `{ran['component']}`, "
                      f"{ran['tests']} passed: {ran['log']}"
                      for ran in build.get("ran") or ()]
        elif row.get("delivery") and listed(row["log"]).is_file():
            lines.append(f"- the tests it listed as red: {listed(row['log'])}")
        alone = rerun.get("alone")

        if not build and (rerun.get("tests") or rerun.get("first")):
            lines.append("- the tests it listed as red: "
                         f"{rerun.get('list') or listed(row['log'])}")
        if alone:
            lines.append("- those tests alone, none red again: "
                         f"{alone['log']}")
        if rerun.get("log") and not (build or {}).get("ran"):
            what = "those tests alone here" if build else "its re-run"
            lines.append(f"- {what} ({rerun_mark(row)}): {rerun['log']}"
                         + (f", its reds in {listed(rerun['log'])}"
                            if rerun.get("reds")
                            or (rerun.get("tests") and not alone) else ""))
        if base := rerun.get("base"):
            lines.append("- the same tests on the commit before the slice, "
                         f"{base['sha']}: {base['log']}, its reds in "
                         f"{listed(base['log'])}")
        if whole := rerun.get("whole_base"):
            reds = listed(whole["log"])
            lines.append("- the whole suite on the commit before the slice, "
                         f"{whole['sha']}: {whole['log']}"
                         + (f", its reds in {reds}" if reds.is_file() else ""))
        kept = [*(row.get("artifacts") or []), *(rerun.get("artifacts") or [])]
        if kept:
            lines.append(f"- copied: {', '.join(kept)}")
        return lines

    def _red_facts(self, row: dict) -> tuple[list[str], str]:
        """A red sweep row as red_run.py writes of it: `_red_evidence`, and
        what the driver's own runs measured (`sweep_measurement`, or what
        Delivery's gate has of its red already), empty where they say
        nothing."""
        return ([self._whose(line) for line in self._red_evidence(row)],
                self._whose(row.get("measured") or (
                    sweep_measurement(red_run.command(row), row)
                    if row["verb"] == "test" else "")))

    def _whose(self, text: str) -> str:
        """What the driver's runs say of a red, in the fixes pass's words
        while it delivers: a red is measured there against the commit its own
        work stands on (`_slice_starts`), and not the one before the slice."""
        if self._pass_repos is None:
            return text
        for said, of_the_pass in (("before the slice", "before the fixes"),
                                  ("the slice's", "the fixes'"),
                                  ("the slice added", "the fixes added")):
            text = text.replace(said, of_the_pass)
        return text

    @staticmethod
    def _noted_labels(row: dict) -> dict:
        return {**FLAKE_LABELS, "repo": Path(row["repo"]).name}

    def _sweep_killed_bail(self, row: dict) -> None:
        """Bail `service_oom_killed` on a sweep row a container's kill cut
        short, the sweep's record dropped with it: the memory the operator
        gives moves no head, and the resume runs the suites again."""
        self._drop_sweep()
        self._save_state()
        raise oom_killed_bailout(
            None, row["killed"],
            f"`{red_run.command(row)}` in {row['repo']}", Path(row["log"]),
            self.repo_root)

    def _row_target(self, row: dict) -> str:
        """A sweep row's component as a plan's `Target:` names it: by its name
        where that resolves to it, else the path of its repo, whose own gate
        holds it. A build's red that no component showed is that of the one
        component that ran its tests here (`same_red.ran_in`), else the whole
        repo's: a phase has one Target, and its gate takes in what it changed
        elsewhere. One of a component whose files another repo holds is that
        repo's."""
        held = row.get("held")
        if ran := same_red.ran_in(row):
            row = {**row, "component": ran}
            held = self._held_elsewhere(Path(row["repo"])).get(ran)
        if held:
            return self._path_target(Path(held).resolve())
        return self._row_name(row)

    def _row_name(self, row: dict, ruled: bool = False) -> str:
        """A sweep row's component by its name, or its repo by its path."""
        root = Path(row["repo"]).resolve()
        named = self._known_target(row["component"] or ROOT_COMPONENT, ruled)
        if named and Path(self._resolve_target(
                named, ruled=ruled).git_root).resolve() == root:
            return named
        return self._path_target(root)

    def _row_ruled(self, row: dict) -> str:
        """A sweep row's component as a ruling names it, that component alone
        (`_ruled_target`)."""
        target = self._row_name(row, ruled=True)
        return (f"{target}:{row['component']}"
                if is_repo_path(target) and row["component"] else target)

    def _fault_target(self, row: dict, named) -> str | None:
        """The Target a test-fixer's verdict on `row` names as the fault's
        (`_known_target`). A component's bare name is that of the repo the
        fixer worked in, where it has one: the primary's of the same name is
        another."""
        text = self._target_text(named)
        if text and text in kc_environment.load_project_dirs(Path(row["repo"])):
            return self._row_target({**row, "component": text})
        return self._known_target(text)
