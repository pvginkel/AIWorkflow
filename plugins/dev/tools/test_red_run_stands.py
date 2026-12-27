"""Tests for red_run.py: how long a full test run stands, over the fix phases and over what origin
brings, and a phase that is added to the plan behind it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run_stands.py` or via pytest.
"""

import contextlib
import io
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import red_run  # noqa: E402
import testkit_red_run  # noqa: E402
from testkit_delivery import prompts  # noqa: E402
from testkit_loop import TAIL, V, roles  # noqa: E402
from testkit_red_run import (  # noqa: E402
    ADDED,
    RED,
    RedLoop,
    adds_a_phase,
    fixed,
    fixer,
    ran,
    reviewed_twice,
    work,
)
from testkit_slice import load_state, make_slice, rc  # noqa: E402

# -- a run that stands, and origin taken in since -----------------------------

def test_a_green_run_stands_over_the_fix_phases_and_the_dispatches_say_so():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL], repo_root=repo)
        assert ran(r) == 0
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert state["gate_sweep"]["commits"] == {str(repo): "abc123"}
        first, second = prompts(r, "code-reviewer")
        said = ("repo moved since that run: each phase merged there since "
                "passed its own\ngate, what the wrap-up fixed passed one of "
                "its own, and what was committed after\nthem, the docs with "
                "it, passes the driver's gate before the push. The suites\n"
                "have not run whole on the tree as it stands.")
        assert said not in first and said in second
        assert said in prompts(r, "test-agent")[0]


def test_a_full_run_that_stands_leaves_a_question_of_deliverys_to_be_answered():
    """The answer is acted on where that red is met again, and a phase added
    over the stop has the loop pass here first."""
    for asked, kept in ((1, False), ("Delivery r1's gate", True)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [], repo_root=repo)
            r.state = {"history": [], "bases": {str(repo): "main"},
                       "phases": {}, "red_question": {
                           "sweep": asked, "commits": {}, "rows": []}}
            with contextlib.redirect_stdout(io.StringIO()):
                assert red_run.full_test_run(r) is False
            assert ("red_question" in r.state) is kept


def order_of(loop, **calls):
    """What `loop` did, in order, as its run goes: each session's role, and a
    word for each call of the methods named in `calls`."""
    order = []

    def noting(method, word):
        real = getattr(loop, method)

        def call(*args, **kw):
            order.append(args[0] if word is None else word)
            return real(*args, **kw)
        setattr(loop, method, call)
    for method, word in calls.items():
        noting(method, word)
    assert ran(loop) == 0
    return order


