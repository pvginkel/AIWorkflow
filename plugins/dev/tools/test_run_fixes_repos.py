"""Tests for run_fixes_repos.py: each repo of the fixes pass set up, a gone scratch clone cloned
again, a repo it cannot set up, a person's work on a branch of the pass's name, and a left-out
wrap-up's commits that do not pick.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_fixes_repos.py` or via pytest.
"""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_fixes  # noqa: E402
import github_target  # noqa: E402
from testkit_delivery import SCAN, fixer, fixes  # noqa: E402
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIXES,
    FIXES_DONE,
    FixesLoop,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    left_out_world,
    ruled_fix,
)
from testkit_fixes_delivery import (  # noqa: E402
    APP,
    CHECKED,
    SIB,
    TWO,
    Killed,
    PassLoop,
    cut_short,
    fix,
    fixing,
    raises,
)
from testkit_git import (  # noqa: E402
    local_commit,  # noqa: E402
    plain_git,
    sh,
)
from testkit_loop import wait  # noqa: E402
from testkit_slice import GITHUB, SETUP_ARGV, load_state  # noqa: E402
from testkit_step_lists import close_out_step, pilot  # noqa: E402


def test_a_left_out_landing_that_does_not_pick_cleanly_is_carded():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp, conflict=True)
        origin = sh(w.repo, "rev-parse", "origin/main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls and not r.wrap_up_sessions
        assert sh(w.repo, "rev-parse", "origin/main") == origin
        assert sh(w.repo, "status", "--porcelain") == ""
        assert not sh(w.repo, "branch", "--list", FIXES), "an empty branch goes"
        reason = (f"the wrap-up's commit {w.w1[:12]} does not cherry-pick cleanly "
                  f"onto {FIXES} in repo (conflicts in a.txt)")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["entries"][w.event]["reason"] == reason
        event = entry_in(w.slice_dir, w.event)
        assert event["wrap_up"]["outcome"] == "card"
        assert not event["ruling"].get("did")
        # nothing the wrap-up wrote came back
        assert not entry_in(w.slice_dir, "B1")["strike"]
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == ["ended: exit 0", f"carded: {w.event} — {reason}"]


def test_what_a_person_did_there_before_the_delivery_never_goes_out():
    """On the fixes branch of a pass that starts over, and on one of that name
    from before any."""
    with fixing() as p:
        p.r = None
        assert p.run(also=[raises(KeyboardInterrupt())]) == 130
        with p.by_hand(APP) as root:
            local_commit(root, "mine.txt")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes")[-1] == "local: mine.txt"
    # where the session had made nothing yet, too
    with fixing() as p:
        assert p.run(wrap_ups=[
            (FIXES_DONE, raises(KeyboardInterrupt()))]) == 130
        with p.by_hand(APP) as root:
            local_commit(root, "mine.txt")
        assert p.delivers(wrap_ups=[p.session()]) == {"B1": "landed"}
        assert p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes") == ["local: mine.txt"]
    with fixing() as p:
        sh(p.repos[APP], "branch", FIXES)
        with p.by_hand(APP) as root:
            local_commit(root, "mine.txt")
        assert p.delivers() == {"B1": "landed"} and p.out(APP) == [fix("B1")]
        assert p.subjects(APP, "aside/074-fixes") == ["local: mine.txt"]


# -- the fixes pass's setup (AIWF-278) -----------------------------------------
#
# The pass runs after the run's end, which removes a scratch clone once nothing
# in it is the run's alone. Before anything else it sets up each repo it works
# in, as a run's start does, cloning such a clone again; a repo it cannot set
# up is a bail, `fixes_setup`, with nothing carded and every mark left on.

def recloning(w, fails=None):
    """(the `ensure_clone` calls as (target, owned), the patch) — the
    world's scratch root, and `ensure_clone` faked to clone the Widget's
    origin again at its clone path, or to raise `fails`."""
    calls = []

    def ensure(target, *, owned=False):
        calls.append((target, owned))
        if fails is not None:
            raise fails
        path = github_target.clone_path(target)
        sh(w.scratch, "clone", "-q", str(w.scratch / "origins" / "Widget.git"),
           str(path))
        return path

    return calls, patched(github_target, SCRATCH_ROOT=w.scratch,
                          ensure_clone=ensure)


def test_the_fixes_pass_sets_up_each_repo_it_works_in_before_its_dispatch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, sibling=True, plant=lambda w: ruled_fix(
            w.slice_dir, "the page reads wrong"))
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)

        # a red setup stays the warning it is at a run's start
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      setup_rcs=[1], wrap_ups=[(FIXES_DONE, works)])
        assert fixes_to_exit(r) == 0
        assert seen == [[w.sib, w.repo]]
        # and once more where the fix is, before the gate
        assert [(argv, cwd) for argv, cwd, _ in r.setup_runs] == [
            (SETUP_ARGV, root) for root in (w.sib, w.repo, w.repo)]
        log = (w.slice_dir / "log.txt").read_text()
        assert f"warning: [setup] {w.sib.name} → RED (exit 1" in log
        assert load_state(w.slice_dir)["fixes"]["entries"]["B1"]["state"] \
            == "landed"


