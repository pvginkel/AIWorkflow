"""Tests for labeller_units — a slice's Work Units: their keys, kinds, nesting and attributes, what
occasioned them, the steps after the phases, and the driver's Test Runs.

Every data folder is a temp dir built from small invented records. Nothing reads or writes the
real home, except the one test that copies a real record, when the home has it, into a temp dir
and checks only its shape.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_labeller_units.py` or via pytest.
"""

import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labeller_records  # noqa: E402
import labeller_units  # noqa: E402
from testkit_labeller import (  # noqa: E402
    RUN_HISTORY,
    SLICE_JSON,
    SPEC,
    K,
    build,
    row,
    run_state,
    slice_dir,
    ts,
    write,
)
from testkit_labeller_records import (  # noqa: E402
    MAIN,
    TAIL_HISTORY,
    conv,
    data_folder,
    load,
    tail_state,
)

# ---------------------------------------------------------------- keys, kinds and nesting

def keys(records, stage="run"):
    return [r["key"] for r in records.stage_rows(f"{K}|{stage}")]


def test_the_keys_of_every_kind():
    with data_folder() as data:
        records, _ = load(data)
        ks = keys(records)
        assert ks[:2] == [K, f"{K}|run"]
        for want in (f"{K}|run|P1", f"{K}|run|P2", f"{K}|run|P1|code-writer|1",
                     f"{K}|run|P1|gate|1", f"{K}|run|P1|test-fixer|1",
                     f"{K}|run|P2|code-writer|1", f"{K}|run|P2|code-writer|1.2",
                     f"{K}|run|sweep|1", f"{K}|run|sweep|2", f"{K}|run|test-fixer|1",
                     f"{K}|run|consult|1", f"{K}|run|doc-gate|1", f"{K}|run|wrap-up|1"):
            assert want in ks, want
        assert keys(records, "plan")[2:] == [f"{K}|plan|plan-writer|1",
                                             f"{K}|plan|plan-reviewer|1",
                                             f"{K}|plan|plan-writer|2",
                                             f"{K}|plan|plan-reviewer|2"]


def test_every_unit_stands_after_its_part_of_and_its_occasion():
    with data_folder() as data:
        records, _ = load(data)
        rows = records.stage_rows(f"{K}|run")
        seen = set()
        kinds = {r["key"]: r["kind"] for r in rows}
        nest = {("stage", "slice"), ("phase", "stage"), ("dispatch", "phase"),
                ("dispatch", "stage"), ("sweep", "stage"), ("gate", "phase"), ("gate", "stage")}
        for r in rows:
            for k in (r["part_of"], r["occasioned_by"]):
                assert k is None or k in seen, (r["key"], k)
            if r["part_of"]:
                assert (r["kind"], kinds[r["part_of"]]) in nest
            seen.add(r["key"])
        assert len(seen) == len(rows)


def test_a_running_rounds_key_is_the_one_its_row_takes():
    with data_folder() as data:
        history = copy.deepcopy(RUN_HISTORY[:10])
        inflight = {"phase": "2", "role": "code-writer", "round": 1, "session": "cw-5",
                    "started_at": ts(20, 30), "kind": "first"}
        build(data, run=run_state(history, in_flight=inflight, run_phase="phases", exit=None))
        records, _ = load(data)
        running = records.unit_rows([f"{K}|run|P2|code-writer|1.2"])[-1]
        assert running["ended_at"] is None and running["outcome"] is None
        assert running["started_at"] == "2026-11-01T09:20:30.000000Z"
        build(data, run=run_state(copy.deepcopy(RUN_HISTORY[:11])))
        records, _ = load(data)
        landed = records.unit_rows([f"{K}|run|P2|code-writer|1.2"])[-1]
        assert landed["outcome"] == "done" and landed["ended_at"] is not None


def test_the_task_runners_tasks_are_phases():
    with data_folder() as data:
        run = run_state([row(5, "code-writer", 1, "done", None, "t-cw", task="01_first")],
                        phase="done", tasks={"01_first": {"status": "merged"}})
        for k in ("run_phase", "phases", "known_phases"):
            run.pop(k)
        build(data, "003_three", run=run)
        records, _ = load(data)
        rows = records.stage_rows(f"{SPEC}/003_three|run")
        assert [r["key"].split("|", 1)[1] for r in rows[2:]] == [
            "run|P01_first", "run|P01_first|code-writer|1"]
        assert rows[1]["outcome"] == "done"
        assert not records.adopted(f"{SPEC}/003_three")


