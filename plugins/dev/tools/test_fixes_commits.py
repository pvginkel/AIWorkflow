"""Tests for fixes_commits.py: a fix that somebody amended, squashed, reworded, dropped,
took back or pushed, told from another one's commit and recorded as what became of it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_commits.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_delivery import FOLLOW, SCAN, fixer, lists_red  # noqa: E402
from testkit_driver import environ  # noqa: E402
from testkit_fixes import FIXES, FIXES_DONE, doing, fix_in  # noqa: E402
from testkit_fixes_delivery import APP, CHECKED, conf, fix, fixing, holds_two, refuses  # noqa: E402
from testkit_git import commit_file, local_commit, sh  # noqa: E402


def test_a_commit_amended_over_the_hold_goes_out_and_is_the_one_recorded():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        held = p.head(APP, FIXES)
        with p.by_hand(APP) as root:
            (root / "a.txt").write_text("a\nwith nothing of production\n")
            sh(root, "commit", "-qa", "--amend", "--no-edit")
        cleared = p.head(APP, FIXES)
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.head(APP) == cleared != held
        assert p.fx["entries"]["B1"]["commit"] == cleared
        assert p.entry("B1")["strike"]["commit"] == cleared


def test_a_commit_taken_out_over_the_hold_is_recorded_as_none_that_landed():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "carded"}
        assert not p.pushes and p.out(APP) == []
        assert p.head(APP) == p.start[APP]
        assert "was taken out by hand in repo" in p.card("B1")
        assert p.lines()[1].startswith("carded: B1")


def test_one_of_two_commits_taken_out_over_the_hold_is_carded_alone():
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert p.out(APP) == [fix("B1")]
        assert "was taken out by hand in repo" in p.card("B2")


def test_a_commit_made_on_the_fixes_branch_over_a_stop_goes_out_with_them():
    """The document says that what is put right is put right there."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        assert FIXES in p.ask["body"]
        with p.by_hand(APP) as root:
            local_commit(root, "cleared.txt")
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == [fix("B1"), "local: cleared.txt"]
    # and stays on it with them where they are left out
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            local_commit(root, "cleared.txt")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.kept_on_its_branch(APP, fix("B1"), "local: cleared.txt")
        assert f"is on the branch `{FIXES}` in repo" in p.card("B1")


def amended_and_left_out(p, *how):
    """The fix amended by hand over the stop, and then left out: its subject."""
    p.stops(4, "delivery_hold")
    with p.by_hand(APP) as root:
        (root / "a.txt").write_text("a\nwith no address\n")
        sh(root, "commit", "-qa", "--amend", *how)
    [subject] = p.subjects(APP, FIXES)
    assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
    assert p.head(APP, FIXES)[:12] in p.card("B1")
    return subject


def test_a_fix_amended_or_reworded_over_a_stop_is_the_one_its_card_names():
    """What the check found may be in it still."""
    for how in (("--no-edit",), ("-m", "B1: the change, no address"),
                ("-m", "the change, no address")):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            subject = amended_and_left_out(p, *how)
            assert p.out(APP) == [] and p.kept_on_its_branch(APP, subject)


def pushed_by_hand(p):
    """The fixes branch brought onto a moved origin and pushed by a person,
    from another clone: the fix's new sha."""
    root, far = p.repos[APP], p.far(APP)
    p.moves(APP)()
    sh(far, "fetch", "-q", str(root), FIXES)
    sh(far, "cherry-pick", "FETCH_HEAD")
    sh(far, "push", "-q")
    return sh(far, "rev-parse", "HEAD")


def test_a_fix_somebody_rebased_and_pushed_is_recorded_as_origin_has_it():
    """Behind a check that held it, and behind a push that was refused. It is
    followed as any push."""
    for config, kw, stop in (
            (CHECKED, {"commands": {SCAN: [1]}}, (4, "delivery_hold")),
            (conf(), {"prep": refuses}, (3, "blocked"))):
        with fixing(config) as p:
            p.stops(*stop, **kw)
            made = p.head(APP, FIXES)
            now = pushed_by_hand(p)
            assert now != made
            assert p.delivers() == {"B1": "landed"}
            assert p.steps == [f"{FOLLOW} {APP}"]
            assert p.fx["entries"]["B1"]["commit"] == now
            assert "not on its upstream" not in p.did("B1")
            assert p.head(APP) == now


