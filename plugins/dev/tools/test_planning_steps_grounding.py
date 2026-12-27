"""Tests for planning_steps, what is published outside the loop: the grounding by `progress`, before
the loop exists, with its seconds, and a launch's first list.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_steps_grounding.py` or via pytest.
"""

import contextlib
import fcntl
import io
import json
import os
import re
import sys
import tempfile
import urllib.error
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import debrief  # noqa: E402
import detached_run  # noqa: E402
import pilot_client  # noqa: E402
import plan_loop  # noqa: E402
import planning_steps  # noqa: E402
import run_records  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_loop import call  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    FakePilot,
    make_slice,
    plan_record,
    records_in,
    spec_slice,
)
from testkit_step_lists import PILOT_URL, fake_clock  # noqa: E402

# -- `progress`: the grounding's steps, before the loop exists ---------------

def progress(slice_dir, ground):
    return call(plan_loop.cmd_progress, slice_dir=str(slice_dir), ground=ground)


def no_pilot_env(**extra):
    env = {k: v for k, v in os.environ.items()
           if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    return dict(env, **extra)


def grounding(state, duration=None):
    """The three steps `progress` sends, each with every field Pilot takes
    and its kind in the plan; the grounding names no conversation."""
    ground = {"code": "ground", "label": "Plan · ground", "state": state,
              "kind": "plan-grounding"}
    if duration is not None:
        ground["duration"] = duration
    return [dict(ground, marked=False, conversations=[]),
            {"code": "write", "label": "Plan · write", "state": "pending",
             "kind": "plan-writer", "marked": False, "conversations": []},
            {"code": "review", "label": "Plan · review", "state": "pending",
             "kind": "plan-review", "marked": False, "conversations": []}]


def plan_log_lines(slice_dir):
    return (slice_dir / "plan_log.txt").read_text().splitlines()


def test_progress_publishes_the_grounding_steps_and_nothing_else():
    """The plan-slice session's publish before the loop exists: the three
    steps, the grounding in the state given — and no state file, no lock,
    no log line and no output."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        before = sorted(p.name for p in slice_dir.iterdir())
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(pilot_client, OPENER=fake):
            assert progress(slice_dir, "active") == (0, "", "")
            assert progress(slice_dir, "done") == (0, "", "")
        assert fake.sent == [grounding("active"), grounding("done")]
        assert sorted(p.name for p in slice_dir.iterdir()) == before
        assert not (slice_dir / "plan_state.json").exists()


def test_progress_leaves_a_running_loops_state_and_lock_alone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = plan_record(tmp)
        state = (slice_dir / "plan_state.json").read_bytes()
        fake = FakePilot()
        fd = os.open(slice_dir / "plan.lock", os.O_RDWR | os.O_CREAT, 0o644)
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                                  PILOT_MCP_URL=PILOT_URL)), \
                    patched(pilot_client, OPENER=fake):
                assert progress(slice_dir, "done") == (0, "", "")
        finally:
            os.close(fd)
        assert fake.sent == [grounding("done")]
        assert (slice_dir / "plan_state.json").read_bytes() == state


def test_progress_with_no_credentials_logs_once_and_exits_0():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        fake = FakePilot()
        with patched(os, environ=no_pilot_env()), \
                patched(pilot_client, OPENER=fake):
            assert progress(slice_dir, "active") == (0, "", "")
        assert fake.sent == []
        [line] = plan_log_lines(slice_dir)
        assert re.fullmatch(
            r"\[\d\d:\d\d:\d\d\] \[progress\] Pilot progress not published: "
            r"no PILOT_TOKEN/PILOT_MCP_URL in this session's environment", line)
        assert not (slice_dir / "plan_state.json").exists()


def test_progress_logs_a_refusal_or_no_answer_and_exits_0():
    def refusing(request, timeout=None):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {
            "message": "unknown work item for token t0k"}})
        response = io.BytesIO(f"data: {body}\n\n".encode())
        response.headers = {"Content-Type": "text/event-stream"}
        return response

    def unreachable(request, timeout=None):
        raise urllib.error.URLError("Connection refused")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        env = no_pilot_env(PILOT_TOKEN="t0k", PILOT_MCP_URL=PILOT_URL)
        for opener in (refusing, unreachable):
            with patched(os, environ=env), \
                    patched(pilot_client, OPENER=opener):
                assert progress(slice_dir, "done") == (0, "", "")
        lines = [line.split("] ", 1)[1] for line in plan_log_lines(slice_dir)]
        assert lines == [
            "[progress] Pilot progress not published: Pilot refused it: "
            "unknown work item for token <token>",
            "[progress] Pilot progress not published: no answer from "
            f"{PILOT_URL}: URLError: Connection refused"]


def test_progress_on_a_missing_slice_dir_exits_2():
    with tempfile.TemporaryDirectory() as tmp:
        missing = Path(tmp) / "099_nope"
        code, out, err = progress(missing, "active")
        assert (code, out) == (2, "") and "not found" in err
        assert not missing.exists()


def test_progress_is_a_subcommand_with_a_required_ground():
    def main(*argv):
        out, err = io.StringIO(), io.StringIO()
        with patched(sys, argv=["plan_loop.py", *argv]), \
                patched(os, environ=no_pilot_env()), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                plan_loop.main()
            except SystemExit as e:
                return e.code, out.getvalue(), err.getvalue()
        raise AssertionError("main did not exit")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert main("progress", str(slice_dir), "--ground", "active") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 1
        assert main("progress", str(slice_dir), "--ground", "pending") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 2
        # start is two publications, each missing Pilot alike
        assert main("progress", str(slice_dir), "--ground", "start") == (
            0, "", "")
        assert len(plan_log_lines(slice_dir)) == 4
        for argv in ((str(slice_dir),), (str(slice_dir), "--ground", "begun"),
                     (str(slice_dir), "--ground")):
            code, out, _ = main("progress", *argv)
            assert (code, out) == (2, ""), argv
        assert len(plan_log_lines(slice_dir)) == 4
    assert "--ground start|done|pending|active" in plan_loop.__doc__


# -- the grounding's duration --------------------------------------------------

def test_the_grounding_goes_pending_then_active_then_done_with_its_seconds():
    """AIWF-200 and AIWF-198: `--ground pending` lists the grounding before
    it starts; `active` notes its start in the slice's run records, never
    in the slice folder; `done` sends the seconds from that start and
    clears it."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        before = sorted(p.name for p in slice_dir.iterdir())
        held = run_records.run_records_dir(slice_dir, data_dir=data) \
            / planning_steps.GROUND_CLOCK
        fake = FakePilot()
        with patch, patched(os, environ=no_pilot_env(
                PILOT_TOKEN="t", PILOT_MCP_URL=PILOT_URL)), \
                patched(pilot_client, OPENER=fake):
            assert progress(slice_dir, "pending") == (0, "", "")
            assert progress(slice_dir, "active") == (0, "", "")
            assert json.loads(held.read_text()) == {
                "started": clock[0].isoformat()}
            clock[0] += timedelta(minutes=7, seconds=5)
            assert progress(slice_dir, "done") == (0, "", "")
            assert not held.exists()
            # a done with no active before it: no start known, no duration
            assert progress(slice_dir, "done") == (0, "", "")
            # a pending clears a start an abandoned grounding left
            assert progress(slice_dir, "active") == (0, "", "")
            assert progress(slice_dir, "pending") == (0, "", "")
            assert not held.exists()
        assert fake.sent == [grounding("pending"), grounding("active"),
                             grounding("done", duration=425),
                             grounding("done"), grounding("active"),
                             grounding("pending")]
        assert sorted(p.name for p in slice_dir.iterdir()) == before
    with tempfile.TemporaryDirectory() as tmp:
        # no run records to keep the start in: done goes with no duration
        slice_dir = spec_slice(tmp)
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(pilot_client, OPENER=fake):
            progress(slice_dir, "active")
            progress(slice_dir, "done")
        assert fake.sent == [grounding("active"), grounding("done")]


def test_ground_start_and_done_time_the_grounding_and_the_preparer():
    """`--ground start` is `pending`, then `active`, two publications in
    that order so that the grounding stands listed before it starts, then
    the preparer's start noted in plan_debrief.json; `--ground done` makes
    the preparer's entry from that start with the words it gave, then sends
    the grounding done with its seconds — the two calls the skill makes,
    where it made six."""
    with tempfile.TemporaryDirectory() as tmp, fake_clock() as clock:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        held = run_records.run_records_dir(slice_dir, data_dir=data) \
            / planning_steps.GROUND_CLOCK
        debrief_path = slice_dir / "plan_debrief.json"
        fake = FakePilot()
        with patch, patched(debrief, _now=lambda: clock[0]), \
                patched(os, environ=no_pilot_env(
                    PILOT_TOKEN="t", PILOT_MCP_URL=PILOT_URL)), \
                patched(pilot_client, OPENER=fake):
            assert progress(slice_dir, "start") == (0, "", "")
            assert fake.sent == [grounding("pending"), grounding("active")]
            assert json.loads(held.read_text()) == {
                "started": clock[0].isoformat()}
            assert json.loads(debrief_path.read_text()) == {
                "ground": {"started": clock[0].isoformat()}}
            # the preparer gives its words, and returns 4m10s later
            debrief.ground_words(debrief_path, "Grounded it.")
            clock[0] += timedelta(minutes=4, seconds=10)
            assert progress(slice_dir, "done") == (0, "", "")
            assert fake.sent[2:] == [grounding("done", duration=250)]
            assert not held.exists()
            data_ = json.loads(debrief_path.read_text())
            assert "ground" not in data_
            [entry] = data_["entries"]
            assert (entry["step"], entry["role"], entry["duration"],
                    entry["words"]) == ("ground", "Plan preparer", 250,
                                        "Grounded it.")
            # a second done makes no second entry, and still publishes
            assert progress(slice_dir, "done") == (0, "", "")
            assert len(json.loads(debrief_path.read_text())["entries"]) == 1
            assert fake.sent[3:] == [grounding("done")]
        assert not (slice_dir / "plan_log.txt").exists()


def test_ground_done_after_the_old_skills_debrief_end_makes_no_second_entry():
    """A session still on the skill text before `start` and `done` took the
    debrief's calls: `pending`, `active`, `debrief.py ground --start`, the
    dispatch, `debrief.py ground --end`, then `--ground done`. Its `done`
    finds the end given, makes no entry of its own, and exits 0; `pending`
    and `active` touch no debrief."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        debrief_path = slice_dir / "plan_debrief.json"
        fake = FakePilot()
        with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                              PILOT_MCP_URL=PILOT_URL)), \
                patched(pilot_client, OPENER=fake):
            assert progress(slice_dir, "pending") == (0, "", "")
            assert progress(slice_dir, "active") == (0, "", "")
            assert not debrief_path.exists()
            assert debrief.main(
                ["ground", str(slice_dir), "--start"]) == 0
            assert debrief.main(
                ["ground", str(slice_dir), "--end"]) == 0
            before = debrief_path.read_text()
            assert progress(slice_dir, "done") == (0, "", "")
        assert debrief_path.read_text() == before
        assert len(json.loads(before)["entries"]) == 1
        assert fake.sent == [grounding("pending"), grounding("active"),
                             grounding("done")]


# -- a launch's first list -----------------------------------------------------

def launch_plan(slice_dir, driver_list, mode="ok"):
    """`run --detach` with a loop that has written `driver_list` and
    started on it by the time the launcher reads the state: what the
    launcher printed, and what reached Pilot."""
    def detach(body, log_path):
        path = slice_dir / "plan_state.json"
        state = json.loads(path.read_text()) if path.exists() else {
            "slice": slice_dir.name}
        state["progress"] = driver_list
        path.write_text(json.dumps(state))
        return 4242, 0, ""

    sent = []

    def opener(request, timeout=None):
        steps = json.loads(request.data)["params"]["arguments"]["steps"]
        sent.append(steps)
        if mode == "refused":
            raise urllib.error.URLError("Connection refused")
        return FakePilot()(request)

    out = io.StringIO()
    with patched(os, environ=no_pilot_env(PILOT_TOKEN="t",
                                          PILOT_MCP_URL=PILOT_URL)), \
            patched(pilot_client, OPENER=opener), \
            patched(detached_run, detach=detach), contextlib.redirect_stdout(out):
        plan_loop.cmd_run(type("Args", (), {
            "slice_dir": str(slice_dir), "verbose": False, "step": None,
            "detach": True})())
    return out.getvalue(), sent


def test_a_fresh_plan_launch_lists_its_steps_pending_before_it_hands_back():
    """AIWF-200: the launcher sends the loop's seeded list with every step
    not done pending — the grounding stays done — whatever the loop started
    meanwhile, before its `next:` line; a refused send never fails it."""
    begun = [
        {"code": "ground", "label": "Plan · ground", "state": "done",
         "kind": "plan-grounding"},
        {"code": "write", "label": "Plan · write", "state": "active",
         "kind": "plan-writer", "started": "2026-11-20T09:00:00+01:00",
         "conversations": ["sess-1"]},
        {"code": "review", "label": "Plan · review", "state": "pending",
         "kind": "plan-review"}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        out, sent = launch_plan(slice_dir, begun)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "ground", "label": "Plan · ground", "state": "done",
             "kind": "plan-grounding", "marked": False, "conversations": []},
            {"code": "write", "label": "Plan · write", "state": "pending",
             "kind": "plan-writer", "marked": False,
             "conversations": ["sess-1"]},
            {"code": "review", "label": "Plan · review", "state": "pending",
             "kind": "plan-review", "marked": False, "conversations": []}]]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        out, sent = launch_plan(slice_dir, begun, mode="refused")
        assert len(sent) == 1 and out.splitlines()[-2].startswith("next: ")
        assert "[launch] Pilot progress not published: no answer" in (
            slice_dir / "plan_log.txt").read_text()


def test_a_plan_reruns_launch_lists_its_steps_as_they_stood_before_it():
    """A rerun's launcher sends the list plan_state.json held before the
    loop was spawned: done steps done, the step the stop left active still
    active, the rest pending — not what the loop has moved on to since."""
    stood = [
        {"code": "ground", "label": "Plan · ground", "state": "done",
         "kind": "plan-grounding"},
        {"code": "write", "label": "Plan · write", "state": "done",
         "kind": "plan-writer", "duration": 900, "spent": 900},
        {"code": "review", "label": "Plan · review", "state": "active",
         "kind": "plan-review", "spent": 200, "conversations": ["sess-2"]}]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan_state.json").write_text(json.dumps({
            "slice": slice_dir.name, "phase": "adjudicating",
            "progress": stood, "exit": {"code": 4, "ts": "t"}}))
        moved = [dict(stood[0]), dict(stood[1]),
                 dict(stood[2], state="done", duration=200),
                 {"code": "write-2", "label": "Plan · write 2",
                  "state": "active", "kind": "plan-writer"}]
        out, sent = launch_plan(slice_dir, moved)
        assert out.splitlines()[-2].startswith("next: ")
        assert sent == [[
            {"code": "ground", "label": "Plan · ground", "state": "done",
             "kind": "plan-grounding", "marked": False, "conversations": []},
            {"code": "write", "label": "Plan · write", "state": "done",
             "kind": "plan-writer", "duration": 900, "marked": False,
             "conversations": []},
            {"code": "review", "label": "Plan · review", "state": "active",
             "kind": "plan-review", "marked": False,
             "conversations": ["sess-2"]}]]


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