# ---------------------------------------------------------------- attributes

def unit(records, key):
    return records.unit_rows([key])[-1]


def test_the_titles_variants_and_card():
    with data_folder() as data:
        records, _ = load(data)
        assert unit(records, K)["card"] == "FOO-7"
        assert unit(records, f"{K}|run")["title"] == "Run"
        assert unit(records, f"{K}|run")["variant"] == "run"
        assert unit(records, f"{K}|run|P1")["title"] == "P1 · The first thing"
        assert unit(records, f"{K}|run|P2")["title"] == "P2"
        cw = unit(records, f"{K}|run|P1|code-writer|3")
        assert (cw["title"], cw["variant"], cw["role"], cw["round"]) == (
            "code-writer 3", "review-fix", "code-writer", 3)
        assert unit(records, f"{K}|run|consult|1")["variant"] == "completion"
        assert unit(records, f"{K}|run|sweep|2")["title"] == "Gate sweep 2"
        gate = unit(records, f"{K}|run|P1|gate|1")
        assert (gate["kind"], gate["title"], gate["variant"]) == ("gate", "Gate 1", "gate")


def test_a_slice_with_no_title_is_named_by_its_folder():
    with data_folder() as data:
        build(data, "004_four", run=run_state([]))
        records, _ = load(data)
        assert unit(records, f"{SPEC}/004_four")["title"] == "004_four"
        assert unit(records, f"{SPEC}/004_four")["card"] is None


def test_the_times():
    with data_folder() as data:
        records, _ = load(data)
        cw = unit(records, f"{K}|run|P1|code-writer|1")
        # no started_at: ts less duration_s
        assert (cw["started_at"], cw["ended_at"]) == ("2026-11-01T09:04:00.000000Z",
                                                      "2026-11-01T09:05:00.000000Z")
        p1 = unit(records, f"{K}|run|P1")
        assert p1["started_at"] == cw["started_at"]
        assert p1["ended_at"] == "2026-11-01T09:18:00.000000Z"
        run = unit(records, f"{K}|run")
        assert (run["started_at"], run["ended_at"]) == ("2026-11-01T09:00:00.000000Z",
                                                        "2026-11-01T09:58:00.000000Z")
        sl = unit(records, K)
        assert sl["started_at"] == "2026-11-01T08:00:00.000000Z"
        assert sl["ended_at"] == run["ended_at"] and sl["outcome"] == "done"


def test_an_unfinished_stage_has_no_end():
    with data_folder() as data:
        build(data, run=run_state(copy.deepcopy(RUN_HISTORY[:5]), run_phase="phases",
                                  exit=None,
                                  phases={"1": {"status": "in_progress"},
                                          "2": {"status": "pending"}}))
        records, _ = load(data)
        for key in (K, f"{K}|run", f"{K}|run|P1"):
            assert unit(records, key)["ended_at"] is None
            assert unit(records, key)["outcome"] is None


def test_the_outcomes_fold_where_alike():
    """D5: a word meaning one of the six takes it; the driver's other words are their own."""
    with data_folder() as data:
        records, _ = load(data)
        got = {k: unit(records, f"{K}|{k}")["outcome"] for k in (
            "run|P1|code-writer|1", "run|P1|gate|1", "run|P1|gate|2", "run|P1|code-reviewer|1",
            "run|P1|code-reviewer|2", "run|P2|code-writer|1", "run|sweep|1",
            "run|test-fixer|1", "run|consult|1", "run|test-agent|1", "plan|plan-reviewer|2",
            "run|doc-gate|1")}
        assert got == {"run|P1|code-writer|1": "done", "run|P1|gate|1": "red",
                       "run|P1|gate|2": "green", "run|P1|code-reviewer|1": "issues",
                       "run|P1|code-reviewer|2": "signoff", "run|P2|code-writer|1": "question",
                       "run|sweep|1": "red", "run|test-fixer|1": "done",
                       "run|consult|1": "complete", "run|test-agent|1": "done",
                       "plan|plan-reviewer|2": "signoff", "run|doc-gate|1": "green"}
    out = labeller_units._Units._outcome
    for word, want in (("go", "signoff"), ("questions", "question"), ("action", "question"),
                       ("clean", "done"),
                       ("findings", "issues"), ("critical", "issues"), ("blocked", "blocked"),
                       ("session_limit", "session_limit"), ("nothing_ran", "nothing_ran"),
                       ("left_out", "left_out"),
                       ("amend", "amend"), ("proceed", "proceed"), ("merge", "merge"),
                       ("unheard_of", None), (None, None)):
        assert out({"role": "any", "outcome": word}) == want, word
    import labeller_vocab
    codes = [v["code"] for v in labeller_vocab.lists()["unit_outcome"]]
    assert codes[:6] == ["done", "signoff", "issues", "red", "green", "question"]
    assert not set(labeller_units.FOLDED_OUTCOMES) - set(codes[:6]) - {"clean", "go", "critical",
                                                            "findings", "questions", "action"}
    assert set(labeller_units.FOLDED_OUTCOMES.values()) <= set(codes[:6])
    assert not set(codes[6:]) & set(labeller_units.FOLDED_OUTCOMES)


