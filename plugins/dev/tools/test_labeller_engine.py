"""labeller_engine.py — one transcript's labels, whole and from its boundary on.

The binding test is the one the contract names (docs/labeller.md § The replay check): labelling a
file in parts, cut after any Call or at any byte of a line still being written, gives what
labelling it whole gives. Every transcript here is invented, written by `Script` the way Claude
Code writes one (an assistant message a line per block, its tool results after it), and the
file grows on disk between the parts. The parts are merged as Pilot merges them — the labels
before the boundary kept, those from it on replaced — and compared with the whole, label by
label.

Part 2's tie and records and Part 3's rules are stood in for (`testkit_labeller_engine.py`), so
the engine's own matter is what is tested: the reading, the Calls, the classes, wait causes and
Segments. One test runs the real Part 3 as well. The background CI waits, settledness, the boundary
and the checkpoint are `test_labeller_engine_boundary.py`'s.
"""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import turn_profile  # noqa: E402
import turn_replay  # noqa: E402
from testkit_labeller import Script, bash, s_subagent, s_waits, s_work  # noqa: E402
from testkit_labeller_engine import (  # noqa: E402
    CORPUS,
    E,
    Records,
    StubTools,
    Tie,
    _check_parts,
    _col,
    _conversation,
    _item,
    _label,
    _whole,
    s_ci,
    s_late,
    s_launches,
    s_random,
    s_tail,
)

# -- whole == parts -----------------------------------------------------------

def test_parts_give_the_whole_cut_after_every_call_and_at_random_bytes():
    """The binding property, on every invented transcript: no part reached behind, so no
    answer `whole` came back, except where a late line made one necessary."""
    for name, make in CORPUS.items():
        _check_parts(make(), seed=len(name))
    _check_parts(s_late(), allowed=("behind", "calls"))


def test_parts_give_the_whole_on_random_sessions():
    for seed in range(40):
        _check_parts(s_random(seed, agent=seed % 5 == 0), seed=seed, randoms=2,
                     allowed=("behind", "calls"))


def test_parts_give_the_whole_under_a_dispatchs_tie_and_a_pilot_conversation():
    s = s_launches()
    units = {s.starts[n]: f"Specs/001_x|run|P1|code-writer|{n}" for n in s.starts}
    _check_parts(s, tie=Tie(rule="dispatch", role="code-writer", units=units))
    _check_parts(s_launches(), tie=Tie(rule="pilot", role="orchestrator:run"),
                 conversation=_conversation([{"id": "p1", "kind": "work"}]))


def test_parts_give_the_whole_under_the_real_tool_rules():
    """Part 3's own rules in place of the stand-in."""
    import labeller_tools
    E.TOOLS = labeller_tools
    try:
        for make in (s_ci, s_tail, s_work):
            _check_parts(make(), randoms=1)
    finally:
        E.TOOLS = StubTools


def test_a_git_add_all_breaches_only_in_a_spec_repo_the_records_name():
    """D10: the engine hands the real rules the run records' spec repos."""
    import labeller_tools

    class SpecRecords(Records):
        spec_repos = {"OrchardSpecs"}

    s = Script()
    s.prompt("Commit it.")
    s.turn(bash("cd /work/Orchard && git add -A", ""))
    s.turn(bash("cd /work/OrchardSpecs && git add -A", ""))
    s.turn(text="Done.")
    E.TOOLS = labeller_tools
    try:
        rows = _whole(s, records=SpecRecords())["labels"]["tool_calls"]
    finally:
        E.TOOLS = StubTools
    assert [r["rules"] for r in rows] == [[], ["no_git_add_all"]]


