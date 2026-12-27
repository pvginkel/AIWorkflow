"""Tests for run_course — where a run starts, the step a resume goes on at, and what of a run and
its driver is on record as it starts.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_course.py` or via pytest.
"""

import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import loop_locks  # noqa: E402
from testkit_detached_run import exit_record  # noqa: E402
from testkit_driver import PROJECT, environment_id  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import green_sweep, load_state, make_slice, merged_state  # noqa: E402

# -- resume / reattach --------------------------------------------------------

def test_a_resume_past_the_review_skips_the_full_run_and_the_review():
    """At each step after it: the run on record stands, and the run goes on
    at the step it stopped in."""
    assert driver_config.PAST_REVIEW == ("wrap-up", "docs", "delivery",
                                         "acceptance")
    for run_phase, roles in (
            ("wrap-up", ["doc-writer", "test-agent"]),
            ("docs", ["doc-writer", "test-agent"]),
            ("delivery", ["test-agent"]), ("acceptance", ["test-agent"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True)])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, TAIL[-len(roles):], resume=True,
                             repo_root=repo)
            assert run_to_exit(r) == 0
            assert [role for role, *_ in r.spawned] == roles, run_phase
            assert r.sweep_calls == []


def test_a_phase_a_stop_added_runs_before_the_step_the_run_stopped_in():
    """The plan is the queue at each step after the review: the phase runs, a
    review reads it, and the docs follow it, again where they were written
    already."""
    for run_phase, docs_before in (("wrap-up", 0), ("docs", 0),
                                   ("delivery", 1), ("acceptance", 1)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(
                tmp, phases=[("1", "First", PROJECT, True), ("2", "Added")])
            (slice_dir / "state.json").write_text(json.dumps(
                merged_state(repo, run_phase, **green_sweep(repo))))
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL], resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert [(role, n) for role, _, n, *_ in r.spawned] == [
                ("code-writer", 1), ("code-reviewer", 1),
                ("doc-writer", docs_before + 1), ("test-agent", 1)]
            assert r.sweep_calls == [], "the green run on record stands"
            ds = load_state(slice_dir)["doc_phase"]
            assert ds["phases"] == (["2"] if docs_before else ["1", "2"])


# -- the exit record, and the driver a run puts on record --------------------

def test_a_second_fresh_run_is_refused_before_the_start_and_off_the_record():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        before = (slice_dir / "state.json").read_text()
        again = ScriptedLoop(slice_dir, [], repo_root=repo)
        started = []
        again.on_start = lambda: started.append(True)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(again) == 2
        assert "Pass --resume" in err.getvalue()
        assert not started
        # the refusal is not this state's run: its exit record stands
        assert (slice_dir / "state.json").read_text() == before


def test_the_start_point_is_reached_once_before_the_first_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []

        def check(loop):
            seen.append("dispatched")

        r = ScriptedLoop(slice_dir, [(*V["exec_done"], check),
                                     V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.on_start = lambda: seen.append("started")
        assert run_to_exit(r) == 0
        assert seen == ["started", "dispatched"]


def test_a_resume_clears_the_exit_record_before_anything_else():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert exit_record(slice_dir)["code"] == 3
        on_disk = []

        def look(loop):
            on_disk.append(load_state(slice_dir).get("exit"))

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.on_start = lambda: look(r)
        r.script = [(*V["exec_done"], look), V["review_signoff"], *TAIL]
        assert run_to_exit(r) == 0
        assert on_disk == [None, None]
        assert exit_record(slice_dir)["code"] == 0
        assert "killed from outside" not in (slice_dir / "log.txt").read_text()


def test_a_resume_logs_a_driver_killed_from_outside():
    """A clean release truncates the holder note, so a note on a free lock
    with no exit record is a driver that died holding the lock."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked", "summary": "x"})]
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, script,
                                            repo_root=repo)) == 3
        assert (slice_dir / "run.lock").read_text() == ""
        state = load_state(slice_dir)
        del state["exit"]
        (slice_dir / "state.json").write_text(json.dumps(state))
        (slice_dir / "run.lock").write_text(
            "host: pod\npid: 4242\nstarted: 2026-10-01T03:00:00+00:00\n")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        log = (slice_dir / "log.txt").read_text()
        assert ("the previous driver (pid 4242, started "
                "2026-10-01T03:00:00+00:00) left no exit record: killed "
                "from outside") in log
        # the note is this driver's now, and released clean
        assert (slice_dir / "run.lock").read_text() == ""


def test_the_run_records_its_driver_and_a_resume_replaces_it():
    """state.json says where the run is: the driver run.lock's note names,
    on disk before the start is reported — and a resume's, once a resume
    holds the lock, wherever the run was before."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        seen = []
        first = ScriptedLoop(
            slice_dir, [("code-writer", {"outcome": "blocked",
                                         "summary": "x"})], repo_root=repo)
        first.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-a"), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(first) == 3
        driver = load_state(slice_dir)["driver"]
        assert seen == [driver]
        assert driver == {"environment": "env-a",
                          "host": loop_locks.socket.gethostname(),
                          "pid": os.getpid(), "started": driver["started"]}

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.on_start = lambda: seen.append(load_state(slice_dir)["driver"])
        with environment_id("env-b"):
            assert run_to_exit(r) == 0
        resumed = load_state(slice_dir)["driver"]
        assert resumed["environment"] == "env-b"
        assert resumed["started"] != driver["started"]
        assert seen[1] == resumed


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
