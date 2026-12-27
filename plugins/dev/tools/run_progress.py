#!/usr/bin/env python3
"""The steps Pilot shows of a run, as the driver keeps them in state.json's `progress`, or in
the close-out continuation's list during the fixes pass: seeded from the plan, each started,
timed and done, with its conversations, its gate's time and the why of a repeat round.
pilot_steps.py has what is done to such a list, and `wait` publishes it (pilot_progress.py).

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
from datetime import datetime

import loop_basics
import pilot_steps
import run_tail
import step_lists
from plan_phases import DONE_STAMP_RE, Phase, parse_plan
from step_lists import STEP_ASIDE, USAGE_HALT


class RunProgress:
    """`RunLoop`'s steps."""

    def _progress(self, edit) -> None:
        """`edit` applied to state.json's `progress` — the steps `wait`
        publishes to Pilot — or, in the fixes pass, to the close-out
        continuation's (`_steps_key`), and saved when it changed it. A state
        with no list is left as it is: only the seed makes one."""
        steps = self.state.get(self._steps_key)
        if not isinstance(steps, list):
            return
        edited = edit(steps)
        if edited != steps:
            self.state[self._steps_key] = edited
            self._save_state()

    def _progress_start(self, kind: str, round_: int, label: str,
                        phase_id: str | None = None, track: str | None = None,
                        why: str | None = None) -> None:
        """The step of `kind` and round `round_` (of phase `phase_id`)
        active, and the one before it done. It stays active until the next
        start, its phase's merge or its stage's end: a bail, an interrupt or
        a halt leaves it as it stood, so a stopped run's active step says
        where it stopped. It carries the time it started, which `wait`'s
        `running` line counts from; a resume restarts that clock.

        A step started for the first time takes the why waiting for its
        `track` (`_why_next`), else `why`, the caller's own words, and
        carries it from round 2 on. A step started again — a round dispatched
        again under its number — takes none and keeps the why it has."""
        code = pilot_steps.step_code(kind, round_, phase_id)
        started = loop_basics._now_iso()
        steps = self.state.get(self._steps_key)
        steps = steps if isinstance(steps, list) else []
        if pilot_steps.taken(steps, code):
            why = None
        elif track is not None:
            why = self._take_why(track) or why
        if round_ < 2:
            why = None
        self._progress(
            lambda steps: pilot_steps.start(steps, code, label, started,
                                            why))

    def _why_next(self, track: str, why: str) -> None:
        """`why` as the line the next round of `track` opens with — a
        phase's (`P<id>`), the slice review's (`review`), the full test run's
        (`check`) or Acceptance's (`acceptance`) — kept in state.json's
        `why_next` until a step of that track first starts (`_progress_start`).
        Set where a round ends unsettled and the loop goes on to another, or
        stops before it; the last one set stands."""
        line = pilot_steps.clip_why(why)
        if line is None:
            return
        self.state.setdefault("why_next", {})[track] = line
        self._save_state()

    def _take_why(self, track: str) -> str | None:
        """The why waiting for `track`, taken off the state; None where
        none waits."""
        why = (self.state.get("why_next") or {}).pop(track, None)
        if why is not None:
            self._save_state()
        return why

    def _unfinished_ids(self) -> str:
        """The plan's unfinished phases, as a why names them: `P9, P10`."""
        return ", ".join(f"P{p.id}" for p in self._load_plan() if not p.done)

    def _progress_done(self, code: str | None = None) -> None:
        """The active step done, or step `code` alone, where another stands
        paused meanwhile (`_step_aside`)."""
        at = loop_basics._now_iso()
        self._progress(lambda steps: (
            pilot_steps.finish_active(steps, at) if code is None
            else pilot_steps.finish_step(steps, code, at)))

    @contextlib.contextmanager
    def _step_aside(self):
        """The active step's clock stopped while a step of its own runs inside
        it, and running again after: the full test run that Delivery makes for
        origin's commits. A stop in between leaves it paused, for the start of
        its next round to take up (`pilot_steps.start`)."""
        step = pilot_steps.active_step(self.state.get(self._steps_key))
        code = step.get("code") if step else None
        if code is not None:
            at = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.pause(
                steps, at, code, STEP_ASIDE))
        yield
        if code is not None:
            back = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.resume(
                steps, back, code, STEP_ASIDE))

    def _add_conversation(self, sid: str) -> bool:
        """Session `sid` among the active step's conversations — the
        round's, from the moment its session is noted (AIWF-188): the
        writer's, the reviewer's, the test-fixer's inside its gate's code
        step, Acceptance's, the doc phase's, the wrap-up's.
        Whether the list changed; the caller saves the state, so the next
        `wait` publishes it. The fixes pass's session is its step's, in the
        close-out continuation's list (`_steps_key`)."""
        steps = self.state.get(self._steps_key)
        if not isinstance(steps, list):
            return False
        edited = pilot_steps.add_conversation(steps, None, sid)
        if edited == steps:
            return False
        self.state[self._steps_key] = edited
        return True

    def _gate_mark_minutes(self) -> int:
        """The repo's `[progress] gate_mark_minutes`: the config the run
        forced, or, before it has (a resume's first write), the file read
        without the refusal a broken one would be."""
        if self._cfg is not None:
            return self._cfg.gate_mark_minutes
        return step_lists.gate_mark_minutes(self.repo_root)

    @contextlib.contextmanager
    def _gate_clock(self, phase_id: str):
        """A gate run of the driver's own inside phase `phase_id`'s code
        round — its gate, the re-gate after a fix, the measurement's re-gate
        and its runs on the merge base and of failing tests alone — timed on
        the round's step (D3): its start on disk before it runs, so a `wait`
        publishing meanwhile counts it as it runs, and its seconds added to
        the round's at its end, the mark kept on the step once they pass the
        repo's `gate_mark_minutes`. A gate run under any other step (the
        merge's re-gate, in the review's) is no code round's and is not
        timed."""
        step = pilot_steps.active_step(self.state.get(self._steps_key))
        code = step.get("code") if step else None
        if not isinstance(code, str) or not code \
                or pilot_steps.split_code(code)[:2] != (phase_id, "code"):
            yield
            return
        began = loop_basics._now_iso()
        self._progress(lambda steps: pilot_steps.edit_step(
            steps, code, lambda s: pilot_steps.gate_started(s, began)))
        try:
            yield
        finally:
            ended, minutes = loop_basics._now_iso(), self._gate_mark_minutes()
            self._progress(lambda steps: pilot_steps.edit_step(
                steps, code,
                lambda s: pilot_steps.gate_ended(s, ended, minutes)))

    def _finish_unrun(self, *names: str) -> None:
        """Every step of no phase named one of `names` still pending, done
        unrun, with no duration — a seeded sweep or review the run went
        past without taking (a sweep on record that stands, a resume into
        Acceptance), as an unrun wrap-up is."""
        at = loop_basics._now_iso()

        def unrun(step: dict) -> bool:
            code = step.get("code")
            return step.get("state") == pilot_steps.PENDING \
                and isinstance(code, str) and bool(code) \
                and pilot_steps.split_code(code)[0] is None \
                and pilot_steps.split_code(code)[1] in names

        def finish(steps: list[dict]) -> list[dict]:
            for code in [s["code"] for s in steps if unrun(s)]:
                steps = pilot_steps.finish_step(steps, code, at)
            return steps

        self._progress(finish)

    def _log_last_written(self) -> str | None:
        """When log.txt was last written, as ISO text — None with no log."""
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return None
        return datetime.fromtimestamp(mtime).astimezone().isoformat()

    def _restart_clock(self, steps: list[dict],
                       last_seen: str | None) -> list[dict]:
        """A resumed run's list, its clocks running from now: the active
        step's clock restarted, the stretch a killed driver left banked up to
        `last_seen`, where given (`pilot_steps.restart_clock`); a gate
        run it left open ended there too, or dropped with no `last_seen`;
        and a step paused for a session-limit sleep the kill cut short
        running again — the round it paused is dispatched afresh."""
        now = loop_basics._now_iso()
        minutes = self._gate_mark_minutes()
        steps = pilot_steps.restart_clock(steps, now, last_seen)

        def close_gate(step: dict) -> dict:
            if step.get("gate_started") is None \
                    or step.get("state") == pilot_steps.DONE:
                return step
            if last_seen is not None:
                return pilot_steps.gate_ended(step, last_seen, minutes)
            step.pop("gate_started")
            return step

        steps = [close_gate(dict(s)) if isinstance(s, dict) else s
                 for s in steps]
        return pilot_steps.resume(steps, now, reason=USAGE_HALT)

    @staticmethod
    def _plain_title(phase: Phase) -> str:
        """The phase's title without the driver's `✅ DONE <date>` stamp."""
        stamp = DONE_STAMP_RE.search(phase.title)
        return (phase.title[:stamp.start()] if stamp else phase.title).strip()

    def _seed_progress(self, phases: list[Phase]) -> None:
        """The whole list as far as it is known, where the state has none:
        each phase's code step in document order, done where the phase is
        stamped, then the steps after them, which every run takes
        (`run_tail.closing_steps`). A list the state holds is kept as it is,
        but for those steps in a run still in its coding phases, which are the
        ones this driver takes, whatever listed them (`run_tail.ahead`)."""
        if "progress" in self.state:
            return
        steps = []
        for phase in phases:
            steps += pilot_steps.phase_steps(
                phase.id, self._plain_title(phase), phase.done)
        self.state["progress"] = steps + run_tail.closing_steps(
            self.cfg.doc_phase)
        self._save_state()

    def _seed_progress_from_plan(self) -> None:
        """The seed at the run's start, so the first `wait` after a detached
        start finds the list. A plan that cannot be read or parsed here
        seeds nothing: the first load that parses it (`_sync_progress`)
        does."""
        if "progress" in self.state:
            steps = run_tail.ahead(self.state, self.cfg.doc_phase)
            if steps not in (None, self.state["progress"]):
                self.state["progress"] = steps
                self._save_state()
            return
        try:
            phases, errors = parse_plan(self.plan_path.read_text())
        except OSError:
            return
        if not errors:
            self._seed_progress(phases)

    def _sync_progress(self, phases: list[Phase]) -> None:
        """The list against the plan as a load parsed it: seeded if it is
        still absent, the steps of a phase it lacks — one the driver,
        Acceptance or the operator appended — put where the run will take
        them, and every step of a phase stamped done done, which covers the
        merge, the reconcile that stamps a merge already landed, and a
        resume."""
        self._seed_progress(phases)
        order = [p.id for p in phases]
        at = loop_basics._now_iso()

        def sync(steps: list[dict]) -> list[dict]:
            for phase in phases:
                if not pilot_steps.has_phase(steps, phase.id):
                    steps = pilot_steps.insert_phase(
                        steps, phase.id, self._plain_title(phase), order,
                        phase.done)
                if phase.done:
                    steps = pilot_steps.finish_phase(steps, phase.id, at)
            return steps

        self._progress(sync)
