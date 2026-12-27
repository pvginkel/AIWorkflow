"""Tests for fixes_shared.py: whose a commit is in a tree that other sessions share, the spec
repo among them, and what the card says of one of which nobody can tell.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_shared.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixes_take_up  # noqa: E402
from testkit_delivery import FOLLOW, SCAN, fixer  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_fixes import FIXES_DONE, doing, fix_in, reports  # noqa: E402
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    CHECKED,
    SIB,
    TWO,
    conf,
    fix,
    fixing,
    page,
    raises,
    shares,
)
from testkit_git import commit_file, sh  # noqa: E402
from testkit_loop import TIMED_OUT  # noqa: E402


def test_a_fix_in_a_repo_that_sessions_share_goes_out_from_its_base():
    with fixing(fixes=TWO) as p:
        assert p.delivers(wrap_ups=shares(p)) == {
            "B1": "landed", "B2": "landed"}
        assert p.out(SIB) == [fix("B1"), "another session's"]
        assert p.fx["entries"]["B1"]["commit"] == p.head(SIB, "main~1")


def test_a_fix_in_a_repo_that_sessions_share_stays_there_though_left_out():
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        made = p.head(SIB, "main~1")
        assert p.delivers(answer=("leave-out", "no")) == {
            "B1": "carded", "B2": "carded"}
        assert p.subjects(SIB) == [fix("B1"), "another session's"]
        assert p.out(SIB) == [] and p.kept_on_its_branch(APP, fix("B2"))
        assert f"`{made[:12]}` stays on main in {SIB}" in p.card("B1")
        assert "next push there" in p.card("B1")
        assert "next push" not in p.card("B2")


def theirs(root, eid, path="theirs.txt", text="half done\n"):
    """An effect, or a hand's act: the session of another slice, which has an
    entry of the same id, commits its own work for it."""
    def effect(*_):
        (root / path).parent.mkdir(exist_ok=True)
        return commit_file(root, path, text, f"{eid}: the export has a header")
    return effect


def names(p, eid, sha, where):
    """Whether the card of `eid` has the commit, as one that may be the fix."""
    return (f"`{sha[:12]}` in {where}, which sessions share, has this entry's id "
            "in the subject and stays there") in p.card(eid)


def test_a_page_of_a_session_that_did_not_end_well_settles_no_entry():
    """The half in the code was not made yet, and is nowhere. The card has the
    reason and that commit, also where the verdict reported it."""
    for ended, said in ((None, "the session timed out"),
                        ("blocked", "it answered blocked: no database"),
                        ("done", f"it left uncommitted changes in {APP}")):
        with fixing() as p:
            def edits(loop, p=p, ended=ended):
                if ended == "done":
                    (p.repos[APP] / "a.txt").write_text("the other half\n")

            assert p.delivers(wrap_ups=[(TIMED_OUT if ended is None else reports(
                p.made, {"outcome": ended, "summary": "no database"}),
                doing(page(p), edits))]) == {"B1": "carded"}
            assert said in p.card("B1"), p.card("B1")
            assert names(p, "B1", p.made[0][1], "specs")


def test_another_slices_commit_for_its_own_entry_settles_none_of_the_passs():
    """Each slice has a B1. In 3 of 18 slices with a pass such a one was taken
    for the fix, each time what another close-out wrote in its slice's folder."""
    for ended in (TIMED_OUT, reports([])):
        for path in ("pages.md", "slices/081_x.json"):
            with fixing() as p:
                sha = []
                assert p.delivers(wrap_ups=[(ended, lambda loop, p=p, path=path,
                    sha=sha: sha.append(theirs(p.w.specs, "B1", path)()))]) == {
                        "B1": "carded"}
                # the session that ended well says that it is not its own
                assert names(p, "B1", sha[0], "specs") is (
                    ended is TIMED_OUT and path == "pages.md")


def test_a_slices_record_in_the_spec_repo_is_no_fix_though_it_is_reported():
    """The session lists the store's commit too, which can name an entry."""
    with fixing() as p:
        assert p.delivers(wrap_ups=[(reports(p.made), page(
            p, path=f"{p.slice_dir.relative_to(p.w.specs)}/notes.md"))]) == {
                "B1": "carded"}
        assert p.fx["spec_commits"] == [] and p.fx["unsure"] == {}