def test_rework_kind():
    with data_folder() as data:
        records, _ = load(data)
        rk = {r["key"].split("|", 1)[1]: r["rework_kind"]
              for r in records.stage_rows(f"{K}|run") if r["kind"] == "dispatch"}
        assert rk["run|consult|1"] == "consult"
        assert rk["run|P1|code-writer|1"] is None
        assert rk["run|P1|code-writer|2"] == "rework"
        assert rk["run|P1|code-reviewer|2"] == "rework"
        assert rk["run|P2|code-writer|1.2"] is None        # round 1
        assert all(r["rework_kind"] is None for r in records.stage_rows(f"{K}|plan"))
        assert all(r["rework_kind"] is None for r in records.stage_rows(f"{K}|run")
                   if r["kind"] in ("gate", "sweep"))


def test_a_continuation_an_appended_phase_and_a_consult_with_no_site():
    with data_folder() as data:
        history = [row(1, "code-writer", 1, "question", "1", "a"),
                   row(2, "code-writer", 2, "done", "1", "b"),
                   row(3, "code-writer", 1, "done", "3", "c"),
                   row(4, "consult", 1, "proceed", "1", "d"),
                   row(5, "consult", 2, "complete", None, "e"),
                   row(6, "consult", 3, "complete", None, "f")]
        build(data, run=run_state(history, appended_phases=["3"]))
        records, _ = load(data)
        rk = {r["key"].split("|", 1)[1]: r["rework_kind"]
              for r in records.stage_rows(f"{K}|run") if r["kind"] == "dispatch"}
        assert rk == {"run|P1|code-writer|1": None, "run|P1|code-writer|2": None,
                      "run|P3|code-writer|1": "rework", "run|P1|consult|1": "rework",
                      "run|consult|2": "consult", "run|consult|3": "rework"}


def test_occasioned_by():
    with data_folder() as data:
        records, _ = load(data)
        occ = {r["key"].split("|", 1)[1]: (r["occasioned_by"] or "").split("|", 1)[-1] or None
               for r in [*records.stage_rows(f"{K}|run"), *records.stage_rows(f"{K}|plan")]
               if r["kind"] != "slice"}
        assert occ["run|P1|code-writer|1"] is None
        assert occ["run|P1|test-fixer|1"] == "run|P1|gate|1"
        assert occ["run|P1|code-writer|2"] == "run|P1|gate|1"
        assert occ["run|P1|code-writer|3"] == "run|P1|code-reviewer|1"
        assert occ["run|P2|code-writer|1.2"] == "run|P2|code-writer|1"
        assert occ["run|test-fixer|1"] == "run|sweep|1"
        assert occ["plan|plan-writer|2"] == "plan|plan-reviewer|1"
        assert occ["plan|plan-writer|1"] is None


def test_occasions_read_from_rows_with_no_kind():
    with data_folder() as data:
        history = [row(1, "code-writer", 1, "done", "1", "a"),
                   row(2, "code-reviewer", 1, "issues", "1", "b"),
                   row(3, "code-writer", 2, "done", "1", "c"),
                   row(4, "consult", 1, "proceed", "1", "d"),
                   row(5, "code-writer", 1, "question", "2", "e"),
                   row(6, "code-writer", 2, "done", "2", "f")]
        build(data, run=run_state(history))
        records, _ = load(data)
        occ = {r["key"].split("|", 1)[1]: r["occasioned_by"]
               for r in records.stage_rows(f"{K}|run") if r["kind"] == "dispatch"}
        assert occ["run|P1|code-writer|2"] == f"{K}|run|P1|code-reviewer|1"
        assert occ["run|P1|consult|1"] == f"{K}|run|P1|code-reviewer|1"
        assert occ["run|P2|code-writer|2"] == f"{K}|run|P2|code-writer|1"


