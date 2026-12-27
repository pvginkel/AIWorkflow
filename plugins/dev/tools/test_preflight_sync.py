"""Tests for preflight_sync: which checkouts the environment syncs, and what fast-forward, rebase,
ahead-only, dirty, detached, no upstream and a dead remote each do, with the retry of a fetch that
lost git's ref race and the second look a dirty tree gets.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_sync.py` or via pytest.
"""

import contextlib
import io
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_target  # noqa: E402
import preflight  # noqa: E402
import preflight_git  # noqa: E402
import preflight_sync  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    APP,
    _checkout,
    a_config,
    argv_has,
    refused,
    repo_rules,
    scripted_subprocess,
    synced,
)

# -- synced with origin ------------------------------------------------------

def test_a_repo_already_at_its_origin_is_left_alone():
    """The common case: fetch to learn where origin stands, then nothing —
    silent, and no working tree is inspected or moved."""
    subproc = scripted_subprocess(repo_rules("0\t0"))
    with synced(subproc):
        preflight_sync.check_synced(APP, None)
    assert subproc.called("fetch", "origin")
    assert not subproc.called("status")
    assert not subproc.called("merge") and not subproc.called("rebase")


def test_a_clean_repo_that_is_only_behind_fast_forwards():
    """Nothing local to preserve, so the base moves up to origin without
    writing a merge commit."""
    subproc = scripted_subprocess(repo_rules("0\t3"))
    with synced(subproc):
        preflight_sync.check_synced(APP, None)
    assert subproc.called("merge", "--ff-only", "@{u}")
    assert not subproc.called("rebase")


def test_local_commits_are_rebased_onto_the_moved_base():
    """Behind *and* ahead: the operator's commits are replayed on top rather
    than merged, keeping the branch the linear base the run loop expects."""
    subproc = scripted_subprocess(repo_rules("2\t3"))
    with synced(subproc):
        preflight_sync.check_synced(APP, None)
    assert subproc.called("rebase", "@{u}")
    assert not subproc.called("merge")


def test_a_rebase_that_conflicts_is_aborted_and_handed_back():
    """Preflight resolves nothing: it puts the repo back where it stood and
    names what the operator has to settle."""
    subproc = scripted_subprocess(repo_rules(
        "2\t3", first=[("rebase", (1, "", "CONFLICT (content): in app.py\n"))]))
    with synced(subproc):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 1
    assert subproc.called("rebase", "--abort")
    assert "App" in message and "origin/main" in message


def test_uncommitted_changes_are_never_pulled_over():
    """The one thing a syncing preflight must not do — the operator's dirty
    tree stays theirs, exit 1 for them to resolve."""
    subproc = scripted_subprocess(repo_rules("0\t3", dirty=" M app.py\n"))
    with synced(subproc):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 1 and "uncommitted" in message
    assert not subproc.called("merge") and not subproc.called("rebase")


def test_an_untracked_run_lock_is_not_uncommitted_work():
    """The run loop's lock, live or left by a close-out that predates its
    deletion, is no change a pull could clobber: the spec repo still syncs,
    in both profiles, with no second look — quoted paths included."""
    locks = ("?? slices/completed/057_x/run.lock\n"
             "?? \"slices/062 a b/run.lock\"\n")
    for strict in (None, {APP.resolve()}):
        subproc = scripted_subprocess(repo_rules("0\t3", dirty=locks))
        slept = []
        with synced(subproc), patched(preflight_git, _sleep=slept.append):
            preflight_sync.check_synced(APP, None, strict)
        assert subproc.called("merge", "--ff-only", "@{u}"), strict
        assert slept == [], strict


def test_beside_a_run_lock_any_other_change_is_still_refused():
    """Only the lock is passed over: an untracked file of another name, or a
    tracked run.lock modified, is uncommitted work as before."""
    for dirty, listed in (
            ("?? slices/completed/057_x/run.lock\n?? notes.md\n",
             "by hand.\n?? notes.md\n"),
            (" M slices/057_x/run.lock\n",
             "by hand.\n M slices/057_x/run.lock\n")):
        subproc = scripted_subprocess(repo_rules("0\t3", dirty=dirty))
        with synced(subproc):
            code, message = refused(preflight_sync.check_synced, APP, None)
        assert code == 1 and "uncommitted" in message, dirty
        assert message.endswith(listed), dirty
        assert not subproc.called("merge"), dirty


