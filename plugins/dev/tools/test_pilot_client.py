"""Tests for pilot_client — the one `set_progress` call that sends a loop's steps, the
debrief's and the seed's calls, and what a Pilot takes, read from its own list.

HTTP is faked at the opener seam: no test reaches a network. Stdlib only;
runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_pilot_client.py` or via pytest.
"""

import io
import json
import sys
import urllib.error
from email.message import Message
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_client  # noqa: E402
import pilot_steps  # noqa: E402
from testkit_pilot import (  # noqa: E402
    ENTRIES,
    ENV,
    FIGURES,
    STEPS,
    SUBJECT,
    TOKEN,
    URL,
    FakeOpener,
    FakeResponse,
    listed,
    ok_stream,
    on_wire,
    pilot_tools,
    result,
    sse,
    stored,
)

# -- the client ---------------------------------------------------------------

def test_the_request_is_one_tools_call_of_set_progress():
    opener = FakeOpener(ok_stream(STEPS))
    answer = pilot_client.send(STEPS, URL, TOKEN, opener)
    assert answer == pilot_client.Answer(pilot_client.OK, {"steps": STEPS}, "")
    [(request, timeout)] = opener.requests
    assert request.full_url == URL
    assert request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert request.get_header("Accept") == "application/json, text/event-stream"
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "set_progress",
                   "arguments": {"steps": on_wire(STEPS)}}}
    assert timeout == pilot_client.TIMEOUT == 3


def test_the_event_stream_is_read_for_the_response_to_id_1():
    """An `event:` line, CRLF line ends, a response split over several
    `data:` lines and a notification ahead of it: the event that answers
    id 1 is the one taken."""
    notification = {"jsonrpc": "2.0", "method": "notifications/message",
                    "params": {"level": "info", "data": "working"}}
    lines = json.dumps(result(STEPS), indent=1).splitlines()
    body = ("event: message\r\n"
            f"data: {json.dumps(notification)}\r\n\r\n"
            "event: message\r\n"
            + "".join(f"data: {line}\r\n" for line in lines)
            + "\r\n"
            + "data: never read\r\n\r\n")
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(FakeResponse(body)))
    assert (answer.kind, answer.steps) == (pilot_client.OK, {"steps": STEPS})
    # `data:` with no space after it, and a stream that ends with no blank
    # line after its last event
    body = f"data:{json.dumps(result(STEPS))}"
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(FakeResponse(body)))
    assert answer.kind == pilot_client.OK


def test_a_json_answer_is_the_response_itself():
    response = FakeResponse(json.dumps(result(STEPS)),
                            content_type="application/json; charset=utf-8")
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(response))
    assert (answer.kind, answer.steps) == (pilot_client.OK, {"steps": STEPS})


def test_is_error_is_a_refusal_with_its_text():
    refusal = {"jsonrpc": "2.0", "id": 1, "result": {
        "isError": True,
        "content": [{"type": "text", "text": "steps[1].code: too long"},
                    {"type": "image", "data": "x"},
                    {"type": "text", "text": "and one more"}]}}
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(
        FakeResponse(sse([f"data: {json.dumps(refusal)}"]))))
    assert answer == pilot_client.Answer(pilot_client.REFUSED, None,
                                         "steps[1].code: too long and one more")


def test_a_json_rpc_error_is_a_refusal():
    error = {"jsonrpc": "2.0", "id": 1,
             "error": {"code": -32602, "message": "Unknown tool: set_progress"}}
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(
        FakeResponse(sse([f"data: {json.dumps(error)}"]))))
    assert answer == pilot_client.Answer(pilot_client.REFUSED, None, "Unknown tool: set_progress")


def http_error(code, msg):
    return urllib.error.HTTPError(URL, code, msg, Message(), io.BytesIO(b""))


