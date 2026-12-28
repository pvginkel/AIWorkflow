#!/usr/bin/env python3
"""What one tool call did, and what a turn's calls did together: the ops of each step of a Bash
command, and the files it wrote.

A Bash step is classed by the program it runs once its wrappers are peeled off
(`timeout`, `cexec <tool>`, `sh -c '…'`, …): a program that only reads is a
read whatever its quoted arguments say, the workflow's own scripts
(close_out.py, asks.py, run_loop.py, …) go by their verb, and only the rest
is tested for a gate, a wait or a git mutation in its text. A tool other than
Bash goes by its name, an MCP tool by the verb in its name.

The steps are `turn_shell.py`'s. `turn_profile.py` gives a turn its class by these ops, and the
labeller's rules of one Tool Call read some of the patterns here. Stdlib only.
"""

import re
from functools import lru_cache
from typing import NamedTuple

from turn_shell import (
    ASSIGN_RE,
    BLOCK_PREFIX_RE,
    FUNC_DEF_RE,
    GIT_OPTS,
    GIT_SUB_RE,
    HEREDOC_MARK,
    MAX_DEPTH,
    SH_C_RE,
    _blank,
    _expand,
    _seg_prog,
    _split,
    _split_heredocs,
    _substitutions,
    _unquote,
    _unwrap,
    _word_end,
)

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


# ---------------------------------------------------------------------------
# Tool-call classification — one call at a time, Bash by what it runs.
# ---------------------------------------------------------------------------

BASH_CLASSES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\bgit\s+" + GIT_OPTS + r"(diff|show|log|status|blame|grep|ls-tree|rev-list"
                r"|cat-file|reflog|merge-base|describe|fetch)(?![\w-])"), "git-inspect"),
    (re.compile(r"\bgit\s+" + GIT_OPTS + r"(add|commit|rebase|merge|checkout|switch|push|pull"
                r"|stash|cherry-pick|reset|revert|restore|mv|rm|clone)(?![\w-])"), "git-mutate"),
    (re.compile(r"\bkc (session|env|project)\b"), "kc-other"),
    (re.compile(r"^(cat|sed -n|head|tail|less)\b|\bcat\b|\bsed -n\b"), "cat/sed(read)"),
    (re.compile(r"\b(grep|rg|ag)\b"), "grep"),
    (re.compile(r"\b(ls|find|tree|wc|stat)\b"), "ls/find"),
    (re.compile(r"close_out\.py"), "close_out.py"),
    (re.compile(r"python3? "), "python-other"),
    (re.compile(r"\bcexec\b"), "cexec-other"),
]
READ_SUFFIXES = ("py", "go", "md", "ts", "yaml", "json")
BASH_READ_RE = re.compile(r"\bcat\b|\bsed -n\b")
BASH_PATH_RE = re.compile(r"[\w./@~+-]+\.(?:" + "|".join(READ_SUFFIXES) + r")\b")


def tool_class(name: str, cmd: str) -> str:
    """One tool call's class: Bash by what it runs — a gate by the turn
    classifier's own reading, the rest by the first BASH_CLASSES pattern its
    text matches — every other tool by its name."""
    if name != "Bash":
        return name
    if "gate" in bash_ops(cmd):
        return "gate"
    for rx, cls in BASH_CLASSES:
        if rx.search(cmd):
            return cls
    return "other"


def bash_read_paths(cmd: str) -> list[str]:
    """The source-ish paths a `cat` / `sed -n` command read."""
    if not cmd or not BASH_READ_RE.search(cmd):
        return []
    return [m.group(0) for m in BASH_PATH_RE.finditer(cmd)]


# ---------------------------------------------------------------------------
# Per-step ops. A step is classed by its program first: one that only reads
# or does nothing (READ_PROGS, GIT_READ, NOOP_PROGS) is that, whatever its
# arguments say — `grep -n "go test" Jenkinsfile` is a read, not a gate —
# unless it also writes a file through `>` or `tee` (a scratch file — /tmp,
# /dev, a mktemp — does not count). Any other program is tested in turn as
# one of the workflow's own scripts or a `kc` verb, then a gate, a wait, an
# edit, a git mutation, an external read probe and an inline script that
# only reads; its text tests run with quoted strings blanked, so a
# `--did "… kc project lint …"` argument gates nothing.
# ---------------------------------------------------------------------------