def test_a_fix_phase_is_occasioned_by_the_slice_review():
    """0.10.145: the review is the slice's, a code-reviewer row with no phase, and the fix phase
    it appended is occasioned by it, as a phase's own fix round was by its phase's review."""
    with data_folder() as data:
        history = [row(1, "code-writer", 1, "done", "1", "a", kind="first"),
                   row(2, "sweep", 1, "green"),
                   row(3, "code-reviewer", 1, "issues", None, "b", cycle_round=1),
                   row(4, "code-writer", 1, "done", "2", "c", kind="review-fix"),
                   row(5, "code-reviewer", 2, "signoff", None, "d", cycle_round=2)]
        build(data, run=run_state(history, appended_phases=["2"]))
        records, _ = load(data)
        occ = {r["key"].split("|", 1)[1]: r["occasioned_by"]
               for r in records.stage_rows(f"{K}|run") if r["kind"] == "dispatch"}
        assert occ["run|P2|code-writer|1"] == f"{K}|run|code-reviewer|1"
        assert occ["run|code-reviewer|2"] is None
    assert any(rx.search("Review what slice 074_x's phases shipped: P1 in `app`.")
               and role == "code-reviewer" for rx, _, role in labeller_records.R3_ROLES)


def test_an_action_is_a_stop_as_a_question_is():
    """AIWF-266: a code-writer's or a test agent's `action` takes the question's outcome, the
    round the resume starts after it is occasioned by it, and that round is no rework."""
    with data_folder() as data:
        history = [row(1, "code-writer", 1, "action", "1", "a", kind="first"),
                   row(2, "code-writer", 2, "done", "1", "b", kind="first"),
                   row(3, "code-reviewer", 1, "issues", "1", "c"),
                   row(4, "code-writer", 3, "action", "1", "d", kind="review-fix"),
                   row(5, "code-writer", 4, "done", "1", "e", kind="ruling"),
                   row(6, "consult", 1, "complete", None, "f", site="completion"),
                   row(7, "test-agent", 1, "action", None, "g"),
                   row(8, "test-agent", 2, "clean", None, "h")]
        build(data, run=run_state(history))
        records, _ = load(data)
        rows = {r["key"].split("|", 1)[1]: r for r in records.stage_rows(f"{K}|run")
                if r["kind"] == "dispatch"}
        assert rows["run|P1|code-writer|1"]["outcome"] == "question"
        assert rows["run|test-agent|1"]["outcome"] == "question"
        assert rows["run|P1|code-writer|2"]["occasioned_by"] == f"{K}|run|P1|code-writer|1"
        assert rows["run|P1|code-writer|4"]["occasioned_by"] == f"{K}|run|P1|code-writer|3"
        assert rows["run|test-agent|2"]["occasioned_by"] == f"{K}|run|test-agent|1"
        assert rows["run|P1|code-writer|2"]["rework_kind"] is None
        assert rows["run|P1|code-writer|4"]["rework_kind"] is None
        assert rows["run|test-agent|2"]["rework_kind"] is None
        # the fix round a review funded stays rework, as before
        assert rows["run|P1|code-writer|3"]["rework_kind"] == "rework"


def test_the_measures():
    with data_folder() as data:
        records, _ = load(data)

        def m(key):
            return {x["measure"]: x["amount"] for x in unit(records, key)["measures"]}

        assert m(K) == {"planned_phases": 2, "acceptance_criteria": 5}
        assert m(f"{K}|run") == {"close_out_entries": 4, "close_out_fixed": 1,
                                 "close_out_carded": 1, "close_out_closed": 2}
        assert m(f"{K}|plan") == {}
        assert m(f"{K}|run|P1|code-reviewer|1") == {"review_findings": 2}
        assert m(f"{K}|run|P1|code-reviewer|2") == {"review_findings": 0}
        assert m(f"{K}|run|P2|code-reviewer|1") == {"review_findings": 3}   # slice.json
        assert m(f"{K}|plan|plan-reviewer|1") == {}                         # not known
        assert m(f"{K}|run|P1|code-writer|1") == {}


