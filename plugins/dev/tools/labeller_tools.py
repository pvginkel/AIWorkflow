"""The labeller's rules of one Tool Call: what a command is, what it changed outside its
transcript, which host rule it breached, the Test Runs its result shows, the CI Builds a
`track_build.py` summary names, and the sections of a dispatch's orientation digest.

The contract is `docs/labeller-rules.md` (§ The labels, by entity, *Tool Call*, *Event* and
*Context Part*; § Test Runs and CI Builds). This module is its Part 3, with the three below: pure
functions of one call, its result and a little context (`ToolCtx`). It knows nothing of
transcripts, Launches or the run records; the engine (`labeller_engine.py`) calls it once per Tool
Call and keeps what spans calls — a background wait's stretch, the tasks still running — itself.

    tool_labels(name, input, result, ctx)  -> the call's labels, a dict (below)
    digest_sections(prompt_text)           -> [{"name", "characters"}]
    ci_builds(wait, summary, returned_at)  -> the CI Build rows a matched summary gives

It reads a Bash command through `labeller_commands.py`, a `track_build.py` summary through
`labeller_builds.py` and a test runner's through `labeller_summaries.py`. Stdlib only.
"""

import json
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_summaries  # noqa: E402
import turn_shell  # noqa: E402
import turn_steps  # noqa: E402
from labeller_builds import _track_build_args, parse_track_summary  # noqa: E402
from labeller_commands import (  # noqa: E402
    CI_WAIT,
    GATE,
    TEST_SUITE,
    TRACK_BUILD_RE,
    _command_class,
    _git,
    _join,
    _kc_project,
    _Stage,
    _stage_rule,
    _stages,
    _words,
)
from labeller_summaries import Summary, _kc_groups  # noqa: E402

# ---------------------------------------------------------------------------
# The codes, as Part 1's vocabularies declare them (labeller.md § The vocabularies).
# ---------------------------------------------------------------------------

CARD_CREATED, CARD_UPDATED, FIELDNOTE_POSTED, DOCUMENT_REGISTERED, PUSH = (
    "card_created", "card_updated", "fieldnote_posted", "document_registered", "push")
NO_SLEEP_POLL, NO_GIT_ADD_ALL, NO_TAIL_ON_BACKGROUND_LOG = (
    "no_sleep_poll", "no_git_add_all", "no_tail_on_background_log")
GATE_RED = "gate_red"
DIGEST_SECTION = "digest_section"

# `no_git_add_all` counts only where the tree is a spec repo's, the one tree the workflow knows
# is shared (t17-labeller-2.md D10, ruled 2026-11-16). `_add_all_counts` is the one place that
# reads it.
ADD_ALL_ONLY_IN_SPEC_REPO = True


@dataclass(frozen=True)
class ToolCtx:
    """The little a rule needs beyond the call and its result, all of it the engine's.

    - `cwd`: the transcript's working directory at the call (its line's `cwd`).
    - `requested_at`, `result_at`: the asking assistant line's time and the result line's.
    - `is_error`: the tool result's `is_error`.
    - `background_writes`: the files a background task of the same Launch is still writing — the
      output file its notification will name, and the `>` / `tee` targets of its command — for
      the tasks not yet notified as ended (`no_tail_on_background_log`).
    - `spec_repos`: the spec repos' names, where a `git add -A` is a breach (D10).
    """

    cwd: str | None = None
    requested_at: str | None = None
    result_at: str | None = None
    is_error: bool = False
    background_writes: frozenset[str] = field(default_factory=frozenset)
    spec_repos: frozenset[str] = field(default_factory=frozenset)


def _ctx(ctx: ToolCtx | Mapping | None) -> ToolCtx:
    if ctx is None:
        return ToolCtx()
    if isinstance(ctx, ToolCtx):
        return ctx
    d = dict(ctx)
    for k in ("background_writes", "spec_repos"):
        if k in d:
            d[k] = frozenset(d[k] or ())
    return ToolCtx(**d)


# ---------------------------------------------------------------------------
# Results: their text, their failure.
# ---------------------------------------------------------------------------

def result_text(result) -> str:
    """A tool result's text: a string as is, a list of content blocks their text joined."""
    if result is None:
        return ""
    if isinstance(result, str):
        return result
    if isinstance(result, Mapping):
        if "content" in result and "type" not in result:
            return result_text(result["content"])
        return str(result.get("text") or "")
    if isinstance(result, list):
        return "\n".join(result_text(b) for b in result if isinstance(b, (Mapping, str)))
    return str(result)


