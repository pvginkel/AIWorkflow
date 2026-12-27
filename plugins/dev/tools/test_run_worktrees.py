"""Tests for run_worktrees.py: a shared repo's phase in a linked worktree of its own.
"""

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import loop_git  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import (  # noqa: E402
    edit_line,
    gated_specs,
    real_shared_slice,
    set_aside_dir,
    spec_check_hint,
    specs_phase,
    specs_worktree,
)
from testkit_slice import flat, load_state, make_slice, resume_state  # noqa: E402

# -- a shared repo as a Target: the phase's worktree --------------------------
#
# A repo kc marks shared is one clone every environment of the project
# mounts, and whatever branch it stands on is every session's. The spec repo
# is one — and holds the driver's own run record besides. A phase on it works
# in a linked worktree of its own under the scratch root; the shared checkout
# never leaves its base, and the phase merges into it there.

def where_clause(work, root, base="main"):
    return (f" in the worktree {work} — a linked checkout of {root}; "
            f"{root}'s own tree stays on {base}, and the plan is edited "
            f"there, never under {work}/slices")


def test_a_shared_repos_phase_is_dispatched_gated_and_checked_in_its_worktree():
    """Every working-tree read and write of the phase goes to the worktree —
    the executor's pointer, the gate, the dirty checks — and the shared
    checkout is never checked out. No dispatch carries the old run-record
    fence: the record is untracked, so never in a worktree."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        gated_specs(tmp)
        specs = specs_phase(slice_dir, tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        work = specs_worktree(r)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0
        where = where_clause(work, specs)
        for role in ("code-writer", "code-reviewer"):
            for prompt in [p for got, p in r.prompts if got == role]:
                assert "git add -A" not in prompt
        assert where in next(p for role, p in r.prompts
                             if role == "code-writer")
        writer = flat(next(p for role, p in r.prompts
                           if role == "code-writer"))
        assert (f"after you hand back: {spec_check_hint(work)}, then `kc "
                f"project test` and `kc project lint` from {work}.") in writer
        assert r.gate_cwds and set(r.gate_cwds) == {work}
        adds = [c for root, c in r.fake_git.calls
                if c[:2] == ("worktree", "add")]
        assert adds == [("worktree", "add", "--lock", "--reason",
                         r.fake_git.lock_reasons[0], str(work), "-b",
                         "phase/074-P1", "main")]
        assert r.fake_git.lock_reasons[0].startswith("slice 074 P1: ")
        assert f"pid {os.getpid()}" in r.fake_git.lock_reasons[0]
        dirty_checks = [root for root, c in r.fake_git.calls
                        if c[:2] == ("status", "--porcelain")
                        and str(root) == str(work)]
        assert dirty_checks, "the phase never dirty-checked its worktree"
        assert not [c for root, c in r.fake_git.calls
                    if str(root) == str(specs) and c[0] == "checkout"]
        merges = [c for root, c in r.fake_git.calls
                  if str(root) == str(specs) and c[0] == "merge"]
        assert merges == [("merge", "-m", "slice 074: merge phase/074-P1 (P1)",
                           "phase/074-P1")]
        assert not work.exists() and not r.fake_git.worktrees
        state = load_state(slice_dir)
        assert "worktree" not in state["phases"]["1"]
        assert state["phases"]["1"]["landed"]["root"] == str(specs)
        assert state["shared_repos"] == [str(specs)]


def test_the_spec_repo_works_in_a_worktree_shared_or_not():
    """The tree holding the slice folder is never branched under the run,
    which writes its record there and asserts it on its base before every
    dispatch — kc's flag or no."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["shared_repos"] == []
        assert r.fake_git.lock_reasons
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert where_clause(specs_worktree(r), specs) in writer


