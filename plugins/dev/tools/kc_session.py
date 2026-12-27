#!/usr/bin/env python3
"""One headless `kc` session, as both loops dispatch it: how it is spawned (its
environment, its flags, the MCP servers it keeps), what its prompt opens and closes with,
the turn itself (`run_kc_session`), and where its transcript is.

`agent-dispatch.md` § Spawning has the why of the flags. Stdlib only.
"""

import contextlib
import json
import os
import re
import select
import signal
import subprocess
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path

import long_run

# The plugin name. Installed agents resolve as `dev:<role>`; the driver
# dispatches by the namespaced name so the lookup cannot land on a
# same-named agent the target repo happens to ship.
AGENT_NAMESPACE = "dev"

# Where the agents' definitions live: this file is <plugin>/tools/kc_session.py,
# so they ship one level up. Resolved from __file__, not the target repo —
# the workflow is plugin-shipped and a run can target any repo.
AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"

# How often a running send is asked for its session id. The engine reports it
# from the turn's first stream event, so the id is knowable seconds in — and a
# round whose send hangs after the turn is reattachable only if the driver
# heard it (#957).
SESSION_ID_POLL = 5

# The spawn environment of every dispatched session.
# Ephemeral sessions must not pay the 1-hour cache-write premium; and the
# prefix they carry on every turn is trimmed of what no headless role uses —
# the operator's auto-memory (per-user, per-cwd, never read or written by a
# dispatched role) and Claude Code's bundled skills (code-review, dataviz,
# … — never invoked by one). Measured 2026-08-23 at ctx1 −3.3 k tokens per
# session (≈ 10 % of the 32 k prefix), identical across roles. The plugin's
# own agents and skills still register.
SPAWN_ENV = {
    "FORCE_PROMPT_CACHING_5M": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_BUNDLED_SKILLS": "1",
}

# Set on every session `run_kc_session` creates, whatever the caller's
# extra_env: the operator's session-start hook on the shared home injects
# its delegation prose into every top-level session that lacks it, and a
# dispatched role does its work itself (agent-dispatch.md § Spawning).
LAUNCH_ENV = {"NO_ORCHESTRATION": "1"}

# The claude flags `create-headless` passes through to the spawned claude
# (kc's own pass-through, under claude's flag names), finishing the prefix
# trim SPAWN_ENV starts — agent-dispatch.md § Spawning has the why and the
# numbers. `--disable-slash-commands` for every role (the plugin's agents
# are not skills and still register); `--strict-mcp-config` for every role
# but the test-agent, which keeps the operator's MCP servers because it
# drives CI through Jenkins. Sub-agents inherit the parent's trim.
SPAWN_FLAGS = ("--disable-slash-commands",)

# What a strict role passes beside `--strict-mcp-config`: kc's
# `--disable-fleet-admin`, because strict keeps the fleetAdmin registration
# kc prepends as an `--mcp-config` (KubeCoder D300), and a role's contract
# gives it no reach over other environments. Where the environment holds no
# grant the flag changes nothing.
STRICT_FLAGS = ("--strict-mcp-config", "--disable-fleet-admin")
MCP_ROLES = frozenset({"test-agent"})

# The operator's MCP servers every dispatched role keeps, named one by one and
# copied verbatim out of the user-level `~/.claude.json` (`mcpServers`) into a
# config of the loop's own, which `--mcp-config` names beside
# `--strict-mcp-config`. Everything else in that file stays out of a role's
# session, so the trim above and its reason — no tracker reach, no tool
# schemas a role never calls — still hold. Fieldnotes is where a role posts
# the friction it hit while working, which is why every role needs it.
# Gitblit is the read-only mirror of the operator's GitHub repos, so a role can
# search the code of repos the environment does not check out (a slice ruling
# may point it at gitblit's `find_files`); it needs no token. The KubeCoder
# worker carries `notification`, so a ruling that asks a role to keep the
# operator posted works as written. Naming the servers here is fine:
# AIWorkflow is bespoke to this host.
PROMOTED_MCP_SERVERS = ("fieldnotes", "gitblit", "kubecoder-worker")

# The servers a strict role keeps beyond the promoted ones, copied the same
# way into a config of its own (AIWF-131). Jenkins is the test-agent's to
# drive and the wrap-up's to read: the wrap-up checks an entry whose claim
# turns on a build in the build itself, its log and its tests, and its agent
# file says never to trigger one. No other role gets it.
ROLE_MCP_SERVERS = {"wrap-up": ("jenkins",)}

