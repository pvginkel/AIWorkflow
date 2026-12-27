"""Tests for preflight_repos. A repo on a run loop's phase branch, of a live run, a bailed run or
with no slice folder, is refused before either the sync or the clean-tree check acts on it. The
retired spec-tree guard is removed from the spec repo's git dir, over real git.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_repos.py` or via pytest.
"""

import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight  # noqa: E402
import preflight_answer  # noqa: E402
import preflight_git  # noqa: E402
import preflight_repos  # noqa: E402
import preflight_slice  # noqa: E402
import preflight_sync  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    APP,
    HOLDER,
    a_config,
    a_spec_repo,
    fake_subprocess,
    held_run_lock,
    refused,
    scripted_subprocess,
    synced,
)

# -- a run loop's phase branch -----------------------------------------------

def on_branch(branch, spec):
    """Every repo answers `branch` to symbolic-ref; nothing else is scripted
    — an upstream included, so a check that reached the sync would fetch."""
    return scripted_subprocess([
        ("symbolic-ref", (0, f"{branch}\n", "")),
    ])


def no_upstream_advice(message):
    return "--set-upstream-to" not in message and "`-u`" not in message


def test_a_live_runs_phase_branch_names_the_run_and_says_wait():
    """KubeCoder slice 232: the shared spec tree sat on slice 231's phase
    branch while 231 ran, and preflight advised tracking or pushing it —
    advice that changes a live run's branch. Now it names the run (its folder
    and run.lock's holder) and says to wait, and it does so before the
    upstream check: this branch answers one, yet nothing is fetched."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "231_contract_slimming")
        lock = spec / "slices" / "231_contract_slimming" / "run.lock"
        subproc = on_branch("phase/231-P1", spec)
        with held_run_lock(lock, HOLDER), synced(subproc, roots=(spec,)):
            code, message = refused(preflight_sync.check_synced, spec,
                                    a_config(spec_repo=spec))
            still_held = preflight_repos.run_lock_holder(lock)
            note_after = lock.read_text()
    assert code == 1
    assert "`Specs`" in message and "phase/231-P1" in message
    assert "231_contract_slimming" in message
    assert "host: env-b" in message and "pid: 4242" in message
    assert "spec tree's lease" not in message
    assert "live" in message and "Wait" in message
    assert no_upstream_advice(message)
    assert not subproc.called("fetch")
    assert note_after == HOLDER, "the probe must not truncate the holder's note"
    assert still_held == HOLDER.strip(), "the probe must not take the lock away"


def test_a_phase_branch_whose_run_is_gone_says_to_check_the_base_back_out():
    """run.lock with a note but no flock is a run that bailed (the flock goes
    with the process). A code repo's doc-phase branch here: the slice folder
    is still found in the spec repo, and the stale note is left as it was."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "231_contract_slimming")
        lock = spec / "slices" / "231_contract_slimming" / "run.lock"
        lock.write_text(HOLDER)
        subproc = on_branch("phase/231-docs", spec)
        with synced(subproc):
            code, message = refused(preflight_sync.check_synced, APP,
                                    a_config(spec_repo=spec))
        note_after = lock.read_text()
    assert code == 1
    assert "`App`" in message and "phase/231-docs" in message
    assert "not running" in message and "log.txt" in message
    assert "base branch back out" in message
    assert "pid: 4242" not in message, "a dead run's note names no one"
    assert no_upstream_advice(message)
    assert note_after == HOLDER


def test_a_phase_branch_with_no_slice_folder_gets_the_generic_refusal():
    """No folder to find a run.lock in — so preflight cannot say whether the
    run is live, only what kind of branch it is and both ways out."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "backlog/230_other", "completed/229_older")
        subproc = on_branch("phase/231-P2", spec)
        with synced(subproc, roots=(spec,)):
            code, message = refused(preflight_sync.check_synced, spec,
                                    a_config(spec_repo=spec))
    assert code == 1
    assert "phase/231-P2" in message and "slice 231" in message
    assert "not a branch to push or track" in message
    assert no_upstream_advice(message)


def test_the_slice_folder_is_found_in_backlog_and_completed_too():
    """`slices/` holds a running slice, but a phase branch can outlive the
    move — the folder is looked up in all three."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "240_running", "backlog/241_queued",
                           "completed/242_done")
        found = [preflight_slice.find_slice_dir(spec, n)
                 for n in ("240", "241", "242", "24")]
    assert [d.name if d else None for d in found] == [
        "240_running", "241_queued", "242_done", None]