def _at(stamp: str, seconds: float) -> str:
    t = datetime.fromisoformat(stamp.replace("Z", "+00:00")) + timedelta(seconds=seconds)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_a_later_launch_of_a_pilot_conversation_is_a_hold_a_person_or_the_driver():
    """D6: a Hold that overlaps the gap, else the cause of the Turn that started the Launch."""
    s = s_launches()
    later = [s.mids.index("msg_0006"), s.mids.index("msg_0008")]
    l1, l2, l3 = s.starts[1], s.starts[2], s.starts[3]

    def causes(*sessions):
        ans = _whole(s_launches(), conversation=_conversation(list(sessions)))
        return [_col(ans, "wait_cause")[k] for k in later]

    turns = [{"started_at": _at(l1, -1), "cause": "brief"},
             {"started_at": _at(l2, -2), "cause": "continuation"},
             {"started_at": _at(l3, 3), "cause": "nudge"}]     # within the 5 s slack
    work = {"id": "p1", "kind": "work", "turns": turns}
    assert causes(work) == ["person", "driver"]
    # a hold in the gap before the third Launch, on a Session of the conversation
    held = {**work, "holds": [{"kind": "week_halt", "started_at": _at(l2, 1),
                               "ended_at": _at(l3, -1)}]}
    assert causes(held) == ["person", "hold"]
    # a hold still open counts; one before the gap does not
    early = {**work, "holds": [{"kind": "slot", "started_at": _at(l1, -30),
                                "ended_at": _at(l1, -2)}]}
    assert causes(early) == ["person", "driver"]
    open_ = {**work, "holds": [{"kind": "pause", "started_at": _at(l2, -1), "ended_at": None}]}
    assert causes(open_) == ["hold", "hold"]
    # the Turns of every Session, in time order: a continuation Session's first Turn
    first = {"id": "p1", "kind": "work", "turns": turns[:1]}
    then = {"id": "p2", "kind": "work", "turns": [{"started_at": _at(l2, 0), "cause": "resume"},
                                                  {"started_at": _at(l3, 0), "cause": "person"}]}
    assert causes(first, then) == ["person", "person"]
    # a Launch no handed Turn started has no cause
    assert causes({"id": "p1", "kind": "work",
                   "turns": [{"started_at": _at(l3, 60), "cause": "person"}]}) == [None, None]
    assert E.PERSON_CAUSES == {"person", "continuation", "resume"}


# -- the classes are turn_profile's --------------------------------------------

def test_a_calls_class_is_classify_turns_for_the_file():
    for make in [*CORPUS.values(), s_late] + [lambda k=k: s_random(k) for k in range(10)]:
        s = make()
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "t.jsonl"
            path.write_bytes(s.data())
            ans, _ = _label(path, s.data(), s)
            turns = turn_replay.replay(path)["turns"]
        want = [r["cls"] for r in turn_profile.classify_turns(
            turns, turn_profile.first_edit_turn(turns))]
        got = [c["call_class"] for c in ans["labels"]["calls"] if c["call_class"]]
        assert got == want


def test_the_role_sets_the_classifier_flags():
    """A reviewer's reads are its work (turn_profile.turn_flags)."""
    assert _col(_whole(s_work()))[:2] == ["orient-read", "orient-read"]
    assert _col(_whole(s_work(), tie=Tie(rule="dispatch", role="code-reviewer")))[:2] == [
        "work-read", "work-read"]


def test_avoidable_and_batchable_come_from_the_class():
    ans = _whole(s_work())
    assert _col(ans, "avoidable_kind")[4:6] == ["fumble", "retry"]
    reads = [c for c in ans["labels"]["calls"] if c["call_class"] in E.READ_CLASSES]
    assert all(c["batchable_condition"] in turn_profile.BATCHABLE_WHY_CODES for c in reads)
    assert all(c["batchable_condition"] is None for c in ans["labels"]["calls"]
               if c["call_class"] not in E.READ_CLASSES)


# -- wait causes --------------------------------------------------------------

def test_what_woke_each_call():
    assert _col(_whole(s_waits()), "wait_cause") == [
        "startup", "sub_agent", "command", "background_task", "background_task", "person"]
    assert _col(_whole(s_work()), "wait_cause")[1:4] == ["command"] * 3


def test_a_later_launch_is_the_drivers_a_persons_or_open():
    s = s_launches()
    later = [s.mids.index("msg_0006"), s.mids.index("msg_0008")]
    dispatch = _whole(s_launches(), tie=Tie(rule="dispatch"))
    assert [_col(dispatch, "wait_cause")[k] for k in later] == ["driver", "driver"]
    nobody = _whole(s_launches())
    assert [_col(nobody, "wait_cause")[k] for k in later] == ["person", "person"]
    # a Pilot conversation whose Sessions came with no Turns: the cause is unknown
    pilot = _whole(s_launches(), conversation=_conversation([{"id": "p1", "kind": "work"}]))
    assert [_col(pilot, "wait_cause")[k] for k in later] == [None, None]
    # a stage's own session run by hand: the rules after the Launch's decide
    stage = _whole(s_launches(), tie=Tie(rule="stage"))
    assert [_col(stage, "wait_cause")[k] for k in later] == ["person", "person"]
    # the first Call is the startup's, though a synthetic message came before it
    assert _col(nobody, "wait_cause")[:2] == [None, "startup"]


