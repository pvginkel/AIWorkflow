#!/usr/bin/env python3
"""How a Bash command is read: the steps it is split into, its heredocs and quoted strings, the
wrappers peeled off a step, and the program the step runs.

`turn_steps.py` says what a step did by it, and the labeller's rules of one Tool Call read a
command with it too. Stdlib only.
"""

import re

# ---------------------------------------------------------------------------
# Shell parsing. A headless session is told to work through Bash, so one call
# is many steps: split on `;` `&&` `||` `&` and newlines — never inside quotes,
# `$(…)` or backticks, and with comments dropped. Heredoc bodies are data, not
# shell, so they are cut out first (a python script that rewrites a file is one
# step, not five). Each step is then resolved to the command it runs: its
# `NAME=value` words recorded and substituted into later steps, its wrappers
# (`timeout`, `env`, `xargs`, `uv run`, `cexec <tool>`, …) unwrapped, an
# `sh -c '<script>'` walked as the script's own steps, and every `$(…)` it
# holds walked too — what a substitution ran, the turn did.
# ---------------------------------------------------------------------------

HEREDOC_RE = re.compile(r"(?<!<)<<(?!<)-?\s*[\"']?(\w+)[\"']?([^\n]*)\n(.*?)^\s*\1\s*$",
                        re.S | re.M)
HEREDOC_OPEN_RE = re.compile(r"(?<!<)<<(?!<)-?\s*[\"']?\w+[\"']?([^\n]*)\n")
HEREDOC_MARK = "<<@BODY"       # `@` is no word: HEREDOC_OPEN_RE never matches it again
ENV_PREFIX_RE = re.compile(r"^(?:\w+=\S*\s+)+")
WRAPPER_RE = re.compile(
    r"^(?:sudo|time|nohup|exec|command(?!\s+-[vV])|nice(?:\s+-n\s*-?\d+)?"
    r"|stdbuf(?:\s+-\S+)+"
    r"|timeout(?:\s+(?:-[ks]\s*\S+|--[\w-]+(?:=\S+)?))*\s+\d[\d.]*[smhd]?"
    r"|env(?:\s+(?:-u\s*\S+|-i|\w+=\S*))+"
    r"|xargs(?:\s+(?:-[0rt]+|-[InPLdE]\s*\S+|--[\w-]+(?:=\S+)?))*"
    r"|uv\s+run(?:\s+(?:--(?:with|project|directory|python|extra|group|package)\s+\S+"
    r"|--[\w-]+(?:=\S+)?))*"
    r"|poetry\s+run|cexec(?:\s+-\S+)*\s+\w[\w.-]*)\s+")
BLOCK_PREFIX_RE = re.compile(r"^(?:do|then|else|elif|fi|done|if|while|until|!)\s+"
                             r"|^[({})\\\s]+")
SH_C_RE = re.compile(r"^(?:\S*/)?(?:ba|z)?sh\s+(?:--?[\w-]+\s+)*?-[a-z]*c[a-z]*\s+")
ASSIGN_RE = re.compile(r"(?:(?:export|local|declare|readonly|typeset)(?:\s+-\w+)*\s+)?"
                       r"([A-Za-z_]\w*)\+?=")
FUNC_DEF_RE = re.compile(r"^(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{?(.*)$", re.S)
VAR_RE = re.compile(r"'[^']*'|\$\{(\w+)\}|\$(\w+)")
PROG_RE = re.compile(r"[\"']?(\$\{?\w+\}?|\[\[?|[\w./~+:@-]+)")
REDIR_PREFIX_RE = re.compile(r"^(?:\d*(?:>>?|<|&>)&?\s*\S+\s*)+")  # `done 2>/dev/null | head`
GIT_OPTS = r"(?:(?:-C|-c)\s+\S+\s+|--no-pager\s+|--(?:git-dir|work-tree)=\S+\s+)*"
GIT_SUB_RE = re.compile(r"git\s+" + GIT_OPTS + r"([a-z][a-z-]*)(.*)", re.S)
MAX_DEPTH = 4                  # nested `sh -c` / `$(…)` / function bodies walked


def _skip(s: str, i: int) -> int:
    """The index just past the quoted string, `$(…)` or backtick span that
    opens at s[i] — nested ones included, `$((…))` arithmetic too."""
    n = len(s)
    c = s[i]
    if c == "'":
        j = s.find("'", i + 1)
        return n if j < 0 else j + 1
    if c == "`":
        j = i + 1
        while j < n and s[j] != "`":
            j += 2 if s[j] == "\\" else 1
        return min(j + 1, n)
    if c == '"':
        j = i + 1
        while j < n and s[j] != '"':
            if s[j] == "\\":
                j += 2
            elif s[j] == "`" or s.startswith("$(", j):
                j = _skip(s, j)
            else:
                j += 1
        return min(j + 1, n)
    j, depth = i + 2, 1                # `$(`
    while j < n:
        ch = s[j]
        if ch == "\\":
            j += 2
            continue
        if ch in "'\"`" or s.startswith("$(", j):
            j = _skip(s, j)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return n


def _split(s: str, pipes: bool = False) -> list[str]:
    """`s` cut at its top-level step separators (`;` `&&` `||` `&` newline) —
    or, with `pipes`, at its pipe symbols — outside quotes, `$(…)` and
    backticks, with `#` comments dropped."""
    parts: list[str] = []
    buf: list[str] = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            buf.append(s[i:i + 2])
            i += 2
            continue
        if c in "'\"`" or s.startswith("$(", i):
            j = _skip(s, i)
            buf.append(s[i:j])
            i = j
            continue
        if c == "#" and (i == 0 or s[i - 1] in " \t\n;&|()"):
            j = s.find("\n", i)
            i = n if j < 0 else j
            continue
        cut = 0
        if pipes:
            if c == "|" and not s.startswith("||", i):
                cut = 2 if s.startswith("|&", i) else 1
        elif s.startswith(("&&", "||"), i):
            cut = 2
        elif c in ";\n":
            cut = 1
        elif c == "&" and s[i - 1:i] not in ("<", ">", "|") and s[i + 1:i + 2] != ">":
            cut = 1
        if cut:
            parts.append("".join(buf))
            buf = []
            i += cut
            continue
        buf.append(c)
        i += 1
    parts.append("".join(buf))
    return [x.strip() for x in parts if x.strip()]


