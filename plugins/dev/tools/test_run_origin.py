"""Tests for run_origin — the fetch before anyone reads origin's refs, and a phase's base
brought up to origin's as it starts.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_origin.py` or via pytest.
"""

import contextlib
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import kc_environment  # noqa: E402
from testkit_delivery import by_hand, door, entries  # noqa: E402
from testkit_driver import PROJECT, patched, run_loop  # noqa: E402
from testkit_git import local_commit, plain_git, pushed, sh, with_origin  # noqa: E402
from testkit_loop import TAIL, FetchingLoop, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import (  # noqa: E402
    cuts_and_commits,
    edit_line,
    real_code_slice,
    real_shared_slice,
    shared_run,
)
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    MIGRATIONS_RC,
    flat,
    load_state,
    make_slice,
    sibling_phase_slice,
)

# -- the fetch: nobody reads a remote-tracking ref as old as the clone --------
#
# The driver branches off the LOCAL base and ff-merges back, which moves no
# remote-tracking ref; a sibling clone keeps the `origin/<base>` it was
# cloned with until something refreshes it. One executor read a ref a day
# stale and raised a Blocker over a sibling commit that was on origin/main
# all along.

def fetch_precedes_checkout(loop, root):
    """The fetch landed before anything was branched or dispatched in `root`
    — a later one (the push check's) would not prove the phase fetched."""
    calls = [c for r, c in loop.fake_git.calls if str(r) == str(root)]
    return calls.index(("fetch", "origin")) \
        < next(i for i, c in enumerate(calls) if c[0] == "checkout")


def test_phase_start_fetches_the_target_repo_before_branching():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert fetch_precedes_checkout(r, sib)


def test_a_component_phase_fetches_the_invoking_repo():
    """`Target: <component>` roots in the invoking repo — same rule, and the
    only repo a single-repo slice ever reads."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert fetch_precedes_checkout(r, repo)


def test_test_phase_fetches_every_touched_repo_before_dispatch():
    """The test session works across all of them — it pushes them and
    verifies what the push deployed — not just the repo it spawns in."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        at_dispatch = []
        script = [V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "clean", "summary": "ok"},
                   lambda loop: at_dispatch.extend(
                       str(root) for root, c in loop.fake_git.calls
                       if c[:2] == ("fetch", "origin")))]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        # the sibling was the phase's target; the invoking repo was fetched by
        # nothing but this loop, so its presence is the proof
        assert str(repo) in at_dispatch and str(sib) in at_dispatch


# -- the base sync: a phase is cut from what origin holds ---------------------
#
# Ansible slice 049's P10 was cut from a `main` ten commits behind origin,
# where another slice had edited the same anchors, and its push needed a
# hand merge. A fresh phase's base with no commits of its own is
# fast-forwarded before the cut; where origin still holds commits the base
# lacks, every code-writer dispatch of the phase says so. Real git, with a
# real origin.

AHEAD_WORDS = "commit(s) ahead of the local"


def test_a_base_behind_origin_is_fast_forwarded_before_the_phase_is_cut():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp)
        pushed(other, "docs/runbook.md", "restart: the script\n")
        tip = pushed(other, "src/other.py", "other\n")
        seen = {}
        r = FetchingLoop(slice_dir, [(*V["exec_done"], cuts_and_commits(seen)),
                                     V["review_signoff"], V["test_clean"]], repo_root=repo)
        assert run_to_exit(r) == 0
        assert seen["cut_from"] == tip
        assert sh(repo, "rev-parse", "main~1") == tip
        assert "[P1] main fast-forwarded 2 commit(s) to origin/main in repo" \
            in (slice_dir / "log.txt").read_text()
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert writers and not any(AHEAD_WORDS in p for p in writers)


def test_a_base_ahead_of_origin_is_left_and_no_dispatch_says_a_word():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = real_code_slice(tmp)
        local = local_commit(repo, "src/local.py")
        origin = sh(repo, "rev-parse", "origin/main")
        seen = {}
        r = FetchingLoop(slice_dir, [(*V["exec_done"], cuts_and_commits(seen)),
                                     V["review_signoff"], V["test_clean"]], repo_root=repo)
        assert run_to_exit(r) == 0
        assert seen["cut_from"] == local
        assert sh(repo, "rev-parse", "origin/main") == origin
        log = (slice_dir / "log.txt").read_text()
        for words in ("fast-forwarded", "diverged", "behind origin"):
            assert words not in log
        assert not any(AHEAD_WORDS in p for _, p in r.prompts)