def test_another_slices_commit_in_a_shared_repo_of_code_is_not_pushed():
    with fixing(fixes=(("B1", APP),)) as p:
        shares(p)
        assert p.delivers(also=[theirs(p.repos[SIB], "B1")]) == {"B1": "landed"}
        assert p.out(SIB) == [] and p.pushes == [(APP, True, "delivered")]


def test_a_fix_that_was_taken_out_of_a_shared_repo_is_no_commit_of_theirs():
    """Over a stop, with one for their own entry of that id in its place: beside
    it, on the same lines, and with all that the fix changed."""
    for path, text in (("theirs.txt", "half done\n"), ("chart.yaml", "half\n"),
                       ("chart.yaml", "new\nhalf done\n"),
                       ("chart.yaml", "new\n")):
        with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", wrap_ups=shares(p))
            sh(p.repos[SIB], "reset", "-q", "--hard", p.start[SIB])
            theirs(p.repos[SIB], "B1", path, text)()
            assert p.delivers() == {"B1": "carded", "B2": "landed"}, (path, text)
            assert p.out(SIB) == [] and "taken out by hand" in p.card("B1")
            assert not p.entry("B1").get("strike")


def test_a_fix_that_another_slices_commit_took_back_in_a_shared_repo_is_carded():
    """For their own entry of that id: it is no other way to make this fix."""
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        theirs(p.repos[SIB], "B1", "chart.yaml", "chart\n")()
        assert p.run() == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "was taken back by" in p.card("B1")


def test_a_verdict_that_does_not_say_what_it_made_takes_no_commit_there():
    """With no list, and with one that has a line which names no commit. By a
    subject nothing is pushed, and nothing is struck."""
    for told in ({}, {"commits": "one in Sibling"}, {"commits": ["HEAD"]},
                 {"commits": [{"repo": "/nowhere", "sha": "abcdef0"}]}):
        with fixing(fixes=TWO) as p:
            [(_, session)] = shares(p)
            assert p.delivers(wrap_ups=[(
                lambda told=told: {**FIXES_DONE, **told}, session)]) == {
                    "B1": "carded", "B2": "landed"}
            assert p.out(SIB) == [] and names(p, "B1", p.made[0][1], SIB)
            assert "does not say which commits it made" in p.card("B1")


def test_half_a_fix_that_no_verdict_reports_is_on_the_card_of_the_other_half():
    with fixing() as p:
        assert p.run(wrap_ups=[(FIXES_DONE, doing(
            fix_in(p.repos[APP], "B1"), page(p)))]) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert p.out(APP) == [fix("B1")]
        assert (f"what is known of it is on origin, `{p.head(APP)[:12]}` in {APP}"
                in p.card("B1"))
        assert names(p, "B1", p.made[0][1], "specs")


def test_a_reported_commit_is_known_under_the_sha_that_a_rewrite_gave_it():
    """Another session rebases the shared tree's base onto its origin before
    this one hands back."""
    with fixing() as p:
        def rewritten(loop):
            sh(p.w.specs, "commit", "-q", "--amend", "-m", fix("B1"),
               "-m", "Rebased.")
        assert p.delivers(wrap_ups=[(reports(p.made), doing(
            page(p), rewritten))]) == {"B1": "landed"}
        now = sh(p.w.specs, "log", "-1", "--format=%H", "--", "design.md")
        assert p.fx["entries"]["B1"]["commit"] == now != p.made[0][1]


def test_a_fix_in_the_spec_repo_lands_though_another_entrys_code_is_red():
    """PilotApp's slice 069. The session ended well, and the red is not this
    entry's."""
    with fixing(fixes=(("B1", APP), ("B2", APP)), delivery_gates=[False] * 2,
                script=[fixer("issues", "in_slice")]) as p:
        assert p.delivers(wrap_ups=[(reports(p.made), doing(
            page(p), fix_in(p.repos[APP], "B2")))]) == {
                "B1": "landed", "B2": "carded"}
        assert p.fx["entries"]["B1"]["commit"] == p.made[0][1]