def test_plan_review_findings_from_slice_json():
    with data_folder() as data:
        build(data, facts=dict(SLICE_JSON, plan_review_findings={"1": [{"id": "B1"}]}))
        records, _ = load(data)
        ms = unit(records, f"{K}|plan|plan-reviewer|1")["measures"]
        assert ms == [{"measure": "review_findings", "amount": 1}]


# ---------------------------------------------------------------- the steps after the phases

def tail_rows(data, state) -> dict:
    build(data, run=state)
    return run_rows(load(data)[0])


def run_rows(records) -> dict:
    return {r["key"].split("|", 1)[1]: r for r in records.stage_rows(f"{K}|run") if r["key"] != K}


def before_the_tail(**kw) -> dict:
    """The new run's record as an older run's: with no `tail`."""
    out = tail_state(**kw)
    del out["tail"]
    return out


def test_the_tail_the_driver_marks_is_the_one_read_here():
    import run_tail
    assert labeller_units.TAIL == run_tail.TAIL


def test_deliverys_gate_is_a_gate_of_the_run_and_the_fixes_passes_too():
    with data_folder() as data:
        rows = tail_rows(data, tail_state())
        gates = {k: r for k, r in rows.items() if k.startswith("run|delivery-gate|")}
        assert list(gates) == [f"run|delivery-gate|{n}" for n in range(1, 10)]
        for n, r in enumerate(gates.values(), 1):
            assert (r["kind"], r["part_of"], r["title"], r["variant"], r["round"]) == (
                "gate", f"{K}|run", f"Delivery gate {n}", "delivery-gate", n)
            assert (r["role"], r["rework_kind"], r["occasioned_by"]) == (None, None, None)
        assert [r["outcome"] for r in gates.values()] == [
            "red", "green", "green", "green", "green", "green", "green", "red", "green"]


def test_deliverys_gate_gives_its_test_runs():
    with data_folder() as data:
        build(data, run=tail_state())
        for minute, n, outcome in ((12, 1, "red"), (51, 8, "red")):
            write(slice_dir(data) / "gates" / f"delivery-gate_{n}.json",
                  dict(row(minute, "delivery-gate", n, outcome), repo="/work/Bar",
                       test_counts=[counted("Bar", "app", 40 + n, False)]))
        records, _ = load(data)
        assert [(r["work_unit"].split("|", 1)[1], r["suite"], r["passed"], r["tests"])
                for r in records.test_runs(f"{K}|run")] == [
            ("run|delivery-gate|1", "Bar/app/test", False, 41),
            ("run|delivery-gate|8", "Bar/app/test", False, 48)]


def test_a_test_fixer_is_occasioned_by_the_red_it_was_given():
    """The sweep before it, the last red run of Delivery's gate, the fixes pass's too, or for a
    red build nothing: `base_dispatches` says which."""
    with data_folder() as data:
        rows = tail_rows(data, tail_state())
        assert {k: r["occasioned_by"] and r["occasioned_by"].split("|", 1)[1]
                for k, r in rows.items() if k.startswith("run|test-fixer|")} == {
            "run|test-fixer|1": "run|sweep|1", "run|test-fixer|2": "run|delivery-gate|1",
            "run|test-fixer|3": None, "run|test-fixer|4": "run|sweep|3",
            "run|test-fixer|5": "run|delivery-gate|8"}


def test_a_red_phase_is_occasioned_by_the_run_that_was_red():
    """`red_phases` names it: a full test run by the number its row has as `round`, since the one
    that timed out left none, Delivery's gate by its last red run, a build by nothing."""
    with data_folder() as data:
        rows = tail_rows(data, tail_state())
        assert rows["run|sweep|1"]["round"] == 2 and rows["run|sweep|1"]["outcome"] == "red"
        assert {p: rows[f"run|P{p}|code-writer|1"]["occasioned_by"] for p in "3456"} == {
            "3": f"{K}|run|sweep|1", "4": f"{K}|run|delivery-gate|1", "5": None, "6": None}
        state = tail_state()
        state["red_phases"]["3"]["sweep"] = 1       # the run no row has
        assert tail_rows(data, state)["run|P3|code-writer|1"]["occasioned_by"] is None