READ_PROGS = {"cat", "head", "tail", "less", "more", "nl", "sed -n", "grep", "rg",
              "ag", "find", "ls", "tree", "wc", "stat", "du", "jq", "diff", "column",
              "awk", "sort", "uniq", "cut", "md5sum", "sha256sum", "cmp", "file",
              "readlink", "od", "yq", "ps", "pgrep", "env", "id", "openssl"}
GIT_READ = {f"git {x}" for x in (
    "diff", "show", "log", "status", "blame", "branch", "ls-files", "rev-parse", "remote",
    "tag", "grep", "ls-tree", "rev-list", "cat-file", "reflog", "check-ignore",
    "ls-remote", "describe", "merge-base", "fetch")}
NOOP_PROGS = {"echo", "cd", "true", "false", "export", "set", "mkdir", "printf",
              "source", "unset", "pwd", "which", "type", "command", "date", "tr",
              "xargs", "seq", "test", "[", "[[", "for", "while", "do", "done", "if",
              "then", "else", "elif", "fi", "case", "esac", "read", "sleep",
              "continue", "break", "return", "exit", "local", "shift", "trap", ":",
              ".", "eval", "mktemp", "basename", "dirname"}

GATE_SEG_RE = re.compile(r"kc project (test|lint|build)|\bpytest\b|\bgo test\b|\bruff\b"
                         r"|golangci|npm (test|run (test|lint|build))|uv run --with pytest"
                         r"|\bmypy\b|\btsc\b|ansible-lint|molecule")
GATE_PROG_RE = re.compile(          # matched at the program, after unwrapping
    r"(?:(?:pnpm|npm|npx|yarn)\s+(?:(?:-C|--dir|--filter|--prefix|-F)\s+\S+\s+"
    r"|(?:exec|run|dlx)\s+|-\S+\s+)*"
    r"(?:test|lint|build|typecheck|tsc|playwright\s+test|eslint|vitest|knip)(?![\w-])"
    r"|(?:\S*/)?(?:playwright\s+test|eslint|vitest|knip|shellcheck)(?![\w-])"
    r"|go\s+vet\b|gofmt\s+-l\b|(?:ba)?sh\s+-n\b|node\s+--test\b|helm\s+lint\b"
    r"|terraform\s+validate\b|(?:\S*/)?ansible-playbook\b.*\s--syntax-check\b"
    r"|(?:\S*/)?python3?(?:\.\d+)?\s+(?:-[A-Za-z]+\s+)*(?:-m\s+(?:unittest|pytest)\b"
    r"|[\"']?\S*\b(?:test_\w+|spec_check)\.py\b)"
    r"|[\"']?\S*\b(?:test_\w+|spec_check)\.py[\"']?(?=\s|$))")
GIT_MUTATE_RE = re.compile(
    r"\bgit\s+" + GIT_OPTS
    + r"(add|commit|rebase|merge|checkout|switch|push|stash(?!\s+(?:list|show)\b)"
    r"|cherry-pick|reset|revert|restore|am|pull|mv|rm|clone"
    r"|worktree\s+(?:add|remove|prune|move)|branch\s+(?:-[dDf]|--delete|--force))(?![\w-])")
BRANCH_WRITE_RE = re.compile(r"\s(?:-[dDf]|--delete|--force)(?![\w-])")
WAIT_RE = re.compile(r"\bsleep\s+\d|kubectl\s+wait\b|\btrack_build(\.py)?\b|\bkill\s+-0\b"
                     r"|kubectl\s+[^|;]*\bget\b[^|;]*\s-w\b|\bwatch\s+-n"
                     r"|(?:run_loop|plan_loop|long_run)\.py[\"']?\s+wait\b")
