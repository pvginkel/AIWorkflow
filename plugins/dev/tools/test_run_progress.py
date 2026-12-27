"""Tests for run_progress — the steps a run seeds, starts and finishes in state.json, and
the why a repeat round opens with.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_progress.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_steps  # noqa: E402
import step_lists  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import FIXER_IN_SLICE, FIXER_ISSUES, mends  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    load_state,
    make_slice,
    plant_waiting,
    rc,
    resume_state,
)
from testkit_step_lists import progress_of, whys  # noqa: E402
from testkit_verdicts import REVIEW_FINDINGS  # noqa: E402
from testkit_wrap_up import WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402

# -- the steps Pilot shows: the driver keeps them ------------------------------

def watching(loop, *methods):
    """The active steps each time one of `methods` is called on `loop`, as
    (method, codes) — what Pilot would show while it runs."""
    seen = []
    for name in methods:
        real = getattr(loop, name)

        def spy(*args, _real=real, _name=name, **kwargs):
            seen.append((_name, [s["code"] for s in
                                 loop.state.get("progress") or []
                                 if s["state"] == "active"]))
            return _real(*args, **kwargs)
        setattr(loop, name, spy)
    return seen


def test_a_run_seeds_its_steps_and_takes_them_in_order():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         repo_root=repo)
        seeded = []
        r.on_start = lambda: seeded.append(load_state(slice_dir)["progress"])
        seen = watching(r, "_spawn", "_run_gate", "_run_sweep_cmd")
        assert run_to_exit(r) == 0
        # on disk before the start is reported, for the first `wait`: every
        # step the run will take, each with its kind, the full test run and
        # the slice review after the phases (AIWF-199, AIWF-290)
        assert seeded == [[
            {"code": "P1.code", "label": "P1 · First", "state": "pending",
             "kind": "code-writer"},
            {"code": "P2.code", "label": "P2 · Second", "state": "pending",
             "kind": "code-writer"},
            {"code": "sweep", "label": "Full test run", "state": "pending",
             "kind": "sweep"},
            {"code": "review", "label": "Slice review", "state": "pending",
             "kind": "review"},
            {"code": "wrap-up", "label": "Wrap-up", "state": "pending",
             "kind": "wrap-up"},
            {"code": "docs", "label": "Doc phase", "state": "pending",
             "kind": "docs"},
            {"code": "delivery", "label": "Delivery", "state": "pending",
             "kind": "delivery"},
            {"code": "acceptance", "label": "Acceptance", "state": "pending",
             "kind": "acceptance"}]]
        # one step at a time: the gate is its code round's, the sweep its
        # own
        assert seen == [
            ("_spawn", ["P1.code"]), ("_run_gate", ["P1.code"]),
            ("_spawn", ["P2.code"]), ("_run_gate", ["P2.code"]),
            ("_run_sweep_cmd", ["sweep"]), ("_run_sweep_cmd", ["sweep"]),
            ("_run_sweep_cmd", ["sweep"]), ("_spawn", ["review"]),
            ("_spawn", ["docs"]), ("_spawn", ["acceptance"])]
        state = load_state(slice_dir)
        assert progress_of(state) == [
            ("P1.code", "done"), ("P2.code", "done"), ("sweep", "done"),
            ("review", "done"), ("wrap-up", "done"), ("docs", "done"),
            ("delivery", "done"), ("acceptance", "done")]
        assert [s["label"] for s in state["progress"]][2:4] == [
            "Full test run", "Slice review"]


def test_each_step_carries_the_time_the_driver_started_it():
    """What `wait`'s `running` line counts from: on disk as each step goes
    active, so a `wait` returning in a session names it with its time."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        said = []
        real = r._spawn

        def spawn(*args, **kwargs):
            said.append(pilot_steps.active_summary(
                load_state(slice_dir)["progress"]))
            return real(*args, **kwargs)
        r._spawn = spawn
        before = datetime.now().astimezone()
        assert run_to_exit(r) == 0
        after = datetime.now().astimezone()
        assert said == ["P1 code, <1m", "review, <1m", "docs, <1m",
                        "acceptance, <1m"]
        progress = load_state(slice_dir)["progress"]
        # the wrap-up, with nothing to do, never started
        times = [datetime.fromisoformat(s["started"]) for s in progress
                 if s["code"] != "wrap-up"]
        assert [s["code"] for s in progress] == [
            "P1.code", "sweep", "review", "wrap-up", "docs", "delivery",
            "acceptance"]
        assert times == sorted(times) and before <= times[0] \
            and times[-1] <= after


