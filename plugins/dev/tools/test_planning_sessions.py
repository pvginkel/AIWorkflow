"""Tests for planning_sessions: what a session runs on and what the loop notes of it as it starts,
and the guards on the installed plugin and on the keys of verification.json.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_sessions.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import plan_loop  # noqa: E402
import planning_basics  # noqa: E402
import planning_repo  # noqa: E402
import plugin_install  # noqa: E402
import role_verdicts  # noqa: E402
from testkit_driver import REAL_KC_SESSION  # noqa: E402
from testkit_newer_plugin import NEWER, releases  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    NO_ANSWER,
    R_GO,
    W_DONE,
    DirtyGitLoop,
    PlanLoop,
    ScriptedLoop,
    SessionLoop,
    criterion,
    installed,
    load_state,
    make_slice,
    run_sessions,
    run_to_exit,
    step_of,
    write_phases,
)
from testkit_plugin_install import OURS  # noqa: E402


def test_dispatch_passes_model_and_effort_explicitly():
    """Both planning dispatches carry the trim and the promoted MCP servers —
    `spawn_flags` is the run loop's, shared, so the planners spawn with
    fieldnotes and nothing else of the operator's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        calls = []
        home = Path(tmp) / "home"
        home.mkdir()
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {
            "fieldnotes": {"type": "http", "url": "https://fn.invalid/mcp"},
            "youtrack": {"type": "http", "url": "https://yt.invalid/mcp"},
        }}))

        loop = PlanLoop(slice_dir)
        loop._assert_agents = lambda: None
        loop.git = lambda *args: ("" if args[0] == "status"
                                  else "/specs"
                                  if args == ("rev-parse", "--show-toplevel")
                                  else "sha123")
        loop.git_raw = loop.git

        def fake_session(prompt, cwd, timeout, agent=None, model=None,
                         effort=None, resume_session=None, extra_env=None,
                         flags=None, progress=None, on_session=None):
            calls.append((agent, model, effort, list(flags or ())))
            result = plan_loop.run_loop_result = type(
                "R", (), {"session_id": "sess-1", "result_text": "",
                          "is_error": False})()
            # write the verdict a real session would
            if agent == "plan-writer":
                write_phases(loop)
                (slice_dir / "plan_writer_result_r1.json").write_text(
                    '{"outcome": "done", "summary": "ok"}')
            else:
                (slice_dir / "plan_review_result_r1.json").write_text(
                    '{"outcome": "go", "summary": "ok"}')
            return 0, result

        original = kc_session.run_kc_session
        original_home = kc_session._user_home
        kc_session.run_kc_session = fake_session
        kc_session._user_home = lambda: home
        kc_session._PROMOTED_MCP.clear()
        try:
            code = run_to_exit(loop)
        finally:
            kc_session.run_kc_session = original
            kc_session._user_home = original_home
            kc_session._PROMOTED_MCP.clear()
        assert code == 0
        promoted = home / kc_session.PROMOTED_MCP_FILE
        assert json.loads(promoted.read_text()) == {"mcpServers": {
            "fieldnotes": {"type": "http", "url": "https://fn.invalid/mcp"}}}
        trim = ["--disable-slash-commands", "--strict-mcp-config",
                "--disable-fleet-admin", "--mcp-config", str(promoted)]
        assert calls == [("plan-writer", "opus", "xhigh", trim),
                         ("plan-reviewer", "opus", "xhigh", trim)]


def test_the_planners_are_shown_the_timeout_they_run_under():
    """The plan loop dispatches through the run loop's own
    run_kc_session, which closes every prompt with the timeout the call
    passes (`kc_session.timeout_line`) — so each pass passes its role's own,
    and a nudge NUDGE_TIMEOUT."""
    assert REAL_KC_SESSION is kc_session.run_kc_session
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = SessionLoop(slice_dir, [W_DONE, R_GO])
        timeouts = []
        session = loop.session

        def timed(prompt, cwd, timeout, agent=None, **kw):
            timeouts.append((agent, timeout))
            return session(prompt, cwd, timeout, agent=agent, **kw)

        loop.session = timed
        assert run_sessions(loop) == 0
        assert timeouts == [("plan-writer", planning_basics.TIMEOUTS["plan-writer"]),
                            ("plan-reviewer",
                             planning_basics.TIMEOUTS["plan-reviewer"])]
    assert (planning_basics.TIMEOUTS, planning_basics.NUDGE_TIMEOUT) == (
        {"plan-writer": 7200, "plan-reviewer": 3600}, 900)
    assert kc_session.timeout_line(7200, resumed=False).startswith(
        "This session is stopped 2 hours after it starts.")


