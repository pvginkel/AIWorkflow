"""Tests for planning_steps: the planning's steps in plan_state.json's `progress`, their order,
their kinds, why each follows the one before, their sessions and their durations.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_steps.py` or via pytest.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_steps  # noqa: E402
import planning_passes  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    QUESTION,
    R_GAPS,
    R_GO,
    R_ISSUES,
    W_DONE,
    W_Q,
    ScriptedLoop,
    asks_questions,
    installed,
    load_state,
    make_slice,
    run_to_exit,
    step_of,
    write_phases,
)
from testkit_plugin_install import OURS  # noqa: E402
from testkit_step_lists import advancing, fake_clock  # noqa: E402

# -- the steps Pilot shows ----------------------------------------------------

def progress_of(slice_dir):
    return [(s["code"], s["label"], s["state"])
            for s in load_state(slice_dir)["progress"]]


def test_a_plan_run_seeds_its_steps_and_takes_them_in_order():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        seeded, active = [], []
        loop.on_start = lambda: seeded.append(progress_of(slice_dir))
        real = loop._spawn

        def spawn(role, prompt, verdict_path, round_, **kw):
            active.append([code for code, _, state in progress_of(slice_dir)
                           if state == "active"])
            return real(role, prompt, verdict_path, round_, **kw)
        loop._spawn = spawn
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "Plan · ground", "done"),
                           ("write", "Plan · write", "pending"),
                           ("review", "Plan · review", "pending")]]
        assert active == [["write"], ["review"]]
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "done"),
            ("review", "Plan · review", "done")]


def test_each_pass_carries_the_time_the_loop_started_it():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        said = []
        real = loop._spawn

        def spawn(role, prompt, verdict_path, round_, **kw):
            said.append(pilot_steps.active_summary(
                load_state(slice_dir)["progress"]))
            return real(role, prompt, verdict_path, round_, **kw)
        loop._spawn = spawn
        before = datetime.now().astimezone()
        assert run_to_exit(loop) == 0
        assert said == ["write, <1m", "review, <1m"]
        steps = load_state(slice_dir)["progress"]
        # the grounding ran before the loop: it carries no time of the loop's
        assert "started" not in steps[0]
        times = [datetime.fromisoformat(s["started"]) for s in steps[1:]]
        assert len(times) == 2 and before <= times[0] <= times[1]


def test_a_questions_exit_leaves_its_pass_active_and_the_rerun_takes_write_2():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "active"),
            ("review", "Plan · review", "pending")]
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("write", "Plan · write", "done"),
            ("write-2", "Plan · write 2", "done"),
            ("review", "Plan · review", "active")]
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE])) == 0
        assert [(c, s) for c, _, s in progress_of(slice_dir)] == [
            ("ground", "done"), ("write", "done"), ("write-2", "done"),
            ("review", "done"), ("write-3", "done")]


def test_a_pass_past_the_first_opens_with_why_the_one_before_left_it():
    def whys(slice_dir):
        return {s["code"]: s.get("why")
                for s in load_state(slice_dir)["progress"]}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_Q])) == 4
        assert load_state(slice_dir)["why_next"] == planning_passes.QUESTIONS_WHY
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE])) == 0
        # the operator's answers, in the loop's words; the review's findings,
        # in the reviewer's: their headlines, every one that came to the pass
        assert whys(slice_dir) == {
            "ground": None, "write": None,
            "write-2": "Follows the operator's answers to the writer's "
                       "questions",
            "review": None,
            "write-3": "Slice 031 and this plan build the login page "
                       "differently; Requirement 1 has no criterion"}
        assert "why_next" not in load_state(slice_dir)
    with tempfile.TemporaryDirectory() as tmp:
        # a review of gaps alone goes on to the fix pass in the same run
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir,
                                        [W_DONE, R_GAPS, W_DONE])) == 0
        assert whys(slice_dir)["write-2"] == "Requirement 1 has no criterion"
    with tempfile.TemporaryDirectory() as tmp:
        # the pass after a stop says so
        slice_dir = make_slice(tmp)
        blocked = ("plan-writer", {"outcome": "blocked", "summary": "no repo"})
        assert run_to_exit(ScriptedLoop(slice_dir, [blocked])) == 3
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert whys(slice_dir) == {
            "ground": None, "write": None,
            "write-2": "Resumed after the loop stopped: blocked",
            "review": None}


def test_the_first_pass_carries_no_why_a_stop_before_it_left():
    """A bail before the loop's first pass leaves its line waiting; the
    first pass opens no repeat round, so its step takes it off and carries
    none."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 3
            assert load_state(slice_dir)["why_next"] == \
                "Resumed after the loop stopped: plugin version"
            inst.set(OURS)
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        state = load_state(slice_dir)
        assert [s["code"] for s in state["progress"]] == ["ground", "write",
                                                          "review"]
        assert [s.get("why") for s in state["progress"]] == [None] * 3
        assert "why_next" not in state