def test_the_test_agents_round_continues_the_one_before_delivery():
    """What Delivery did between two of its rounds parts them in an older run alone."""
    with data_folder() as data:
        rows = tail_rows(data, tail_state())
        second, third = rows["run|test-agent|2"], rows["run|test-agent|3"]
        assert (second["occasioned_by"], second["rework_kind"]) == (
            f"{K}|run|test-agent|1", None)
        # `blocked` is no question: the round after it is a continuation, with no occasion
        assert (third["occasioned_by"], third["rework_kind"]) == (None, None)
        old = tail_rows(data, before_the_tail())
        for n in (2, 3):
            assert (old[f"run|test-agent|{n}"]["occasioned_by"],
                    old[f"run|test-agent|{n}"]["rework_kind"]) == (None, "rework")


def test_only_deliverys_rows_are_passed_over_and_for_the_test_agent_alone():
    with data_folder() as data:
        history = copy.deepcopy(TAIL_HISTORY[27:36])
        history.insert(3, row(31, "code-reviewer", 4, "signoff", None, "cr-4", findings=[]))
        history += [row(38, "test-fixer", 6, "blocked", None, "tf-6"),
                    row(39, "delivery-gate", 8, "red"),
                    row(40, "test-fixer", 7, "clean", None, "tf-7")]
        rows = tail_rows(data, tail_state(history))
        assert (rows["run|test-agent|2"]["occasioned_by"],
                rows["run|test-agent|2"]["rework_kind"]) == (None, "rework")
        assert rows["run|test-fixer|7"]["rework_kind"] == "rework"
        history = [row(1, "doc-writer", 1, "question", None, "dw-1"),
                   row(2, "delivery-gate", 1, "green"),
                   row(3, "doc-writer", 1, "done", None, "dw-2")]
        rows = tail_rows(data, tail_state(history))
        assert rows["run|doc-writer|1.2"]["occasioned_by"] is None


def test_an_older_runs_orchestrator_row_parts_two_rounds_as_it_did():
    """It is no unit, so the second round has the first as its occasion, and is rework."""
    with data_folder() as data:
        rows = tail_rows(data, before_the_tail(history=[
            row(1, "test-agent", 1, "action", None, "ta-1"),
            row(2, "orchestrator", 1, "done", None, "orch-run"),
            row(3, "test-agent", 2, "clean", None, "ta-2")]))
        assert (rows["run|test-agent|2"]["occasioned_by"],
                rows["run|test-agent|2"]["rework_kind"]) == (f"{K}|run|test-agent|1", "rework")


def test_a_later_run_of_the_docs_is_occasioned_by_the_last_phase_it_was_handed():
    with data_folder() as data:
        rows = tail_rows(data, tail_state())
        assert {k: r["occasioned_by"] for k, r in rows.items() if "doc-writer" in k} == {
            "run|doc-writer|1": None, "run|doc-writer|2": f"{K}|run|P4",
            "run|doc-writer|3": f"{K}|run|P5",
            "run|doc-writer|3.2": f"{K}|run|doc-writer|3"}      # its own question first
        state = tail_state(copy.deepcopy(TAIL_HISTORY[:16]), run_phase="docs", exit=None,
                           in_flight={"phase": None, "role": "doc-writer", "round": 2,
                                      "session": "dw-2", "started_at": ts(17)})
        assert tail_rows(data, state)["run|doc-writer|2"]["occasioned_by"] == f"{K}|run|P4"
        state = tail_state()
        state["doc_phase"]["earlier"][1]["phases"] = ["9"]      # a phase no unit has
        assert tail_rows(data, state)["run|doc-writer|2"]["occasioned_by"] is None
        state["doc_phase"] = {"stage": "done", "session": "dw-1"}       # an older run's
        assert tail_rows(data, state)["run|doc-writer|2"]["occasioned_by"] is None


def test_a_sweeps_title_follows_the_tail():
    with data_folder() as data:
        # by their own numbers: the first stopped the run and left no row
        titles = ["Full test run 2", "Full test run 3", "Full test run 4", "Full test run 5"]
        for state, want in ((tail_state(), titles), (before_the_tail(), [
                f"Gate sweep {n}" for n in range(1, 5)])):
            rows = tail_rows(data, state)
            assert [r["title"] for r in rows.values() if r["kind"] == "sweep"] == want
            assert rows["run|test-agent|1"]["title"] == "test-agent 1"      # the role's name


