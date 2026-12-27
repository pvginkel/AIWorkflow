"""Tests for fixes_left_out.py: what is not on origin kept on a branch and said on its card, a
test-fixer's commit and a person's among it, and what is out followed all the same.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_left_out.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_fixes  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, fixer, fixes, lists_red  # noqa: E402
from testkit_fixes import FIXES  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    CHECKED,
    SIB,
    TWO,
    Killed,
    conf,
    fix,
    fixing,
    mending,
    raises,
)
from testkit_git import local_commit, sh  # noqa: E402
from testkit_slice import flat  # noqa: E402


def test_a_red_in_the_second_repo_leaves_out_its_fixes_alone():
    """Red on what the first one's build committed there."""
    with fixing(fixes=TWO, script=[fixer("issues", "in_slice")]) as p:
        theirs = []

        def ends(loop, *_):
            p.moves(APP, "pins.yaml", tips=theirs)()
            # both green as they stood, then the second red on the new commit
            loop.delivery_gates[:] = [True] * 3 + [False] * 2
            return 0
        assert p.delivers(commands={FOLLOW: [ends]}) == {
            "B1": "landed", "B2": "carded"}
        assert p.pushes == [(SIB, True, "delivered")]
        assert p.out(SIB) == [fix("B1")] and p.head(SIB) != p.start[SIB]
        assert p.out(APP) == ["elsewhere: pins.yaml"]
        assert p.r.ran_without == [(APP, theirs[0])]
        assert p.kept_on_its_branch(APP, fix("B2"))
        assert p.fx["outcome"] == "partial"


def test_leaving_the_fixes_out_at_the_hold_ends_the_pass():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "not worth it")) == {
            "B1": "carded"}
        assert not p.r.did and p.out(APP) == []
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "not worth it" in p.card("B1")


def test_a_commit_made_by_hand_behind_a_push_is_told_of_where_it_stays_here():
    """The document says that what is committed on the fixes branch goes out with
    them. Behind a push that did, it went on a branch beside, and the log alone
    said where."""
    with fixing(fixes=TWO, commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        with p.by_hand(SIB) as root:
            theirs = local_commit(root, "mine.txt")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "landed", "B2": "carded"}
        assert p.out(SIB) == [fix("B1")]
        assert p.head(SIB, "aside/074-fixes") == theirs
        [event] = p.entered()
        body = " ".join(event["body"])
        assert f"on the branch `aside/074-fixes`, `{theirs[:12]}`" in body
        assert f"asks: {event['id']} — {event['headline']}" in p.lines()


def test_a_test_fixers_commit_that_did_not_go_out_is_no_other_hands():
    """Made on a red build of what is on origin, and held by the check: it is
    the pass's own, and goes with what is left out. The build is asked about
    all the same."""
    with fixing(conf(app=("before", "follow")),
                commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                script=[mending()]) as p:
        p.stops(4, "delivery_hold")
        first = p.head(APP)
        assert p.subjects(APP) == [fix("B1")]
        assert p.subjects(APP, FIXES) == [fix("B1"), "local: src/fix.py"]
        assert "comes back to you" not in p.ask["options"][-1]["line"]
        p.stops(4, "delivery_red", answer=("leave-out", "no"),
                commands={FOLLOW: [lists_red()]})
        assert "aside/074-fixes" in p.ask["body"]
        assert p.delivers(answer=("go-on", "a card for it")) == {
            "B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == first
        assert p.subjects(APP, "aside/074-fixes") == [
            fix("B1"), "local: src/fix.py"]
        assert "its build red, and gone on over" in p.did("B1")
        assert not p.entered(), "nor is it told of as somebody's work"


def test_a_test_fixers_commit_is_known_by_whatever_sha_it_has():
    """By a short one, and where origin moved over the hold and it was rebased.
    A person's beside it is told of, and that one alone: it was named as
    somebody's work too."""
    for digits, moved in ((12, False), (40, True)):
        with fixing(conf(app=("before", "follow")),
                    commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                    script=[mending(digits)]) as p:
            p.stops(4, "delivery_hold")
            with p.by_hand(APP) as root:
                local_commit(root, "mine.txt")
            if moved:       # and the check holds what was rebased onto it
                p.moves(APP)()
                p.stops(4, "delivery_hold", commands={SCAN: [1]})
            p.stops(4, "delivery_red", answer=("leave-out", "no"),
                    commands={FOLLOW: [lists_red()]})
            assert p.delivers(answer=("go-on", "a card for it")) == {
                "B1": "landed"}
            [event] = p.entered()
            told = " ".join(event["body"])
            assert "local: mine.txt" in told and "src/fix.py" not in told


def test_what_was_left_out_is_owed_no_follow_by_a_later_pass():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert not p.state["delivery"]["unsettled"]


def test_a_kill_behind_the_branch_that_was_taken_back_loses_no_word():
    """What was left out is on record before its branch lets go of it: found
    missing there, it would read as taken out by hand."""
    def dies(loop):
        real = loop.git

        def git(*args, root=None, check=True):
            said = real(*args, root=root, check=check)
            if args[:2] == ("branch", "-f"):
                raise Killed
            return said
        loop.git = git

    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "push", "-q", "origin", f"{FIXES}~1:main")
        p.killed(answer=("leave-out", "no"), prep=dies)
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert "is on the branch `aside/074-fixes`" in p.card("B2")
        assert "by hand" not in p.card("B2")


