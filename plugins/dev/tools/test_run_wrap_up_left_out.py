"""Tests for run_wrap_up_left_out.py: each soft failure of the wrap-up's session, what it leaves,
and what its event says.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_wrap_up_left_out.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
from tail_prompts import WRAP_UP_LEFT_OUT_CONSEQUENCE  # noqa: E402
from testkit_loop import TIMED_OUT, ScriptedLoop, run_to_exit  # noqa: E402
from testkit_slice import make_slice, plant_waiting  # noqa: E402
from testkit_wrap_up import (  # noqa: E402
    WRAP,
    WRAP_DONE,
    left_out_event,
    left_out_run,
    wrap_script,
    wrap_up_fixes,
)


def test_a_wrap_up_that_times_out_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (TIMED_OUT,
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out after 7200s", "timeout")
    # a verdict written before the wedge is not taken: a timeout is a timeout
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: ((TIMED_OUT, WRAP_DONE),
                                             wrap_up_fixes(repo, sib)),
                     "the session timed out", "timeout")


def test_a_wrap_up_without_a_verdict_is_left_out_without_a_nudge():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: ("done, I think",
                                    wrap_up_fixes(repo, sib)),
            "it wrote no verdict", "invalid")
        assert len(r.wrap_up_sessions) == 1


def test_a_wrap_up_with_an_invalid_verdict_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "question", "summary": "?"}, wrap_up_fixes(repo, sib)),
            "its verdict is invalid (outcome 'question')", "invalid")


def test_a_blocked_wrap_up_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        left_out_run(tmp, lambda repo, sib: (
            {"outcome": "blocked", "summary": "the gate cannot run"},
            wrap_up_fixes(repo, sib)),
            "it answered blocked: the gate cannot run", "blocked")


def test_a_wrap_up_that_leaves_changes_uncommitted_is_left_out():
    def dirt(loop):
        loop.fake_git.dirty_roots[str(loop.sib)] = " M chart.yaml"

    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def effect(loop):
                loop.sib = sib
                wrap_up_fixes(repo, sib, then=dirt)(loop)
            return WRAP_DONE, effect
        r, slice_dir, repo, sib = left_out_run(
            tmp, step, "it left uncommitted changes in Sibling, or somebody "
                       "made them there meanwhile (put aside, on "
                       f"{WRAP})", "done")
        # taken off where it left them
        assert [c for root, c in r.fake_git.calls
                if str(root) == str(sib) and c[:2] == ("reset", "--hard")]
        assert r.fake_git.dirty_roots[str(sib)] == ""


def test_a_wrap_up_that_commits_outside_its_branches_is_left_out():
    with tempfile.TemporaryDirectory() as tmp:
        def step(repo, sib):
            def outside(loop):
                loop.fake_git.commit_on(repo, "main", "stray1")
            return WRAP_DONE, wrap_up_fixes(repo, sib, then=outside)
        r, *_ = left_out_run(
            tmp, step, "it committed outside its branches (main in repo "
                       "moved to stray1, kept on `aside/074-wrap-up`)", "done")
        # the base put back before the docs were written on it
        assert "stray1" not in r.fake_git.refs[str(Path(tmp) / "repo")].values()


def test_a_left_out_wrap_ups_event_names_what_the_run_stops_on():
    """An entry owed before the push, or before Acceptance, that the
    wrap-up was to settle: the run stops on it, so the event does not say that
    nothing comes of the leave-out in this run. It is the record's all the
    same."""
    for due, ids in ((None, None), ("push", "B2"), ("test", "B2")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            close_out_store.append_entry(slice_dir, "Bugs", "an address goes out", "b",
                                         consequence="it is public", due=due)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo,
                             wrap_ups=[({"outcome": "blocked",
                                         "summary": "no gate"},
                                        lambda loop: None)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (4 if due else 0)
            [event] = left_out_event(slice_dir)
            assert event["consequence"] == (
                f"the run stops on {ids} before anything goes out, owed before "
                "that and unsettled without the wrap-up; what the table gave "
                "the wrap-up comes to the operator in the close-out, said as "
                "not reached" if ids else WRAP_UP_LEFT_OUT_CONSEQUENCE)
            assert close_out_routes.route(event)[0] == "record"
            if due:
                bail = json.loads((slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "owed_hold" and ids in bail["details"]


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
