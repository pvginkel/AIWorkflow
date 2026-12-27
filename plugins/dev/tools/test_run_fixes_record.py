"""Tests for run_fixes_record.py: the entry of each fix that landed, or did not, in a repo of the
run's, a shared one and the spec repo, and a left-out wrap-up's landing.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_fixes_record.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_fixes  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
import fixes_delivery  # noqa: E402
import fixes_round  # noqa: E402
import kc_session  # noqa: E402
import loop_basics  # noqa: E402
import testkit_fixes  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIX_LABELS,
    FIXES,
    FIXES_DONE,
    FixesLoop,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    left_out_world,
    reports,
    ruled_fix,
)
from testkit_fixes_delivery import APP, SIB, TWO, Killed, fixing, raises  # noqa: E402
from testkit_git import commit_file, plain_git, pushed, sh  # noqa: E402
from testkit_loop import TIMED_OUT, wait  # noqa: E402
from testkit_slice import flat, load_state, rows_of, with_state  # noqa: E402


def test_two_fixes_gated_green_are_landed_pushed_and_ruled_with_upstream_hashes():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong",
                      change="the page reads 'ready' — 'say ready', the operator")
            ruled_fix(w.slice_dir, "the chart pins the old tag", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.sib, "B2",
                                                          "chart.yaml")))])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        # the dispatch: the fixes pass's opening, what was ruled, the repos
        # with their branch and gate, and its own verdict file
        [session] = r.wrap_up_sessions
        assert session["agent"] == "wrap-up"
        prompt = session["prompt"]
        flat = " ".join(prompt.split())
        assert flat.startswith(
            "Slice 074_test_slice is built and its close-out answered. This is "
            "the fixes pass, the wrap-up's second dispatch")
        assert ("  2 entries are ruled fix now\n"
                "  B1 · fix now — the ruled change: the page reads 'ready' — "
                "'say ready', the operator\n") in prompt
        assert ("  B2 · fix now — as the proposal the ruling agreed to says: "
                "fix now: the chart pins the old tag\n") in prompt
        for root in (w.repo, w.sib):
            assert (f"  - {root} — branch {FIXES} — check: the targeted tests "
                    "of what you changed, in one process") in prompt
        assert "Strike nothing, and never push" in flat
        assert (f"Write your verdict to {w.slice_dir / 'fixes_result.json'}: "
                "`fixed`") in flat
        # asked for, or every fix in a tree that sessions share is a card
        assert ('`commits`, every commit you made, in any repo, oldest first, '
                'each as {"repo": "<its path>", "sha": "<its full sha>"}') in flat
        assert '"commits": [{"repo": ' in (
            kc_session.AGENTS_DIR / "wrap-up.md").read_text()
        assert "worklist <close-out.md> [--fixes]" in prompt
        # landed: each base fast-forwarded to its fix and pushed
        for root, eid in ((w.repo, "B1"), (w.sib, "B2")):
            assert sh(root, "log", "-1", "--format=%s", "main") \
                == f"{eid}: the ruled change"
            assert sh(root, "rev-parse", "main") == sh(root, "rev-parse",
                                                      "origin/main")
            assert not sh(root, "branch", "--list", FIXES)
            assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        b1_sha = sh(w.repo, "rev-parse", "main")
        b2_sha = sh(w.sib, "rev-parse", "main")
        # recorded by the driver: ruled done with the commit the upstream holds
        b1, b2 = entry_in(w.slice_dir, "B1"), entry_in(w.slice_dir, "B2")
        assert b1["strike"]["commit"] == b1_sha
        assert b2["strike"]["commit"] == b2_sha
        assert b1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{b1_sha[:12]}` in repo — the fixes "
            "pass's gate green over it (delivery_gate_r6.log), pushed, with no "
            "command that follows what it starts")
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert (fx["stage"], fx["outcome"], fx["reason"]) == ("done", "landed", None)
        assert fx["entries"]["B1"]["state"] == "landed"
        assert fx["entries"]["B1"]["commit"] == b1_sha
        assert fx["entries"]["B1"]["repo"] == str(w.repo)
        assert fx["repos"][str(w.repo)]["landed"] == b1_sha
        assert fx["repos"][str(w.sib)]["pushed"] is True
        assert fx["session"] == "sess-wrap-1"
        # gated before each push, and once more behind the last
        assert r.delivery_gate_calls == [("Sibling", True), ("repo", True)] * 3
        assert len(rows_of(w.slice_dir, "delivery-gate")) \
            == len(r.delivery_gate_calls), "one row a gate"
        [rnd] = state["delivery"]["rounds"]
        assert (rnd["pass"], rnd["outcome"]) == ("fixes", "delivered")
        # Pilot's tile: the close-out continuation's step, done, saying what
        # came of it, with its session and its time; the run's list is the
        # run's, as the run left it (D2)
        assert state["progress"] == [
            {"code": "wrap-up", "label": "Wrap-up", "state": "done"}]
        [fixes] = state["close_out_progress"]
        assert {k: fixes[k] for k in ("code", "label", "state", "kind",
                                      "conversations")} == {
            "code": "fixes", "label": "Fixes · 2 landed", "state": "done",
            "kind": "fixes", "conversations": ["sess-wrap-1"]}
        assert isinstance(fixes["duration"], int)
        assert state["exit"]["pass"] == "fixes"
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 0", f"landed: B1 {b1_sha}", f"landed: B2 {b2_sha}"])
        # the store's commits went out with --spec-push
        assert sh(w.specs, "rev-parse", "main") == sh(w.specs, "rev-parse",
                                                     "origin/main")
        assert "slice 074: close-out report after the fixes pass" in sh(
            w.specs, "log", "--format=%s", "main")


def test_a_gate_red_twice_lands_nothing_and_every_entry_gets_the_drivers_card():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [("test-fixer", {
                          "outcome": "issues", "summary": "the page is wrong"})],
                      repo_root=w.repo, delivery_gates=[False, False],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   fix_in(w.repo, "B2", "b.txt")))])
        assert fixes_to_exit(r) == 0
        assert r.delivery_gate_calls == [("repo", False)] * 2
        # nothing landed, nothing pushed; the branch stays, unmerged
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "--format=%s", f"main..{FIXES}").splitlines() \
            == ["B2: the ruled change", "B1: the ruled change"]
        assert sh(w.repo, "rev-parse", "--abbrev-ref", "HEAD") == "main"
        reason = ("the fixes were made, and `kc project test --project app` in "
                  "repo is red with them on two runs (delivery_gate_r2.log) and "
                  "green without them (delivery_gate_r2_without.log). The "
                  "test-fixer's round (r1) answered `issues`: the page is wrong")
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("carded", reason)
        for eid, headline in (("B1", "the page reads wrong"),
                              ("B2", "the status line is stale")):
            assert fx["entries"][eid]["state"] == "carded"
            assert fx["entries"][eid]["card"] == "driver"
            entry = entry_in(w.slice_dir, eid)
            assert not entry["strike"] and not entry["ruling"].get("did")
            assert entry["wrap_up"]["outcome"] == "card"
            assert entry["proposal"] == close_out_fixes.FIXES_CARD_PROPOSAL
            assert entry["restated"]["by"] == "the run loop"
            assert entry["restated"]["headline"] == headline
            sha = sh(w.repo, "rev-parse", f"{FIXES}~1" if eid == "B1" else FIXES)
            assert entry["restated"]["body"] == [
                "The fix this entry was ruled for did not land in the fixes "
                f"pass: {reason}. `{sha[:12]}` is on the branch `{FIXES}` in "
                "repo.", "", f"The body of {headline}."]
            card = close_out_document.card_view(w.slice_dir, [eid])
            assert card.startswith(f"{headline}\n\nThe fix this entry was ruled")
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines()[1] == \
            f"carded: B1 — {loop_basics._clip(fx['entries']['B1']['reason'], 240)}"


def test_a_red_the_base_has_too_does_not_leave_the_fixes_out():
    """The suite is as red on the commit the fixes stand on."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      doc_gates=[False, False], delivery_gates=[False, False],
                      base_gates=[False],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        # an entry of its own asks for a card, and the operator hears of it
        [red] = [e for e in json.loads((w.slice_dir / "close-out.json").read_text())["entries"]
                 if "red without the fixes" in e["headline"]]
        assert red["proposal"].startswith("card: ")
        assert f"asks: {red['id']} — {red['headline']}" \
            in wait(w.slice_dir)[1].splitlines()


