"""Tests for pilot_progress — the publisher `wait` uses, the one-off publish of a list
given (`publish_steps`), the debrief's hand-off, and the command.

HTTP is faked at the opener seam: no test reaches a network. Stdlib only;
runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_pilot_progress.py` or via pytest.
"""

import io
import json
import sys
import tempfile
import urllib.error
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_client  # noqa: E402
import pilot_progress  # noqa: E402
import pilot_steps  # noqa: E402
from testkit_pilot import (  # noqa: E402
    ENTRIES,
    ENV,
    FIGURES,
    STEPS,
    SUBJECT,
    T0,
    TOKEN,
    URL,
    WHY,
    WHY_STEPS,
    FakeOpener,
    FakeResponse,
    listed,
    ok_stream,
    on_wire,
    sse,
    stored,
)

# -- the publisher ------------------------------------------------------------

def state_file(tmp, progress=STEPS, **extra):
    path = Path(tmp) / "state.json"
    state = dict(extra)
    if progress is not None:
        state["progress"] = progress
    path.write_text(json.dumps(state))
    return path


def publisher(path, opener, env=ENV):
    lines = []
    return pilot_progress.Publisher(path, lines.append, environ=env, opener=opener), lines


def test_the_publisher_sends_a_changed_list_and_a_forced_one():
    with tempfile.TemporaryDirectory() as tmp:
        path = state_file(tmp)
        opener = FakeOpener(lambda: ok_stream(STEPS))
        pub, lines = publisher(path, opener)
        assert pub.publish(force=True).kind == pilot_client.OK
        assert pub.publish() is None          # unchanged: nothing sent
        assert pub.publish(force=True).kind == pilot_client.OK
        changed = STEPS + [{"code": "test", "label": "Test phase",
                            "state": "pending"}]
        state_file(tmp, changed)
        assert pub.publish().kind == pilot_client.OK
        assert opener.sent() == [on_wire(STEPS), on_wire(STEPS),
                                 on_wire(changed)]
        assert lines == []


def test_each_failure_kind_is_logged_once_per_publisher():
    with tempfile.TemporaryDirectory() as tmp:
        path = state_file(tmp)
        refusal = {"jsonrpc": "2.0", "id": 1, "result": {
            "isError": True, "content": [{"type": "text", "text": "no\nway"}]}}
        opener = FakeOpener(
            urllib.error.URLError("refused"), urllib.error.URLError("again"),
            FakeResponse(sse([f"data: {json.dumps(refusal)}"])),
            FakeResponse(sse([f"data: {json.dumps(refusal)}"])),
            ok_stream(STEPS))
        pub, lines = publisher(path, opener)
        for _ in range(5):
            pub.publish(force=True)
        assert len(opener.requests) == 5
        assert lines == [
            f"Pilot progress not published: no answer from {URL}: "
            "URLError: refused",
            "Pilot progress not published: Pilot refused it: no way"]
        # a failed send is not retried on an unchanged list
        pub2, lines2 = publisher(path, FakeOpener(urllib.error.URLError("x")))
        pub2.publish(force=True)
        assert pub2.publish() is None
        assert len(pub2.opener.requests) == 1 and len(lines2) == 1


def test_a_state_with_no_list_sends_and_logs_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        opener = FakeOpener(ok_stream(STEPS))
        for path in (state_file(tmp, progress=None, run_phase="phases"),
                     state_file(tmp, progress={"not": "a list"}),
                     Path(tmp) / "missing.json"):
            for env in (ENV, {}):
                pub, lines = publisher(path, opener, env)
                assert pub.publish(force=True) is None
                assert lines == []
        path.write_text("{half")
        assert publisher(path, opener)[0].publish(force=True) is None
        path.write_text("[1, 2]")
        assert publisher(path, opener)[0].publish(force=True) is None
        assert opener.requests == []


def test_a_list_with_no_why_is_sent_with_no_question_of_what_pilot_takes():
    with tempfile.TemporaryDirectory() as tmp:
        opener = FakeOpener(lambda: ok_stream(STEPS))
        pub, lines = publisher(state_file(tmp), opener)
        assert pub.publish(force=True).kind == pilot_client.OK
        assert opener.methods() == ["tools/call"] and lines == []


