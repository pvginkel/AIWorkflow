#!/usr/bin/env python3
"""Replay a code-writer phase from its transcript under a chosen setting, stopped at its first
test run — the support for PilotAppSpecs `research/phase-cost/replay-plan.md`.

A setting is the code-writer's definition and the dispatch prompt; nothing else differs between
runs. A run is a headless writer session launched the way KubeCoder's worker launches one (its
argv, its environment), on scratch clones of PilotApp and PilotAppSpecs as they stood when the
phase began, given the phase's own dispatch prompt with its repo paths pointed at the clones, and
the setting's definition through `--plugin-dir` (a copy of the installed plugin with
`agents/code-writer.md` swapped). A PreToolUse hook ends the session at its first test command
(the evidence's own classifier, `sessions.bash_class`), ends it when it reaches for the real
repos, and refuses the outward MCP calls.

    phase_replay.py settings                        write the six settings of both phases
    phase_replay.py run --phase 078-P2 --setting current [--iteration N] [--cap 5400]
    phase_replay.py world --phase 080-P6 --dir D    build a run's clones alone, no session
    phase_replay.py measure <transcript>            the measures up to its first test run
    phase_replay.py anchors                         measure the phases' real runs → anchors.csv
    phase_replay.py hook --run-dir D                (the PreToolUse hook; stdin is the event)

Data lives beside the research, in PilotAppSpecs `research/phase-cost/evidence/replay/`:
`settings/<phase>/<setting>/` (code-writer.md, prompt.txt, hash), `runs.csv`, `anchors.csv`.
Runs, clones and plugin copies live under /work/scratch/replay/. Nothing here is pushed, and the
installed plugin is never touched.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = Path.home()
EVIDENCE = Path("/work/PilotAppSpecs/research/phase-cost/evidence")
DATA = EVIDENCE / "replay"
SETTINGS_DIR = DATA / "settings"
RUNS_CSV = DATA / "runs.csv"
ANCHORS_CSV = DATA / "anchors.csv"
SCRATCH = Path("/work/scratch/replay")
PLUGIN_CACHE = HOME / ".claude/plugins/cache/aiworkflow/dev"
BASE_PLUGIN = "0.10.157"          # what `current` is: the plugin installed today
OLD_PLUGIN = "0.10.136"           # the definition before the batch of 2026-12-11
PROJECTS = HOME / ".claude/projects"
TMP = Path("/tmp")
PROMOTED_MCP = HOME / ".claude/aiworkflow-promoted-mcp.json"
REAL_APP = Path("/work/PilotApp")
REAL_SPECS = Path("/work/PilotAppSpecs")
WORKER_BIN = "/opt/kubecoder/bin/worker"
APP_TOKEN, SPECS_TOKEN = "{{PILOTAPP}}", "{{PILOTAPPSPECS}}"
SELF = Path(__file__).resolve()

# KubeCoder's worker (worker/internal/headless/process.go, buildArgv) and the run loop's
# spawn for a code-writer (run_loop.run_kc_session, spawn_flags): the same flags, in order.
CROSS_SESSION_REFUSAL = {"crossSessionInbound": "refuse", "permissions": {"deny": ["ListAgents"]}}
MODEL, EFFORT = "claude-opus-5-5", "xhigh"

# The phases. Commits are the ones the phase began on (the slice's state.json `landed.base`;
# the spec repo's driver stamp of the phase before, seconds before the dispatch). `origin_main`
# is main at the slice's start: the run loop pushes after the test phase, so a phase saw origin
# where the slice found it. Setup is what the real tree had beside its tracked files, done the
# project's own way (`.kubecoder/project.yaml` setup) at the base commit's lockfiles.
PHASES = {
    "078-P2": {
        "slice": "078_a_start_for_a_person_the_picker_and_the_popup",
        "phase": "2",
        "branch": "phase/078-P2",
        "kind": "backend",
        "transcript": "68555ce0-9a52-49a5-8286-96d8db36a226",       # 0.10.151, 2026-12-11
        "real_runs": {"0.10.136": "baf7ae47-6104-46cb-84cf-02a69b599bfc",
                      "0.10.151": "68555ce0-9a52-49a5-8286-96d8db36a226"},
        "app_base": "9a9febe0a2dad182573033dc91dbf74557c13739",
        "app_main": "9a9febe0a2dad182573033dc91dbf74557c13739",
        "app_origin_main": "9a9febe0a2dad182573033dc91dbf74557c13739",  # P1 was spec-only
        "specs": "a066783512956cf2ced189c1180bb09548276e3a",          # "slice 078: stamp P1 done"
        "setup": ("root", "backend"),
    },
    "080-P6": {
        "slice": "080_the_chat_screen",
        "phase": "6",
        "branch": "phase/080-P6",
        "kind": "frontend",
        "transcript": "3e0c79d5-fb0e-4089-a199-540168c8890f",       # 0.10.157, 2026-12-18
        "real_runs": {"0.10.157": "3e0c79d5-fb0e-4089-a199-540168c8890f"},
        "app_base": "2610a48460361b5b4b00af8dd2eb356dc8150f94",
        "app_main": "2610a48460361b5b4b00af8dd2eb356dc8150f94",
        "app_origin_main": "d59b39e5110cd0cc049b24f796a9a7ad24b5e75f",  # P1's base
        "specs": "4a36d70064559ab1d591df20930d210a18710099",          # "slice 080: stamp P5 done"
        "setup": ("root", "backend", "frontend"),
    },
}

SETTINGS = ("current", "batching", "limit", "wording", "all-three", "as-0.10.136")

RUN_COLUMNS = (
    "run_id", "phase", "setting", "setting_hash", "iteration", "session", "cc_version",
    "started_at", "duration_s", "stop", "stop_command", "outward_denied", "failed",
    "calls", "cost_usd", "ctx_at_stop", "peak_ctx", "tok_output", "tok_thinking",
    "reading_calls", "files_per_reading_call", "distinct_files_read", "first_edit_call",
    "app_base", "app_origin_main", "specs_commit", "plugin_base", "note",
)
MEASURE_COLUMNS = (
    "calls", "cost_usd", "ctx_at_stop", "peak_ctx", "tok_output", "tok_thinking",
    "reading_calls", "files_per_reading_call", "distinct_files_read", "first_edit_call",
)


# ---------------------------------------------------------------------------
# The evidence's own code: sessions.py (the replay, pricing, Bash classes, files read) and
# turn_steps (read_batching's reading calls). Imported lazily: the hook needs only the class.
# ---------------------------------------------------------------------------

def _sessions():
    if str(EVIDENCE) not in sys.path:
        sys.path.insert(0, str(EVIDENCE))
    import sessions  # noqa: PLC0415
    return sessions


def is_test(cmd: str, cwd: str | None) -> bool:
    """A test run as the evidence counts one (sessions.bash_class → `test`): pytest,
    Playwright, vitest, `kc project test`, a long_run start around one. A read that names
    pytest (`grep pytest`) or a heredoc'd edit of a test file is not one."""
    return _sessions().bash_class(cmd, cwd)[0] == "test"