def test_a_fix_in_a_shared_repo_goes_out_with_the_others():
    """It is committed on the branch checked out there, as every session
    commits there, and the operator had read that it was not made."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            ruled_fix(w.slice_dir, "the chart", repo="Sibling")

        w = fixes_world(tmp, plant=plant, sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        made = []
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (reports(made), doing(fix_in(w.repo, "B1"), lambda loop: made.append(
                (w.sib, commit_file(w.sib, "chart.yaml", "the new tag\n",
                                    "B2: the ruled change")))))])
        assert fixes_to_exit(r) == 0
        b2 = load_state(w.slice_dir)["fixes"]["entries"]["B2"]
        sha = sh(w.sib, "rev-parse", "origin/main")
        assert (b2["state"], b2["commit"], b2["repo"]) == (
            "landed", sha, str(w.sib)), b2["reason"]
        assert ("Sibling", True) in r.delivery_gate_calls
        assert f"  - {w.sib} — main, the branch that is checked out there" \
            in r.wrap_up_sessions[0]["prompt"]


def test_a_shared_repos_fix_that_is_left_out_is_said_to_stand_there():
    """Nothing takes a commit back where other sessions stand on it."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the chart", repo="Sibling"))
        with_state(w.slice_dir, shared_repos=[str(w.sib)])
        for timed_out in (True, False):
            made = []
            r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                          delivery_gates=[False, False], wrap_ups=[
                (TIMED_OUT if timed_out else reports(made),
                 lambda loop, made=made: made.append((w.sib, commit_file(
                    w.sib, "chart.yaml", f"{loop}\n",
                    "B1: the ruled change"))))])
            assert fixes_to_exit(r) == 0
            sha = sh(w.sib, "rev-parse", "main")
            [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
            assert b1["state"] == "carded"
            assert (f"`{sha[:12]}` in Sibling, which sessions share, has this "
                    "entry's id in the subject and stays there" if timed_out else
                    f"`{sha[:12]}` stays on main in Sibling, where other work "
                    "stands on it, and goes out with the next push there") \
                in b1["reason"]
            # it is a card by now: another pass makes it on a new mark alone
            close_out_fixes.fix_now_entry(w.slice_dir, "B1", "run-slice",
                                          change="once more")


def test_a_fix_committed_in_the_spec_repo_before_a_stop_is_recorded_as_made():
    """Nothing takes it back there, so the session of the pass that starts over
    is told of it by name. Where that one reports it as its entry's fix it is,
    and where it does not, it may be another slice's: each has a B1."""
    if shutil.which("git") is None:
        return
    for theirs in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            fix_before_a_stop(tmp, theirs)


def fix_before_a_stop(tmp, theirs):
    w = fixes_world(tmp, plant=lambda w: ruled_fix(
        w.slice_dir, "the design record", repo="specs"))

    def interrupted(loop):
        commit_file(w.specs, "design.md", "it syncs on start\n",
                    "B1: the design record syncs on start")
        raise KeyboardInterrupt

    r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                  wrap_ups=[(FIXES_DONE, interrupted)])
    with contextlib.redirect_stderr(io.StringIO()):
        assert fixes_to_exit(r) == 130
    sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
    r2 = FixesLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
        (reports([] if theirs else [(w.specs, sha)]),)])
    assert fixes_to_exit(r2) == 0
    b1 = load_state(w.slice_dir)["fixes"]["entries"]["B1"]
    assert (b1["state"], b1["commit"]) == (
        ("carded", None) if theirs else ("landed", sha)), b1["reason"]
    prompt = r2.wrap_up_sessions[0]["prompt"]
    assert f"  - `{sha[:12]}` in {w.specs}: B1: the design record" in prompt
    assert "or a session of another slice" in flat(prompt)