def test_diverged_bases_are_never_moved_and_every_writer_dispatch_says_so():
    """One local commit, two on origin — one of them touching the path the
    phase names. The base stays; the first round and the gate's fix round
    are told, with only the named path; the test-fixer and the reviewer are
    not."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp)
        local = local_commit(repo, "src/local.py")
        pushed(other, "docs/runbook.md", "restart: the script\n")
        pushed(other, "src/other.py", "other\n")
        seen = {}
        script = [(*V["exec_done"], cuts_and_commits(seen)), FIXER_ISSUES,
                  V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = FetchingLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert seen["cut_from"] == local
        assert sh(repo, "rev-list", "--count", "main..origin/main") == "2"
        assert ("[P1] main and origin/main have diverged in repo (1 commit(s) "
                "local, 2 on origin) — not moved") \
            in (slice_dir / "log.txt").read_text()
        line = ("origin/main is 2 commit(s) ahead of the local main this "
                "phase's branch was cut from, which has 1 commit(s) of its "
                "own origin lacks; they touch `docs/runbook.md`, which this "
                "phase names. The driver has neither merged nor rebased.")
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert len(writers) == 2
        for prompt in writers:
            assert line in flat(prompt)
            assert "src/other.py" not in prompt
        others = [role for role, p in r.prompts if role != "code-writer"]
        assert others == ["test-fixer", "code-reviewer", "test-agent"]
        assert not any(AHEAD_WORDS in p for role, p in r.prompts
                       if role != "code-writer")


# -- origin taken at each phase start (AIWF-140) ------------------------------
#
# PilotApp slices 031 and 036 diverged from origin mid-slice, and their test
# phases rebased for 29 and 18 minutes. Where the run pushes, a fresh
# phase's diverged base is rebased onto origin (merged with it in a shared
# repo) before the branch is cut; what git does not finish is aborted and the
# base left, Acceptance's rebase the backstop.

TAKEN_WORDS = "At this phase's start origin/main held"


def test_a_diverged_base_is_rebased_onto_origin_before_the_phase_is_cut():
    """One local commit, two on origin, a project that pushes: the phase is
    cut from the local commit replayed over origin's tip, and both writer
    rounds are told; the reviewer is not. The driver's
    push at the end is a fast-forward."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp, push=True)
        local_commit(repo, "src/local.py")
        pushed(other, "docs/runbook.md", "restart: the script\n")
        tip = pushed(other, "src/other.py", "other\n")
        seen = {}
        script = [(*V["exec_done"], cuts_and_commits(seen)), FIXER_ISSUES,
                  V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = FetchingLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert sh(repo, "rev-parse", f"{seen['cut_from']}~1") == tip
        assert sh(repo, "log", "-1", "--format=%s", seen["cut_from"]) \
            == "local: src/local.py"
        assert sh(repo, "rev-parse", "origin/main") \
            == sh(repo, "rev-parse", "main")
        assert ("[P1] main and origin/main had diverged in repo (1 commit(s) "
                "local, 2 on origin) — main rebased onto origin/main, ") \
            in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["phases"]["1"]["origin_taken"] == {
            "how": "rebased", "base": "main", "own": 1, "behind": 2}
        line = ("At this phase's start origin/main held 2 commit(s) the "
                "local main lacked, and main held 1 of its own that origin "
                "lacked: the driver rebased main onto origin/main, and cut "
                "this phase's branch from the result. A red in code this "
                "phase did not touch may come from that.")
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert len(writers) == 2
        for prompt in writers:
            assert line in flat(prompt)
            assert AHEAD_WORDS not in prompt
        assert not any(TAKEN_WORDS in p for role, p in r.prompts
                       if role != "code-writer")


def test_a_diverged_base_that_does_not_rebase_cleanly_is_left_as_it_stood():
    """Both sides rewrote the runbook's one line: the rebase is aborted, the
    base and its tree are as they were, and nothing is recorded taken."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp, push=True)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        local = sh(repo, "rev-parse", "HEAD")
        pushed(other, "docs/runbook.md", "restart: the script\n")
        sh(repo, "fetch", "-q")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        assert r._sync_base("1", repo, "main") is None
        assert sh(repo, "rev-parse", "main") == local
        assert sh(repo, "status", "--porcelain") == ""
        assert not r._merge_under_way(repo)
        assert ("[P1] main and origin/main have diverged in repo (1 commit(s) "
                "local, 1 on origin) — not moved: git's rebase did not "
                "finish, and the tree stands as it did (CONFLICT (content): "
                "Merge conflict in docs/runbook.md)") \
            in (slice_dir / "log.txt").read_text()


def test_a_diverged_base_is_left_where_the_run_does_not_push_it_or_cannot_move_it():
    """A plan hold, a dirty tree, a rebase someone left under way: each a
    log line saying why, and the base untouched."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp, push=True)
        local = local_commit(repo, "src/local.py")
        pushed(other, "src/other.py", "other\n")
        sh(repo, "fetch", "-q")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = {PROJECT: repo}
        plan = slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text + f"\n## Push holds\n\n- {PROJECT} — prd rolls "
                               "on this push\n")
        assert r._sync_base("1", repo, "main") is None
        plan.write_text(text)
        (repo / "docs" / "runbook.md").write_text("restart: half done\n")
        assert r._sync_base("1", repo, "main") is None
        sh(repo, "checkout", "-q", "--", "docs/runbook.md")
        (Path(sh(repo, "rev-parse", "--absolute-git-dir"))
         / "rebase-merge").mkdir()
        assert r._sync_base("1", repo, "main") is None
        assert sh(repo, "rev-parse", "main") == local
        log = (slice_dir / "log.txt").read_text()
        prefix = ("[P1] main and origin/main have diverged in repo (1 "
                  "commit(s) local, 1 on origin) — not moved: ")
        for why in ("the plan holds its push (prd rolls on this push)",
                    f"the tree in {repo} is dirty",
                    f"a rebase or merge is under way in {repo}"):
            assert prefix + why in log, why