def test_a_fetch_that_fails_is_an_environment_failure():
    """Exit 2, not 1: an unreachable remote is network or credentials, nothing
    the project's contract can fix — and it is not retried, nor blamed on
    anyone: the message says what to check."""
    subproc = scripted_subprocess(repo_rules(
        "0\t0", first=[("fetch", (128, "", "fatal: could not read Username\n"))]))
    slept = []
    with synced(subproc), patched(preflight_git, _sleep=slept.append):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 2 and "origin" in message
    assert "could not read Username" in message
    assert "network, credentials" in message
    assert "environment's fault" not in message
    assert sum(argv_has(("fetch",), argv) for argv in subproc.calls) == 1
    assert slept == []


RACE = (1, "", "error: cannot lock ref 'refs/remotes/origin/main': is at "
               "1a2b3c but expected 4d5e6f\n"
               "error: incorrect old value provided\n")


class racing_subprocess(scripted_subprocess):
    """A scripted_subprocess whose first `races` fetches lose git's ref-update
    race to another session, and whose later fetches go through."""

    def __init__(self, races, rules=()):
        super().__init__(rules)
        self.races = races

    def run(self, argv, **kwargs):
        if argv_has(("fetch",), list(argv)) and self.races:
            self.races -= 1
            self.calls.append(list(argv))
            return subprocess.CompletedProcess(argv, *RACE)
        return super().run(argv, **kwargs)


def test_a_fetch_that_loses_the_ref_race_is_retried_and_the_sync_goes_on():
    """Another session fetching the same clone moved the ref first; a moment
    later the fetch goes through, and the repo syncs as usual."""
    subproc = racing_subprocess(1, repo_rules("0\t3"))
    slept = []
    with synced(subproc), patched(preflight_git, _sleep=slept.append):
        preflight_sync.check_synced(APP, None)
    assert sum(argv_has(("fetch",), argv) for argv in subproc.calls) == 2
    assert slept == [1]
    assert subproc.called("merge", "--ff-only", "@{u}")


def test_a_ref_race_that_persists_fails_naming_the_race():
    """Three attempts, then exit 2 with a message that names the race — not
    the network or credentials an agent would otherwise go and check."""
    subproc = racing_subprocess(5, repo_rules("0\t0"))
    slept = []
    with synced(subproc), patched(preflight_git, _sleep=slept.append):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 2
    assert sum(argv_has(("fetch",), argv) for argv in subproc.calls) == 3
    assert slept == [1, 2]
    assert "ref-update race" in message and "3 times" in message
    assert "rerun" in message
    assert "incorrect old value provided" in message
    assert "environment's fault" not in message


def test_a_detached_head_is_skipped_and_the_next_repo_still_syncs():
    """Nothing to pull onto — and one such checkout must not stop the
    environment's other repos from being brought up to date."""
    detached = Path("/work/Spike")
    subproc = scripted_subprocess([
        (("/work/Spike", "symbolic-ref"), (1, "", "")),
        *repo_rules("0\t0"),
    ])
    with synced(subproc, roots=(detached, APP)):
        preflight_sync.check_synced(detached, None)
    assert not subproc.called("/work/Spike", "fetch")
    assert subproc.called("/work/App", "fetch")


def test_a_branch_without_an_upstream_is_refused():
    """No upstream is not "in sync": skipped, the repo would report green
    having synced nothing, so it is refused (exit 1) naming the repo and the
    branch — and nothing is fetched, there is no remote to fetch from."""
    subproc = scripted_subprocess(repo_rules(
        "0\t0", first=[(("symbolic-ref",), (0, "feature/x\n", "")),
                       (("rev-parse", "@{u}"), (128, "", "no upstream\n"))]))
    with synced(subproc):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 1
    assert "App" in message and "feature/x" in message and "upstream" in message
    assert "--set-upstream-to=origin/feature/x" in message, (
        "a branch that is no run's keeps the set-upstream advice")
    assert not subproc.called("fetch")


def test_unpushed_commits_alone_are_left_where_they_are():
    """Ahead but not behind: those commits are the operator's, and the run loop
    pushes them in Delivery — preflight neither pushes nor rewrites them."""
    subproc = scripted_subprocess(repo_rules("2\t0"))
    with synced(subproc):
        preflight_sync.check_synced(APP, None)
    assert not subproc.called("merge") and not subproc.called("rebase")