def test_origin_taken_in_since_has_the_suites_run_before_the_push():
    """Taken at the start of a fix phase, whose review does not wait for it;
    the push does, in a project with `test_phase` off too."""
    def origin_taken(loop):
        loop._note_origin(loop.repo_root)
    for config in (None, rc(test=False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = RedLoop(slice_dir, [
                *reviewed_twice(origin_taken), *TAIL], repo_root=repo)
            assert order_of(r, _spawn=None, _run_gate_sweep="sweep") == [
                "code-writer", "sweep", "code-reviewer", "code-writer",
                "code-reviewer", "doc-writer", "sweep", "test-agent"]
            assert "origin_since" not in load_state(slice_dir)["gate_sweep"]


def test_a_red_on_what_origin_brought_is_routed_and_never_the_test_agents():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def origin_breaks(loop):
            loop._note_origin(repo)
            loop.sweep_reds.add(RED)
        r = RedLoop(slice_dir, [
            *reviewed_twice(origin_breaks), V["doc_done"],
            fixer("clean", "in_slice", effect=fixed(RED, head="fix3")),
            V["test_clean"]], repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[-3:] == ["doc-writer", "test-fixer", "test-agent"]
        assert load_state(slice_dir)["sweep_runs"] == 3


def test_a_moved_origin_is_taken_before_a_run_that_is_owed():
    """And not before the loop passes over a run that stands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(devlock=True, take_origin=True))
        (Path(tmp) / "specs" / "scripts").mkdir()   # the lease's folder
        r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL], repo_root=repo)
        order = order_of(r, _take_test_origin="take",
                         _run_gate_sweep="sweep")
        assert order[:2] == ["take", "sweep"]
        assert order.count("sweep") == 1
        assert set(order[2:]) == {"take"}, "before the lease, and in its wait"


def test_a_run_in_which_nothing_ran_is_made_again_once_a_head_moved():
    """It proved nothing, so it does not stand as a green one does: a fix
    phase may have brought the first command there is to run."""
    for outcome, runs in (("nothing_ran", 2), ("green", 1)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL],
                        repo_root=repo)
            real = r._run_sweep_cmd

            def ran_it(*args, real=real, outcome=outcome, **kw):
                return {**real(*args, **kw), "outcome": outcome}
            r._run_sweep_cmd = ran_it
            assert ran(r) == 0
            assert load_state(slice_dir)["sweep_runs"] == runs, outcome


# -- the plan is the queue to the end ------------------------------------------

def test_a_phase_added_while_the_review_runs_is_run_and_reviewed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], (*V["review_signoff"], adds_a_phase),
            work("added"), V["review_signoff"], *TAIL], repo_root=repo)
        assert ran(r) == 0
        assert roles(r) == ["code-writer", "code-reviewer", "code-writer",
                            "code-reviewer", "doc-writer", "test-agent"]
        assert "### P2 — Added ✅ DONE" in (slice_dir / "plan.md").read_text()


def test_a_phase_added_beside_a_clean_test_phase_is_run_and_tested():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            (*V["test_clean"], adds_a_phase),
            work("added"), V["review_signoff"], *TAIL], repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[2:] == ["doc-writer", "test-agent", "code-writer",
                                "code-reviewer", "doc-writer", "test-agent"]
        assert "### P2 — Added ✅ DONE" in (slice_dir / "plan.md").read_text()


def test_a_stop_before_a_fix_phases_section_is_written_runs_it_on_resume():
    """The section is all the plan has of it: written by the resume, it is a
    phase to run, not one to find unread."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, reviewed_twice()[:2], repo_root=repo)
        real = r._append_phases

        def killed(kind, why, records, section):
            if records:
                raise KeyboardInterrupt
            return real(kind, why, records, section)
        r._append_phases = killed
        assert ran(r) == 130
        assert "### P2" not in (slice_dir / "plan.md").read_text()
        r2 = RedLoop(slice_dir, [*reviewed_twice()[2:], *TAIL], resume=True,
                     repo_root=repo)
        assert ran(r2) == 0
        assert roles(r2) == ["code-writer", "code-reviewer", "doc-writer",
                             "test-agent"]


def test_a_review_after_a_stop_in_the_test_phase_starts_on_no_red():
    """The stop took back the ruling that accepted a red and added a phase:
    the resume enters at Acceptance, and the review it owes waits for the
    red as any does."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = testkit_red_run.asked(tmp)
        plan = slice_dir / "plan.md"
        asked_plan = plan.read_text()
        plan.write_text(asked_plan.replace(
            "## Phases", "## Driver rulings\n\n- accept app test — go on\n\n"
            "## Phases"))
        r2 = RedLoop(slice_dir, [V["review_signoff"], V["doc_done"], (
            "test-agent", {"outcome": "blocked", "summary": "no stage"})],
            resume=True, repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 3
        plan.write_text(asked_plan + ADDED.replace("P2", "P3"))
        r3 = RedLoop(slice_dir, [work("added")], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r3.fake_git.head = r2.fake_git.head
        assert ran(r3) == 4
        assert roles(r3) == ["code-writer"], "asked, and nothing reviewed"
        assert load_state(slice_dir)["bailouts"][-1]["reason"] \
            == "red_question"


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