def test_the_spec_repo_s_diverged_base_is_left_for_the_run_to_push():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r._take_origin("1", r.spec_root, "main", "tip", "1",
                              "2") is None
        assert ("not moved: the run never rebases or merges the spec repo — "
                "it pushes it after each commit, and a push it could not "
                "make is state.json's spec_unpushed") in \
            (slice_dir / "log.txt").read_text()


def test_a_shared_repos_diverged_base_is_merged_with_origin_never_rebased():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp, push=True)
        local = local_commit(repo, "src/local.py")
        tip = pushed(other, "src/other.py", "other\n")
        sh(repo, "fetch", "-q")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        with patched(kc_environment, shared_repo_dirs=lambda: {repo.resolve()}):
            taken = r._sync_base("1", repo, "main")
        assert taken == {"how": "merged", "base": "main", "own": 1,
                         "behind": 1}
        assert sh(repo, "rev-parse", "main^1", "main^2").splitlines() \
            == [local, tip]
        assert sh(repo, "log", "-1", "--format=%s", "main") \
            == "slice 074: merge origin/main at P1's start"
        assert ("[P1] main and origin/main had diverged in repo (1 commit(s) "
                "local, 1 on origin) — origin/main merged into main, ") \
            in (slice_dir / "log.txt").read_text()
        assert run_loop.RunLoop._origin_taken_line({"origin_taken": taken}) \
            .split() == ("At this phase's start origin/main held 1 commit(s) "
                         "the local main lacked, and main held 1 of its own "
                         "that origin lacked: the driver merged origin/main "
                         "into main, and cut this phase's branch from the "
                         "result. A red in code this phase did not touch may "
                         "come from that.").split()