def test_sync_roots_is_the_target_then_the_environments_other_checkouts():
    """In a KubeCoder pod every repo of the environment sits beside the target,
    so the siblings are the set; a directory without a `.git` and a plain file
    are not checkouts, and the target is not repeated among them."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for name in ("App", "Zebra", "Beta"):
            _checkout(work / name)
        (work / "Worktree").mkdir()
        (work / "Worktree" / ".git").write_text("gitdir: /work/App/.git/wt\n")
        (work / "notes").mkdir()
        (work / "pull-all.sh").write_text("")
        roots = preflight_sync.sync_roots(work / "App", None)
    assert [p.name for p in roots] == ["App", "Beta", "Worktree", "Zebra"]


def test_sync_roots_adds_a_spec_repo_only_when_it_is_not_already_a_sibling():
    """`spec_repo` is usually `../Specs` — already a sibling, and syncing it
    twice would be the second pull's error message. Elsewhere it is appended."""
    with tempfile.TemporaryDirectory() as tmp:
        work = _checkout(Path(tmp) / "work" / "App").parent
        _checkout(work / "Specs")
        outside = _checkout(Path(tmp) / "elsewhere" / "Specs")
        beside = preflight_sync.sync_roots(
            work / "App", a_config(spec_repo=work / "Specs"))
        elsewhere = preflight_sync.sync_roots(
            work / "App", a_config(spec_repo=outside))
    assert [str(p) for p in beside] == [str(work / "App"), str(work / "Specs")]
    assert [str(p) for p in elsewhere] == [
        str(work / "App"), str(work / "Specs"), str(outside)]


def _git(*args, cwd=None):
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _origin_and_clone(tmp, clone):
    """A bare origin with one commit on main, a clone of it at `clone`, and
    a seed checkout to move origin on with. Returns the seed."""
    bare = Path(tmp) / "origin.git"
    seed = Path(tmp) / "seed"
    _git("init", "-q", "--bare", "-b", "main", str(bare))
    _git("clone", "-q", str(bare), str(seed))
    _git("checkout", "-q", "-b", "main", cwd=seed)
    (seed / "README").write_text("one\n")
    _git("add", "README", cwd=seed)
    _git("commit", "-qm", "one", cwd=seed)
    _git("push", "-q", "origin", "main", cwd=seed)
    _git("clone", "-q", str(bare), str(clone))
    return seed


def test_sync_roots_appends_the_marked_scratch_clones_only():
    """A `github:` Target's clone carries the workflow's mark and is synced
    like a sibling; a clone someone made by hand under the scratch root is
    not the workflow's to pull."""
    with tempfile.TemporaryDirectory() as tmp:
        work = _checkout(Path(tmp) / "work" / "App").parent
        scratch = work / "scratch"
        for name in ("Marked", "Hand"):
            _git("init", "-q", str(scratch / name))
        _git("config", github_target.MARK_KEY, "acme/Marked",
             cwd=scratch / "Marked")
        with patched(github_target, SCRATCH_ROOT=scratch):
            roots = preflight_sync.sync_roots(work / "App", None)
    assert [str(p) for p in roots] == [str(work / "App"),
                                       str(scratch / "Marked")]


