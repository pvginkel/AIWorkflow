"""Tests for run_merge.py: a phase's merge into its base, a shared repo's over real git.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import loop_git  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import (  # noqa: E402
    edit_line,
    moved_base,
    real_shared_slice,
    shared_run,
    specs_phase,
    specs_worktree,
)
from testkit_slice import load_state, make_slice, rc  # noqa: E402


def test_an_unshared_targets_merge_is_the_fast_forward_it_always_was():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert not [c for _, c in r.fake_git.calls if c[0] == "worktree"]
        at_repo = [c for root, c in r.fake_git.calls
                   if str(root) == str(repo)
                   and c[0] in ("checkout", "merge", "branch")
                   and c[:2] != ("branch", "--list")]
        merge = at_repo.index(("merge", "--ff-only", "phase/074-P1"))
        assert at_repo[merge - 1:merge + 2] == [
            ("checkout", "main"), ("merge", "--ff-only", "phase/074-P1"),
            ("branch", "-D", "phase/074-P1")]
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert " in the worktree " not in writer


def test_a_worktree_left_dirty_at_the_merge_bails():
    def leaves_work_behind(loop):
        loop.fake_git.dirty_roots[str(specs_worktree(loop))] = " M api.md\n"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        gate = r._run_gate

        def gate_leaves_work_behind(*args, **kw):
            result = gate(*args, **kw)
            leaves_work_behind(r)
            return result

        r._run_gate = gate_leaves_work_behind
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "worktree dirty at merge" in bail["details"]
        assert str(specs_worktree(r)) in bail["details"]
        # the bail leaves the worktree for the resume, and the shared
        # checkout was never off its base to restore
        assert specs_worktree(r).exists()
        assert "worktree" in load_state(slice_dir)["phases"]["1"]


# -- a shared repo's phase over real git ---------------------------------------
#
# The worktree and the merge are git's own behaviour — a locked registration,
# a refused fast-forward, a conflict — so these run it for real: sessions,
# gates and kc stay scripted, every git call is git's.

def base_commit(n, text):
    """Another session's commit of api.md's line `n` on the shared base."""
    def step(loop):
        edit_line(loop.spec_root / "api.md", n, text)
        sh(loop.spec_root, "commit", "-qm", "another session's", "--",
           "api.md")
    return step


def base_edit(n, text):
    """Another writer's edit of api.md's line `n`, left uncommitted in the
    shared checkout."""
    def step(loop):
        edit_line(loop.spec_root / "api.md", n, text)
    return step


def subjects(specs):
    return sh(specs, "log", "--format=%s", "main").splitlines()


def test_a_shared_repos_phase_fast_forwards_its_base_and_leaves_nothing():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        seen = {}

        def looks(loop):
            seen["branch"] = sh(specs, "rev-parse", "--abbrev-ref", "HEAD")
            seen["listed"] = sh(specs, "worktree", "list", "--porcelain")

        r, code = shared_run(slice_dir, repo, specs, looks)
        assert code == 0
        work = r.worktree_root / "specs" / "074-P1"
        # while the phase worked, the shared checkout stayed on main and
        # the worktree was registered locked, on the phase's branch
        assert seen["branch"] == "main"
        assert f"worktree {work}\n" in seen["listed"]
        assert "branch refs/heads/phase/074-P1" in seen["listed"]
        assert "locked slice 074 P1: " in seen["listed"]
        assert r.gate_cwds == [work]
        # a fast-forward: no merge commit, the phase's commit on main
        assert not sh(specs, "log", "--merges", "--format=%H", "main")
        assert subjects(specs)[:2] == ["slice 074: stamp P1 done",
                                       "P1: the contract"]
        assert (specs / "api.md").read_text().startswith(
            "line 1, the phase's\n")
        assert "merged into main in specs (fast-forward)" \
            in (slice_dir / "log.txt").read_text()
        # nothing left behind: the worktree, its registration, the branch
        assert not work.exists()
        assert sh(specs, "worktree", "list", "--porcelain").count(
            "worktree ") == 1
        assert not sh(specs, "branch", "--list", "phase/074-P1")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and "worktree" not in ps
        assert ps["landed"]["head"] == sh(specs, "rev-parse", "main~1")


def test_a_base_that_moved_under_the_phase_gets_a_merge_commit():
    """The shared base moves with every session's commit; the branch is
    merged, never rebased — the phase's commits keep their shas."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_commit(10, "line 10, another session's"))
        assert code == 0
        merges = sh(specs, "log", "--merges", "--format=%s", "main")
        assert merges == "slice 074: merge phase/074-P1 (P1)"
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text
        assert "line 10, another session's" in text
        ps = load_state(slice_dir)["phases"]["1"]
        assert sh(specs, "merge-base", "--is-ancestor", ps["landed"]["head"],
                  "main") == ""
        assert "merged into main in specs (a merge commit — main had moved)" \
            in (slice_dir / "log.txt").read_text()


