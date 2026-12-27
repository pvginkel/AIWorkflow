"""Tests for kc_session — how a session is spawned, what its prompt opens and closes with,
and what a turn comes to.

`kc` is faked, and the home its MCP servers are copied in is a temporary folder. Stdlib only; runs
standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_kc_session.py` or via pytest.
"""

import json
import os
import stat
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import kc_session  # noqa: E402
import loop_halts  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_kc_session import FAKE_CLAUDE_JSON, _create_args, promoted_home  # noqa: E402
from testkit_loop import WEEKLY_LIMIT_TEXT  # noqa: E402


def test_promoted_mcp_servers_are_copied_by_name():
    """The promoted entries travel verbatim — type, url and, where there is
    one, the header: the bearer token, the worker's `${VAR:-}` left for the
    spawned claude to expand — and nothing else in ~/.claude.json does: not
    the operator's other servers, not the file's other top-level keys, not the
    per-project sections."""
    with tempfile.TemporaryDirectory() as tmp:
        home = promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON)
        with home:
            path, notes = kc_session.write_promoted_mcp_config()
            assert path == home.config_path
            assert notes == []
            assert json.loads(path.read_text()) == {"mcpServers": {
                "fieldnotes": {
                    "type": "http", "url": "https://fieldnotes.invalid/mcp",
                    "headers": {"Authorization": "Bearer sekrit-token"}},
                "gitblit": {"type": "http", "url": "http://git/api/mcp/mcp"},
                "kubecoder-worker": {
                    "type": "http", "url": "http://127.0.0.1:44557/mcp",
                    "headers": {
                        "X-Kubecoder-Session-Name": "${KUBECODER_SESSION_NAME:-}"}}}}


def test_a_missing_promoted_server_is_a_note_and_the_rest_still_travel():
    """A home with fieldnotes alone still promotes it: each absent server is
    one logged line, not an error, and the config carries what was there."""
    fieldnotes_only = json.dumps({"mcpServers": {
        "fieldnotes": {"type": "http", "url": "https://fieldnotes.invalid/mcp"},
        "jenkins": {"type": "http", "url": "https://jenkins.invalid/mcp"}}})
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", fieldnotes_only) as home:
            config, missing = kc_session.promoted_mcp_config()
            assert list(config["mcpServers"]) == ["fieldnotes"]
            assert missing == ["gitblit", "kubecoder-worker"]
            logged = []
            flags = kc_session.spawn_flags("code-writer", logged.append)
            assert flags == ["--disable-slash-commands", "--strict-mcp-config",
                             "--disable-fleet-admin",
                             "--mcp-config", str(home.config_path)]
            assert len(logged) == 2
            assert "gitblit" in logged[0] and "kubecoder-worker" in logged[1]
            assert json.loads(home.config_path.read_text()) == config


def test_the_promoted_config_is_private_and_written_atomically():
    """It carries a bearer token, so it is written 0600 and under the user's
    home, where no repo and no slice folder can pick it up — and by temp file
    plus rename: one home serves the environments running loops concurrently,
    so a write that dies half-way must leave the file a reader is loading
    exactly as it was, and leave no debris beside it."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            path, notes = kc_session.write_promoted_mcp_config()
            assert path == home.config_path and notes == []
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            assert path.is_relative_to(home.home)
            live = path.read_text()

            class no_space:
                loads = staticmethod(json.loads)

                @staticmethod
                def dump(*_args, **_kw):
                    raise OSError("no space left on device")

            with patched(kc_session, json=no_space):
                failed, notes = kc_session.write_promoted_mcp_config()
            assert failed is None
            assert any("could not write" in note for note in notes)
            assert path.read_text() == live
            assert [p.name for p in path.parent.iterdir()] == [path.name]


def test_the_promoted_token_never_reaches_the_flags():
    """Only the path is passed; the entry — and the token in it — stays in the
    0600 file, so it cannot land on a command line, in log.txt or in
    state.json."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON):
            flags = kc_session.spawn_flags("code-writer")
            assert "sekrit-token" not in " ".join(flags)
            assert "Bearer" not in " ".join(flags)
            assert flags.count("--mcp-config") == 1


