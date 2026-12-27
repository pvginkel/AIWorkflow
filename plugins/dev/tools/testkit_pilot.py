"""The Pilot the suites of the steps, the client and the publishers share: its answers,
the opener that stands for the network, and a run's steps.
"""

import io
import json
from email.message import Message

import pilot_steps

URL = "http://pilot.invalid/mcp"
TOKEN = "tok-s3cret"
ENV = {"PILOT_TOKEN": TOKEN, "PILOT_MCP_URL": URL}


class FakeResponse:
    """What `urlopen` hands back: the Content-Type and a body read line by
    line or whole."""

    def __init__(self, body: str | bytes,
                 content_type="text/event-stream"):
        self.headers = Message()
        if content_type is not None:
            self.headers["Content-Type"] = content_type
        self._body = io.BytesIO(body.encode() if isinstance(body, str)
                                else body)

    def readline(self):
        return self._body.readline()

    def read(self):
        return self._body.read()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """An opener answering each call with the next of `answers` — a
    response, or an exception to raise — and recording each request."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []    # (request, timeout)

    def __call__(self, request, timeout=None):
        self.requests.append((request, timeout))
        answer = self.answers.pop(0) if len(self.answers) > 1 \
            else self.answers[0]
        if isinstance(answer, BaseException):
            raise answer
        if callable(answer):
            return answer()
        return answer

    def sent(self):
        """The step lists the `set_progress` calls carried."""
        return [json.loads(r.data)["params"]["arguments"]["steps"]
                for r, _ in self.requests
                if json.loads(r.data)["method"] == "tools/call"]

    def methods(self):
        return [json.loads(r.data)["method"] for r, _ in self.requests]


def result(steps):
    return {"jsonrpc": "2.0", "id": 1,
            "result": {"content": [{"type": "text",
                                    "text": json.dumps({"steps": steps})}],
                       "structuredContent": {"steps": steps}}}


def sse(*events):
    """A `text/event-stream` body of `events`, each a list of lines."""
    return "".join("\n".join(lines) + "\n\n" for lines in events)


def ok_stream(steps):
    return FakeResponse(sse(["event: message",
                             f"data: {json.dumps(result(steps))}"]))


STEPS = [{"code": "P1.code", "label": "P1 · First", "state": "done"},
         {"code": "P1.review", "label": "P1 · review", "state": "active"}]
# The same run a round later: its repeat round's step with its why.
WHY = "The reviewer found the beat's spec passing with the beat removed"
WHY_STEPS = [STEPS[0], dict(STEPS[1], state="done"),
             {"code": "P1.code-2", "label": "P1 · code 2", "state": "active",
              "why": WHY}]


def pilot_tools(why=True, debrief=True, subject=True, figures=False):
    """A Pilot's `tools/list`, as its MCP server lists the `pilot-work`
    tools: `set_progress`'s steps with a `why` where `why`, and
    `register_debrief` where `debrief`, its `subject` and `completes` where
    `subject` — a Pilot before the debrief's notice lists neither — and its
    `figures` where `figures`, which today's Pilot does not list."""
    step = {"properties": {
        "code": {"maxLength": 64, "minLength": 1, "type": "string"},
        "label": {"maxLength": 120, "minLength": 1, "type": "string"},
        "state": {"anyOf": [{"enum": ["pending", "active", "done"]},
                            {"type": "null"}], "default": None}},
        "required": ["code", "label"], "title": "Step", "type": "object"}
    if why:
        step["properties"]["why"] = {
            "anyOf": [{"maxLength": 120, "minLength": 1, "type": "string"},
                      {"type": "null"}], "default": None}
    tools = [
        {"name": "register_document", "inputSchema": {"type": "object"}},
        {"name": "set_progress", "inputSchema": {
            "$defs": {"Step": step},
            "properties": {"steps": {"items": {"$ref": "#/$defs/Step"},
                                     "maxItems": 100, "type": "array"}},
            "required": ["steps"], "type": "object"}},
        {"name": "set_progress_step", "inputSchema": {"type": "object"}}]
    if debrief:
        fields = {
            "debrief": {"maxLength": 16000, "minLength": 1, "type": "string"},
            "entries": {"items": {"$ref": "#/$defs/DebriefEntry"},
                        "maxItems": 500, "minItems": 1, "type": "array"}}
        if subject:
            fields["subject"] = {
                "anyOf": [{"maxLength": 120, "minLength": 1, "type": "string"},
                          {"type": "null"}], "default": None}
            fields["completes"] = {"default": True, "type": "boolean"}
        if figures:
            fields["figures"] = {
                "anyOf": [{"maxLength": 8000, "minLength": 1,
                           "type": "string"}, {"type": "null"}],
                "default": None}
        tools.append({"name": "register_debrief", "inputSchema": {
            "$defs": {"DebriefEntry": {"type": "object"}},
            "properties": fields, "required": ["debrief", "entries"],
            "type": "object"}})
    return tools


def listed(tools=None, **takes):
    message = {"jsonrpc": "2.0", "id": 1,
               "result": {"tools": pilot_tools(**takes) if tools is None
                          else tools}}
    return FakeResponse(sse(["event: message", f"data: {json.dumps(message)}"]))


# The kinds as Pilot's estimate takes them (D1), written out here so that a
# change to the module's map shows as a failure.
RUN_KINDS = {"code": "code-writer", "review": "review", "sweep": "sweep",
             "wrap-up": "wrap-up", "docs": "docs", "delivery": "delivery",
             "acceptance": "acceptance", "fixes": "fixes",
             "close-out": "close-out", "consult": "consult", "test": "test"}
PLAN_KINDS = {"ground": "plan-grounding", "write": "plan-writer",
              "review": "plan-review"}


def on_wire(steps, loop="run", **fields):
    """`steps` as `sanitize` sends them with nothing more to say: each with
    its kind from the map, unmarked, naming no conversation — `fields` over
    every step."""
    kinds = RUN_KINDS if loop == "run" else PLAN_KINDS
    out = []
    for s in steps:
        step = dict(s, marked=False, conversations=[])
        kind = kinds.get(pilot_steps.split_code(s["code"])[1])
        if kind is not None:
            step["kind"] = kind
        out.append(dict(step, **fields))
    return out


T0, T1 = "2026-11-04T09:00:00+01:00", "2026-11-04T09:30:00+01:00"

ENTRIES = [{"section": "P1 · First", "round": 1, "role": "Code writer",
            "duration": 540, "words": "It went."},
           {"section": "Completion check", "round": 1, "role": "Gate sweep",
            "duration": 600, "passed": True}]


def stored(n):
    message = {"jsonrpc": "2.0", "id": 1, "result": {
        "content": [{"type": "text", "text": json.dumps({"entries": n})}],
        "structuredContent": {"entries": n}}}
    return FakeResponse(sse(["event: message",
                             f"data: {json.dumps(message)}"]))


SUBJECT = "Slice 058 · The search page"

FIGURES = "- Phases: 2\n- Test phase: 1 round, 25m"
