"""Tests for fixes_round.py: what of Delivery the fixes pass takes as a run does and where it goes
its own way, a rollout looked at again, and an error outside the code.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_round.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import testkit_delivery  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, WRAP, fixer, fixes, lists_red, pushes  # noqa: E402
from testkit_fixes import FIXES  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    GO,
    LEAVE,
    SIB,
    TWO,
    conf,
    fix,
    fixing,
    labels,
    raises,
    refuses,
)
from testkit_git import commit_file, local_commit, sh  # noqa: E402
from testkit_slice import rc  # noqa: E402

# Projects whose fixes nothing follows: a table that names no `follow`, no
# table, and one that says nothing of a delivery at all.
BARE = conf(app=("before",), sib=("before",)), conf(table=False), rc()


def test_the_plans_order_is_the_order_the_fixes_go_out_in():
    with fixing(fixes=TWO, plan="## Push order\n\n- app — its image comes "
                                f"first\n- ../{SIB}") as p:
        p.delivers()
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}",
                           f"push {SIB}", f"{FOLLOW} {SIB}"]


def test_a_slice_delivered_by_hand_has_its_fixes_delivered_by_the_driver():
    with fixing(plan="## Push order\n\n- by hand — the stage's first deploy"
                ) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_project_that_names_no_command_to_follow_has_its_fixes_pushed():
    for config in BARE:
        with fixing(config) as p:
            assert p.delivers() == {"B1": "landed"}
            assert p.steps[-1] == f"push {APP}"
            assert p.out(APP) == [fix("B1")]
            assert p.pushes == [(APP, True, "pushed")]
            assert "pass's gate green over it (delivery_gate_r" in p.did("B1")
            assert p.did("B1").endswith(
                "pushed, with no command that follows what it starts")
            assert p.entry("B1")["strike"]["commit"] == p.head(APP)


def test_a_project_that_does_not_push_keeps_its_fixes_and_says_so():
    with fixing(conf(app=("before", "follow"), push=False)) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.r.did == [f"gate {APP}", f"{SCAN} {APP}"]
        assert p.out(APP) == [] and p.subjects(APP) == [fix("B1")]
        assert not sh(p.repos[APP], "branch", "--list", FIXES)
        did = p.did("B1")
        assert "gate green over it (delivery_gate_r" in did
        assert "not pushed" in did and "pushed, " not in did
        assert "not on its upstream, so no commit is recorded" in did
        assert not p.entry("B1")["strike"].get("commit")


def test_a_repo_ahead_of_its_origin_with_nothing_of_the_pass_is_left_alone():
    """Another repo of the run that another session committed in: what stands
    there is that session's to gate and to push."""
    with fixing() as p:
        theirs = local_commit(p.repos[SIB], "theirs.yaml")
        assert p.delivers() == {"B1": "landed"}
        assert not [step for step in p.r.did if SIB in step]
        assert p.out(SIB) == [] and p.head(SIB) == theirs
        assert p.pushes == [(APP, True, "delivered")]


def test_the_projects_wrapper_makes_the_push_and_origin_says_that_it_did():
    """It exits other than 0 after a push that went out."""
    with fixing(conf(app=("push", "follow")),
                commands={WRAP: [pushes(1)]}) as p:
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{WRAP} {APP}", f"{FOLLOW} {APP}"]
        assert p.out(APP) == [fix("B1")]


def test_a_first_table_that_origin_brings_is_the_passs_too():
    with fixing(conf(table=False)) as p:
        assert p.delivers(prep=lambda r: r.cfg, also=[
            p.moves(APP, ".aiworkflowrc", conf())]) == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_gate_past_its_time_runs_once_more_and_then_leaves_them_out():
    with fixing(delivery_gates=["timeout"]) as p:
        assert p.delivers() == {"B1": "landed"}
    with fixing(delivery_gates=["timeout"] * 2) as p:
        assert p.delivers() == {"B1": "carded"}
        assert p.r.did == [f"gate {APP}"] * 2 and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "timed out" in p.card("B1")


def test_a_branch_that_moved_behind_its_gate_is_gated_again():
    """A commit made there while the other repo's gate ran."""
    with fixing(fixes=TWO) as p:
        # the fourth gate is the last one before the first push
        assert p.delivers(prep=lambda r: r.gate_at.update(
            {4: lambda _: local_commit(p.repos[SIB], "late.txt")})) == {
                "B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1"), "local: late.txt"]


