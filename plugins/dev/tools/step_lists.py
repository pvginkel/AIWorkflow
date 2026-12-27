#!/usr/bin/env python3
"""The lists of steps a loop's launch, its `wait` and the close-out's `progress` publish to
Pilot, and why a round of a step repeats. Stdlib only.
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import loop_basics
import loop_locks
import pilot_progress
import pilot_steps
import project_config
from loop_basics import _now_hms, _read_json, _write_state
from loop_errors import Bailout
from review_funding import counts_blocking
from run_records import RunRecords, run_records_dir

# ---------------------------------------------------------------------------
# The step lists Pilot shows — the close-out continuation's, which are none of
# the run's own, and the marks both lists carry (pilot_steps.py).
# ---------------------------------------------------------------------------

# The close-out continuation's steps on its own work item's tile (D2):
# state.json's CLOSE_OUT_STEPS, never the run's `progress` — the close-out's
# own step, which the continuation's session publishes (`progress
# --close-out`), and the fixes pass's, whose clock runs while the close-out's
# stands paused for FIXES_PAUSE.
CLOSE_OUT_STEPS = "close_out_progress"
CLOSE_OUT_STEP = pilot_steps.step_code("close-out")
CLOSE_OUT_LABEL = "Close-out"
FIXES_PAUSE = "fixes"
FIXES_STEP = pilot_steps.step_code("fixes")
# Why a step's clock stands paused through the session-limit sleep
# (`_wait_out_session_limit`), which a resume lifts as well.
USAGE_HALT = "usage halt"
# And while a step that runs inside it has the clock (`_step_aside`).
STEP_ASIDE = "step aside"
FIXES_LABEL = "Fixes"
# The value of a stage session's `progress` call (run_loop's `--close-out`,
# plan_loop's `--ground`) that lists its step and starts it in one call: two
# publications, the step `pending`, then begun. Pilot counts a step as
# listed ahead only where it stood on the list pending when a later call
# began it, so the pending one has to reach Pilot first, as its own send;
# no wait between them is needed.
PROGRESS_START = "start"

# A repeat round's why (pilot_steps): what ended the round before
# unsettled, on the step that opens the round. The words are the role's
# where one ruled — a reviewer's findings, the test agent's line — and the
# loop's own where none did.
QUESTION_WHY = "Follows the operator's answer to the question the run stopped on"
ACTION_WHY = "Follows what was pasted back on the action the run stopped on"

# The track a stop with no phase leaves its why for, by the stage it stopped
# in: the slice review, the full test run or Acceptance.
BAIL_TRACKS = {"review": "review", "sweep": "check",
               "acceptance": "acceptance"}


def review_why(verdict: dict, funded: Sequence[str] = ()) -> str:
    """The why of the review after the fix phases a review funds: the
    one-line summaries of the findings they are funded for (`funded`), or of
    every finding tagged blocking where it names none, in the review's
    order; else the loop's words for the review's outcome."""
    lines = [str(f.get("summary") or "").strip().rstrip(".")
             for f in verdict.get("findings") or []
             if isinstance(f, dict)
             and (str(f.get("id")) in funded if funded
                  else counts_blocking(f))]
    lines = [line for line in lines if line]
    if lines:
        return "; ".join(lines)
    return ("The reviewer found critical problems"
            if verdict.get("outcome") == "critical"
            else "The reviewer found blocking issues")


def resume_why(bail: "Bailout") -> str:
    """The why of the round a resume starts after a stop: what was pasted
    back on a run's action, the operator's answer it follows, the time the
    round before ran out of, or the stop's reason."""
    if bail.reason == "run_action":
        return ACTION_WHY
    if bail.question:
        return QUESTION_WHY
    if bail.reason == "timeout":
        return f"The round before ran out of time: {bail.details}"
    return f"Resumed after the run stopped: {bail.reason.replace('_', ' ')}"


def gate_mark_minutes(root: Path | None = None) -> int:
    """The `[progress] gate_mark_minutes` of the repo at `root` — of the
    repo this process's cwd is in, where None — as the publishers mark a
    code round's step against it; pilot_steps.GATE_MARK_MINUTES where
    there is no repo, no `.aiworkflowrc`, or one that does not read: a
    publication is never refused over the setting."""
    try:
        if root is None:
            found = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True, text=True, timeout=30)
            if found.returncode != 0 or not found.stdout.strip():
                return pilot_steps.GATE_MARK_MINUTES
            root = Path(found.stdout.strip())
        return project_config.load(Path(root)).gate_mark_minutes
    except (OSError, subprocess.SubprocessError, project_config.ConfigError):
        return pilot_steps.GATE_MARK_MINUTES