class NotingLoop(SessionLoop):
    """SessionLoop whose sessions are noted as a real one's are, by
    `on_session` while the turn runs, each its own id: what plan_state.json
    held as each session started (`at_start`) and once it was noted
    (`noted`)."""

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.at_start, self.noted = [], []

    def session(self, prompt, cwd, timeout, agent=None, **kw):
        sid = f"sess-{len(self.noted) + 1}"
        self.at_start.append(load_state(self.slice_dir))
        kw["on_session"](sid)
        self.noted.append(load_state(self.slice_dir))
        code, result = super().session(prompt, cwd, timeout, agent, **kw)
        result.session_id = sid
        return code, result


def test_each_passs_session_is_on_its_step_and_in_flight_from_its_start():
    """AIWF-184/188: a pass is in plan_state.json's `in_flight` from its
    dispatch on, and its session, once noted, on its step and in that record
    while it runs; its ruling drops the record and the step keeps it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = NotingLoop(slice_dir, [W_DONE, R_GO])
        assert run_sessions(loop) == 0
        first, second = loop.at_start
        assert first["in_flight"] == {
            "role": "plan-writer", "round": 1,
            "verdict_path": str(slice_dir / "plan_writer_result_r1.json"),
            "session": None, "started_at": first["in_flight"]["started_at"],
            "model": "opus", "effort": "xhigh", "kind": "first"}
        assert second["in_flight"]["role"] == "plan-reviewer"
        assert second["in_flight"]["kind"] is None
        assert [state["in_flight"]["session"] for state in loop.noted] == [
            "sess-1", "sess-2"]
        assert [{s["code"]: s.get("conversations") for s in state["progress"]
                 if s.get("conversations")} for state in loop.noted] == [
            {"write": ["sess-1"]},
            {"write": ["sess-1"], "review": ["sess-2"]}]
        state = load_state(slice_dir)
        assert state["in_flight"] is None
        assert step_of(slice_dir, "ground").get("conversations") is None
        assert [h["session"] for h in state["history"]] == ["sess-1", "sess-2"]
    with tempfile.TemporaryDirectory() as tmp:
        # a pass that times out takes its record with it
        slice_dir = make_slice(tmp)
        loop = NotingLoop(slice_dir, [("plan-writer", NO_ANSWER)])
        with contextlib.redirect_stderr(io.StringIO()):
            assert run_sessions(loop) == 3
        assert load_state(slice_dir)["in_flight"] is None
        assert step_of(slice_dir, "write")["conversations"] == ["sess-1"]


# -- the installed-plugin and verification-key guards -----------------------

def test_an_older_installed_plugin_bails_before_the_first_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            assert run_to_exit(loop) == 3
            assert not loop.spawned
            bail = json.loads((slice_dir / "plan_bailout.json").read_text())
            assert bail["reason"] == "plugin_version"
            assert f"runs plugin {OURS}" in bail["details"]
            assert "installed plugin is 0.0.1" in bail["details"]
            assert str(inst.install / "0.0.1" / "tools" / "plan_loop.py") \
                in bail["details"]
            assert "plan_state.json" in bail["details"]

            inst.set(OURS)
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            assert run_to_exit(loop) == 0, "the relaunch picks the run up"


def test_a_plugin_dir_run_passes_the_version_guard_and_says_so_once():
    """From a checkout (`--plugin-dir`), agents of the installed version are
    the run's premise: the plan loop goes on, with one line in its log."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        saved = plugin_install.PLUGINS_HOME
        plugin_install.PLUGINS_HOME = Path(tmp) / "plugins-home"
        try:
            with releases(tmp) as new:
                new.install()
                loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
                assert run_to_exit(loop) == 0
                assert new.took_over == []
        finally:
            plugin_install.PLUGINS_HOME = saved
        said = [line for line in
                (slice_dir / "plan_log.txt").read_text().splitlines()
                if "[plugin]" in line]
        assert len(said) == 1, said
        assert f"runs plugin {OURS} from a checkout" in said[0]
        assert f"load the installed {NEWER}" in said[0]


