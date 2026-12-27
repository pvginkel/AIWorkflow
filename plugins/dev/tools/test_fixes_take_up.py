"""Tests for fixes_take_up.py: the edits, the commits and the test-fixer's round that the fixes
pass finds as it is taken up again, whoever made them.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_take_up.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixes_take_up  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, fixer, fixes, prompts  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_fixes import FIXES, doing  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    CHECKED,
    SIB,
    TWO,
    Killed,
    cut_short,
    fix,
    fixing,
    raises,
)
from testkit_git import local_commit, sh  # noqa: E402


def test_a_base_with_commits_origin_lacks_at_the_cut_leaves_the_fixes_out():
    """They are not the pass's to push. What it took into another repo's base
    before it met them is taken out again."""
    with fixing(fixes=TWO) as p:
        own = local_commit(p.repos[APP], "own.txt")
        assert p.delivers() == {"B1": "carded", "B2": "carded"}
        assert not p.r.did and p.out(APP) == [] and p.out(SIB) == []
        assert p.kept_on_its_branch(SIB, fix("B1"))
        assert p.kept_on_its_branch(APP, fix("B2"), at=own)
        assert "held commits origin/main lacks" in p.card("B2")


def test_edits_left_in_the_tree_over_a_stop_are_never_lost():
    def edited(p):
        return (p.repos[APP] / "b.txt").read_text() == "b, by hand\n"

    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert str(p.repos[APP]) in p.stops(3, "blocked")["details"]
        assert edited(p) and not p.r.did and p.out(APP) == []
        sh(p.repos[APP], "stash", "-q")
        assert p.delivers() == {"B1": "landed"}
    # left out, those on the base stay where they are
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert edited(p) and not p.entered()
    # and those on the fixes branch are kept beside the slice
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "checkout", "-q", FIXES)
        (p.repos[APP] / "b.txt").write_text("b, by hand\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"))
        [patch] = (p.slice_dir / "set-aside").glob("*.patch")
        assert "+b, by hand" in patch.read_text()
        [event] = p.entered()
        assert "uncommitted edits" in " ".join(event["body"])


def test_an_edit_on_the_fixes_branch_that_nobody_committed_stops_the_pass():
    """A person clears what the check found there and forgets the commit: the
    fix went out without their correction."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        root = p.repos[APP]
        sh(root, "checkout", "-q", FIXES)
        (root / "a.txt").write_text("the address taken out\n")
        assert "uncommitted changes" in p.stops(3, "blocked")["details"]
        assert (root / "a.txt").read_text() == "the address taken out\n"
        assert p.out(APP) == []


def test_a_landing_that_an_older_plugin_was_stopped_in_is_taken_up():
    """That one took the fixes into the base and pushed it: here between the
    two, and between the push and its record."""
    for pushed in (False, True):
        with fixing() as p:
            with patched(fixes_take_up, _look=raises(KeyboardInterrupt())):
                p.ends_at(130)
            state, root = p.state, p.repos[APP]
            state["fixes"]["stage"] = "landing"
            for key in ("rounds_before", "gates_before", "branch", "noted"):
                state["fixes"].pop(key, None)
            (p.slice_dir / "state.json").write_text(json.dumps(state))
            sh(root, "merge", "-q", "--ff-only", FIXES)
            if pushed:
                sh(root, "push", "-q", "origin", "main")
            assert p.delivers() == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]
            assert p.steps == [f"push {APP}"] * (not pushed) + [
                f"{FOLLOW} {APP}"]


def test_a_kill_between_a_push_and_its_record_makes_no_second_push():
    def dies(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            ended = real(*args, root=root)
            if args[0] == "push":
                raise Killed
            return ended
        loop._git_attempt = attempt

    with fixing() as p:
        p.killed(prep=dies)
        assert p.out(APP) == [fix("B1")]
        assert p.pushes == [(APP, False, None)]
        made = p.head(APP, "origin/main")
        assert p.delivers() == {"B1": "landed"}
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == made
        assert p.pushes == [(APP, True, "delivered")]
        assert p.entry("B1")["strike"]["commit"] == made
        assert p.lines()[1:] == [f"landed: B1 {made}"]


# -- who made what ---------------------------------------------------------------

def test_a_test_fixers_round_that_was_cut_short_is_taken_up():
    """Behind its commit. The round is finished on the red it was given, and a
    commit that settled nothing is taken back, off the branch and not only off
    what goes out."""
    for ends, came in ((fixer("issues", "in_slice"), "carded"),
                       (fixer("clean", "in_slice"), "landed")):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short(fixes()))
            # its session may be at work there still
            assert sh(p.repos[APP], "rev-parse", "--abbrev-ref",
                      "HEAD") == FIXES
            assert p.subjects(APP) == [], "nothing of it is on the base"
            assert p.subjects(APP, FIXES) == [fix("B1"), "local: src/fix.py"]
            assert p.delivers(script=[ends], delivery_gates=[
                came == "landed"]) == {"B1": came}
            assert p.r.did.count("test-fixer") == 1
            made = [fix("B1"), "local: src/fix.py"]
            if came == "landed":
                assert p.out(APP) == made
            else:
                assert p.kept_on_its_branch(APP, fix("B1"))
                assert p.subjects(APP, FIXES) == made[:1]
                assert not p.fx["repos"][str(p.repos[APP])]["gone"]
    # left out in its stead, the branch keeps both
    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=cut_short(fixes()))
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), "local: src/fix.py")


def half_done(loop):
    """What a session has in its tree as it is stopped, committed nowhere."""
    (loop.repo_root / "half.txt").write_text("the session's\n")