def test_no_answer_is_every_failure_to_get_one():
    cases = [
        (http_error(406, "Not Acceptable"), "HTTP 406 Not Acceptable"),
        (http_error(400, "Invalid Content-Type header"),
         "HTTP 400 Invalid Content-Type header"),
        (http_error(401, "Unauthorized"), "HTTP 401 Unauthorized"),
        (http_error(503, "Service Unavailable"), "HTTP 503"),
        (urllib.error.URLError(ConnectionRefusedError(111, "refused")),
         "URLError"),
        (TimeoutError("timed out"), "TimeoutError: timed out"),
        (ConnectionResetError(104, "Connection reset by peer"),
         "Connection reset"),
    ]
    for error, why in cases:
        answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(error))
        assert answer.kind == pilot_client.NO_ANSWER, error
        assert why in answer.reason, (error, answer.reason)
    # an answer that holds no response to id 1
    for body in ("", sse(['data: {"jsonrpc": "2.0", "method": "ping"}']),
                 sse(["data: not json"]),
                 sse(['data: {"jsonrpc": "2.0", "id": 2, "result": {}}'])):
        answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(FakeResponse(body)))
        assert answer.kind == pilot_client.NO_ANSWER, body
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(
        FakeResponse("<html>", content_type="application/json")))
    assert answer.kind == pilot_client.NO_ANSWER
    # past the deadline nothing more is read
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(ok_stream(STEPS)),
                               timeout=0)
    assert answer.kind == pilot_client.NO_ANSWER


def test_no_reason_holds_the_token():
    for error in (urllib.error.URLError(f"bad header Bearer {TOKEN}"),
                  RuntimeError(TOKEN)):
        answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(error))
        assert answer.kind == pilot_client.NO_ANSWER and TOKEN not in answer.reason
    refusal = {"jsonrpc": "2.0", "id": 1,
               "error": {"message": f"token {TOKEN} expired"}}
    answer = pilot_client.send(STEPS, URL, TOKEN, FakeOpener(
        FakeResponse(sse([f"data: {json.dumps(refusal)}"]))))
    assert answer.kind == pilot_client.REFUSED and TOKEN not in answer.reason


def test_the_list_is_held_to_pilots_limits_before_it_is_sent():
    steps = [
        {"code": "", "label": "no code", "state": "done"},
        {"code": "x" * 65, "label": "code too long", "state": "done"},
        {"code": "x" * 64, "label": "code at the limit", "state": "done"},
        {"code": "P1.code", "label": "", "state": "done"},
        {"code": "P1.code", "label": "repeated", "state": "active"},
        {"code": "P1.review", "label": "y" * 121, "state": "active"},
        {"code": "test", "label": "Test phase", "state": "failed"},
        {"code": "docs", "label": "z" * 120},
        "not a step",
        {"label": "no code at all"},
    ]
    assert pilot_steps.sanitize(steps) == on_wire([
        {"code": "x" * 64, "label": "code at the limit", "state": "done"},
        {"code": "P1.code", "label": "P1.code", "state": "done"},
        {"code": "P1.review", "label": "y" * 119 + "…", "state": "active"},
        {"code": "test", "label": "Test phase"},
        {"code": "docs", "label": "z" * 120},
    ])
    many = [{"code": f"s{i}", "label": f"step {i}", "state": "done"}
            for i in range(101)]
    kept = pilot_steps.sanitize(many)
    assert len(kept) == 100 and kept[0]["code"] == "s1" \
        and kept[-1]["code"] == "s100"
    assert pilot_steps.sanitize(None) == [] and pilot_steps.sanitize({"steps": []}) == []
    opener = FakeOpener(ok_stream([]))
    pilot_client.send(steps, URL, TOKEN, opener)
    assert opener.sent() == [pilot_steps.sanitize(steps)]