# The two sides of that copy. A promoted entry may carry a bearer token, so the
# copy lives under the user's home, which no repo contains — never a command
# line, a log line, state.json or a slice folder. The path is stable and the
# content identical from every writer (one home serves the environments
# running loops concurrently) and the write is atomic, so a concurrent reader
# sees one version or the other, never half a file. A role with servers of
# its own has its own file beside it (`promoted_mcp_file`).
USER_CLAUDE_JSON = ".claude.json"
PROMOTED_MCP_FILE = ".claude/aiworkflow-promoted-mcp.json"


def _user_home() -> Path:
    """The home both sides of the promoted-MCP copy live under — one seam, so
    a test never reads or writes the operator's own files."""
    return Path.home()


def promoted_mcp_servers(role: str | None = None) -> tuple[str, ...]:
    """The servers a strict role's session keeps: PROMOTED_MCP_SERVERS, then
    the role's own (ROLE_MCP_SERVERS)."""
    return PROMOTED_MCP_SERVERS + ROLE_MCP_SERVERS.get(role, ())


def promoted_mcp_file(role: str | None = None) -> str:
    """The home-relative config a role's `--mcp-config` names:
    PROMOTED_MCP_FILE, shared by every role without servers of its own, or
    `aiworkflow-promoted-mcp-<role>.json` beside it for one with them — a
    role's file is the same on every call, as a nudge's flags must be."""
    if role not in ROLE_MCP_SERVERS:
        return PROMOTED_MCP_FILE
    return f"{PROMOTED_MCP_FILE.removesuffix('.json')}-{role}.json"


def promoted_mcp_config(source: Path | None = None,
                        role: str | None = None) -> tuple[dict, list[str]]:
    """The role's servers (`promoted_mcp_servers`) as an `--mcp-config`
    payload, copied verbatim out of the user-level `~/.claude.json`, plus
    the names that file did not hold. A missing file, unreadable JSON or a
    missing `mcpServers` promotes nothing and is not an error — the role
    spawns without the server rather than the run failing. Only user-level
    `mcpServers` is read; the per-project sections of that file are not."""
    src = Path(source) if source is not None else _user_home() / USER_CLAUDE_JSON
    try:
        data = json.loads(src.read_text())
    except (OSError, ValueError):
        data = {}
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        servers = {}
    wanted = promoted_mcp_servers(role)
    promoted = {name: servers[name] for name in wanted if name in servers}
    missing = [name for name in wanted if name not in promoted]
    return {"mcpServers": promoted}, missing


def write_promoted_mcp_config(source: Path | None = None,
                              dest: Path | None = None,
                              role: str | None = None
                              ) -> tuple[Path | None, list[str]]:
    """Write the role's promoted config to `dest` (by default its
    `promoted_mcp_file` under the home) — mode 0600, atomically (temp file in
    the same directory, then os.replace) — and return (its path, the lines
    to log). The path is None when nothing was promoted or the write failed;
    neither stops a run."""
    config, missing = promoted_mcp_config(source, role)
    who = (f"the {role} spawns" if role in ROLE_MCP_SERVERS
           else "dispatched roles spawn")
    notes = [f"promoted MCP server {name!r} is not in ~/{USER_CLAUDE_JSON} — "
             f"{who} without it" for name in missing]
    if not config["mcpServers"]:
        return None, notes
    target = (Path(dest) if dest is not None
              else _user_home() / promoted_mcp_file(role))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(target.parent),
                                   prefix=".promoted-mcp-", suffix=".json")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump(config, handle, indent=2)
            os.replace(tmp, target)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    except OSError as exc:
        notes.append(f"could not write the promoted MCP config: {exc}")
        return None, notes
    return target, notes


# The promoted flags, computed once per process for each config
# (`promoted_mcp_file`): a nudge resumes the session a dispatch created and
# must carry the same prefix, so the answer cannot move mid-run. Each is
# rewritten at the first dispatch that names it, which is what picks up a
# changed `~/.claude.json` on the next run.
_PROMOTED_MCP: dict[str, list[str]] = {}


def _silent(_msg: str) -> None:
    """The default log sink — a caller that passes none hears nothing."""


def _promoted_mcp_flags(role: str | None = None, log=None) -> list[str]:
    """`--mcp-config <path>` for the role's promoted servers, or nothing at
    all when none of them was found."""
    key = promoted_mcp_file(role)
    if key not in _PROMOTED_MCP:
        path, notes = write_promoted_mcp_config(role=role)
        for note in notes:
            (log or _silent)(note)
        _PROMOTED_MCP[key] = ["--mcp-config", str(path)] if path else []
    return list(_PROMOTED_MCP[key])