def test_the_promoted_flags_are_fixed_for_the_process():
    """A nudge resumes the session a dispatch created and must carry the same
    prefix, so the answer is computed once and cannot move mid-run."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            first = kc_session.spawn_flags("code-writer")
            (home.home / kc_session.USER_CLAUDE_JSON).write_text("{}")
            assert kc_session.spawn_flags("code-writer") == first


def test_the_wrap_up_keeps_jenkins_beside_the_promoted_servers():
    """AIWF-131: the wrap-up reads a build, its log and its tests where an
    entry's claim turns on one, so its config holds Jenkins as well as the
    promoted three — verbatim, in a 0600 file of its own beside the shared
    one. A code-writer's holds no Jenkins, and the test-agent keeps every
    server of the operator's, as before."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            logged = []
            flags = kc_session.spawn_flags("wrap-up", logged.append)
            path = (home.home / ".claude"
                    / "aiworkflow-promoted-mcp-wrap-up.json")
            assert flags == ["--disable-slash-commands", "--strict-mcp-config",
                             "--disable-fleet-admin", "--mcp-config", str(path)]
            assert logged == []
            servers = json.loads(path.read_text())["mcpServers"]
            assert list(servers) == ["fieldnotes", "gitblit",
                                     "kubecoder-worker", "jenkins"]
            assert servers["jenkins"] == {"type": "http",
                                          "url": "https://jenkins.invalid/mcp"}
            assert servers["fieldnotes"]["headers"] == {
                "Authorization": "Bearer sekrit-token"}
            assert stat.S_IMODE(path.stat().st_mode) == 0o600
            assert "sekrit-token" not in " ".join(flags)
            writer = kc_session.spawn_flags("code-writer")
            assert writer == ["--disable-slash-commands", "--strict-mcp-config",
                              "--disable-fleet-admin",
                              "--mcp-config", str(home.config_path)]
            assert list(json.loads(home.config_path.read_text())[
                "mcpServers"]) == ["fieldnotes", "gitblit", "kubecoder-worker"]
            assert kc_session.spawn_flags("test-agent") == [
                "--disable-slash-commands"]


def test_a_claude_json_without_jenkins_gives_the_wrap_up_the_promoted_three():
    """Jenkins missing is a note like any promoted server's, and the wrap-up
    spawns with the rest."""
    data = json.loads(FAKE_CLAUDE_JSON)
    del data["mcpServers"]["jenkins"]
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", json.dumps(data)) as home:
            logged = []
            flags = kc_session.spawn_flags("wrap-up", logged.append)
            path = home.home / kc_session.promoted_mcp_file("wrap-up")
            assert flags[-2:] == ["--mcp-config", str(path)]
            assert list(json.loads(path.read_text())["mcpServers"]) == [
                "fieldnotes", "gitblit", "kubecoder-worker"]
            assert logged == ["promoted MCP server 'jenkins' is not in "
                              "~/.claude.json — the wrap-up spawns without it"]