def test_a_why_is_sent_only_when_asked_and_held_to_pilots_limits():
    steps = [
        {"code": "a", "label": "A", "state": "done", "why": " one\n line "},
        {"code": "b", "label": "B", "state": "done", "why": "  "},
        {"code": "c", "label": "C", "state": "active", "why": "x" * 130},
        {"code": "d", "label": "D", "why": 5},
        {"code": "e", "label": "E", "state": "pending"},
    ]
    bare = on_wire([{"code": "a", "label": "A", "state": "done"},
                    {"code": "b", "label": "B", "state": "done"},
                    {"code": "c", "label": "C", "state": "active"},
                    {"code": "d", "label": "D"},
                    {"code": "e", "label": "E", "state": "pending"}])
    assert pilot_steps.sanitize(steps) == bare
    with_whys = pilot_steps.sanitize(steps, why=True)
    assert [s.get("why") for s in with_whys] == [
        "one line", None, "x" * 119 + "…", None, None]
    assert [{k: v for k, v in s.items() if k != "why"} for s in with_whys] \
        == bare
    assert pilot_steps.has_why(steps) and not pilot_steps.has_why(bare)
    assert not pilot_steps.has_why([steps[1], steps[3], "not a step"])
    opener = FakeOpener(lambda: ok_stream([]))
    pilot_client.send(steps, URL, TOKEN, opener)
    pilot_client.send(steps, URL, TOKEN, opener, why=True)
    assert opener.sent() == [bare, with_whys]


# -- what a Pilot takes -------------------------------------------------------

def test_discover_reads_what_a_pilot_takes_from_its_own_tools_list():
    opener = FakeOpener(listed())
    answer = pilot_client.discover(URL, TOKEN, opener)
    assert answer == pilot_client.Answer(
        pilot_client.OK, takes=pilot_client.Takes(why=True, debrief=True, subject=True))
    [(request, timeout)] = opener.requests
    assert json.loads(request.data) == {
        "jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
    assert request.full_url == URL and request.get_method() == "POST"
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert request.get_header("Accept") == "application/json, text/event-stream"
    assert timeout == pilot_client.TIMEOUT
    # a Pilot that takes none of them, and each read apart
    for takes, want in (
            ({"why": False, "debrief": False}, pilot_client.NOTHING),
            ({"why": False}, pilot_client.Takes(debrief=True, subject=True)),
            ({"debrief": False}, pilot_client.Takes(why=True)),
            ({"subject": False}, pilot_client.Takes(why=True, debrief=True))):
        assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(**takes))).takes \
            == want, takes
    assert pilot_client.NOTHING == pilot_client.Takes(why=False, debrief=False, subject=False)
    # a schema with the step inline, and a JSON answer
    inline = [{"name": "set_progress", "inputSchema": {"properties": {
        "steps": {"items": {"properties": {"code": {}, "why": {}}}}}}}]
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(inline))).takes == \
        pilot_client.Takes(why=True)
    body = json.dumps({"jsonrpc": "2.0", "id": 1,
                       "result": {"tools": pilot_tools()}})
    assert pilot_client.discover(URL, TOKEN, FakeOpener(FakeResponse(
        body, content_type="application/json"))).takes == \
        pilot_client.Takes(why=True, debrief=True, subject=True)


def test_the_debrief_takes_a_subject_only_where_both_its_fields_are_listed():
    def takes(schema):
        tools = [{"name": "register_debrief", "inputSchema": schema}]
        return pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes
    both = {"debrief": {}, "entries": {}, "subject": {}, "completes": {}}
    assert takes({"properties": both}) == pilot_client.Takes(debrief=True, subject=True)
    for schema in (
            {"properties": {"debrief": {}, "entries": {}, "subject": {}}},
            {"properties": {"debrief": {}, "entries": {}, "completes": {}}},
            {"properties": {"debrief": {}, "entries": {}}},
            {"$defs": {"Arguments": {"properties": both}}},
            {"properties": []}, {}, "not a schema", None):
        assert takes(schema) == pilot_client.Takes(debrief=True), schema
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(
        [{"name": "register_debrief"}]))).takes == pilot_client.Takes(debrief=True)