# -- Segments -----------------------------------------------------------------

def test_segments_are_runs_of_one_kind_and_cover_every_call():
    ans = _whole(s_work())
    assert ans["labels"]["segments"] == [
        {"position": 1, "kind": "start"}, {"position": 2, "kind": "work"},
        {"position": 3, "kind": "gate"}, {"position": 4, "kind": "work"},
        {"position": 5, "kind": "records"}]
    assert _col(ans, "segment") == [1, 1, 2, 3, 4, 4, 5, 5]


def test_an_uncounted_call_takes_the_segment_before_it_or_after_it_where_it_leads():
    ans = _whole(s_launches())
    calls = ans["labels"]["calls"]
    assert [c["call_class"] for c in calls] == [
        None, "orient-read", None, "orient-read", "think", "edit", "think", "git-inspect",
        None]
    assert [c["segment"] for c in calls] == [1, 1, 1, 1, 2, 2, 2, 2, 2]
    assert ans["labels"]["segments"] == [{"position": 1, "kind": "start"},
                                         {"position": 2, "kind": "work"}]
    assert all(calls[k]["wait_cause"] is None for k in (0, 2, 8))


# -- Tool Calls, Events, Test Runs, Context Parts -----------------------------

def test_the_tool_rules_reach_the_rows_with_their_times_and_calls():
    ans = _whole(s_work())
    L = ans["labels"]
    assert [r["command_class"] for r in L["tool_calls"]] == ["test_suite", "git"]
    (run,) = L["test_runs"]
    assert run["tool_use_id"] == "toolu_0005" and run["tests"] == 3
    assert run["started_at"] and run["ended_at"] > run["started_at"]
    assert ans["test_suites"] == [{"code": "Repo/pytest", "name": "Repo pytest"}]
    late = _whole(s_late())
    (ev,) = late["labels"]["events"]
    assert ev["call"] == "msg_0001" and ev["kind"] == "gate_red" and ev["at"]


def test_a_driver_test_runs_suite_is_listed_once_named_as_a_tool_calls_is():
    """An anchor carries its stage's driver Test Runs, and `test_suites` lists each suite they
    name, `<repo>/<component>/test` named with spaces, beside the Tool Calls' own, once."""
    class Driver(Records):
        def test_runs(self, stage_key):
            run = {"suite": "Repo/backend/test", "passed": True, "tests": 4,
                   "retries_allowed": None, "started_at": None, "ended_at": None}
            return [{"work_unit": f"{stage_key}|P1|gate|1", **run},
                    {"work_unit": f"{stage_key}|sweep|1", **run},
                    {"work_unit": f"{stage_key}|sweep|1", **run, "suite": "Repo/pytest"}]
    tie = Tie(rule="stage", role="orchestrator:run", anchors=("Specs/001_a|run",))
    ans = _whole(s_work(), tie=tie, records=Driver())
    assert [r.get("work_unit") for r in ans["labels"]["test_runs"]] == [
        None, "Specs/001_a|run|P1|gate|1", "Specs/001_a|run|sweep|1",
        "Specs/001_a|run|sweep|1"]
    assert ans["test_suites"] == [{"code": "Repo/pytest", "name": "Repo pytest"},
                                  {"code": "Repo/backend/test", "name": "Repo backend test"}]


def test_a_tail_of_a_running_background_tasks_file_breaches_its_rule():
    rows = _whole(s_tail())["labels"]["tool_calls"]
    assert [r["rules"] for r in rows] == [["no_tail_on_background_log"]]


def test_a_dispatchs_launches_carry_their_opening_digest():
    s = s_launches()
    units = {s.starts[n]: f"Specs/001_x|run|P1|code-writer|{n}" for n in s.starts}
    ans = _whole(s_launches(), tie=Tie(rule="dispatch", units=units))
    assert [(p["call"], p["name"]) for p in ans["labels"]["context_parts"]] == [
        ("msg_0002", "Plan (p)"), ("msg_0002", "Files"), ("msg_0006", "Ruling")]
    assert ans["labels"]["launches"] == [{"n": n, "work_unit": units[s.starts[n]]}
                                         for n in (1, 2, 3)]
    assert [u["key"] for u in ans["units"]] == list(units.values())
    assert _whole(s_launches())["labels"]["context_parts"] == []