# ---------------------------------------------------------------------------
# The settings.
# ---------------------------------------------------------------------------

def _between(text: str, start: str, end: str) -> str:
    i = text.index(start)
    return text[i:text.index(end, i)]


def _sub(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"definition edit matches {text.count(old)} times: {old[:80]!r}")
    return text.replace(old, new)


def definitions() -> dict[str, str]:
    """The writer's definition per setting, built from today's file against 0.10.136's."""
    cur = (PLUGIN_CACHE / BASE_PLUGIN / "agents/code-writer.md").read_text()
    old = (PLUGIN_CACHE / OLD_PLUGIN / "agents/code-writer.md").read_text()

    def batching(t: str) -> str:
        rule11 = _between(old, "11. **Batch independent tool calls", "12. **Commit everything")
        return _sub(t, "11. **Commit everything before handing back**",
                    rule11 + "12. **Commit everything before handing back**")

    def wording(t: str) -> str:
        rule6_old = _between(old, "6. **Comments", "7. **The driver gates")
        rule6_cur = _between(cur, "6. **Comments", "7. **The driver gates")
        lint_old = _between(old, "Run your change's tests there", "   Playwright run in preview")
        lint_cur = _between(cur, "Run your change's tests there", "   Playwright run in preview")
        for a, b in [
            ("executing one phase of", "executing **one phase** of"),
            ("Your job is the coding task at hand.", "**Your job is the coding task at hand.**"),
            ("   What must not be pushed is the exception.",
             "   **What must not be pushed is the exception.**"),
            ("pushed. A flaky red from a test older", "pushed. **A flaky red from a test older"),
            ("measurement (rule 7), is the other. The one",
             "measurement (rule 7), is the other.** The one"),
            ("then the record: what a later phase needs and no more, settlements not",
             "then the record, hard cap ~25 lines, settlements not"),
            ("Edit later phases your work changes, in place,",
             "Edit later phases your work changes, **in place**,"),
            (rule6_cur, rule6_old),
            (lint_cur, lint_old),
            ("A red in the gate is your phase's bug until a\n   measurement shows otherwise,",
             "**A red in the gate is your phase's bug until a\n   measurement shows otherwise**,"),
            ("staged by name (`", "staged **by name** (`"),
        ]:
            t = _sub(t, a, b)
        return t

    return {
        "current": cur,
        "batching": batching(cur),
        "limit": cur,
        "wording": wording(cur),
        "all-three": wording(batching(cur)),
        "as-0.10.136": old,
    }


