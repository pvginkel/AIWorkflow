"""Tests for Delivery in a whole run, from its first phase to its end: the rounds that a finding, a
commit or a phase brings behind the first one, and what each session is asked for.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_whole_run.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import testkit_slice  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    conf,
    door,
    entries,
    fixer,
    lists_red,
    prompts,
    quiet,
)
from testkit_git import pushed  # noqa: E402
from testkit_loop import ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import append_phase, flat, load_state, make_slice, rc  # noqa: E402


def whole_run(tmp, config, script, plan="", **kw):
    """A run from its first phase over the scripted loop's fake git, which
    counts what is merged and not pushed."""
    slice_dir, repo = make_slice(tmp, config=config)
    if plan:
        text = (slice_dir / "plan.md").read_text()
        (slice_dir / "plan.md").write_text(
            text.replace("## Phases\n", f"{plan}\n\n## Phases\n"))
    (Path(tmp) / "specs" / "scripts").mkdir(exist_ok=True)
    r = ScriptedLoop(slice_dir, script, repo_root=repo, **kw)
    r.fake_git.counts_landings = True
    return slice_dir, repo, r


ONE_REPO = conf(deploy=())


def test_a_run_the_driver_delivers_asks_the_test_agent_for_no_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert testkit_slice.pushes(r) == [(str(repo), "main")]
        [prompt] = prompts(r, "test-agent")
        said = flat(prompt)
        assert "The driver delivers this slice, so make no push" in said
        assert "what the push started is over, with nothing red" in said
        assert "has its base branch on origin" not in said
        assert "before this session the driver" not in said
        assert load_state(slice_dir)["run_phase"] == "done"


def test_a_finding_goes_out_in_a_round_of_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             append_phase("2", "The gap")),
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert testkit_slice.pushes(r) == [(str(repo), "main")] * 2
        state = load_state(slice_dir)
        assert [rnd["outcome"] for rnd in state["delivery"]["rounds"]] == [
            "delivered"] * 2


def test_a_commit_the_test_agent_leaves_behind_a_delivery_goes_out_too():
    """Nothing the run made ends in the pod alone: another round takes it,
    with an acceptance round behind it."""
    def commits(loop):
        loop.fake_git.unpushed[str(loop.repo_root)] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            (*V["test_clean"], commits), V["test_clean"]])
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert testkit_slice.pushes(r) == [(str(repo), "main")] * 2


def test_a_commit_a_resumed_test_round_leaves_goes_out_in_a_round_of_its_own():
    """That round is finished before the loop is entered, and the run could
    end on it."""
    def stopped(loop):
        loop.state["in_flight"] = {
            "phase": None, "role": "test-agent", "round": 1,
            "verdict_path": str(loop.slice_dir / "test_phase_result_r1.json"),
            "session": "sess-stopped", "started_at": "t"}
        loop._save_state()
        raise KeyboardInterrupt

    def commits(loop):
        loop.fake_git.unpushed[str(loop.repo_root)] = "1"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"], (*V["test_clean"], stopped)])
        assert quiet(lambda: run_to_exit(r)) == 130
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], commits),
                                     V["test_clean"]],
                         resume=True, repo_root=repo)
        r.fake_git.counts_landings = True
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert testkit_slice.pushes(r) == [(str(repo), "main")]


def test_a_phase_added_at_the_last_moments_still_runs():
    """In the push check's nudge, and beside a delivery (review of W2's fixes,
    advisory 6): there before the session that would rule on it, in a project
    with `test_phase` off too."""
    late = append_phase("2", "Late")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, rc(doc=False), [
            V["exec_done"], V["review_signoff"], V["test_clean"],
            V["exec_done"], V["review_signoff"], V["test_clean"]])
        nudged = []

        def nudge(prompt, *args, **kw):
            if not nudged:
                late(r)
            nudged.append(prompt)
            r.fake_git.unpushed.clear()
        r._nudge = nudge
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert load_state(slice_dir)["phases"]["2"]["status"] == "merged"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(
            tmp, conf(test=False, deploy=()), [
                V["exec_done"], V["review_signoff"],
                V["exec_done"], V["review_signoff"], V["test_clean"]])
        r.commands[FOLLOW] = [lambda *_: late(r) or 0]
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        assert testkit_slice.pushes(r) == [(str(repo), "main")] * 2


def test_with_no_test_phase_the_lease_is_let_go_for_what_a_finding_needs():
    """Delivery took it, and the phase, its review and the docs run for an
    hour and more."""
    held = []

    def looks(loop):
        held.append(loop.devlock.held)
    with door(conf(test=False), ahead=("App",)) as d:
        assert d.runs([
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             lambda loop: looks(loop) or append_phase("2", "It")(loop)),
            (*V["exec_done"], looks), (*V["review_signoff"], looks),
            V["test_clean"]]) == 0
        assert held == [True, False, False]


def test_behind_the_delivery_a_prd_ruling_holds_and_no_rebase_is_owed():
    """That pipeline is still the session's to run. What the driver took of
    origin went out with its push: the line on it speaks of a rebase of the
    session's own."""
    with door(plan="## Driver rulings\n\n- prd app — once dev verifies",
              ahead=("App",)) as d:
        pushed(d.app_far, "src/other.py", "other\n")
        assert d.runs([V["test_clean"]]) == 0
        [said] = map(flat, prompts(d.r, "test-agent"))
        assert "- app — once dev verifies" in said
        assert entries(d, "prd authorized by ruling: app")
        assert d.r.state["test_origin"] and "the rebase there" not in said


def test_a_red_build_after_the_phase_that_fixes_it_is_not_swept_again():
    """The phase has its review and its gate, and the next build is the second
    full run (the plan's §2.2 and R6)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            fixer("issues", "in_slice", target="app"),
            V["exec_done"], V["review_signoff"], V["test_clean"]],
            commands={FOLLOW: [lists_red()]})
        assert quiet(lambda: run_to_exit(r)) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert [rnd["outcome"] for rnd in state["delivery"]["rounds"]] == [
            "back", "delivered"]
        [writer] = [p for role, p in r.prompts if role == "code-writer"][1:]
        assert "for a red of Delivery r1's build of repo at" in flat(writer)
        assert "gates, pushes and builds the slice again" in flat(writer)


def test_a_run_whose_red_phase_changes_nothing_does_not_end_as_delivered():
    def commits_nothing(loop):
        loop.fake_git.counts_landings = False
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], V["review_signoff"],
            fixer("issues", "in_slice", target="app"),
            (*V["exec_done"], commits_nothing), V["review_signoff"]],
            commands={FOLLOW: [lists_red(), lists_red()]})
        assert quiet(lambda: run_to_exit(r)) == 4 and not r.script
        assert [b["reason"] for b in load_state(slice_dir)["bailouts"]] == [
            "delivery_red"]


def test_a_repo_is_owed_a_follow_from_when_a_step_lands_a_commit_there():
    """In a shared repo another session's push can carry it out before Delivery
    looks."""
    seen = []

    def looks(loop):
        seen.append(dict((loop.state.get("delivery") or {}).get(
            "unsettled") or {}))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = whole_run(tmp, ONE_REPO, [
            V["exec_done"], (*V["review_signoff"], looks), V["test_clean"]])
        assert quiet(lambda: run_to_exit(r)) == 0
        assert list(seen[0]) == [str(repo)]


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
