#!/usr/bin/env python3
"""The calls of Pilot's MCP tools the plugin makes — a loop's steps, a work item's
debrief, a repo's past timings — and what a Pilot takes of them.

Each is one JSON-RPC `tools/call`, with no `initialize` first (the server
keeps no session) and no MCP client: `urllib.request`, bounded at a timeout of
its own. That of `set_progress` is about TIMEOUT seconds, so a slow Pilot never
pushes `wait` past its budget. What a call came to is an `Answer`: a failure to
get one never raises, and no reason holds the token.

What the Pilot takes is read from the Pilot itself, its own `tools/list`
(`discover`), never from a version or a setting.

`seed_step_timings`, which `seed_timings.py` calls, sends up to SEED_MAX
timings a call, bounded at about SEED_TIMEOUT seconds. The credentials of a
call are those of the session that makes it (`credentials`). Stdlib only.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import NamedTuple

from pilot_steps import GATE_MARK_MINUTES, RUN, sanitize

TIMEOUT = 3          # seconds, the whole call: connect, send, answer
DEBRIEF_TIMEOUT = 15  # the debrief's one call, which no `wait` budget bounds
SEED_TIMEOUT = 30    # a seed's call of up to SEED_MAX timings
TOOL = "set_progress"
DEBRIEF_TOOL = "register_debrief"
SEED_TOOL = "seed_step_timings"
SEED_MAX = 1000
# The HTTP seam: `send` takes an opener of its own, and falls back to this
# one, looked up at the call so a suite can put a fake here.
OPENER = urllib.request.urlopen

OK = "ok"
REFUSED = "refused"
NO_ANSWER = "no_answer"


class Takes(NamedTuple):
    """What a Pilot takes beyond a step's code, label and state, as its own
    `tools/list` shows it: a step's `why` where `set_progress`'s steps have
    that field, the debrief where it lists DEBRIEF_TOOL, the debrief's
    `subject` and `completes` where DEBRIEF_TOOL has both fields, and its
    `figures` where DEBRIEF_TOOL has that field, and the seed where it lists
    SEED_TOOL."""
    why: bool = False
    debrief: bool = False
    subject: bool = False
    figures: bool = False
    seed: bool = False


NOTHING = Takes()


class Answer(NamedTuple):
    """What a call came to: `ok` — with, of a `set_progress`, the list as
    Pilot now holds it, of a `tools/list` (`discover`), what it takes, of a
    DEBRIEF_TOOL, the number of entries it stored, of a SEED_TOOL, the
    number of timings it wrote — `refused` with Pilot's reason, or
    `no_answer` with why none came."""
    kind: str
    steps: list | None = None
    reason: str = ""
    takes: Takes | None = None
    entries: int | None = None
    timings: int | None = None


class _NoAnswer(Exception):
    pass


def _post(method: str, params: dict, url: str, token: str,
          opener: Callable | None, timeout: float):
    """The JSON-RPC message answering one `method` call, None where the
    answer held none, read within about `timeout` seconds; `_NoAnswer` with
    the reason where no answer came."""
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params}).encode()
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    })
    deadline = time.monotonic() + timeout
    try:
        with (opener or OPENER)(request, timeout=timeout) as response:
            kind = (response.headers.get("Content-Type") or "").split(";")[0]
            if kind.strip().lower() == "application/json":
                return _json(response.read())
            return _event_stream_response(response, deadline)
    except urllib.error.HTTPError as e:
        raise _NoAnswer(_scrub(f"HTTP {e.code} {e.reason}", token)) from None
    except Exception as e:
        reason = getattr(e, "reason", None) or e
        raise _NoAnswer(_scrub(f"{type(e).__name__}: {reason}",
                               token)) from None


def credentials(environ=None) -> tuple[str, str]:
    """The session's Pilot, as `(url, token)`, from `PILOT_MCP_URL` and
    `PILOT_TOKEN` in `environ` (this process's environment where None);
    an empty text for either that is not set."""
    env = os.environ if environ is None else environ
    return env.get("PILOT_MCP_URL") or "", env.get("PILOT_TOKEN") or ""


def send(steps: list[dict], url: str, token: str,
         opener: Callable | None = None, timeout: float = TIMEOUT,
         why: bool = False, *, gate_mark_minutes: int = GATE_MARK_MINUTES,
         loop: str = RUN) -> Answer:
    """One `tools/call` of `set_progress` with the whole list, held to
    Pilot's limits (`sanitize`, which computes each step's mark now against
    `gate_mark_minutes` and gives a step with no kind its `loop`'s), each
    step's why with it only with `why`, and answered within about `timeout`
    seconds. Never raises; no reason holds the token."""
    try:
        message = _post("tools/call", {
            "name": TOOL, "arguments": {"steps": sanitize(
                steps, why, gate_mark_minutes=gate_mark_minutes, loop=loop)}},
            url, token, opener, timeout)
    except _NoAnswer as e:
        return Answer(NO_ANSWER, reason=str(e))
    return _answer(message, token)


def send_debrief(words: str, entries: list[dict], url: str, token: str,
                 opener: Callable | None = None,
                 timeout: float = DEBRIEF_TIMEOUT,
                 subject: str | None = None, completes: bool = True,
                 figures: str | None = None) -> Answer:
    """One `tools/call` of DEBRIEF_TOOL with the stage session's `words` and
    the run's `entries`, as given, with a `subject`, it and `completes`, and
    with `figures`, them: `ok` with the number Pilot stored, else `refused`
    or `no_answer` with the reason. Never raises; no reason holds the
    token."""
    arguments = {"debrief": words, "entries": entries}
    if subject is not None:
        arguments.update(subject=subject, completes=completes)
    if figures is not None:
        arguments["figures"] = figures
    try:
        message = _post("tools/call", {
            "name": DEBRIEF_TOOL, "arguments": arguments},
            url, token, opener, timeout)
    except _NoAnswer as e:
        return Answer(NO_ANSWER, reason=str(e))
    answer = _answer(message, token)
    if answer.kind != OK:
        return answer
    stored = answer.steps.get("entries") if isinstance(answer.steps, dict) \
        else None
    return Answer(OK, entries=stored if isinstance(stored, int) else None)


def seed_step_timings(timings: list[dict], url: str, token: str,
                      opener: Callable | None = None,
                      timeout: float = SEED_TIMEOUT) -> Answer:
    """One `tools/call` of SEED_TOOL with `timings`, as given — each a
    `key`, a `kind`, an `ended_at` as ISO text with its offset, a
    `duration` as an int and, where known, `listed_ahead` — answered within
    about `timeout` seconds: `ok` with the number Pilot wrote (`timings`),
    else `refused` with Pilot's reason (a work item with no repo, a key
    repeated, a tool it does not list) or `no_answer` with why none came.
    The credentials are `send`'s (`credentials`). ValueError for no
    timings or more than SEED_MAX, which the caller splits into calls;
    otherwise never raises, and no reason holds the token."""
    if not isinstance(timings, list) or not 1 <= len(timings) <= SEED_MAX:
        raise ValueError(f"a seed call takes 1 to {SEED_MAX} timings")
    try:
        message = _post("tools/call", {
            "name": SEED_TOOL, "arguments": {"timings": timings}},
            url, token, opener, timeout)
    except _NoAnswer as e:
        return Answer(NO_ANSWER, reason=str(e))
    answer = _answer(message, token)
    if answer.kind != OK:
        return answer
    content = answer.steps
    if not isinstance(content, dict):
        texts = [c.get("text") for c in (message["result"].get("content")
                                          or [])
                 if isinstance(c, dict) and c.get("type") == "text"]
        content = _json(texts[0]) if texts and isinstance(texts[0], str) \
            else None
    written = content.get("timings") if isinstance(content, dict) else None
    return Answer(OK, timings=written if isinstance(written, int)
                  and not isinstance(written, bool) else None)


def discover(url: str, token: str, opener: Callable | None = None,
             timeout: float = TIMEOUT) -> Answer:
    """One `tools/list` of the Pilot at `url`, answered within about
    `timeout` seconds: `ok` with what it takes (`Takes`), else `refused` or
    `no_answer` with the reason. Never raises; no reason holds the token."""
    try:
        message = _post("tools/list", {}, url, token, opener, timeout)
    except _NoAnswer as e:
        return Answer(NO_ANSWER, reason=str(e))
    if not isinstance(message, dict):
        return Answer(NO_ANSWER, reason="the answer held no JSON-RPC response")
    error = message.get("error")
    if error is not None:
        reason = error.get("message") if isinstance(error, dict) else None
        return Answer(REFUSED, reason=_scrub(str(reason or error), token))
    result = message.get("result")
    tools = result.get("tools") if isinstance(result, dict) else None
    if not isinstance(tools, list):
        return Answer(NO_ANSWER, reason="the answer listed no tools")
    named = {t.get("name"): t for t in tools if isinstance(t, dict)}
    return Answer(OK, takes=Takes(
        why=_steps_take_why(named.get(TOOL)), debrief=DEBRIEF_TOOL in named,
        subject=_debrief_takes_subject(named.get(DEBRIEF_TOOL)),
        figures=_debrief_takes_figures(named.get(DEBRIEF_TOOL)),
        seed=SEED_TOOL in named))


def _steps_take_why(tool) -> bool:
    """Whether `set_progress`'s input schema gives a step a `why`: a field
    of its `steps`' items, inline or through a `$ref` into its `$defs`."""
    try:
        schema = tool["inputSchema"]
        items = schema["properties"]["steps"]["items"]
        ref = items.get("$ref")
        if isinstance(ref, str):
            prefix = "#/$defs/"
            if not ref.startswith(prefix):
                return False
            items = schema["$defs"][ref[len(prefix):]]
        return "why" in items["properties"]
    except (KeyError, TypeError, AttributeError):
        return False