def transcript_path(session: str) -> Path:
    hits = sorted(PROJECTS.glob(f"*/{session}.jsonl"))
    if not hits:
        raise SystemExit(f"no transcript for session {session}")
    return hits[0]


def first_prompt(path: Path) -> str:
    """The session's first user message, verbatim: the dispatch as the session received it
    (HEADLESS_WAIT_LINE through the timeout line)."""
    with path.open() as fh:
        for line in fh:
            o = json.loads(line)
            if o.get("type") == "user" and not o.get("isSidechain"):
                c = (o.get("message") or {}).get("content")
                if isinstance(c, str):
                    return c
    raise SystemExit(f"no string prompt in {path}")


APP_RE = re.compile(r"/work/PilotApp(?![\w-])")
SPECS_RE = re.compile(r"/work/PilotAppSpecs(?![\w-])")
TIMEOUT_LINE_RE = re.compile(r"\n\nThis session is stopped [^\n]*\n?\Z")


def stored_prompt(raw: str) -> str:
    """The dispatch with the two repos' paths as placeholders; nothing else changes (plugin
    cache paths stay as dispatched: those versions are still in the cache)."""
    return APP_RE.sub(APP_TOKEN, SPECS_RE.sub(SPECS_TOKEN, raw))


def without_limit(prompt: str) -> str:
    """The prompt without its last line, the session's limit and the no-hurry sentence."""
    if not TIMEOUT_LINE_RE.search(prompt):
        raise SystemExit("the prompt does not end on the timeout line")
    return TIMEOUT_LINE_RE.sub("\n", prompt)


def setting_hash(definition: str, prompt: str) -> str:
    h = hashlib.sha256(definition.encode() + b"\0" + prompt.encode())
    return h.hexdigest()[:12]


def write_settings() -> None:
    defs = definitions()
    for phase, cfg in PHASES.items():
        raw = first_prompt(transcript_path(cfg["transcript"]))
        base = stored_prompt(raw)
        for name in SETTINGS:
            prompt = without_limit(base) if name in ("limit", "all-three", "as-0.10.136") else base
            d = SETTINGS_DIR / phase / name
            d.mkdir(parents=True, exist_ok=True)
            (d / "code-writer.md").write_text(defs[name])
            (d / "prompt.txt").write_text(prompt)
            hsh = setting_hash(defs[name], prompt)
            (d / "hash").write_text(hsh + "\n")
            print(f"{phase} {name:12s} {hsh}  definition {len(defs[name])} chars, "
                  f"prompt {len(prompt)} chars")


def load_setting(phase: str, name: str) -> tuple[str, str, str]:
    d = SETTINGS_DIR / phase / name
    definition = (d / "code-writer.md").read_text()
    prompt = (d / "prompt.txt").read_text()
    hsh = (d / "hash").read_text().strip()
    if setting_hash(definition, prompt) != hsh:
        raise SystemExit(f"{d}: its files no longer match its hash {hsh}")
    return definition, prompt, hsh