HELP_RE = re.compile(r"--help\b|(?:\.py|\bkc|\bcexec|\bkaniko|\btrack_build)\S*\s+"
                     r"(?:[a-z-]+\s+)*-h(?:\s|$)")
KC_RE = re.compile(r"kc\s+(?:-\S+\s+)*([a-z][\w-]*)(?:\s+([a-z][\w-]*))?")
KC_READ_RE = re.compile(r"\bkc\s+(?:project|env|session|config|timer)\s+"
                        r"(info|list|describe|status|show|get|logs)\b")
WORKFLOW_RE = re.compile(
    r"(?:(?:\S*/)?python3?(?:\.\d+)?\s+(?:-[A-Za-z]+\s+)*)?[\"']?(?:[^\s\"']*/)?"
    r"(?:(close_out|asks|run_loop|plan_loop|long_run|preflight|slice_cards|find_quote|checks"
    r"|slice_cost|close_slice)\.py|(allocate-next-slice)\.sh)[\"']?(?=\s|$)")
WORKFLOW_READ_VERBS = {
    "close_out": {"list", "show", "worklist", "labels", "counts", "render"},
    "asks": {"list", "show"},
}
VERB_RE = re.compile(r"[a-z][a-z-]*")
KUBECTL_READS = {"get", "describe", "logs", "top", "auth", "explain", "api-resources",
                 "version"}
KUBECTL_VALUED = {"-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user",
                  "-l", "--selector", "-o", "--output"}
CURL_METHOD_RE = re.compile(r"(?:-X\s*|--request[\s=]+)[\"']?(?:POST|PUT|PATCH|DELETE)\b")
CURL_SEND_RE = re.compile(r"\s(?:-d|--data[\w-]*|-F|--form|-T|--upload-file|--json)(?=[\s=]|$)")
GH_READ_RE = re.compile(r"gh\s+(?:api\b|(?:repo|pr|run|issue)\s+(?:view|list)\b)")
GH_WRITE_RE = re.compile(r"(?:-X\s*|--method[\s=]+)[\"']?(?:POST|PUT|PATCH|DELETE)\b"
                         r"|\s(?:-f|-F|--field|--raw-field|--input)(?=[\s=]|$)")
PROBE_READS = {
    "helm": {"template", "show", "get", "list", "ls", "status"},
    "terraform": {"show", "output"},
    "docker": {"inspect", "ls", "manifest"},
    "crane": {"inspect", "ls", "manifest"},
    "skopeo": {"inspect", "ls", "manifest"},
}
VAULT_READ_RE = re.compile(r"(?:bao|vault)\s+(?:-\S+\s+)*kv\s+(?:-\S+\s+)*"
                           r"(?:get|list|metadata\s+(?:-\S+\s+)*get)\b")
INLINE_RE = re.compile(r"(?:\S*/)?(?:python3?(?:\.\d+)?|node)(?:\s+-[A-Za-z]+)*"
                       r"(?:\s+-[ce]\b|\s+-(?=\s|$)|\s*$)")
INLINE_READ_RE = re.compile(r"\bopen\(|json\.load|safe_load|read_text|sys\.stdin|\bPath\("
                            r"|readFileSync|\bglob\b|urlopen")

DISPATCH_TOOLS = {"Agent", "Task"}
READ_TOOLS = {"Read", "Grep", "Glob", "NotebookRead", "WebFetch", "WebSearch"}
TOOL_OPS = {"ToolSearch": "read", "Skill": "read", "ListAgents": "read",
            "SendMessage": "dispatch",
            "Monitor": "wait", "ScheduleWakeup": "wait", "TaskOutput": "wait",
            "BashOutput": "wait",
            "TodoWrite": "noop", "TodoRead": "noop", "TaskCreate": "noop",
            "TaskUpdate": "noop", "TaskList": "noop", "TaskGet": "noop",
            "TaskStop": "noop", "KillShell": "noop"}