def test_a_why_goes_only_to_a_pilot_that_takes_it_asked_once_per_publisher():
    later = WHY_STEPS + [{"code": "P1.review-2", "label": "P1 · review 2",
                          "state": "active"}]
    for takes in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            path = state_file(tmp, WHY_STEPS)
            opener = FakeOpener(listed(why=takes),
                                lambda: ok_stream(WHY_STEPS))
            pub, lines = publisher(path, opener)
            assert pub.publish(force=True).kind == pilot_client.OK
            state_file(tmp, later)
            assert pub.publish().kind == pilot_client.OK
            assert opener.methods() == ["tools/list", "tools/call",
                                        "tools/call"]
            assert opener.sent() == [pilot_steps.sanitize(WHY_STEPS, why=takes),
                                     pilot_steps.sanitize(later, why=takes)]
            assert ("why" in opener.sent()[0][2]) is takes
            assert lines == []
            # the next `wait`'s publisher asks again
            pub2, _ = publisher(path, opener)
            pub2.publish(force=True)
            assert opener.methods()[3:] == ["tools/list", "tools/call"]


def test_a_pilot_that_lists_no_tools_gets_the_steps_without_their_whys():
    later = WHY_STEPS + [{"code": "test", "label": "Test phase",
                          "state": "pending"}]
    with tempfile.TemporaryDirectory() as tmp:
        # no answer: logged once, and asked again at the next send
        path = state_file(tmp, WHY_STEPS)
        opener = FakeOpener(urllib.error.URLError("down"), ok_stream(STEPS),
                            listed(), lambda: ok_stream(STEPS))
        pub, lines = publisher(path, opener)
        assert pub.publish(force=True).kind == pilot_client.OK
        state_file(tmp, later)
        assert pub.publish().kind == pilot_client.OK
        assert opener.methods() == ["tools/list", "tools/call",
                                    "tools/list", "tools/call"]
        assert opener.sent() == [pilot_steps.sanitize(WHY_STEPS),
                                 pilot_steps.sanitize(later, why=True)]
        assert lines == [f"{pilot_progress.NOT_LISTED}: no answer from {URL}: "
                         "URLError: down"]
        assert lines[0].startswith("Pilot's tools not listed, so it was sent "
                                   "only what every Pilot takes: ")
        # a refusal is an answer: kept for the publisher, logged once
        path = state_file(tmp, WHY_STEPS)
        refusal = {"jsonrpc": "2.0", "id": 1,
                   "error": {"message": "Method not found"}}
        opener = FakeOpener(FakeResponse(sse([f"data: {json.dumps(refusal)}"])),
                            lambda: ok_stream(STEPS))
        pub, lines = publisher(path, opener)
        pub.publish(force=True)
        pub.publish(force=True)
        assert opener.methods() == ["tools/list", "tools/call", "tools/call"]
        assert opener.sent() == [pilot_steps.sanitize(WHY_STEPS)] * 2
        assert lines == [f"{pilot_progress.NOT_LISTED}: Pilot refused it: Method not found"]


def test_what_a_pilot_takes_is_asked_once_and_never_without_credentials():
    with tempfile.TemporaryDirectory() as tmp:
        opener = FakeOpener(listed(debrief=False))
        pub, lines = publisher(state_file(tmp), opener)
        assert pub.takes() == pilot_client.Takes(why=True)
        assert pub.takes() == pilot_client.Takes(why=True)
        assert opener.methods() == ["tools/list"] and lines == []
        pub, lines = publisher(state_file(tmp, WHY_STEPS), opener, env={})
        assert pub.takes() == pilot_client.NOTHING
        assert pub.publish(force=True) is None
        assert len(opener.requests) == 1
        assert lines == ["Pilot progress not published: no PILOT_TOKEN/"
                         "PILOT_MCP_URL in this session's environment"]


def test_no_credentials_is_logged_once_and_nothing_is_sent():
    with tempfile.TemporaryDirectory() as tmp:
        path = state_file(tmp)
        opener = FakeOpener(ok_stream(STEPS))
        for env in ({}, {"PILOT_TOKEN": TOKEN}, {"PILOT_MCP_URL": URL},
                    {"PILOT_TOKEN": "", "PILOT_MCP_URL": URL}):
            pub, lines = publisher(path, opener, env)
            pub.publish(force=True)
            pub.publish(force=True)
            assert lines == ["Pilot progress not published: no "
                             "PILOT_TOKEN/PILOT_MCP_URL in this session's "
                             "environment"], env
        assert opener.requests == []