def test_a_reset_re_plan_has_no_write_step():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        assert run_to_exit(ScriptedLoop(slice_dir, [R_GO])) == 0
        assert progress_of(slice_dir) == [
            ("ground", "Plan · ground", "done"),
            ("review", "Plan · review", "done")]


def test_a_state_from_an_older_plugin_seeds_the_passes_it_ran_done():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        state = load_state(slice_dir)
        del state["progress"]
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        loop = ScriptedLoop(slice_dir, [W_DONE])
        seeded = []
        loop.on_start = lambda: seeded.append(progress_of(slice_dir))
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "Plan · ground", "done"),
                           ("write", "Plan · write", "done"),
                           ("review", "Plan · review", "done")]]
        assert [(c, s) for c, _, s in progress_of(slice_dir)] == [
            ("ground", "done"), ("write", "done"), ("review", "done"),
            ("write-2", "done")]


# -- the steps' kinds, sessions, durations and first lists (t24) ----------------
#
# The plan's steps carry the plan's kinds (D1), each pass's session from its
# start with plan_state.json's in-flight record (AIWF-184, AIWF-188), a done
# step's whole seconds (AIWF-198), and a launch publishes its list before it
# hands back (AIWF-200).

def test_the_plan_loops_steps_carry_the_plans_kinds():
    """D1: the grounding is `plan-grounding`, a writer pass `plan-writer`
    and a review `plan-review`, never the run's `review` — seeded, started
    and in a round past the first alike."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GAPS, W_DONE])
        seeded = []
        loop.on_start = lambda: seeded.append(
            [(s["code"], s["kind"]) for s in load_state(slice_dir)["progress"]])
        assert run_to_exit(loop) == 0
        assert seeded == [[("ground", "plan-grounding"),
                           ("write", "plan-writer"), ("review", "plan-review")]]
        assert [(s["code"], s["kind"]) for s in
                load_state(slice_dir)["progress"]] == [
            ("ground", "plan-grounding"), ("write", "plan-writer"),
            ("review", "plan-review"), ("write-2", "plan-writer")]


def test_a_passs_duration_is_its_own_time_and_the_wait_on_the_operator_is_not():
    """AIWF-198: a step is done with the whole seconds its clock ran; the
    exit banks the open stretch, so the days the loop then stands waiting on
    the operator are no time of the step the next pass finishes."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        slice_dir = make_slice(tmp)
        asked = ("plan-writer", W_Q[1],
                 advancing(clock, 600, asks_questions(QUESTION)))
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [asked])) == 4
        write = step_of(slice_dir, "write")
        assert (write["state"], write["spent"]) == ("active", 600)
        assert "started" not in write
        clock[0] += timedelta(days=2)       # the operator answers
        assert run_to_exit(ScriptedLoop(slice_dir, [
            ("plan-writer", W_DONE[1], advancing(clock, 300, write_phases)),
            ("plan-reviewer", R_GO[1], advancing(clock, 100))])) == 0
        durations = {s["code"]: s.get("duration")
                     for s in load_state(slice_dir)["progress"]}
        assert durations == {"ground": None, "write": 600, "write-2": 300,
                             "review": 100}


def test_a_killed_loops_step_counts_up_to_its_last_sign_of_life():
    """No exit on record: the stretch the dead loop's step ran is banked up
    to plan_log.txt's last write, read before the rerun writes a line."""
    t0 = datetime(2026, 11, 1, 9, 0).astimezone()
    with tempfile.TemporaryDirectory() as tmp, \
            fake_clock(t0 + timedelta(days=1)):
        slice_dir = make_slice(tmp)
        (slice_dir / "plan_state.json").write_text(json.dumps({
            "slice": slice_dir.name, "phase": "writing", "base": "main",
            "writer_rounds": 1, "review_rounds": 0, "pending_review": None,
            "pending_questions": None, "history": [],
            "progress": [
                {"code": "ground", "label": "Plan · ground", "state": "done"},
                {"code": "write", "label": "Plan · write", "state": "active",
                 "spent": 30, "started": t0.isoformat()},
                {"code": "review", "label": "Plan · review",
                 "state": "pending"}]}))
        log = slice_dir / "plan_log.txt"
        log.write_text("[09:06:40] [plan-writer r1] session starting\n")
        seen = (t0 + timedelta(seconds=400)).timestamp()
        os.utime(log, (seen, seen))
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert step_of(slice_dir, "write")["duration"] == 30 + 400
        assert step_of(slice_dir, "write-2")["duration"] == 0


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