MCP_DISPATCH = {"start_headless_session", "start_session", "run_prompt",
                "send_session_message"}
MCP_RECORD_WORDS = {"create", "add", "update", "post", "react", "set", "move", "archive",
                    "register", "mark", "answer", "attach", "delete", "comment", "close",
                    "send", "notify", "notification", "upload"}
MCP_READ_WORDS = {"get", "list", "search", "find", "read", "query", "fetch", "describe",
                  "show", "status", "view", "whoami"}

# an edit done through the shell — invisible to WRITE_TOOLS
SED_I_RE = re.compile(r"\bsed\s+-i\b")
GIT_APPLY_RE = re.compile(r"\bgit\s+apply\b")
PATCH_RE = re.compile(r"\bpatch\s+-p\d")
TEE_RE = re.compile(r"\btee\s+(?:-a\s+)?([^\s|;&<>]+)")
SHELL_EDIT_RES_BASE = [SED_I_RE, re.compile(r"\btee\b(?!\s+/dev/null)"), GIT_APPLY_RE, PATCH_RE]
BODY_EDIT_RES = [                      # a heredoc'd python script that writes
    re.compile(r"\.write_text\s*\(|\.write_bytes\s*\("),
    re.compile(r"\bopen\s*\([^)]*['\"][wa]\+?['\"]"),
    re.compile(r"\.writelines\s*\(|json\.dump\s*\(|yaml\.(safe_)?dump\s*\("),
    re.compile(r"shutil\.(copy|move|copyfile)"),
]
REDIRECT_RE = re.compile(
    r"(?<![0-9<>&-])>>?\s*(?!/dev/null|&)((?=[\w./~${}-]*[./])[\w./~${}-]+)")
SCRATCH_RE = re.compile(r"^(?:/tmp/|/dev/|/var/tmp/|\$\{?(?:TMPDIR|tmp)\b|\$\(mktemp)")
PY_PATH_RE = re.compile(r"(?:Path|open)\s*\(\s*[\"']([^\"']+)[\"']")
RECORD_NAME_RE = re.compile(r"(^|/)plan\.md$|result(_r\d+)?\.json$|(^|/)close-out\.(md|json)$"
                            r"|(^|/)(code|plan)_review_r\d+\.(md|json)$|(^|/)verification\.json$"
                            r"|(^|/)asks/[^/]+\.(json|md)$")
PLAN_MD_RE = re.compile(r"(^|/)plan\.md$")
DONE_RECORD_RE = re.compile(r"\*\*Done \(P")

SHELL_EDIT_RES = SHELL_EDIT_RES_BASE + [REDIRECT_RE]


class _Shell:
    """What one Bash command has set up so far, as its steps are walked: the
    variables and functions it defined, its heredoc bodies, the files its
    edits wrote and every simple command it ran."""

    def __init__(self) -> None:
        self.env: dict[str, str] = {}
        self.funcs: dict[str, str] = {}
        self.bodies = ""
        self.targets: list[str] = []
        self.commands: list[str] = []


def _is_scratch(path: str, env: dict[str, str], depth: int = 0) -> bool:
    """A write that leaves no trace in a repo: /tmp, /dev, a mktemp file —
    or under a variable the command set to one."""
    path = path.strip("'\"")
    if SCRATCH_RE.match(path):
        return True
    m = re.match(r"\$\{?(\w+)", path)
    val = env.get(m.group(1), "") if m else ""
    return "mktemp" in val or (bool(val) and depth < 4 and _is_scratch(val, env, depth + 1))


def _args(bl: str) -> list[str]:
    """A blanked step's arguments: its words after the program, less options,
    redirections and their targets, and heredoc marks."""
    out: list[str] = []
    words = bl.split()[1:]
    skip = False
    for w in words:
        if skip:
            skip = False
        elif re.fullmatch(r"\d*(?:>>?|<|&>)", w):
            skip = True
        elif not (w.startswith(("-", "<", ">")) or re.match(r"\d*[<>&]", w) or w == "''"):
            out.append(w)
    return out