# -- errors -------------------------------------------------------------------

def test_a_whole_labelling_whose_calls_differ_is_an_error():
    s = s_work()
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        path.write_bytes(s.data())
        item = _item(path, s.data(), s)
        item["calls"][3]["id"] = "msg_other"
        try:
            E.label_one(item, Tie(), Records())
        except E.LabelError as e:
            assert e.code == "calls_mismatch" and "msg_other" in e.message
        else:
            raise AssertionError("no error")
        item["file"] = str(Path(d) / "gone.jsonl")
        try:
            E.label_one(item, Tie(), Records())
        except E.LabelError as e:
            assert e.code == "unreadable"
        else:
            raise AssertionError("no error")


# -- the rest of the answer ---------------------------------------------------

def test_the_answer_line_and_its_main_thread_rows():
    docs = [{"id": "d1", "session": "p1", "source_path": None},
            {"id": "d2", "session": "p1", "source_path": "/w/XSpecs/slices/001_a/close-out.md"},
            {"id": "d3", "session": "p1",
             "source_path": "/w/XSpecs/slices/completed/002_b/asks/1-requirements.md"},
            {"id": "d4", "session": "p1",
             "source_path": "/w/XSpecs/slices/001_a/asks/2-plan-review.md"},
            {"id": "d5", "session": "p1", "source_path": "/w/XSpecs/slices/001_a/asks/3-x.md"},
            {"id": "d6", "session": "c1", "source_path": "/w/XSpecs/slices/001_a/asks/3-x.md"},
            {"id": "d7", "session": "p1", "source_path": "/w/X/README.md"}]
    conv = _conversation([{"id": "p1", "kind": "work"}, {"id": "c1", "kind": "chat"}], docs)
    tie = Tie(rule="stage", role="orchestrator:plan", anchors=("Specs/001_a|plan",),
              adopted_group="Specs/001_a")
    ans = _whole(s_work(), tie=tie, conversation=conv)
    assert set(ans) == {"session_id", "agent_id", "answer", "stamp", "boundary", "checkpoint",
                        "labels", "units", "test_suites", "ci_builds"}
    assert ans["stamp"] == "1:stamp"
    L = ans["labels"]
    assert L["transcript"] == [{"adopted_group": "Specs/001_a"}]
    assert [d["ask_category"] for d in L["documents"]] == [
        "pilots_own", "close_out", "requirements", "plan_review", "plan_question",
        "pilots_own", None]
    assert [u["key"] for u in ans["units"]] == ["Specs/001_a|plan", "Specs/001_a|plan|sweep|1"]
    run = E.document_labels(conv, Tie(role="orchestrator:run"))
    assert run[4]["ask_category"] == "run_question"
    sub = _whole(s_subagent(), tie=tie, conversation=conv)
    assert sub["labels"]["transcript"] == sub["labels"]["documents"] == []
    assert sub["labels"]["launches"] == []


def test_an_old_session_is_restamped_with_what_its_file_names():
    """Where only the file's own content can tie the transcript, the engine reads what it
    names through Part 2 and takes the stamp and tie Part 1's `restamp` gives for it."""
    class Old(Records):
        def needs_facts(self, conversation, transcript):
            return True

        def named_from_facts(self, facts):
            assert facts["first_prompt"] == "/dev:run-slice 001_a"
            return ["Specs/001_a@run"]
    s = Script()
    s.prompt("/dev:run-slice 001_a")
    s.turn(text="Done.")
    asked = []
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "t.jsonl"
        path.write_bytes(s.data())
        item = _item(path, s.data(), s)
        item["restamp"] = lambda named: (asked.append(named) or "1:x:Specs/001_a@run",
                                         Tie(adopted_group="Specs/001_a"))
        ans = E.label_one(item, Tie(), Old())
    assert asked == [["Specs/001_a@run"]]
    assert ans["stamp"] == "1:x:Specs/001_a@run"
    assert ans["labels"]["transcript"] == [{"adopted_group": "Specs/001_a"}]


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