def _word_end(s: str, i: int) -> int:
    """The index where the shell word starting at s[i] ends."""
    n = len(s)
    while i < n and not s[i].isspace():
        if s[i] == "\\":
            i += 2
        elif s[i] in "'\"`" or s.startswith("$(", i):
            i = _skip(s, i)
        else:
            i += 1
    return min(i, n)


def _unquote(w: str) -> str:
    """A shell word with its quoting removed."""
    out: list[str] = []
    q = ""
    i, n = 0, len(w)
    while i < n:
        c = w[i]
        if q == "'":
            if c == "'":
                q = ""
            else:
                out.append(c)
            i += 1
        elif q == '"':
            if c == "\\" and i + 1 < n and w[i + 1] in '"\\$`':
                out.append(w[i + 1])
                i += 2
            elif c == '"':
                q = ""
                i += 1
            else:
                out.append(c)
                i += 1
        elif c in "'\"":
            q = c
            i += 1
        elif c == "\\" and i + 1 < n:
            out.append(w[i + 1])
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _blank(s: str) -> str:
    """`s` with every quoted string emptied and every `$(…)` or backtick span
    replaced by `$_`, so a text test sees the shell and not its arguments —
    except a quoted redirect target, which is kept, unquoted."""
    out: list[str] = []
    last = ""
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            out.append(s[i:i + 2])
            last = "\\"
            i += 2
            continue
        if c in "'\"`" or s.startswith("$(", i):
            j = _skip(s, i)
            if last == ">":
                out.append(_unquote(s[i:j]))
            else:
                out.append("''" if c in "'\"" else "$_")
            last = "_"
            i = j
            continue
        out.append(c)
        if not c.isspace():
            last = c
        i += 1
    return "".join(out)


def _substitutions(s: str) -> list[str]:
    """The commands inside the `$(…)` and backtick spans of `s` — not inside
    single quotes, not `$((…))` arithmetic, not an escaped backtick."""
    out: list[str] = []
    dq = False
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
        elif c == '"':
            dq = not dq
            i += 1
        elif c == "'" and not dq:
            i = _skip(s, i)
        elif s.startswith("$((", i):
            i = _skip(s, i)
        elif s.startswith("$(", i) or c == "`":
            j = _skip(s, i)
            out.append(s[i + (2 if c == "$" else 1):j - 1])
            i = j
        else:
            i += 1
    return out


def _split_heredocs(cmd: str) -> tuple[str, str]:
    """(shell, bodies): the command with each heredoc body cut out — its
    opening left as HEREDOC_MARK, the rest of the opening line kept — and the
    bodies themselves."""
    bodies: list[str] = []

    def cut(m: re.Match) -> str:
        bodies.append(m.group(3))
        return f" {HEREDOC_MARK} {m.group(2)}"

    out = HEREDOC_RE.sub(cut, cmd)
    m = HEREDOC_OPEN_RE.search(out)       # unterminated (truncated transcript)
    if m:
        bodies.append(out[m.end():])
        out = f"{out[:m.start()]} {HEREDOC_MARK} {m.group(1)}"
    return out, "\n".join(bodies)


def _strip_heredocs(cmd: str) -> str:
    """The shell part of a command: heredoc bodies cut out."""
    return _split_heredocs(cmd)[0]


def bash_segments(cmd: str) -> list[str]:
    """One Bash command -> its shell steps, split on `;` `&&` `||` `&` and
    newlines but not inside quotes (a close-out `--headline "…"` spans lines),
    `$(…)`, backticks or a heredoc. Pipes are not steps: `grep x | head` is one
    read, `cat a; cat b` is two."""
    return _split(_strip_heredocs(cmd))


def _expand(s: str, env: dict[str, str]) -> str:
    """`$NAME` and `${NAME}` replaced by what the command assigned them —
    outside single quotes, and only a value that is no command substitution."""
    if not env:
        return s

    def sub(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        v = env.get(name) if name else None
        if v is None or "$(" in v or "`" in v:
            return m.group(0)
        return v

    return VAR_RE.sub(sub, s)


def _unwrap(s: str) -> str:
    """A step's command with what only runs it stripped: block keywords,
    `NAME=value` prefixes and wrappers — `timeout`, `env`, `xargs`, `uv run`,
    `cexec <tool>` and the like."""
    for _ in range(8):
        prev = s
        s = WRAPPER_RE.sub("", ENV_PREFIX_RE.sub("", BLOCK_PREFIX_RE.sub("", s.strip())))
        if s == prev:
            break
    return s


def _seg_prog(seg: str) -> str:
    """The program a shell step runs, normalised (`sed -n` and `git <sub>` are
    their own programs — one reads, the other may not)."""
    s = REDIR_PREFIX_RE.sub("", _unwrap(seg))
    m = PROG_RE.match(s)
    if not m:
        return ""
    prog = m.group(1).rsplit("/", 1)[-1]
    if prog == "sed":
        return "sed -n" if re.search(r"\bsed\s+-n\b", s) else "sed"
    if prog == "git":
        m2 = GIT_SUB_RE.match(s)
        return f"git {m2.group(1)}" if m2 else "git"
    return prog
