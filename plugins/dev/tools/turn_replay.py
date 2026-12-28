#!/usr/bin/env python3
"""One session transcript read into its turns: each turn's usage, its tool calls and the results
they got.

`replay(path)["turns"]` is what `turn_profile.classify_turns` takes. The labeller's engine
(labeller_engine.py) reads a transcript from a byte on, so `Replay` is the same reading a
record at a time. Stdlib only.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

from turn_steps import BASH_PATH_RE, DONE_RECORD_RE, WRITE_TOOLS

RESULT_PATH_CAP = 400      # paths kept per tool result, for the batching test
FAIL_HEAD = 600            # chars of a result inspected for a failure marker
RESULT_SCAN_CHARS = 40_000  # chars of a result scanned for the paths it revealed


# ---------------------------------------------------------------------------
# Transcript replay. The stream-json file logs each assistant message several
# times; a turn is one message id, with the tool results that followed it.
# ---------------------------------------------------------------------------

SYNTHETIC_MODEL = "<synthetic>"   # a message Claude Code wrote itself: no model call
NOT_A_PROMPT = ("<task-notification>", "<command-name>", "<local-command-caveat>",
                "<local-command-stdout>", "<local-command-stderr>", "[Request interrupted")


def _ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(UTC)
    except (ValueError, TypeError, AttributeError):
        return None


def _result_text(block) -> str:
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""


def _tool_key(name: str, inp: dict) -> str:
    """A short, comparable description of one tool call (what was read/run)."""
    if name in ("Read", "Edit", "Write", "MultiEdit", "NotebookEdit"):
        return inp.get("file_path") or inp.get("notebook_path") or "?"
    if name == "Bash":
        return (inp.get("command") or "")[:160]
    if name in ("Grep", "Glob"):
        return f"{inp.get('pattern', '')} in {inp.get('path', '.')}"
    if name in ("Agent", "Task"):
        return f"{inp.get('subagent_type', '?')}: {(inp.get('description') or '')[:80]}"
    return ""


def _keep_paths(seen: set[str], txt: str) -> None:
    """The paths a tool result put into context, up to RESULT_PATH_CAP of a turn's."""
    if len(seen) >= RESULT_PATH_CAP:
        return
    for m in BASH_PATH_RE.finditer(txt[:RESULT_SCAN_CHARS]):
        seen.add(str(Path(m.group(0))))
        if len(seen) >= RESULT_PATH_CAP:
            break


def _wrote_done_record(name: str, inp: dict) -> bool:
    """Whether a write tool's text carries a plan's done-record."""
    if name not in WRITE_TOOLS:
        return False
    texts = [inp.get("new_string"), inp.get("content"), inp.get("new_source")]
    texts += [e.get("new_string") for e in inp.get("edits") or [] if isinstance(e, dict)]
    return any(isinstance(x, str) and DONE_RECORD_RE.search(x) for x in texts)


def _user_text_kind(o: dict, txt: str) -> str | None:
    """What one user text is: `prompt` (the operator's, or a skill they
    invoked), `notification` (a background task's report) or None — Claude
    Code's own bookkeeping: a meta record, a compact summary, a local command
    and its output, an interruption."""
    if o.get("isMeta") or o.get("isCompactSummary"):
        return None
    s = txt.lstrip()
    if s.startswith("<task-notification>"):
        return "notification"
    return None if s.startswith(NOT_A_PROMPT) else "prompt"


