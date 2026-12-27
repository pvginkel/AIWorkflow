"""Tests for role_verdicts — the verdicts a role may hand back, a code-writer's handover,
and the criteria's verdicts in verification.json.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_role_verdicts.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import role_verdicts  # noqa: E402
import run_prompts  # noqa: E402
from testkit_slice import PASSED, write_criteria  # noqa: E402
from testkit_verdicts import FAILED, HANDOVER  # noqa: E402


def test_handover_text_renders_each_writer_round():
    assert role_verdicts.handover_text(None) == run_prompts.NO_HANDOVER
    assert role_verdicts.handover_text({"1": None}) == run_prompts.NO_HANDOVER
    assert role_verdicts.handover_text({"1": None, "2": {"changed": [],
                                                         "breaks": []}}) == (
        "Code-writer round 1: (the code-writer gave no handover)\n"
        "Code-writer round 2:\n"
        "- no behaviour changed on purpose, and no existing test expected "
        "to break")
    assert role_verdicts.handover_problem(HANDOVER) is None
    assert role_verdicts.handover_problem({"breaks": []}) is None
    assert role_verdicts.handover_problem({}) \
        == "it has neither `changed` nor `breaks`"
    assert role_verdicts.handover_problem({"changed": [{"behaviour": "x"}]}) \
        == "a `changed` item lacks `behaviour` or `plan_line`"


def test_verdict_gaps_names_each_criterion_without_a_verdict_the_driver_accepts():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "verification.json"
        path.write_text(json.dumps({"items": [
            {"id": "V01", **PASSED},
            {"id": "V02", "verdict": "fail", "rationale": "It does not.",
             "evidence": [{"cmd": "make test", "output": "1 failed"}]},
            {"id": "V03", "owed_after": "../HelmCharts", "verdict": "owed",
             "rationale": "The offline half is shown.", "evidence": []},
            {"id": "V04", "verdict": None, "rationale": "", "evidence": []},
            {"id": "V05", "verdict": "passed", "rationale": "ok",
             "evidence": ["x"]},
            {"id": "V06", "verdict": "pass", "rationale": "ok", "evidence": []},
            {"id": "V07", "verdict": "pass", "rationale": " ",
             "evidence": ["  ", {}]},
            {"id": "V08", "verdict": "owed", "rationale": "later",
             "evidence": []},
            {"id": "V09", "owed_after": "../HelmCharts", "verdict": "owed",
             "rationale": ""},
            {"verdict": "fail", "rationale": "no", "evidence": "a string"},
            "V11",
        ]}))
        assert role_verdicts.verdict_gaps(path) == [
            "V04: no verdict",
            "V05: `passed` is not a verdict",
            "V06: `pass` with no evidence",
            "V07: `pass` with no rationale and no evidence",
            "V08: `owed` with no `owed_after`",
            "V09: `owed` with no rationale",
            "item 10: `fail` with no evidence",
            "item 11: not an object",
        ]
        assert role_verdicts.verdict_counts(path) == "3 pass, 2 fail, 3 owed"
        path.write_text("{not json")
        assert role_verdicts.verdict_gaps(path) == [
            "verification.json: does not parse as JSON with an `items` list"]
        path.write_text(json.dumps({"items": []}))
        assert role_verdicts.verdict_gaps(path) == []
        assert role_verdicts.verdict_counts(path) == "no criteria"


def test_failed_criteria_names_each_with_its_rationale_on_a_line():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "verification.json"
        write_criteria(Path(tmp), PASSED, FAILED, {},
                       {"id": None, "verdict": "fail"})
        assert role_verdicts.failed_criteria(path) == [
            ("V02", "A first message sent again is not counted."),
            ("item 4", "")]
        path.write_text("{not json")
        assert role_verdicts.failed_criteria(path) == []


def test_protocol_failure_detail_reports_rc_and_verdict_separately():
    detail = role_verdicts._protocol_failure_detail
    ok = detail("code-writer", 143, {"outcome": "done"}, "v.json",
                valid=True, nudged=False)
    assert "rc=143" in ok and "valid outcome 'done'" in ok
    bad = detail("code-writer", 0, {"outcome": "banana"}, "v.json",
                 valid=False, nudged=True)
    assert "invalid outcome 'banana'" in bad and "after one nudge" in bad
    missing = detail("code-writer", 1, None, "v.json", valid=False,
                     nudged=False)
    assert "missing/unparseable" in missing


def test_only_the_code_writer_and_the_test_agent_hand_back_an_action():
    for role in ("code-writer", "test-agent"):
        assert role_verdicts._verdict_valid(role, {"outcome": "action"})
    for role in ("doc-writer", "code-reviewer", "test-fixer", "wrap-up"):
        assert not role_verdicts._verdict_valid(role, {"outcome": "action"})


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