def _json(text: str):
    try:
        return json.loads(text.strip())
    except (ValueError, TypeError):
        return None


EXIT_CODE_RE = re.compile(r"\AExit code (\d+)")


def _failed(text: str, ctx: ToolCtx) -> bool:
    """A non-zero exit (Claude Code's `Exit code <n>` head) or the result's `is_error`."""
    m = EXIT_CODE_RE.match(text)
    return ctx.is_error or bool(m and m.group(1) != "0")


# ---------------------------------------------------------------------------
# Effects: what a successful call changed outside its transcript.
# ---------------------------------------------------------------------------

PUSH_FAILED_RE = re.compile(r"!\s+\[(?:rejected|remote rejected)\]|error: failed to push"
                            r"|^fatal:", re.M)


def _mcp_id(text: str) -> str | None:
    d = _json(text)
    if isinstance(d, Mapping) and isinstance(d.get("id"), str) and d["id"] and not d.get("error"):
        return d["id"]
    return None


def _effect(name: str, inp: Mapping, text: str, stages: list[_Stage],
            ctx: ToolCtx) -> tuple[str | None, str | None]:
    if _failed(text, ctx):
        return None, None
    tool = name.rsplit("__", 1)[-1] if name.startswith("mcp__") else None
    if tool == "create_issue":
        sid = _mcp_id(text)
        return (CARD_CREATED, sid) if sid else (None, None)
    if tool in ("update_issue", "add_comment"):
        d = _json(text)
        if isinstance(d, Mapping) and d.get("error"):
            return None, None
        card = inp.get("id") or inp.get("issue_id") or inp.get("issue")
        return CARD_UPDATED, (str(card) if card else None)
    if tool == "post":
        sid = _mcp_id(text)       # a post that matched a fieldnote held answers `"id": null`
        return (FIELDNOTE_POSTED, sid) if sid else (None, None)
    if tool == "register_document":
        d = _json(text)
        if isinstance(d, Mapping) and d.get("error"):
            return None, None
        path = inp.get("path")
        return DOCUMENT_REGISTERED, (str(path) if path else None)
    if name == "Bash" and not PUSH_FAILED_RE.search(text):
        for st in stages:
            g = _git(st)
            if g and g[0] == "push" and not {"-n", "--dry-run"} & set(g[1]):
                return PUSH, None
    return None, None


# ---------------------------------------------------------------------------
# Rule breaches.
# ---------------------------------------------------------------------------

_COMMIT_VALUED = set("mFCcte")      # a short option of `git commit` that takes the rest as value


def _adds_all(sub: str, args: list[str]) -> bool:
    if sub == "add":
        return any(a in ("-A", "--all", ".") or re.fullmatch(r"-[a-zA-Z]*A[a-zA-Z]*", a)
                   for a in args)
    if sub == "commit":
        for a in args:
            if a == "--all":
                return True
            if re.fullmatch(r"-[a-zA-Z]+", a):
                for ch in a[1:]:
                    if ch == "a":
                        return True
                    if ch in _COMMIT_VALUED:
                        break
    return False


def repo_of(path: str | None) -> str | None:
    """The checkout a path lies in: `/work/<Repo>`, `/work/scratch/<Repo>`, a linked worktree
    `/work/scratch/worktrees/<Repo>/<name>`, or an older machine's `~/source/<Repo>[-n]`."""
    if not path:
        return None
    m = re.match(r"^/work/scratch/worktrees/([^/]+)", path) or \
        re.match(r"^/work/scratch/([^/]+)", path) or re.match(r"^/work/([^/]+)", path)
    if m and m.group(1) not in ("scratch", "worktrees"):
        return m.group(1)
    m = re.match(r"^/home/[^/]+/source/([^/]+)", path)
    if m:
        return re.sub(r"-\d+$", "", m.group(1))
    return Path(path).name or None


def _add_all_counts(tree: str | None, ctx: ToolCtx) -> bool:
    """D10's one place: whether a `git add -A` in this tree is a breach."""
    return not ADD_ALL_ONLY_IN_SPEC_REPO or repo_of(tree) in ctx.spec_repos


def _tails(stages: list[_Stage]) -> list[str]:
    """The files the `tail` steps read, as paths."""
    out: list[str] = []
    for st in stages:
        words = _words(st.text)
        if not words or words[0].rsplit("/", 1)[-1] != "tail":
            continue
        skip = False
        for w in words[1:]:
            if skip:
                skip = False
            elif w in ("-n", "-c", "--lines", "--bytes", "-s", "--pid"):
                skip = True
            elif not w.startswith(("-", "+")) and not re.fullmatch(r"\d*(?:>>?|<|&>)\S*", w):
                p = _join(st.cwd, w)
                if p:
                    out.append(p)
    return out