def test_a_later_pass_leaves_the_branch_that_a_card_names():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        kept = p.head(APP, FIXES)
        close_out_fixes.fix_now_entry(p.slice_dir, "B1", "run-slice", change="do it")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.head(APP, FIXES) == kept
        assert f"`{kept[:12]}` is on the branch `{FIXES}`" in flat(
            json.dumps(p.entry("B1")))
        assert not sh(p.repos[APP], "branch", "--list", f"{FIXES}-2")


def dies_at(*command):
    """The driver gone as it comes to a git command."""
    def prep(loop):
        real = loop.git

        def git(*args, root=None, check=True):
            if args[:len(command)] == command:
                raise Killed
            return real(*args, root=root, check=check)
        loop.git = git
    return prep


def test_a_kill_as_a_test_fixers_commit_is_left_out_is_finished_later():
    """Between the branch that keeps it and the pass's own going back."""
    with fixing(CHECKED, commands={SCAN: [0, 1], FOLLOW: [lists_red()]},
                script=[fixer("clean", "in_slice", fixes())]) as p:
        p.stops(4, "delivery_hold")
        p.killed(answer=("leave-out", "no"), prep=dies_at("branch", "-f"))
        p.stops(4, "delivery_red", commands={FOLLOW: [lists_red()]})
        assert p.subjects(APP, "aside/074-fixes")[-1] == "local: src/fix.py"
        assert not sh(p.repos[APP], "branch", "--list", "aside/074-fixes-2")


# -- a push that is out, whatever is left out behind it ------------------------

def test_a_build_nobody_fixed_is_asked_about_where_its_fix_was_left_out():
    """The test-fixer's commit on it turned the lint red. It goes on a branch
    beside, and the pass's own stands on what is out."""
    def gates(loop, *_):
        loop.delivery_gates[:] = [False] * 2
        loop.gate_cmd = "kc project lint --project app"
        return lists_red()(loop, *_)
    with fixing(commands={FOLLOW: [gates, lists_red()]},
                script=[fixer("clean", "in_slice", fixes())]) as p:
        p.stops(4, "delivery_red")
        assert "kc project lint" in p.ask["body"]
        assert "aside/074-fixes" in p.ask["body"]
        assert p.head(APP) == p.head(APP, FIXES) == p.head(APP, "origin/main")
        # and is built again by an empty commit, if they say so
        assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
            "B1": "landed"}
        assert p.out(APP)[0] == fix("B1") and len(p.out(APP)) == 2
        assert p.out(APP)[1].startswith("Build ")


def test_an_empty_commit_that_does_not_go_out_leaves_its_build_asked_about():
    """The operator had the build made again, and the gate went red over the
    commit that was to do it."""
    red = {"script": [fixer("issues", "unplaced")]}
    with fixing(commands={FOLLOW: [lists_red()]}, **red) as p:
        p.stops(4, "delivery_red")
        out = p.head(APP, "origin/main")

        def ends(loop, *_):
            loop.delivery_gates[:] = [False] * 2
            loop.gate_cmd = "kc project lint --project app"
            return lists_red()(loop, *_)
        p.stops(4, "delivery_red", commands={FOLLOW: [ends, lists_red()]})
        assert f"push {APP}" not in p.steps and p.head(APP) == out
        # and is made again, if they say so once more
        assert p.delivers(commands={FOLLOW: [lists_red(), 0]}) == {
            "B1": "landed"}
        assert p.steps.count(f"push {APP}") == 1
        assert not p.entered(), "the first one was the driver's own"


def test_a_push_nobody_saw_the_end_of_is_not_left_out_unasked():
    """It went out, its connection dropped, and origin is out of reach still as
    the answer comes: the pass says so, and ends once it can be asked."""
    def dark(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            ended = real(*args, root=root)
            if args[0] == "push":
                sh(root, "update-ref", "refs/remotes/origin/main",
                   p.start[APP])
                loop._fetch_origin = raises(Bailout("git_failure"))
                return 1, "connection reset"
            return ended
        loop._git_attempt = attempt

    def out_of_reach(loop):
        loop._fetch_origin = raises(Bailout("git_failure"))

    with fixing(fixes=(("B1", APP),)) as p:
        p.stops(3, "blocked", prep=dark)
        assert p.head(APP) == p.start[APP]
        said = p.stops(3, "blocked", prep=out_of_reach,
                       answer=("leave-out", "no"))
        assert "nobody can say whether the push" in said["details"]
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert "pushed, its build" in p.did("B1")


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
