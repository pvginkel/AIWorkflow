#!/usr/bin/env python3
"""What `kc` says of the environment a loop runs in, held against what the repos it
works in need: a repo's components, the checkouts, the tool containers and the services
the pod runs, and those it lost or that were killed for memory while a gate ran.

The configs are read by a line scan, never as YAML. Stdlib only.
"""

import json
import re
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from close_out_text import _join, _prose
from loop_basics import _log_from, _read_text
from loop_errors import Bailout

# A run-start `kc project setup`, per repo (`_setup_targets`): an install
# still going after 15 minutes is hung, and the run goes on without it.
SETUP_TIMEOUT = 900


def load_project_dirs(cwd: Path) -> dict[str, Path]:
    """The valid component set + each component's *effective* cwd, from the
    target repo's `.kubecoder/project.yaml` via `kc project list
    --output=json`. The JSON is a bare array of {name, cwd, description} in
    manifest order; `cwd` is absolute and already resolved."""
    result = subprocess.run(
        ["kc", "project", "list", "--output=json"],
        cwd=str(cwd), capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise Bailout(
            "protocol_failure",
            details="`kc project list --output=json` failed "
                    f"(rc={result.returncode}): "
                    f"{(result.stderr or result.stdout).strip()}",
        )
    try:
        entries = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError) as e:
        raise Bailout(
            "protocol_failure",
            details=f"`kc project list --output=json` emitted invalid JSON: {e}",
        ) from None
    return {e["name"]: Path(e["cwd"]) for e in entries}


# ---------------------------------------------------------------------------
# Tool containers — a manifest's `cexec <tool>` against the pod's sidecars
# (AIWF-24). A Target repo's `kc project` statements run in the sidecars
# *this* environment declares, and a repo planned from another environment
# may call one it lacks: FieldnotesApp slice 001's P6 gated FieldnotesDeploy
# from the AIWorkflow environment, which has no `aac-tools`, and the
# code-writer spent ten minutes before it handed back `blocked` — on a fix
# (a config.yaml line and `kc env restart`) that ends the very session that
# would resume the run. So it is the operator's, asked before any dispatch.
# ---------------------------------------------------------------------------

# A `cexec <tool>` call in a manifest line. The tool name starts with a
# letter or digit, so a flag (`cexec --help`) is never read as one.
CEXEC_CALL_RE = re.compile(r"\bcexec\s+([A-Za-z0-9][A-Za-z0-9_.-]*)")
# The token before a `cexec` that makes it a guarded probe, not a call the
# statement needs: `! cexec <tool> true || …` and `if cexec <tool> …; then`
# are a manifest asking whether the tool is there, and fine without it. A
# YAML-quoted statement leaves the quote on the token (`'!`); it is stripped.
# The `cexec <tool>` after `||` in a statement that opened with
# `! cexec <tool>` runs only when the tool is there, so it is guarded too;
# another tool after the `||` is not.
CEXEC_GUARDS = ("!", "if", "elif")
# Where a statement on a manifest line ends, and a `! cexec` guard's reach.
STATEMENT_END_RE = re.compile(r";|&&")
# A `- use: <tool>` item of the environment config's `tools:` list.
TOOL_USE_RE = re.compile(r"(?:-\s*)?use:\s*[\"']?([A-Za-z0-9][A-Za-z0-9_.-]*)")
# What cexec prints when the sidecar it is asked for does not exist — the
# line a gate log carries when a statement met a missing tool mid-run.
CEXEC_MISSING_RE = re.compile(r'cexec: tool "([^"]+)" is not available')
# What cexec prints when its connection to a tool container drops while the
# command runs in it (KubeCoder's worker/internal/cexec/cexec.go) — the one
# sign a gate log carries of a tool container that died mid-run, since `kc env
# describe` keeps no last termination for a tool container (AIWF-259).
CEXEC_LOST_RE = re.compile(r"cexec: the connection to the (\S+) tool container "
                           r"was lost while the command was running")

MANIFEST_REL = Path(".kubecoder") / "project.yaml"
ENV_CONFIG_REL = Path(".kubecoder") / "config.yaml"
RUN_RELAUNCH = "relaunch with --resume once the environment runs them"


class MissingTool:
    """A tool a manifest calls and the pod does not run: who calls it (the
    manifests, repo-relative), and whether the host environment's config
    already declares it — then only the restart is owed."""

    def __init__(self, tool: str, callers: list[str], declared: bool):
        self.tool = tool
        self.callers = callers
        self.declared = declared