def test_origin_taken_over_the_slices_own_migrations_owes_the_migration_check():
    """Slice 036's case: P1 added 0023, origin's 0023 came in after. The
    next phase start that takes origin finds the slice's migration in P1's
    landed range and records it owed — its gate runs the check whatever the
    phase itself adds."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp, push=True)
        with open(repo / ".aiworkflowrc", "a") as rc_file:
            rc_file.write(MIGRATIONS_RC)
        sh(repo, "commit", "-qam", "migrations named")
        sh(repo, "push", "-q", "origin", "main")
        sh(other, "pull", "-q")
        fork = sh(repo, "rev-parse", "HEAD")
        p1 = local_commit(repo, "db/versions/0023_mine.py")
        pushed(other, "db/versions/0023_theirs.py", "revision = '0023'\n")
        sh(repo, "fetch", "-q")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {"1": {"status": "merged", "landed": {
            "root": str(repo), "base": fork, "head": p1}}}}
        taken = r._sync_base("2", repo, "main")
        assert taken == {"how": "rebased", "base": "main", "own": 1,
                         "behind": 1,
                         "migrations": ["db/versions/0023_mine.py"]}
        assert ("[P2] origin taken over the slice's own migrations in repo "
                "(db/versions/0023_mine.py) — this phase's gate owes the "
                "migration check") in (slice_dir / "log.txt").read_text()
        assert ("Origin's commits came in alongside the slice's own "
                "migrations (`db/versions/0023_mine.py`), so this phase's "
                "gate closes with the project's migration check even if this "
                "phase adds none, and a red there is this phase's to make "
                "green.") \
            in flat(run_loop.RunLoop._origin_taken_line(
                {"origin_taken": taken}))


def test_a_fetch_that_fails_at_a_phase_start_is_logged_and_the_phase_goes_on():
    """The network back by Acceptance, whose own fetch still stops the
    run when it fails."""
    def network_back(loop):
        loop.fake_git.fails.discard(("fetch", "origin"))

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], network_back),
                                     V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.fake_git.fails.add(("fetch", "origin"))
        assert run_to_exit(r) == 0 and not r.script
        assert ("[P1] origin not fetched in repo, the phase goes on from the "
                "refs it has — git fetch origin failed") \
            in (slice_dir / "log.txt").read_text()


def shared_slice_behind_origin(tmp):
    """`real_shared_slice` with a phase that names api.md and the close-out
    report the plan loop leaves committed (so the run commits nothing on the
    base before the phase), pushed to an origin that then took one more
    commit of api.md's line 10 from elsewhere; that commit is the fourth
    value."""
    slice_dir, repo, specs = real_shared_slice(
        tmp, body="Settle the contract in `api.md`.\n")
    close_out_store.init_report(slice_dir)
    sh(specs, "add", "-A")
    sh(specs, "commit", "-qm", "slice 074: close-out report")
    other = with_origin(tmp, specs)
    edit_line(other / "api.md", 10, "line 10, origin's")
    sh(other, "commit", "-qam", "elsewhere: api.md")
    sh(other, "push", "-q", "origin", "main")
    return slice_dir, repo, specs, sh(other, "rev-parse", "HEAD")


def test_a_shared_checkout_behind_origin_is_fast_forwarded_before_the_cut():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs, tip = shared_slice_behind_origin(tmp)
        seen = {}

        def looks(loop):
            work = Path(loop.state["phases"]["1"]["worktree"])
            seen["cut_from"] = sh(work, "rev-parse", "HEAD~1")

        r, code = shared_run(slice_dir, repo, specs, looks, loop=FetchingLoop)
        assert code == 0
        assert seen["cut_from"] == tip
        assert "[P1] main fast-forwarded 1 commit(s) to origin/main in specs" \
            in (slice_dir / "log.txt").read_text()
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text and "line 10, origin's" in text
        assert not any(AHEAD_WORDS in p for _, p in r.prompts)


def test_a_dirty_file_in_the_way_leaves_a_shared_base_behind_and_the_run_goes_on():
    """The shared checkout's `merge --ff-only` refuses over another writer's
    uncommitted edit in a file origin's commit touches: a log line, never a
    bail — the worktree is cut from the base as it stands, and the writer is
    told."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs, _ = shared_slice_behind_origin(tmp)
        edit_line(specs / "api.md", 5, "line 5, left uncommitted")
        before = sh(specs, "rev-parse", "main")
        seen = {}

        def looks(loop):
            work = Path(loop.state["phases"]["1"]["worktree"])
            seen["cut_from"] = sh(work, "rev-parse", "HEAD~1")

        r, code = shared_run(slice_dir, repo, specs, looks, loop=FetchingLoop)
        assert code == 0
        assert seen["cut_from"] == before
        assert ("[P1] main left 1 commit(s) behind origin/main in specs: "
                "error: Your local changes to the following files would be "
                "overwritten by merge:") in (slice_dir / "log.txt").read_text()
        text = (specs / "api.md").read_text()
        assert "line 1, the phase's" in text
        assert "line 5, left uncommitted" in text
        assert "line 10, origin's" not in text
        writer = next(p for role, p in r.prompts if role == "code-writer")
        assert ("origin/main is 1 commit(s) ahead of the local main this "
                "phase's branch was cut from; they touch `api.md`, which this "
                "phase names. The driver has neither merged nor rebased.") \
            in flat(writer)


