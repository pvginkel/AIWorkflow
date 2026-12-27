"""Tests for delivery_repos.py: whose commits a repo holds over its origin, what of them is out,
whoever pushed it, and what the repo is owed.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_repos.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_repos  # noqa: E402
import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
import slice_commits  # noqa: E402
from testkit_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    by_hand,
    conf,
    door,
    entries,
    prompts,
    steps,
)
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402


def test_a_base_origin_has_no_branch_of_is_owed_its_push_whole():
    """A repo's first push. Its range is the commit alone: a check cannot read
    one that starts at a commit there is not."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        bare = sh(d.app, "remote", "get-url", "origin")
        sh(bare, "update-ref", "-d", "refs/heads/main")
        sh(d.app, "update-ref", "-d", "refs/remotes/origin/main")
        assert d.deliver() is False and d.out(d.app)
        assert [row["outcome"] for row in d.rows] == ["delivered"]
        assert {env["DEV_PUSH_RANGE"] for _, _, env in d.r.command_calls} == {
            d.head(d.app)}


def test_a_held_repo_is_reported_and_keeps_no_other_from_its_push():
    """App comes first in the order and is held (review of W3, advisory 23)."""
    with door(plan="## Push holds\n\n- app — the operator's") as d:
        assert d.deliver() is False
        assert not d.out(d.app) and d.out(d.deploy)
        entries = json.loads((d.slice_dir / "close-out.json").read_text()
                             )["entries"]
        assert [e["headline"] for e in entries] == [
            "Push App by hand when its hold lifts"]


def test_what_another_hand_pushed_is_followed_and_told_as_theirs():
    """The operator, after three refusals, and the acceptance session, in a
    round it delivered: the build is theirs too, and a red of it is routed."""
    def refused(d):
        real = d.r._git_attempt
        d.r._git_attempt = lambda *args, root: (
            (1, "no") if args[0] == "push" else real(*args, root=root))
        d.stops("blocked", question=False)

    def conflicts(d):
        pushed(d.app_far, "src/slice.py", "theirs\n")
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        sh(d.app, "rebase", "-q", "-X", "theirs", "origin/main")

    for left in (refused, conflicts):
        with door(ahead=("App",)) as d:
            left(d)
            sh(d.app, "push", "-q", "origin", "main")
            r = d.again()
            assert d.deliver() is False
            assert "push App" not in r.did
            assert r.did.count(f"{FOLLOW} App") == 1
            row = d.rows[-1]
            assert (row["commit"], row["outcome"]) == (
                d.head(d.app), "delivered")
            assert r.command_calls[-1][2]["DEV_PUSH_COMMIT"] == row["commit"]
            said = flat(delivery_told.told(r))
            assert "it was not the driver that pushed it" in said
            assert "NOT FOLLOWED" not in said
            # and once followed it is owed nothing more
            assert d.deliver() is False
            assert r.did.count(f"{FOLLOW} App") == 1


def test_a_repo_held_once_its_push_is_out_is_followed_and_not_said_to_be_held():
    with door(ahead=("App",)) as d:
        d.r.commands[FOLLOW] = [3, 3]
        d.stops("blocked", question=False)
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — the operator's\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert r.did.count(f"{FOLLOW} App") == 1
        assert [row["outcome"] for row in d.rows] == ["delivered"]
        assert "held by the plan" not in delivery_told.told(r)


def test_the_lease_is_not_taken_for_nothing():
    """With no push to make and none to wait for, whoever needs the stage
    takes it."""
    for ahead, taken in ((("App",), True), ((), False)):
        with door(conf(test=False), ahead=ahead) as d:
            assert d.deliver() is False
            assert d.r.devlock.held is taken


# -- what a repo is owed, whoever pushed it ------------------------------------

