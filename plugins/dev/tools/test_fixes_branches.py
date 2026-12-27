"""Tests for fixes_branches.py: the fixes on their branch and never on a base before origin has
them, an origin that moved taken in, and a checkout that another run works in.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_fixes_branches.py` or via pytest.
"""

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_delivery import FOLLOW, SCAN, WRAP, pushes  # noqa: E402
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
    raises,
)
from testkit_git import local_commit, sh  # noqa: E402

# -- origin moved --------------------------------------------------------------

def test_an_origin_that_moved_is_taken_in_and_the_fixes_gated_again_on_it():
    """In a project that has the driver take no origin too: its acceptance
    session does that, and the pass has none."""
    for config, gates in ((conf(), 1), (conf(), 2), (
            conf(take=False, lease=False, table=False), 2)):
        with fixing(config) as p:
            theirs, made = [], []
            comes = p.moves(APP, tips=theirs)
            # before the first gate, or as it runs, which makes one more
            given = ({"also": [comes]} if gates == 1 else {"prep":
                     lambda r, comes=comes: r.gate_at.update({1: comes})})
            given.setdefault("also", []).append(
                lambda _, p=p, made=made: made.append(p.head(APP, FIXES)))
            assert p.delivers(**given) == {"B1": "landed"}
            now = p.head(APP)
            assert p.head(APP, "main~1") == theirs[0] and now != made[0]
            assert p.out(APP) == ["elsewhere: theirs.txt", fix("B1")]
            assert ((str(p.repos[APP]), made[0]) in p.r.gated) is (gates == 2)
            assert (str(p.repos[APP]), now) in p.r.gated
            assert p.fx["entries"]["B1"]["commit"] == now
            assert p.entry("B1")["strike"]["commit"] == now
            assert now[:12] in p.did("B1")


def test_what_the_first_repos_build_commits_in_the_next_is_taken_in():
    """A green build of the app pins its image in the deploy repo, whose push
    was rejected until that commit is in."""
    with fixing(fixes=TWO) as p:
        assert p.delivers(commands={FOLLOW: [p.moves(APP, "pins.yaml")]}) == {
            "B1": "landed", "B2": "landed"}
        assert p.out(APP) == ["elsewhere: pins.yaml", fix("B2")]
        assert p.fx["entries"]["B2"]["commit"] == p.head(APP)
        assert [step for step in p.steps if step.startswith("push")] == [
            f"push {SIB}", f"push {APP}"]


def test_an_origin_the_fixes_conflict_with_leaves_them_out():
    with fixing() as p:
        assert p.delivers(also=[p.moves(APP, "a.txt", "theirs\n")]) == {
            "B1": "carded"}
        assert not p.steps and p.out(APP) == ["elsewhere: a.txt"]
        assert p.kept_on_its_branch(APP, fix("B1"))
        assert "origin moved" in p.card("B1")


def test_a_fixs_migration_beside_one_of_origins_leaves_the_fixes_out():
    """Two on one parent: the slice's is on the fixes' branch, and the base has
    none to hold origin's against."""
    config = CHECKED + ('\n[migrations]\npaths = ["versions/*.py"]\n'
                          'check = "true"\n')
    with fixing(config, commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold", also=(lambda loop: local_commit(
            p.repos[APP], "versions/0002_fix.py"),))
        p.moves(APP, "versions/0002_theirs.py")()
        assert p.delivers() == {"B1": "carded"}
        assert "both sides add migrations" in p.card("B1")
        assert p.out(APP) == ["elsewhere: versions/0002_theirs.py"]


def rebase_under_way(root):
    """What a rebase that was cut short leaves."""
    done = subprocess.run(
        ["git", "rebase", "-q", "-i", "origin/main"], cwd=root,
        env={**os.environ, "GIT_SEQUENCE_EDITOR": "sed -i 1ibreak"},
        capture_output=True, check=False)
    assert done.returncode == 0
    assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"


def test_a_rebase_of_the_drivers_that_a_kill_cut_short_is_taken_back():
    """And one that a person has under way there is theirs to end."""
    def dies(loop):
        real = loop._git_attempt

        def attempt(*args, root):
            if args[0] == "rebase":
                rebase_under_way(root)
                raise Killed
            return real(*args, root=root)
        loop._git_attempt = attempt

    with fixing() as p:
        p.killed(also=[p.moves(APP)], prep=dies)
        assert p.delivers() == {"B1": "landed"}
        assert p.out(APP) == ["elsewhere: theirs.txt", fix("B1")]
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        root = p.repos[APP]
        p.stops(4, "delivery_hold")
        sh(root, "checkout", "-q", FIXES)
        rebase_under_way(root)
        assert "is on HEAD" in p.stops(3, "blocked")["details"]
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "HEAD"
        sh(root, "rebase", "--continue")
        assert p.delivers() == {"B1": "landed"}