def test_the_environment_is_read_from_the_process_by_default():
    with tempfile.TemporaryDirectory() as tmp:
        saved = pilot_client.os.environ
        pilot_client.os.environ = dict(ENV)
        try:
            pub = pilot_progress.Publisher(state_file(tmp), lambda line: None)
        finally:
            pilot_client.os.environ = saved
        assert (pub.token, pub.url) == (TOKEN, URL)
        saved_opener = pilot_client.OPENER
        opener = FakeOpener(ok_stream(STEPS))
        pilot_client.OPENER = opener
        try:
            assert pub.publish(force=True).kind == pilot_client.OK
        finally:
            pilot_client.OPENER = saved_opener
        assert len(opener.requests) == 1


def test_nothing_the_publisher_meets_escapes_it():
    def broken_log(line):
        raise OSError("log gone")

    class Weird(Exception):
        pass

    with tempfile.TemporaryDirectory() as tmp:
        path = state_file(tmp)
        pub = pilot_progress.Publisher(path, broken_log, environ=ENV,
                                       opener=FakeOpener(Weird("boom")))
        answer = pub.publish(force=True)
        assert answer.kind == pilot_client.NO_ANSWER and "Weird: boom" in answer.reason
        pub = pilot_progress.Publisher(path, broken_log, environ={})
        assert pub.publish(force=True) is None

        class Exploding:
            def __enter__(self):
                raise RuntimeError("no body")

            def __exit__(self, *exc):
                return False

        pub, lines = publisher(path, FakeOpener(Exploding))
        assert pub.publish(force=True).kind == pilot_client.NO_ANSWER
        assert lines and "RuntimeError: no body" in lines[0]
        # a reason is one line, whatever the answer held
        pub, lines = publisher(path, FakeOpener(
            urllib.error.URLError("two\nlines")))
        pub.publish(force=True)
        assert "\n" not in lines[0]


def test_the_publisher_marks_each_send_and_names_its_loop_by_its_file():
    with tempfile.TemporaryDirectory() as tmp:
        running = [pilot_steps.gate_started(pilot_steps.make_step("P1.code", "x", "active"),
                                            datetime.now().astimezone()
                                            .replace(year=2020).isoformat())]
        path = state_file(tmp, running)
        opener = FakeOpener(lambda: ok_stream([]))
        pub, _ = publisher(path, opener)
        pub.publish(force=True)
        pilot_progress.Publisher(path, print, environ=ENV, opener=opener,
                                 gate_mark_minutes=10**7).publish(force=True)
        assert [s[0]["marked"] for s in opener.sent()] == [True, False]
        # a step with no kind takes its loop's: the plan's by its file
        plan = Path(tmp) / "plan_state.json"
        plan.write_text(json.dumps({"progress": [
            {"code": "review", "label": "Plan · review", "state": "active"}]}))
        pilot_progress.Publisher(plan, print, environ=ENV, opener=opener).publish()
        pilot_progress.Publisher(path, print, environ=ENV, opener=opener).publish()
        assert opener.sent()[2][0]["kind"] == "plan-review"
        assert opener.sent()[3][0]["kind"] == "code-writer"


# -- a list given, with no state file ----------------------------------------

GROUNDING = [{"code": "ground", "label": "Plan · ground", "state": "active"},
             {"code": "write", "label": "Plan · write", "state": "pending"},
             {"code": "review", "label": "Plan · review", "state": "pending"}]