def test_a_base_checked_out_nowhere_moves_by_ref_and_one_checked_out_elsewhere_stays():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = real_code_slice(tmp)
        tip = pushed(other, "src/other.py", "other\n")
        sh(repo, "fetch", "-q")
        was = sh(repo, "rev-parse", "main")
        sh(repo, "checkout", "-q", "--detach")
        elsewhere = (Path(tmp) / "elsewhere-worktree").resolve()
        sh(repo, "worktree", "add", "-q", str(elsewhere), "main")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r._sync_base("1", repo, "main")
        assert sh(repo, "rev-parse", "main") == was
        assert ("[P1] main left 1 commit(s) behind origin/main in repo: "
                f"checked out in {elsewhere}") \
            in (slice_dir / "log.txt").read_text()
        sh(repo, "worktree", "remove", str(elsewhere))
        r._sync_base("1", repo, "main")
        assert sh(repo, "rev-parse", "main") == tip
        assert "[P1] main fast-forwarded 1 commit(s) to origin/main in repo" \
            in (slice_dir / "log.txt").read_text()


def test_no_origin_moves_nothing_and_tells_no_writer():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = real_code_slice(tmp)
        sh(repo, "remote", "remove", "origin")
        was = sh(repo, "rev-parse", "main")
        seen = {}
        r = FetchingLoop(slice_dir, [(*V["exec_done"], cuts_and_commits(seen)),
                                     V["review_signoff"], V["test_clean"]], repo_root=repo)
        assert run_to_exit(r) == 0
        assert seen["cut_from"] == was
        log = (slice_dir / "log.txt").read_text()
        for words in ("fast-forwarded", "diverged", "behind origin"):
            assert words not in log
        assert not any(AHEAD_WORDS in p for _, p in r.prompts)


# -- a take that a stop cut short ---------------------------------------------

def test_a_take_of_origin_that_a_kill_cut_short_is_taken_back():
    """The rebase stood under way in the repo, and the next phase there could
    not be begun. An edit made on top of it went with the abort."""
    with door(ahead=("Deploy",)) as d:
        pushed(d.deploy_far, "src/slice.py", "theirs\n")
        real = d.r._git_attempt

        def killed(*args, root):
            done = real(*args, root=root)
            if args[0] == "rebase":
                raise KeyboardInterrupt
            return done
        d.r._git_attempt = killed
        with contextlib.suppress(KeyboardInterrupt):
            d.deliver()
        assert d.r._merge_under_way(d.deploy)
        (d.deploy / ".kubecoder" / "project.yaml").write_text("by hand\n")
        seen = []
        clean = (*V["test_clean"], lambda loop: (
            seen.append(loop._merge_under_way(d.deploy)),
            sh(d.deploy, "rebase", "-q", "-X", "theirs", "origin/main"),
            by_hand(d.deploy)))
        assert d.runs([clean]) == 0 and seen == [False]
        assert "taking" not in load_state(d.slice_dir)
        patch = d.slice_dir / "set-aside" / "stop-Deploy.patch"
        assert "+by hand" in patch.read_text()
        assert patch.name in str(entries(d, "was put aside"))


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