# -- a checkout where others work ---------------------------------------------

def test_another_runs_checkout_is_not_moved():
    with fixing(CHECKED, commands={SCAN: [1]}) as p:
        root = p.repos[APP]
        p.stops(4, "delivery_hold")
        sh(root, "checkout", "-q", "-b", "phase/080-p1", p.start[APP])
        p.stops(3, "blocked")
        assert not p.r.did and p.subjects(APP) == []
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        # left out, its edits stay
        (root / "b.txt").write_text("another run's edit\n")
        assert p.delivers(answer=("leave-out", "no")) == {"B1": "carded"}
        assert p.head(APP) == p.start[APP] == p.head(APP, "HEAD")
        assert sh(root, "rev-parse", "--abbrev-ref", "HEAD") == "phase/080-p1"
        assert (root / "b.txt").read_text() == "another run's edit\n"
        assert p.subjects(APP, FIXES) == [fix("B1")]
        assert not (p.slice_dir / "set-aside").exists()


def test_another_slices_phase_never_stands_on_what_a_stop_holds():
    """Its phase is cut from the base while the pass stands stopped, and lands
    there once the fixes are left out, or while they still wait."""
    for answered in (True, False):
        with fixing(CHECKED, commands={SCAN: [1]}) as p:
            root = p.repos[APP]
            p.stops(4, "delivery_hold")
            sh(root, "checkout", "-q", "-b", "phase/075-P1", "main")
            local_commit(root, "next.txt")
            if answered:
                assert p.delivers(answer=("leave-out", "a password")) == {
                    "B1": "carded"}
                assert sh(root, "rev-parse", "--abbrev-ref",
                          "HEAD") == "phase/075-P1"
            sh(root, "checkout", "-q", "main")
            sh(root, "merge", "-q", "--ff-only", "phase/075-P1")
            sh(root, "push", "-q", "origin", "main")
            assert p.out(APP) == ["local: next.txt"]
            if not answered:
                assert p.delivers() == {"B1": "landed"}
                assert p.out(APP) == ["local: next.txt", fix("B1")]


def test_no_base_has_the_fixes_before_origin_does():
    """What another session finds in a checkout where the pass is at work: as
    the check reads them, as the wrapper pushes them, and after a kill in
    either. What it commits there meanwhile takes nothing of the pass's
    along (blocking 1 of the review of W6's fixes)."""
    bases = []

    def looks(code, then=lambda *_: None):
        def call(loop, env, log_path):
            root = Path(env["DEV_PUSH_REPO"])
            bases.append(sh(root, "log", "-1", "--format=%s", "main"))
            assert sh(root, "rev-parse", "HEAD") == env["DEV_PUSH_COMMIT"]
            then(loop, env, log_path)
            return code
        return call

    def commits(loop, env, log_path):
        """Another session's commit on the base, made without the checkout."""
        root = Path(env["DEV_PUSH_REPO"])
        sh(root, "update-ref", "refs/heads/main", sh(
            root, "commit-tree", "main^{tree}", "-p", "main", "-m", "theirs"))

    both = conf(app=("before", "push", "follow"))
    with fixing(both, commands={
            SCAN: [looks(1, commits)]}) as p:
        p.stops(4, "delivery_hold")
        assert p.subjects(APP) == ["theirs"] and p.out(APP) == []
        assert p.delivers(commands={
            SCAN: [looks(0)], WRAP: [looks(0, pushes())]}) == {
                "B1": "landed"}
        assert p.out(APP) == [fix("B1")] and p.subjects(APP) == ["theirs"]
    for how in ({SCAN: [raises(Killed())]}, {WRAP: [raises(Killed())]}):
        with fixing(both, commands=how) as p:
            p.killed()
            assert p.subjects(APP) == [] and p.out(APP) == []
            assert p.delivers(commands={WRAP: [pushes()]}) == {
                "B1": "landed"}
    assert not [subject for subject in bases if subject == fix("B1")]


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