def test_a_fix_in_the_spec_repo_lands_with_its_commit_on_the_upstream():
    """An edit a project rule reserves for the operator's word, agreed to:
    the pass makes it in the spec repo, on the branch checked out there, and
    the commit as origin holds it is the record — no code repo is gated."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            eid = close_out_store.append_entry(
                w.slice_dir, "prose", "the design record says on demand", "b",
                consequence="a reader is misled", labels={**FIX_LABELS,
                                                          "repo": "specs"})
            close_out_wrap_up.restate_entry(w.slice_dir, eid, "wrap-up",
                                            "say it syncs on start",
                                            "design.md: on demand → on start; the rule")
            close_out_wrap_up.propose_entry(w.slice_dir, eid, "wrap-up",
                                            "Edit design.md on your word.", mark="word")
            testkit_fixes.ruled(w.slice_dir, eid)
            close_out_fixes.fix_now_entry(w.slice_dir, eid, "run-slice")

        w = fixes_world(tmp, plant=plant)

        made = []

        def edit(loop):
            made.append((loop.spec_root, commit_file(
                loop.spec_root, "design.md", "it syncs on start\n",
                "P1: the design record syncs on start")))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(reports(made), edit)])
        r.spec_push = True
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        sha = sh(w.specs, "log", "-1", "--format=%H", "--", "design.md")
        assert sh(w.specs, "merge-base", "--is-ancestor", sha, "origin/main") == ""
        p1 = entry_in(w.slice_dir, "P1")
        assert p1["strike"]["commit"] == sha
        assert p1["ruling"]["did"] == (
            f"fixed in the fixes pass: `{sha[:12]}` in specs — no gate of the "
            "fixes pass covers the spec repo")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["spec_commits"] == [[sha, "P1: the design record syncs on start"]]
        assert fx["entries"]["P1"]["repo"] == str(w.specs)
        assert not sh(w.repo, "branch", "--list", FIXES)


def test_a_kill_in_the_record_enters_each_fix_once():
    with fixing(fixes=TWO) as p:
        real, done = close_out_fixes.fixes_landed, []

        def dies(slice_dir, eid, *args, **kw):
            done.append(eid)
            real(slice_dir, eid, *args, **kw)
            raise Killed
        with patched(close_out_fixes, fixes_landed=dies):
            p.killed()
        did = p.did(done[0])
        assert p.delivers() == {"B1": "landed", "B2": "landed"}
        assert not p.r.did and p.did(done[0]) == did
        assert p.fx["entries"]["B1"]["commit"] == p.head(SIB)
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)


# -- a left-out wrap-up's landing ---------------------------------------------

def test_a_left_out_wrap_ups_branches_land_and_what_it_wrote_comes_back():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        assert close_out_routes.route(entry_in(w.slice_dir, w.event))[0] \
            == "operator:landing"
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True])
        assert fixes_to_exit(r) == 0
        # the landing is the driver's: no session
        assert not r.wrap_up_sessions
        assert set(r.delivery_gate_calls) == {("repo", True)}
        # the wrap-up's two commits picked onto the base, gated, pushed
        assert sh(w.repo, "log", "--format=%s", "origin/main").splitlines()[:3] \
            == ["B2: the status", "B1: the page", "docs: the doc phase"]
        p2 = sh(w.repo, "rev-parse", "origin/main")
        p1 = sh(w.repo, "rev-parse", "origin/main~1")
        assert {p1, p2}.isdisjoint({w.w1, w.w2})
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert fx["entries"][w.event]["state"] == "landed"
        assert fx["entries"][w.event]["commit"] == p2
        # the event ruled done, naming what landed, on the upstream's hash
        event = entry_in(w.slice_dir, w.event)
        assert event["strike"]["commit"] == p2
        assert event["ruling"]["did"].startswith(
            f"landed the wrap-up's branches in the fixes pass: 2 commit(s) in "
            f"repo, `{p2[:12]}` the last — the fixes pass's gate green over it "
            "(delivery_gate_r2.log), pushed, with no command that follows what "
            "it starts; what the wrap-up wrote to the store is back on B1, B2 "
            "and T1")
        # B1, unruled: its strike back, remapped to the commit that landed
        b1 = entry_in(w.slice_dir, "B1")
        assert b1["strike"]["commit"] == p1 and b1["strike"]["by"] == "wrap-up"
        assert b1["notes"][-1]["history"] == close_out_entry.LANDED
        # B2, ruled since: the ruling stands — no strike over it, a note
        b2 = entry_in(w.slice_dir, "B2")
        assert not b2["strike"] and b2["ruling"]["answer_lines"]["answer"] == "card"
        assert f"It had struck the entry — fixed (`{p2}`) — and the ruling " \
               "stands" in " ".join(b2["notes"][-1]["text"])
        # T1, ruled since: its restatement back, so the card filed from it is
        # the wrap-up's text; its mark is not
        t1 = entry_in(w.slice_dir, "T1")
        assert t1["restated"]["headline"] == "pin the page"
        assert not t1.get("wrap_up")
        card = close_out_document.card_view(w.slice_dir, ["T1"])
        assert card.startswith("pin the page\n\nA test that reads the page's status.")
        # no section opens with "not landed" any more
        assert close_out_document._ask_lead(t1, "Comes to you", "operator:x", "") is None
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"landed: {w.event} {p2}"]


def test_a_left_out_wrap_ups_picks_are_recorded_as_a_moved_origin_left_them():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        far = Path(tmp) / "far"
        sh(tmp, "clone", "-q", sh(w.repo, "remote", "get-url", "origin"),
           str(far))

        class Loop(FixesLoop):
            def _run_doc_gate(self, ds, *args, **kw):
                if not self.delivery_gate_calls:
                    pushed(far, "theirs.txt", "x\n")
                return super()._run_doc_gate(ds, *args, **kw)

        r = Loop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        p1, p2 = sh(w.repo, "rev-list", "--reverse", "-2",
                    "origin/main").split()
        assert "theirs.txt" in sh(w.repo, "ls-tree", "--name-only", p1)
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["picked"][w.event] == {str(w.repo): [[w.w1, p1], [w.w2, p2]]}
        assert entry_in(w.slice_dir, w.event)["strike"]["commit"] == p2
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == p1


def test_a_landing_stopped_before_its_record_brings_nothing_back_twice():
    """The store has what the wrap-up wrote by then, an entry of its own among
    it, and the event is not ruled."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)

        def stops(*_, **__):
            raise KeyboardInterrupt
        with patched(close_out_fixes, fixes_landed=stops):
            assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
        once = entry_in(w.slice_dir, "B1")
        assert once["strike"]
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
        assert entry_in(w.slice_dir, "B1") == once
        assert "is back on B1, B2 and T1" in \
            entry_in(w.slice_dir, w.event)["ruling"]["did"]


