"""Tests for run_repos — a dead round's work set aside, the repos that are shared, and the
trees a run leaves on their bases.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_repos.py` or via pytest.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
from testkit_delivery import door, logged, quiet  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_git import local_commit, sh  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import (  # noqa: E402
    DEAD_ROUND_DIFF,
    commits_round,
    dead_round_in,
    set_aside_dir,
    specs_phase,
    specs_worktree,
)
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import load_state, make_slice, resume_state  # noqa: E402

# -- a resume sets a dead round's uncommitted work aside (AIWF-58) -------------

def set_aside_diff(patch):
    """The driver's `git diff` that writes the set-aside patch to `patch`."""
    return ("diff", "--binary", "--no-ext-diff", "--no-textconv",
            "--no-color", f"--output={patch}", "HEAD")


def calls_at(loop):
    return [(str(root), c) for root, c in loop.fake_git.calls]


def test_a_resume_sets_the_dead_rounds_work_aside_before_the_reset():
    """SecretRotator slice 051: the writer hit the session cap with its test
    edits uncommitted, and the resume's reset dropped them. The reset
    stays; the patch, byte for byte, and copies of the untracked files go
    under the phase's `set-aside/` first, and the next writer is told where
    — and that the dead round's done-record may describe the patch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], commits_round(repo)),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo, {"notes.txt": "half a thought\n",
                                "tests/new/test_api.py": "def test(): ...\n"})
        os.symlink("notes.txt", repo / "link.txt")
        r.fake_git.untracked[str(repo)].append("link.txt")
        assert run_to_exit(r) == 0
        out = set_aside_dir(slice_dir)
        patch, copies = out / "r1.patch", out / "r1-untracked"
        assert (out / ".gitignore").read_text() == "*\n"
        assert patch.read_text() == DEAD_ROUND_DIFF
        assert (copies / "notes.txt").read_text() == "half a thought\n"
        assert (copies / "tests" / "new" / "test_api.py").read_text() \
            == "def test(): ...\n"
        assert os.readlink(copies / "link.txt") == "notes.txt"
        assert (repo / "notes.txt").exists(), "the untracked stay in the tree"
        calls = calls_at(r)
        reset = calls.index((str(repo), ("reset", "--hard", "HEAD")))
        saved = calls.index((str(repo), set_aside_diff(patch)))
        listed = calls.index((str(repo), ("ls-files", "--others",
                                          "--exclude-standard", "-z")))
        assert saved < reset and listed < reset
        assert ("[P1] the dead round's uncommitted work set aside before the "
                f"reset: {patch}; 3 untracked file(s) copied to {copies} "
                "(still in the tree)") in (slice_dir / "log.txt").read_text()
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert ("Code-writer round 1 of this phase died with uncommitted "
                "work") in writer
        assert f"`{patch}` is its `git diff HEAD`, and `{copies}` holds " \
            "copies of its 3 untracked files" in writer
        assert "may describe the patch rather than the tree" in writer
        assert "set_aside" not in load_state(slice_dir)["phases"]["1"]


def test_a_shared_repos_resume_sets_aside_from_its_worktree():
    """The second resume site: the worktree is the tree being reset, so it
    is the one read — never the shared checkout, which stays on its base."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state("../specs", stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        work = specs_worktree(r)
        work.mkdir(parents=True)
        (work / ".git").write_text("gitdir: a fake's\n")
        r.fake_git.branch_at[str(work)] = "phase/074-P1"
        dead_round_in(r, work, {"draft.md": "draft\n"})
        r.script[0] = (*V["exec_done"], commits_round(work))
        assert run_to_exit(r) == 0
        out = set_aside_dir(slice_dir)
        assert (out / "r1.patch").read_text() == DEAD_ROUND_DIFF
        assert (out / "r1-untracked" / "draft.md").read_text() == "draft\n"
        calls = calls_at(r)
        assert calls.index((str(work), set_aside_diff(out / "r1.patch"))) \
            < calls.index((str(work), ("reset", "--hard", "HEAD")))
        assert not [c for root, c in calls if root == str(specs)
                    and (c[0] == "ls-files" or "--output=" in " ".join(c))]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert f"`{out / 'r1.patch'}` is its `git diff HEAD`" in writer