def test_a_marked_scratch_clone_behind_origin_is_fast_forwarded():
    """End to end over real git: the scratch clone gets exactly the siblings'
    sync."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        _origin_and_clone(Path(tmp) / "app", work / "App")
        clone = work / "scratch" / "Widget"
        seed = _origin_and_clone(Path(tmp) / "widget", clone)
        _git("config", github_target.MARK_KEY, "acme/Widget",
             cwd=clone)
        (seed / "README").write_text("two\n")
        _git("commit", "-qam", "two", cwd=seed)
        _git("push", "-q", "origin", "main", cwd=seed)
        with patched(github_target, SCRATCH_ROOT=work / "scratch"):
            preflight_sync.check_synced(work / "App", None)
        assert (clone / "README").read_text() == "two\n"


def test_plan_and_run_sync_the_environment_and_triage_does_not():
    """Intake pulls nothing. In run the sync sits after the clean-tree refusal
    (a dirty target hears that established message first) and before the
    baseline build, which must build the freshly pulled base."""
    assert "synced" in preflight.PROFILES["plan"]
    assert "synced" not in preflight.PROFILES["triage"]
    run = preflight.PROFILES["run"]
    assert (run.index("clean_tree") < run.index("synced")
            < run.index("baseline_build"))


# -- a dirty tree, looked at twice -------------------------------------------

DIRTY = (0, " M app.py\n", "")
CLEAN = (0, "", "")


def test_a_tree_dirty_for_a_moment_is_synced_on_the_second_look():
    """Another process's pull caught mid-checkout: dirty at the first look,
    clean one wait later — so the repo syncs, in both profiles, on the
    counts of the second look (here it gained a commit: a rebase, not the
    first look's fast-forward)."""
    for strict in (None, {APP.resolve()}):
        subproc = scripted_subprocess(repo_rules("0\t3", first=[
            ("rev-list", [(0, "0\t3", ""), (0, "1\t4", "")]),
            (("status", "--porcelain"), [DIRTY, CLEAN])]))
        slept, out = [], io.StringIO()
        with synced(subproc), patched(preflight_git, _sleep=slept.append), \
                contextlib.redirect_stdout(out):
            preflight_sync.check_synced(APP, None, strict)
        assert slept == [preflight_sync.DIRTY_RECHECK_WAIT], strict
        assert subproc.called("rebase", "@{u}"), strict
        assert not subproc.called("merge"), strict
        assert out.getvalue() == "", strict


def test_a_tree_the_other_process_brought_level_is_left_alone():
    """Dirty and behind at the first look, level with origin at the second:
    whatever was pulling finished the job, and nothing is left to do."""
    for strict in (None, {APP.resolve()}):
        subproc = scripted_subprocess(repo_rules("0\t3", first=[
            ("rev-list", [(0, "0\t3", ""), (0, "0\t0", "")]),
            (("status", "--porcelain"), DIRTY)]))
        with synced(subproc):
            preflight_sync.check_synced(APP, None, strict)
        assert not subproc.called("merge") and not subproc.called("rebase")


def test_a_tree_still_dirty_under_a_held_index_lock_is_told_to_wait_not_stash():
    """Another git process is working in the repo — its index.lock was there
    at the first look, the second, or both — and "commit or stash" would
    capture its half-applied work. Exit 1 naming the lock, in both profiles;
    the path git answers is relative to the repo."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = _checkout(Path(tmp) / "App")
        lock = repo / ".git" / "index.lock"
        looks = ((True, lambda s: None), (True, lambda s: lock.unlink()),
                 (False, lambda s: lock.write_text("")))
        for strict in (None, {repo.resolve()}):
            for held_first, during_wait in looks:
                lock.unlink(missing_ok=True)
                if held_first:
                    lock.write_text("")
                subproc = scripted_subprocess(repo_rules(
                    "0\t3", dirty=" M app.py\n", first=[
                        (("--git-path", "index.lock"),
                         (0, ".git/index.lock\n", ""))]))
                with synced(subproc, roots=(repo,)), \
                        patched(preflight_git, _sleep=during_wait):
                    code, message = refused(preflight_sync.check_synced, repo,
                                            None, strict)
                assert code == 1
                assert "another git process" in message
                assert str(lock) in message
                assert "so don't" in message and "wait for it to finish" in message
                assert "Commit or stash" not in message
                assert not subproc.called("merge")
                assert not subproc.called("rebase")


def test_a_tree_still_dirty_with_no_index_lock_gets_the_established_refusal():
    """No git process at work, and still dirty after the wait: someone's own
    uncommitted work, refused as it always was — looked at twice first."""
    subproc = scripted_subprocess(repo_rules("0\t3", dirty=" M app.py\n"))
    slept = []
    with synced(subproc), patched(preflight_git, _sleep=slept.append):
        code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 1
    assert message == ("`App` (/work/App) is 3 behind origin/main and has "
                       "uncommitted changes — preflight will not pull over "
                       "them.\nCommit or stash them, or pull by hand.\n"
                       " M app.py\n")
    assert slept == [preflight_sync.DIRTY_RECHECK_WAIT]
    assert sum(argv_has(("rev-list",), argv) for argv in subproc.calls) == 2
    assert sum(argv_has(("status",), argv) for argv in subproc.calls) == 2


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