def test_the_wrap_ups_flags_are_fixed_for_the_process():
    """Its own config is computed once, as the shared one is; each config
    is computed at the first dispatch that names it."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            first = kc_session.spawn_flags("wrap-up")
            path = home.home / kc_session.promoted_mcp_file("wrap-up")
            written = path.read_text()
            (home.home / kc_session.USER_CLAUDE_JSON).write_text("{}")
            logged = []
            assert kc_session.spawn_flags("wrap-up", logged.append) == first
            assert path.read_text() == written and logged == []
            assert kc_session.spawn_flags("code-writer") == [
                "--disable-slash-commands", "--strict-mcp-config",
                "--disable-fleet-admin"]


def test_an_unreadable_claude_json_promotes_nothing_and_never_fails():
    """A missing file, malformed JSON, a missing `mcpServers` and a promoted
    name that is not there all leave the flags as they were before the
    promotion existed — one log line, no raise. The store being unreachable
    must never cost a slice its run."""
    bare = ["--disable-slash-commands", "--strict-mcp-config",
            "--disable-fleet-admin"]
    cases = {
        "missing": None,
        "malformed": "{not json at all",
        "no mcpServers": '{"numStartups": 3}',
        "not an object": '{"mcpServers": []}',
        "other servers only": '{"mcpServers": {"jenkins": {"type": "http"}}}',
    }
    for label, content in cases.items():
        with tempfile.TemporaryDirectory() as tmp:
            with promoted_home(Path(tmp) / "home", content) as home:
                config, missing = kc_session.promoted_mcp_config()
                assert config == {"mcpServers": {}}, label
                assert missing == ["fieldnotes", "gitblit",
                                   "kubecoder-worker"], label
                logged = []
                assert kc_session.spawn_flags("code-writer",
                                              logged.append) == bare, label
                assert kc_session.spawn_flags("test-agent") == [
                    "--disable-slash-commands"], label
                assert len(logged) == 3, label
                assert "fieldnotes" in logged[0] and "gitblit" in logged[1], label
                assert "kubecoder-worker" in logged[2], label
                assert not home.config_path.exists(), label


def test_a_failed_turns_text_is_what_kc_prints_after_its_log():
    """kc writes no response file for a turn that failed, and prints its text
    as an error after the condensed log. PilotApp slice 074's P4: every
    rejection reached the driver as an empty reply."""
    class FakeSubprocess:
        @staticmethod
        def run(args, **_):
            return types.SimpleNamespace(returncode=0, stdout="headless-1\n",
                                         stderr="")

    log = ["[0s] [init] Session started (claude-opus-5-5)",
           "[3m21s] [tool_use: Bash] Read the plan",
           "[3m21s] [rate_limit] rejected",
           f"[3m21s] [text] {WEEKLY_LIMIT_TEXT}",
           f"[3m21s] [result] Failed (201.7s): {WEEKLY_LIMIT_TEXT}"]
    said = ["I read the plan.", "", WEEKLY_LIMIT_TEXT]
    for returncode, lines, text in ((1, log + said, "\n".join(said)),
                                    (1, log, ""), (0, log + said, "")):
        heard = []

        def send(name, prompt, cwd, timeout, progress, tick=None,
                 rc_=returncode, lines=lines):
            for line in lines:
                progress(line)
            return rc_, ""

        with patched(kc_session, subprocess=FakeSubprocess, _kc_send=send,
                     _kc_session_id=lambda name, cwd: "sess-1"):
            code, result = kc_session.run_kc_session("p", "/tmp", 60,
                                                     progress=heard.append)
        assert (code, result.error_text) == (returncode, text)
        assert heard == lines, "every line still streams"
        assert loop_halts.usage_limit_notice(result) \
            == (WEEKLY_LIMIT_TEXT if text else None)


def test_orchestrator_session_recorded_from_env():
    old = os.environ.get("CLAUDE_CODE_SESSION_ID")
    os.environ["CLAUDE_CODE_SESSION_ID"] = "orch-123"
    try:
        record = kc_session._orchestrator_record()
        assert record["session"] == "orch-123"
        assert record["transcript"].endswith("orch-123.jsonl")
    finally:
        if old is None:
            del os.environ["CLAUDE_CODE_SESSION_ID"]
        else:
            os.environ["CLAUDE_CODE_SESSION_ID"] = old


def test_transcript_path_munges_cwd():
    path = kc_session._transcript_path("/work/My Repo", "sess-1")
    assert path.endswith("-work-My-Repo/sess-1.jsonl")
    assert kc_session._transcript_path("/work/x", None) is None


def test_dispatch_namespaces_the_agent_name():
    """Agents ship in the plugin and resolve as `dev:<role>`. kc does not
    validate the name, so a bare one would silently spawn a plain SDK session
    that answers anyway — the failure mode this assertion exists to catch."""
    args = _create_args(agent="code-writer")
    assert args[args.index("--agent") + 1] == "dev:code-writer"


def test_every_create_carries_no_orchestration():
    """The operator's session-start hook gives every top-level session its
    delegation prose unless NO_ORCHESTRATION=1 is set; a dispatched session
    does its work itself. The pair rides on every create — a role's, one with
    no role, a resume's — whatever env the caller passes."""
    for kwargs in ({"agent": "code-writer"}, {},
                   {"agent": "code-reviewer", "resume_session": "sess-1"},
                   {"extra_env": kc_session.SPAWN_ENV}):
        args = _create_args(**kwargs)
        pairs = [args[i + 1] for i, a in enumerate(args) if a == "-e"]
        assert "NO_ORCHESTRATION=1" in pairs, (kwargs, args)


