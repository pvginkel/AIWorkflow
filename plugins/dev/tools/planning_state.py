#!/usr/bin/env python3
"""The record of a planning, plan_state.json. It is read or begun at the loop's start, saved at
every change with a whole copy in the slice's run records, and closed with the loop's exit as its
`exit`, which `wait` reads; so it persists across the loop's invocations. A pass that ended is a
row of its history and an entry in the plan's debrief file. The log, plan_log.txt, is here too:
all loop and session output goes to it, and to stdout one line per pass start and the verdict.

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
import json
import os
import sys
from datetime import datetime

import debrief
import loop_basics
import loop_log
import pilot_steps
import project_config
import run_records
from kc_session import _orchestrator_record, _transcript_path
from loop_basics import _now_hms, _read_json
from plan_phases import parse_plan, plan_size
from plugin_install import plugin_version
from run_records import RunRecords, run_records_dir


class PlanningState:
    """`PlanLoop`'s state, its history and its log."""

    def _save_state(self) -> None:
        """plan_state.json, and its whole copy in the run records."""
        self.state["updated_at"] = loop_basics._now_iso()
        tmp = self.state_path.with_suffix(".json.tmp")
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=2)
            f.write("\n")
        os.replace(tmp, self.state_path)
        self._run_records().write("plan_state.json", self.state)

    def _run_records(self) -> RunRecords:
        """The slice's run records (run_records.run_records_dir), opened at
        the loop's first write, which logs where they are kept or that none
        are; a write that fails is logged once."""
        if self._records is None:
            folder = run_records_dir(self.slice_dir)
            self._records = RunRecords(
                folder, lambda line: self.log(
                    f"[records] {line} — the loop goes on, and no later "
                    "failure is logged"))
            self.log(f"[records] run records kept in {folder}" if folder
                     else "[records] no run records kept: the installed "
                          "plugin's data folder cannot be told (no "
                          "installed_plugins.json key for it)")
        return self._records

    def _keep_start_facts(self) -> None:
        """At the loop's start, in the run records: the slice's card and
        title in its slice.json, and the project's file-class rules
        (`run_records.keep_project_rules`). Bookkeeping: it never holds up
        the loop."""
        def say(line: str) -> None:
            self.log(f"[records] {line}")

        try:
            records = self._run_records()
            run_records.keep_slice_facts(records, self.slice_dir,
                                         run_records.slice_card_and_title(self.slice_dir))
            try:
                cfg = project_config.load(self.repo_root)
            except project_config.ConfigError as e:
                say("the project's file-class rules not kept: "
                    + str(e).splitlines()[0])
            else:
                run_records.keep_project_rules(records, cfg)
        except Exception as e:
            say(f"the slice's facts not kept ({type(e).__name__}: {e})")

    def _keep_plan_size(self) -> None:
        """At the loop's clean end, the plan's size in slice.json
        (`plan_phases.plan_size`), over a size an earlier planning wrote."""
        try:
            size = plan_size(self.slice_dir)
            if size:
                run_records.keep_slice_facts(self._run_records(), self.slice_dir,
                                             {"plan": size})
        except Exception as e:
            self.log(f"[records] the plan's size not kept ({type(e).__name__}: {e})")

    def _record_exit(self, code: int) -> None:
        """The loop's exit, on disk as plan_state.json's `exit` — written
        last, whatever the exit: a detached loop's code reaches nobody else,
        and `wait` reads it. Nothing for a run refused before it owned the
        state, and nothing here may mask the exit."""
        if not self._owns_state:
            return
        at = loop_basics._now_iso()
        # The time the loop then stands stopped — a wait on the operator's
        # answers above all — is no time of the step it stopped in: its open
        # stretch is banked here, and the pass after it finishes it from that.
        with contextlib.suppress(Exception):
            if isinstance(self.state.get("progress"), list):
                self.state["progress"] = pilot_steps.bank(
                    self.state["progress"], at)
        self.state["exit"] = {"code": code, "ts": at, **self._exit_facts}
        try:
            self._save_state()
        except OSError as e:
            print(f"warning: the exit record was not written: {e}",
                  file=sys.stderr)

    def _record(self, role: str, round_: int, outcome: str, summary: str,
                session: str | None, duration_s: int,
                dispatch: dict | None = None) -> None:
        """A pass's history row, appended and saved. `ts` is when it ended;
        `dispatch` says when it began (`started_at`), the `model` and
        `effort` it ran on and a writer pass's `kind`; `plugin_version` is
        this process's."""
        dispatch = dispatch or {}
        self.state["history"].append({
            "ts": loop_basics._now_iso(), "role": role, "round": round_,
            "outcome": outcome, "summary": summary, "session": session,
            "transcript": _transcript_path(self.repo_root, session),
            "duration_s": duration_s,
            "started_at": dispatch.get("started_at"),
            "plugin_version": self._plugin_version,
            "model": dispatch.get("model"), "effort": dispatch.get("effort"),
            **({"kind": dispatch["kind"]} if dispatch.get("kind") else {}),
        })
        self._save_state()

    def _debrief(self, role: str, round_: int, duration_s: int,
                 verdict=None) -> None:
        """The pass's entry in the plan's debrief file (debrief.py), under
        the step in `progress` it ran under."""
        debrief.record(self.debrief_path, self.state.get("progress"), role,
                       round_, duration_s, verdict=verdict)

    def _log_last_written(self) -> str | None:
        """When plan_log.txt was last written, as ISO text — None with no
        log."""
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return None
        return datetime.fromtimestamp(mtime).astimezone().isoformat()

    def _emit(self, line: str) -> None:
        if self._log_file is None:
            self._log_file = loop_log.open_log(self.log_path)
        self._log_file.write(line + "\n")
        if self.verbose:
            print(line, flush=True)

    def log(self, msg: str) -> None:
        self._emit(f"[{_now_hms()}] {msg}")

    def announce(self, msg: str) -> None:
        """One terse timestamped stdout line per major transition — the
        caller's window into the loop. Job starts and landings only."""
        print(f"[{_now_hms()}] {msg}", flush=True)

    def _has_phases(self) -> bool:
        """A plan that already parses with phases (a reset re-plan) enters at
        review; a seeded header-only plan enters at writing."""
        try:
            phases, errors = parse_plan(self.plan_path.read_text())
        except OSError:
            return False
        return bool(phases) and not errors

    def _init_state(self) -> None:
        # The old loop's last sign of life, before this one writes a line.
        last_seen = self._log_last_written()
        self.state = _read_json(self.state_path) or {}
        if self.state and self.state.get("exit") is None \
                and isinstance(self.state.get("progress"), list):
            self.state["progress"] = self._bank_killed(self.state["progress"],
                                                       last_seen)
        if not self.state:
            self.state = {
                "slice": self.slice_name,
                "created_at": loop_basics._now_iso(),
                "plugin_version": plugin_version(),
                "orchestrator": _orchestrator_record(),
                "phase": "reviewing" if self._has_phases() else "writing",
                "base": None,
                "writer_rounds": 0,
                "review_rounds": 0,
                "pending_review": None,
                "pending_questions": None,
                "history": [],
            }
        # Kept as it is on a rerun; seeded once, saved below before the
        # start is reported, so the first `wait` finds it.
        if "progress" not in self.state:
            self.state["progress"] = self._seed_progress()
        # This run's driver, over whichever run recorded itself last; the
        # last run's exit cleared, so a `wait` under this run never reads it
        # as this one's end; the plan task kept for the reruns without one.
        self.state["driver"] = dict(self._plan_lock.driver)
        self.state.pop("exit", None)
        if self.step:
            self.state["step"] = self.step
        self._owns_state = True
        self._save_state()