def manifest_tools(text: str) -> set[str]:
    """The tools a `.kubecoder/project.yaml` calls through `cexec`, from its
    text. A line scan, never a YAML parse: the plugin does not read a
    manifest's structure (only kc does), and a `cexec <tool>` token is a
    call wherever it sits in a statement. Comment lines are skipped, and so
    is a guarded call (CEXEC_GUARDS)."""
    tools: set[str] = set()
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for statement in STATEMENT_END_RE.split(line):
            probed: set[str] = set()
            for match in CEXEC_CALL_RE.finditer(statement):
                tool = match.group(1)
                before = statement[:match.start()].split()
                token = before[-1] if before else ""
                prev = token.lstrip(";&|('\"")
                if prev == "!":
                    probed.add(tool)
                elif prev not in CEXEC_GUARDS and not (
                        token.endswith("||") and tool in probed):
                    tools.add(tool)
    return tools


def declared_tools(text: str) -> set[str]:
    """The tools an environment's `.kubecoder/config.yaml` declares — its
    `tools:` list's `- use: <tool>` items, by the same kind of line scan:
    comments skipped, the list ending at the next top-level key."""
    declared: set[str] = set()
    in_tools = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            in_tools = stripped.split("#")[0].strip() == "tools:"
            continue
        match = TOOL_USE_RE.match(stripped) if in_tools else None
        if match:
            declared.add(match.group(1))
    return declared


ENV_DESCRIBE_ARGV = ["kc", "env", "describe", "--output=json"]


def _env_list(key: str) -> list:
    """`kc env describe --output=json`'s top-level `key` list — what the pod
    was composed with. ValueError with the cause when kc does not answer
    that."""
    cmd = " ".join(ENV_DESCRIBE_ARGV)
    try:
        result = subprocess.run(ENV_DESCRIBE_ARGV, capture_output=True,
                                text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"`{cmd}` did not run: {e}") from None
    if result.returncode != 0:
        raise ValueError(f"`{cmd}` failed (rc={result.returncode}): "
                         f"{(result.stderr or result.stdout).strip()[:200]}")
    try:
        data = json.loads(result.stdout)
    except ValueError as e:
        raise ValueError(f"`{cmd}` emitted invalid JSON: {e}") from None
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"`{cmd}` carries no `{key}` list")
    return items


def _env_described(key: str) -> set[str]:
    """The `name`s of `kc env describe`'s top-level `key` list
    (`_env_list`). ValueError with the cause when kc does not answer that —
    the caller passes its check with a warning, since a check never holds a
    loop up on its own bookkeeping."""
    return {i["name"] for i in _env_list(key)
            if isinstance(i, dict) and isinstance(i.get("name"), str)}


def shared_repo_dirs() -> set[Path]:
    """The checkouts kc marks `shared` — `kc env describe`'s `repos`, each
    `{url, dir, shared, ref}`, resolved by `dir`. A shared repo is one clone
    mounted into every environment of the project: whatever branch it is on
    is every session's, in every environment, so a phase never branches it
    in place (`RunLoop._ensure_worktree`). ValueError with the cause when kc
    does not answer that; unlike the tool and service checks the caller
    cannot go on without the answer, and bails."""
    return {Path(r["dir"]).resolve() for r in _env_list("repos")
            if isinstance(r, dict) and r.get("shared") is True
            and isinstance(r.get("dir"), str) and r["dir"]}


def declared_repo_dirs() -> dict[Path, str]:
    """Every checkout `.kubecoder/config.yaml` declares — `kc env
    describe`'s `repos`, resolved `dir` → `url` ("" when kc gives none).
    That list is the file as it stands now, not as the pod was composed: a
    repo added while the environment runs is listed before the pod has
    cloned it, which is how `not_cloned_message` tells such a Target from a
    wrong path. ValueError with the cause when kc does not answer that."""
    return {Path(r["dir"]).resolve():
            (r["url"] if isinstance(r.get("url"), str) else "")
            for r in _env_list("repos")
            if isinstance(r, dict) and isinstance(r.get("dir"), str)
            and r["dir"]}