def test_the_relaunch_after_a_plugin_version_bail_needs_no_hand_cleanup():
    """The bail leaves plan_bailout.json, plan_state.json, plan_log.txt and
    the let-go plan.lock untracked in the slice folder; the relaunch from
    the installed path starts on them as they are — the real cleanliness
    parse passes the loop's own files — and clears the stale bail record
    itself."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with installed(tmp, "0.0.1") as inst:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 3
            left = sorted(p.name for p in slice_dir.iterdir()
                          if p.name in planning_repo.LOOP_OWNED_FILES)
            assert left == ["plan.lock", "plan_bailout.json",
                            "plan_log.txt", "plan_state.json"]

            inst.set(OURS)
            porcelain = "".join(f"?? specs/099/{name}\0" for name in left)
            loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                                porcelain=porcelain)
            assert run_to_exit(loop) == 0
            assert [s[0] for s in loop.spawned] == ["plan-writer",
                                                    "plan-reviewer"]
            assert not (slice_dir / "plan_bailout.json").exists()


def test_a_matching_or_unknown_installed_plugin_proceeds():
    for version in (OURS, None, "absent"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            with installed(tmp, version) as inst:
                if version == "absent":
                    inst.path.unlink()
                loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
                assert run_to_exit(loop) == 0, version


def install_mid_writer(writes_verdict):
    """Run the real _spawn with a writer session that updates the installed
    plugin to one whose copy is not there; return (sessions run, the bail)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        sessions = []
        loop = PlanLoop(slice_dir)
        loop._assert_agents = lambda: None
        loop.git = lambda *args: (
            "" if args[0] == "status"
            else "/specs" if args == ("rev-parse", "--show-toplevel")
            else "sha123")
        loop.git_raw = loop.git
        with installed(tmp, OURS) as inst:

            def fake_session(prompt, cwd, timeout, agent=None, model=None,
                             effort=None, resume_session=None, extra_env=None,
                             flags=None, progress=None, on_session=None):
                sessions.append((agent, resume_session))
                write_phases(loop)
                if writes_verdict:
                    (slice_dir / "plan_writer_result_r1.json").write_text(
                        '{"outcome": "done", "summary": "ok"}')
                inst.set("9.9.9")
                return 0, type("R", (), {"session_id": "sess-1",
                                         "result_text": "",
                                         "is_error": False})()

            original = kc_session.run_kc_session
            kc_session.run_kc_session = fake_session
            try:
                assert run_to_exit(loop) == 3
            finally:
                kc_session.run_kc_session = original
        return sessions, json.loads(
            (slice_dir / "plan_bailout.json").read_text())


def test_an_install_mid_run_bails_before_the_next_dispatch_or_nudge():
    """The real _spawn: the writer's pass updates the installed plugin to one
    that the loop cannot go on from, so the reviewer's dispatch never goes
    out — nor, when the writer left no verdict, the verdict nudge, whose
    round is in flight."""
    for writes_verdict, why in ((True, "plan_loop.py is not there"),
                                (False, "a round is in flight")):
        sessions, bail = install_mid_writer(writes_verdict)
        assert sessions == [("plan-writer", None)], writes_verdict
        assert bail["reason"] == "plugin_version"
        assert "installed plugin is 9.9.9" in bail["details"]
        assert why in bail["details"]


def writes_items(*items):
    def effect(loop):
        write_phases(loop)
        (loop.slice_dir / "verification.json").write_text(
            json.dumps({"items": list(items)}))
    return effect


def test_an_unknown_verification_key_bails():
    """Before the next dispatch, and before the exit-0 seed reads the file
    when the last pass wrote it."""
    unknown = dict(criterion("V02", "it works"), surprise=1)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_items(criterion("V01", "fine"), unknown)), R_GO])
        assert run_to_exit(loop) == 3
        assert [s[0] for s in loop.spawned] == ["plan-writer"]
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V02 `surprise`" in bail["details"]
        assert "V01" not in bail["details"]

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            W_DONE, (*R_GO, writes_items(unknown))])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "V02 `surprise`" in bail["details"]
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]


def test_the_full_verification_schema_proceeds():
    item = criterion("V01", "it works", owed_after="the promotion",
                     act="Promote it", how="Run the job.", work="card: measure it")
    assert set(item) == role_verdicts.VERIFICATION_ITEM_KEYS
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [
            ("plan-writer", {"outcome": "done", "summary": "w"},
             writes_items(item)), R_GO])
        assert run_to_exit(loop) == 0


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
