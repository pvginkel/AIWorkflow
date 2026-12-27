#!/usr/bin/env python3
"""The labeller's reading of a Bash command: the stages it ran, resolved, each with the directory
it ran in, and the command class they give it (docs/labeller-rules.md § The labels, by entity,
*Tool Call*).

A command is read through `turn_shell`'s and `turn_steps`' shell reading, so `cexec`, `timeout`,
`sh -c` and `cd … &&` hide no program, and a program named inside quoted text or a heredoc body
counts for nothing. The rules of the whole call are `labeller_tools.py`'s. Stdlib only.
"""

import os
import re
from dataclasses import dataclass

import turn_shell
import turn_steps

TEST_SUITE, GATE, CI_WAIT, CHUNKED_WAIT, SLEEP_POLL, GIT = (
    "test_suite", "gate", "ci_wait", "chunked_wait", "sleep_poll", "git")


# ---------------------------------------------------------------------------
# The shell: a Bash command's steps, resolved, each with the directory it ran in.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Stage:
    text: str          # one pipeline stage, unwrapped (`timeout`, `cexec`, `uv run` … peeled)
    cwd: str | None    # the directory it ran in, as the command's `cd`s leave it
    blank: str         # `text` with its quoted strings emptied (`turn_shell._blank`)


def _words(s: str) -> list[str]:
    """`s` cut into shell words, each unquoted."""
    out: list[str] = []
    i, n = 0, len(s)
    while i < n:
        while i < n and s[i].isspace():
            i += 1
        if i >= n:
            break
        j = turn_shell._word_end(s, i)
        out.append(turn_shell._unquote(s[i:j]))
        i = j
    return out


def _join(cwd: str | None, path: str) -> str | None:
    """`path` made absolute against `cwd`; None for one the shell would expand first."""
    if not path or path.startswith(("~", "$", "-")):
        return None
    if path.startswith("/"):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(cwd, path)) if cwd else path


def _stages(cmd: str, cwd: str | None) -> list[_Stage]:
    """Every pipeline stage a Bash command ran, in order, with the directory each ran in."""
    out: list[_Stage] = []
    for c in turn_steps._bash(cmd).commands:
        for raw in turn_shell._split(c, pipes=True):
            s = turn_shell.REDIR_PREFIX_RE.sub("", turn_shell._unwrap(raw))
            if not s:
                continue
            words = _words(s)
            if words and words[0] in ("cd", "pushd"):
                args = [w for w in words[1:] if not w.startswith("-")]
                if args:
                    cwd = _join(cwd, args[0]) or cwd
                continue
            out.append(_Stage(s, cwd, turn_shell._blank(s)))
    return out


# The program patterns, matched at a stage's start once its wrappers are peeled.
_PY = r"(?:\S*/)?python3?(?:\.\d+)?(?:\s+-[A-Za-z]+)*\s+"
_SCRIPT = r"[\"']?(?:[^\s\"']*/)?"
_PM = (r"(?:npx|pnpm|npm|yarn)(?:\s+(?:(?:-C|--dir|--filter|--prefix|-F|-w|--workspace)\s+\S+"
       r"|--?[\w-]+(?:=\S+)?))*(?:\s+(?:exec|dlx|x))?\s+")
TRACK_BUILD_RE = re.compile(rf"^(?:{_PY})?{_SCRIPT}track_build(?:\.py)?[\"']?(?=\s|$)")
SPEC_CHECK_RE = re.compile(rf"^(?:{_PY})?{_SCRIPT}spec_check\.py[\"']?(?=\s|$)")
KC_PROJECT_RE = re.compile(r"^kc\s+(?:-\S+\s+)*project\s+(test|lint|build)(?![\w-])")
UV_WITH_PYTEST_RE = re.compile(r"\buv\s+run\b[^;&|\n]*?\s--with[=\s]+[\"']?pytest\b")