# What a shell loop's body leaves behind as a stage of its own, none of them a check.
_LOOP_NOISE_RE = re.compile(r"^(?:done|break|continue|true|false|:|for\s.*|select\s.*)$")
_SLEEP_RE = re.compile(r"^sleep\s+\d")


def _polls(stages: list[_Stage]) -> bool:
    """A poll loop: a `while`, `until` or `for` loop (its `done`) that sleeps and checks — a
    stage that is neither the sleep nor the loop's own words. A single sleep that lets something
    settle, `sleep 5 && curl …`, is no poll."""
    blanks = [st.blank.strip() for st in stages]
    ends = [i for i, b in enumerate(blanks) if b == "done" or b.startswith("done ")]
    if not ends:
        return False
    body = blanks[:ends[-1]]       # what stands before the last loop's end
    return (any(_SLEEP_RE.match(b) for b in body)
            and any(b and not _SLEEP_RE.match(b) and not _LOOP_NOISE_RE.match(b) for b in body))


def _rules(cls: str | None, stages: list[_Stage], ctx: ToolCtx) -> list[str]:
    out: list[str] = []
    if _polls(stages):
        out.append(NO_SLEEP_POLL)
    for st in stages:
        g = _git(st)
        if g and _adds_all(g[0], g[1]) and _add_all_counts(g[2], ctx):
            out.append(NO_GIT_ADD_ALL)
            break
    writing = {os.path.normpath(p) for p in ctx.background_writes}
    if writing and any(os.path.normpath(p) in writing for p in _tails(stages)):
        out.append(NO_TAIL_ON_BACKGROUND_LOG)
    return out


# ---------------------------------------------------------------------------
# Background tasks and what a call read: the engine's matter for a background CI wait.
# ---------------------------------------------------------------------------

BACKGROUND_RE = re.compile(r"running in background with ID: (?P<id>[\w-]+)")
OUTPUT_FILE_RE = re.compile(r"Output is being written to: (?P<path>\S+?)\.?(?=\s|$)")
READ_PROG_NAMES = {"cat", "tail", "head", "less", "more", "nl", "sed", "grep", "awk"}


def _background(inp: Mapping, cmd: str, text: str, cwd: str | None) -> dict | None:
    """A `run_in_background` Bash call's task: its id, the output file its notification will
    name, and every file it writes (that file and its command's `>` / `tee` targets)."""
    if not inp.get("run_in_background"):
        return None
    m = BACKGROUND_RE.search(text)
    f = OUTPUT_FILE_RE.search(text)
    output = f.group("path") if f else None
    writes = [output] if output else []
    for st in _stages(cmd, cwd):
        for t in [m2.group(1) for m2 in turn_steps.REDIRECT_RE.finditer(st.blank)] + \
                 [m2.group(1) for m2 in turn_steps.TEE_RE.finditer(st.blank)]:
            p = _join(st.cwd, t)
            if p and p != "/dev/null" and p not in writes:
                writes.append(p)
    return {"task_id": m.group("id") if m else None, "output_file": output, "writes": writes}


def _reads(name: str, inp: Mapping, stages: list[_Stage]) -> dict:
    """The files and background tasks a call read."""
    paths: list[str] = []
    tasks: list[str] = []
    if name == "Read" and inp.get("file_path"):
        paths.append(str(inp["file_path"]))
    elif name in ("TaskOutput", "BashOutput"):
        tid = inp.get("task_id") or inp.get("bash_id") or inp.get("shell_id")
        if tid:
            tasks.append(str(tid))
    elif name == "Bash":
        for st in stages:
            words = _words(st.text)
            if not words or words[0].rsplit("/", 1)[-1] not in READ_PROG_NAMES:
                continue
            for w in words[1:]:
                if not w.startswith(("-", "+")) and ("/" in w or "." in w):
                    p = _join(st.cwd, w)
                    if p:
                        paths.append(p)
    return {"paths": paths, "task_ids": tasks}


# ---------------------------------------------------------------------------
# The CI Builds of a wait.
# ---------------------------------------------------------------------------

def deployed_at(returned_at: str | None, roll_ended_at: str | None) -> str | None:
    """O5's one place, ruled 2026-11-15: the moment the wait returned, as the record has it.
    DI-42's `roll ended` time is parsed and handed here unused."""
    del roll_ended_at
    return returned_at