class TargetNotCloned(ValueError):
    """A repo-path Target `.kubecoder/config.yaml` declares and the pod has
    not cloned (`not_cloned_message`). The plan is fine; the environment is
    a clone short, which the plan's author cannot fix and a nudge cannot
    either — `_load_plan` stops on it at once. A ValueError, so every
    caller that reports an unresolvable Target reports this one too, in its
    own words."""


def not_cloned_message(target: str, path: Path) -> str | None:
    """Why the repo a Target names at `path` is missing, when the reason is
    that the pod has not cloned it yet: a repo added to config.yaml while
    the environment runs is cloned at the next pod start, and until then
    the Target read as a wrong path — preflight passed, and the run loop
    nudged a session to fix a plan that was fine, then asked the operator.

    None when `path` is a checkout, when kc does not answer (the caller's
    own message stands, as before this existed), or when config.yaml does
    not declare it (then the path is the plan's to fix). Asked only for a
    Target that missed, so a Target on disk never waits on kc."""
    if (path / ".git").exists():
        return None
    try:
        declared = declared_repo_dirs()
    except ValueError:
        return None
    where = path.resolve()
    if where not in declared:
        return None
    url = declared[where] or "<its url>"
    return (f"Target `{target}` is declared but not cloned: "
            f"`.kubecoder/config.yaml` lists {url} at {where}, and the "
            "environment has not checked it out (a repo added while the pod "
            "runs is cloned at its next start). Restart the environment "
            f"(`kc env restart`) or clone it (`git clone {url} {where}`), "
            f"then run `kc project setup` in {where}")


def running_tools() -> set[str]:
    """The tool containers this pod runs: `kc env describe`'s `sections`,
    one per sidecar, `name` the tool (`_env_described`)."""
    return _env_described("sections")


def missing_tools(roots: Sequence[Path], host_root: Path,
                  running: set[str]) -> list[MissingTool]:
    """Every tool the manifests of `roots` call (`manifest_tools`) that is
    not in `running`, with the manifests that call it and whether the host
    environment's config (`host_root`'s, the invoking repo's) declares it.
    A root without a manifest calls nothing."""
    callers: dict[str, list[str]] = {}
    for root in roots:
        root = Path(root)
        rel = f"{root.name}/{MANIFEST_REL}"
        for tool in sorted(manifest_tools(_read_text(root / MANIFEST_REL))
                           - running):
            if rel not in callers.setdefault(tool, []):
                callers[tool].append(rel)
    declared = declared_tools(_read_text(Path(host_root) / ENV_CONFIG_REL))
    return [MissingTool(tool, callers[tool], tool in declared)
            for tool in sorted(callers)]


