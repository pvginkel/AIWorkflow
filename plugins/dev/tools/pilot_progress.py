#!/usr/bin/env python3
"""A loop's steps, as Pilot shows them — the list and its two publishers.

The list, `progress` in a loop's state file, is pilot_steps.py's, and the
calls of Pilot are pilot_client.py's. The drivers send nothing: they hold no
Pilot credential, and a driver that outlives the session that started it
would hold a stale one. The loops' `wait` (detached_run.wait_on_driver) is what
publishes the list — that process is the Pilot session's own, so the token in
its environment is the live one — through `Publisher`. The other publisher is
plan_loop.py `progress`, the plan-slice session's publish of its grounding
steps before the plan loop exists: a process of the Pilot session too, so
its token is live as well, sending a list it is given, with no state file,
through `publish_steps`.

A publisher sends the whole list with one call of `set_progress`. Every step
goes with its `kind`, `marked` and `conversations`, and a done one with its
`duration`, to every Pilot: both of Pilot's stages take them. A step's `why`
goes only to a Pilot that takes it: one that refuses a step's unknown field
refuses the whole list over it. What the Pilot takes (`discover`) is asked
only where a step has a why to send. Publishing is best-effort and silent —
what it could not do goes to the slice's log once per kind per `wait` or
`publish_steps` call, nothing is printed, and nothing it raises reaches the
caller.

A work item's debrief is handed to Pilot from here too, once, at its stage's
end: one call of DEBRIEF_TOOL, made only where that Pilot's own
`tools/list` names it (`hand_off_debrief`), and what came of it goes to the
slice's log in one line. The debrief's `subject` and `completes` go with it
only where that same list gives DEBRIEF_TOOL both fields, as a step's why
goes only where `set_progress` gives a step one; the loop's figures go
likewise only where it gives DEBRIEF_TOOL a `figures` field.

Run on its own, over a slice folder's state file, with the session's
`PILOT_TOKEN` and `PILOT_MCP_URL`:

    pilot_progress.py publish <slice-dir> [--plan]

sends the list once as `wait` sends it, and prints what came of it in one
line. Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from pilot_client import (
    DEBRIEF_TOOL,
    NO_ANSWER,
    NOTHING,
    OK,
    REFUSED,
    Answer,
    Takes,
    _scrub,
    credentials,
    discover,
    send,
    send_debrief,
)
from pilot_steps import GATE_MARK_MINUTES, PLAN, RUN, has_why, sanitize

UNCONFIGURED = "unconfigured"
UNLISTED = "unlisted"
NOT_PUBLISHED = "Pilot progress not published"
NOT_LISTED = ("Pilot's tools not listed, so it was sent only what every Pilot "
              "takes")
NOT_TAKEN = "not_taken"
NOT_HANDED = "Debrief not handed to Pilot, kept in the slice's folder"
HANDED = "Debrief handed to Pilot"
REASON_MAX = 300


class _Sender:
    """A send of a list with its logging: the credentials from the
    sending process's own environment (`PILOT_TOKEN`, `PILOT_MCP_URL`), and
    each kind of failure — no credentials, no answer, a refusal, a
    `tools/list` that did not answer — put in the slice's log through
    `log_line` once per sender."""

    def __init__(self, log_line: Callable[[str], None], environ=None,
                 opener: Callable | None = None):
        self.log_line = log_line
        self.url, self.token = credentials(environ)
        self.opener = opener
        self.loop = RUN
        self.gate_mark_minutes = GATE_MARK_MINUTES
        self._logged: set[str] = set()
        self._takes: Takes | None = None

    def takes(self) -> Takes:
        """What this sender's Pilot takes (`discover`), asked once per
        sender once it answered, a refusal included; NOTHING with no
        credentials, and NOTHING where it gave no answer, asked again at the
        next call."""
        if self._takes is not None:
            return self._takes
        if not self.token or not self.url:
            return NOTHING
        answer = discover(self.url, self.token, self.opener)
        if answer.kind == OK:
            self._takes = answer.takes
            return self._takes
        self._note(UNLISTED, f"no answer from {self.url}: {answer.reason}"
                   if answer.kind == NO_ANSWER
                   else f"Pilot refused it: {answer.reason}", NOT_LISTED)
        if answer.kind == REFUSED:
            self._takes = NOTHING
        return NOTHING

    def _send(self, steps: list[dict]) -> Answer | None:
        """The answer to the send, or None with no credentials to send it.
        The steps' whys go with them where this Pilot takes them, which is
        asked only where a step has one."""
        if not self.token or not self.url:
            self._note(UNCONFIGURED, "no PILOT_TOKEN/PILOT_MCP_URL in this "
                                     "session's environment")
            return None
        why = has_why(steps) and self.takes().why
        answer = send(steps, self.url, self.token, self.opener, why=why,
                      gate_mark_minutes=self.gate_mark_minutes, loop=self.loop)
        if answer.kind == NO_ANSWER:
            self._note(NO_ANSWER, f"no answer from {self.url}: {answer.reason}")
        elif answer.kind == REFUSED:
            self._note(REFUSED, f"Pilot refused it: {answer.reason}")
        return answer

    def _note(self, kind: str, why: str, lead: str = NOT_PUBLISHED) -> None:
        if kind in self._logged:
            return
        self._logged.add(kind)
        why = " ".join(_scrub(why, self.token).split())
        if len(why) > REASON_MAX:
            why = why[:REASON_MAX - 1] + "…"
        try:
            self.log_line(f"{lead}: {why}")
        except Exception:
            pass


class Publisher(_Sender):
    """One `wait`'s publishing of the state file's list: built from the
    waiting process's own environment (`PILOT_TOKEN`, `PILOT_MCP_URL`) and
    told where the state file is and how to put a line in the slice's log.

    `publish` sends the list when it differs from the last one it tried to
    send, or always when forced — a failed send is not retried on an
    unchanged list; the next change, or `wait`'s forced last publish, tries
    again. A state file with no list (a driver started on an older plugin)
    sends and logs nothing. Each kind of failure — no credentials, no
    answer, a refusal — is logged once per publisher, so once per `wait`,
    and so is the miss of what the Pilot takes, asked once per publisher.

    Each step's mark is computed at the publish against `gate_mark_minutes`
    (the repo's `[progress] gate_mark_minutes`), so a gate still running
    marks its step as soon as it passes them; a step with no kind takes its
    `loop`'s, the plan's where the state file is plan_state.json unless
    `loop` says otherwise."""

    def __init__(self, state_path: Path, log_line: Callable[[str], None],
                 environ=None, opener: Callable | None = None,
                 gate_mark_minutes: int = GATE_MARK_MINUTES,
                 loop: str | None = None):
        super().__init__(log_line, environ, opener)
        self.state_path = Path(state_path)
        self.gate_mark_minutes = gate_mark_minutes
        self.loop = loop if loop is not None else (
            PLAN if self.state_path.name == "plan_state.json" else RUN)
        self._last: list[dict] | None = None

    def publish(self, force: bool = False) -> Answer | None:
        """The answer to the send this made, or None when it sent nothing."""
        try:
            return self._publish(force)
        except Exception:
            return None

    def _publish(self, force: bool) -> Answer | None:
        steps = self._read()
        if steps is None:
            return None
        if not force and steps == self._last:
            return None
        self._last = steps
        return self._send(steps)

    def _read(self) -> list[dict] | None:
        """The state file's list as a Pilot that takes the whys takes it, or
        None with no list."""
        try:
            state = json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return None
        progress = state.get("progress") if isinstance(state, dict) else None
        if not isinstance(progress, list):
            return None
        return sanitize(progress, why=True,
                        gate_mark_minutes=self.gate_mark_minutes,
                        loop=self.loop)


def hand_off_debrief(words: str, entries: list[dict],
                     log_line: Callable[[str], None], environ=None,
                     opener: Callable | None = None,
                     subject: str | None = None,
                     completes: bool = True,
                     figures: str | None = None) -> Answer | None:
    """The work item's debrief handed to Pilot, once: `words`, the stage
    session's own, and `entries`, held to Pilot's limits by the caller
    (debrief.for_pilot), sent with the credentials from this process's
    environment, and only where that Pilot's own `tools/list` names
    DEBRIEF_TOOL — one that does not would refuse the call as a tool it does
    not know. A `subject`, what the debrief is an account of, goes with
    `completes` only where that list gives DEBRIEF_TOOL both fields; to any
    other Pilot the debrief goes without them. The loop's `figures`, held to
    Pilot's limit by the caller, go likewise only where that list gives
    DEBRIEF_TOOL a `figures` field. What came of it, stored or
    why not, is one line through `log_line`. The answer of the last call
    made, or None with no credentials; never raises."""
    sender = _Sender(log_line, environ, opener)
    try:
        if not sender.token or not sender.url:
            sender._note(UNCONFIGURED, "no PILOT_TOKEN/PILOT_MCP_URL in this "
                                       "session's environment", NOT_HANDED)
            return None
        listed = discover(sender.url, sender.token, sender.opener)
        if listed.kind == NO_ANSWER:
            sender._note(UNLISTED, f"its tools not listed, no answer from "
                                   f"{sender.url}: {listed.reason}", NOT_HANDED)
            return listed
        if listed.kind == REFUSED:
            sender._note(UNLISTED, "its tools not listed, Pilot refused it: "
                                   f"{listed.reason}", NOT_HANDED)
            return listed
        if not listed.takes.debrief:
            sender._note(NOT_TAKEN, f"this Pilot lists no {DEBRIEF_TOOL}",
                         NOT_HANDED)
            return listed
        answer = send_debrief(
            words, entries, sender.url, sender.token, sender.opener,
            subject=subject if listed.takes.subject else None,
            completes=completes,
            figures=figures if listed.takes.figures else None)
        if answer.kind == NO_ANSWER:
            sender._note(NO_ANSWER, f"no answer from {sender.url}: "
                                    f"{answer.reason}", NOT_HANDED)
        elif answer.kind == REFUSED:
            sender._note(REFUSED, f"Pilot refused it: {answer.reason}",
                         NOT_HANDED)
        else:
            sender._note(OK, f"{answer.entries} entries stored"
                         if answer.entries is not None else "stored", HANDED)
        return answer
    except Exception:
        return None


def publish_steps(steps: list[dict], log_line: Callable[[str], None],
                  environ=None, opener: Callable | None = None,
                  loop: str = RUN,
                  gate_mark_minutes: int = GATE_MARK_MINUTES) -> Answer | None:
    """One send of `steps`, a list given rather than a state file's — the
    plan-slice session's grounding steps, before the plan loop exists
    (plan_loop.py `progress`), or the close-out's continuation's — with the
    publisher's ways: the credentials from this process's environment, the
    list held to Pilot's limits, a step with no kind given its `loop`'s,
    the whys where Pilot takes them, each kind of failure logged once
    through `log_line`. The answer, or None when nothing was sent; never
    raises."""
    try:
        sender = _Sender(log_line, environ, opener)
        sender.loop, sender.gate_mark_minutes = loop, gate_mark_minutes
        return sender._send(sanitize(steps, why=True, loop=loop,
                                     gate_mark_minutes=gate_mark_minutes))
    except Exception:
        return None


# -- run on its own ------------------------------------------------------------

def append_log_line(log_path: Path, text: str, tag: str) -> None:
    """One `[<tag>]` line in the slice's log, in the loops' line format, as
    one write on an O_APPEND descriptor, so a driver appending to the same
    file never splits it. A log that cannot be written loses the line."""
    line = f"[{datetime.now().strftime('%H:%M:%S')}] [{tag}] {text}\n".encode()
    try:
        fd = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except OSError:
        pass


def answer_line(answer: Answer) -> str:
    """What a send came to, in one line."""
    if answer.kind == OK:
        steps = answer.steps.get("steps") if isinstance(answer.steps, dict) \
            else None
        return f"ok: Pilot holds {len(steps)} steps" if isinstance(steps, list) \
            else "ok"
    return f"{answer.kind}: {answer.reason}"


def cmd_publish(args) -> int:
    """One forced publish of a slice folder's `progress`, as `wait` makes
    it, outside any loop: its misses in the folder's log, what came of it
    printed."""
    slice_dir = Path(args.slice_dir)
    state_name, log_name = (("plan_state.json", "plan_log.txt") if args.plan
                            else ("state.json", "log.txt"))
    if not (slice_dir / state_name).is_file():
        print(f"Error: no {state_name} in {slice_dir}", file=sys.stderr)
        return 2
    publisher = Publisher(slice_dir / state_name, lambda text: append_log_line(
        slice_dir / log_name, text, "publish"))
    answer = publisher.publish(force=True)
    if answer is not None:
        print(answer_line(answer))
    elif not publisher.token or not publisher.url:
        print("not sent: no PILOT_TOKEN/PILOT_MCP_URL in this environment")
    else:
        print(f"not sent: {state_name} holds no steps")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    publish_p = sub.add_parser(
        "publish", help="send a slice folder's steps to Pilot once, as a "
                        "loop's `wait` sends them, with the credentials in "
                        "this environment")
    publish_p.add_argument("slice_dir")
    publish_p.add_argument("--plan", action="store_true",
                           help="the plan loop's plan_state.json, not the "
                                "run's state.json")
    publish_p.set_defaults(func=cmd_publish)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