def test_a_sweep_that_stopped_the_run_takes_a_number_and_no_other_sweeps_test_runs():
    """It left no row, so the next one's place is behind its number: a new run goes by the number,
    in its title and to its record, and an older one by the place, as it was labelled."""
    with data_folder() as data:
        rows = [{"phase": None, "role": "sweep", "round": n, "outcome": "green", "ts": ts(n)}
                for n in (1, 3)]
        build(data)
        for n, tests in ((1, 10), (3, 30)):
            write(slice_dir(data) / "sweeps" / f"r{n}.json", {
                "run": n, "ran_at": ts(n), "results": [
                    {"repo": "/work/App", "component": "app", "verb": "test", "outcome": "green",
                     "duration_s": 5, "test_counts": [counted("App", "app", tests)]}]})
        for extra, title, round_, ran in (({"tail": 2}, "Full test run 3", 3, [10, 30]),
                                          ({}, "Gate sweep 2", 2, [10])):
            write(slice_dir(data) / "state.json", run_state(copy.deepcopy(rows), **extra))
            records = load(data)[0]
            second = next(r for r in records.stage_rows(f"{K}|run")
                          if r["key"] == f"{K}|run|sweep|2")
            assert (second["title"], second["round"]) == (title, round_)
            assert [t["tests"] for t in records.test_runs(f"{K}|run")] == ran


def test_the_new_runs_units_are_in_order_and_read_alike_from_the_blob():
    with data_folder() as data:
        build(data, run=tail_state())
        fresh, blob = load(data)
        rows, seen = fresh.stage_rows(f"{K}|run"), set()
        for r in rows:
            assert all(k is None or k in seen for k in (r["part_of"], r["occasioned_by"])), r
            seen.add(r["key"])
        assert load(data, blob)[0].stage_rows(f"{K}|run") == rows
        # the state's reduced contents read from the old chunk, not the file
        path = slice_dir(data) / "slice.json"
        write(path, dict(SLICE_JSON, card="FOO-8"))
        os.utime(path, ns=(1, 1))
        again = load(data, blob)[0].stage_rows(f"{K}|run")
        assert again[1:] == rows[1:] and again[0]["card"] == "FOO-8"


# ---------------------------------------------------------------- the driver's Test Runs

def counted(repo, component, tests, passed=True):
    return {"repo": repo, "component": component, "tests": tests, "passed": passed}


def test_the_driver_test_runs_come_of_the_counts_it_kept():
    """D7: a gate's and a sweep's record gives one Test Run per suite the driver counted; a
    record kept before the counts gives none."""
    with data_folder() as data:
        d = slice_dir(data)
        write(d / "gates" / "P1_gate_1.json",
              dict(row(6, "gate", 1, "red", "1"), started_at=ts(5, 30),
                   projects=[{"project": "backend", "cmd": "kc project test", "outcome": "red",
                              "test_counts": [counted("Foo", "backend", 40, False),
                                              counted("Foo", "sidecar", 3)]},
                             {"project": "frontend", "outcome": "nothing_ran"},
                             {"project": "spec_check", "outcome": "green",
                              "test_counts": [counted("FooSpecs", "x", 1)]}]))
        write(d / "gates" / "P1_gate_2.json",     # kept before the counts: no Test Run
              dict(row(11, "gate", 2, "green", "1"),
                   projects=[{"project": "backend", "cmd": "kc project test",
                              "outcome": "green"}]))
        write(d / "gates" / "doc-gate_1.json",
              dict(row(46, "doc-gate", 1, "green"), repo="/work/Foo",
                   test_counts=[counted("Foo", "backend", 41)]))
        write(d / "sweeps" / "r1.json",
              {"run": 1, "ran_at": ts(27), "outcome": "red", "results": [
                  {"repo": "/work/Foo", "component": "backend", "verb": "test",
                   "outcome": "red", "duration_s": 30,
                   "test_counts": [counted("Foo", "backend", 41, False)]},
                  {"repo": "/work/Foo", "component": "backend", "verb": "lint",
                   "outcome": "green", "duration_s": 3},
                  {"repo": "/work/Foo", "component": "sidecar", "verb": "test",
                   "outcome": "green", "duration_s": 2},
                  {"repo": "/work/Foo", "component": "frontend", "verb": "test",
                   "outcome": "green", "duration_s": 0, "reused": "P2 gate r1",
                   "test_counts": [counted("Foo", "frontend", 9)]}]})
        records, _ = load(data)
        runs = records.test_runs(f"{K}|run")
        assert runs == records.driver_test_runs(f"{K}|run")
        got = [(r["work_unit"].split("|", 1)[1], r["suite"], r["passed"], r["tests"])
               for r in runs]
        assert sorted(got) == sorted([
            ("run|P1|gate|1", "Foo/backend/test", False, 40),
            ("run|P1|gate|1", "Foo/sidecar/test", True, 3),
            ("run|sweep|1", "Foo/backend/test", False, 41),
            ("run|doc-gate|1", "Foo/backend/test", True, 41)])
        by = {(r["work_unit"].split("|", 1)[1], r["suite"]): r for r in runs}
        assert by[("run|P1|gate|1", "Foo/backend/test")]["started_at"] == \
            "2026-11-01T09:05:30.000000Z"
        assert by[("run|sweep|1", "Foo/backend/test")]["started_at"] == \
            "2026-11-01T09:26:30.000000Z"
        assert all(r["retries_allowed"] is None for r in runs)