def missing_tools_details(missing: list[MissingTool], host_root: Path,
                          relaunch: str = RUN_RELAUNCH) -> str:
    """The bail's `details`: one line per tool with what fixes it, then why
    the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    lines = ["the run needs tool containers this environment does not run:"]
    for m in missing:
        fix = (f"declared in {config} but not running in this pod (it "
               "predates that commit) — `kc env restart` applies it"
               if m.declared else
               f"add `- use: {m.tool}` under `tools:` in {config}, then "
               "`kc env restart`")
        lines.append(f"- {m.tool} — called by {', '.join(m.callers)}; {fix}")
    lines.append("The restart ends every session in the environment, so this "
                 f"is the operator's; {relaunch}. To run without them "
                 "instead, waive the repo's gates in plan.md's `## Driver "
                 "rulings` (`gate`, and `accept` for lint and build).")
    return "\n".join(lines)


def unavailable_tool(log_path: Path, start: int = 0) -> str | None:
    """The tool a gate log says cexec could not find (CEXEC_MISSING_RE),
    reading from byte `start` on — a log shared by several commands is read
    from where this one began."""
    match = CEXEC_MISSING_RE.search(_log_from(log_path, start) or "")
    return match.group(1) if match else None


def lost_tool(log_path: Path, start: int = 0) -> str | None:
    """The tool container a gate log says cexec lost its connection to while
    the command ran (CEXEC_LOST_RE, AIWF-259), reading from byte `start` on
    as `unavailable_tool` does."""
    match = CEXEC_LOST_RE.search(_log_from(log_path, start) or "")
    return match.group(1) if match else None


# ---------------------------------------------------------------------------
# Services — a Target repo's `.kubecoder/config.yaml` `services:` against the
# pod's (AIWF-38). A repo's suites reach its backing services on localhost,
# and those run only where the environment declares them: Ansible slice
# 036's P14 targeted ElectronicsInventory from the Ansible environment, which
# runs no postgres or s3storage; setup and tests failed on :5432 and :9000,
# and the driver dispatched a fix round that could only hand back `blocked`.
# The fix is the tools' fix — a config.yaml line and `kc env restart`. Before
# any dispatch only the host's own config is held (`services_check` says
# why). A missing service leaves no fixed line in a gate's log, so a red gate
# in another repo is an ordinary red, its fix round told which services the
# repo declares and the pod does not run, to hand back `blocked` when one is
# the cause (`RunLoop._unrun_services_hint`, AIWF-133).
# ---------------------------------------------------------------------------

# An item of the environment config's `services:` list: the bare name
# (`- postgres`, run it and expose nothing). The whole item is the name, so
# a mapping item's key (`- expose: [9000]`) is never read as one; the
# selector form (`- use: s3storage`) is TOOL_USE_RE's.
SERVICE_ITEM_RE = re.compile(
    r"-\s*[\"']?([A-Za-z0-9][A-Za-z0-9_.-]*)[\"']?\s*(?:#.*)?$")


class MissingService:
    """A service a repo's environment config declares and the pod does not
    run: who declares it (the configs, repo-relative), and whether the host
    environment's config already declares it — then only the restart is
    owed."""

    def __init__(self, service: str, callers: list[str], declared: bool):
        self.service = service
        self.callers = callers
        self.declared = declared


def config_services(text: str) -> set[str]:
    """The services an environment's `.kubecoder/config.yaml` declares — its
    `services:` list, a bare `- <name>` item or the selector form's
    `use: <name>` (whose `expose:` is ports, not a service), by the line
    scan `declared_tools` makes: comments skipped, the list ending at the
    next top-level key."""
    services: set[str] = set()
    in_services = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            in_services = stripped.split("#")[0].strip() == "services:"
            continue
        if not in_services:
            continue
        match = TOOL_USE_RE.match(stripped) or SERVICE_ITEM_RE.match(stripped)
        if match:
            services.add(match.group(1))
    return services


def running_services() -> set[str]:
    """The services this pod runs: `kc env describe`'s `services`, by
    `name` (`_env_described`). Their `state` is not read — the list is what
    the pod was composed with, and a service that is down is no config fix."""
    return _env_described("services")


def missing_services(roots: Sequence[Path], host_root: Path,
                     running: set[str]) -> list[MissingService]:
    """Every service the environment configs of `roots` declare
    (`config_services`) that is not in `running`, with the configs that
    declare it and whether the host environment's config (`host_root`'s, the
    invoking repo's) does. A root without a config declares nothing; the
    host's own is held like any other, its unrun services a restart owed."""
    callers: dict[str, list[str]] = {}
    for root in roots:
        root = Path(root)
        rel = f"{root.name}/{ENV_CONFIG_REL}"
        for service in sorted(config_services(
                _read_text(root / ENV_CONFIG_REL)) - running):
            if rel not in callers.setdefault(service, []):
                callers[service].append(rel)
    declared = config_services(_read_text(Path(host_root) / ENV_CONFIG_REL))
    return [MissingService(service, callers[service], service in declared)
            for service in sorted(callers)]