def test_a_resume_over_a_clean_tree_sets_nothing_aside():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        assert r.fake_git.mutations("reset"), "the reset runs as ever"
        assert not set_aside_dir(slice_dir).exists()
        assert not [c for _, c in r.fake_git.calls
                    if c[0] == "ls-files" or "--output=" in " ".join(c)]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert "set it aside" not in writer
        assert "uncommitted work set aside" \
            not in (slice_dir / "log.txt").read_text()


def test_a_reattaching_resume_sets_nothing_aside():
    """The reattached session needs its tree as it left it: no reset, so
    nothing to save from one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT, stage="executor")
        state["in_flight"] = {
            "phase": "1", "role": "code-writer", "round": 1,
            "verdict_path": str(slice_dir / "phases" / "P1"
                                / "executor_result_r1.json"),
            "session": "sess-crashed", "started_at": "t"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], commits_round(repo)),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo, {"notes.txt": "half a thought\n"})
        assert run_to_exit(r) == 0
        assert r.spawned[0][4] == "sess-crashed"
        assert not r.fake_git.mutations("reset")
        assert not set_aside_dir(slice_dir).exists()
        assert "set_aside" not in load_state(slice_dir)["phases"]["1"]


def test_the_set_aside_line_reaches_the_first_writer_after_the_resume_only():
    """A red gate's fix round is a second writer in the same run: the note
    was the first one's, and the state no longer holds it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], commits_round(repo)),
                                     FIXER_ISSUES, V["exec_done"],
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo, gates=[False, True])
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo)
        assert run_to_exit(r) == 0
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert len(writers) == 2
        assert "may describe the patch rather than the tree" in writers[0]
        assert "set it aside" not in writers[1]
        # no untracked files: no copies, and the prompt names none
        assert "untracked" not in writers[0].split("Code-writer round 1")[1]
        assert not (set_aside_dir(slice_dir) / "r1-untracked").exists()
        assert "set_aside" not in load_state(slice_dir)["phases"]["1"]