def test_a_push_somebody_makes_by_hand_over_a_stop_is_followed_too():
    """What is followed is every commit that reached origin, whoever pushed it:
    here before the driver had come as far as a push of its own."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        sh(p.repos[APP], "push", "-q", "origin", f"{FIXES}:main")
        p.stops(4, "rollout_failed", commands={FOLLOW: [2]})
        assert p.steps == [f"{FOLLOW} {APP}"]
        assert p.delivers() == {"B1": "landed"}
        assert "followed to their end" in p.did("B1")


def test_a_fix_somebody_pushed_is_not_left_out_any_more():
    """What is on origin can not be: the answer came too late."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        now = pushed_by_hand(p)
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "landed"}
        assert p.fx["entries"]["B1"]["commit"] == now
        assert p.steps == [f"{FOLLOW} {APP}"]


def test_one_of_two_fixes_that_somebody_pushed_does_not_count_for_both():
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        first = p.head(APP, f"{FIXES}~1")
        sh(p.repos[APP], "push", "-q", "origin", f"{first}:main")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "landed", "B2": "carded"}
        assert p.fx["entries"]["B1"]["commit"] == first
        assert p.steps == [f"{FOLLOW} {APP}"] and p.head(APP) == first
        assert "is on the branch `aside/074-fixes`" in p.card("B2")
        assert p.subjects(APP, "aside/074-fixes")[-1] == fix("B2")
    # and one that they dropped as they pushed the other is that
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~1")
            sh(root, "push", "-q", "origin", f"{FIXES}:main")
        assert p.delivers() == {"B1": "landed", "B2": "carded"}
        assert "was taken out by hand" in p.card("B2")


def test_a_squashed_fix_landed_and_a_dropped_one_did_not():
    """Two commits made one to clear what the check held: nothing of either is
    missing on origin."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=[(FIXES_DONE, doing(
            fix_in(p.repos[APP], "B1", "a.txt"),
            fix_in(p.repos[APP], "B2", "b.txt")))])
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--soft", "HEAD~2")
            sh(root, "commit", "-qm", "both in one")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(APP) == ["both in one"]


def far_commit(p, subject, path="a.txt", text=None):
    """A commit of another session's on origin: its sha."""
    far = p.far(APP)
    was = (far / path).read_text() if (far / path).exists() else ""
    sha = commit_file(far, path, was + "theirs\n" if text is None else text,
                      subject)
    sh(far, "push", "-q")
    return sha


def test_a_fix_squashed_into_another_and_put_right_there_landed():
    """What the check held is out of the one commit, which has both fixes: the
    second one's file is not as it was, and nothing of it was taken out."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--soft", "HEAD~1")
            (root / "b.txt").write_text("b\nfixed, and no address\n")
            sh(root, "commit", "-qa", "--amend", "--no-edit")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(APP) == [fix("B1")]


def test_a_fix_dropped_beside_one_that_was_amended_did_not_land():
    """In a file of its own, and in the very file the other is in."""
    for rel in ("b.txt", "a.txt"):
        with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                    commands={SCAN: [1]}) as p:
            holds_two(p, "a.txt", rel)
            with p.by_hand(APP) as root:
                sh(root, "reset", "-q", "--hard", "HEAD~1")
                sh(root, "commit", "-q", "--amend", "-m", fix("B1") + ", again")
            assert p.run() == 0
            states = {eid: ent["state"] for eid, ent in
                      p.fx["entries"].items()}
            assert states == {"B1": "landed", "B2": "carded"}
            assert "was taken out by hand" in p.card("B2")


def test_a_dropped_fix_and_a_reworded_one_of_one_second_are_told_apart():
    """A session's command makes both in one, and the first one's card called it
    landed, by the other's commit."""
    with environ(GIT_AUTHOR_DATE="2026-12-24T12:00:00Z"), fixing(
            CHECKED, fixes=(("B1", APP), ("B2", APP)),
            commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "reset", "-q", "--hard", "HEAD~2")
            sh(root, "cherry-pick", "ORIG_HEAD")
            sh(root, "commit", "-q", "--amend", "-m", "B2: said another way")
        assert p.run() == 0
        assert {eid: ent["state"] for eid, ent in p.fx["entries"].items()} == {
            "B1": "carded", "B2": "landed"}
        assert "was taken out by hand" in p.card("B1")
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)