def test_spawn_flags_reach_create_headless_verbatim():
    """kc's pass-through options carry claude's own flag names, so the
    dispatch appends them as given — after the env vars, nothing in between,
    and a flag that takes a value keeps its value in the next argv slot
    (`--mcp-config <path>`, not one joined word)."""
    with tempfile.TemporaryDirectory() as tmp:
        with promoted_home(Path(tmp) / "home", FAKE_CLAUDE_JSON) as home:
            args = _create_args(extra_env={"A": "1"},
                                flags=kc_session.spawn_flags("code-writer"))
            i = args.index("-e")
            assert args[i:] == ["-e", "NO_ORCHESTRATION=1", "-e", "A=1",
                                "--disable-slash-commands",
                                "--strict-mcp-config",
                                "--disable-fleet-admin", "--mcp-config",
                                str(home.config_path)]
            assert "--mcp-config" not in _create_args(
                flags=kc_session.spawn_flags("test-agent"))
    args = _create_args(extra_env={"A": "1"},
                        flags=kc_session.spawn_flags("code-writer"))
    assert args[args.index("-e"):] == ["-e", "NO_ORCHESTRATION=1",
                                       "-e", "A=1", "--disable-slash-commands",
                                       "--strict-mcp-config",
                                       "--disable-fleet-admin"]
    assert "--strict-mcp-config" not in _create_args(
        flags=kc_session.spawn_flags("test-agent"))
    assert "--disable-slash-commands" not in _create_args()


def test_the_session_id_is_learned_during_the_turn():
    """#957: the id used to be read only after the send returned, so a send
    that hung once the turn was over left the round with no session to
    reattach. The engine reports it from the turn's first stream event, so
    the driver polls for it while the send runs — and hears it once."""
    ids = [None, "sess-mid"]
    reported = []
    ticks = []

    class Created:
        returncode, stdout, stderr = 0, "headless-1\n", ""

    class FakeSubprocess:
        @staticmethod
        def run(args, **_):
            return Created()

    def fake_send(name, prompt, cwd, timeout, progress, tick=None):
        for _ in range(3):
            tick()
            ticks.append(list(reported))
        return 0, "the turn's text"

    with patched(kc_session, subprocess=FakeSubprocess, _kc_send=fake_send,
                 _kc_session_id=lambda name, cwd: ids.pop(0) if ids
                 else "sess-mid", SESSION_ID_POLL=0):
        returncode, result = kc_session.run_kc_session(
            "prompt", "/tmp", 60, on_session=reported.append)
    assert returncode == 0
    assert reported == ["sess-mid"], "reported once, and only once"
    assert ticks == [[], ["sess-mid"], ["sess-mid"]], (
        "the id reached on_session before the send returned")
    assert result.session_id == "sess-mid"


def _sent_prompt(prompt="the role's prompt", timeout=60, **kwargs) -> str:
    """Run run_kc_session against a created session and return the prompt
    it handed `kc session send`, with the timeout the send ran under."""
    sent = []

    class Created:
        returncode, stdout, stderr = 0, "headless-1\n", ""

    class FakeSubprocess:
        @staticmethod
        def run(args, **_):
            return Created()

    def fake_send(name, prompt, cwd, timeout_, progress, tick=None):
        sent.append((prompt, timeout_))
        return 0, ""

    with patched(kc_session, subprocess=FakeSubprocess, _kc_send=fake_send,
                 _kc_session_id=lambda name, cwd: None):
        kc_session.run_kc_session(prompt, "/tmp", timeout, **kwargs)
    assert len(sent) == 1
    assert sent[0][1] == timeout, "the line says the timeout the send runs"
    return sent[0][0]