class Replay:
    """`replay`'s reading, one parsed record at a time (`feed`), for a reader
    that goes on from a byte of the file rather than its start: the turns so
    far, the calls still owed their result (`pending`) and the turn a user
    text would mark `notified` (`awaiting`). Turns are numbered from
    `first_i`. The `on_*` methods are called at each step and do nothing
    here; a reader that labels the turns overrides them."""

    def __init__(self, first_i: int = 1):
        self.first_i = first_i
        self.turns: list[dict] = []
        self.by_id: dict[str, dict] = {}
        self.pending: dict[str, dict] = {}   # tool_use_id -> its call (awaiting its result)
        self.user_prompts = 0
        self.injected_chars = 0               # text blocks in user messages that are not results
        self.awaiting: dict | None = None     # the last turn, until a user text follows it

    # hooks
    def on_turn(self, turn: dict, o: dict) -> None:
        """A new turn, at the record that opened it."""

    def on_tool(self, rec: dict, inp: dict, turn: dict, o: dict) -> None:
        """A tool call added to `turn`."""

    def on_result(self, tid, rec: dict | None, txt: str, blk: dict, o: dict) -> None:
        """A tool result; `rec` is the call it answers, None for one no call awaits."""

    def on_text(self, o: dict, txt: str, kind: str | None, marked: dict | None) -> None:
        """A user text, of `_user_text_kind`'s kind; `marked` is the turn it
        settled `notified` on, if any."""

    def _user_text(self, o: dict, txt: str) -> int:
        kind = _user_text_kind(o, txt)
        marked = None
        if kind and self.awaiting is not None:
            marked = self.awaiting
            marked["notified"] = kind == "notification"
            self.awaiting = None
        self.on_text(o, txt, kind, marked)
        return kind == "prompt"

    def feed(self, o) -> None:
        """One record of the transcript, parsed."""
        if not isinstance(o, dict):
            return
        t = o.get("type")
        msg = o.get("message") or {}
        if t == "assistant":
            self._assistant(o, msg)
        elif t == "user":
            self._user(o, msg)

    def _assistant(self, o: dict, msg: dict) -> None:
        mid = msg.get("id")
        usage = msg.get("usage") or {}
        if msg.get("model") == SYNTHETIC_MODEL:
            return
        out = usage.get("output_tokens", 0) or 0
        think = (usage.get("output_tokens_details") or {}).get("thinking_tokens", 0) or 0
        if mid not in self.by_id:
            if not usage:
                return
            cc = usage.get("cache_creation") or {}
            turn = {
                "i": self.first_i + len(self.turns),
                "ts": _ts(o.get("timestamp")),
                "model": msg.get("model", "unknown"),
                "effort": o.get("effort"),
                "stop": msg.get("stop_reason"),
                "input": usage.get("input_tokens", 0) or 0,
                "cr": usage.get("cache_read_input_tokens", 0) or 0,
                "cw": usage.get("cache_creation_input_tokens", 0) or 0,
                "cw5m": cc.get("ephemeral_5m_input_tokens", 0) or 0,
                "cw1h": cc.get("ephemeral_1h_input_tokens", 0) or 0,
                "out": out,
                "think": think,
                "tools": [],       # [{name, key, id, result_chars, is_error, …}]
                "text_chars": 0,
                "result_chars": 0,  # tool results that followed this turn
                "res_paths": set(),  # paths those results put into context
                "notified": False,  # the next user text was a task notification
            }
            turn["ctx"] = turn["input"] + turn["cr"] + turn["cw"]
            self.by_id[mid] = turn
            self.turns.append(turn)
            self.awaiting = turn
            self.on_turn(turn, o)
        turn = self.by_id[mid]
        if usage:
            turn["out"] = max(turn["out"], out)
            turn["think"] = max(turn["think"], think)
        if msg.get("stop_reason"):
            turn["stop"] = msg["stop_reason"]
        for blk in msg.get("content") or []:
            if not isinstance(blk, dict):
                continue
            bt = blk.get("type")
            if bt == "tool_use":
                tid = blk.get("id")
                if any(x["id"] == tid for x in turn["tools"]):
                    continue
                name = blk.get("name", "?")
                inp = blk.get("input") or {}
                rec = {"name": name, "key": _tool_key(name, inp), "id": tid,
                       "cmd": (inp.get("command") or "") if name == "Bash" else "",
                       "result_chars": 0, "is_error": False, "res_head": "",
                       "background": bool(inp.get("run_in_background")),
                       "done": _wrote_done_record(name, inp)}
                turn["tools"].append(rec)
                if tid:
                    self.pending[tid] = rec
                self.on_tool(rec, inp, turn, o)
            elif bt == "text":
                turn["text_chars"] += len(blk.get("text", ""))

    def _user(self, o: dict, msg: dict) -> None:
        c = msg.get("content")
        if isinstance(c, str):
            self.user_prompts += self._user_text(o, c)
            return
        for blk in c or []:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "tool_result":
                self._tool_result(o, blk)
            elif blk.get("type") == "text":
                txt = blk.get("text", "")
                if "<system-reminder>" in txt or "<attachment" in txt:
                    self.injected_chars += len(txt)
                else:
                    self.user_prompts += self._user_text(o, txt)

    def _tool_result(self, o: dict, blk: dict) -> None:
        txt = _result_text(blk)
        n = len(txt)
        tid = blk.get("tool_use_id")
        rec = self.pending.pop(tid, None)
        if rec is not None:
            rec["result_chars"] += n
            rec["is_error"] = bool(blk.get("is_error"))
            if not rec["res_head"]:
                rec["res_head"] = txt[:FAIL_HEAD]
        # attribute to the last turn (results follow their turn)
        if self.turns:
            self.turns[-1]["result_chars"] += n
            _keep_paths(self.turns[-1]["res_paths"], txt)
        self.on_result(tid, rec, txt, blk, o)

    def result(self) -> dict:
        return {"turns": self.turns, "user_prompts": self.user_prompts,
                "injected_chars": self.injected_chars}


def replay(path: Path) -> dict:
    """One transcript -> ordered turns with usage, tool calls and their results.
    A record is one `\\n`-terminated line, so the file is read with
    newline="\\n": a line is cut nowhere else.

    A message logged several times is one turn, its input and cache tokens
    those of its first record; its output tokens are the most any record
    reports (a streamed message's count grows from record to record) and its
    stop reason the last one given. A `<synthetic>` message is no turn: no
    model was called. A turn is marked `notified` when the first user text
    after it was a background task's notification. `Replay` is the reading,
    a record at a time."""
    r = Replay()
    with path.open(errors="replace", newline="\n") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except json.JSONDecodeError:
                continue
            r.feed(o)
    return r.result()
