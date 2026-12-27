"""The Pilot that a run's steps are published to, a clock that stands still or is moved on by
a session, the close-out's own step, and what a list of steps says. Stdlib only.
"""

import contextlib
import io
import json
import os
import time
import urllib.error
from datetime import datetime, timedelta

import loop_basics
import pilot_client
import pilot_steps
import step_lists
from testkit_driver import patched
from testkit_loop import call

PILOT_URL = "http://pilot.invalid/mcp"
PILOT_ENV = {"PILOT_TOKEN": "tok-wait", "PILOT_MCP_URL": PILOT_URL}


class PilotAnswer:
    """What Pilot's endpoint answers a call with: one event of a
    `text/event-stream` body."""

    def __init__(self, payload):
        self.headers = {"Content-Type": "text/event-stream"}
        self._body = io.BytesIO(
            f"event: message\ndata: {json.dumps(payload)}\n\n".encode())

    def readline(self):
        return self._body.readline()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakePilot:
    """Pilot's MCP endpoint at the opener seam: every call's list recorded,
    answered as `mode` says — taken (`ok`), refused, or not at all
    (`down`)."""

    def __init__(self, mode="ok"):
        self.mode = mode
        self.sent = []

    def __call__(self, request, timeout=None):
        steps = json.loads(request.data)["params"]["arguments"]["steps"]
        self.sent.append(steps)
        if self.mode == "down":
            raise urllib.error.URLError("connection refused")
        if self.mode == "refused":
            return PilotAnswer({"jsonrpc": "2.0", "id": 1, "result": {
                "isError": True,
                "content": [{"type": "text", "text": "steps: invalid"}]}})
        return PilotAnswer({"jsonrpc": "2.0", "id": 1, "result": {
            "structuredContent": {"steps": steps}}})


@contextlib.contextmanager
def pilot(mode="ok", env=None):
    """`wait` in a session whose environment holds `env` (Pilot's, by
    default), its calls going to a FakePilot."""
    fake = FakePilot(mode)
    environ = {k: v for k, v in os.environ.items()
               if k not in ("PILOT_TOKEN", "PILOT_MCP_URL")}
    environ.update(PILOT_ENV if env is None else env)
    with patched(os, environ=environ), \
            patched(pilot_client, OPENER=fake):
        yield fake


def steps_of(*codes, state="done"):
    return [{"code": c, "label": c, "state": state} for c in codes]


@contextlib.contextmanager
def fake_clock(start=None):
    """The driver's clock and the list's, standing still but where a test
    moves it on (`clock[0] += ...`): a duration is then what the test made
    it."""
    clock = [start or datetime(2026, 11, 20, 9, 0).astimezone()]
    with patched(loop_basics, _now_iso=lambda: clock[0].isoformat()), \
            patched(pilot_steps, _now=lambda: clock[0]):
        yield clock


def close_out_step(slice_dir, state):
    return call(step_lists.cmd_progress, slice_dir=str(slice_dir),
                close_out=state)


def sent_step(code, state, duration=None, conversations=(), label=None):
    """A step of the continuation's list as a publication sends it."""
    step = {"code": code, "label": label or {"close-out": "Close-out",
                                             "fixes": "Fixes"}[code],
            "state": state, "kind": code}
    if duration is not None:
        step["duration"] = duration
    return dict(step, marked=False, conversations=list(conversations))


def progress_of(state):
    return [(s["code"], s["state"]) for s in state["progress"]]


def whys(state):
    """The steps that carry a why, and the why each carries."""
    return {s["code"]: s["why"] for s in state["progress"] if "why" in s}


def advancing(clock, seconds, then=None):
    """A script step's effect: the session took `seconds` of the clock."""
    def effect(loop):
        clock[0] += timedelta(seconds=seconds)
        if then is not None:
            then(loop)
    return effect


# For a test that says a step took `0s`: on a busy node a faked one can take
# a second.
still_clock = patched(time, monotonic=lambda: 0.0)
