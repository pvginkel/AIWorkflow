#!/usr/bin/env python3
"""What a main transcript's own content says of the slice it served: the facts that the adoption
rules read (docs/labeller-rules.md § Work Units, *The groups*, R2 to R5).

`labeller_records.Records.named_from_facts` takes them. It stands apart from the run records, which
`stamps` reads with no transcript opened. Stdlib only.
"""

import json
import re

COMMIT_RE = re.compile(r"\bgit\b[^\n]*?\bcommit\b")
# The adoption rules' readings, as the prototype's `adopted_db` has them.
CMD_NAME_RE = re.compile(r"<command-name>/?([^<\s]+)</command-name>")
CMD_ARGS_RE = re.compile(r"<command-args>([^<]*)</command-args>")
WORKFLOW_COMMANDS = {"plan-slice", "run-slice", "close-out", "triage"}
NOT_PROMPTS = ("<task-notification>", "<local-command", "Caveat:", "[Request interrupted",
               "<system-reminder>", "<bash-input>", "<bash-stdout>")


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content
                         if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _text_lines(fh, size: int | None):
    """A binary file's lines as text, up to `size` bytes when it is given."""
    pos = 0
    for raw in fh:
        if size is not None:
            if pos >= size:
                return
            raw = raw[:size - pos]
        pos += len(raw)
        yield raw.decode("utf-8", "replace")


def read_facts(path, size: int | None = None) -> dict:
    """What the adoption rules read of a main transcript (R2 to R5): its working directory and
    entrypoint, its first person prompt and that prompt's command, its workflow commands, the
    runs of a slice loop its Bash calls make, read with `turn_shell`'s shell reading, and its
    Bash calls that commit, each its time and the text after `commit` (the prototype's).
    `size` reads the file as it stood when it was that long (the replay check's cuts)."""
    facts = {"cwd": None, "entrypoint": None, "first_prompt": None, "first_cmd": None,
             "cmds": [], "loops": [], "commits": []}
    with open(path, "rb") as fh:
        for line in _text_lines(fh, size):
            user = '"type":"user"' in line and '"tool_result"' not in line
            bash = '"name":"Bash"' in line and ("_loop.py" in line or "commit" in line)
            head = facts["cwd"] is None or facts["entrypoint"] is None
            if not (user or bash or head):
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(d, dict):
                continue
            if head:
                facts["cwd"] = facts["cwd"] or d.get("cwd")
                facts["entrypoint"] = facts["entrypoint"] or d.get("entrypoint")
            m = d.get("message") if isinstance(d.get("message"), dict) else {}
            if d.get("type") == "user" and user and not d.get("isMeta"):
                _read_prompt(facts, _person_text(d, m))
            elif d.get("type") == "assistant" and bash:
                _read_bash(facts, d, m)
    return facts


def _person_text(d: dict, m: dict) -> str:
    """The text a person gave in one user record, or none: a tool's result and a message of
    another origin are no person's."""
    content = m.get("content")
    if isinstance(content, list) and any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return ""
    origin = d.get("origin")
    if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
        return ""
    return _text_of(content).strip()


def _read_prompt(facts: dict, t: str) -> None:
    """A person's text into the facts: its workflow command, and the session's first prompt where
    it is that. Another command is no prompt."""
    if not t or t.startswith(NOT_PROMPTS):
        return
    cmd = None
    cn = CMD_NAME_RE.search(t[:600])
    if cn:
        name = cn.group(1)
        if ":" not in name and name not in WORKFLOW_COMMANDS:
            return
        ca = CMD_ARGS_RE.search(t)
        cmd = [name, (ca.group(1) if ca else "").strip()[:300]]
        facts["cmds"].append(cmd)
    if facts["first_prompt"] is None:
        facts["first_prompt"], facts["first_cmd"] = t[:600], cmd


def _read_bash(facts: dict, d: dict, m: dict) -> None:
    """An assistant record's Bash calls into the facts: the commit each makes, and the runs of a
    slice loop."""
    import turn_shell
    import turn_steps

    for b in m.get("content") or []:
        if not (isinstance(b, dict) and b.get("type") == "tool_use"
                and b.get("name") == "Bash"):
            continue
        command = str((b.get("input") or {}).get("command") or "")
        cm = COMMIT_RE.search(command)
        if cm:
            text = " ".join(command[cm.end():cm.end() + 800].split())[:300]
            facts["commits"].append([d.get("timestamp"), text])
        for seg in turn_shell.bash_segments(command):
            s = turn_shell._unwrap(seg)
            wm = turn_steps.WORKFLOW_RE.match(s)
            if wm and wm.group(1) in ("run_loop", "plan_loop"):
                rest = s[wm.end():]
                facts["loops"].append([wm.group(1), turn_steps._verb(rest), rest[:300]])