def test_a_red_gate_and_a_review_with_issues_take_rounds_of_their_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        script = [V["exec_done"], FIXER_ISSUES,           # red → the fixer
                  V["exec_done"],                          # → gate fix
                  V["review_issues"], V["exec_done"],      # → fix phase P2
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        seen = watching(r, "_spawn")
        assert run_to_exit(r) == 0
        # the gate's test-fixer is no step of its own: it runs in the code
        # step before it
        assert [codes for _, codes in seen][:6] == [
            ["P1.code"], ["P1.code"], ["P1.code-2"], ["review"],
            ["P2.code"], ["review-2"]]
        state = load_state(slice_dir)
        assert [(s["code"], s["label"]) for s in state["progress"]][:6] == [
            ("P1.code", "P1 · First"), ("P1.code-2", "P1 · code 2"),
            ("sweep", "Full test run"), ("review", "Slice review"),
            ("P2.code", "P2 · Resolve slice review 1's findings in app"),
            ("review-2", "Slice review 2")]
        assert all(s["state"] == "done" for s in state["progress"])
        # each repeat round opens with what the one before left unsettled,
        # in the loop's words where no agent ruled: the red gate, and a
        # review with no findings listed
        assert whys(state) == {
            "P1.code-2": "The gate went red: kc project test --project app",
            "review-2": "The reviewer found blocking issues"}
        assert "why_next" not in state or not state["why_next"]


def test_a_fix_rounds_why_is_the_findings_that_funded_it():
    findings = [dict(REVIEW_FINDINGS[0], summary="wrong branch on empty "
                     "input."),
                REVIEW_FINDINGS[1],
                dict(REVIEW_FINDINGS[0], id="F3", severity="Blocker",
                     summary="the migration drops the index")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        issues = ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                                    "findings": findings})
        again = ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                                   "findings": [dict(findings[0],
                                                     impact="advisory"),
                                                *findings[1:]]})
        script = [V["exec_done"],
                  issues, V["exec_done"],               # round 1: automatic
                  again, V["exec_done"],                # round 2: F3 alone
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert whys(state) == {
            # the blocking findings' own summaries, the advisory one left out
            "review-2": "wrong branch on empty input; the migration drops "
                        "the index",
            # the findings round 2 funded, and no other
            "review-3": "the migration drops the index"}
        assert step_lists.review_why({"outcome": "issues", "findings": findings},
                                     ("F1", "F2")) \
            == "wrong branch on empty input; stale comment"


def test_a_why_is_one_line_cut_at_pilots_limit_before_it_is_kept():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        long = "a finding " * 20
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                                     "findings": [dict(REVIEW_FINDINGS[0],
                                                       summary=long)]}),
                  V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        why = whys(load_state(slice_dir))["review-2"]
        assert len(why) == 120 and why.endswith("…")
        assert why == " ".join(long.split())[:119] + "…"


def test_the_full_run_delivery_and_acceptance_open_repeat_rounds_with_why():
    """The full run's round past the first opens at its sweep, with the red
    phase it follows; Acceptance's at its next round, with the test
    agent's line, else the loop's words naming what it appended. The run that
    stands opens no round for those findings, and no line waits for one."""
    for given in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
            findings = {"outcome": "findings", "summary": "one blocking"}
            if given:
                findings["why"] = "The push check fails on the held repo"
            script = [V["exec_done"], FIXER_IN_SLICE,
                      (*V["exec_done"], mends()), V["review_signoff"],
                      V["doc_done"],
                      ("test-agent", findings, append_phase("3", "The fix")),
                      V["exec_done"], V["review_signoff"],
                      *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo,
                             sweep_reds={(PROJECT, "test")})
            assert run_to_exit(r) == 0
            assert not r.script
            state = load_state(slice_dir)
            assert [c for c, _ in progress_of(state)] == [
                "P1.code", "sweep", "P2.code", "sweep-2", "review", "wrap-up",
                "docs", "delivery", "acceptance", "P3.code", "review-2",
                "docs-2", "delivery-2", "acceptance-2"]
            assert whys(state) == {
                "sweep-2": "Follows P2, for full test run 1's red: "
                           f"repo/{PROJECT} test",
                "docs-2": "Follows P3", "delivery-2": "Follows P3",
                "acceptance-2": (
                    "The push check fails on the held repo" if given
                    else "Acceptance appended P3")}
            assert not state.get("why_next")


def test_a_sweep_nothing_ruled_on_says_what_moved_since_the_last():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [])
        heads = {str(repo): "def456"}
        assert r._resweep_why(heads) is None
        r.state["gate_sweep"] = {"run": 2, "commits": {str(repo): "abc123"}}
        assert r._resweep_why(heads) == \
            "The tree moved in repo since full test run 2"
        r.state["gate_sweep"]["commits"] = dict(heads)
        assert r._resweep_why(heads) == \
            "A gate ruling full test run 2 waived was withdrawn"