def test_a_push_of_another_hand_behind_a_failed_rollout_is_followed():
    """The operator's, over the session's `blocked`, or another session's while
    it works: the run ended with that build followed by nobody (review of W4's
    fixes)."""
    blocked = ("test-agent", {"outcome": "blocked", "summary": "it is down"})
    clean = V["test_clean"]
    for config in (None, conf(test=False)):
        with door(config) as d:
            assert d.runs([blocked], commands={FOLLOW: [2]}) == 3
            d.r.state = load_state(d.slice_dir)
            by_hand(d.deploy)
            assert d.runs([clean], at=d.r.state["run_phase"]) == 0
            # its own build first, then what it may have cured, then the session
            assert steps(d) == [f"{FOLLOW} Deploy", f"{FOLLOW} App",
                                "test-agent"]
            assert "it was not the driver that pushed it" in \
                prompts(d.r, "test-agent")[-1]
        with door(config) as d:
            pushes_it = (*clean, lambda loop, d=d: by_hand(d.deploy))
            assert d.runs([pushes_it, clean], commands={FOLLOW: [2]}) == 0
            assert steps(d)[-4:] == ["test-agent", f"{FOLLOW} Deploy",
                                     f"{FOLLOW} App", "test-agent"]


def test_a_push_made_before_a_round_came_to_it_is_followed():
    """Over the stop on a check, and of a repo the plan holds: nobody followed
    the build, and the session was told that nothing was left to push."""
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        d.r.commands[SCAN] = [1]
        d.stops("delivery_hold")
        by_hand(d.app)
        d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"], "and no full test run"
        assert "it was not the driver that pushed it" in delivery_told.told(d.r)
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    for lifted in (False, True):
        with door(plan=hold) as d:
            assert d.deliver() is False and not d.out(d.deploy)
            delivery_rounds.tested(d.r)
            by_hand(d.deploy)
            if lifted:
                plan = d.slice_dir / "plan.md"
                plan.write_text(plan.read_text().replace(hold, ""))
            assert delivery_rounds.owes(d.r)
            d.r.did.clear()
            assert d.deliver() is False
            assert steps(d) == [f"{FOLLOW} Deploy"]


def test_what_a_shared_repo_holds_of_others_is_none_of_the_slices():
    """Another session's commit there is neither pushed nor followed, and a
    commit of the slice's under it is followed where it stands on origin."""
    with door() as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        d.merges("2", d.deploy, "chart/slice.yaml")
        assert d.deliver() is False and d.out(d.deploy)
        delivery_rounds.tested(d.r)
        local_commit(d.deploy, "docs/theirs.md")
        assert not delivery_rounds.owes(d.r)
        d.merges("3", d.app)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App"]
        # and one that another session pushes, theirs unpushed on top
        d.merges("4", d.deploy, "chart/more.yaml")
        delivery_repos.note(d.r)
        mine = d.head(d.deploy)
        by_hand(d.deploy)
        local_commit(d.deploy, "docs/theirs-too.md")
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} Deploy"]
        assert d.rows[-1]["commit"] == mine


def test_a_commit_a_phase_made_outside_its_target_is_the_slices_to_push():
    """P2 worked on App and made a commit in Deploy, which sessions share."""
    with door(ahead=()) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        made = local_commit(d.deploy, "chart.yaml")
        assert not delivery_repos._slices(d.r, d.deploy, "main")
        d.r.state["phases"]["2"] = {
            "status": "merged", "target": PROJECT, "outside_commits": [
                {"repo": str(d.deploy), "sha": made}, "no commit"]}
        assert slice_commits.own(d.r, d.deploy) == {made}
        assert delivery_repos._slices(d.r, d.deploy, "main")


def test_a_repo_held_since_its_push_is_followed_under_the_lease():
    """Its rollout is still to come, and after a stop another slice could have
    the stage by then."""
    def killed(*_):
        raise KeyboardInterrupt
    with door(ahead=("App",), commands={FOLLOW: [killed]}) as d:
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases\n", "## Push holds\n\n- app — not now\n\n"
                           "## Phases\n"))
        r = d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"] and r.leased == [True]


# -- a push that the driver did not make ---------------------------------------