def test_a_shared_repos_landed_base_is_where_the_branch_forked():
    """The landed range starts where the branch forked from the base, taken
    before the merge (AIWF-104) — after it, the merge base is the branch's
    own head — whether the merge fast-forwards or makes a merge commit."""
    if shutil.which("git") is None:
        return
    for also in ((), (base_commit(10, "line 10, another session's"),)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, specs = real_shared_slice(tmp)
            r, code = shared_run(slice_dir, repo, specs, *also)
            assert code == 0
            landed = load_state(slice_dir)["phases"]["1"]["landed"]
            # the phase's one commit, from the commit it was made on
            assert landed["base"] \
                == sh(specs, "rev-parse", f"{landed['head']}^")
            assert sh(specs, "log", "--format=%s",
                      f"{landed['base']}..{landed['head']}") \
                == "P1: the contract"


def test_another_writers_edit_in_the_merges_way_is_swept_and_the_merge_goes_on():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_edit(10, "line 10, left uncommitted"))
        assert code == 0
        assert "slice 074: edits left uncommitted in specs, swept at P1's " \
               "merge" in subjects(specs)
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text
        assert "line 10, left uncommitted" in text
        assert not sh(specs, "status", "--porcelain", "--", "api.md")
        assert "swept into main: api.md" in (slice_dir / "log.txt").read_text()


def test_a_conflict_bails_for_a_hand_merge_and_the_resume_stamps_it():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs,
                             base_commit(1, "line 1, another session's"))
        assert code == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "Merge phase/074-P1 into main in" in bail["details"]
        assert "CONFLICT (content): Merge conflict in api.md" in bail["details"]
        # aborted: the shared checkout as it stood, the worktree kept
        assert not (specs / ".git" / "MERGE_HEAD").exists()
        assert not sh(specs, "status", "--porcelain", "--", "api.md")
        work = r.worktree_root / "specs" / "074-P1"
        assert work.exists()
        assert load_state(slice_dir)["phases"]["1"]["stage"] == "merging"

        # the operator merges by hand
        subprocess.run(["git", "merge", "-q", "phase/074-P1"], cwd=specs,
                       capture_output=True)
        (specs / "api.md").write_text(
            "line 1, as the operator settled it\n"
            + "".join(f"line {n}\n" for n in range(2, 11)))
        sh(specs, "add", "api.md")
        sh(specs, "commit", "-qm", "merge P1 by hand")

        r2 = RealGitLoop(slice_dir, [V["review_signoff"], V["test_clean"]],
                         resume=True, repo_root=repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r2) == 0
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and "worktree" not in ps
        assert not work.exists()
        assert not sh(specs, "branch", "--list", "phase/074-P1")
        said = subjects(specs)
        assert said.count("slice 074: stamp P1 done") == 1
        assert (said.index("slice 074: stamp P1 done")
                < said.index("merge P1 by hand"))
        assert "already merged into main" in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["bailouts"][0]["reported"] is True


