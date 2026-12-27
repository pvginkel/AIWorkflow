"""Tests for run_landed.py: the range a phase landed, and where each repo stood before the
slice.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
from tail_prompts import STARTS_LINE, STARTS_ROW  # noqa: E402
from testkit_git import local_commit, plain_git, pushed, sh  # noqa: E402
from testkit_lease import leased_slice, origin_loop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import doc_phase_resume, landed_in, load_state, make_slice  # noqa: E402

# -- the range a phase's merge records ----------------------------------------

def test_merge_records_the_phases_landed_range():
    """The ff-merge is the one moment the phase's own commits are bounded:
    the branch's merge base is the base branch's sha just before the merge,
    the head is the branch tip. Both go on the phase's record — everything
    downstream reads the slice's shipped diff from there, never from the base
    branch since the slice began (which in parallel lanes carries the other
    lanes' merges)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["phases"]["1"]["landed"] == {
            "root": str(repo), "base": "base123", "head": "abc123"}


# -- where each repo stood before the slice: a test-fixer's measure ----------
#
# Slice 039's product regression was ruled "a flake or a test race", and on
# that brief the test-fixer edited after 13 seconds. A fixer measures the red
# first, on the base branch as it stands and on the commit before the slice,
# which the driver names from its landings.

def test_the_slice_starts_are_each_repos_first_landing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        other = Path(tmp) / "Other"
        other.mkdir()
        link = Path(tmp) / "repo-link"
        link.symlink_to(repo)
        a, b, c, d = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {
            "1": {"status": "merged", **landed_in(repo, a, b)},
            "2": {"status": "merged", **landed_in(other, c, d)},
            # the same repo by another path, landed later: not its start
            "3": {"status": "merged", **landed_in(link, b, c)},
            "4": {"status": "merged"},
            "5": {"status": "pending", **landed_in(Path(tmp) / "Third", d, d)},
        }}
        assert r._slice_starts() == {str(repo): a, str(other): c}
        assert r._slice_start(link) == a
        assert r._slice_start(Path(tmp) / "Third") is None
        assert r._starts_line() == STARTS_LINE.format(
            rows=f"  - {repo}: `{a}`\n  - {other}: `{c}`")
        r.state = {"phases": {"4": {"status": "merged"}}}
        assert r._slice_starts() == {} and r._starts_line() == ""


def test_the_test_and_doc_phases_name_where_each_repo_stood_before_the_slice():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        starts = STARTS_LINE.format(
            rows=STARTS_ROW.format(root=repo, sha="base123"))
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert f"- {line}\n{starts}" in test_prompt
        doc_prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert f"- {line}\n{starts}- Work on branch" in doc_prompt
    # no landing on record: no line, and nothing in its place
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        doc_phase_resume(slice_dir, repo, {"1": {}})
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "Before this slice" not in prompt
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        assert f"- {line}\n- Work on branch" in prompt


def test_the_commit_before_the_slice_is_on_origins_side_once_it_is_taken():
    """Held against the one its first phase was cut from, a red origin's
    commits brought would be the slice's own (review of W2)."""
    if shutil.which("git") is None:
        return
    for before, merged in ((False, False), (True, False), (False, True)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, other = leased_slice(tmp)
            if before:          # one of the operator's own, never pushed
                local_commit(repo, "src/older.py")
            start = sh(repo, "rev-parse", "main")
            mine = local_commit(repo, "src/slice.py")
            r = origin_loop(slice_dir, repo)
            r.state["phases"] = {"1": {"status": "merged", "landed": {
                "root": str(repo), "base": start, "head": mine}}}
            assert r._slice_start(repo) == start
            tip = pushed(other, "src/one.py", "one = 1\n")
            r._works_in_worktree = lambda root, merged=merged: merged
            assert r._take_test_origin()
            now = r._slice_start(repo)
            assert now == (sh(repo, "rev-parse", "main~1") if before else tip)
            names = sh(repo, "ls-tree", "-r", "--name-only", now).split()
            assert "src/one.py" in names and "src/slice.py" not in names
            assert ("src/older.py" in names) is before
            assert r._starts_line().count(now) == 1
            # once the slice is on origin, no later commit there is without it
            sh(repo, "push", "-q", "origin", "main")
            local_commit(repo, "src/more.py")
            sh(other, "pull", "-q", "--rebase")
            pushed(other, "src/two.py", "two = 2\n")
            assert r._take_test_origin()
            assert r._slice_start(repo) == now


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