def _shell_write(sh: _Shell, bl: str) -> tuple[str | None, list[str]]:
    """(kind, targets) of what a blanked step wrote: `edit` if it changed a
    file that is no scratch file, `scratch` if it only wrote those, None."""
    if any(rx.search(bl) for rx in (SED_I_RE, GIT_APPLY_RE, PATCH_RE)):
        m = re.search(r"\bsed\s+-i\b[^;&|]*?([\w./~-]+\.\w+)\s*$", bl)
        return "edit", [m.group(1)] if m else []
    tgts = [m.group(1) for m in REDIRECT_RE.finditer(bl)]
    tgts += [m.group(1) for m in TEE_RE.finditer(bl) if m.group(1) != "/dev/null"]
    if not tgts:
        return None, []
    real = [t for t in tgts if not _is_scratch(t, sh.env)]
    return ("edit" if real else "scratch"), [t for t in real if t != "''"]


def _verb(rest: str) -> str:
    """The first word of a script's arguments that names a verb."""
    for w in _blank(rest).split():
        if VERB_RE.fullmatch(w):
            return w
    return ""


def _workflow_op(sh: _Shell, s: str, depth: int) -> list[str] | None:
    """The op of a step that runs one of the workflow's own scripts."""
    m = WORKFLOW_RE.match(s)
    if not m:
        return None
    script = m.group(1) or m.group(2)
    rest = s[m.end():]
    verb = _verb(rest)
    if script in WORKFLOW_READ_VERBS:
        return ["read" if not verb or verb in WORKFLOW_READ_VERBS[script] else "record"]
    if script in ("run_loop", "plan_loop"):
        if verb in ("gate", "wait"):
            return [verb]
        if verb == "status":
            return ["read"]
        if verb == "run":
            return ["read" if "--dry-run" in rest else
                    "dispatch" if "--detach" in rest else "wait"]
        return ["other"]
    if script == "long_run":
        if verb == "wait":
            return ["wait"]
        cmd = re.split(r"\s--\s", rest, maxsplit=1)
        if verb == "start" and len(cmd) == 2 and depth < MAX_DEPTH:
            return [op for op in _walk(sh, cmd[1], depth + 1) if op != "noop"] or ["other"]
        return ["other"]
    if script == "slice_cost":
        return ["record" if "--write-state" in rest else "read"]
    if script == "close_slice":
        return ["git-mutate"]
    if script == "allocate-next-slice":
        return ["record"]
    return ["read"]                    # preflight, slice_cards, find_quote, checks


def _kc_op(s: str) -> str | None:
    m = KC_RE.match(s)
    if not m:
        return None
    noun, verb = m.group(1), m.group(2)
    if noun == "project" and verb in ("test", "lint", "build"):
        return "gate"
    if noun == "session" and verb in ("create-headless", "send"):
        return "dispatch"
    if noun == "catalog" or KC_READ_RE.match(s):
        return "read"
    return None


def _first_word(bl: str, valued: set[str] = frozenset()) -> str:
    """The first non-option word after a program."""
    words = bl.split()[1:]
    i = 0
    while i < len(words):
        w = words[i]
        if w.startswith("-"):
            i += 2 if w in valued else 1
            continue
        return w
    return ""


def _probe_op(prog: str, s: str, bl: str) -> str | None:
    """An external read probe — kubectl get, curl GET, gh view, helm template … —
    is a read; `gh run watch` is a wait."""
    if prog == "kubectl":
        verb = _first_word(bl, KUBECTL_VALUED)
        if verb in KUBECTL_READS or (verb == "config" and re.search(r"\bconfig\s+view\b", bl)):
            return "read"
        return None
    if prog in ("curl", "wget"):
        return None if CURL_METHOD_RE.search(s) or CURL_SEND_RE.search(bl) else "read"
    if prog == "gh":
        if re.match(r"gh\s+run\s+watch\b", bl):
            return "wait"
        return "read" if GH_READ_RE.match(bl) and not GH_WRITE_RE.search(s) else None
    if prog in ("bao", "vault"):
        return "read" if VAULT_READ_RE.match(bl) else None
    if prog in PROBE_READS:
        words = [w for w in bl.split()[1:] if not w.startswith("-")][:2]
        return "read" if PROBE_READS[prog] & set(words) else None
    return None