# (rule, pattern, detail): the program patterns of command_class's rules 4 and 5 — the rest
# are tested by the workflow's own script reading (`_workflow`) or by program name.
_TEST_PROGS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"^(?:\S*/)?(?:pytest|py\.test)(?![\w.-])"), "pytest"),
    (re.compile(rf"^{_PY}(?:-\S+\s+)*-m\s+pytest(?![\w.-])"), "pytest"),
    (re.compile(r"^(?:\S*/)?go\s+test(?![\w-])"), "go test"),
    (re.compile(rf"^(?:{_PM})?(?:\S*/)?playwright\s+test(?![\w-])"), "playwright test"),
    (re.compile(r"^npm(?:\s+(?:(?:-C|--prefix|-w|--workspace)\s+\S+|--?[\w-]+(?:=\S+)?))*"
                r"\s+(?:run(?:-script)?\s+)?test(?::\S+)?(?=\s|$)"), "npm test"),
    (re.compile(r"^pnpm(?:\s+(?:(?:-C|--dir|--filter|-F|-w)\s+\S+|--?[\w-]+(?:=\S+)?))*"
                r"\s+(?:run\s+)?test(?::\S+)?(?=\s|$)"), "pnpm test"),
    (re.compile(r"^yarn(?:\s+(?:(?:--cwd|workspace)\s+\S+|--?[\w-]+(?:=\S+)?))*"
                r"\s+(?:run\s+)?test(?::\S+)?(?=\s|$)"), "yarn test"),
    (re.compile(rf"^(?:{_PM})?(?:\S*/)?vitest(?![\w-])"), "vitest"),
    (re.compile(r"^(?:\S*/)?node(?:\s+-[\w-]+(?:=\S+)?)*?\s+--test(?=\s|$)"), "node --test"),
]
_GATE_PROGS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"^(?:(?:{_PY})-m\s+|{_PM})?(?:\S*/)?ruff(?![\w-])"), "ruff"),
    (re.compile(rf"^(?:(?:{_PY})-m\s+|{_PM})?(?:\S*/)?mypy(?![\w-])"), "mypy"),
    (re.compile(rf"^(?:{_PM})?(?:\S*/)?tsc(?![\w-])"), "tsc"),
    (re.compile(r"^(?:\S*/)?golangci-lint(?![\w-])"), "golangci-lint"),
    (re.compile(r"^(?:\S*/)?ansible-lint(?![\w-])"), "ansible-lint"),
]
_GIT_GLOBAL_VALUED = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def _workflow(stage: _Stage) -> tuple[str, str] | None:
    """(script, verb) of a stage that runs one of the workflow's own scripts."""
    m = turn_steps.WORKFLOW_RE.match(stage.text)
    if not m:
        return None
    return (m.group(1) or m.group(2)), turn_steps._verb(stage.text[m.end():])


def _kc_project(stage: _Stage) -> tuple[str, str | None] | None:
    """(verb, component or None) of a `kc project test|lint|build` stage."""
    m = KC_PROJECT_RE.match(stage.blank)
    if not m:
        return None
    words = _words(stage.text)
    comp = None
    for i, w in enumerate(words):
        if w in ("--project", "-p") and i + 1 < len(words):
            comp = words[i + 1]
        elif w.startswith("--project="):
            comp = w.split("=", 1)[1]
    return m.group(1), comp


def _git(stage: _Stage) -> tuple[str, list[str], str | None] | None:
    """(subcommand, its arguments, the tree it ran in) of a git stage."""
    words = _words(stage.text)
    if not words or words[0].rsplit("/", 1)[-1] != "git":
        return None
    i, tree = 1, stage.cwd
    while i < len(words) and words[i].startswith("-"):
        w = words[i]
        if w in _GIT_GLOBAL_VALUED:
            if w == "-C" and i + 1 < len(words):
                tree = _join(tree, words[i + 1]) or tree
            i += 2
        else:
            i += 1
    if i >= len(words):
        return "", [], tree
    return words[i], words[i + 1:], tree


def _stage_rule(stage: _Stage) -> tuple[int, str, str] | None:
    """(rule number, command class, detail) of the first of command_class's rules a stage
    meets on its own; rule 4's `uv run --with pytest` is the command's, tested apart."""
    if TRACK_BUILD_RE.match(stage.text):
        return 1, CI_WAIT, "track_build.py"
    wf = _workflow(stage)
    if wf and wf[0] in ("run_loop", "plan_loop", "long_run") and wf[1] == "wait":
        return 2, CHUNKED_WAIT, f"{wf[0]}.py wait"
    if wf and wf[0] == "run_loop" and wf[1] == "gate":
        return 3, GATE, "run_loop.py gate"
    if SPEC_CHECK_RE.match(stage.text):
        return 3, GATE, "spec_check.py"
    kc = _kc_project(stage)
    if kc:
        verb, comp = kc
        detail = f"{comp} {verb}" if comp else verb
        return (4, TEST_SUITE, detail) if verb == "test" else (5, GATE, detail)
    for rx, detail in _TEST_PROGS:
        if rx.match(stage.blank):
            return 4, TEST_SUITE, detail
    for rx, detail in _GATE_PROGS:
        if rx.match(stage.blank):
            return 5, GATE, detail
    if re.match(r"^sleep\s+\d", stage.blank):
        return 6, SLEEP_POLL, "sleep"
    if _git(stage):
        return 7, GIT, "git"
    return None


def _command_class(cmd: str, stages: list[_Stage]) -> tuple[str | None, str | None]:
    """(command class, detail): the first rule of labeller-rules.md's list that any step meets."""
    best: tuple[int, str, str] | None = None
    for st in stages:
        r = _stage_rule(st)
        if r and (best is None or r[0] < best[0]):
            best = r
    if (best is None or best[0] > 4) and UV_WITH_PYTEST_RE.search(
            turn_shell._blank(turn_shell._strip_heredocs(cmd))):
        best = (4, TEST_SUITE, "pytest")
    return (best[1], best[2]) if best else (None, None)


def command_class(cmd: str, cwd: str | None = None) -> str | None:
    """The command class of one Bash command, or None."""
    return _command_class(cmd, _stages(cmd, cwd))[0]