def test_a_dirty_target_on_a_live_phase_branch_hears_wait_not_stash():
    """The clean-tree check runs before the sync, and its "commit or stash"
    is exactly wrong for a live run's writer mid-phase in the target repo."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "231_contract_slimming")
        lock = spec / "slices" / "231_contract_slimming" / "run.lock"
        subproc = scripted_subprocess([
            ("symbolic-ref", (0, "phase/231-P3\n", "")),
            (("status", "--porcelain"), (0, " M app.py\n", "")),
        ])
        with held_run_lock(lock, HOLDER), patched(preflight_git, subprocess=subproc):
            code, message = refused(preflight_repos.check_clean_tree, APP,
                                    a_config(spec_repo=spec))
    assert code == 1
    assert "live" in message and "stash" not in message


def test_a_dirty_tree_fails_as_clean_tree_with_its_status_as_the_output():
    subproc = fake_subprocess(0, " M app.py\n")
    with patched(preflight_git, subprocess=subproc), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            preflight_repos.check_clean_tree(Path("/work/App"))
            raise AssertionError("expected a Failure")
        except preflight_answer.Failure as failure:
            assert failure.code == 1 and failure.check == "clean_tree"
            assert "/work/App has uncommitted changes" in failure.fact
            assert failure.fix.startswith("Commit or stash them")
            assert failure.output == " M app.py"


# -- the retired spec-tree guard ---------------------------------------------

@contextlib.contextmanager
def plain_git():
    """Real git, isolated from the machine's config (a global
    `core.hooksPath` would move the hook out from under the tests) and with
    an identity to commit as. Set in os.environ, because the check runs git
    as a subprocess that inherits it."""
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "Test",
           "GIT_COMMITTER_EMAIL": "t@example.invalid"}
    saved = {k: os.environ.get(k) for k in (*env, "GIT_CEILING_DIRECTORIES")}
    os.environ.update(env)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def a_git_spec_repo(tmp):
    """A real spec repo with one commit on main."""
    spec = Path(tmp) / "Specs"
    spec.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(spec)], check=True)
    (spec / "README").write_text("specs\n")
    subprocess.run(["git", "-C", str(spec), "add", "README"], check=True)
    subprocess.run(["git", "-C", str(spec), "commit", "-qm", "one"],
                   check=True)
    return spec


# What 0.9.86–0.9.92 installed, as far as the removal reads it: the marker
# line, a version after it.
OLD_GUARD = ("#!/bin/sh\n# aiworkflow spec-tree guard v1\n"
             "# refuses a commit on a phase branch it was not named for\n"
             "exit 1\n")


def remove_guard(spec):
    """The removal over a real spec repo; returns what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        preflight_repos.remove_spec_tree_guard(a_config(spec_repo=spec))
    return out.getvalue()


def test_the_retired_guard_is_removed_and_said_once():
    """A phase on the spec repo works in a worktree, whose commits run the
    shared git dir's hooks — the guard would refuse every one. The removal
    says so in one line; a second preflight finds nothing to do and is
    silent again."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = a_git_spec_repo(tmp)
        hook = spec / ".git" / "hooks" / "pre-commit"
        hook.write_text(OLD_GUARD)
        said = remove_guard(spec)
        assert not hook.exists()
        assert said.count("\n") == 1
        assert said.startswith(f"removed the retired spec-tree guard {hook}")
        assert remove_guard(spec) == ""


def test_a_hook_that_is_not_the_guard_is_left_alone():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = a_git_spec_repo(tmp)
        hook = spec / ".git" / "hooks" / "pre-commit"
        theirs = "#!/bin/sh\nexec lint-staged\n"
        hook.write_text(theirs)
        assert remove_guard(spec) == ""
        assert hook.read_text() == theirs


def test_no_hook_and_no_git_repo_are_nothing_to_do():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = a_git_spec_repo(tmp)
        (spec / ".git" / "hooks" / "pre-commit").unlink(missing_ok=True)
        assert remove_guard(spec) == ""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = Path(tmp) / "Specs"
        spec.mkdir()
        os.environ["GIT_CEILING_DIRECTORIES"] = tmp
        assert remove_guard(spec) == ""
    assert remove_guard(None) == ""


def test_the_guard_is_removed_where_core_hookspath_points():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec = a_git_spec_repo(tmp)
        hooks = Path(tmp) / "shared-hooks"
        hooks.mkdir()
        (hooks / "pre-commit").write_text(OLD_GUARD)
        subprocess.run(["git", "-C", str(spec), "config", "core.hooksPath",
                        str(hooks)], check=True)
        remove_guard(spec)
        assert not (hooks / "pre-commit").exists()
        # relative: to the repo, where git runs its hooks
        (spec / "githooks").mkdir()
        (spec / "githooks" / "pre-commit").write_text(OLD_GUARD)
        subprocess.run(["git", "-C", str(spec), "config", "core.hooksPath",
                        "githooks"], check=True)
        remove_guard(spec)
        assert not (spec / "githooks" / "pre-commit").exists()


def test_every_profile_removes_the_guard():
    """Triage too: it commits into the spec repo like every other command."""
    for profile in ("triage", "plan", "run"):
        assert "spec_tree_guard" in preflight.PROFILES[profile], profile


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