def _inline_op(sh: _Shell, head: str, s: str) -> str | None:
    """A `python3 -c`, `python3 -`, python heredoc or `node -e` script that
    reads a file and writes none is a read."""
    if not INLINE_RE.match(head) and not (HEREDOC_MARK in s
                                          and re.match(r"(?:\S*/)?python3?\b", head)):
        return None
    body = s + ("\n" + sh.bodies if HEREDOC_MARK in s else "")
    if any(rx.search(body) for rx in BODY_EDIT_RES) or "writeFileSync" in body:
        return None
    return "read" if INLINE_READ_RE.search(body) else None


def _git_read(prog: str, rest: str) -> str | None:
    """`git-read` for a git command that only looks."""
    if prog in GIT_READ:
        return None if prog == "git branch" and BRANCH_WRITE_RE.search(rest) else "git-read"
    if prog == "git stash" and re.match(r"\s*(?:list|show)\b", rest):
        return "git-read"
    if prog == "git worktree" and re.match(r"\s*list\b", rest):
        return "git-read"
    if prog == "git config":
        args = [w for w in rest.split() if not w.startswith("-")]
        if re.search(r"\s(?:--get[\w-]*|--list|-l)\b", rest) or len(args) <= 1:
            return "git-read"
    return None


def _git_write(prog: str, rest: str, bl: str) -> str | None:
    """A git command that changes the tree: a path checkout or restore is an
    edit, a commit, merge, push, … a git mutation."""
    if prog == "git checkout" and re.search(r"\s--(?:\s|$)", rest):
        return "edit"
    if prog == "git restore":
        staged = re.search(r"\s(?:--staged|-S)\b", rest)
        return "git-mutate" if staged and not re.search(r"\s(?:--worktree|-W)\b", rest) \
            else "edit"
    return "git-mutate" if GIT_MUTATE_RE.match(bl) else None


def _pipe_head(s: str) -> str:
    """The command a pipeline's data goes to, when its first stage only
    produces text — `cat <<EOF | python3 -`, `echo … | jq .` — else `s`."""
    stages = _split(s, pipes=True)
    if len(stages) < 2 or _seg_prog(stages[1]) == "tee":
        return s
    first = _seg_prog(stages[0])
    if first in ("echo", "printf") or (first == "cat" and not _args(_blank(stages[0]))):
        return _unwrap(" | ".join(stages[1:]))
    return s


def _prog_op(sh: _Shell, s: str, depth: int) -> list[str]:
    """The op of one resolved step (expanded, unwrapped), and the files it
    wrote if that op is an edit."""
    bl = _blank(s)
    wrote, targets = _shell_write(sh, bl)
    ops = _step_class(sh, s, bl, wrote, depth)
    if "edit" in ops:
        sh.targets += targets
    return ops


def _step_class(sh: _Shell, s: str, bl: str, wrote: str | None, depth: int) -> list[str]:
    """A resolved step's op: by its program first, then by the text tests."""
    if HELP_RE.search(bl):
        return ["read"]
    head = _pipe_head(s)
    hbl = _blank(head) if head is not s else bl
    prog = _seg_prog(head)
    gm = GIT_SUB_RE.match(hbl) if prog.startswith("git ") else None
    rest = gm.group(2) if gm else ""
    if prog == "sleep":
        return ["wait" if re.match(r"sleep\s+\d", head) else "noop"]
    plain = _plain_op(prog, rest, head, hbl, wrote)
    if plain:
        return [plain]
    ops = _script_ops(sh, head, depth)
    if ops is not None:
        return ["edit"] if ops == ["read"] and wrote == "edit" else ops
    if GATE_PROG_RE.match(head) or GATE_SEG_RE.search(hbl):
        return ["gate"]
    if WAIT_RE.search(hbl):
        return ["wait"]
    if wrote == "edit":
        return ["edit"]
    if prog.startswith("git "):
        op = _git_write(prog, rest, hbl)
        if op:
            return [op]
    if GIT_MUTATE_RE.search(hbl):
        return ["git-mutate"]
    return [_probe_op(prog, head, hbl) or _inline_op(sh, head, s) or "other"]