def publish_pending_first(state_path: Path, log_path: Path,
                          root: Path | None = None) -> None:
    """A fresh run's first publication, from the launcher — a process of
    the session's own, with its live Pilot credentials: the list the driver
    seeded, every step pending and none with a duration
    (pilot_steps.pending_first), whatever the driver has started since,
    so that each step stands listed ahead on Pilot's side when it starts.
    The first `wait` then publishes it as it stands. Best-effort as every
    publication is: no list sends nothing, and a send that fails is a line
    in the slice's log."""
    state = _read_json(state_path)
    steps = state.get("progress") if isinstance(state, dict) else None
    if not isinstance(steps, list) or not steps:
        return
    pilot_progress.publish_steps(
        pilot_steps.pending_first(steps),
        lambda text: _append_wait_line(log_path, text, tag="launch"),
        gate_mark_minutes=gate_mark_minutes(root))


def publish_as_it_stood(steps, log_path: Path,
                        root: Path | None = None) -> None:
    """A launch's first publication of a list read before its driver was
    spawned — a resume's `progress`, the fixes pass's close-out list
    (`fixes_launch_steps`) — as it stood then: done steps done, a step the
    stop left active still active, pending ones pending, whatever the
    driver has moved on to since, so that a step it starts after the launch
    stood on the work item's first list (AIWF-200). Best-effort as
    `publish_pending_first`: no list sends nothing."""
    if not isinstance(steps, list) or not steps:
        return
    pilot_progress.publish_steps(
        [dict(s) for s in steps if isinstance(s, dict)],
        lambda text: _append_wait_line(log_path, text, tag="launch"),
        gate_mark_minutes=gate_mark_minutes(root))


def _active_fixes(state: dict) -> list[dict]:
    progress = state.get("progress")
    return [s for s in progress if isinstance(s, dict)
            and s.get("code") == FIXES_STEP
            and s.get("state") == pilot_steps.ACTIVE] \
        if isinstance(progress, list) else []


def close_out_steps(state) -> list[dict]:
    """The close-out continuation's list as state.json holds it
    (CLOSE_OUT_STEPS), copied — and, on a state from before that list kept
    the fixes pass's step, the `fixes` step a pass still in flight left
    active in the run's `progress`, so that a pass relaunched across the
    release keeps its one step. A `fixes` step done in `progress` is an
    earlier continuation's, and stays the run's record."""
    if not isinstance(state, dict):
        return []
    held = state.get(CLOSE_OUT_STEPS)
    steps = [dict(s) for s in held if isinstance(s, dict)] \
        if isinstance(held, list) else []
    if any(s.get("code") == FIXES_STEP for s in steps):
        return steps
    return steps + [dict(s) for s in _active_fixes(state)[:1]]


def take_close_out_steps(state: dict) -> list[dict]:
    """`close_out_steps`, the step it moved over from the run's `progress`
    taken out of it."""
    steps = close_out_steps(state)
    held = state.get(CLOSE_OUT_STEPS)
    if not (isinstance(held, list) and any(
            isinstance(s, dict) and s.get("code") == FIXES_STEP
            for s in held)) and _active_fixes(state):
        state["progress"] = [s for s in state["progress"]
                             if not (isinstance(s, dict)
                                     and s.get("code") == FIXES_STEP
                                     and s.get("state")
                                     == pilot_steps.ACTIVE)]
    return steps


def fixes_ended(steps: list[dict], at) -> list[dict]:
    """The close-out continuation's list as the fixes pass leaves it at
    `at` — its end, its driver's exit, or a killed driver's last sign of
    life: the `fixes` step's open stretch banked up to it, so the time the
    pass then stands stopped is not its own, and the close-out's clock,
    paused while the pass ran, running again from it. With no `at`, a
    killed pass and no log to tell when it died, the open stretch is
    dropped and the close-out stays paused until the pass's next start or
    end."""
    if at is None:
        for step in [s for s in steps if s.get("code") == FIXES_STEP
                     and s.get("state") == pilot_steps.ACTIVE
                     and not s.get("paused") and s.get("started")]:
            steps = pilot_steps.bank(steps, step["started"], FIXES_STEP)
        return steps
    steps = pilot_steps.bank(steps, at, FIXES_STEP)
    return pilot_steps.resume(steps, at, CLOSE_OUT_STEP, reason=FIXES_PAUSE)


def fixes_unrun(steps: list[dict], at) -> list[dict]:
    """The close-out continuation's list with a `fixes` step still pending
    — listed by the pass's launcher, never started: the pass found nothing
    marked, or stopped before it began — done unrun at `at`, with no
    duration, so the list is whole and no estimate counts a step that never
    runs. A `fixes` step that ran is left as it is."""
    if not any(s.get("code") == FIXES_STEP
               and s.get("state") == pilot_steps.PENDING for s in steps):
        return steps
    return pilot_steps.finish_step(steps, FIXES_STEP, at)


def fixes_launch_steps(state) -> list[dict] | None:
    """The list the fixes pass's launcher publishes, from state.json as it
    stood before the pass was spawned: the close-out continuation's
    (`close_out_steps`), with `fixes` pending at its end where it holds
    none, so that the pass's step stands listed before its `wait` publishes
    it begun (D2), and as it stood where an earlier attempt left one. None
    with no state."""
    if not isinstance(state, dict):
        return None
    steps = close_out_steps(state)
    if not any(s.get("code") == FIXES_STEP for s in steps):
        steps.append(pilot_steps.make_step(FIXES_STEP, FIXES_LABEL))
    return steps