def test_a_resume_over_a_moved_tree_opens_its_sweep_with_what_moved():
    """The run is killed with a red on record and nothing done about it, and
    the operator commits the fix by hand: no ruling and no red phase says why
    the sweep runs again, so its step carries the loop's own words for it
    (`_resweep_why`)."""
    def killed(sweep):
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        r._sweep_reds = killed
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(r) == 130
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.head = "def456"
        assert run_to_exit(r) == 0
        assert whys(load_state(slice_dir)) == {
            "sweep-2": "The tree moved in repo since full test run 1"}


def test_a_first_rounds_step_carries_no_why_left_waiting_for_it():
    """A stop before a track's first round leaves its line waiting; the
    round-1 step takes it off and carries none, nor the caller's own."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state["progress"] = []
        r._why_next("P1", "Resumed after the run stopped: blocked")
        r._why_next("check", "Resumed after the run stopped: timeout")
        r._progress_start("code", 1, "P1 · First", "1", track="P1")
        r._progress_start("sweep", 1, "Full test run", track="check",
                          why="The tree moved in repo since full test run 1")
        assert [s["code"] for s in r.state["progress"]] == ["P1.code",
                                                            "sweep"]
        assert whys(r.state) == {}
        assert not r.state["why_next"]


def test_the_round_a_resume_starts_follows_the_stop():
    with tempfile.TemporaryDirectory() as tmp:
        # an operator question: the writer's next round takes up the answer
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [("code-writer", {
            "outcome": "question", "summary": "which registry?"})],
            repo_root=repo)
        assert run_to_exit(r) == 4
        assert load_state(slice_dir)["why_next"] == {
            "P1": step_lists.QUESTION_WHY}
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert whys(state) == {"P1.code-2": "Follows the operator's answer to "
                                            "the question the run stopped on"}
        assert not state["why_next"]
    with tempfile.TemporaryDirectory() as tmp:
        # a fix phase's writer stopped inside its round: its next round
        # follows the stop, and the review after it the findings
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], ("code-reviewer", {
                "outcome": "issues", "summary": "gaps",
                "findings": REVIEW_FINDINGS}),
            ("code-writer", {"outcome": "blocked", "summary": "no creds"})],
            repo_root=repo)
        assert run_to_exit(r) == 3
        assert load_state(slice_dir)["why_next"] == {
            "review": "wrong branch on empty input",
            "P2": "Resumed after the run stopped: blocked"}
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P2")
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert [c for c, _ in progress_of(state)][:6] == [
            "P1.code", "sweep", "review", "P2.code", "P2.code-2", "review-2"]
        assert whys(state) == {
            "P2.code-2": "Resumed after the run stopped: blocked",
            "review-2": "wrong branch on empty input"}
        assert not state["why_next"]
    with tempfile.TemporaryDirectory() as tmp:
        # the driver's own question after a review: the review after the
        # fix phases the answer funds takes it up
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_issues"], V["exec_done"],
            V["review_issues"]], repo_root=repo)
        assert run_to_exit(r) == 4
        assert load_state(slice_dir)["why_next"] == {
            "review": step_lists.QUESTION_WHY}
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert whys(load_state(slice_dir)) == {
            "review-2": "The reviewer found blocking issues",
            "review-3": step_lists.QUESTION_WHY}


def test_a_stopped_runs_active_step_says_where_it_stopped():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], ("test-fixer", {"outcome": "blocked",
                                            "summary": "no database"})],
            repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 3
        assert progress_of(load_state(slice_dir)) == [
            ("P1.code", "done"), ("sweep", "active"), ("review", "pending"),
            ("wrap-up", "pending"), ("docs", "pending"),
            ("delivery", "pending"), ("acceptance", "pending")]
        # the resume's sweep is the next one: the first is over
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                         repo_root=repo)
        seen = watching(r, "_run_sweep_cmd")
        assert run_to_exit(r) == 0
        assert seen[0] == ("_run_sweep_cmd", ["sweep-2"])
        assert [c for c, _ in progress_of(load_state(slice_dir))][1:3] == [
            "sweep", "sweep-2"]
        assert whys(load_state(slice_dir)) == {
            "sweep-2": "Resumed after the run stopped: blocked"}


def test_a_red_phase_goes_in_before_the_seeded_slice_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        script = [V["exec_done"], FIXER_IN_SLICE,
                  (*V["exec_done"], mends()), V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo,
                         sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        assert [c for c, _ in progress_of(state)] == [
            "P1.code", "sweep", "P2.code", "sweep-2", "review", "wrap-up",
            "docs", "delivery", "acceptance"]
        assert state["progress"][2]["label"] == \
            f"P2 · Resolve the full test run's red in {PROJECT}"


def test_a_phase_appended_before_the_full_run_goes_in_ahead_of_it():
    """AIWF-199: the seeded sweep is the first pending step of no phase, so
    a phase the plan gains while the phases run is listed before it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First")])
        script = [(*V["exec_done"], append_phase("2", "Found on the way")),
                  V["exec_done"], V["review_signoff"],
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [c for c, _ in progress_of(load_state(slice_dir))] == [
            "P1.code", "P2.code", "sweep", "review", "wrap-up", "docs",
            "delivery", "acceptance"]


def test_the_wrap_ups_step_covers_its_session_and_its_gate():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
        seen = watching(r, "_wrap_up_session", "_run_doc_gate",
                        "_land_doc_branch")
        assert run_to_exit(r) == 0
        assert seen == [("_wrap_up_session", ["wrap-up"]),
                        ("_run_doc_gate", ["wrap-up"]),
                        ("_land_doc_branch", ["docs"]),
                        ("_run_doc_gate", ["delivery"])]
        assert progress_of(load_state(slice_dir))[-4:] == [
            ("wrap-up", "done"), ("docs", "done"), ("delivery", "done"),
            ("acceptance", "done")]
    # no doc phase, and nothing in the report for the wrap-up: reached, done
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(doc=False))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     V["test_clean"]],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        progress = load_state(slice_dir)["progress"]
        assert progress_of(load_state(slice_dir)) == [
            ("P1.code", "done"), ("sweep", "done"), ("review", "done"),
            ("wrap-up", "done"), ("delivery", "done"), ("acceptance", "done")]
        # reached unrun, it has no time of its own; the steps that ran have
        assert ["duration" in s for s in progress] == [
            True, True, True, False, True, True]


