"""Tests for run_spec_push — when the run loop pushes the spec repo, and what it keeps and says of
a push that it could not make.

Sessions, git, kc and the gate are faked (testkit_loop.py), but where a test says real git.
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_spec_push.py` or via pytest.
"""

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import spec_repo_push  # noqa: E402
from testkit_driver import environment_id, patched  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, TIMED_OUT, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_slice import load_state, make_slice, rc  # noqa: E402
from testkit_spec_push import (  # noqa: E402
    SPEC_KEYS,
    diverge,
    in_origin,
    on_a_hand_branch,
    origin_main,
    spec_note,
    spec_with_origin,
)

# -- the spec repo's push (AIWF-159) -------------------------------------------
#
# Both loops push the spec repo after each commit of theirs and after each
# session they dispatched returns, and a push they could not make is the state
# file's `spec_unpushed`. The push itself is test_spec_repo_push.py's.

def test_the_run_loop_pushes_the_spec_repos_recorded_base_off_it_too():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        r.state = {"bases": {str(r.spec_root): "main"}}
        diverge(tmp, origin)
        spec_note(specs)
        hand_tip = on_a_hand_branch(specs)
        r._push_spec()   # refused on main: recorded
        assert r.state["spec_unpushed"]["error"].startswith(
            "git push refused: ")
        sh(specs, "checkout", "-q", "main")
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        base_tip = sh(specs, "rev-parse", "main")
        sh(specs, "checkout", "-q", "hand")
        r._push_spec()
        assert origin_main(origin) == base_tip
        assert not in_origin(origin, hand_tip)
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {base_tip[:12]} — spec_unpushed cleared")


def spec_slice(tmp, config=None):
    """make_slice's tree over real git: the specs a clone of a bare origin,
    everything committed and pushed; (slice_dir, repo, specs, origin)."""
    slice_dir, repo = make_slice(tmp, config=config)
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    _, origin = spec_with_origin(tmp, spec=specs)
    return slice_dir, repo, specs, origin


def spec_push_lines(slice_dir):
    return [line.split("] ", 1)[1] for line in
            (slice_dir / "log.txt").read_text().splitlines()
            if "[spec-push]" in line]


def test_the_run_loop_records_a_push_it_could_not_make_and_clears_it():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id("env-a"):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.spec_push = True
        # a push that lands with nothing recorded before it is no news
        tip = spec_note(specs)
        r._push_spec()
        assert origin_main(origin) == tip
        assert "spec_unpushed" not in r.state
        assert not (slice_dir / "log.txt").exists() \
            or not spec_push_lines(slice_dir)
        # refused: recorded, on disk, and logged once
        diverge(tmp, origin)
        tip = spec_note(specs, "second.md")
        r._push_spec()
        record = r.state["spec_unpushed"]
        assert set(record) == SPEC_KEYS and record["tip"] == tip
        assert load_state(slice_dir)["spec_unpushed"] == record
        refused = ("git push refused: ! [rejected] main -> main (fetch "
                   "first)")
        assert spec_push_lines(slice_dir) == [
            f"[spec-push] not pushed: {refused} — tip {tip[:12]}, 1 ahead, "
            "environment env-a"]
        # refused again for the same reason: the record moves on, its
        # `since` stands, and the log says nothing new
        since = record["since"]
        tip = spec_note(specs, "third.md")
        r._push_spec()
        record = load_state(slice_dir)["spec_unpushed"]
        assert (record["tip"], record["ahead"], record["since"]) == (
            tip, 2, since)
        assert len(spec_push_lines(slice_dir)) == 1
        # origin taken in by hand: the next push lands and clears it
        sh(specs, "pull", "-q", "--rebase", "origin", "main")
        head = sh(specs, "rev-parse", "HEAD")
        r._push_spec()
        assert origin_main(origin) == head
        assert "spec_unpushed" not in load_state(slice_dir)
        assert spec_push_lines(slice_dir)[-1] == (
            f"[spec-push] pushed {head[:12]} — spec_unpushed cleared")