def test_publish_steps_sends_the_list_given_as_pilot_takes_it():
    lines = []
    opener = FakeOpener(lambda: ok_stream(GROUNDING))
    answer = pilot_progress.publish_steps(GROUNDING, lines.append, environ=ENV,
                                          opener=opener, loop="plan")
    assert (answer.kind, answer.steps) == (pilot_client.OK, {"steps": GROUNDING})
    assert opener.sent() == [on_wire(GROUNDING, "plan")] and lines == []
    assert [s["kind"] for s in opener.sent()[0]] == [
        "plan-grounding", "plan-writer", "plan-review"]
    [(request, _)] = opener.requests
    assert request.full_url == URL
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    # held to Pilot's limits: a start time and an over-long label are not sent
    given = [dict(GROUNDING[0], started=T0, label="g" * 121), *GROUNDING[1:]]
    pilot_progress.publish_steps(given, lines.append, environ=ENV, opener=opener)
    assert opener.sent()[1] == pilot_steps.sanitize(given) != given
    assert "started" not in opener.sent()[1][0]
    # the list it was given is left as it was
    assert given[0]["started"] == T0
    # a why, to a Pilot that takes it
    opener = FakeOpener(listed(), lambda: ok_stream(WHY_STEPS))
    pilot_progress.publish_steps(WHY_STEPS, lines.append, environ=ENV, opener=opener)
    assert opener.methods() == ["tools/list", "tools/call"]
    assert opener.sent() == [pilot_steps.sanitize(WHY_STEPS, why=True)]
    assert opener.sent()[0][2]["why"] == WHY and lines == []


def test_publish_steps_logs_why_it_could_not_publish_and_never_raises():
    refusal = {"jsonrpc": "2.0", "id": 1,
               "error": {"message": f"token {TOKEN}\nexpired"}}
    cases = [
        (ENV, FakeOpener(urllib.error.URLError("refused")), pilot_client.NO_ANSWER,
         f"Pilot progress not published: no answer from {URL}: "
         "URLError: refused"),
        (ENV, FakeOpener(FakeResponse(sse([f"data: {json.dumps(refusal)}"]))),
         pilot_client.REFUSED,
         "Pilot progress not published: Pilot refused it: token <token> "
         "expired"),
        (ENV, FakeOpener(urllib.error.URLError("x" * 400)), pilot_client.NO_ANSWER,
         None),
    ]
    for env, opener, kind, line in cases:
        lines = []
        answer = pilot_progress.publish_steps(GROUNDING, lines.append, environ=env,
                                              opener=opener)
        assert answer.kind == kind and len(opener.requests) == 1
        [logged] = lines
        assert TOKEN not in logged and "\n" not in logged
        if line is not None:
            assert logged == line
        else:
            assert len(logged) == len(pilot_progress.NOT_PUBLISHED) + 2 + pilot_progress.REASON_MAX
    opener = FakeOpener(ok_stream(GROUNDING))
    for env in ({}, {"PILOT_TOKEN": TOKEN}, {"PILOT_MCP_URL": URL}):
        lines = []
        assert pilot_progress.publish_steps(GROUNDING, lines.append, environ=env,
                                            opener=opener) is None
        assert lines == ["Pilot progress not published: no "
                         "PILOT_TOKEN/PILOT_MCP_URL in this session's "
                         "environment"], env
    assert opener.requests == []

    def broken_log(line):
        raise OSError("log gone")

    class Weird(Exception):
        pass

    answer = pilot_progress.publish_steps(GROUNDING, broken_log, environ=ENV,
                                          opener=FakeOpener(Weird("boom")))
    assert answer.kind == pilot_client.NO_ANSWER and "Weird: boom" in answer.reason
    assert pilot_progress.publish_steps(GROUNDING, broken_log, environ={}) is None
    # even a list that is not one, or an environment that cannot be read
    assert pilot_progress.publish_steps(GROUNDING, broken_log, environ=object()) is None
    assert pilot_progress.publish_steps(None, broken_log, environ={}) is None


def test_publish_steps_reads_the_process_environment_by_default():
    saved, saved_opener = pilot_client.os.environ, pilot_client.OPENER
    opener = FakeOpener(ok_stream(GROUNDING))
    pilot_client.os.environ, pilot_client.OPENER = dict(ENV), opener
    try:
        answer = pilot_progress.publish_steps(GROUNDING, lambda line: None, loop="plan")
    finally:
        pilot_client.os.environ, pilot_client.OPENER = saved, saved_opener
    assert answer.kind == pilot_client.OK and opener.sent() == [on_wire(GROUNDING,
                                                                        "plan")]



# -- the debrief's hand-off ---------------------------------------------------

def refused(text):
    message = {"jsonrpc": "2.0", "id": 1, "result": {
        "isError": True, "content": [{"type": "text", "text": text}]}}
    return FakeResponse(sse([f"data: {json.dumps(message)}"]))