def missing_services_details(missing: list[MissingService], host_root: Path,
                             relaunch: str = RUN_RELAUNCH) -> str:
    """The bail's `details`: one line per service with what fixes it, then
    why the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    lines = ["the run needs services this environment does not run:"]
    for m in missing:
        fix = (f"declared in {config} but not running in this pod (it "
               "predates that commit) — `kc env restart` applies it"
               if m.declared else
               f"add `- {m.service}` under `services:` in {config}, then "
               "`kc env restart`")
        lines.append(f"- {m.service} — declared by {', '.join(m.callers)}; "
                     f"{fix}")
    lines.append("The restart ends every session in the environment, so this "
                 f"is the operator's; {relaunch}. To run without them "
                 "instead, waive the repo's gates in plan.md's `## Driver "
                 "rulings` (`gate`, and `accept` for lint and build).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# A service killed for memory (AIWF-139). A service container the pod runs
# that is OOM-killed mid-suite drops every connection the suite holds, and the
# red it leaves reads in the gate's log like any regression: PilotApp slice
# 036's postgres was OOM-killed at its 512Mi limit during 4 of P2's 5 gate
# runs, and the writer spent 46–96 minutes a round treating the dropped
# connection as a code regression; P4's gate died 4 times of 5 and bailed
# after 77 minutes — seven kills and about 3 hours. No change to the code
# can fix it, only the service's memory limit, which is the operator's. So a
# red gate while one was killed bails at once with the cause named
# (`service_oom_killed`, an operator question) and funds no fix round
# (`RunLoop._oom_check`).
#
# A tool container is killed the same way (AIWF-259): PilotApp slice 066's
# sweep row read `PilotApp/frontend test → RED (reproduced)` when the
# modern-app tool container had died at its 8Gi limit, the test's output
# ending on cexec's lost-connection line. kc keeps no termination for a tool
# container, so that line is its one sign (`lost_tool`), and
# `killed_containers` reads both. The full test run's row names the kill and
# skips its re-run; the gates after it bail as the phase gate does.
# ---------------------------------------------------------------------------

def oom_killed_services(since: datetime) -> list[dict]:
    """The services `kc env describe`'s `services` say were OOM-killed at or
    after `since`: `{name, memoryLimit, finishedAt}` each, kc's own values,
    `memoryLimit` None where kc names none. A service's `lastTermination`
    outlives the restart that follows the kill, so only a kill whose
    `finishedAt` is not before `since` counts: an older one, an earlier
    gate's, is no cause of this one's red. `since` is taken at the second,
    kc's precision, so a kill in the second the command began counts. An
    entry with no name, no termination, another reason or no time
    `datetime.fromisoformat` reads is skipped; a time without an offset is
    read as UTC, which kc gives it in. ValueError with the cause when kc
    does not answer (`_env_list`): the caller warns and reads it as no kill,
    since a check never holds a loop up on its own bookkeeping."""
    floor = since.astimezone(UTC).replace(microsecond=0)
    kills: list[dict] = []
    for service in _env_list("services"):
        if not isinstance(service, dict):
            continue
        name, term = service.get("name"), service.get("lastTermination")
        if not (isinstance(name, str) and name and isinstance(term, dict)
                and term.get("reason") == "OOMKilled"):
            continue
        finished = term.get("finishedAt")
        try:
            at = datetime.fromisoformat(finished)
        except (TypeError, ValueError):
            continue
        if (at if at.tzinfo else at.replace(tzinfo=UTC)) < floor:
            continue
        limit = service.get("memoryLimit")
        kills.append({"name": name,
                      "memoryLimit": limit if isinstance(limit, str)
                      and limit else None,
                      "finishedAt": finished})
    return kills


def killed_containers(since: datetime, log_path: Path, start: int = 0,
                      warn: Callable[[str], None] | None = None) -> list[dict]:
    """What killed a red command that began at `since`, its output in
    `log_path` from byte `start` on (AIWF-259): the services kc says were
    OOM-killed since (`oom_killed_services`), each `kind: "service"`, then
    the tool container cexec lost its connection to in that output
    (`lost_tool`), `kind: "tool"` — no memory limit nor time, since kc keeps
    no termination for a tool container. kc not answering loses only the
    services: `warn` is given the cause, and the tool is still read from
    the log."""
    try:
        services = oom_killed_services(since)
    except ValueError as e:
        if warn is not None:
            warn(str(e))
        services = []
    kills = [{**k, "kind": "service"} for k in services]
    tool = lost_tool(log_path, start)
    if tool is not None:
        kills.append({"name": tool, "kind": "tool", "memoryLimit": None,
                      "finishedAt": None})
    return kills


def _is_tool(kill: dict) -> bool:
    """Whether a kill is a lost tool container's; one with no `kind` is a
    service's, as every kill was before tool containers were read."""
    return kill.get("kind") == "tool"


def kill_text(kill: dict) -> str:
    """One kill as a sweep row, a history summary and a log line name it:
    `postgres OOMKilled at 512Mi` (`postgres OOMKilled` where kc names no
    limit), `modern-app tool container lost mid-run`."""
    if _is_tool(kill):
        return f"{kill['name']} tool container lost mid-run"
    limit = kill.get("memoryLimit")
    return f"{kill['name']} OOMKilled" + (f" at {limit}" if limit else "")