def _debrief_takes_subject(tool) -> bool:
    """Whether DEBRIEF_TOOL's input schema has both `subject` and
    `completes` among its fields."""
    try:
        fields = tool["inputSchema"]["properties"]
        return "subject" in fields and "completes" in fields
    except (KeyError, TypeError):
        return False


def _debrief_takes_figures(tool) -> bool:
    """Whether DEBRIEF_TOOL's input schema has `figures` among its
    fields."""
    try:
        fields = tool["inputSchema"]["properties"]
        return isinstance(fields, dict) and "figures" in fields
    except (KeyError, TypeError):
        return False


def _json(raw: bytes | str):
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _event_stream_response(response, deadline: float) -> dict | None:
    """The JSON-RPC response to id 1 out of a `text/event-stream` body, read
    line by line until it is parsed, the stream ends or `deadline` passes.
    An event is its `data:` lines joined with newlines, up to a blank line;
    any other field (`event:`, `id:`) and a comment are skipped, and a CRLF
    is a line end as a LF is."""
    data: list[str] = []
    while time.monotonic() < deadline:
        raw = response.readline()
        if not raw:
            break
        line = (raw.decode("utf-8", "replace") if isinstance(raw, bytes)
                else raw).rstrip("\r\n")
        if line:
            name, _, value = line.partition(":")
            if name == "data":
                data.append(value[1:] if value.startswith(" ") else value)
            continue
        message = _response_to_1(data)
        if message is not None:
            return message
        data = []
    return _response_to_1(data)


def _response_to_1(data: list[str]) -> dict | None:
    if not data:
        return None
    message = _json("\n".join(data))
    if isinstance(message, dict) and message.get("id") == 1 \
            and ("result" in message or "error" in message):
        return message
    return None


def _answer(message, token: str) -> Answer:
    if not isinstance(message, dict):
        return Answer(NO_ANSWER, reason="the answer held no JSON-RPC response")
    error = message.get("error")
    if error is not None:
        reason = error.get("message") if isinstance(error, dict) else None
        return Answer(REFUSED, reason=_scrub(str(reason or error), token))
    result = message.get("result")
    if not isinstance(result, dict):
        return Answer(NO_ANSWER, reason="the answer held no JSON-RPC response")
    if result.get("isError"):
        content = result.get("content")
        texts = [str(c.get("text")) for c in content
                 if isinstance(c, dict) and c.get("type") == "text"
                 and c.get("text")] if isinstance(content, list) else []
        return Answer(REFUSED, reason=_scrub(" ".join(texts) or "no reason given",
                                             token))
    return Answer(OK, steps=result.get("structuredContent"))


def _scrub(reason: str, token: str) -> str:
    return reason.replace(token, "<token>") if token else reason