def test_a_resume_keeps_the_list_it_finds():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="executor")
        state["progress"] = [
            {"code": "P1.code", "label": "P1 · as the run began",
             "state": "active"},
            {"code": "P1.review", "label": "P1 · review", "state": "pending"},
            {"code": "wrap-up", "label": "Wrap-up", "state": "pending"}]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        progress = load_state(slice_dir)["progress"]
        # a list from before 0.10.145 keeps its phase's review step, done
        # with the merge, and has the steps after it as this driver takes them
        assert [(s["code"], s["label"]) for s in progress] == [
            ("P1.code", "P1 · as the run began"),
            ("P1.code-2", "P1 · code 2"), ("P1.review", "P1 · review"),
            ("sweep", "Full test run"), ("review", "Slice review"),
            ("wrap-up", "Wrap-up"), ("docs", "Doc phase"),
            ("delivery", "Delivery"), ("acceptance", "Acceptance")]
        assert all(s["state"] == "done" for s in progress)


def test_a_resume_times_the_step_it_stopped_in_from_its_own_start():
    """Days a run stood stopped are no time in its step: the resume
    restarts the active step's clock before the start is reported — an
    older loop's step, with no time, gets one."""
    for started in ("2026-01-01T00:00:00+00:00", None):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            state = resume_state(PROJECT, stage="gate")
            step = {"code": "P1.code", "label": "P1 · First",
                    "state": "active"}
            if started is not None:
                step["started"] = started
            state["progress"] = [
                step, {"code": "P1.review", "label": "P1 · review",
                       "state": "pending"}]
            (slice_dir / "state.json").write_text(json.dumps(state))
            r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            seen = []
            r.on_start = lambda seen=seen, slice_dir=slice_dir: seen.append(
                load_state(slice_dir)["progress"][0])
            before = datetime.now().astimezone()
            assert run_to_exit(r) == 0
            [first] = seen
            assert (first["code"], first["state"]) == ("P1.code", "active")
            assert datetime.fromisoformat(first["started"]) >= before


def test_a_resume_of_a_run_with_no_list_seeds_one():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", PROJECT, True), ("2", "Second")])
        state = resume_state(PROJECT)
        state.update(known_phases=["1", "2"], phases={})
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        seeded = []
        r.on_start = lambda: seeded.append(load_state(slice_dir)["progress"])
        assert run_to_exit(r) == 0
        assert [(s["code"], s["label"], s["state"]) for s in seeded[0]] == [
            ("P1.code", "P1 · First", "done"),
            ("P2.code", "P2 · Second", "pending"),
            ("sweep", "Full test run", "pending"),
            ("review", "Slice review", "pending"),
            ("wrap-up", "Wrap-up", "pending"),
            ("docs", "Doc phase", "pending"),
            ("delivery", "Delivery", "pending"),
            ("acceptance", "Acceptance", "pending")]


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