def test_the_slice_tree_is_taken_back_out_of_the_branch_and_logged():
    """A writer that greps for plan.md finds the worktree's copy too. What
    the branch changed under slices/ goes back to the fork in one commit,
    and the gate runs again on the head that moved."""
    def misplaces(loop):
        work = Path(loop.state["phases"]["1"]["worktree"])
        plan = work / "slices" / "074_test_slice" / "plan.md"
        plan.write_text(plan.read_text() + "\n**Done (P1).** misplaced\n")
        stray = work / "slices" / "075_other" / "notes.md"
        stray.parent.mkdir(parents=True)
        stray.write_text("not this phase's\n")
        sh(work, "add", "-A")
        sh(work, "commit", "-qm", "P1: the done-record, in the wrong copy")

    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs = real_shared_slice(tmp)
        r, code = shared_run(slice_dir, repo, specs, misplaces)
        assert code == 0
        assert ("slice 074: slices/** taken back out of phase/074-P1 — the "
                "slice tree is never a phase's deliverable") in subjects(specs)
        shipped = sh(specs, "show", "main:slices/074_test_slice/plan.md")
        assert "misplaced" not in shipped
        assert not sh(specs, "ls-tree", "-r", "--name-only", "main", "--",
                      "slices/075_other")
        assert "line 1, the phase's" in (specs / "api.md").read_text()
        log = (slice_dir / "log.txt").read_text()
        assert "changed the slice tree — taken back out" in log
        assert "slices/074_test_slice/plan.md" in log
        assert "slices/075_other/notes.md" in log
        assert len(r.gate_cwds) == 2, "the moved head is gated again"


def test_a_merge_waits_out_another_gits_index_lock_and_gives_up_at_the_cap():
    lock = (128, "error: Unable to create '/specs/.git/index.lock': File "
                 "exists.\nfatal: Unable to write index.")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.attempts = [lock, lock]
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 0
        assert r.sleeps == [loop_git.INDEX_LOCK_WAIT] * 2

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = specs_phase(slice_dir, tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        r.fake_git.attempts = [lock] * loop_git.MERGE_ATTEMPTS
        with patched(kc_environment, shared_repo_dirs=lambda: {specs}):
            assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert f"in {loop_git.MERGE_ATTEMPTS} attempts" in bail["details"]
        assert "index.lock" in bail["details"]


# -- a base that moved under the branch ---------------------------------------
#
# The merge is `checkout <base>` + `merge --ff-only`, so a parallel session
# that lands on the base between the review and the merge kills the
# fast-forward. Rebasing by hand afterwards puts the record's shas on neither
# branch nor base, which the resume reads as lost work.

def test_a_moved_base_is_rebased_and_the_record_repointed_before_the_merge():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        moved_base(r, "2")
        r.fake_git.merge_base = "mb-before"
        r.fake_git.rebased_merge_base = "mb-after"
        assert run_to_exit(r) == 0
        # the phase's own rebase, before the doc branch's later one
        assert [c for _, c in r.fake_git.mutations("rebase")][0] \
            == ("rebase", "main")
        ps = load_state(slice_dir)["phases"]["1"]
        # the gate's green does not follow the rebase — it is dropped, so
        # the merge stage re-gates the reordered commits
        assert r.gate_calls == [("1", True), ("1", True)]
        assert ps["gate_green_commit"] == "new222"
        # the landed range is measured from the merge base as it is AFTER
        # the rebase, not the one read when the phase started
        assert ps["landed"] == {"root": str(repo), "base": "mb-after",
                                "head": "new222"}
        assert [c for _, c in r.fake_git.mutations("merge")][0] \
            == ("merge", "--ff-only", "phase/074-P1")
        assert "main moved by 2 commit(s) under phase/074-P1" \
            in (slice_dir / "log.txt").read_text()


def test_a_base_that_did_not_move_is_never_rebased():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], V["test_clean"]],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.fake_git.mutations("rebase")
        assert r.gate_calls == [("1", True)]


def test_a_branch_that_will_not_rebase_onto_the_moved_base_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        moved_base(r, "3")
        r.fake_git.fails.add(("rebase", "main"))
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "moved by 3 commit(s)" in bail["details"]
        assert "does not rebase onto it cleanly" in bail["details"]
        assert ("rebase", "--abort") in [c for _, c in r.fake_git.calls]
        assert not r.fake_git.mutations("merge")
        # the request is on the record, for the resume to recognise
        req = load_state(slice_dir)["phases"]["1"]["rebase_requested"]
        assert (req["base"], req["from"]) == ("main", "old111")


def test_a_rebase_that_changes_the_phases_diff_bails():
    """The one thing the rebase must not do is alter what the phase ships:
    proven by diffing the phase's own range before and after."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"]],
                         repo_root=repo)
        moved_base(r, "1")
        r.fake_git.diffs = ["- a\n+ b\n", "- a\n+ c\n"]
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["phase"] == "1"
        assert "changed the phase's diff" in bail["details"]
        assert "left rebased on new222" in bail["details"]
        assert not r.fake_git.mutations("merge")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["rebase_requested"]["from"] == "old111"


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