def dropped_over_a_stop(w, keep):
    """The pass of `left_out_world` stopped as its delivery begins, the picks
    but for those of `keep` taken off its branch by hand, and taken up."""
    def stops(*_):
        raise KeyboardInterrupt
    with patched(fixes_round, _round=stops):
        assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 130
    picks = [new for _, new in load_state(w.slice_dir)["fixes"]["picked"][
        w.event][str(w.repo)]]
    sh(w.repo, "checkout", "-q", FIXES)
    sh(w.repo, "reset", "-q", "--hard", "HEAD~2")
    for sha in picks:
        if sha in [picks[n] for n in keep]:
            sh(w.repo, "cherry-pick", sha)
    sh(w.repo, "checkout", "-q", "main")
    assert fixes_to_exit(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 0
    return picks, load_state(w.slice_dir)["fixes"]["entries"][w.event]


def test_a_landing_whose_commit_was_taken_out_by_hand_says_so():
    """And no strike by that commit comes back: its entry is not fixed."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[1])
        assert sh(w.repo, "log", "--format=%s", "-2", "origin/main"
                  ).splitlines() == ["B2: the status", "docs: the doc phase"]
        assert ent["state"] == "landed"
        did = entry_in(w.slice_dir, w.event)["ruling"]["did"]
        assert "1 commit(s) in repo" in did
        assert "1 more taken out by hand while the pass stood stopped: " \
            f"`{w.w1[:12]}`" in did
        b1 = entry_in(w.slice_dir, "B1")
        assert not b1["strike"]
        assert "that commit was taken out by hand, so the entry stands" in \
            " ".join(b1["notes"][-1]["text"])
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        picks, ent = dropped_over_a_stop(w, keep=[])
        assert ent["state"] == "carded"
        assert "were taken out by hand in repo" in ent["reason"]
        assert not entry_in(w.slice_dir, "B1")["strike"]


def test_a_landing_with_one_of_its_commits_left_out_is_carded():
    """Somebody pushed the first of the two over a stop, and the operator left
    the rest out. Recorded as landed, nobody hears of the second again."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        with patched(fixes_round, _round=raises(KeyboardInterrupt)):
            assert fixes_to_exit(FixesLoop(
                w.slice_dir, [], repo_root=w.repo)) == 130
        left = sh(w.repo, "rev-parse", FIXES)
        sh(w.repo, "push", "-q", "origin", f"{FIXES}~1:main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        r.fixes_answer = (fixes_delivery.LEAVE_OUT, "not the second one")
        assert fixes_to_exit(r) == 0
        ent = load_state(w.slice_dir)["fixes"]["entries"][w.event]
        assert ent["state"] == "carded" and left[:12] in ent["reason"]
        assert not entry_in(w.slice_dir, "B2")["strike"]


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