def test_the_debrief_takes_figures_only_where_its_field_is_listed():
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(figures=True))).takes \
        == pilot_client.Takes(why=True, debrief=True, subject=True, figures=True)
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(
        subject=False, figures=True))).takes == pilot_client.Takes(
        why=True, debrief=True, figures=True)
    # today's Pilot: subject and completes, no figures
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed())).takes.figures is False
    assert pilot_client.NOTHING.figures is False

    def takes(schema):
        tools = [{"name": "register_debrief", "inputSchema": schema}]
        return pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes
    assert takes({"properties": {"debrief": {}, "entries": {},
                                 "figures": {}}}) == pilot_client.Takes(
        debrief=True, figures=True)
    for schema in (
            {"properties": {"debrief": {}, "entries": {}}},
            {"$defs": {"Arguments": {"properties": {"figures": {}}}}},
            {"properties": ["figures"]}, {"properties": "figures"},
            {}, "not a schema", None):
        assert takes(schema) == pilot_client.Takes(debrief=True), schema
    for tools in ([{"name": "register_debrief"}], ["register_debrief"], [],
                  [{"name": "set_progress", "inputSchema": {"properties": {
                      "figures": {}}}}]):
        assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes \
            .figures is False, tools


def test_a_schema_that_does_not_give_a_step_a_why_takes_none():
    step = {"properties": {"code": {}, "why": {}}}
    for schema in (
            {},
            {"properties": {"steps": {"items": {"$ref": "#/definitions/Step"}}},
             "definitions": {"Step": step}},
            {"properties": {"steps": {"items": {"$ref": "#/$defs/Missing"}}},
             "$defs": {"Step": step}},
            {"properties": []},
            "not a schema"):
        tools = [{"name": "set_progress", "inputSchema": schema}]
        assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes == \
            pilot_client.NOTHING, schema
    for tools in ([{"name": "set_progress"}], ["set_progress"], []):
        assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes == \
            pilot_client.NOTHING, tools


def test_discover_says_why_where_no_list_came():
    refusal = {"jsonrpc": "2.0", "id": 1,
               "error": {"code": -32601, "message": f"no list for {TOKEN}"}}
    assert pilot_client.discover(URL, TOKEN, FakeOpener(FakeResponse(sse([
        f"data: {json.dumps(refusal)}"])))) == pilot_client.Answer(
        pilot_client.REFUSED, reason="no list for <token>")
    no_tools = {"jsonrpc": "2.0", "id": 1, "result": {}}
    for answer, reason in (
            (urllib.error.URLError("down"), "URLError: down"),
            (http_error(502, "Bad Gateway"), "HTTP 502 Bad Gateway"),
            (RuntimeError(TOKEN), "RuntimeError: <token>"),
            (FakeResponse(sse(["data: not json"])),
             "the answer held no JSON-RPC response"),
            (FakeResponse(sse([f"data: {json.dumps(no_tools)}"])),
             "the answer listed no tools")):
        assert pilot_client.discover(URL, TOKEN, FakeOpener(answer)) == pilot_client.Answer(
            pilot_client.NO_ANSWER, reason=reason), answer


def test_send_debrief_carries_figures_only_when_given():
    for figures, want in ((None, {"debrief": "w", "entries": ENTRIES}),
                          (FIGURES, {"debrief": "w", "entries": ENTRIES,
                                     "figures": FIGURES})):
        opener = FakeOpener(stored(2))
        assert pilot_client.send_debrief("w", ENTRIES, URL, TOKEN, opener,
                                         figures=figures).kind == pilot_client.OK
        assert json.loads(opener.requests[0][0].data)["params"][
            "arguments"] == want, figures
    opener = FakeOpener(stored(2))
    pilot_client.send_debrief("w", ENTRIES, URL, TOKEN, opener, subject=SUBJECT,
                              completes=False, figures=FIGURES)
    assert json.loads(opener.requests[0][0].data)["params"]["arguments"] == {
        "debrief": "w", "entries": ENTRIES, "subject": SUBJECT,
        "completes": False, "figures": FIGURES}


# -- the seed client (AIWF-196) -----------------------------------------------