def steps_shown(state) -> list | None:
    """The list a `wait` on a loop's state file publishes and names in its
    `running` line: the loop's `progress`, or, where the driver is the fixes
    pass, the close-out continuation's (`close_out_steps`) — that work
    item's, never the run's (D2). None where it holds none."""
    if not isinstance(state, dict):
        return None
    driver = state.get("driver")
    if isinstance(driver, dict) and driver.get("pass") == "fixes":
        return close_out_steps(state) or None
    steps = state.get("progress")
    return steps if isinstance(steps, list) else None


class StatePublisher(pilot_progress.Publisher):
    """`wait`'s publisher over a loop's state file, sending the list
    `steps_shown` reads from it."""

    def _read(self) -> list[dict] | None:
        try:
            state = json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return None
        steps = steps_shown(state)
        if steps is None:
            return None
        return pilot_steps.sanitize(
            steps, why=True, gate_mark_minutes=self.gate_mark_minutes,
            loop=self.loop)


def close_out_progress(steps: list[dict], state: str, at: str) -> list[dict]:
    """The close-out continuation's list once its session's `progress
    --close-out <state>` took it at `at`. `pending`: a fresh list, the
    `close-out` step pending alone — each continuation is a work item of
    its own, whose list starts empty. `active`: `close-out` started, put on
    the list where the pending was skipped. `done`: `close-out` finished,
    with the seconds its clock ran — none where it never started — and the
    rest as it stood, `fixes` done with its own."""
    if state == pilot_steps.PENDING:
        return [pilot_steps.make_step(CLOSE_OUT_STEP, CLOSE_OUT_LABEL)]
    if state == pilot_steps.ACTIVE:
        return pilot_steps.start(steps, CLOSE_OUT_STEP, CLOSE_OUT_LABEL, at)
    if not any(s.get("code") == CLOSE_OUT_STEP for s in steps):
        steps = [pilot_steps.make_step(CLOSE_OUT_STEP, CLOSE_OUT_LABEL),
                 *steps]
    return pilot_steps.finish_step(steps, CLOSE_OUT_STEP, at)


def cmd_progress(args) -> None:
    """`progress --close-out`: the close-out continuation's session's
    publish of its own step (D2) — `start` before its first step, which
    lists the step pending and then starts it, two publications in that
    order (PROGRESS_START), then `done` after its last — kept in
    state.json's CLOSE_OUT_STEPS between the calls (`close_out_progress`)
    and sent with the rest of that list, `fixes` as it stands, from this
    process's own environment (pilot_progress.publish_steps). `pending`
    and `active` each make one of `start`'s two moves, as they did before
    `start` took both. Each move writes the state and sends the list as its
    own call would. The run's `progress` and `updated_at` are left as the
    run left them. Refused (exit 2) while a driver holds run.lock, whose
    state it would write under; else exit 0 whatever Pilot answered, what
    could not be published in log.txt and nothing on stdout."""
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    state_path = slice_dir / "state.json"
    state = _read_json(state_path)
    if not isinstance(state, dict):
        print(f"Error: {state_path} does not exist or does not read — the "
              "run loop has not run this slice, and the close-out follows "
              "its run.", file=sys.stderr)
        sys.exit(2)
    if loop_locks.lock_held(slice_dir / "run.lock"):
        print(f"Error: {slice_dir / 'run.lock'} is held — a driver is running "
              "this slice, and its state is its own: publish the close-out's "
              "step once it has ended.", file=sys.stderr)
        sys.exit(2)
    log_path = slice_dir / "log.txt"

    def log_line(text: str) -> None:
        _append_wait_line(log_path, text, tag="progress")

    held = state.get(CLOSE_OUT_STEPS)
    steps = ([dict(s) for s in held if isinstance(s, dict)]
             if isinstance(held, list) else [])
    moves = ((pilot_steps.PENDING, pilot_steps.ACTIVE)
             if args.close_out == PROGRESS_START else (args.close_out,))
    for move in moves:
        steps = close_out_progress(steps, move, loop_basics._now_iso())
        state[CLOSE_OUT_STEPS] = steps
        _write_state(state_path, state)
        RunRecords(run_records_dir(slice_dir), log_line).write("state.json",
                                                               state)
        pilot_progress.publish_steps(steps, log_line)
    sys.exit(0)


def _append_wait_line(log_path: Path, text: str, tag: str = "wait") -> None:
    """One `[wait]` line in the slice's log — `[<tag>]` for another of the
    session's processes, plan_loop's `progress` — in the loops' line format.
    The driver may be appending to the same file: one write of the whole
    line on an O_APPEND descriptor, so the two never interleave inside a
    line. A log that cannot be written loses the line, nothing more."""
    line = f"[{_now_hms()}] [{tag}] {text}\n".encode()
    try:
        fd = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except OSError:
        pass