def killed_label(kills: Sequence[dict]) -> str:
    """A killed sweep row's label: one `RED: `, then each kill's text, `; `
    between them."""
    return "RED: " + "; ".join(kill_text(k) for k in kills)


def _kill_names(kills: Sequence[dict]) -> list[str]:
    """The containers `kills` name, each once, in order."""
    return list(dict.fromkeys(k["name"] for k in kills))


def oom_killed_details(kills: Sequence[dict], ran: str, log_path: Path,
                       host_root: Path) -> str:
    """The `service_oom_killed` bail's details: each kill — a service's
    OOMKill, a tool container lost mid-run — during what — `ran`, a command
    in backticks — with where its output is, then what fixes it, on the
    host's environment config (`host_root`'s: the pod's config is the
    invoking repo's), and why the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    names = _kill_names(kills)
    one = len(names) == 1
    tools = any(_is_tool(k) for k in kills)
    services = any(not _is_tool(k) for k in kills)
    if not tools:
        kind, what = ("a service" if one else "services"), "killed for memory"
    elif not services:
        kind, what = ("a tool container" if one else "tool containers",
                      "lost mid-run")
    else:
        one, kind, what = False, "containers", "killed for memory or lost mid-run"
    lines = [f"the gate went red while {kind} this environment runs "
             f"{'was' if one else 'were'} {what}, during {ran} (output in "
             f"{log_path}):"]
    for k in kills:
        if _is_tool(k):
            lines.append(
                f"- {k['name']} — the `{k['name']}` tool container was lost "
                "mid-run (cexec's connection to it dropped); kc reports no "
                "termination for a tool container, so neither its limit nor "
                "the time is named here, but `kc env describe` names a tool "
                "container that restarted and why")
            continue
        limit = (f"at its {k['memoryLimit']} memory limit"
                 if k.get("memoryLimit") else
                 "at a memory limit kc does not name")
        at = f", at {k['finishedAt']}" if k.get("finishedAt") else ""
        lines.append(f"- {k['name']} — OOMKilled {limit}{at}")
    who = names[0] if one else "<name>"
    limit = next((k["memoryLimit"] for k in reversed(kills)
                  if k.get("memoryLimit")), None) if one else None
    more = f"<more than {limit}>" if limit else "<more>"
    whose, runs = ("its", "runs") if one else ("each one's", "run")
    lead = " and ".join(
        part for part, present in (
            ("A service killed mid-run drops every connection the suite "
             "holds", services),
            (("a" if services else "A") + " tool container lost mid-run "
             "ends every command running in it", tools)) if present)
    under = ("under `services:`" if not tools else
             "under `tools:`" if not services else
             "under `services:` for a service and `tools:` for a tool "
             "container")
    lines.append(
        f"{lead}, which reads in the log like a regression, but no change to "
        "the code can fix it, so the run spends no fix round on it. Give "
        f"{_join(names)} more memory: `resources: {{limits: {{memory: "
        f"{more}}}}}` on {whose} `- use: {who}` entry {under} in "
        f"{config} (a bare `- {who}` entry becomes `- use: {who}` with that "
        "block; `limits.memory` is required), then `kc env restart`. The "
        "restart ends every session in the environment, so this is the "
        f"operator's; relaunch with --resume once {_join(names)} {runs} "
        "with the memory, and the gate runs again.")
    return "\n".join(lines)


def oom_killed_ask(names: Sequence[str], details: str) -> dict:
    """The `action` ask of a `service_oom_killed` bail: give the containers
    `names` — services, tool containers — more memory; the services killed
    for memory, where the bail names none."""
    who = _join(list(names)) if names else "the services killed for memory"
    return {"kind": "action", "headline": f"Give {who} more memory",
            "body": _prose((details or "").splitlines()) or "(no details)",
            "check": "each service or tool container named runs under a "
                     "memory limit above the one it was killed at (`kc env "
                     "describe`)"}


def oom_killed_bailout(phase_id: str | None, kills: Sequence[dict], ran: str,
                       log_path: Path, host_root: Path) -> Bailout:
    """The `service_oom_killed` stop — an operator question, its details
    `oom_killed_details`, its ask naming the containers. The gates after the
    full test run raise it with no phase (AIWF-259)."""
    details = oom_killed_details(kills, ran, log_path, host_root)
    return Bailout("service_oom_killed", phase=phase_id, question=True,
                   details=details,
                   asks=[oom_killed_ask(_kill_names(kills), details)])