def test_a_commit_taken_off_origin_is_not_put_back_by_the_fixes():
    """While the sibling's build ran somebody took a commit off App's origin, on
    which App's fix stands: the branch's push put it back, over a range that no
    check had read (L7 of the last review)."""
    with fixing(conf(app=("before", "follow"), sib=("before", "follow")),
                fixes=(("B1", SIB), ("B2", APP))) as p:
        root, under = p.repos[APP], p.head(APP)
        commit_file(root, "key.py", "key\n", "somebody's, before the pass")
        sh(root, "push", "-q", "origin", "main")

        def takes(*_):
            sh(p.far(APP), "push", "-q", "-f", "origin", f"{under}:refs/heads/main")
            return 0
        assert p.run(commands={FOLLOW: [takes]}) == 3
        bail = json.loads((p.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "somebody's, before the pass" in bail["details"]
        assert p.head(APP, "origin/main") == under
        sh(root, "checkout", "-q", "phase/074-fixes")
        sh(root, "rebase", "-q", "--onto", under, "main")
        sh(root, "checkout", "-q", "main")
        sh(root, "reset", "-q", "--hard", under)
        assert p.run() == 0
        assert p.out(APP) == ["B2: fix"] or "somebody's, before the pass" \
            not in p.out(APP), p.out(APP)


# -- a failed rollout ----------------------------------------------------------

def test_a_failed_rollout_is_followed_again_and_the_next_repo_waits():
    """However often it is looked at, one event tells of it, and it is struck
    once the pass is over: the operator was asked."""
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        for look in range(3):
            p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
            assert p.steps == [f"push {SIB}"] * (not look) + [f"{FOLLOW} {SIB}"]
            assert p.out(SIB) == [fix("B1")] and p.out(APP) == []
            assert labels(p.ask) == ["Look again", GO, LEAVE]
            assert p.ask["recommend"] == "Look again"
            [event] = p.entered()
            assert event["kind"] == "event" and not event.get("strike")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.steps == [f"{FOLLOW} {SIB}", f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build and its rollout followed to their end" in p.did("B1")
        [event] = p.entered()
        assert event["strike"]["by"] == "the run loop"
        assert p.lines()[1:] == [f"landed: B1 {p.head(SIB)}",
                                 f"landed: B2 {p.head(APP)}"]


def test_a_rollout_of_the_runs_own_is_not_looked_at_again_by_the_pass():
    """The operator read of it in the report they answered, and a good end of
    the pass's own push in that repo would have had it asked about once more."""
    with fixing() as p:
        root, old = p.repos[APP], p.head(APP)
        state = p.state
        state["delivery"] = {
            "gate_runs": 0, "gates": {}, "unsettled": {}, "rounds": [{
                "round": 1, "started_at": "", "merged": 1, "accepted": [],
                "checks": [], "reds": [], "refused": {}, "why": None,
                "outcome": "rollout_failed", "pushes": [{
                    "repo": str(root), "base": "main", "pushed": True,
                    "from": None, "commit": old, "push": None,
                    "follow": {"cmd": FOLLOW, "exit": 2, "log": "", "dir": ""},
                    "outcome": "rollout_failed"}]}]}
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        p.delivers()
        followed = [env["DEV_PUSH_COMMIT"]
                    for cmd, _, env in p.r.command_calls if cmd == FOLLOW]
        assert followed == [p.head(APP)] and old not in followed


def test_going_on_over_a_failed_rollout_pushes_the_other_repo():
    with fixing(fixes=TWO, commands={FOLLOW: [2]}) as p:
        p.stops(4, "rollout_failed")
        assert p.delivers(answer=("go-on", "the node is down")) == {
            "B1": "landed", "B2": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]
        assert "its build green and its rollout failed" in p.did("B1")
        assert "followed to their end" in p.did("B2")
        [event] = p.entered()
        assert "the node is down" in event["strike"]["reason"]
        assert p.state["delivery"]["rounds"][-1]["outcome"] == "rollout_failed"


def test_what_is_out_is_followed_and_asked_about_though_the_rest_is_left_out():
    """A red build that was to be built again, and a rollout that was to be
    looked at again: the second repo's origin moved in conflict meanwhile."""
    for end, reason, script in (
            (2, "rollout_failed", []),
            (lists_red(), "delivery_red", [fixer("issues", "unplaced")])):
        with fixing(fixes=TWO, commands={FOLLOW: [end]}, script=script) as p:
            p.stops(4, reason)
            p.moves(APP, "a.txt", "theirs\n")()
            p.stops(4, reason, commands={FOLLOW: [end, end]})
            assert "is left out by now" in p.ask["body"]
            assert LEAVE not in labels(p.ask), "nothing waits any more"
            assert p.delivers() == {"B1": "landed", "B2": "carded"}
            assert "followed to their end" in p.did("B1"), reason
            assert p.kept_on_its_branch(APP, fix("B2"))


# -- an error outside the code -------------------------------------------------

def test_a_push_that_is_refused_stops_the_pass_and_the_next_command_makes_it():
    with fixing() as p:
        assert "did not reach origin in 3 tries" in p.stops(
            3, "blocked", prep=refuses)["details"]
        assert p.waits_on_its_branch(APP, fix("B1"))
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"push {APP}", f"{FOLLOW} {APP}"]


def test_a_command_that_cannot_tell_is_run_again_and_nothing_is_pushed_twice():
    with fixing(commands={FOLLOW: [3, 3]}) as p:
        p.stops(3, "blocked")
        assert p.steps == [f"push {APP}"] + [f"{FOLLOW} {APP}"] * 2
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.pushes == [(APP, True, "delivered")]


def test_the_stop_of_a_command_that_cannot_tell_quotes_its_last_words():
    with fixing(commands={FOLLOW: [testkit_delivery.says(3, "start the build by hand")] * 2}
                ) as p:
        assert p.stops(3, "blocked")["details"].endswith(
            "\n\n> start the build by hand")


def test_a_test_fixer_that_is_blocked_stops_the_pass():
    """Something outside the tree. Once it is put right the red has its round
    again, or is gone."""
    red = {"delivery_gates": [False] * 2, "script": [fixer("blocked")]}
    with fixing(**red) as p:
        p.stops(3, "blocked")
        assert p.waits_on_its_branch(APP, fix("B1"))
        assert p.delivers() == {"B1": "landed"}
    with fixing(**red) as p:
        p.stops(3, "blocked")
        assert p.delivers(
            delivery_gates=[False] * 2,
            script=[fixer("clean", "in_slice", fixes())]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
    # and on a red build
    with fixing(commands={FOLLOW: [lists_red()]}, script=[fixer("blocked")]
                ) as p:
        p.stops(3, "blocked")
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]


def test_a_lease_that_does_not_come_free_stops_the_pass():
    with fixing() as p:
        p.stops(3, "devlock_timeout", prep=lambda r: setattr(
            r, "_acquire_devlock",
            raises(Bailout("devlock_timeout", details="held for an hour"))))
        assert not p.steps and p.out(APP) == []
        assert p.delivers() == {"B1": "landed"}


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