def _plain_op(prog: str, rest: str, head: str, hbl: str, wrote: str | None) -> str | None:
    """The op of a step whose program only reads or does nothing, by what the step wrote; None
    for any other program."""
    plain = (_git_read(prog, rest) if prog.startswith("git ") else
             "read" if prog in READ_PROGS else
             "noop" if prog in NOOP_PROGS or not prog else None)
    if plain and wrote == "edit":
        return "edit"
    if prog == "cat" and (wrote == "scratch" or (HEREDOC_MARK in head and not _args(hbl))):
        return "noop"                      # writes a scratch file, or prints a heredoc
    return plain


def _script_ops(sh: _Shell, head: str, depth: int) -> list[str] | None:
    """The ops of a step that runs one of the workflow's own scripts, or `kc`."""
    ops = _workflow_op(sh, head, depth)
    if ops is None:
        op = _kc_op(head)
        ops = [op] if op else None
    return ops


def _subst_ops(sh: _Shell, s: str, depth: int) -> list[str]:
    """What the `$(…)` and backtick spans of `s` ran."""
    if depth >= MAX_DEPTH:
        return []
    ops: list[str] = []
    for inner in _substitutions(s):
        ops += [op for op in _walk(sh, inner, depth + 1) if op != "noop"]
    return ops


def _step_ops(sh: _Shell, step: str, depth: int) -> list[str]:
    """One shell step -> its ops: what its substitutions ran, then its own."""
    s = step
    for _ in range(4):
        s, prev = BLOCK_PREFIX_RE.sub("", s.strip()), s
        if s == prev:
            break
    m = FUNC_DEF_RE.match(s)
    if m:
        sh.funcs[m.group(1)] = m.group(2).strip().removesuffix("}").strip()
        return ["noop"]
    ops: list[str] = []
    i = 0
    while m := ASSIGN_RE.match(s, i):
        j = _word_end(s, m.end())
        raw = s[m.end():j]
        ops += _subst_ops(sh, raw, depth)
        val = _unquote(raw)
        sh.env[m.group(1)] = val if ("$(" in val or "`" in val) else _expand(val, sh.env)
        i = j
        while i < len(s) and s[i].isspace():
            i += 1
    s = s[i:]
    if not s:
        return ops or ["noop"]     # a NAME=value step
    s = _unwrap(_expand(s, sh.env))
    m = SH_C_RE.match(s)
    if m and depth < MAX_DEPTH:
        j = _word_end(s, m.end())
        inner = _walk(sh, _unquote(s[m.end():j]), depth + 1)
        wrote, targets = _shell_write(sh, _blank(s[j:]))
        if wrote == "edit" and "gate" not in inner:
            sh.targets += targets
            inner.append("edit")
        return ops + inner
    m = re.match(r"([\w-]+)(?=\s|$)", s)
    if m and m.group(1) in sh.funcs:
        body = sh.funcs[m.group(1)]
        return ops + (_walk(sh, body, depth + 1) if body and depth < MAX_DEPTH else ["noop"])
    ops += _subst_ops(sh, s, depth)
    sh.commands.append(s)
    return ops + _prog_op(sh, s, depth)


def _walk(sh: _Shell, text: str, depth: int = 0) -> list[str]:
    """Every op a piece of shell performed, step by step."""
    shell, bodies = _split_heredocs(text)
    if bodies:
        sh.bodies += "\n" + bodies
    ops: list[str] = []
    for step in _split(shell):
        ops += _step_ops(sh, step, depth)
    return ops


