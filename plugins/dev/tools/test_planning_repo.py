"""Tests for planning_repo: what counts as uncommitted in the slice folder, the base branch the spec
repo is held to, and its push after each commit of the loop's and each session.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_repo.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
from testkit_driver import environment_id, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    HOLD_SECTION,
    R_GO,
    SEED_COMMIT,
    W_DONE,
    DirtyGitLoop,
    PlanLoop,
    RealGitLoop,
    ScriptedLoop,
    commits,
    criterion,
    load_state,
    make_slice,
    plans,
    run_to_exit,
    spawning_loop,
    write_phases,
)


def test_dirty_slice_folder_fails_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [],
                            porcelain=" M specs/099/notes.md\0")
        assert run_to_exit(loop) == 2


def test_loop_owned_files_pass_preflight():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        porcelain = ("?? specs/099/plan_log.txt\0"
                     "?? specs/099/plan_state.json\0"
                     "?? specs/099/plan_bailout.json\0"
                     "?? specs/099/plan_debrief.json\0")
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO], porcelain=porcelain)
        assert run_to_exit(loop) == 0


def test_the_rendered_report_passes_preflight_and_the_store_does_not():
    """close-out.md is the loop's own render, left modified by an exit that
    commits nothing — the rerun after a questions exit must not refuse on
    it. The store is an agent's commit: left uncommitted, it is caught."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain=" M specs/099/close-out.md\0")
        assert run_to_exit(loop) == 0
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [],
                            porcelain=" M specs/099/close-out.json\0")
        assert run_to_exit(loop) == 2


def test_dirty_paths_parse_spaces_and_renames():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        porcelain = ("R  specs/099/new name.md\0specs/099/old.md\0"
                     " M specs/099/plan_log.txt\0"
                     "?? specs/099/a file.md\0")
        loop = DirtyGitLoop(slice_dir, [], porcelain=porcelain)
        dirty = loop._slice_dirty_paths()
        assert dirty == ["specs/099/new name.md", "specs/099/a file.md"]


def test_an_uncommitted_change_is_named_by_its_whole_path():
    """Real git's porcelain opens on the status column, blank for a change
    in the work tree alone: the first entry's path keeps its first
    character, in the dirty paths and in the start's refusal."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        specs = Path(tmp) / "specs"
        slice_dir = make_slice(specs)
        asks = slice_dir / "asks"
        asks.mkdir()
        (asks / "1-scope.md").write_text("# Scope\n")
        sh(specs, "init", "-q", "-b", "main")
        sh(specs, "add", "-A")
        sh(specs, "commit", "-qm", "init")
        (asks / "1-scope.md").write_text("# Scope\n\nAnswer: yes\n")
        loop = RealGitLoop(slice_dir, [])
        assert loop._slice_dirty_paths() == [
            "099_test_slice/asks/1-scope.md"]
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            assert run_to_exit(loop) == 2
        assert "  099_test_slice/asks/1-scope.md\n" in err.getvalue()
        assert not loop.spawned


def test_the_loops_lock_is_not_uncommitted_work():
    """plan.lock stays in the slice folder, emptied, once a loop lets it go
    — untracked, and the loop's own, so the rerun does not refuse on it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain="?? specs/099/plan.lock\0")
        assert loop._slice_dirty_paths() == []
        assert run_to_exit(loop) == 0


# -- the shared spec tree ----------------------------------------------------
#
# The loop runs IN the spec repo, one working tree shared with every parallel
# session — other plan loops, run loops, the operator's own. Everything this
# loop writes (plan.md, verification.json, close-out.md)
# lands on whatever branch that tree is on.

def test_the_loop_records_the_branch_it_started_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
        loop.branch = "trunk"
        assert run_to_exit(loop) == 0
        assert load_state(slice_dir)["base"] == "trunk"


def test_a_phase_branch_is_never_recorded_as_the_base():
    """A run loop left it there when it bailed; planning onto it would
    commit this slice's plan into another slice's work."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [])
        loop.branch = "phase/191-P3"
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "phase/191-P3, a phase branch" in bail["details"]
        assert not loop.spawned
        assert load_state(slice_dir)["base"] is None


def test_a_tree_moved_off_the_base_bails_before_the_next_dispatch():
    def moves_the_tree(loop):
        write_phases(loop)
        loop.branch = "phase/191-P3"

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(
            slice_dir, [("plan-writer", {"outcome": "done",
                                         "summary": "written"},
                         moves_the_tree), R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "blocked"
        assert "is on phase/191-P3, not main" in bail["details"]
        assert [s[0] for s in loop.spawned] == ["plan-writer"]


# -- the spec repo's push (AIWF-159) -------------------------------------------
#
# The loop pushes the spec repo after each commit of its own and after each
# session it dispatched returns (spec_repo_push.push_spec, whose own tests are the
# run loop's); a push it could not make, or was not permitted to, is
# plan_state.json's `spec_unpushed`.

def spec_repo_with_origin(tmp):
    """The spec repo holding the slice folder, committed, its main tracking a
    bare origin's; (slice_dir, specs, origin)."""
    tmp = Path(tmp)
    specs = tmp / "specs"
    slice_dir = make_slice(specs)
    origin = tmp / "origin.git"
    sh(tmp, "init", "-q", "--bare", "-b", "main", str(origin))
    sh(specs, "init", "-q", "-b", "main")
    sh(specs, "add", "-A")
    sh(specs, "commit", "-qm", "init")
    sh(specs, "remote", "add", "origin", str(origin))
    sh(specs, "push", "-q", "-u", "origin", "main")
    return slice_dir, specs, origin