FRESH_MINUTE = ("This session is stopped 1 minute after it starts. There is "
                "no hurry inside that limit: use the time the work needs.")


def test_a_fresh_session_opens_with_the_headless_wait_line():
    """AIWF-102: a role is a headless session of its own, so a command it
    backgrounds re-invokes it — the first prompt says so, ahead of the
    role's own, with an agent role and with none alike."""
    expected = (f"{kc_session.HEADLESS_WAIT_LINE}\n\nthe role's prompt\n\n"
                f"{FRESH_MINUTE}\n")
    assert _sent_prompt(agent="code-writer") == expected
    assert _sent_prompt() == expected


def test_every_prompt_closes_with_the_timeout_its_send_runs_under():
    """A role cannot plan around a stop it is never shown.
    The line closes the prompt, after the role's own text, and is read from
    the `timeout` the caller passes — so every dispatch of both loops, the
    fixes pass and the test-fixer included, states the one it runs under, and
    no second copy of a number can drift from it. A fresh session is told
    there is no hurry inside it; a resumed one is timed per turn and told that
    alone."""
    for role, seconds, words in (
            ("code-writer", 7200, "2 hours"),
            ("code-reviewer", 7200, "2 hours"),
            ("test-fixer", 3600, "1 hour"),
            ("test-agent", 14400, "4 hours")):
        assert driver_config.TIMEOUTS[role] == seconds
        sent = _sent_prompt("Write your verdict to /x.json.\n",
                            timeout=seconds, agent=role)
        assert sent.endswith(
            "Write your verdict to /x.json.\n\n"
            f"This session is stopped {words} after it starts. There is no "
            "hurry inside that limit: use the time the work needs.\n"), role
        assert sent.count("is stopped") == 1
    nudged = _sent_prompt("Commit now.\n", timeout=driver_config.NUDGE_TIMEOUT,
                          resume_session="sess-1", agent="code-writer")
    assert nudged == ("Commit now.\n\n"
                      "This turn is stopped 15 minutes after it starts.\n")
    assert "hurry" not in nudged


def test_duration_words_says_a_timeout_as_a_reader_would():
    cases = {7200: "2 hours", 3600: "1 hour", 1800: "30 minutes",
             900: "15 minutes", 14400: "4 hours", 5400: "1 hour 30 minutes",
             60: "1 minute", 90: "1 minute 30 seconds", 45: "45 seconds",
             3661: "1 hour 1 minute 1 second", 0: "0 seconds"}
    for seconds, words in cases.items():
        assert kc_session.duration_words(seconds) == words, seconds
    assert kc_session.timeout_line(5400, resumed=False) == (
        "This session is stopped 1 hour 30 minutes after it starts. There is "
        "no hurry inside that limit: use the time the work needs.")
    assert kc_session.timeout_line(5400, resumed=True) == (
        "This turn is stopped 1 hour 30 minutes after it starts.")


def test_the_headless_wait_line_names_the_runner_by_its_absolute_path():
    runner = kc_session.LONG_RUN
    assert runner.is_absolute() and runner.is_file()
    assert runner == Path(kc_session.__file__).resolve().parent / "long_run.py"
    assert (f"`python3 {runner} start --timeout <seconds> -- <command>`"
            in kc_session.HEADLESS_WAIT_LINE)
    assert "{" not in kc_session.HEADLESS_WAIT_LINE


def test_a_resumed_session_is_sent_its_prompt_as_given():
    """A resumed session's history already holds the line: a nudge or a
    reattach opens as written, and closes with its turn's timeout alone."""
    assert _sent_prompt(resume_session="sess-1", agent="code-writer") == (
        "the role's prompt\n\nThis turn is stopped 1 minute after it starts.\n")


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
