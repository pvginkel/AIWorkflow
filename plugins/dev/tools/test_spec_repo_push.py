"""Tests for spec_repo_push — the push itself, what is recorded of one that did not land,
and whether a loop may push.

The push is git's, so `push_spec` runs over real repos — a bare origin in the test's tmp dir and a
clone of it (testkit_spec_push.py) — and `spied_git` sees every argv it runs. Stdlib only; runs
standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_spec_repo_push.py` or via pytest.
"""

import contextlib
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_errors  # noqa: E402
import spec_repo_push  # noqa: E402
from testkit_driver import Bailout, environment_id, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_slice import make_slice, rc  # noqa: E402
from testkit_spec_push import (  # noqa: E402
    SPEC_KEYS,
    diverge,
    in_origin,
    on_a_hand_branch,
    origin_main,
    spec_note,
    spec_with_origin,
)


@contextlib.contextmanager
def spied_git(push=None):
    """Every subprocess argv run in the block, with its env and timeout;
    a `git push` answered by `push(argv, **kw)` when one is given."""
    calls = []
    real = subprocess.run

    def spy(argv, *args, **kw):
        calls.append((list(argv), kw.get("env"), kw.get("timeout")))
        if push is not None and list(argv[:2]) == ["git", "push"]:
            return push(argv, **kw)
        return real(argv, *args, **kw)

    with patched(spec_repo_push.subprocess, run=spy):
        yield calls


def pushes_in(calls):
    return [argv for argv, _, _ in calls if argv[:2] == ["git", "push"]]


def forced(argv):
    return any(a in ("-f", "--force") or a.startswith(("--force", "+"))
               or ":+" in a for a in argv[2:])


def test_push_spec_pushes_the_branch_plainly_and_answers_none():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec, origin = spec_with_origin(tmp)
        tip = spec_note(spec)
        with spied_git() as calls:
            assert spec_repo_push.push_spec(spec, refused=None,
                                            previous=None) is None
        assert origin_main(origin) == tip
        assert pushes_in(calls) == [
            ["git", "push", "origin", "refs/heads/main:refs/heads/main"]]
        env, timeout = next((e, t) for argv, e, t in calls
                            if argv[:2] == ["git", "push"])
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        assert timeout == spec_repo_push.SPEC_PUSH_TIMEOUT == 120


def test_a_refused_push_is_recorded_keeps_its_since_and_clears_once_one_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        spec, origin = spec_with_origin(tmp)
        diverge(tmp, origin)
        theirs = origin_main(origin)
        tip = spec_note(spec)
        with spied_git() as calls:
            first = spec_repo_push.push_spec(spec, refused=None, previous=None)
        assert set(first) == SPEC_KEYS
        assert (first["tip"], first["ahead"], first["environment"]) == (
            tip, 1, "env-a")
        assert first["error"] == ("git push refused: ! [rejected] main -> "
                                  "main (fetch first)"), first["error"]
        assert origin_main(origin) == theirs
        assert len(pushes_in(calls)) == 1
        assert not any(forced(argv) for argv in pushes_in(calls))
        # refused again: the first failure's `since` stands
        tip = spec_note(spec, "second.md")
        earlier = {**first, "since": "2026-11-01T03:00:00+01:00"}
        second = spec_repo_push.push_spec(spec, refused=None, previous=earlier)
        assert second["since"] == "2026-11-01T03:00:00+01:00"
        assert (second["tip"], second["ahead"]) == (tip, 2)
        assert second["error"] == first["error"]
        # origin's commit taken in by hand: the next push lands
        sh(spec, "pull", "-q", "--rebase", "origin", "main")
        assert spec_repo_push.push_spec(spec, refused=None,
                                        previous=second) is None
        assert origin_main(origin) == sh(spec, "rev-parse", "HEAD")


def test_a_branch_with_no_upstream_is_recorded_and_never_pushed():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id(None):
        spec = Path(tmp) / "spec"
        spec.mkdir()
        sh(spec, "init", "-q", "-b", "main")
        tip = spec_note(spec)
        with spied_git() as calls:
            record = spec_repo_push.push_spec(spec, refused=None, previous=None)
        assert record == {"tip": tip, "ahead": None, "environment": None,
                          "since": record["since"],
                          "error": "no upstream for main"}
        assert datetime.fromisoformat(record["since"]).tzinfo is not None
        assert not pushes_in(calls)


def test_nothing_ahead_is_no_record_and_no_push_permitted_or_not():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec, _ = spec_with_origin(tmp)
        stale = {"tip": "0" * 40, "ahead": 1, "environment": None,
                 "since": "2026-11-01T03:00:00+01:00", "error": "x"}
        with spied_git() as calls:
            assert spec_repo_push.push_spec(spec, refused=None,
                                            previous=None) is None
            assert spec_repo_push.push_spec(
                spec, refused=spec_repo_push.SPEC_PUSH_UNGRANTED,
                previous=stale) is None
        assert not pushes_in(calls)