def test_what_a_step_commits_and_somebody_pushes_before_its_end_is_followed():
    """The driver looks at what origin lacks as each step ends, and by then
    there was nothing: a phase's commit, the wrap-up's and the docs'."""
    def lands(d, role):
        if role == "phase":
            d.merges("2", d.deploy)
            return
        sha = local_commit(d.deploy, "docs/page.md")
        made = [{"repo": str(d.deploy), "sha": sha}]
        if role == "wrap-up":
            d.r.state["base_dispatches"] = [
                {"role": role, "round": 1, "commits": made}]
        else:
            d.r.state["doc_phase"] = {"stage": "done", "commits": made}

    for shared in (False, True):
        for role in ("phase", "wrap-up", "docs"):
            with door(ahead=("App",)) as d:
                d.r._is_shared = lambda root, d=d, on=shared: (
                    on and Path(root) == d.deploy)
                lands(d, role)
                by_hand(d.deploy)
                assert d.deliver() is False
                assert steps(d) == ["push App", f"{FOLLOW} App",
                                    f"{FOLLOW} Deploy"], (role, shared)
                assert ["by" in row for row in d.rows
                        if row["repo"] == str(d.deploy)] == [True]


def test_another_sessions_push_out_of_a_shared_repo_is_none_of_the_slices():
    with door(ahead=("App",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        local_commit(d.deploy, "docs/theirs.md")
        by_hand(d.deploy)
        assert d.deliver() is False
        assert steps(d) == ["push App", f"{FOLLOW} App"]
        assert not delivery_rounds.owes(d.r)
        # nor is one behind the slice's own, which is out by then
        d.merges("2", d.deploy)
        d.r.did.clear()
        assert d.deliver() is False
        assert steps(d) == ["push Deploy", f"{FOLLOW} Deploy"]
        delivery_rounds.tested(d.r)
        local_commit(d.deploy, "docs/theirs-too.md")
        by_hand(d.deploy)
        assert not delivery_rounds.owes(d.r)


def test_a_held_repo_that_is_out_in_part_is_followed():
    """Its first commit is pushed by hand and a second one lands: the run ended
    with that build followed by nobody."""
    hold = "## Push holds\n\n- ../Deploy — its cluster is down"
    for late in (False, True):
        with door(plan=hold) as d:
            d.merges("2", d.deploy, "chart/one.yaml")
            if late:
                assert d.deliver() is False
                delivery_rounds.tested(d.r)
            by_hand(d.deploy)
            d.merges("3", d.deploy, "chart/more.yaml")
            assert not late or delivery_rounds.owes(d.r)
            d.r.did.clear()
            assert d.deliver() is False
            assert f"{FOLLOW} Deploy" in steps(d) and not d.out(d.deploy)
            assert entries(d, "Push Deploy by hand when its hold lifts")


def test_a_push_the_session_makes_behind_the_drivers_is_followed():
    """Its dispatch asks for none, and nobody watched that build."""
    with door(ahead=("App",)) as d:
        clean = V["test_clean"]
        more = (*clean, lambda loop: (
            local_commit(d.app, "src/late.py"), by_hand(d.app)))
        assert d.runs([more, clean]) == 0
        assert steps(d) == ["push App", f"{FOLLOW} App", "test-agent",
                            f"{FOLLOW} App", "test-agent"]
        assert d.rows[-1]["by"] == "another hand"


def test_a_clone_made_anew_still_has_its_last_push_followed():
    """No log of git's says who pushed it then: what stood there unpushed is on
    record for this, and is saved as the step ends."""
    with door(ahead=("App",)) as d:
        delivery_repos.note(d.r)
        by_hand(d.app)
        sh(d.app, "reflog", "expire", "--expire=now", "--all")
        d.again()
        assert d.deliver() is False
        assert steps(d) == [f"{FOLLOW} App"]
        assert d.rows[-1]["by"] == "another hand"


def test_a_page_of_an_earlier_run_of_the_docs_goes_out_of_a_shared_repo():
    """A phase came behind it, and the docs of that one had nothing to say
    there: taken for another session's, it was never pushed, and the run ended
    clean."""
    with door(ahead=("App",)) as x:
        x.r._is_shared = lambda root: Path(root) == x.deploy
        page = local_commit(x.deploy, "docs/slice.md")
        x.r.state["doc_phase"] = {"commits": [], "earlier": [
            {"commits": [{"repo": str(x.deploy), "sha": page}]}]}
        assert x.deliver() is False
        assert x.r._all_out() and x.out(x.deploy)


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