def test_another_slices_commit_for_its_own_b1_is_no_fix_of_this_one():
    """Every slice has a B1. The fix was taken out over the hold, and origin
    brought another slice's (blocking 3 of the review of W6's fixes)."""
    for before in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold")
            if before:
                far_commit(p, "B1: the export writes its header once", "e.txt")
            with p.by_hand(APP) as root:
                sh(root, "fetch", "-q")
                sh(root, "reset", "-q", "--hard", "origin/main")
            if not before:
                far_commit(p, "B1: the export writes its header once", "e.txt")
            assert p.delivers() == {"B1": "carded"}
            assert "was taken out by hand" in p.card("B1")
            assert not p.r.did, "nothing of theirs is followed or built again"


def test_a_fix_that_origin_had_already_landed_by_origins_commit():
    """The driver's own rebase drops it, whatever changed beside it since, and
    another slice's B1 is not taken for it."""
    for beside in (None, "a\nfixed for B1\nand a line of theirs\n",
                   "a, theirs\nfixed for B1\n"):
        with fixing() as p:
            was = (p.far(APP) / "a.txt").read_text()

            def there(loop, p=p, was=was, beside=beside):
                far_commit(p, "the same change", text=was + "fixed for B1\n")
                if beside:
                    far_commit(p, "beside it", text=beside)
                far_commit(p, "B1: the export writes its header once", "e.txt")
            assert p.run(also=[there]) == 0
            assert p.fx["entries"]["B1"]["state"] == "landed", p.card("B1")
            made = sh(p.repos[APP], "log", "-1", "--format=%s",
                      p.entry("B1")["strike"]["commit"])
            assert made == "the same change"
            assert "had the same change" in p.did("B1") and not p.r.did
            assert not p.entered()


def test_a_fix_that_was_reverted_did_not_land():
    """On its branch, where the document sends whoever clears a hold, and on
    origin over a red build (blocking 4 of the review of W6's fixes)."""
    with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                commands={SCAN: [1]}) as p:
        holds_two(p, "a.txt", "b.txt")
        with p.by_hand(APP) as root:
            sh(root, "revert", "--no-edit", "HEAD~1")
            revert = sh(root, "rev-parse", "HEAD")
        assert p.run() == 0
        assert {eid: ent["state"] for eid, ent in p.fx["entries"].items()} == {
            "B1": "carded", "B2": "landed"}
        assert f"was taken back by `{revert[:12]}`" in p.card("B1")
        assert revert[:12] not in p.did("B2")
    with fixing(commands={FOLLOW: [lists_red()]},
                script=[fixer("issues", "unplaced")]) as p:
        p.stops(4, "delivery_red")
        far = p.far(APP)
        sh(far, "revert", "--no-edit", "HEAD")
        sh(far, "push", "-q")
        assert p.run(commands={FOLLOW: [0]}) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "was taken back by" in p.card("B1")
        assert not p.entry("B1").get("strike")


def test_a_fix_made_again_for_its_entry_landed_by_the_later_commit():
    """Taken back and made another way under the entry's own id, by the session
    or by hand."""
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        with p.by_hand(APP) as root:
            (root / "a.txt").write_text(sh(root, "show", "main:a.txt") + "\n")
            (root / "b.txt").write_text("b\nthe other way\n")
            sh(root, "commit", "-qam", "B1: the other way")
        assert p.run() == 0
        assert p.fx["entries"]["B1"]["state"] == "landed", p.card("B1")


def test_a_commit_on_origin_with_a_fixs_subject_is_not_that_fix():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        far = p.far(APP)
        (far / "theirs.txt").write_text("x\n")
        sh(far, "add", "-A")
        sh(far, "commit", "-qm", fix("B1"), "--author", "Else <else@where>")
        sh(far, "push", "-q")
        with p.by_hand(APP) as root:
            sh(root, "pull", "-q", "--rebase", "origin", "main")
        assert p.run(answer=("leave-out", "no")) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert not p.r.did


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