TIMINGS = [{"key": "specs/001_invented/run/P1.code", "kind": "code-writer",
            "ended_at": "2026-10-03T14:05:00+00:00", "duration": 540,
            "listed_ahead": True},
           {"key": "specs/001_invented/plan/write", "kind": "plan-writer",
            "ended_at": "2026-10-02T09:00:00+02:00", "duration": 300}]


def seeded_answer(n, structured=True):
    result = {"content": [{"type": "text",
                           "text": json.dumps({"timings": n})}]}
    if structured:
        result["structuredContent"] = {"timings": n}
    return FakeResponse(sse([f"data: {json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': result})}"]))


def test_the_seed_is_one_call_of_seed_step_timings_as_send_makes_it():
    opener = FakeOpener(seeded_answer(2))
    url, token = pilot_client.credentials(ENV)
    assert (url, token) == (URL, TOKEN)
    assert pilot_client.credentials({}) == ("", "")
    answer = pilot_client.seed_step_timings(TIMINGS, url, token, opener)
    assert (answer.kind, answer.timings) == (pilot_client.OK, 2)
    [(request, timeout)] = opener.requests
    assert timeout == pilot_client.SEED_TIMEOUT == 30
    assert request.full_url == URL
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert json.loads(request.data) == {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "seed_step_timings",
                   "arguments": {"timings": TIMINGS}}}
    # an answer with the count in its text alone
    answer = pilot_client.seed_step_timings(TIMINGS, URL, TOKEN, FakeOpener(
        seeded_answer(2, structured=False)))
    assert (answer.kind, answer.timings) == (pilot_client.OK, 2)
    # the seed's default opener is the module's seam, as `send`'s is
    saved = pilot_client.OPENER
    pilot_client.OPENER = FakeOpener(seeded_answer(1))
    try:
        assert pilot_client.seed_step_timings(TIMINGS[:1], URL, TOKEN).timings == 1
    finally:
        pilot_client.OPENER = saved


def test_the_seed_says_why_it_wrote_nothing_and_holds_no_token():
    refusal = {"jsonrpc": "2.0", "id": 1, "result": {
        "isError": True, "content": [{"type": "text", "text":
                                      "work item 7 has no repo"}]}}
    answer = pilot_client.seed_step_timings(TIMINGS, URL, TOKEN, FakeOpener(
        FakeResponse(sse([f"data: {json.dumps(refusal)}"]))))
    assert (answer.kind, answer.reason) == (pilot_client.REFUSED,
                                            "work item 7 has no repo")
    unknown = {"jsonrpc": "2.0", "id": 1,
               "error": {"message": f"Unknown tool for {TOKEN}"}}
    answer = pilot_client.seed_step_timings(TIMINGS, URL, TOKEN, FakeOpener(
        FakeResponse(sse([f"data: {json.dumps(unknown)}"]))))
    assert answer.kind == pilot_client.REFUSED and TOKEN not in answer.reason
    answer = pilot_client.seed_step_timings(TIMINGS, URL, TOKEN, FakeOpener(
        http_error(403, f"no turn {TOKEN}")))
    assert answer.kind == pilot_client.NO_ANSWER and TOKEN not in answer.reason
    for wrong in ([], [TIMINGS[0]] * 1001, None):
        try:
            pilot_client.seed_step_timings(wrong, URL, TOKEN, FakeOpener(
                seeded_answer(0)))
        except ValueError:
            pass
        else:
            raise AssertionError(f"{wrong!r:.30} was sent")
    pilot_client.seed_step_timings([TIMINGS[0]] * 1000, URL, TOKEN, FakeOpener(
        seeded_answer(1000)))


def test_discover_says_whether_a_pilot_lists_the_seed():
    tools = pilot_tools()
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(tools))).takes.seed \
        is False
    seeding = tools + [{"name": "seed_step_timings",
                        "inputSchema": {"type": "object"}}]
    assert pilot_client.discover(URL, TOKEN, FakeOpener(listed(seeding))).takes.seed


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    failures = 0
    for _fn in _tests:
        try:
            _fn()
            print(f"ok  {_fn.__name__}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
