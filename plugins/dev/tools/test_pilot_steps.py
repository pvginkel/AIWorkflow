"""Tests for pilot_steps — a loop's steps, the helpers that edit the list, each step's
clock and mark, and the list as Pilot takes it.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_pilot_steps.py` or via pytest.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_client  # noqa: E402
import pilot_steps  # noqa: E402
from testkit_pilot import (  # noqa: E402
    PLAN_KINDS,
    RUN_KINDS,
    STEPS,
    T0,
    T1,
    TOKEN,
    URL,
    WHY,
    FakeOpener,
    ok_stream,
    on_wire,
)


def test_a_code_names_its_phase_kind_and_round():
    code = pilot_steps.step_code
    assert [code("code", 1, "3"), code("code", 2, "3"), code("review", 1, "3a"),
            code("review", 2, "3a"), code("sweep"), code("sweep", 2),
            code("consult"), code("test"), code("test", 2), code("docs"),
            code("wrap-up"), code("ground"), code("write"), code("write", 2),
            code("review")] == [
        "P3.code", "P3.code-2", "P3a.review", "P3a.review-2", "sweep",
        "sweep-2", "consult", "test", "test-2", "docs", "wrap-up", "ground",
        "write", "write-2", "review"]
    assert pilot_steps.PLAN_KINDS == ("ground", "write", "review")
    try:
        code("merge")
    except ValueError:
        pass
    else:
        raise AssertionError("a kind outside the set was given a code")
    assert pilot_steps.phase_of("P3a.review-2") == "3a"
    assert pilot_steps.phase_of("review-2") is None
    assert [pilot_steps.split_code(c) for c in (
        "P3a.review-2", "P3.code", "sweep", "consult-12", "wrap-up",
        "write-2")] == [
        ("3a", "review", 2), ("3", "code", 1), (None, "sweep", 1),
        (None, "consult", 12), (None, "wrap-up", 1), (None, "write", 2)]
    assert pilot_steps.clip_label("a" * 121) == "a" * 119 + "…"
    assert pilot_steps.clip_label("a" * 120) == "a" * 120


def codes(steps):
    return [(s["code"], s["state"]) for s in steps]


def seeded():
    return (pilot_steps.phase_steps("1", "First") + pilot_steps.phase_steps("2", "Second")
            + [pilot_steps.make_step("review", "Slice review"),
               pilot_steps.make_step("test", "Test phase"),
               pilot_steps.make_step("wrap-up", "Wrap-up")])


def test_start_makes_one_step_active_in_the_order_taken():
    base = seeded()
    assert base[0] == {"code": "P1.code", "label": "P1 · First",
                       "state": "pending", "kind": "code-writer"}
    steps = pilot_steps.start(base, "P1.code", "P1 · First")
    steps = pilot_steps.start(steps, "P1.code-2", "P1 · code 2")
    assert codes(steps)[:3] == [("P1.code", "done"), ("P1.code-2", "active"),
                                ("P2.code", "pending")]
    steps = pilot_steps.start(steps, "P1.code-3", "P1 · code 3")
    assert codes(steps) == [
        ("P1.code", "done"), ("P1.code-2", "done"), ("P1.code-3", "active"),
        ("P2.code", "pending"), ("review", "pending"), ("test", "pending"),
        ("wrap-up", "pending")]
    # a step on the list keeps its place, its label the one given
    again = pilot_steps.start(steps, "P2.code", "P2 · Second, renamed")
    assert codes(again)[2:4] == [("P1.code-3", "done"), ("P2.code", "active")]
    assert again[3]["label"] == "P2 · Second, renamed"
    # the slice review's next round goes in before the closing steps
    again = pilot_steps.start(pilot_steps.start(again, "review", "Slice review"), "review-2",
                              "Slice review 2")
    assert codes(again)[4:6] == [("review", "done"), ("review-2", "active")]
    # nothing pending: at the end
    done = pilot_steps.finish_phase(pilot_steps.finish_phase(steps, "1"), "2")
    for code in ("review", "test", "wrap-up"):
        done = pilot_steps.finish_step(done, code)
    assert pilot_steps.start(done, "sweep", "Gate sweep")[-1] == {
        "code": "sweep", "label": "Gate sweep", "state": "active",
        "kind": "sweep"}
    # the edits leave the list they were given as it was
    assert base == seeded()


def test_a_started_step_carries_its_time_and_a_resume_restarts_it():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", T0)
    assert steps[0] == {"code": "P1.code", "label": "P1 · First",
                        "state": "active", "kind": "code-writer",
                        "started": T0}
    # a new step, and a step started again, take the time given; the one
    # the new step finished stops its clock at it
    steps = pilot_steps.start(steps, "P1.code-2", "P1 · code 2", T1)
    assert steps[1]["started"] == T1 and steps[0]["started"] == T0
    assert (steps[0]["spent"], steps[0]["duration"]) == (1800, 1800)
    assert pilot_steps.start(steps, "P1.code-2", "P1 · code 2", T0)[1]["started"] == T0
    # no time given, none recorded and none dropped
    assert "started" not in pilot_steps.start(seeded(), "P1.code", "P1 · First")[0]
    assert pilot_steps.start(steps, "P1.code-2", "P1 · code 2")[1]["started"] == T1
    # the resume: the active step alone, a done one and a pending one not
    restarted = pilot_steps.restart_clock(steps, "later")
    assert [s.get("started") for s in restarted[:3]] == [T0, "later", None]
    assert pilot_steps.restart_clock(seeded(), "later") == seeded()
    # Pilot never sees it
    assert pilot_steps.sanitize(steps)[1] == on_wire([
        {"code": "P1.code-2", "label": "P1 · code 2", "state": "active"}])[0]


def test_a_why_is_one_line_held_to_pilots_limit():
    assert pilot_steps.clip_why("  The gate\n went   red\t") == "The gate went red"
    assert pilot_steps.clip_why("w" * 120) == "w" * 120
    assert pilot_steps.clip_why("w" * 121) == "w" * 119 + "…"
    assert pilot_steps.WHY_MAX == 120
    for nothing in ("", " \n\t", None, 7, ["a"]):
        assert pilot_steps.clip_why(nothing) is None, nothing


def test_a_step_carries_its_why_and_a_restart_without_one_keeps_it():
    assert pilot_steps.make_step("P1.code-2", "P1 · code 2", why=" The gate\nwent red ") \
        == {"code": "P1.code-2", "label": "P1 · code 2", "state": "pending",
            "why": "The gate went red", "kind": "code-writer"}
    assert pilot_steps.make_step("P1.code", "P1 · First", why=" ") == \
        pilot_steps.make_step("P1.code", "P1 · First")
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First")
    steps = pilot_steps.start(steps, "P1.code-2", "P1 · code 2", T0, why=WHY)
    assert steps[1] == {"code": "P1.code-2", "label": "P1 · code 2",
                        "state": "active", "started": T0, "why": WHY,
                        "kind": "code-writer"}
    # started again: without a why it keeps its own, with one it takes it
    assert pilot_steps.start(steps, "P1.code-2", "P1 · code 2", T1)[1]["why"] == WHY
    assert pilot_steps.start(steps, "P1.code-2", "P1 · code 2",
                             why="Another")[1]["why"] == "Another"
    # past the limit, cut as Pilot would refuse it whole
    assert pilot_steps.start(seeded(), "sweep-2", "Gate sweep 2", why="x" * 200)[0][
        "why"] == "x" * 119 + "…"
    # what finishes a step leaves its why
    for edit in (pilot_steps.finish_active, lambda s: pilot_steps.finish_phase(s, "1")):
        assert edit(steps)[1]["why"] == WHY


def test_a_step_is_taken_once_started():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First")
    assert pilot_steps.taken(steps, "P1.code")
    # seeded but not reached, and not on the list at all
    assert not pilot_steps.taken(steps, "P1.review")
    assert not pilot_steps.taken(steps, "P1.code-2")
    # done, it is still a step that was started
    assert pilot_steps.taken(pilot_steps.finish_active(steps), "P1.code")


def test_the_active_summary_names_the_phase_the_step_and_its_minutes():
    now = datetime.fromisoformat("2026-11-04T10:12:30+01:00")

    def summary(code, started=T0, state="active"):
        step = {"code": code, "label": "x", "state": state}
        if started is not None:
            step["started"] = started
        return pilot_steps.active_summary([{"code": "P1.code", "label": "x",
                                            "state": "done"}, step], now)

    assert [summary("P4.code"), summary("P4.review-2"), summary("P3a.code-3"),
            summary("sweep-2"), summary("consult"), summary("test"),
            summary("docs"), summary("wrap-up"), summary("write-2"),
            summary("review")] == [
        "P4 code, 1h12m", "P4 review r2, 1h12m", "P3a code r3, 1h12m",
        "sweep r2, 1h12m", "consult, 1h12m", "test, 1h12m", "docs, 1h12m",
        "wrap-up, 1h12m", "write r2, 1h12m", "review, 1h12m"]
    assert [summary("P4.code", started) for started in (
        "2026-11-04T10:00:00+01:00", "2026-11-04T09:12:00Z",
        "2026-11-04T10:12:00+01:00", "2026-11-04T10:20:00+01:00",
        "2026-11-03T09:00:00+01:00")] == [
        "P4 code, 12m", "P4 code, <1m", "P4 code, <1m", "P4 code, <1m",
        "P4 code, 25h12m"]
    # an older loop's step, or a time that does not read: no elapsed
    for started in (None, "", "yesterday", "2026-11-04T09:00:00", 1730710000):
        assert summary("P4.code", started) == "P4 code", started
    # no active step, or no list: nothing to say
    assert summary("P4.code", state="done") is None
    for steps in (None, [], {"steps": []}, ["P4.code"], [{"state": "active"}]):
        assert pilot_steps.active_summary(steps, now) is None, steps
    # the clock's own default is the local time, offset and all
    assert pilot_steps.active_summary(
        [{"code": "test", "label": "x", "state": "active",
          "started": datetime.now().astimezone().isoformat()}]) == "test, <1m"


def test_the_active_step_is_the_one_started_last_or_none():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First")
    assert pilot_steps.active_step(steps)["code"] == "P1.code"
    assert pilot_steps.active_step(pilot_steps.start(steps, "review", "Slice review"))[
        "code"] == "review"
    for none in (seeded(), pilot_steps.finish_active(steps), [], None, "x",
                 [None, "x"]):
        assert pilot_steps.active_step(none) is None, none


def test_finishing_marks_the_active_step_or_a_whole_phase_done():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First")
    assert codes(pilot_steps.finish_active(steps))[0] == ("P1.code", "done")
    steps = pilot_steps.start(steps, "P1.code-2", "P1 · code 2")
    assert codes(pilot_steps.finish_phase(steps, "1"))[:3] == [
        ("P1.code", "done"), ("P1.code-2", "done"), ("P2.code", "pending")]
    assert codes(pilot_steps.finish_step(steps, "wrap-up"))[-1] == ("wrap-up", "done")


def test_a_phase_goes_in_before_the_first_later_or_closing_pending_step():
    order = ["1", "1a", "2", "3"]
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First")
    # P3 appended at the end of the plan: before the closing steps
    out = pilot_steps.insert_phase(steps, "3", "Third", order)
    assert [c for c, _ in codes(out)] == [
        "P1.code", "P2.code", "P3.code", "review", "test", "wrap-up"]
    # P1a, between P1 and P2 in the plan: before P2's pending steps
    out = pilot_steps.insert_phase(steps, "1a", "Between", order)
    assert [c for c, _ in codes(out)][:3] == ["P1.code", "P1a.code",
                                              "P2.code"]
    assert out[1] == {"code": "P1a.code", "label": "P1a · Between",
                      "state": "pending", "kind": "code-writer"}
    # a phase stamped done goes in done; with nothing pending, at the end
    finished = [dict(s, state="done") for s in steps]
    out = pilot_steps.insert_phase(finished, "3", "Third", order, done=True)
    assert codes(out)[-1:] == [("P3.code", "done")]
    assert pilot_steps.has_phase(out, "3") and not pilot_steps.has_phase(steps, "3")


# -- the kinds (D1) -----------------------------------------------------------

def test_one_map_gives_each_loops_step_its_kind_the_plans_review_apart():
    assert pilot_steps.KIND_MAP == {"run": RUN_KINDS, "plan": PLAN_KINDS}
    assert [pilot_steps.kind_of(c) for c in (
        "P3.code", "P3a.code-2", "P3.review", "P3a.review-2", "sweep",
        "sweep-2", "wrap-up", "docs-2", "delivery-2", "acceptance", "fixes",
        "close-out")] == [
        "code-writer", "code-writer", "review", "review", "sweep", "sweep",
        "wrap-up", "docs", "delivery", "acceptance", "fixes", "close-out"]
    # an older run's steps keep their kinds, and with them their history
    assert [pilot_steps.kind_of(c) for c in ("consult-2", "test-2")] == [
        "consult", "test"]
    assert [pilot_steps.kind_of(c, "plan") for c in (
        "ground", "write", "write-2", "review", "review-3")] == [
        "plan-grounding", "plan-writer", "plan-writer", "plan-review",
        "plan-review"]
    assert pilot_steps.kind_of("review") == "review" != pilot_steps.kind_of("review", "plan")
    # a name its loop lacks, or no code: no kind
    for code, loop in (("ground", "run"), ("sweep", "plan"), ("merge", "run"),
                       ("", "run"), (None, "plan")):
        assert pilot_steps.kind_of(code, loop) is None, (code, loop)
    try:
        pilot_steps.kind_of("review", "triage")
    except ValueError:
        pass
    else:
        raise AssertionError("a loop outside the two was given a kind")
    # close-out is a code of the run's, and the codes are as they were
    assert pilot_steps.step_code("close-out") == "close-out"
    assert pilot_steps.split_code("close-out-2") == (None, "close-out", 2)
    # the steps carry it, in the loop their caller names
    assert pilot_steps.make_step("review", "Plan · review", loop="plan")["kind"] == \
        "plan-review"
    assert pilot_steps.make_step("review", "x")["kind"] == "review"
    assert "kind" not in pilot_steps.make_step("merge", "x")
    plan = pilot_steps.start([pilot_steps.make_step("write", "Plan · write", loop="plan")],
                             "write-2", "Plan · write 2", T0, loop="plan")
    assert [s["kind"] for s in plan] == ["plan-writer", "plan-writer"]
    # a phase is its code step alone (0.10.145): the review is the slice's
    assert [s["kind"] for s in pilot_steps.phase_steps("2", "Second")] == [
        "code-writer"]


# -- the step clock (AIWF-198) ------------------------------------------------

def at(minutes, seconds=0.0):
    """T0 plus `minutes` (and `seconds`), as the ISO text a step keeps."""
    from datetime import timedelta
    return (datetime.fromisoformat(T0)
            + timedelta(minutes=minutes, seconds=seconds)).isoformat()


def step_of(steps, code):
    return next(s for s in steps if s["code"] == code)


def test_a_finished_step_carries_its_whole_seconds_as_an_int():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.start(steps, "P1.code-2", "P1 · code 2", at(12, 30.7))
    code = step_of(steps, "P1.code")
    assert code["duration"] == 750 and type(code["duration"]) is int
    assert code["state"] == "done" and code["started"] == at(0)
    steps = pilot_steps.finish_active(steps, at(20))
    assert step_of(steps, "P1.code-2")["duration"] == 449
    # what is done stays as it was: a second finish changes nothing
    assert pilot_steps.finish_phase(steps, "1", at(90)) == pilot_steps.finish_phase(
        steps, "1", at(30))
    assert step_of(pilot_steps.finish_phase(steps, "1", at(90)), "P1.code-2")[
        "duration"] == 449


def test_a_pause_keeps_its_time_out_of_the_step():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.pause(steps, at(10), reason="halt")
    code = step_of(steps, "P1.code")
    assert (code["state"], code["paused"], code["spent"]) == (
        "active", "halt", 600) and "started" not in code
    assert pilot_steps.active_summary(steps, datetime.fromisoformat(at(35))) == \
        "P1 code, 10m"
    # a pause of a paused step, or of none, changes nothing
    assert pilot_steps.pause(steps, at(20)) == steps
    steps = pilot_steps.resume(steps, at(40))
    assert step_of(steps, "P1.code")["started"] == at(40)
    assert "paused" not in step_of(steps, "P1.code")
    steps = pilot_steps.finish_active(steps, at(50))
    assert step_of(steps, "P1.code")["duration"] == 20 * 60


def test_a_paused_step_stays_beside_the_step_started_and_runs_again_after():
    """The close-out's continuation: its own step paused while `fixes`
    runs, so that each kind keeps its own length."""
    steps = pilot_steps.start([], "close-out", "Close-out", at(0))
    steps = pilot_steps.pause(steps, at(5), "close-out", reason="fixes")
    steps = pilot_steps.start(steps, "fixes", "Fixes", at(5))
    assert [(s["code"], s["state"]) for s in steps] == [
        ("close-out", "active"), ("fixes", "active")]
    assert pilot_steps.active_step(steps)["code"] == "fixes"
    # a halt inside the fixes pass pauses and lifts the fixes step alone
    halted = pilot_steps.pause(steps, at(10), reason="halt")
    assert step_of(halted, "fixes")["paused"] == "halt"
    lifted = pilot_steps.resume(halted, at(30), reason="halt")
    assert step_of(lifted, "close-out")["paused"] == "fixes"
    assert step_of(lifted, "fixes")["started"] == at(30)
    steps = pilot_steps.finish_step(lifted, "fixes", at(45))
    assert step_of(steps, "fixes")["duration"] == 20 * 60
    steps = pilot_steps.resume(steps, at(45), "close-out")
    steps = pilot_steps.finish_step(steps, "close-out", at(55))
    assert step_of(steps, "close-out")["duration"] == 15 * 60


def test_a_bank_and_a_resume_keep_the_whole_of_the_step():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    # a clean exit banks it; the time the run stood stopped is not the step's
    exited = pilot_steps.bank(steps, at(10))
    assert step_of(exited, "P1.code")["spent"] == 600
    assert "started" not in step_of(exited, "P1.code")
    resumed = pilot_steps.restart_clock(exited, at(60))
    assert step_of(resumed, "P1.code")["started"] == at(60)
    assert step_of(pilot_steps.finish_active(resumed, at(70)), "P1.code")[
        "duration"] == 1200
    # a kill: banked up to the old driver's last sign of life
    resumed = pilot_steps.restart_clock(steps, at(60), last_seen=at(15))
    assert step_of(resumed, "P1.code")["spent"] == 900
    assert step_of(pilot_steps.finish_active(resumed, at(65)), "P1.code")[
        "duration"] == 1200
    # no sign of life: the open stretch is lost, the banked seconds are not
    resumed = pilot_steps.restart_clock(pilot_steps.restart_clock(exited, at(60)), at(100))
    assert step_of(pilot_steps.finish_active(resumed, at(105)), "P1.code")[
        "duration"] == 900
    # a sign of life before the clock's start counts nothing
    resumed = pilot_steps.restart_clock(steps, at(60), last_seen=at(-5))
    assert step_of(resumed, "P1.code")["spent"] == 0
    # a paused step stays paused across a resume
    paused = pilot_steps.pause(steps, at(5))
    assert pilot_steps.restart_clock(paused, at(60)) == paused


def test_a_step_started_again_drops_its_duration_and_counts_on():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.start(steps, "P1.review", "P1 · review", at(10))
    assert step_of(steps, "P1.code")["duration"] == 600
    # the round reattached under its number: active again, counted whole
    steps = pilot_steps.start(steps, "P1.code", "P1 · First", at(20))
    code = step_of(steps, "P1.code")
    assert code["state"] == "active" and "duration" not in code
    assert (code["spent"], code["started"]) == (600, at(20))
    assert "duration" not in pilot_steps.sanitize(steps)[0]
    steps = pilot_steps.finish_active(steps, at(25))
    assert step_of(steps, "P1.code")["duration"] == 900
    # an active step dispatched again under its number banks what it ran
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.start(steps, "P1.code", "P1 · First", at(10))
    steps = pilot_steps.finish_active(steps, at(15))
    assert step_of(steps, "P1.code")["duration"] == 900


def test_a_step_finished_without_running_has_no_duration():
    steps = seeded()
    steps = pilot_steps.finish_step(steps, "test", at(5))
    steps = pilot_steps.finish_phase(steps, "2", at(5))
    steps = pilot_steps.start(steps, "P1.code", "P1 · First", at(0))
    steps = pilot_steps.finish_phase(steps, "1", at(10))
    assert step_of(steps, "P1.code")["duration"] == 600
    for code in ("P2.code", "review", "test"):
        assert "duration" not in step_of(steps, code), code
    # one started with no time has no clock, so no duration either
    untimed = pilot_steps.finish_active(pilot_steps.start(seeded(), "sweep", "Gate sweep"))
    assert "duration" not in step_of(untimed, "sweep")
    sent = pilot_steps.sanitize(steps)
    assert [s["code"] for s in sent if "duration" in s] == ["P1.code"]


# -- a step's conversations (AIWF-184, D5) -----------------------------------

def test_a_steps_conversations_are_the_first_100_once_each_in_order():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.add_conversation(steps, None, "s-1")
    steps = pilot_steps.add_conversation(steps, "review", "s-2")
    for sid in ("s-1", "", "  ", "x" * 65, None, 7, "y" * 64, "s-3"):
        steps = pilot_steps.add_conversation(steps, None, sid)
    assert step_of(steps, "P1.code")["conversations"] == ["s-1", "y" * 64,
                                                         "s-3"]
    assert step_of(steps, "review")["conversations"] == ["s-2"]
    # a code not on the list, or no active step: nothing changes
    assert pilot_steps.add_conversation(steps, "P9.code", "s-9") == steps
    assert pilot_steps.add_conversation(seeded(), None, "s-9") == seeded()
    for i in range(120):
        steps = pilot_steps.add_conversation(steps, "P2.code", f"c-{i}")
    kept = step_of(steps, "P2.code")["conversations"]
    assert kept == [f"c-{i}" for i in range(100)]
    assert pilot_steps.clip_conversations(["a", "b", "a", "x" * 65, " ", "c"]) == [
        "a", "b", "c"]
    assert pilot_steps.clip_conversations("a") == [] == pilot_steps.clip_conversations(None)
    # sent as stored, and the list Pilot was given always there
    assert pilot_steps.sanitize(steps)[1]["conversations"] == kept
    assert pilot_steps.sanitize(steps)[-1]["conversations"] == []


# -- the gate mark (AIWF-203, D3) ---------------------------------------------

def test_the_gate_mark_shows_once_the_rounds_gate_passes_its_minutes():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    code = pilot_steps.gate_started(step_of(steps, "P1.code"), at(5))
    code = pilot_steps.gate_ended(code, at(25))
    assert code["gate_s"] == 1200 and "marked" not in code
    code = pilot_steps.gate_started(code, at(30))
    # a running gate counts as it runs: 20 + 19 minutes, then 20 + 21
    assert not pilot_steps.gate_marked(code, at(49))
    assert pilot_steps.gate_marked(code, at(51))
    assert not pilot_steps.gate_marked(code, at(40), minutes=40)
    assert pilot_steps.gate_marked(code, at(40), minutes=29)
    steps = pilot_steps.edit_step(steps, "P1.code", lambda s: code)
    assert pilot_steps.sanitize(steps, at=at(49))[0]["marked"] is False
    assert pilot_steps.sanitize(steps, at=at(51))[0]["marked"] is True
    assert pilot_steps.sanitize(steps, at=at(40), gate_mark_minutes=29)[0]["marked"]
    # a setting that is not a positive int is the default
    assert pilot_steps.GATE_MARK_MINUTES == 40
    assert pilot_steps.gate_marked(code, at(51), minutes=0)
    assert not pilot_steps.gate_marked(code, at(49), minutes=True)


def test_the_gate_mark_is_kept_on_the_step_to_its_done_publication():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.edit_step(steps, None, lambda s: pilot_steps.gate_started(s, at(1)))
    steps = pilot_steps.edit_step(steps, None, lambda s: pilot_steps.gate_ended(s, at(45)))
    assert step_of(steps, "P1.code")["marked"] is True
    # sticky: a later, higher threshold does not take it back
    assert pilot_steps.sanitize(steps, gate_mark_minutes=500)[0]["marked"] is True
    done = pilot_steps.start(steps, "P1.review", "P1 · review", at(50))
    assert pilot_steps.sanitize(done)[0] == on_wire(
        [{"code": "P1.code", "label": "P1 · First", "state": "done"}],
        marked=True, duration=3000)[0]
    # `mark` keeps it where a running gate passed it, for the driver to save
    running = pilot_steps.gate_started(pilot_steps.make_step("P2.code", "x", "active"), at(0))
    assert pilot_steps.mark(running, at(30)).get("marked") is None
    assert pilot_steps.mark(running, at(41))["marked"] is True
    # a finish ends a gate still running at its time: the done step's
    # gate seconds stop there
    ended = pilot_steps.finish_active([dict(running, started=at(0))], at(30))[0]
    assert ended["gate_s"] == 1800 and "gate_started" not in ended
    assert pilot_steps.sanitize([ended], at=at(500))[0]["marked"] is False
    # a mark that is no bool is none
    assert pilot_steps.sanitize([dict(STEPS[0], marked="yes")])[0]["marked"] is False


# -- what Pilot refuses -------------------------------------------------------

FIELDS = {"code", "label", "state", "why", "kind", "duration", "marked",
          "conversations"}


def refusals(steps):
    """Each reason Pilot's `set_progress` (slice 049) would refuse `steps`
    for, the whole call over any one of them: its step schema
    (`extra="forbid"`), the list's limits and a duration on a step not
    left done."""
    out = []
    if len(steps) > 100:
        out.append("over 100 steps")
    codes = [s.get("code") for s in steps]
    if len(set(codes)) < len(codes):
        out.append("a code repeated")
    for s in steps:
        def bad(why, s=s):
            out.append(f"{s.get('code')!r}: {why}")
        if set(s) - FIELDS:
            bad(f"unknown fields {sorted(set(s) - FIELDS)}")
        for field, top in (("code", 64), ("label", 120)):
            v = s.get(field)
            if not isinstance(v, str) or not 1 <= len(v) <= top:
                bad(field)
        if "state" in s and s["state"] not in ("pending", "active", "done"):
            bad("state")
        if "why" in s and not (isinstance(s["why"], str)
                               and 1 <= len(s["why"]) <= 120):
            bad("why")
        if "kind" in s and not (isinstance(s["kind"], str) and s["kind"].strip()
                                and len(s["kind"]) <= 64):
            bad("kind")
        if "duration" in s:
            d = s["duration"]
            if type(d) is not int or not 0 <= d <= 2**31 - 1:
                bad("duration")
            if s.get("state") != "done":
                bad("a duration not done")
        if "marked" in s and type(s["marked"]) is not bool:
            bad("marked")
        if "conversations" in s:
            c = s["conversations"]
            if not isinstance(c, list) or len(c) > 100 \
                    or len(set(c)) < len(c) \
                    or any(not isinstance(i, str) or not i.strip()
                           or len(i) > 64 for i in c):
                bad("conversations")
    return out


MESSY = [
    {"code": "P1.code", "label": "  ", "state": "done", "kind": " ",
     "duration": 2**40, "marked": "yes", "conversations": [
         "a", "a", "", " ", "x" * 65, 3, *[f"c{i}" for i in range(120)]],
     "started": T0, "spent": 12.5, "gate_s": 3.0, "gate_started": T0,
     "paused": "halt", "why": "\n"},
    {"code": "P1.review", "label": "r" * 200, "state": "active",
     "duration": 30, "kind": "k" * 65, "why": "w" * 300},
    {"code": "P2.code", "label": "x", "state": "pending", "duration": 3},
    {"code": "P2.review", "label": "x", "state": "done", "duration": True},
    {"code": "sweep", "label": "x", "state": "done", "duration": -4.7},
    {"code": "consult", "label": "x", "state": "done", "duration": "300"},
    {"code": "test", "label": "x", "state": "done",
     "duration": float("nan")},
    {"code": "docs", "label": "x", "state": "done", "duration": 61.9},
    {"code": "wrap-up", "label": "x", "state": "failed", "duration": 5},
    {"code": "merge", "label": "x", "state": "done", "conversations": "s-1"},
    *[{"code": f"x{i}", "label": "x", "state": "pending"} for i in range(95)],
]


def test_sanitize_sends_every_field_of_pilots_and_nothing_it_refuses():
    for loop in ("run", "plan"):
        for why in (False, True):
            sent = pilot_steps.sanitize(MESSY, why, loop=loop, at=at(90))
            assert refusals(sent) == [], refusals(sent)
            assert pilot_steps.sanitize(sent, why, loop=loop) == sent
    sent = {s["code"]: s for s in pilot_steps.sanitize(MESSY + MESSY[:2], True)}
    assert len(sent) == 100 and "P1.code" not in sent
    sent = {s["code"]: s for s in pilot_steps.sanitize(MESSY[:10], True, at=at(90))}
    first = sent["P1.code"]
    assert set(first) == {"code", "label", "state", "kind", "duration",
                          "marked", "conversations"}
    assert (first["label"], first["kind"], first["duration"]) == (
        "P1.code", "code-writer", 2**31 - 1)
    assert first["marked"] is False
    assert first["conversations"] == ["a"] + [f"c{i}" for i in range(99)]
    review = sent["P1.review"]
    assert "duration" not in review and review["kind"] == "review"
    assert len(review["why"]) == 120 and len(review["label"]) == 120
    assert "duration" not in sent["P2.code"]
    assert [sent[c].get("duration") for c in (
        "P2.review", "sweep", "consult", "test", "docs")] == [
        None, 0, None, None, 61]
    assert "state" not in sent["wrap-up"] and "duration" not in sent["wrap-up"]
    assert "kind" not in sent["merge"] and sent["merge"]["conversations"] == []
    # every step names its mark and its conversations, the list Pilot clears
    # a field by its absence
    assert all(type(s["marked"]) is bool and isinstance(s["conversations"],
                                                        list)
               for s in sent.values())
    # a running gate past the threshold marks the step at the send
    opener = FakeOpener(lambda: ok_stream([]))
    running = [dict(STEPS[1], gate_started=at(0))]
    pilot_client.send(running, URL, TOKEN, opener)
    pilot_client.send(running, URL, TOKEN, opener, gate_mark_minutes=10**9)
    assert [s[0]["marked"] for s in opener.sent()] == [True, False]


# -- the first publication of a fresh run (AIWF-200) --------------------------

def test_pending_first_is_the_list_with_every_step_pending_and_no_duration():
    steps = pilot_steps.start(seeded(), "P1.code", "P1 · First", at(0))
    steps = pilot_steps.start(steps, "P1.review", "P1 · review", at(10))
    steps = pilot_steps.add_conversation(steps, "P1.code", "s-1")
    before = json.loads(json.dumps(steps))
    first = pilot_steps.pending_first(steps)
    assert steps == before
    assert [s["state"] for s in first] == ["pending"] * len(steps)
    assert not any("duration" in s for s in first)
    assert [s["code"] for s in first] == [s["code"] for s in steps]
    assert first[0]["conversations"] == ["s-1"]
    sent = pilot_steps.sanitize(first)
    assert [s["state"] for s in sent] == ["pending"] * len(steps)
    assert not any("duration" in s for s in sent) and refusals(sent) == []
    assert pilot_steps.pending_first([]) == []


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