def test_a_fix_in_the_spec_repo_that_was_taken_back_over_a_stop_is_carded():
    """By a revert, and by a rewrite that drops it."""
    for dropped in (False, True):
        with fixing(CHECKED, fixes=(("B1", APP), ("B2", APP)),
                    commands={SCAN: [1]}) as p:
            p.stops(4, "delivery_hold", wrap_ups=[(reports(p.made), doing(
                page(p), fix_in(p.repos[APP], "B2")))])
            sha = p.made[0][1]
            sh(p.w.specs, *(("rebase", "-q", "--autostash", "--onto", f"{sha}~1",
                             sha) if dropped else ("revert", "--no-edit", sha)))
            assert p.delivers() == {"B1": "carded", "B2": "landed"}
            assert (f"what `{sha[:12]}` changed in specs was taken back since"
                    in p.card("B1").lower())


def test_an_older_plugins_pass_takes_no_commit_by_its_subject_either():
    """0.10.187 did, and asked its session for no list. Stopped in its landing,
    the entry comes back as a card that names the commit, and the others are
    delivered. Stopped before it, the session of the pass that starts over is
    told of the commit, and says whose it is."""
    new = ("rounds_before", "gates_before", "branch", "noted", "known", "since",
           "unsure")
    with fixing(fixes=(("B1", APP), ("B2", APP), ("B3", APP))) as p:
        with patched(fixes_take_up, _look=raises(KeyboardInterrupt())):
            p.ends_at(130, wrap_ups=[(reports(p.made), doing(
                fix_in(p.repos[APP], "B2"), page(p)))])
        state = p.state
        record = theirs(p.w.specs, "B3", "slices/081_x.json")()
        state["fixes"]["stage"] = "landing"
        state["fixes"]["entries"]["B1"].update(state="pending")
        state["fixes"]["spec_commits"].append([record, "B3: theirs"])
        for key in new:
            state["fixes"].pop(key, None)
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        assert p.delivers() == {"B1": "carded", "B2": "landed", "B3": "carded"}
        assert names(p, "B1", p.made[0][1], "specs")
        assert record[:12] not in p.card("B3")
    with fixing() as p:
        assert p.run(wrap_ups=[(FIXES_DONE, doing(
            page(p), raises(KeyboardInterrupt())))]) == 130
        state = p.state
        for key in new:
            state["fixes"].pop(key, None)
        (p.slice_dir / "state.json").write_text(json.dumps(state))
        assert p.delivers(wrap_ups=[(reports(p.made),)]) == {"B1": "landed"}
        assert f"`{p.made[0][1][:12]}` in {p.w.specs}: {fix('B1')}" \
            in p.r.wrap_up_sessions[0]["prompt"]


def test_a_commit_in_the_slices_own_folder_is_no_fix():
    def notes(loop):
        (loop.slice_dir / "note.md").write_text("x\n")
        sh(loop.spec_root, "add", "-A")
        sh(loop.spec_root, "commit", "-qm", "B1: the store")
    with fixing() as p:
        assert p.run(wrap_ups=[(FIXES_DONE, notes)]) == 0
        assert p.fx["entries"]["B1"]["state"] == "carded"
        assert "no fix and no card request" in p.card("B1")


def test_a_fix_another_session_pushed_before_the_delivery_looked_is_followed():
    """Out of a repo that sessions share."""
    with fixing(conf(app=("before", "follow")), fixes=TWO) as p:
        [(done, session)] = shares(p)
        assert p.delivers(wrap_ups=[(done, doing(session, lambda _: sh(
            p.repos[SIB], "push", "-q", "origin", "main")))]) == {
                "B1": "landed", "B2": "landed"}
        assert f"{FOLLOW} {SIB}" in p.steps
        assert "pushed by another hand, its build" in p.did("B1")
        assert p.entry("B1")["strike"]["commit"]


def test_a_shared_repo_ahead_by_other_sessions_alone_is_not_pushed():
    with fixing(CHECKED, fixes=TWO, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", wrap_ups=shares(p))
        sh(p.repos[SIB], "push", "-q", "origin", "main")
        commit_file(p.repos[SIB], "third.yaml", "t\n", "a third session's")
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert p.out(SIB)[-1] == "another session's"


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