def hand_off(opener, env=ENV, words="It went well.", **about):
    lines = []
    answer = pilot_progress.hand_off_debrief(words, ENTRIES, lines.append, environ=env,
                                             opener=opener, **about)
    return answer, lines


def test_the_debrief_is_one_call_of_register_debrief_to_a_pilot_that_lists_it():
    opener = FakeOpener(listed(), stored(2))
    answer, lines = hand_off(opener)
    assert (answer.kind, answer.entries) == (pilot_client.OK, 2)
    assert opener.methods() == ["tools/list", "tools/call"]
    body = json.loads(opener.requests[1][0].data)
    assert body["params"] == {"name": "register_debrief", "arguments": {
        "debrief": "It went well.", "entries": ENTRIES}}
    assert opener.requests[1][1] == pilot_client.DEBRIEF_TIMEOUT
    assert lines == ["Debrief handed to Pilot: 2 entries stored"]


def test_the_subject_and_completes_go_to_a_pilot_that_lists_them():
    for completes in (False, True):
        opener = FakeOpener(listed(), stored(2))
        answer, lines = hand_off(opener, subject=SUBJECT, completes=completes)
        assert (answer.kind, answer.entries) == (pilot_client.OK, 2)
        assert json.loads(opener.requests[1][0].data)["params"] == {
            "name": "register_debrief", "arguments": {
                "debrief": "It went well.", "entries": ENTRIES,
                "subject": SUBJECT, "completes": completes}}
        assert lines == ["Debrief handed to Pilot: 2 entries stored"]


def test_a_pilot_that_does_not_list_them_stores_the_debrief_as_before():
    for opener, about in (
            (FakeOpener(listed(subject=False), stored(2)),
             {"subject": SUBJECT, "completes": False}),
            (FakeOpener(listed(), stored(2)), {"completes": False}),
            (FakeOpener(listed(), stored(2)), {})):
        answer, lines = hand_off(opener, **about)
        assert (answer.kind, answer.entries) == (pilot_client.OK, 2), about
        assert json.loads(opener.requests[1][0].data)["params"] == {
            "name": "register_debrief", "arguments": {
                "debrief": "It went well.", "entries": ENTRIES}}, about
        assert lines == ["Debrief handed to Pilot: 2 entries stored"]
    # no subject, no `completes`: Pilot refuses it false without one
    opener = FakeOpener(stored(2))
    assert pilot_client.send_debrief("w", ENTRIES, URL, TOKEN, opener,
                                     completes=False).kind == pilot_client.OK
    assert json.loads(opener.requests[0][0].data)["params"]["arguments"] == {
        "debrief": "w", "entries": ENTRIES}


def test_the_figures_go_only_to_a_pilot_that_lists_them_apart_from_subject():
    about = {"subject": SUBJECT, "completes": True, "figures": FIGURES}
    base = {"debrief": "It went well.", "entries": ENTRIES}
    for takes, want in (
            # today's production Pilot: the arguments as they were
            ({}, {**base, "subject": SUBJECT, "completes": True}),
            ({"figures": True}, {**base, "subject": SUBJECT,
                                 "completes": True, "figures": FIGURES}),
            ({"subject": False, "figures": True},
             {**base, "figures": FIGURES}),
            ({"subject": False}, base)):
        opener = FakeOpener(listed(**takes), stored(2))
        answer, lines = hand_off(opener, **about)
        assert (answer.kind, answer.entries) == (pilot_client.OK, 2), takes
        assert json.loads(opener.requests[1][0].data)["params"] == {
            "name": "register_debrief", "arguments": want}, takes
        assert lines == ["Debrief handed to Pilot: 2 entries stored"]
    # a Pilot that lists figures, handed none, is sent none
    opener = FakeOpener(listed(figures=True), stored(2))
    hand_off(opener, subject=SUBJECT)
    assert "figures" not in json.loads(opener.requests[1][0].data)[
        "params"]["arguments"]


def test_a_pilot_that_lists_no_register_debrief_is_sent_none():
    opener = FakeOpener(listed(why=False, debrief=False))
    answer, lines = hand_off(opener)
    assert answer.kind == pilot_client.OK and opener.methods() == ["tools/list"]
    assert lines == ["Debrief not handed to Pilot, kept in the slice's folder: "
                     "this Pilot lists no register_debrief"]