class _BashFacts(NamedTuple):
    ops: tuple[str, ...]
    targets: tuple[str, ...]        # the non-scratch files its edits wrote, where known
    commands: tuple[str, ...]       # every simple command it ran, resolved


@lru_cache(maxsize=16_384)
def _bash(cmd: str) -> _BashFacts:
    """One Bash command, walked once. The heredoc bodies are inspected once
    more, for the python-writes-a-file case the shell part cannot see — an
    edit unless every path it names is a scratch file."""
    sh = _Shell()
    ops = _walk(sh, cmd)
    if any(rx.search(cmd) for rx in BODY_EDIT_RES):
        paths = PY_PATH_RE.findall(cmd)
        real = [p for p in paths if not _is_scratch(p, sh.env)]
        if real or not paths:
            sh.targets += real
            if "edit" not in ops:
                ops.append("edit")
    return _BashFacts(tuple(ops), tuple(sh.targets), tuple(sh.commands))


def bash_ops(cmd: str) -> list[str]:
    """Every op one Bash call performed."""
    return list(_bash(cmd).ops)


def _seg_op(seg: str) -> str:
    """One shell step's own op, the step read on its own."""
    return _step_ops(_Shell(), seg, 0)[-1]


def _bash_edit_targets(cmd: str) -> list[str]:
    """What a shell edit wrote, as far as the command reveals it — scratch
    files left out."""
    return list(_bash(cmd).targets)


def _is_record_path(path: str, plan_is_edit: bool = False, done: bool = False) -> bool:
    """A file the workflow keeps as its record: plan.md, a done-record or
    verdict, a review round, the asks and close-out stores. With
    `plan_is_edit` plan.md is the session's work instead, unless what was
    written is a done-record."""
    path = path.strip().rstrip("'\"")
    if plan_is_edit and not done and PLAN_MD_RE.search(path):
        return False
    return bool(RECORD_NAME_RE.search(path))


def tool_op(name: str) -> str:
    """The op of a tool that is neither Bash nor a read, write or dispatch
    tool. An MCP tool `mcp__<server>__<name>` by the words of its name."""
    if name in TOOL_OPS:
        return TOOL_OPS[name]
    if name.startswith("mcp__"):
        tool = name.rsplit("__", 1)[-1]
        if tool in MCP_DISPATCH:
            return "dispatch"
        words = [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", tool)]
        if words and words[0] in MCP_RECORD_WORDS:
            return "record"
        if MCP_READ_WORDS & {*words, "".join(words)}:
            return "read"
    return "other"


def bash_read_count(cmd: str) -> int:
    return sum(1 for op in bash_ops(cmd) if op in ("read", "git-read"))


def turn_ops(t: dict, *, plan_is_edit: bool = False) -> tuple[list[str], list[str], int]:
    """(ops, write targets, read count) for one turn, over all its tool calls.
    A call whose every write target is a record path wrote a `record`, not an
    `edit`."""
    ops: list[str] = []
    targets: list[str] = []
    reads = 0
    for rec in t["tools"]:
        name = rec["name"]
        if name in DISPATCH_TOOLS:
            ops.append("dispatch")
        elif name in WRITE_TOOLS:
            rec_write = _is_record_path(rec["key"], plan_is_edit, bool(rec.get("done")))
            ops.append("record" if rec_write else "edit")
            targets.append(rec["key"])
        elif name in READ_TOOLS:
            ops.append("read")
            reads += 1
        elif name == "Bash":
            cmd = rec.get("cmd") or ""
            f = _bash(cmd)
            bops = list(f.ops)
            done = bool(DONE_RECORD_RE.search(cmd))
            if "edit" in bops and f.targets and all(
                    _is_record_path(p, plan_is_edit, done) for p in f.targets):
                bops = ["record" if op == "edit" else op for op in bops]
            ops += bops
            reads += sum(1 for op in bops if op in ("read", "git-read"))
            targets += f.targets
        else:
            op = tool_op(name)
            ops.append(op)
            reads += op == "read"
    return ops, targets, reads