def spawn_flags(role: str | None, log=None) -> list[str]:
    """The pass-through flags for one dispatch — or for the nudge of one,
    which resumes the same session and must carry the same prefix."""
    flags = list(SPAWN_FLAGS)
    if role not in MCP_ROLES:
        flags += STRICT_FLAGS
        flags += _promoted_mcp_flags(role, log)
    return flags


# A line of the condensed log `kc session send -v` streams beside its own
# words: `[3m21s] [rate_limit] rejected`.
KC_LOG_LINE_RE = re.compile(r"\[\d[\dhms.]*\] \[")


def swallowed_nudge(result) -> bool:
    """Whether a resume send came back as the CLI's stopped-task bookkeeping
    instead of a model turn. A background task or sub-agent whose completion
    landed mid-turn dies with the session's process, and the first send that
    resumes the session is spent clearing it ("Continue from where you left
    off." → "No response requested.", or no assistant turn at all) — so the
    prompt never reached the model and has to be sent again."""
    text = (getattr(result, "result_text", "") or "").strip()
    return text in ("", "No response requested.")


def _transcript_path(cwd: Path | str, session_id: str | None) -> str | None:
    """The Claude Code transcript file for a session spawned with this cwd:
    ~/.claude/projects/<munged-cwd>/<session-id>.jsonl. The munge mirrors
    Claude Code's project-dir encoding: every non-alphanumeric path character
    becomes '-'. Recorded in state.json so a later session can research any
    agent's conversation without reverse-engineering this mapping."""
    if not session_id:
        return None
    munged = re.sub(r"[^A-Za-z0-9-]", "-", str(Path(cwd).resolve()))
    return str(Path.home() / ".claude" / "projects" / munged
               / f"{session_id}.jsonl")


