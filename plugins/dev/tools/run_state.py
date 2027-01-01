#!/usr/bin/env python3
"""What a run keeps on disk of itself: state.json and its history rows, the exit, the run
records' copy of both, a dispatch's debrief, and the log.

state.json is written atomically, and by the driver alone while one runs. A phase's gate logs
and verdicts stand in the slice's `phases/P<id>/`, the slice review's in `review/`. A writer
works from plan.md, never from a copy of it.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
import sys

import debrief
import loop_basics
import loop_log
import over_a_stop
import pilot_steps
from driver_config import MODELS
from loop_basics import _now_hms, _read_json, _write_state
from plan_phases import plan_size
from run_records import (
    RunRecords,
    keep_project_rules,
    keep_slice_facts,
    run_records_dir,
    slice_card_and_title,
)
from step_lists import CLOSE_OUT_STEPS, fixes_ended, fixes_unrun


class RunState:
    """`RunLoop`'s own record."""

    def _save_state(self) -> None:
        """state.json, and its whole copy in the run records."""
        self.state["updated_at"] = loop_basics._now_iso()
        _write_state(self.state_path, self.state)
        self._run_records().write("state.json", self.state)

    def _run_records(self) -> RunRecords:
        """The slice's run records (`run_records_dir`), opened at the run's
        first write, which logs where they are kept or that none are; a
        write that fails is logged once (`RunRecords`)."""
        if self._records is None:
            folder = run_records_dir(self.slice_dir)
            self._records = RunRecords(
                folder, lambda line: self.log(
                    f"[records] {line} — the run goes on, and no later "
                    "failure is logged"))
            self.log(f"[records] run records kept in {folder}" if folder
                     else "[records] no run records kept: the installed "
                          "plugin's data folder cannot be told (no "
                          "installed_plugins.json key for it)")
        return self._records

    def _keep_start_facts(self) -> None:
        """At the run's start, in the run records: the slice's card and
        title in its slice.json, and its plan's size where no plan loop
        wrote it (a plan written before the records kept it); and the
        project's file-class rules (`keep_project_rules`). Bookkeeping: it
        never holds up the run."""
        try:
            records = self._run_records()
            size = plan_size(self.slice_dir,
                             [*(self.state.get("appended_phases") or ()),
                              *self._split_ids()])
            keep_slice_facts(records, self.slice_dir,
                             slice_card_and_title(self.slice_dir),
                             if_absent={"plan": size} if size else None)
            keep_project_rules(records, self.cfg)
        except Exception as e:
            self.log(f"[records] the slice's facts not kept ({type(e).__name__}: {e})")

    def _keep_gate(self, stem: str, row: dict, log_path) -> None:
        """A gate the driver ran, in the run records: its history row — or,
        for the merge base's run, which has none, the measurement's record
        of it — with the log it wrote, as `gates/<stem>_<n>.json`
        (`RunRecords.add`). `stem` says what ran it: `P<id>_gate` for a
        phase's gate, `P<id>_regate` for the measurement's re-gate of a red,
        `P<id>_merge-base` for its run on the merge base, `P<id>_rerun-tree`
        and `P<id>_rerun-base` for its runs of the failing tests alone, else
        the row's role."""
        self._run_records().add("gates", stem, {**row, "log": str(log_path)})

    def _record_exit(self, code: int, extra: dict | None = None) -> None:
        """The run's exit code, on disk — written last, after bailout.json,
        whatever the exit. A detached driver's code reaches nobody else.
        Added to state.json as the run last saved it rather than to memory:
        what the run never saved, a resume must not find either. Nothing is
        written for a fresh run refused before it wrote a
        state.json — that would make the next attempt a --resume — and
        nothing here may mask the exit. `extra` goes in the record beside
        the code: the fixes pass's `pass`, which `wait` reads its end lines
        by."""
        if not self._owns_state:
            return
        state = _read_json(self.state_path)
        if state is None:
            return
        at = loop_basics._now_iso()
        # The time the run then stands stopped — a hand-back's wait on the
        # operator above all — is no time of the step it stopped in: its
        # open stretch is banked here, and a resume's clock runs on from it.
        # A fixes pass banks its own step alone: the close-out's clock is
        # the session's, and runs again from the pass's end.
        fixes = (extra or {}).get("pass") == "fixes"
        for held in (state, self.state):
            with contextlib.suppress(Exception):
                if isinstance(held.get("progress"), list):
                    held["progress"] = pilot_steps.bank(held["progress"],
                                                        at)
            with contextlib.suppress(Exception):
                if fixes and isinstance(held.get(CLOSE_OUT_STEPS), list):
                    held[CLOSE_OUT_STEPS] = fixes_ended(
                        fixes_unrun(held[CLOSE_OUT_STEPS], at), at)
        state["exit"] = self.state["exit"] = {"code": code, "ts": at,
                                              **(extra or {})}
        # One that ended before it had looked knows nothing: what the driver
        # before it took down stands, or that there is none.
        if code and self._looked and "stood" not in state:
            with contextlib.suppress(Exception):
                state["stood"] = self.state["stood"] = over_a_stop.take_down(self)
        for held in (state, self.state) if code == 4 else ():
            asked = self._last_question(held)
            if asked:
                asked.pop("untold", None)   # it is put with this exit
        try:
            _write_state(self.state_path, state)
        except OSError as e:
            print(f"warning: the exit record was not written: {e}",
                  file=sys.stderr)
            return
        self._run_records().write("state.json", state)

    def _phase_state(self, phase_id: str) -> dict:
        defaults = {
            "status": "pending", "stage": None, "branch": None,
            "target": None, "executor_rounds": 0, "gate_fix_rounds": 0,
            "gate_runs": 0,
            "gate_green_commit": None, "gate_green_log": None,
            "gate_cmd": None,
            "gate_projects": None,
            "landed": None, "review_set_start": None,
            "review_set_ambiguous_start": None,
        }
        ps = self.state["phases"].setdefault(phase_id, dict(defaults))
        for key, value in defaults.items():
            ps.setdefault(key, value)
        return ps

    def _record(self, phase: str | None, role: str, round_: int,
                outcome: str, summary: str, session: str | None,
                duration_s: int, transcript: str | None = None,
                extra: dict | None = None, started_at: str | None = None,
                dispatch: dict | None = None) -> dict:
        """A history row, appended and saved, and returned. `ts` is when it
        ended; `started_at` when the round or the driver's own work began —
        a dispatched round's from its `dispatch` (`_round_facts`), which
        also gives the `model` and `effort` it ran on and, where it has
        one, its `kind` or its slice review's `cycle_round`. A row no agent produced
        has a null model and effort. `plugin_version` is this process's."""
        dispatch = dispatch or {}
        row = {
            "ts": loop_basics._now_iso(), "phase": phase, "role": role, "round": round_,
            "outcome": outcome, "summary": summary, "session": session,
            "transcript": transcript, "duration_s": duration_s,
            "started_at": started_at or dispatch.get("started_at"),
            "plugin_version": self._plugin_version,
            "model": dispatch.get("model"), "effort": dispatch.get("effort"),
            **{key: dispatch[key] for key in ("kind", "cycle_round")
               if dispatch.get(key)},
            **(extra or {}),
        }
        self.state["history"].append(row)
        self._save_state()
        return row

    @staticmethod
    def _round_facts(role: str, kind: str | None = None,
                     record: dict | None = None,
                     cycle: int | None = None) -> dict:
        """What a dispatched round's history row and in-flight record say of
        its dispatch: `started_at` (None until its first session starts),
        the `model` and `effort` MODELS gives the role, and its `kind`
        or `cycle_round` where it has one. A reattached round's
        `record` — the in-flight record the interrupted round left — wins
        for every one it holds: the round began, and was dispatched,
        there."""
        model, effort = MODELS[role]
        facts = {"started_at": None, "model": model, "effort": effort}
        facts.update({k: v for k, v in (("kind", kind),
                                        ("cycle_round", cycle)) if v})
        for key in ("started_at", "model", "effort", "kind", "cycle_round"):
            if (record or {}).get(key) is not None:
                facts[key] = record[key]
        return facts

    def _debrief(self, role: str, phase: str | None, round_: int,
                 duration_s: int, verdict=None,
                 passed: bool | None = None) -> None:
        """The dispatch's entry in the run's debrief file (debrief.py), under
        the step it ran under: in `progress`, or the fixes pass's in the
        close-out continuation's list."""
        debrief.record(self.debrief_path, self.state.get(self._steps_key),
                       role, round_, duration_s, phase, verdict=verdict,
                       passed=passed)

    def _emit(self, line: str) -> None:
        """All driver/session output lands in <slice>/log.txt; stdout echoes
        it only under --verbose (the log must never flood a caller's
        context)."""
        if self._log_file is None:
            self._log_file = loop_log.open_log(self.log_path)
        self._log_file.write(line + "\n")
        if self.verbose:
            print(line, flush=True)

    def log(self, msg: str) -> None:
        self._emit(f"[{_now_hms()}] {msg}")

    def announce(self, msg: str) -> None:
        """One terse timestamped stdout line per major transition — the
        caller's window into a run that otherwise reports only into
        log.txt. Every line lands in the watching session's context: job
        starts and landings only, never detail."""
        print(f"[{_now_hms()}] {msg}", flush=True)