def test_a_scratch_clone_the_runs_end_removed_is_cloned_again_and_its_fix_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, clone=True)
        assert not w.widget.exists()
        calls, patch = recloning(w)
        seen = []

        def works(loop):
            seen.append([cwd for _, cwd, _ in loop.setup_runs])
            fix_in(w.repo, "B1")(loop)
            fix_in(w.widget, "B2", "widget.yaml")(loop)

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True], wrap_ups=[(FIXES_DONE, works)])
        with patch:
            assert fixes_to_exit(r) == 0
        # cloned again, unowned, on the base the run recorded, and set up
        assert calls == [(GITHUB, False)]
        assert seen == [[w.repo, w.widget]]
        log = (w.slice_dir / "log.txt").read_text()
        assert (f"[fixes] Widget cloned again at {w.widget}, on develop — the "
                "run's end removed it") in log
        assert f"  - {w.widget} — branch {FIXES}" in r.wrap_up_sessions[0]["prompt"]
        # both fixes landed and pushed, the one in the present repo too
        assert sh(w.widget, "log", "-1", "--format=%s", "develop") \
            == "B2: the ruled change"
        assert sh(w.widget, "rev-parse", "develop") == sh(
            w.widget, "rev-parse", "origin/develop")
        assert sh(w.repo, "log", "-1", "--format=%s", "origin/main") \
            == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "landed"
        assert fx["entries"]["B2"]["repo"] == str(w.widget)
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def test_a_repo_the_fixes_pass_cannot_set_up_bails_with_every_fix_now_mark_on():
    """The incident: a gone repo was a soft failure, so the pass landed
    nothing and carded every entry, one in a present repo too. Now every
    repo's failure is one bail, before the store is committed or anything
    dispatched: the marks stay on, the entries pending, and the same command
    lands the fixes once the repos are back."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the widget pins the old tag", repo="Widget")

        w = fixes_world(tmp, plant=plant, sibling=True, clone=True)
        away = w.sib.with_name("Sibling.away")
        w.sib.rename(away)          # gone, and no scratch clone of the plan's
        with pilot():
            close_out_step(w.slice_dir, "pending")
            close_out_step(w.slice_dir, "active")
        store = (w.slice_dir / "close-out.json").read_text()
        calls, patch = recloning(w, fails=ValueError(
            "`git clone https://github.com/acme/Widget` failed (rc=128).\n"
            "fatal: could not read Username"))
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        err = io.StringIO()
        with patch, contextlib.redirect_stderr(err):
            assert fixes_to_exit(r) == 3
        assert calls == [(GITHUB, False)]
        assert not r.wrap_up_sessions and not r.setup_runs
        assert "BAIL-OUT (fixes_setup)" in err.getvalue()
        bail = json.loads((w.slice_dir / "bailout.json").read_text())
        assert {k: v for k, v in bail.items() if k not in ("details", "ts")} == {
            "reason": "fixes_setup", "phase": None, "question": False,
            "document": None, "attach": []}
        assert bail["details"].splitlines() == [
            f"{w.sib} is gone, and it is no scratch clone the pass clones "
            "again — restore it, then run the pass again",
            f"{w.widget} is gone, and cloning `{GITHUB}` there again failed: "
            "`git clone https://github.com/acme/Widget` failed (rc=128). "
            "fatal: could not read Username — clone it there, then run the "
            "pass again"]
        # nothing carded, the store untouched, every mark on
        assert (w.slice_dir / "close-out.json").read_text() == store
        assert [e["id"] for e, _ in close_out_fixes.fixes_worklist(w.slice_dir)] \
            == ["B1", "B2"]
        for eid in ("B1", "B2"):
            entry = entry_in(w.slice_dir, eid)
            assert entry["fix_now"] and not entry.get("restated")
            assert (entry.get("wrap_up") or {}).get("outcome") != "card"
            assert entry["proposal"] != close_out_fixes.FIXES_CARD_PROPOSAL
        state = load_state(w.slice_dir)
        fx = state["fixes"]
        assert [e["state"] for e in fx["entries"].values()] == ["pending"] * 2
        assert (fx["store"], fx["repos"]) == (None, {})
        assert (state["exit"]["code"], state["exit"]["pass"]) == (3, "fixes")
        assert not state["bailouts"], "the run's own, untouched"
        # the step banked, its clock stopped, as an interrupt or a halt leaves
        # it, and the close-out's clock running again
        close, fixes = state["close_out_progress"]
        assert (fixes["code"], fixes["state"]) == ("fixes", "active")
        assert "started" not in fixes and "paused" not in close
        where = os.path.abspath(w.slice_dir)
        code, out, _ = wait(w.slice_dir)
        assert (code, out.splitlines()) == (0, [
            "ended: exit 3", "reason: fixes_setup",
            f"bailout: {os.path.join(where, 'bailout.json')}",
            f"next: python3 {run_loop.SCRIPT} fixes {where} --detach"])
        # the repos back, the same command: both fixes land, one step
        away.rename(w.sib)
        calls, patch = recloning(w)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(
                          fix_in(w.repo, "B1"),
                          fix_in(w.widget, "B2", "widget.yaml")))])
        with patch:
            assert fixes_to_exit(r) == 0
        assert calls == [(GITHUB, False)]
        assert not (w.slice_dir / "bailout.json").exists()
        state = load_state(w.slice_dir)
        assert [e["state"] for e in state["fixes"]["entries"].values()] \
            == ["landed"] * 2
        assert [(s["code"], s["state"]) for s in state["close_out_progress"]] \
            == [("close-out", "active"), ("fixes", "done")]
        assert close_out_fixes.fixes_worklist(w.slice_dir) == []


def setups(p):
    """How often the last process ran `kc project setup`, per repo."""
    ran = [cwd.name for _, cwd, _ in p.r.setup_runs]
    return {name: ran.count(name) for name in (APP, SIB)}


def test_a_session_and_a_gate_find_their_repo_set_up_on_what_is_checked_out():
    """PassLoop holds each of these to it. An install of another tree reads as
    a red of the fixes' (PilotApp's slices 057 and 069)."""
    # origin has a new lock file since the run ended
    with fixing() as p:
        p.moves(APP, "lock")()
        assert p.delivers() == {"B1": "landed"}
        assert setups(p) == {APP: 2, SIB: 1}    # for the session, for the gate
    # it comes while the session works, and the pass is taken up again
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", also=[p.moves(APP, "lock")])
        assert setups(p) == {APP: 2, SIB: 1}    # once for both, origin's and the fix
        assert p.delivers() == {"B1": "landed"}
        assert setups(p) == {APP: 1, SIB: 1}    # nothing changed there since
    # in the middle of the test-fixer's round, whose session is taken up again
    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=cut_short())
        assert p.delivers(script=[fixer("clean", effect=fixes())]) == {
            "B1": "landed"}
        assert setups(p) == {APP: 2, SIB: 1}    # for that session, for the gate


def test_a_pass_cut_short_as_it_sets_a_repo_up_for_its_session_starts_over():
    """Its branches are cut by then, and nothing is on them."""
    for cut in (KeyboardInterrupt(), Killed()):
        with fixing(fixes=TWO) as p:
            given = {"wrap_ups": [], "setup_rcs": [0, cut]}
            if isinstance(cut, Killed):
                p.killed(**given)
            else:
                assert p.run(**given) == 130
            assert p.fx["stage"] == "cut" and not p.r.wrap_up_sessions
            assert p.delivers(wrap_ups=[p.session()]) == {
                "B1": "landed", "B2": "landed"}


def test_a_landings_commits_are_set_up_before_the_session():
    """They are picked onto the branch first, and may change what a repo
    installs."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = left_out_world(tmp)
        eid = ruled_fix(w.slice_dir, "the footer")
        r = PassLoop(w.slice_dir, [], repo_root=w.repo, wrap_ups=[
            (FIXES_DONE, fix_in(w.repo, eid))])
        assert fixes_to_exit(r) == 0
        assert not r.broken and len(r.wrap_up_sessions) == 1
        assert {ent["state"] for ent in load_state(w.slice_dir)["fixes"][
            "entries"].values()} == {"landed"}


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