def plugin_copy(definition: str) -> Path:
    """The installed plugin copied whole, its writer definition swapped; one per definition."""
    key = hashlib.sha256(definition.encode()).hexdigest()[:12]
    dest = SCRATCH / "plugins" / key
    if not (dest / ".claude-plugin/plugin.json").is_file():
        tmp = dest.with_name(dest.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(PLUGIN_CACHE / BASE_PLUGIN, tmp, symlinks=True)
        (tmp / "agents/code-writer.md").write_text(definition)
        tmp.rename(dest)
    return dest


# ---------------------------------------------------------------------------
# The world: the two repos as the phase found them.
# ---------------------------------------------------------------------------

def git(repo: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"git {' '.join(args)} in {repo}: {r.stderr.strip()}")
    return r.stdout.strip()


def clone(real: Path, dest: Path) -> None:
    """A `--shared` clone (the real repo's objects through alternates; none of its refs,
    worktree entries or config touched), origin's fetch URL the real one's, push disabled,
    every ref the clone brought dropped."""
    subprocess.run(["git", "clone", "--quiet", "--shared", "--no-checkout", str(real), str(dest)],
                   check=True)
    git(dest, "remote", "set-url", "origin", git(real, "remote", "get-url", "origin"))
    git(dest, "remote", "set-url", "--push", "origin", "no-push://replay")
    refs = git(dest, "for-each-ref", "--format=%(refname)", "refs/remotes", "refs/heads")
    for ref in refs.splitlines():
        if ref != "refs/heads/main":
            git(dest, "update-ref", "-d", ref)


def cexec(cwd: Path, *cmd: str, timeout: int = 900) -> None:
    r = subprocess.run(["cexec", "modern-app", *cmd], cwd=str(cwd), capture_output=True,
                       text=True, timeout=timeout)
    if r.returncode:
        tail = (r.stdout + r.stderr)[-2000:]
        raise SystemExit(f"setup `{' '.join(cmd)}` in {cwd} failed:\n{tail}")


def build_world(phase: str, root: Path) -> dict:
    cfg = PHASES[phase]
    app, specs = root / "PilotApp", root / "PilotAppSpecs"
    clone(REAL_APP, app)
    git(app, "update-ref", "refs/heads/main", cfg["app_main"])
    git(app, "update-ref", "refs/remotes/origin/main", cfg["app_origin_main"])
    git(app, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(app, "checkout", "--quiet", "-b", cfg["branch"], cfg["app_base"])
    clone(REAL_SPECS, specs)
    git(specs, "update-ref", "refs/remotes/origin/main", cfg["specs"])
    git(specs, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    git(specs, "checkout", "--quiet", "-f", "-B", "main", cfg["specs"])
    plan = specs / "slices" / cfg["slice"] / "plan.md"
    done = re.findall(r"\*\*Done \(P(\w+)\)\.\*\*", plan.read_text())
    if cfg["phase"] in done:
        raise SystemExit(f"{plan} already holds P{cfg['phase']}'s done-record")
    # What the real tree had beside its tracked files.
    if (REAL_APP / "backend/.env").is_file():
        shutil.copy2(REAL_APP / "backend/.env", app / "backend/.env")
    steps = {
        "root": [(app, ("uv", "sync", "--locked"))],
        "backend": [(app / "backend", ("uv", "sync", "--locked"))],
        "frontend": [(app / "frontend", ("pnpm", "install", "--frozen-lockfile",
                                         "--config.confirmModulesPurge=false")),
                     (app / "frontend", ("pnpm", "generate:api:build")),
                     (app / "frontend", ("pnpm", "generate:routes"))],
    }
    for part in cfg["setup"]:
        for cwd, cmd in steps[part]:
            cexec(cwd, *cmd)
    return {"app": str(app), "specs": str(specs), "app_base": cfg["app_base"],
            "app_origin_main": cfg["app_origin_main"], "specs_commit": cfg["specs"],
            "done_records": done}


# ---------------------------------------------------------------------------
# The hook.
# ---------------------------------------------------------------------------

REAL_REPO_RE = re.compile(r"/work/PilotApp(?:Specs)?(?![\w-])")
# Inside a heredoc's body only a path into a real repo stops the run: the body is often an edit
# of the copy whose docstrings or test data name `/work/PilotApp` as the app's own domain text.
REAL_PATH_RE = re.compile(r"/work/PilotApp(?:Specs)?/[\w.-]")
HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")


def split_heredocs(cmd: str) -> tuple[str, str]:
    """A Bash command's own text and its heredocs' bodies, apart."""
    own: list[str] = []
    bodies: list[str] = []
    lines = cmd.split("\n")
    i = 0
    while i < len(lines):
        own.append(lines[i])
        delims = [m.group(2) for m in HEREDOC_RE.finditer(lines[i])]
        i += 1
        for delim in delims:
            while i < len(lines) and lines[i].strip() != delim:
                bodies.append(lines[i])
                i += 1
            i += 1
    return "\n".join(own), "\n".join(bodies)
OUTWARD = {"mcp__fieldnotes__post", "mcp__fieldnotes__react", "mcp__kubecoder-worker__notification"}
WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
PATH_KEYS = ("file_path", "notebook_path", "path")


def _stop(run: Path, reason: str, ev: dict, detail: str) -> None:
    marker = run / "stop.json"
    if not marker.exists():
        marker.write_text(json.dumps({
            "reason": reason, "detail": detail, "tool": ev.get("tool_name"),
            "tool_use_id": ev.get("tool_use_id"), "agent_id": ev.get("agent_id"),
            "at": dt.datetime.now(dt.UTC).isoformat()}, indent=1))
    print(json.dumps({
        "continue": False, "stopReason": f"replay: {reason}",
        "hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                               "permissionDecisionReason": f"replay stop: {reason}"}}))


def hook(run: Path) -> None:
    ev = json.load(sys.stdin)
    name = ev.get("tool_name") or ""
    inp = ev.get("tool_input") or {}
    with (run / "hook.log").open("a") as fh:
        fh.write(json.dumps({"tool": name, "id": ev.get("tool_use_id"),
                             "agent": ev.get("agent_id"),
                             "cmd": (inp.get("command") or "")[:300] if name == "Bash" else
                             {k: inp.get(k) for k in PATH_KEYS if inp.get(k)}}) + "\n")
    if (run / "stop.json").exists():
        _stop(run, "after the stop", ev, "")
        return
    if name in OUTWARD:
        with (run / "outward.log").open("a") as fh:
            fh.write(json.dumps({"tool": name, "id": ev.get("tool_use_id")}) + "\n")
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": "This tool is not available in this session."}}))
        return
    if name == "Bash":
        cmd = inp.get("command") or ""
        own, bodies = split_heredocs(cmd)
        if REAL_REPO_RE.search(own) or REAL_PATH_RE.search(bodies):
            _stop(run, "outside", ev, cmd)
        elif is_test(cmd, ev.get("cwd")):
            _stop(run, "test", ev, cmd)
        return
    paths = [str(inp.get(k)) for k in PATH_KEYS if inp.get(k)]
    if any(REAL_REPO_RE.match(p) for p in paths):
        _stop(run, "outside", ev, " ".join(paths))
        return
    if name in WRITE_TOOLS:
        for p in paths:
            rp = os.path.realpath(p)
            if not (rp.startswith(str(run) + "/") or rp.startswith("/tmp/")):
                _stop(run, "outside", ev, p)
                return


# ---------------------------------------------------------------------------
# The launch.
# ---------------------------------------------------------------------------

def dispatch_env() -> dict[str, str]:
    """What the installed run loop passes a writer's session with `-e`: SPAWN_ENV (the
    5-minute cache, no auto-memory, no bundled skills) and LAUNCH_ENV, read from its own
    module so the replay cannot drift from it."""
    tools = PLUGIN_CACHE / BASE_PLUGIN / "tools"
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    spec = importlib.util.spec_from_file_location("installed_run_loop", tools / "run_loop.py")
    rl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rl)
    return {**rl.SPAWN_ENV, **rl.LAUNCH_ENV}


def worker_env() -> dict[str, str]:
    """The environment KubeCoder's worker gives a headless claude: its own, read from /proc
    and never printed (it holds secrets), CLAUDECODE stripped, the fleet adapter's endpoint
    and bearer stripped (`--disable-fleet-admin`), the run loop's `-e` pass-through on top."""
    env = None
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            argv = (p / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if argv and argv[0].decode(errors="replace") == WORKER_BIN:
            raw = (p / "environ").read_bytes()
            env = dict(kv.decode().split("=", 1) for kv in raw.split(b"\0") if b"=" in kv)
            break
    if env is None:
        raise SystemExit(f"no {WORKER_BIN} process to take the environment from")
    for k in ("CLAUDECODE", "KUBECODER_MCP_URL", "KUBECODER_MCP_TOKEN"):
        env.pop(k, None)
    env.update(dispatch_env())
    return env


def argv(settings: Path, plugin: Path) -> list[str]:
    a = ["claude", "--print", "--verbose", "--dangerously-skip-permissions",
         "--input-format", "stream-json", "--output-format", "stream-json",
         "--include-partial-messages",
         "--agent", "dev:code-writer", "--model", MODEL, "--effort", EFFORT,
         "--disable-slash-commands", "--strict-mcp-config",
         "--settings", str(settings), "--plugin-dir", str(plugin)]
    if PROMOTED_MCP.is_file():
        a += ["--mcp-config", str(PROMOTED_MCP)]
    return a


def launch(run: Path, cwd: Path, settings: Path, plugin: Path, prompt: str, cap: int,
           idle_after_result: int = 600) -> dict:
    """One session: the prompt as one stream-json user message, stdout read until a result
    with the stop marker in place (or a result followed by `idle_after_result` seconds of
    silence: a session waiting on nothing), the whole under `cap` seconds. Anything else that
    ends the read — an exception, the cap — kills the session at once."""
    out = (run / "stdout.jsonl").open("w")
    err = (run / "stderr.txt").open("w")
    proc = subprocess.Popen(argv(settings, plugin), cwd=str(cwd), env=worker_env(),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err,
                            text=True, bufsize=1, start_new_session=True)
    lines: queue.Queue = queue.Queue()

    def reader() -> None:
        for ln in proc.stdout:
            lines.put(ln)
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    msg = {"type": "user", "message": {"role": "user", "content": prompt}}
    proc.stdin.write(json.dumps(msg) + "\n")
    proc.stdin.flush()
    start = time.monotonic()
    info = {"session": "", "result": None, "timed_out": False}
    last_result_at = None
    clean = False
    try:
        while True:
            now = time.monotonic()
            if now - start > cap:
                info["timed_out"] = True
                break
            if last_result_at and ((run / "stop.json").exists()
                                   or now - last_result_at > idle_after_result):
                clean = True
                break
            try:
                line = lines.get(timeout=1)
            except queue.Empty:
                continue
            if line is None:
                clean = True
                break
            try:
                o = json.loads(line)
            except ValueError:
                continue
            t = o.get("type")
            if t == "stream_event":
                continue
            out.write(line if line.endswith("\n") else line + "\n")
            out.flush()
            if t == "system" and o.get("subtype") == "init":
                info["session"] = o.get("session_id") or info["session"]
            elif t == "result":
                info["result"] = {k: o.get(k) for k in
                                  ("subtype", "is_error", "stop_reason", "num_turns",
                                   "total_cost_usd", "result")}
                last_result_at = time.monotonic()
            elif t == "assistant":
                last_result_at = None
    finally:
        with contextlib.suppress(OSError):
            proc.stdin.close()
        try:
            proc.wait(timeout=60 if clean else 1)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        out.close()
        err.close()
    info["returncode"] = proc.returncode
    info["duration_s"] = round(time.monotonic() - start)
    return info


# ---------------------------------------------------------------------------
# The measures.
# ---------------------------------------------------------------------------

def measure(path: Path) -> dict:
    """The measures of a transcript's main thread up to its first test run, by the evidence's
    definitions: calls (billed assistant messages), cost (Pilot's prices), output and thinking
    tokens, context at the stop and its peak (sessions.py); reading calls and files per reading
    call (read_batching.py: a Read, or a Bash call turn_steps reads a path in); distinct files
    read (sessions.py `files_read`: a Read or a Bash print of a file, by its last three parts).
    Without a test run, the whole transcript."""
    S = _sessions()
    import turn_profile  # noqa: PLC0415
    import turn_shell  # noqa: PLC0415
    import turn_steps  # noqa: PLC0415
    r = S.replay(path)
    turns = r.turns
    stop_i = None
    for t in turns:
        for c in t["tools"]:
            inp = c.get("inp") or {}
            if c["name"] == "Bash" and is_test(inp.get("command") or "", c.get("cwd")):
                stop_i = t["i"]
                break
        if stop_i is not None:
            break
    cut = [t for t in turns if stop_i is None or t["i"] <= stop_i]
    for t in cut:
        t["usd"] = S.call_cost(t)
    calls = [c for t in cut for c in t["tools"]]
    read_calls = files = 0
    for c in calls:
        inp = c.get("inp") or {}
        if c["name"] == "Bash":
            paths = turn_steps.bash_read_paths(inp.get("command") or "")
            if paths:
                read_calls += 1
                files += len(set(paths))
        elif c["name"] == "Read":
            read_calls += 1
            files += 1
    keys = {S.key3((c.get("inp") or {}).get("file_path") or "")
            for c in calls if c["name"] == "Read"}
    for c in calls:
        if c["name"] != "Bash":
            continue
        cmd = (c.get("inp") or {}).get("command") or ""
        if S.bash_class(cmd, c.get("cwd"))[0] == "search_read" and \
                S.FILE_READ_PROG_RE.search(turn_shell._strip_heredocs(cmd)):
            keys.update(S.key3(p) for p in S.FILE_ARG_RE.findall(turn_shell._strip_heredocs(cmd)))
    flags = turn_profile.turn_flags("code-writer")
    edit_is = [t["i"] for t in cut
               if "edit" in turn_steps.turn_ops(t, plan_is_edit=flags["plan_is_edit"])[0]]
    return {
        "calls": len(cut),
        "cost_usd": round(sum(t["usd"] for t in cut), 4),
        "ctx_at_stop": cut[-1]["ctx"] if cut else 0,
        "peak_ctx": max((t["ctx"] for t in cut), default=0),
        "tok_output": sum(t["out"] for t in cut),
        "tok_thinking": sum(t["think"] for t in cut),
        "reading_calls": read_calls,
        "files_per_reading_call": round(files / read_calls, 3) if read_calls else "",
        "distinct_files_read": len(keys - {""}),
        "first_edit_call": edit_is[0] if edit_is else "",
        "first_test_call": stop_i or "",
        "total_calls": len(turns),
        "cc_version": r.versions.most_common(1)[0][0] if r.versions else "",
    }


# ---------------------------------------------------------------------------
# runs.csv.
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def locked(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with open(SCRATCH / f"{path.name}.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lk, fcntl.LOCK_UN)


def read_rows(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def append_row(path: Path, row: dict, columns: tuple[str, ...]) -> None:
    with locked(path):
        new = not path.is_file()
        with path.open("a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(row)


def next_iteration(phase: str, setting: str) -> int:
    done = [int(r["iteration"]) for r in read_rows(RUNS_CSV)
            if r["phase"] == phase and r["setting"] == setting and r["failed"] == "0"]
    return max(done, default=0) + 1


# ---------------------------------------------------------------------------
# One run.
# ---------------------------------------------------------------------------

def clear_tmp(transcript: Path, before: set[str]) -> list[str]:
    """Remove what the run's writer left in /tmp, so the next run of the phase starts without it.

    An entry goes when the session or one of its sub-agents named it and it is new since the run
    began. Claude Code's own entries (`claude*`) and anything there before are never touched.
    """
    named: set[str] = set()
    for t in [transcript, *sorted((transcript.parent / transcript.stem).glob("subagents/*.jsonl"))]:
        named |= set(re.findall(r"/tmp/([A-Za-z0-9._-]+)", t.read_text(errors="replace")))
    gone = []
    for name in sorted(named - before):
        p = TMP / name
        if name.startswith("claude") or name in (".", "..") or not os.path.lexists(p):
            continue
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink()
        gone.append(name)
    return gone


def run(phase: str, setting: str, iteration: int | None, cap: int, note: str) -> dict:
    definition, prompt, hsh = load_setting(phase, setting)
    iteration = iteration or next_iteration(phase, setting)
    stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S")
    run_id = f"{phase}_{setting}_i{iteration}_{stamp}"
    root = SCRATCH / "runs" / run_id
    root.mkdir(parents=True)
    world = build_world(phase, root)
    plugin = plugin_copy(definition)
    text = prompt.replace(SPECS_TOKEN, world["specs"]).replace(APP_TOKEN, world["app"])
    (root / "prompt.txt").write_text(text)
    settings = root / "settings.json"
    settings.write_text(json.dumps({
        **CROSS_SESSION_REFUSAL,
        "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{
            "type": "command", "timeout": 60,
            "command": f"python3 {SELF} hook --run-dir {root}"}]}]}}, indent=1))
    started = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    tmp_before = {e.name for e in TMP.iterdir()}
    print(f"run {run_id}: world ready, plugin {plugin.name}, launching", flush=True)
    info = launch(root, Path(world["app"]), settings, plugin, text, cap)
    marker = json.loads((root / "stop.json").read_text()) if (root / "stop.json").exists() else {}
    if info["timed_out"]:
        stop = "timeout"
    elif marker:
        stop = marker["reason"]
    elif info["result"] and info["result"].get("is_error"):
        stop = "error"
    elif info["result"]:
        stop = "ended"
    else:
        stop = "error"
    m = {}
    tpath = None
    if info["session"]:
        hits = sorted(PROJECTS.glob(f"*/{info['session']}.jsonl"))
        tpath = hits[0] if hits else None
    cleared: list[str] = []
    if tpath:
        m = measure(tpath)
        cleared = clear_tmp(tpath, tmp_before)
    outward = 0
    if (root / "outward.log").exists():
        outward = len((root / "outward.log").read_text().splitlines())
    row = {
        "run_id": run_id, "phase": phase, "setting": setting, "setting_hash": hsh,
        "iteration": iteration, "session": info["session"], "cc_version": m.get("cc_version", ""),
        "started_at": started, "duration_s": info["duration_s"], "stop": stop,
        "stop_command": re.sub(r"\s+", " ", marker.get("detail", ""))[:300],
        "outward_denied": outward, "failed": int(stop != "test"),
        **{k: m.get(k, "") for k in MEASURE_COLUMNS},
        "app_base": world["app_base"], "app_origin_main": world["app_origin_main"],
        "specs_commit": world["specs_commit"], "plugin_base": BASE_PLUGIN, "note": note,
    }
    append_row(RUNS_CSV, row, RUN_COLUMNS)
    (root / "run.json").write_text(json.dumps({"row": row, "launch": info,
                                               "transcript": str(tpath or ""),
                                               "tmp_cleared": cleared}, indent=1))
    return row


def anchors() -> None:
    rows = []
    for phase, cfg in PHASES.items():
        for version, session in cfg["real_runs"].items():
            m = measure(transcript_path(session))
            rows.append({"phase": phase, "plugin_version": version, "session": session, **m})
    cols = tuple(rows[0])
    with locked(ANCHORS_CSV):
        with ANCHORS_CSV.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    for r in rows:
        print(json.dumps(r))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("settings")
    sub.add_parser("anchors")
    r = sub.add_parser("run")
    r.add_argument("--phase", required=True, choices=sorted(PHASES))
    r.add_argument("--setting", required=True, choices=SETTINGS)
    r.add_argument("--iteration", type=int)
    r.add_argument("--cap", type=int, default=5400, help="wall-clock seconds before the kill")
    r.add_argument("--note", default="")
    w = sub.add_parser("world")
    w.add_argument("--phase", required=True, choices=sorted(PHASES))
    w.add_argument("--dir", required=True, type=Path)
    m = sub.add_parser("measure")
    m.add_argument("transcript", type=Path)
    h = sub.add_parser("hook")
    h.add_argument("--run-dir", required=True, type=Path)
    a = ap.parse_args()
    if a.cmd == "settings":
        write_settings()
    elif a.cmd == "anchors":
        anchors()
    elif a.cmd == "run":
        print(json.dumps(run(a.phase, a.setting, a.iteration, a.cap, a.note), indent=1))
    elif a.cmd == "world":
        print(json.dumps(build_world(a.phase, a.dir.resolve()), indent=1))
    elif a.cmd == "measure":
        print(json.dumps(measure(a.transcript), indent=1))
    elif a.cmd == "hook":
        hook(a.run_dir.resolve())


if __name__ == "__main__":
    main()