def test_a_row_a_sweep_kept_of_an_earlier_one_is_no_test_run():
    """A run made again for some repos (`since`) keeps the others' rows, unmarked but for the
    folder their log lies in. Bar's `far` and Baz's `far` are both suites over Qux's files: the
    first is kept, the second ran, and Qux is in no `since`."""
    def result(repo, component, run, held=None, **kw):
        return {"repo": f"/work/{repo}", "component": component, "verb": "test",
                "outcome": "green", "duration_s": 5,
                "log": f"/work/FooSpecs/slices/001_one/sweeps/r{run}/{repo}_{component}_test.log",
                "test_counts": [counted(repo, component, 7)],
                **({"held": f"/work/{held}"} if held else {}), **kw}

    results = [result("Foo", "backend", 1), result("Foo", "client", 2, held="Baz"),
               result("Bar", "far", 1, held="Qux"), result("Baz", "own", 2),
               result("Baz", "far", 2, held="Qux"), result("Baz", "lib", 1, reused="sweep r1")]
    partial = {"run": 2, "ran_at": ts(31), "outcome": "green", "results": results,
               "since": {"/work/Foo": 1, "/work/Bar": 1}, "heads": {}}
    with data_folder() as data:
        def suites(doc):
            write(slice_dir(data) / "sweeps" / "r2.json", doc)
            return [r["suite"] for r in load(data)[0].test_runs(f"{K}|run")]
        assert suites(partial) == ["Foo/client/test", "Baz/own/test", "Baz/far/test"]
        # one with no `since` ran every row that names no other run, whatever its log says
        whole = {k: v for k, v in partial.items() if k not in ("since", "heads")}
        assert suites(whole) == ["Foo/backend/test", "Foo/client/test", "Bar/far/test",
                                 "Baz/own/test", "Baz/far/test"]


# ---------------------------------------------------------------- one real record's shape

REAL = Path.home() / ".claude/plugins/data/dev-aiworkflow/runs/SonosDisplaySpecs/001_now_playing"


def test_a_copy_of_a_real_record_reads_into_well_formed_units():
    """Reads a copy of one real record when the home has it (no fixture is committed) and
    checks only the shape: unique keys, every unit after what it points at, one anchor."""
    if not (REAL / "state.json").is_file():
        return
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / "data" / "runs" / "SonosDisplaySpecs" / "001_now_playing"
        shutil.copytree(REAL, dest)
        records, blob = load(Path(tmp) / "data")
        key = "SonosDisplaySpecs/001_now_playing"
        rows = records.stage_rows(f"{key}|run")
        assert rows and rows[0]["key"] == key and blob
        seen = set()
        for r in rows:
            assert r["key"] not in seen
            assert r["part_of"] is None or r["part_of"] in seen
            assert r["occasioned_by"] is None or r["occasioned_by"] in seen
            seen.add(r["key"])
        assert {r["kind"] for r in rows} >= {"slice", "stage", "phase", "dispatch", "gate"}
        state = json.loads((dest / "state.json").read_text())
        orch = (state.get("orchestrator") or {}).get("session")
        if orch:
            assert records.tie(conv(orch), MAIN).anchors == (f"{key}|run",)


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
            print(f"FAIL {_fn.__name__}: {e!r}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
