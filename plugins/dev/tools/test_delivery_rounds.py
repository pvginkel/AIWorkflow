"""Tests for delivery_rounds.py: who delivers in a round, what sends the run into another one, and
the stop on a session that commits behind each.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_delivery_rounds.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_rounds  # noqa: E402
import delivery_told  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, conf, door, logged  # noqa: E402
from testkit_git import local_commit, pushed  # noqa: E402
from testkit_slice import flat, load_state  # noqa: E402


def test_a_session_that_commits_behind_every_delivery_is_stopped():
    """Whatever became of the rollouts: twelve of twelve such sessions had
    their push and their round where each one failed. And another session's
    commit in a shared repo starts no round."""
    for ends in (0, 2):
        with door(ahead=("App",)) as d:
            d.r.commands[FOLLOW] = [ends] * 9
            for n in range(3):
                assert d.deliver() is False
                delivery_rounds.tested(d.r)
                local_commit(d.app, f"src/late{n}.py")
                if n < 2:
                    assert delivery_rounds.owes(d.r)
            try:
                delivery_rounds.owes(d.r)
            except Bailout as bail:
                assert bail.reason == "blocked" and str(d.app) in bail.details
            else:
                raise AssertionError("it goes on for ever")
            # the operator looked: they go out, and may do so twice again
            assert d.deliver() is False and d.out(d.app)
            local_commit(d.app, "src/later.py")
            assert delivery_rounds.owes(d.r)
    with door() as d:       # what a failed rollout kept back counts for none
        d.r.commands[FOLLOW] = [2]
        assert d.deliver() is False and not d.out(d.deploy)
        delivery_rounds.tested(d.r)
        local_commit(d.app, "src/late.py")
        assert delivery_rounds.owes(d.r)
        assert d.r.state["delivery"].get("behind", 0) == 0
    with door(ahead=("Deploy",)) as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        assert d.deliver() is False
        sha = local_commit(d.deploy, "docs/theirs.md")
        assert not delivery_rounds.owes(d.r)
        d.r.state["base_dispatches"] = [{"role": "test-agent", "round": 1,
                                         "commits": [{"repo": str(d.deploy),
                                                      "sha": sha}]}]
        assert delivery_rounds.owes(d.r)


def test_the_stop_on_commits_behind_deliveries_comes_whatever_stopped_between():
    """A stop between a session's round and the question whether the loop goes
    round again had the count start over."""
    with door(ahead=("App",)) as d:
        for n in range(3):
            assert d.deliver() is False
            delivery_rounds.tested(d.r)
            sha = local_commit(d.app, f"src/behind{n}.py")
            d.r.state.setdefault("base_dispatches", []).append(
                {"role": "test-agent", "round": n + 1, "commits": [
                    {"repo": str(d.app), "sha": sha}]})
        # each round but the first opened with no such question before it, and
        # so would the next one, or the question is asked as ever
        d.r._save_state()
        for asks in (d.deliver, lambda: delivery_rounds.owes(d.r)):
            d.r.state = load_state(d.slice_dir)
            try:
                asks()
            except Bailout as bail:
                assert "commits came in behind 3 deliveries" in bail.details
            else:
                raise AssertionError("it did not stop")
        # a person's own commit over a stop is none of them
        assert d.deliver() is False
        local_commit(d.app, "src/by-hand.py")
        assert d.deliver() is False
        assert d.r.state["delivery"]["behind"] == 0


# -- where the acceptance session delivers -------------------------------------

def test_the_session_delivers_where_the_driver_cannot():
    by_hand = "## Push order\n\n- by hand — the stage's first deploy"

    def conflicts(d):
        pushed(d.app_far, "src/slice.py", "theirs\n")

    for config, plan, before, why in (
            (conf(app=("before",), deploy=()), "", None,
             "the project names no command that follows a build"),
            (conf(app=("before", "follow")), by_hand, None,
             "the plan has it delivered by hand: the stage's first deploy"),
            (conf(app=("before", "follow")), "", conflicts,
             "origin was not taken in: App, git's rebase did not finish")):
        with door(config, plan=plan) as d:
            if before:
                before(d)
            assert d.deliver() is False
            assert d.rounds[-1]["outcome"] == "agent"
            assert d.rounds[-1]["why"].startswith(why), d.rounds[-1]["why"]
            assert not d.rows and d.r.devlock.held
            assert f"{SCAN} App" in d.r.did, "gated and checked all the same"
            assert not delivery_rounds.by_driver(d.r)
            said = delivery_told.told(d.r)
            assert "What the project's checks before the push wrote" in said
            assert "The driver delivers" not in said


def test_a_repo_origin_is_left_out_of_mid_round_is_the_sessions_and_it_is_told():
    """The first repo's build commits what the second cannot be rebased
    onto."""
    with door() as d:
        d.r.commands[FOLLOW] = [
            lambda *_: pushed(d.deploy_far, "src/slice.py", "theirs\n") and 0]
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent"
        assert d.out(d.app) and not d.out(d.deploy)
        out = f"{d.app}: `{d.head(d.app)[:12]}` is on origin/main"
        said = flat(delivery_told.told(d.r))
        assert "This slice's pushes, and the waits for what they start, are " \
            "yours: origin was not taken in: Deploy" in said
        assert "These are out already" in said and out in said
        # a round after a stop pushed nothing itself, and says it too
        d.r.state["delivery"]["rounds"][-1]["outcome"] = "agent"
        d.again()
        assert d.deliver() is False and not d.rounds[-1]["pushes"]
        assert out in flat(delivery_told.told(d.r))


def test_the_projects_first_table_is_gone_by_once_the_run_has_it():
    """Origin brings it while the slice runs, and the session delivered with no
    word of why (review of P1's last fixes). A resume would have read it."""
    with door(conf(table=False)) as d:
        assert not d.r.cfg.follows, "as the driver started"
        pushed(d.app_far, ".aiworkflowrc", conf(app=("before", "follow")))
        assert d.deliver() is False
        assert [row["outcome"] for row in d.rows] == ["delivered"] * 2
        assert d.r.did.index(f"{SCAN} App") < d.r.did.index("push App") \
            < d.r.did.index(f"{FOLLOW} App")
        assert len(logged(d, "the run goes by it from here on")) == 1
    # one that was there stays as it was read then
    with door() as d:
        assert d.r.cfg.follows
        pushed(d.app_far, ".aiworkflowrc", conf().replace(FOLLOW, "another"))
        assert d.deliver() is False
        assert f"{FOLLOW} App" in d.r.did and "another App" not in d.r.did


def test_a_first_table_that_rests_on_another_lease_waits_for_the_next_start():
    with door(conf(table=False, lease=False)) as d:
        assert not d.r.cfg.follows
        pushed(d.app_far, ".aiworkflowrc", conf())
        assert d.deliver() is False
        assert d.rounds[-1]["outcome"] == "agent" and not d.rows
        why = ("`.aiworkflowrc` gained its `[delivery]` table after this driver "
               "started, and its `lease` is not what the driver started with")
        assert f"are yours: {why}" in flat(delivery_told.told(d.r))
        assert logged(d, f"[delivery] {why}")
        d.again()
        assert d.deliver() is False
        assert [row["outcome"] for row in d.rows] == ["delivered"] * 2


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