def test_a_resume_resets_a_shared_repos_phase_in_its_worktree():
    """The dead round's uncommitted work goes with a plain `reset --hard` —
    in the worktree, where nothing but the phase writes. A code repo's
    resume resets its own tree, as ever."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs_phase(slice_dir, tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state("../specs", stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        work = specs_worktree(r)
        work.mkdir(parents=True)
        (work / ".git").write_text("gitdir: a fake's\n")
        r.fake_git.branch_at[str(work)] = "phase/074-P1"
        assert run_to_exit(r) == 0
        assert [(str(root), c) for root, c in r.fake_git.mutations("reset")] \
            == [(str(work), ("reset", "--hard", "HEAD"))]
        assert not r.fake_git.mutations("restore")
        assert not [c for _, c in r.fake_git.calls
                    if c[:2] == ("worktree", "add")], "reused, not re-added"
        assert f"resuming at stage executor in {work}" \
            in (slice_dir / "log.txt").read_text()

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "state.json").write_text(
            json.dumps(resume_state(PROJECT, stage="executor")))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0
        assert [c for _, c in r.fake_git.mutations("reset")] \
            == [("reset", "--hard", "HEAD")]
        assert not r.fake_git.mutations("restore")


def test_a_resume_reuses_the_worktree_or_adds_it_again_over_a_stale_registration():
    """The registration lives in the shared git dir, locked: another
    environment sees it pointing at nothing, and so does this one after a
    Reset wipes the scratch root. Either way the resume unlocks and prunes
    what holds the branch and adds the worktree again from the branch —
    the committed work is all there."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        branch = "phase/074-P1"
        ps = {"status": "pending", "stage": None, "executor_rounds": 1}

        def ensure(existing=branch):
            with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
                return r._ensure_worktree("1", ps, specs, "main", branch,
                                          existing)

        work = ensure(existing="")
        assert work == r.worktree_root / "specs" / "074-P1"
        assert ps["worktree"] == str(work)
        listed = sh(specs, "worktree", "list", "--porcelain")
        assert f"branch refs/heads/{branch}" in listed
        assert "locked slice 074 P1: " in listed
        edit_line(work / "api.md", 1, "committed")
        sh(work, "commit", "-qam", "the phase's work")
        edit_line(work / "api.md", 2, "left uncommitted")
        (work / "notes").mkdir()
        (work / "notes" / "new.md").write_text("an untracked draft\n")
        ps.update(status="in_progress", stage="review")

        # reused, reset to its last commit...
        assert ensure() == work
        text = (work / "api.md").read_text()
        assert "committed" in text and "left uncommitted" not in text
        # ...once what the reset dropped is set aside: a patch git applies
        # back, the untracked file copied and still in the tree, and nothing
        # of it showing in the spec repo's own status
        out = set_aside_dir(slice_dir)
        assert [rec["patch"] for rec in ps.pop("set_aside")] \
            == [str(out / "r1.patch")]
        assert (out / "r1-untracked" / "notes" / "new.md").read_text() \
            == "an untracked draft\n"
        assert (work / "notes" / "new.md").exists()
        assert "set-aside" not in sh(specs, "status", "--porcelain",
                                     "--untracked-files=all")
        sh(work, "apply", str(out / "r1.patch"))
        assert (work / "api.md").read_text() == text.replace(
            "line 2\n", "left uncommitted\n")
        # ...but as it stands under a reattach
        edit_line(work / "api.md", 2, "left uncommitted")
        r._reattach = {"phase": "1", "session": "sess-1"}
        assert ensure() == work
        assert "left uncommitted" in (work / "api.md").read_text()
        r._reattach = None

        # a Reset wiped the scratch root: the locked registration stays
        shutil.rmtree(r.worktree_root)
        assert ensure() == work
        assert "committed" in (work / "api.md").read_text()

        # another environment's registration holds the branch, at a path
        # that does not exist here
        sh(specs, "worktree", "unlock", str(work))
        sh(specs, "worktree", "remove", "--force", str(work))
        theirs = Path(tmp) / "env-b" / "074-P1"
        sh(specs, "worktree", "add", "-q", "--lock", "--reason",
           "slice 074 P1: env-b host-b pid 1", str(theirs), branch)
        shutil.move(str(theirs), str(Path(tmp) / "gone"))
        assert ensure() == work
        listed = sh(specs, "worktree", "list", "--porcelain")
        assert str(theirs) not in listed
        assert f"worktree {work}\n" in listed
        assert "committed" in (work / "api.md").read_text()


def test_the_shared_checkout_itself_on_the_branch_is_never_touched():
    """A hand checkout, or a run of a plugin that still branched the tree in
    place: never removed or moved — a stop."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        sh(specs, "checkout", "-qb", "phase/074-P1")
        ps = {"status": "in_progress", "stage": "review"}
        with patched(loop_git, WORKTREE_ROOT=r.worktree_root):
            try:
                r._ensure_worktree("1", ps, specs, "main", "phase/074-P1",
                                   "phase/074-P1")
            except Bailout as e:
                assert e.reason == "blocked"
                assert "checked out in place" in e.details
            else:
                raise AssertionError("the shared checkout's branch was taken")
        assert specs.exists()
        assert sh(specs, "rev-parse", "--abbrev-ref", "HEAD") == "phase/074-P1"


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