def code_repo(tmp, push=True):
    """The code repo's `.aiworkflowrc`, push on or off; the repo."""
    repo = Path(tmp) / "repo"
    repo.mkdir(exist_ok=True)
    (repo / ".aiworkflowrc").write_text(
        'design_philosophy = "philosophy.md"\n'
        + ("" if push else "\n[push]\nenabled = false\n"))
    return repo


def spec_note(specs, name):
    (specs / name).write_text(f"{name}\n")
    sh(specs, "add", "--", name)
    sh(specs, "commit", "-qm", f"add {name}")
    return sh(specs, "rev-parse", "HEAD")


def test_the_plan_loop_pushes_the_spec_repo_and_records_what_it_could_not():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        slice_dir, specs, origin = spec_repo_with_origin(tmp)
        repo = code_repo(tmp)
        loop = PlanLoop(slice_dir, spec_push=True)
        loop.repo_root = repo
        tip = spec_note(specs, "a.md")
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == tip
        assert "spec_unpushed" not in loop.state
        # without the grant: recorded, nothing pushed
        loop.spec_push = False
        pushed, tip = tip, spec_note(specs, "b.md")
        loop._push_spec()
        ungranted = ("push not granted: the loop was launched without "
                     "--spec-push")
        first = load_state(slice_dir)["spec_unpushed"]
        assert first == {"tip": tip, "ahead": 1, "environment": "env-a",
                         "since": first["since"], "error": ungranted}
        assert sh(origin, "rev-parse", "main") == pushed
        # push.enabled read afresh: switched off, it is the reason
        code_repo(tmp, push=False)
        loop.spec_push = True
        loop._push_spec()
        disabled = (f"push is disabled: push.enabled = false in "
                    f"{repo}/.aiworkflowrc")
        record = load_state(slice_dir)["spec_unpushed"]
        assert record["error"] == disabled
        assert record["since"] == first["since"]
        assert sh(origin, "rev-parse", "main") == pushed
        # both allow it: pushed, and the record cleared
        code_repo(tmp)
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == tip
        state = load_state(slice_dir)
        assert "spec_unpushed" not in state and "spec_push" not in state
        lines = [line.split("] ", 1)[1] for line in
                 (slice_dir / "plan_log.txt").read_text().splitlines()
                 if "[spec-push]" in line]
        assert lines == [
            f"[spec-push] not pushed: {ungranted} — tip {tip[:12]}, 1 ahead, "
            "environment env-a",
            f"[spec-push] not pushed: {disabled} — tip {tip[:12]}, 1 ahead, "
            "environment env-a",
            f"[spec-push] pushed {tip[:12]} — spec_unpushed cleared"]


def test_the_plan_loop_pushes_its_recorded_base_never_the_branch_checked_out():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, origin = spec_repo_with_origin(tmp)
        loop = PlanLoop(slice_dir, spec_push=True)
        loop.repo_root = code_repo(tmp)
        loop.state = {"base": "main"}
        base_tip = spec_note(specs, "a.md")
        sh(specs, "checkout", "-q", "-b", "hand")
        sh(specs, "branch", "-q", "--set-upstream-to=origin/main", "hand")
        hand_tip = spec_note(specs, "hand.md")
        loop._push_spec()
        assert sh(origin, "rev-parse", "main") == base_tip
        assert subprocess.run(
            ["git", "cat-file", "-e", f"{hand_tip}^{{commit}}"], cwd=origin,
            capture_output=True).returncode != 0
        assert "spec_unpushed" not in loop.state


def test_the_plan_loop_pushes_after_every_session_and_one_that_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        events = []
        loop, session = spawning_loop(slice_dir, {
            "plan-writer": {"outcome": "done", "summary": "ok"},
            "plan-reviewer": {"outcome": "go", "summary": "ok"}}, events)
        with patched(kc_session, run_kc_session=session):
            assert run_to_exit(loop) == 0
        # the report's commit, then each session followed by the push
        assert events == [("push", False),
                          ("session", "plan-writer"), ("push", False),
                          ("session", "plan-reviewer"), ("push", False)]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        events = []
        loop, session = spawning_loop(slice_dir, {"plan-writer": None},
                                      events)
        with patched(kc_session, run_kc_session=session), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(loop) == 3
        # no verdict, nor after its nudge: the nudge pushes, and so does the
        # bailing round, before its stop is written
        assert events == [("push", False),
                          ("session", "plan-writer"),
                          ("session", "resume"), ("push", False),
                          ("push", False)]
        assert (slice_dir / "plan_bailout.json").exists()


def test_the_plan_loop_pushes_after_its_own_commits():
    items = [criterion("V02", "The dev cluster runs the new chart.",
                       owed_after="../HelmCharts")]
    writer = ("plan-writer", {"outcome": "done", "summary": "written"},
              plans(HOLD_SECTION, items))
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [writer, R_GO])
        after = []
        loop._push_spec = lambda: after.append((commits(loop) or [None])[-1])
        assert run_to_exit(loop) == 0
        assert after == [("commit", "-m", "slice 099: close-out report"),
                         SEED_COMMIT]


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