def test_a_set_aside_never_overwrites_an_earlier_one():
    """A second resume of the same round — the first set-aside saved, the
    reset or the dispatch after it failed — takes the next free name."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        out = set_aside_dir(slice_dir)
        out.mkdir(parents=True)
        (out / "r1.patch").write_text("the first resume's\n")
        (out / "r1-2-untracked").mkdir()
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], commits_round(repo)),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        dead_round_in(r, repo)
        assert run_to_exit(r) == 0
        assert (out / "r1.patch").read_text() == "the first resume's\n"
        assert (out / "r1-3.patch").read_text() == DEAD_ROUND_DIFF
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert f"`{out / 'r1-3.patch'}` is its `git diff HEAD`." in writer


def test_a_set_aside_that_fails_bails_before_the_reset():
    """Losing the work is what the set-aside is for, so a save that cannot
    be made stops the resume rather than resetting — a git failure and a
    copy that cannot be made alike."""
    def git_fails(loop, slice_dir, repo):
        dead_round_in(loop, repo)
        loop.fake_git.fails.add(
            set_aside_diff(set_aside_dir(slice_dir) / "r1.patch"))

    def copy_fails(loop, slice_dir, repo):
        dead_round_in(loop, repo)
        loop.fake_git.untracked[str(repo)] = ["gone.txt"]   # not on disk

    for breaks in (git_fails, copy_fails):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            (slice_dir / "state.json").write_text(
                json.dumps(resume_state(PROJECT, stage="executor")))
            r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
            r.fake_git.branches.add("phase/074-P1")
            breaks(r, slice_dir, repo)
            assert run_to_exit(r) == 3, breaks.__name__
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert bail["phase"] == "1"
            assert "could not set the dead round's uncommitted work in " \
                f"{repo} aside" in bail["details"]
            assert "nothing was reset" in bail["details"]
            assert not r.fake_git.mutations("reset"), breaks.__name__
            assert not r.prompts
            assert "set_aside" not in load_state(slice_dir)["phases"]["1"]


# -- which repos are shared -----------------------------------------------------

def test_a_shared_primary_repo_is_refused_before_anything_runs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {repo.resolve()}):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "a shared primary repo is not supported" in bail["details"]
        assert not r.spawned and not r.fake_git.specs_ops()


def test_kc_not_saying_which_repos_are_shared_stops_the_run():
    """Without the answer a phase could branch a shared tree in place."""
    def broken():
        raise ValueError("`kc env describe --output=json` failed (rc=1): "
                         "no pod")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, shared_repo_dirs=broken):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "which repos of this environment are shared" in bail["details"]
        assert "`kc env describe --output=json` failed" in bail["details"]
        assert not r.spawned


def test_a_resume_reads_the_shared_repos_the_run_recorded():
    """A phase that began in a worktree finishes in one, whatever kc says
    now — and kc is not asked."""
    def never():
        raise AssertionError("a resume with a record must not ask kc")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        other = Path(tmp) / "elsewhere"
        state = resume_state(PROJECT, stage="executor")
        state["shared_repos"] = [str(other)]
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        with patched(kc_environment, shared_repo_dirs=never):
            assert run_to_exit(r) == 0
        assert r._shared_dirs() == {other}
        assert load_state(slice_dir)["shared_repos"] == [str(other)]


# -- the shared spec tree -----------------------------------------------------
#
# That one working tree is shared with every parallel session — other run
# loops, plan loops, the operator's own. The run never moves it; what is left
# here is the run leaving the trees it does branch as it found them, never
# adopting another run's abandoned phase branch as its base, and refusing to
# commit or dispatch while the spec tree is off its base.

def test_a_bail_checks_every_touched_repo_back_out_onto_its_base():
    """The bail is decided after the session ended and every resume path
    checks its own branch out again — so the tree is left as the run found
    it, and a parallel session can no longer commit onto this phase
    branch."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [("code-writer", {"outcome": "blocked",
                                           "summary": "cannot proceed"})],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        assert [c for root, c in r.fake_git.mutations("checkout")
                if str(root) == str(repo)][-1] == ("checkout", "main")
        assert r.fake_git.branch_at[str(repo)] == "main"
        assert "left on phase/074-P1, checked main back out" \
            in (slice_dir / "log.txt").read_text()


def test_a_bail_leaves_a_repo_with_uncommitted_work_where_it_is():
    """A checkout would carry the work across or refuse — either way it is
    someone's, so the branch stays and the log says so."""
    def leaves_work_behind(loop):
        loop.fake_git.dirty_roots[str(loop.repo_root)] = " M src/api.py\n"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], leaves_work_behind)],
                         repo_root=repo)
        r._nudge = lambda *a, **kw: None   # the nudge commits nothing
        assert run_to_exit(r) == 3
        assert r.fake_git.branch_at[str(repo)] == "phase/074-P1"
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if c == ("checkout", "main")]
        assert "left on phase/074-P1 with uncommitted work — not touched" \
            in (slice_dir / "log.txt").read_text()


def test_an_interrupt_leaves_the_branches_alone():
    """--resume may reattach the in-flight session, which needs the worktree
    it was interrupted on."""
    def interrupt(loop):
        raise KeyboardInterrupt

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], interrupt)],
                         repo_root=repo)
        assert run_to_exit(r) == 130
        assert r.fake_git.branch_at[str(repo)] == "phase/074-P1"
        assert not [c for _, c in r.fake_git.mutations("checkout")
                    if c == ("checkout", "main")]