def ci_builds(wait: Mapping, summary: Mapping, returned_at: str | None) -> list[dict]:
    """The CI Build rows a summary gives the wait it is matched to: one per table row, the
    pipelines the build triggered included. `commit` is the `--hash` on the row whose job the
    command named; `deployed_at` sits on each build a handoff heading names as pushed, where the
    follow's `Result:` opens `rolled` (O5: `deployed_at`). `returned_at` is when the wait
    returned: its result's time, or for a background wait its task notification's."""
    named = {n["job"]: n["commit"] for n in wait.get("named") or [] if n.get("job")}
    follow = summary.get("follow") or {}
    rolled: dict[tuple[str, int], str | None] = {}
    if follow.get("rolled"):
        for h in follow.get("handoffs") or []:
            if h["pushed"]:
                ends = [a["roll_ended_at"] for a in h["apps"] if a.get("roll_ended_at")]
                rolled[(h["job"], h["number"])] = max(ends) if ends else None
    out: list[dict] = []
    for b in summary.get("builds") or []:
        key = (b["job"], b["number"])
        out.append({"job": b["job"], "number": b["number"], "result": b["result"],
                    "queued_at": b["queued_at"], "started_at": b["started_at"],
                    "ended_at": b["ended_at"], "commit": named.get(b["job"]),
                    "deployed_at": deployed_at(returned_at, rolled[key])
                    if key in rolled else None})
    return out


# ---------------------------------------------------------------------------
# Test Runs of a Tool Call.
# ---------------------------------------------------------------------------

RETRY_FLAGS = {"pytest": r"--reruns", "playwright": r"--retries", "vitest": r"--retry"}


def _merge(suite: str, name: str, items: list[Summary], passed: bool, flag: int | None,
           ctx: ToolCtx) -> dict:
    failures: dict[str, dict] = {}
    for s in items:
        for f in s.failures:
            failures.setdefault(f["test"], f)
    seen = [s.retries for s in items if s.retries is not None]
    return {"suite": suite, "name": name, "passed": passed and not any(s.failed for s in items),
            "tests": sum(s.tests for s in items),
            "retries_allowed": flag if flag is not None else (max(seen) if seen else None),
            "started_at": ctx.requested_at, "ended_at": ctx.result_at,
            "failures": list(failures.values())}


def _retry_flag(cmd: str, runner: str) -> int | None:
    flag = RETRY_FLAGS.get(runner)
    m = re.search(rf"(?:^|\s){flag}(?:=|\s+)(\d+)\b",
                  turn_shell._strip_heredocs(cmd)) if flag else None
    return int(m.group(1)) if m else None


def _test_runs(cmd: str, stages: list[_Stage], text: str, ctx: ToolCtx) -> list[dict]:
    summaries = labeller_summaries.parse_test_summaries(text)
    if not summaries:
        return []
    kc = [(st, k) for st in stages if (k := _kc_project(st))]
    if kc:
        return _kc_runs(kc, summaries, text, ctx)
    ran = [st for st in stages if (r := _stage_rule(st)) and r[1] == TEST_SUITE]
    repo = (repo_of(ran[0].cwd) if ran else None) or repo_of(ctx.cwd) or "?"
    runs: list[dict] = []
    for runner in dict.fromkeys(s.runner for s in summaries):
        items = [s for s in summaries if s.runner == runner]
        runs.append(_merge(f"{repo}/{runner}", f"{repo} {runner}", items, True,
                           _retry_flag(cmd, runner), ctx))
    return runs


def _kc_runs(kc: list[tuple[_Stage, tuple[str, str | None]]], summaries: list[Summary],
             text: str, ctx: ToolCtx) -> list[dict]:
    """`kc project test`: one Test Run per component, from kc's own lines (`_kc_groups`) and
    the runner summaries inside them."""
    tests_only = all(k[0] == "test" for _, k in kc)
    projects = {k[1] for _, k in kc if k[0] == "test"}
    only = next(iter(projects)) if len(projects) == 1 else None
    repo = next((repo_of(st.cwd) for st, k in kc if k[0] == "test"), None) \
        or repo_of(ctx.cwd) or "?"
    by_comp, red = _kc_groups(text, summaries, tests_only, only)
    return [_merge(f"{repo}/{c}/test", f"{repo} {c} test", items, c not in red, None, ctx)
            for c, items in by_comp.items()]


# ---------------------------------------------------------------------------
# The call's labels.
# ---------------------------------------------------------------------------

