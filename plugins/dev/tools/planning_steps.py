#!/usr/bin/env python3
"""The planning's steps as Pilot shows them: the grounding, which the stage's session runs before
the loop exists, then the writer's passes and the review. The loop keeps them in plan_state.json's
`progress`, each with its clock, its sessions and why it follows the one before, and its `wait`
publishes them; the launch publishes the first list before it hands back (`publish_launch`).
pilot_steps.py has what a step is, pilot_progress.py the publishing.

The grounding is the stage session's own to publish (plan_loop.py's `progress`), so Pilot's tile
shows the planning's steps from its start. That touches no state file and no lock: the grounding's
start waits in the slice's run records (`GROUND_CLOCK`).

One of the classes `PlanLoop` is made of (plan_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import contextlib
from datetime import datetime
from pathlib import Path

import loop_basics
import pilot_progress
import pilot_steps
from loop_basics import _read_json
from run_records import RunRecords, run_records_dir
from step_lists import _append_wait_line

# The label of each of the planning's steps on Pilot's tile, by kind: the
# grounding, which the stage's session publishes before the loop exists
# (`progress`) and the loop seeds done, then the loop's own passes, a round
# from the second on with its number after it.
STEP_LABELS = {"ground": "Plan · ground", "write": "Plan · write",
               "review": "Plan · review"}

# Where the grounding's start waits between the session's `progress --ground
# start` (or `active`) and its `--ground done`, which times the step from it:
# a file of the slice's run records (run_records.run_records_dir), outside the
# spec repo, so the wait dirties no slice folder. The preparer's own start,
# for its entry in plan_debrief.json, is noted apart, in that file
# (debrief.py's `ground`), by the same two calls.
GROUND_CLOCK = "grounding.json"


def launch_steps(before, after) -> list[dict] | None:
    """The list a launch publishes before it hands back (AIWF-200), so that
    a step the loop starts after it stood on the work item's first list:
    a rerun's, from `before`, the state read before the loop was spawned,
    as it stood then — done steps done, a step left active by the stop
    still active, the rest pending; a fresh launch's, from `after`, the
    state the loop seeded, every step not done pending
    (pilot_steps.pending_first), whatever the loop has started since —
    the grounding, done before the loop, stays done. None with no list."""
    held = before.get("progress") if isinstance(before, dict) else None
    if isinstance(held, list) and held:
        return [dict(s) for s in held if isinstance(s, dict)]
    seeded = after.get("progress") if isinstance(after, dict) else None
    if not isinstance(seeded, list) or not seeded:
        return None
    return [dict(s) if s.get("state") == pilot_steps.DONE
            else pilot_steps.pending_first([s])[0]
            for s in seeded if isinstance(s, dict)]


def publish_launch(state_path: Path, log_path: Path, before) -> None:
    """A launch's first publication (`launch_steps`), from the launcher — a
    process of the session's own, with its live Pilot credentials — once
    the loop has started and before the lines hand it back. Best-effort as
    every publication is: no list sends nothing, a send that fails is a
    `[launch]` line in plan_log.txt, and nothing fails the launch."""
    steps = launch_steps(before, _read_json(state_path))
    if steps:
        pilot_progress.publish_steps(
            steps, lambda text: _append_wait_line(log_path, text, "launch"),
            loop=pilot_steps.PLAN)


def ground_clock(slice_dir: Path, state: str, log_line,
                 now: str | None = None) -> int | None:
    """The grounding's clock, kept in the slice's run records
    (GROUND_CLOCK) between the session's `progress` calls: `pending` clears
    a start an earlier grounding left, `active` notes its start, `done`
    answers the whole seconds from that start and clears it. None for a
    `done` with no start known — no `active` before it, or no run records
    to keep one — and for the other two. Bookkeeping: a file that cannot
    be read or written is no start, and a write that fails is one line
    through `log_line`."""
    folder = run_records_dir(slice_dir)
    if folder is None:
        return None
    path = folder / GROUND_CLOCK
    now = now or loop_basics._now_iso()
    if state == pilot_steps.ACTIVE:
        RunRecords(folder, log_line).write(GROUND_CLOCK, {"started": now})
        return None
    held = _read_json(path) if state == pilot_steps.DONE else None
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
    started = held.get("started") if isinstance(held, dict) else None
    try:
        seconds = (datetime.fromisoformat(now)
                   - datetime.fromisoformat(started)).total_seconds()
    except (TypeError, ValueError):
        return None
    return min(max(int(seconds), 0), pilot_steps.DURATION_MAX)


def publish_grounding(slice_dir: Path, state: str, log_line) -> None:
    """One publication of the grounding steps: the grounding in `state`,
    the writer's pass and the review pending, each with its kind in the
    plan, sent to Pilot from this process's own environment
    (pilot_progress.publish_steps). `done` carries the grounding's duration
    from its start (`ground_clock`), and none where no start is known. The
    grounding names no conversation: the preparer runs in the stage's own
    session."""
    plan = pilot_steps.PLAN
    ground = pilot_steps.make_step("ground", STEP_LABELS["ground"],
                                   state, loop=plan)
    duration = ground_clock(slice_dir, state, log_line)
    if duration is not None:
        ground["duration"] = duration
    steps = [ground,
             pilot_steps.make_step("write", STEP_LABELS["write"], loop=plan),
             pilot_steps.make_step("review", STEP_LABELS["review"],
                                   loop=plan)]
    pilot_progress.publish_steps(steps, log_line, loop=plan)


class PlanningSteps:
    """`PlanLoop`'s steps, as Pilot shows them."""

    def _progress(self, edit) -> None:
        """`edit` applied to plan_state.json's `progress` — the steps the
        loop's `wait` publishes to Pilot (pilot_progress) — and saved when it
        changed it."""
        steps = self.state.get("progress")
        if not isinstance(steps, list):
            return
        edited = edit(steps)
        if edited != steps:
            self.state["progress"] = edited
            self._save_state()

    def _progress_start(self, kind: str, round_: int, label: str) -> None:
        """The pass's step active, the one before it done, with the time it
        started for `wait`'s `running` line. A questions or review exit
        leaves it active: the rerun's next pass finishes it. A pass's step
        takes the why waiting in plan_state.json's `why_next` (`_why_next`)
        and carries it from round 2 on: each pass opens a round of its own."""
        code = pilot_steps.step_code(kind, round_)
        label += f" {round_}" if round_ >= 2 else ""
        started = loop_basics._now_iso()
        why = self.state.pop("why_next", None)
        if round_ < 2:
            why = None
        self._progress(
            lambda steps: pilot_steps.start(steps, code, label, started,
                                            why, loop=pilot_steps.PLAN))
        self._save_state()

    def _add_conversation(self, sid: str) -> bool:
        """Session `sid` among the active step's conversations — the pass's,
        from the moment its session is noted (AIWF-188). Whether the list
        changed; the caller saves the state, so the next `wait` publishes
        it."""
        steps = self.state.get("progress")
        if not isinstance(steps, list):
            return False
        edited = pilot_steps.add_conversation(steps, None, sid)
        if edited == steps:
            return False
        self.state["progress"] = edited
        return True

    def _why_next(self, why: str) -> None:
        """`why` as the line the next pass opens with — what ended this one
        unsettled — kept in plan_state.json's `why_next` until that pass's
        step starts (`_progress_start`); the last one set stands."""
        line = pilot_steps.clip_why(why)
        if line is not None:
            self.state["why_next"] = line
            self._save_state()

    def _seed_progress(self) -> list[dict]:
        """The loop's steps as far as they are known, each with its kind in
        the plan (pilot_steps.PLAN): the grounding first, always and done
        — the stage's session grounded the slice before it launched the loop
        (`progress`) — then the writer's pass unless the loop enters at
        review with no pass behind it (a reset re-plan), then the review. A
        state from an older plugin has its first passes done where its
        counts say they ran."""
        state, plan = self.state, pilot_steps.PLAN
        steps = [pilot_steps.make_step("ground", STEP_LABELS["ground"],
                                       pilot_steps.DONE, loop=plan)]
        if not (state["phase"] == "reviewing" and not state["writer_rounds"]):
            steps.append(pilot_steps.make_step(
                "write", STEP_LABELS["write"],
                pilot_steps.DONE if state["writer_rounds"] >= 1
                else pilot_steps.PENDING, loop=plan))
        steps.append(pilot_steps.make_step(
            "review", STEP_LABELS["review"],
            pilot_steps.DONE if state["review_rounds"] >= 1
            else pilot_steps.PENDING, loop=plan))
        return steps

    @staticmethod
    def _bank_killed(steps: list[dict], last_seen: str | None) -> list[dict]:
        """A rerun's list where the loop before it was killed, no exit on
        record: the open stretch its step's clock was left with banked up to
        `last_seen`, that loop's last sign of life, so the time it stood dead
        is not the step's; dropped with no log to tell it. A clean exit
        banked it already. The step stays active, its clock stopped: the
        rerun's next pass finishes it, as after any exit."""
        if last_seen is not None:
            return pilot_steps.bank(steps, last_seen)
        for step in [s for s in steps if isinstance(s, dict)
                     and s.get("state") == pilot_steps.ACTIVE
                     and not s.get("paused") and s.get("started")]:
            steps = pilot_steps.bank(steps, step["started"], step["code"])
        return steps