def test_a_refused_permission_is_the_record_and_nothing_is_pushed():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        spec, origin = spec_with_origin(tmp)
        before = origin_main(origin)
        tip = spec_note(spec)
        with spied_git() as calls:
            record = spec_repo_push.push_spec(
                spec, refused=spec_repo_push.SPEC_PUSH_UNGRANTED, previous=None)
        assert record == {"tip": tip, "ahead": 1, "environment": "env-a",
                          "since": record["since"],
                          "error": spec_repo_push.SPEC_PUSH_UNGRANTED}
        assert not pushes_in(calls) and origin_main(origin) == before


def test_a_push_that_hangs_is_recorded_as_timed_out():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec, _ = spec_with_origin(tmp)
        spec_note(spec)

        def hang(argv, **kw):
            raise subprocess.TimeoutExpired(argv, kw["timeout"])

        with spied_git(push=hang) as calls:
            record = spec_repo_push.push_spec(spec, refused=None, previous=None)
        assert record["error"] == "git push timed out after 120s"
        assert record["ahead"] == 1
        assert not any(forced(argv) for argv in pushes_in(calls))


def test_push_spec_never_raises_and_leaves_a_repo_it_cannot_read_as_it_was():
    with tempfile.TemporaryDirectory() as tmp:
        nowhere = Path(tmp) / "missing"
        assert spec_repo_push.push_spec(nowhere, refused=None, previous=None) is None
        kept = {"tip": "abc", "ahead": 1, "environment": None,
                "since": "2026-11-01T03:00:00+01:00", "error": "x"}
        assert spec_repo_push.push_spec(nowhere, refused=None,
                                        previous=kept) is kept
        # git itself failing past HEAD is a record, never an exception
        if shutil.which("git") is None:
            return
        with plain_git():
            spec = Path(tmp) / "spec"
            spec.mkdir()
            sh(spec, "init", "-q", "-b", "main")
            spec_note(spec)
            real = subprocess.run

            def broken(argv, *args, **kw):
                if list(argv[:2]) == ["git", "config"]:
                    raise OSError("no git here")
                return real(argv, *args, **kw)

            with patched(spec_repo_push.subprocess, run=broken):
                record = spec_repo_push.push_spec(spec, refused=None,
                                                  previous=None)
        assert record["error"] == ("the push could not be made: OSError: "
                                   "no git here")


def test_push_spec_pushes_the_named_base_never_the_branch_checked_out():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        spec, origin = spec_with_origin(tmp)
        base_tip = spec_note(spec)
        hand_tip = on_a_hand_branch(spec)
        with spied_git() as calls:
            assert spec_repo_push.push_spec(spec, refused=None, previous=None,
                                            branch="main") is None
        assert pushes_in(calls) == [
            ["git", "push", "origin", "refs/heads/main:refs/heads/main"]]
        assert origin_main(origin) == base_tip
        assert not in_origin(origin, hand_tip)
        assert sh(spec, "rev-parse", "--abbrev-ref", "HEAD") == "hand"
        # nothing ahead on the base now: no push, whatever `hand` holds
        with spied_git() as calls:
            assert spec_repo_push.push_spec(spec, refused=None, previous=None,
                                            branch="main") is None
        assert not pushes_in(calls)
        # a base the repo does not have is a record, and nothing is pushed
        with spied_git() as calls:
            record = spec_repo_push.push_spec(spec, refused=None, previous=None,
                                              branch="gone")
        assert (record["tip"], record["ahead"], record["error"]) == (
            None, None, "no branch gone in the spec repo")
        assert not pushes_in(calls)
        assert not in_origin(origin, hand_tip)


def test_the_spec_push_refusal_reads_push_enabled_afresh_then_the_grant():
    with tempfile.TemporaryDirectory() as tmp:
        _, repo = make_slice(tmp)
        assert spec_repo_push.spec_push_refusal(repo, True) is None
        assert spec_repo_push.spec_push_refusal(repo, False) == (
            "push not granted: the loop was launched without --spec-push")
        (repo / ".aiworkflowrc").write_text(rc(push=False))
        assert spec_repo_push.spec_push_refusal(repo, True) == (
            f"push is disabled: push.enabled = false in {repo}/.aiworkflowrc")
        (repo / ".aiworkflowrc").unlink()
        reason = spec_repo_push.spec_push_refusal(repo, True)
        assert reason == f"push.enabled could not be read: No .aiworkflowrc at {repo}. " \
            "Every repo the pipeline drives describes itself in one, at the " \
            "repo root:", reason


def test_the_push_after_a_round_runs_on_a_return_a_bail_and_a_halt_not_on_an_interrupt():
    for exc, pushed in ((None, 1), (Bailout("blocked"), 1),  # noqa: F402
                        (loop_errors.Halted("before P2"), 1),
                        (KeyboardInterrupt(), 0)):
        calls = []
        try:
            with spec_repo_push.pushing_after(lambda calls=calls: calls.append(1)):
                if exc is not None:
                    raise exc
        except BaseException as e:   # noqa: BLE001
            assert e is exc
        assert len(calls) == pushed, exc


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