def test_without_the_grant_or_with_push_off_the_run_loop_pushes_nothing():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git(), \
            environment_id(None):
        slice_dir, repo, specs, origin = spec_slice(tmp)
        before = origin_main(origin)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert r.spec_push is False   # the default: no grant
        tip = spec_note(specs)
        r._push_spec()
        assert r.state["spec_unpushed"]["error"] == (
            "push not granted: the loop was launched without --spec-push")
        # push.enabled read afresh: switched off mid-run, it is the reason
        (repo / ".aiworkflowrc").write_text(rc(push=False))
        r.spec_push = True
        r._push_spec()
        disabled = (f"push is disabled: push.enabled = false in "
                    f"{repo}/.aiworkflowrc")
        assert r.state["spec_unpushed"]["error"] == disabled
        assert origin_main(origin) == before
        assert spec_push_lines(slice_dir) == [
            "[spec-push] not pushed: push not granted: the loop was launched "
            f"without --spec-push — tip {tip[:12]}, 1 ahead, environment "
            "(unset)",
            f"[spec-push] not pushed: {disabled} — tip {tip[:12]}, 1 ahead, "
            "environment (unset)"]
        # a dry run's loop pushes nothing at all
        r.dry_run = True

        def boom(*a, **kw):
            raise AssertionError("a dry run pushed")

        with patched(spec_repo_push, push_spec=boom):
            r._push_spec()


def spec_commit_messages(loop):
    return [c[c.index("-m") + 1] for c in loop.fake_git.specs_ops()
            if len(c) > 2 and c[2] == "commit"]


def test_the_run_loop_pushes_after_its_own_spec_commits():
    """After the report's creation, the stamp, and every report commit —
    each push sees the commit it follows as the spec repo's last."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.spec_push = True
        after = []
        r._push_spec = lambda: after.append(
            (spec_commit_messages(r) or [None])[-1])
        assert run_to_exit(r) == 0
        assert "slice 074: close-out report" in after
        assert "slice 074: stamp P1 done" in after
        assert set(spec_commit_messages(r)) <= set(after)
        # the grant is the launch's alone: never in state.json
        assert "spec_push" not in load_state(slice_dir)


def test_the_run_loop_pushes_after_every_session_and_one_that_bails():
    roles = ["code-writer", "code-reviewer", "doc-writer", "test-agent"]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        events = []
        r._push_spec = lambda: events.append("push")
        ruled = r._rule_on_round

        def rule(role, *args, **kw):
            answer = ruled(role, *args, **kw)
            events.append(role)
            return answer

        r._rule_on_round = rule
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        assert [e for e in events if e != "push"] == roles
        # each round's ruling is followed at once by the push
        for i, event in enumerate(events):
            if event != "push":
                assert events[i + 1] == "push", events
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = SpawningLoop(slice_dir, [("code-writer", TIMED_OUT)],
                         repo_root=repo)
        seen = []
        r._push_spec = lambda: seen.append(
            (len(r.sessions), len(r.state.get("bailouts") or [])))
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 3
        assert load_state(slice_dir)["bailouts"][-1]["reason"] == "timeout"
        # pushed as the round bailed: its session ran, its stop not yet
        # recorded
        assert (1, 0) in seen, seen


def test_a_nudge_and_the_wrap_up_dispatch_push_the_spec_repo_after():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        order = []
        r._push_spec = lambda: order.append("push")

        def session(**kw):
            order.append("session")
            result = kc_session.SessionResult()
            result.result_text = "committed"
            return 0, result

        with patched(kc_session, run_kc_session=session):
            assert r._nudge("commit it", repo, "sess-1", "[t]",
                            "code-writer") is False
        assert order == ["session", "push"]
        order.clear()
        r._dispatch_wrap_up_session = lambda *a: order.append("wrap-up")
        r._dispatch_wrap_up("prompt", slice_dir / "wrap_up_result.json", {})
        assert order == ["wrap-up", "push"]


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