def test_the_hand_off_says_in_one_line_why_it_handed_nothing():
    second = ("Cannot register the debrief of work item 7 because it has its "
              "debrief already")
    for opener, env, want in (
            (FakeOpener(listed()), {}, "no PILOT_TOKEN/PILOT_MCP_URL in this "
                                       "session's environment"),
            (FakeOpener(urllib.error.URLError("down")), ENV,
             f"its tools not listed, no answer from {URL}: URLError: down"),
            (FakeOpener(FakeResponse(json.dumps({
                "jsonrpc": "2.0", "id": 1,
                "error": {"code": -32600, "message": "no"}}),
                "application/json")), ENV,
             "its tools not listed, Pilot refused it: no"),
            (FakeOpener(listed(), urllib.error.URLError("gone")), ENV,
             f"no answer from {URL}: URLError: gone"),
            (FakeOpener(listed(), refused(second)), ENV,
             f"Pilot refused it: {second}")):
        answer, lines = hand_off(opener, env)
        assert lines == ["Debrief not handed to Pilot, kept in the slice's "
                         f"folder: {want}"], lines
        if not env:
            assert answer is None and opener.requests == []
        else:
            assert answer.kind in (pilot_client.NO_ANSWER, pilot_client.REFUSED)


def test_the_hand_off_never_raises_and_holds_no_token():
    def boom(*a, **k):
        raise RuntimeError("bad")
    answer, lines = hand_off(boom)
    assert answer.kind == pilot_client.NO_ANSWER and len(lines) == 1
    _, lines = hand_off(FakeOpener(listed(), refused(f"bad token {TOKEN}")))
    assert TOKEN not in lines[0] and "<token>" in lines[0]
    assert pilot_progress.hand_off_debrief("w", ENTRIES, lambda line: 1 / 0,
                                           environ=ENV, opener=FakeOpener(listed(),
                                                                          stored(2))) \
        .kind == pilot_client.OK


# -- run on its own -----------------------------------------------------------

def run_publish(argv, opener, env=ENV):
    saved, saved_opener, saved_out = pilot_client.os.environ, pilot_client.OPENER, sys.stdout
    pilot_client.os.environ, pilot_client.OPENER, sys.stdout = dict(env), opener, io.StringIO()
    try:
        code = pilot_progress.main(argv)
        return code, sys.stdout.getvalue()
    finally:
        pilot_client.os.environ, pilot_client.OPENER, sys.stdout = saved, saved_opener, saved_out


def test_publish_sends_a_folders_steps_once_with_their_whys_and_says_so():
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "state.json").write_text(json.dumps(
            {"progress": WHY_STEPS}))
        (Path(tmp) / "plan_state.json").write_text(json.dumps(
            {"progress": STEPS}))
        opener = FakeOpener(listed(), ok_stream(WHY_STEPS))
        assert run_publish(["publish", tmp], opener) == (
            0, "ok: Pilot holds 3 steps\n")
        assert opener.sent() == [on_wire(WHY_STEPS)]
        opener = FakeOpener(ok_stream(STEPS))
        assert run_publish(["publish", tmp, "--plan"], opener) == (
            0, "ok: Pilot holds 2 steps\n")
        assert opener.sent() == [on_wire(STEPS, "plan")]
        # a miss is printed and goes to the folder's log as `wait`'s does
        assert run_publish(["publish", tmp, "--plan"], FakeOpener(
            urllib.error.URLError("down"))) == (
            0, "no_answer: URLError: down\n")
        log = (Path(tmp) / "plan_log.txt").read_text()
        assert "] [publish] Pilot progress not published: no answer" in log
        assert run_publish(["publish", tmp], FakeOpener(listed()), env={}) \
            == (0, "not sent: no PILOT_TOKEN/PILOT_MCP_URL in this "
                   "environment\n")
        (Path(tmp) / "state.json").write_text("{}")
        assert run_publish(["publish", tmp], FakeOpener(listed())) == (
            0, "not sent: state.json holds no steps\n")
    with tempfile.TemporaryDirectory() as tmp:
        saved = sys.stderr
        sys.stderr = io.StringIO()
        try:
            assert run_publish(["publish", tmp], FakeOpener(listed()))[0] == 2
        finally:
            sys.stderr = saved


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