def _orchestrator_record() -> dict | None:
    """The interactive session that launched this run (Claude Code exports
    its id to Bash children), so the run records and the labeller can tie
    the orchestrator's session to the stage. None when run by hand."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        return None
    return {"session": sid, "transcript": _transcript_path(Path.cwd(), sid)}


class SessionResult:
    """The bits of a driven turn the driver consumes downstream: the claude
    sessionId (for --resume across rounds and the transcript locator), the
    turn's final response text, and `error_text`, the text of a turn that
    failed, which kc writes no response file for and prints as an error. The
    texts are read ONLY for a limit's notice and a swallowed nudge: outcomes
    always come from verdict files."""

    def __init__(self) -> None:
        self.session_id: str | None = None
        self.result_text: str = ""
        self.error_text: str = ""
        self.is_error: bool = False


def _kc_session_id(name: str, cwd: Path) -> str | None:
    """The claude sessionId from the headless status snapshot. `sessionId` is
    empty until the turn's first stream event (the engine captures it from
    `system/init`), so it is polled *during* the send as well as read after
    it — a send that hangs once the turn is over still leaves a resumable
    conversation behind."""
    try:
        result = subprocess.run(
            ["kc", "session", "status", name, "--output=json"],
            cwd=str(cwd), capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        snapshot = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError):
        return None
    return snapshot.get("sessionId") or None


def _kc_send(name: str, prompt: str, cwd: Path, timeout: int,
             progress, tick=None) -> tuple[int, str]:
    """POST one turn to a headless session and consume its response to the
    terminal result (`kc session send` owns SSE reconnect). The condensed log
    (send's stderr under -v) streams to `progress`; the response text is
    returned so the caller can recognize the account's session-limit notice.
    `tick` is called once per loop iteration — at most a second apart — for
    whatever the caller wants to do while the turn runs; it never delays the
    deadline, which is re-checked immediately after it.

    Enforces `timeout`: on expiry it SIGINTs `kc session send`, which POSTs a
    worker interrupt so the turn is never stranded, then raises
    subprocess.TimeoutExpired (the caller's policy turns that into a bail)."""
    prompt_fd, prompt_path = tempfile.mkstemp(suffix=".prompt")
    resp_path = prompt_path + ".resp"
    try:
        with os.fdopen(prompt_fd, "w") as f:
            f.write(prompt)
        args = ["kc", "session", "send", name,
                "--prompt-file", prompt_path,
                "--response-file", resp_path, "-v"]
        proc = subprocess.Popen(
            args, cwd=str(cwd), text=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + timeout
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                ready, _, _ = select.select(
                    [proc.stderr], [], [], min(remaining, 1.0))
                if ready:
                    line = proc.stderr.readline()
                    if not line:
                        break  # stderr EOF — the send is finishing
                    if progress:
                        progress(line.rstrip("\n"))
                elif proc.poll() is not None:
                    break
                if tick:
                    tick()
            proc.wait(timeout=30)
            try:
                response_text = Path(resp_path).read_text()
            except OSError:
                response_text = ""
            return proc.returncode, response_text
        except subprocess.TimeoutExpired:
            proc.send_signal(signal.SIGINT)  # send POSTs an interrupt on SIGINT
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise
    finally:
        for p in (prompt_path, resp_path):
            try:
                os.unlink(p)
            except OSError:
                pass


# Opens the first prompt of every session run_kc_session starts (AIWF-102).
# A role is a headless session of its own, yet the managed CLAUDE.md has two
# wait rules — a session ends its turn on backgrounded work, a sub-agent
# waits in the foreground — and a role the driver "dispatches" matches both:
# a PilotApp code-writer that backgrounded a 4-minute gate (2026-10-23) could
# not tell which was its own, and hand-built a waiter. The cap is the one
# the Bash tool's own description gives, BASH_MAX_TIMEOUT_MS where the host
# sets it — an hour on KubeCoder, where the line said ten minutes until
# 0.10.44 and a UI suite waiting its turn behind another environment's run
# could outrun that. A resumed session already carries the line in its
# history, so a nudge or a reattach opens as given.
#
# Every role runs on the 5-minute cache (SPAWN_ENV), and a wait past it
# re-writes the session's whole context at its next call: in PilotApp's week
# of 2026-11-01 to 11-08, 208 misses, 108 of them code-writers waiting
# on their phase gate, which takes 5 to 10 minutes
# there, foreground or backgrounded alike (PilotAppSpecs
# research/cache-misses/findings.md).
# So a long command runs detached (long_run.py) and is waited on in chunks
# under the cache's lifetime, each return a cache read: the run-slice skill's
# `wait --for`, for a command.
LONG_RUN = long_run.LONG_RUN
HEADLESS_WAIT_LINE = f"""\
You run as a headless session of your own, not as a sub-agent. Your prompt
cache lives five minutes between calls, and the call after a longer wait
pays to write your whole context again. So a command that may run past
four minutes, however your instructions write it — a test suite, a wait on
a CI build or its deploy — is started detached and waited on in chunks:
`python3 {LONG_RUN} start --timeout <seconds> -- <command>`, the timeout
sized for it, with `sh -c '…'` around a pipeline or a `cd`. It prints a
`next:` line, a wait that returns within four minutes: run it with the
Bash tool's `timeout: 300000`, since at the tool's two-minute default the
call goes to the background. While that says
`running`, run the same line again at once, reading nothing in between;
`ended` brings the command's output and its exit. That line is the
waiter: never background such a command and end your turn on it,
never sleep, tail its log or build a waiter of your own. One wait a
message: the same `next:` line twice in one message waits no shorter and
pays for your context twice. A shorter command runs in the foreground under
`timeout(1)`, the Bash call's own `timeout` set past that limit, since a
call that outlasts the tool's goes to the background. The Bash tool shows
about 30,000 characters of a command's output and saves the rest to a file
you then read again: size a long output first, and take the part you need.
A `kc project test` its timeout
killed printed nothing: the newest log under /tmp/kc/project says how far
it got, and a run that ran no test, only waited, is run again, never
fixed.\
"""

# Closes every prompt run_kc_session sends: the timeout the
# send runs under, read from the `timeout` the caller passes, so the line
# can never say a number the call does not use. A role cannot plan around a
# stop it is never shown. A fresh session's one turn is the session; a
# resumed session — a nudge, a recovery, a reattach — is timed per turn, so
# its line says the turn, and carries no second sentence: the session read
# the first one when it started. The clock starts at the send, so time the
# session spent before a resume is not taken off the turn's.
TIMEOUT_LINE = ("This session is stopped {limit} after it starts. There is no "
                "hurry inside that limit: use the time the work needs.")
RESUMED_TIMEOUT_LINE = "This turn is stopped {limit} after it starts."


def duration_words(seconds: int) -> str:
    """A whole number of seconds in words — `7200` "2 hours", `1800` "30
    minutes", `5400` "1 hour 30 minutes" — for TIMEOUT_LINE. Seconds are
    said only where the duration has them."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{n} {unit}{'' if n == 1 else 's'}"
             for n, unit in ((hours, "hour"), (minutes, "minute"),
                             (secs, "second")) if n]
    return " ".join(parts) or "0 seconds"


def timeout_line(timeout: int, resumed: bool) -> str:
    """The line that closes a prompt sent under `timeout` seconds."""
    template = RESUMED_TIMEOUT_LINE if resumed else TIMEOUT_LINE
    return template.format(limit=duration_words(timeout))


def run_kc_session(
    prompt: str,
    cwd: str,
    timeout: int,
    agent: str | None = None,
    model: str | None = None,
    effort: str | None = None,
    resume_session: str | None = None,
    extra_env: dict[str, str] | None = None,
    flags: Sequence[str] | None = None,
    progress=None,
    on_session=None,
) -> tuple[int, SessionResult]:
    """Drive one headless kc session to completion; return (returncode,
    result). Maps each seam onto a kc verb:
      create-headless [--resume ID] [--agent ROLE] [--model M]
                      [--reasoning-effort E] --cwd CWD [-e NAME=VALUE ...]
                      [FLAG ...]                 → the assigned session name
      send NAME --prompt-file P --response-file R -v   (synchronous; SSE)
      status NAME --output=json                  → the claude sessionId
      end NAME                                    (idempotent; always)

    `agent` is the bare role (e.g. "code-writer"); it is dispatched namespaced
    (`dev:code-writer`) and resolves to the plugin's own definition wherever
    `cwd` sits. A falsy `agent` spawns with no agent at all.
    `flags` are claude flags kc passes through verbatim (`spawn_flags`).
    A fresh session's prompt opens with HEADLESS_WAIT_LINE and a blank line;
    a resumed session's opens as given. Every prompt closes with a blank
    line and the line saying `timeout` (`timeout_line`): the session's for a
    fresh one, the turn's for a resumed one.
    Raises subprocess.TimeoutExpired on timeout — the turn is interrupted
    and the session torn down before it propagates."""
    result = SessionResult()
    if not resume_session:
        prompt = f"{HEADLESS_WAIT_LINE}\n\n{prompt}"
    prompt = (f"{prompt.rstrip()}\n\n"
              f"{timeout_line(timeout, bool(resume_session))}\n")

    create_args = ["session", "create-headless", "--cwd", str(cwd)]
    if resume_session:
        create_args += ["--resume", resume_session]
    if agent:
        create_args += ["--agent", f"{AGENT_NAMESPACE}:{agent}"]
    if model:
        create_args += ["--model", model]
    if effort:
        create_args += ["--reasoning-effort", effort]
    for name, value in {**LAUNCH_ENV, **(extra_env or {})}.items():
        create_args += ["-e", f"{name}={value}"]
    create_args += list(flags or ())

    created = subprocess.run(
        ["kc", *create_args], cwd=str(cwd), capture_output=True, text=True)
    if created.returncode != 0:
        result.result_text = (created.stderr or created.stdout).strip()
        result.is_error = True
        return created.returncode or 1, result
    session_name = (created.stdout.strip().splitlines() or [""])[-1].strip()
    if not session_name:
        result.result_text = "kc session create-headless printed no session name"
        result.is_error = True
        return 1, result

    # The session id is learned while the turn runs, not after it: a send
    # that hangs once the model is done still has to leave a resumable
    # conversation on record, and `on_session` is what records it.
    reported: list[str] = []
    next_poll = [0.0]

    def poll_session_id() -> None:
        if reported or time.monotonic() < next_poll[0]:
            return
        next_poll[0] = time.monotonic() + SESSION_ID_POLL
        sid = _kc_session_id(session_name, Path(cwd))
        if not sid:
            return
        reported.append(sid)
        result.session_id = sid
        if on_session:
            on_session(sid)

    # kc's own words, after the last line of the condensed log: a failed
    # turn's text.
    said: list[str] = []

    def listen(line: str) -> None:
        if KC_LOG_LINE_RE.match(line):
            said.clear()
        else:
            said.append(line)
        if progress:
            progress(line)

    try:
        returncode, response_text = _kc_send(
            session_name, prompt, Path(cwd), timeout, listen,
            tick=poll_session_id)
        result.result_text = response_text
        if returncode != 0:
            result.error_text = "\n".join(said).strip()
        # The post-send read is the final word — an engine that re-minted the
        # conversation mid-turn ends on an id nobody has been told about yet.
        final = _kc_session_id(session_name, Path(cwd))
        if final:
            result.session_id = final
        if on_session and result.session_id \
                and result.session_id not in reported:
            on_session(result.session_id)
        result.is_error = returncode != 0
        return returncode, result
    finally:
        # Best-effort teardown: never let cleanup hang the driver or mask the
        # exception that is propagating (e.g. a timeout).
        try:
            subprocess.run(
                ["kc", "session", "end", session_name],
                cwd=str(cwd), capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