def test_an_edit_made_over_a_stop_in_a_test_fixers_round_stops_the_pass():
    """Its branch stays checked out for the session, and an edit there was taken
    for that session's: gone with the round where that ended `issues`."""
    for left in ((), (half_done,)):
        with fixing(delivery_gates=[False] * 2) as p:
            root = p.repos[APP]
            p.ends_at(130, prep=cut_short(*left))
            assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == FIXES
            (root / "b.txt").write_text("b, by hand\n")
            for _ in range(2):      # until it is seen to
                assert str(root) in p.stops(3, "blocked")["details"]
                assert not p.r.did and not p.r.prompts
                assert (root / "b.txt").read_text() == "b, by hand\n"
            sh(root, "checkout", "-q", "b.txt")
            seen = []

            def looks(loop, seen=seen):
                seen.append((loop.repo_root / "half.txt").exists())
            assert p.delivers(delivery_gates=[False], script=[
                fixer("issues", "in_slice", looks)]) == {"B1": "carded"}
            assert seen == [bool(left)], "the session has its own work still"
            assert p.kept_on_its_branch(APP, fix("B1")) and not p.entered()


def test_a_commit_made_over_a_stop_in_a_test_fixers_round_stays():
    """Whatever the round ends in: what is taken back with it is its own."""
    mine = [fix("B1"), "local: mine.txt"]
    for ends, came in (("issues", "carded"), ("clean", "landed")):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short())
            local_commit(p.repos[APP], "mine.txt")
            assert p.delivers(
                delivery_gates=[ends == "clean"] * 2,
                script=[fixer(ends, "in_slice", fixes())]) == {"B1": came}
            if ends == "issues":
                assert p.kept_on_its_branch(APP, *mine)
                assert p.subjects(APP, FIXES) == mine
            else:
                assert p.out(APP) == [*mine, "local: src/fix.py"]


def test_a_fix_amended_over_a_stop_in_a_test_fixers_round_stays_amended():
    """The round that ended `issues` put the first version back, what the person
    had taken out in it, and the card named that one."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.ends_at(130, prep=cut_short())
        (root / "a.txt").write_text("a\nwith no address\n")
        sh(root, "commit", "-qa", "--amend", "--no-edit")
        now = p.head(APP, FIXES)
        assert p.delivers(delivery_gates=[False] * 2, script=[
            fixer("issues", "in_slice", fixes())]) == {"B1": "carded"}
        assert p.head(APP, FIXES) == now
        assert f"`{now[:12]}` is on the branch `{FIXES}`" in p.card("B1")


def test_a_commit_made_beside_a_sessions_half_done_work_stops_nothing():
    """The stop said of the session's own work that it was somebody's, and so
    did the next one. An edit that the person left beside it is told from it."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.ends_at(130, prep=cut_short(half_done))
        local_commit(root, "mine.txt")
        (root / "b.txt").write_text("b, by hand\n")
        p.stops(3, "blocked")
        assert not p.r.prompts
        sh(root, "checkout", "-q", "b.txt")
        assert p.delivers(script=[fixer("clean", "in_slice", doing(
            lambda _: (root / "half.txt").unlink(), fixes()))]) == {
                "B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: mine.txt", "local: src/fix.py"]
        assert not p.entered(), "nothing was put aside"


def test_a_stop_on_another_repo_leaves_what_is_known_of_a_round():
    """An edit on App's base stopped the pass before it had come to Sibling, and
    with that nobody knew any more how the round there had stood: a commit made
    over the interrupt was taken back as the test-fixer's."""
    with fixing(fixes=TWO, delivery_gates=[False] * 2) as p:
        sib, app = p.repos[SIB], p.repos[APP]
        p.ends_at(130, prep=cut_short())
        local_commit(sib, "mine.txt")
        (app / "b.txt").write_text("b, by hand\n")
        assert str(app) in p.stops(3, "blocked")["details"]
        sh(app, "checkout", "-q", "b.txt")
        assert p.delivers(delivery_gates=[False] * 2, script=[
            fixer("issues", "in_slice", fixes(root=sib))]) == {
                "B1": "carded", "B2": "carded"}
        assert p.subjects(SIB, FIXES) == [fix("B1"), "local: mine.txt"]


def test_what_a_kill_left_in_a_test_fixers_round_is_put_aside_and_told():
    """Nobody can tell the session's half-done work from a person's edit: the
    session, which can, is told where all of it is."""
    with fixing(delivery_gates=[False] * 2) as p:
        root = p.repos[APP]
        p.killed(prep=cut_short(half_done, by=Killed))
        (root / "b.txt").write_text("b, by hand\n")
        clean = []
        assert p.delivers(script=[fixer("clean", "in_slice", doing(
            lambda _: clean.append(not sh(root, "status", "--porcelain")),
            fixes()))]) == {"B1": "landed"}
        assert clean == [True]
        assert p.out(APP) == [fix("B1"), "local: src/fix.py"]
        [patch] = (p.slice_dir / "set-aside").glob("*.patch")
        assert "+b, by hand" in patch.read_text()
        [copies] = (p.slice_dir / "set-aside").glob("*-untracked")
        assert (copies / "half.txt").read_text() == "the session's\n"
        [prompt] = prompts(p.r, "test-fixer")
        assert f"`{patch}`" in prompt and f"`{copies}`" in prompt
        [event] = p.entered()
        assert patch.name in " ".join(event["body"])
        assert f"asks: {event['id']} — {event['headline']}" in p.lines()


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