def test_another_runs_phase_branch_is_never_adopted_as_a_base():
    """`_base_branch` records whatever the tree is on the first time the loop
    touches a repo. On a phase branch left by a run that bailed, that would
    cut this slice's branches from another slice's work and fast-forward into
    it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.fake_git.branch_at[str(repo)] = "phase/073-P2"
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/073-P2, another run's branch" in bail["details"]
        assert "the run of slice 073 left it there" in bail["details"]
        assert not r.spawned
        assert load_state(slice_dir)["bases"] == {}


def test_a_spec_repo_off_its_base_bails_before_the_next_dispatch():
    """An agent dispatched now would commit its plan edits and close-out
    entries onto someone else's branch. The run never moves that tree, so the
    stop names what did: a hand checkout, or an older plugin's run."""
    def moves_the_specs_checkout(loop):
        loop.fake_git.branch_at[str(loop.spec_root)] = "phase/191-P3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [(*V["exec_done"], moves_the_specs_checkout)],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/191-P3, not main" in bail["details"]
        assert "a hand checkout, or a run of a plugin before" \
            in bail["details"]
        assert "check out main there and resume" in bail["details"]
        # the reviewer was never dispatched onto that branch
        assert [role for role, *_ in r.spawned] == ["code-writer"]
        # and the bail did not yank that tree back either: the branch is
        # another run's, so only its owner (or the operator) moves it
        assert r.fake_git.branch_at[str(r.spec_root)] == "phase/191-P3"
        assert "which this run did not check out" \
            in (slice_dir / "log.txt").read_text()


def test_the_report_refuses_a_spec_repo_off_the_recorded_base():
    """close-out.md is committed into the shared tree at run start."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        state = resume_state(PROJECT)
        state["bases"] = {str(specs): "main", str(repo): "main"}
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        r.fake_git.branch_at[str(specs)] = "operator-edits"
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on operator-edits, not main" in bail["details"]
        assert not r.spawned
        assert not r.fake_git.specs_ops()


def test_the_stamp_refuses_a_spec_repo_off_its_base():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(specs): "main"}, "phases": {}}
        r.fake_git.branch_at[str(specs)] = "phase/191-P3"
        try:
            r._stamp_done("1")
        except Bailout as exc:
            assert exc.reason == "blocked"
            assert "check out main there and resume" in exc.details
        else:
            raise AssertionError("the stamp must not commit off the base")
        assert not r.fake_git.specs_ops()


# -- whose checkout it is ------------------------------------------------------

def test_no_run_works_in_a_checkout_that_stands_on_another_runs_branch():
    """The slice stood at a question, and another one's fixes pass was stopped in
    its test-fixer's round: its branch is checked out with that round's edits.
    The run was resumed there, had its own fixer commit on it, took its base to
    the other's red fix and pushed it (blocking 2 of the review of W6's
    fixes)."""
    for branch, whose in (("phase/075-fixes", "the fixes pass of slice 075"),
                          ("phase/075-P2", "the run of slice 075")):
        with door(ahead=("App",)) as d:
            base = d.head(d.app)
            sh(d.app, "checkout", "-q", "-b", branch)
            local_commit(d.app, "src/theirs.py")
            (d.app / "src" / "half.py").write_text("half\n")
            assert d.runs() == 3
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "blocked" and whose in bail["details"]
            assert not d.r.did and d.head(d.app) == base
            assert (d.app / "src" / "half.py").exists()
            assert sh(d.app, "rev-parse", "--abbrev-ref", "HEAD") == branch
            # and goes on once the checkout is back
            (d.app / "src" / "half.py").unlink()
            sh(d.app, "checkout", "-q", "main")
            assert d.runs([V["test_clean"]]) == 0, logged(d, "")[-20:]
            assert d.out(d.app) and d.head(d.app) == base


def test_a_run_under_way_stops_where_another_takes_its_checkout():
    """Both drivers alive: a pass takes its branch while this run's docs are
    written in the primary repo, or its phases elsewhere."""
    def taken(loop):
        sh(d.deploy, "checkout", "-q", "-b", "phase/075-fixes")

    with door(ahead=("App",)) as d:
        d.r.state["phases"]["2"] = {"status": "pending", "target": "../Deploy"}
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().rstrip() + "\n\n### P2 — the chart\n"
                        "Target: ../Deploy\n\nThe chart has it.\n")
        taken(d.r)
        d.r._save_state()
        d.r.resume = True
        try:
            quiet(lambda: d.r._run_phase(next(
                p for p in d.r._load_plan() if p.id == "2")))
        except Bailout as bail:
            assert bail.reason == "blocked"
            assert "the fixes pass of slice 075" in bail.details
        else:
            raise AssertionError("the phase ran on the other's branch")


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