def tool_labels(name: str, input: Mapping | None, result, ctx: ToolCtx | Mapping | None = None
                ) -> dict:
    """The labels of one Tool Call: `name` and `input` its `tool_use` block's, `result` its
    `tool_result` content (text, or the content blocks), `ctx` the rest (`ToolCtx`). Gives

        {"command_class": code or None,
         "effect_kind": code or None, "effect_subject": text or None,
         "rules": [codes],
         "events": [{"kind": "gate_red", "at", "detail"}],
         "test_runs": [{"suite", "passed", "tests", "retries_allowed", "started_at",
                        "ended_at", "failures": [{"test", "attempts", "flaky"}]}],
         "test_suites": [{"code", "name"}],
         "ci_wait": None, or for a `ci_wait` call {"job", "named": [{"job", "commit"}],
                    "background": bool},
         "ci_builds": the CI Build rows of a foreground wait whose summary is in its own result,
         "ci_summaries": every `track_build.py` summary the result holds, whatever the call —
                         the read of a background wait's output among them,
         "background": None, or for a `run_in_background` Bash call {"task_id",
                       "output_file", "writes"},
         "reads": {"paths", "task_ids"}: the files and background tasks the call read}

    A Test Run's `name` beside its `suite` is the Test Suite's name. A background run, and a
    result with no summary, give no Test Run; nor does a summary that names no count."""
    inp = input or {}
    c = _ctx(ctx)
    text = result_text(result)
    cmd = str(inp.get("command") or "") if name == "Bash" else ""
    stages = _stages(cmd, c.cwd) if cmd else []
    cls, detail = _command_class(cmd, stages) if cmd else (None, None)
    effect, subject = _effect(name, inp, text, stages, c)
    background = _background(inp, cmd, text, c.cwd) if cmd else None
    out: dict = {
        "command_class": cls, "effect_kind": effect, "effect_subject": subject,
        "rules": _rules(cls, stages, c), "events": [], "test_runs": [], "test_suites": [],
        "ci_wait": None, "ci_builds": [], "ci_summaries": parse_track_summary(text),
        "background": background, "reads": _reads(name, inp, stages),
    }
    if cls in (GATE, TEST_SUITE) and _failed(text, c):
        out["events"].append(gate_red_event(detail, c))
    if cls == TEST_SUITE and background is None:
        runs = _test_runs(cmd, stages, text, c)
        out["test_suites"] = [{"code": r["suite"], "name": r.pop("name")} for r in runs]
        out["test_runs"] = runs
    if cls == CI_WAIT:
        named = [_track_build_args(st) for st in stages if TRACK_BUILD_RE.match(st.text)]
        out["ci_wait"] = {"job": next((n["job"] for n in named if n["job"]), None),
                          "named": named, "background": background is not None}
        if background is None:
            out["ci_builds"] = [b for s in out["ci_summaries"]
                                for b in ci_builds(out["ci_wait"], s, c.result_at)]
    return out


def gate_red_event(detail: str | None, ctx: ToolCtx) -> dict:
    """The `gate_red` Event of a gate or test suite whose result failed: at the result line's
    time, its detail the kc component and verb (`frontend test`), else the program."""
    return {"kind": GATE_RED, "at": ctx.result_at, "detail": detail}


# ---------------------------------------------------------------------------
# Context Parts: the orientation digest's sections.
# ---------------------------------------------------------------------------

DIGEST_HEAD_RE = re.compile(r"^# Orientation digest —", re.M)
FENCE_RE = re.compile(r"^\s*(```|~~~)")


def digest_sections(prompt_text: str) -> list[dict]:
    """One `{"name", "characters"}` per `## ` section of the block that opens
    `# Orientation digest —` in a dispatch's opening prompt (`plan_digest.build_phase_digest`,
    `build_slice_digest`): `name` the heading up to its first ` (`, `characters` the section's
    length with its heading. The block runs to the prompt's end; a `## ` line inside a fenced
    block is no heading. No digest, no sections."""
    m = DIGEST_HEAD_RE.search(prompt_text or "")
    if not m:
        return []
    block = prompt_text[m.start():]
    starts: list[tuple[int, str]] = []
    fenced = False
    pos = 0
    for line in block.splitlines(keepends=True):
        if FENCE_RE.match(line):
            fenced = not fenced
        elif not fenced and line.startswith("## "):
            starts.append((pos, line[3:].rstrip("\n").strip()))
        pos += len(line)
    out: list[dict] = []
    for k, (at, heading) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(block)
        body = block[at:end].rstrip("\n")
        out.append({"name": heading.split(" (", 1)[0].strip(), "characters": len(body)})
    return out
