"""Tests for run_criteria.py: a clean acceptance round over criteria that have no verdict, or that
are ruled `fail`.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_criteria.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
from tail_prompts import FAILED_CRITERIA_NUDGE_PROMPT, VERDICTS_NUDGE_PROMPT  # noqa: E402
from testkit_delivery import FOLLOW, DoorLoop, door, prompts  # noqa: E402
from testkit_driver import Bailout, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import VERDICT_TAIL, records_verdicts  # noqa: E402
from testkit_slice import (  # noqa: E402
    PASSED,
    append_phase,
    flat,
    load_state,
    make_slice,
    rc,
    sibling_phase_slice,
    write_criteria,
)
from testkit_step_lists import whys  # noqa: E402
from testkit_verdicts import FAILED  # noqa: E402

# -- the verdict check: every criterion has its verdict before the push -------
#
# Before the push check the driver reads verification.json for a verdict on
# every criterion (`_assert_verdicts`), after the acceptance round that goes on
# to it. One nudge to that session, then the run stops `unverified`.

def test_a_clean_test_round_is_nudged_once_for_its_missing_verdicts_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, PASSED, {},
                       {"owed_after": "../HelmCharts"})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role, **kw):
            nudges.append((prompt, session_id, label, role, kw))
            if "have no verdict" in prompt:   # the session records them
                data = json.loads(r.verification_path.read_text())
                data["items"][2].update(PASSED)
                data["items"][3].update(verdict="owed",
                                        rationale="The offline half is shown.")
                r.verification_path.write_text(json.dumps(data))
            else:                             # and pushes
                r.fake_git.unpushed.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 2
        prompt, session_id, label, role, kw = nudges[0]
        assert (session_id, label, role) == ("sess-test", "[acceptance]",
                                             "test-agent")
        assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
        assert prompt == VERDICTS_NUDGE_PROMPT.format(
            verification_path=slice_dir / "verification.json",
            gaps="- V03: no verdict\n- V04: no verdict")
        assert ("This is the one nudge: a criterion still without its verdict "
                "after it stops the run.") in flat(prompt)
        assert "is not on origin" in nudges[1][0], "the push check after it"
        log = (slice_dir / "log.txt").read_text()
        assert ("[acceptance] criteria without a verdict the driver accepts: "
                "V03: no verdict; V04: no verdict") in log
        assert ("[acceptance] every criterion in verification.json has its "
                "verdict (3 pass, 1 owed)") in log


def test_criteria_still_without_a_verdict_stop_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        write_criteria(slice_dir, PASSED, {},
                       {"verdict": "pass", "rationale": "It works."})
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3
        assert len(nudges) == 1 and "have no verdict" in nudges[0]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance left criteria in verification.json without a "
            "verdict the driver accepts after a nudge — V02: no verdict; V03: "
            "`pass` with no evidence. A criterion takes `pass` or `fail` with "
            "a rationale and evidence, or `owed` with `owed_after` and a "
            "rationale. The resume runs acceptance again.")
        log = (slice_dir / "log.txt").read_text()
        assert "unpushed work" not in log, "the push check never ran"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        # The resume runs acceptance again, and its round goes on.
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == ["test-agent"]
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_test_round_that_appends_a_phase_is_not_checked_and_one_that_appends_none_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        write_criteria(slice_dir, {})
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "broken"},
                   append_phase("2", "Fix the flow")),
                  V["exec_done"], V["review_signoff"],
                  V["doc_done"],
                  ("test-agent", {"outcome": "findings",
                                  "summary": "sub-bar only"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        nudges = []

        def fake_nudge(prompt, *a, **kw):
            nudges.append(prompt)
            records_verdicts(r)

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert not r.script
        assert len(nudges) == 1 and "- V01: no verdict" in nudges[0]
        log = (slice_dir / "log.txt").read_text()
        assert log.index("appended no phase") < log.index(
            "[acceptance] criteria without a verdict")


def failed_round(slice_dir, repo, *then, answer="clean", correct=None):
    """A slice whose acceptance round answers `answer` over V02 ruled `fail`;
    the nudge does `correct(loop, verdict_path)`. Returns (the loop, the nudges
    as (prompt, session, label, role, kw))."""
    write_criteria(slice_dir, PASSED, FAILED,
                   {"owed_after": "../HelmCharts", "verdict": "owed",
                    "rationale": "The offline half is shown."})
    r = ScriptedLoop(slice_dir, [
        V["exec_done"], V["review_signoff"], V["doc_done"],
        ("test-agent", {"outcome": answer, "summary": "18 pass, 1 fail"}),
        *then], repo_root=repo)
    nudges = []

    def fake_nudge(prompt, cwd, session_id, label, role, **kw):
        nudges.append((prompt, session_id, label, role, kw))
        if correct:
            correct(r, slice_dir / "test_phase_result_r1.json")

    r._nudge = fake_nudge
    return r, nudges


def test_a_clean_test_round_over_a_failed_criterion_comes_back_as_findings():
    """AIWF-315, PilotApp slice 094: V04 and V20 were `fail` behind a
    `clean`, and the slice went on. The round's session is told to correct
    one or the other; the phase it appends re-enters the loop as any
    finding's does, spending a generation."""
    commit = {"repo": "/work/Specs", "sha": "a" * 40}

    def append(r, verdict_path):
        append_phase("2", "Count the message sent again")(r)
        verdict_path.write_text(json.dumps({
            "outcome": "findings", "summary": "V02 is short",
            "why": "V02 fails on a message sent again", "commits": [commit]}))

    for answer in ("clean", "findings"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, nudges = failed_round(
                slice_dir, repo, V["exec_done"], V["review_signoff"],
                *VERDICT_TAIL, answer=answer, correct=append)
            assert run_to_exit(r) == 0 and not r.script
            [(prompt, session_id, label, role, kw)] = nudges
            assert (session_id, label, role) == (
                "sess-test", "[acceptance]", "test-agent")
            assert kw == {"timeout": driver_config.TIMEOUTS["test-agent"]}
            assert prompt == FAILED_CRITERIA_NUDGE_PROMPT.format(
                verification_path=slice_dir / "verification.json",
                plan_path=slice_dir / "plan.md",
                verdict_path=slice_dir / "test_phase_result_r1.json",
                failed="- V02: A first message sent again is not counted.")
            state = load_state(slice_dir)
            assert state["generation"] == 1 and state["test_rounds"] == 2
            assert state["phases"]["2"]["status"] == "merged"
            assert whys(state)["acceptance-2"] == "V02 fails on a message sent again"
            row = next(h for h in state["history"]
                       if h["role"] == "test-agent")
            assert (row["outcome"], row["summary"],
                    row["failed_criteria"]) == (
                "findings", "V02 is short", ["V02"])
            assert state["base_dispatches"][0]["commits"] == [commit]
            log = (slice_dir / "log.txt").read_text()
            assert ("[acceptance] a clean pass over failed criteria is "
                    "refused: V02") in log
            assert ("[acceptance] the failed criteria come back as P2") in log


def test_a_failed_criterion_whose_verdict_was_wrong_goes_on_as_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo,
                                 correct=lambda r, _: records_verdicts(r))
        assert run_to_exit(r) == 0 and not r.script
        assert len(nudges) == 1
        state = load_state(slice_dir)
        assert state["test_rounds"] == 1 and state["generation"] == 0
        assert ("[acceptance] no criterion is ruled `fail` after the nudge "
                "(3 pass)") in (slice_dir / "log.txt").read_text()


def test_a_criterion_still_failed_after_the_nudge_stops_the_run_before_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r, nudges = failed_round(slice_dir, repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 3
        assert len(nudges) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unverified" and bail["question"] is False
        assert bail["details"] == (
            "acceptance handed back a clean pass over criteria without a "
            "passing verdict after a nudge — V02: `fail`, A first message "
            "sent again is not counted. A failed criterion is a finding, "
            "which becomes a phase, or its verdict is wrong; a ruling in the "
            "plan that accepts what it fails on rewords the criterion. The "
            "resume runs acceptance again.")
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert "unpushed work" not in (
            slice_dir / "log.txt").read_text(), "the push check never ran"
        try:       # no session to nudge: no second word to wait for
            r._settle_failed(None, slice_dir / "test_phase_result_r1.json", 1,
                             {}, {"outcome": "clean"})
            raise AssertionError("went on")
        except Bailout as e:
            assert "; no session to nudge — V02: `fail`" in e.details
        assert len(nudges) == 1
        r = ScriptedLoop(slice_dir, [(*V["test_clean"], records_verdicts)],
                         resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["test_rounds"] == 2


def test_a_nudge_over_a_failed_criterion_may_answer_with_a_stop_or_a_gap():
    """An `action` or a `blocked` stops the run as a first answer's would; a
    verdict corrected into one the driver does not accept is no way out."""
    def answers(outcome):
        return lambda r, path: path.write_text(json.dumps(
            {"outcome": outcome, "summary": "log in on the dev stage"}))

    def unproven(r, _):
        write_criteria(r.slice_dir, PASSED,
                       dict(FAILED, verdict="owed"), PASSED)

    for correct, code, reason in ((answers("action"), 4, "run_action"),
                                  (answers("blocked"), 3, "blocked"),
                                  (unproven, 3, "unverified")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r, _ = failed_round(slice_dir, repo, correct=correct)
            assert run_to_exit(r) == code, reason
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == reason
            if reason == "unverified":
                assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_the_test_phase_is_told_a_criterion_it_fails_becomes_a_phase():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = flat(next(p for role, p in r.prompts
                           if role == "test-agent"))
        assert ("A criterion the slice falls short of clears it in every "
                "generation, whether or not a phase delivered its work: the "
                "driver takes no clean pass over a criterion ruled `fail`."
                ) in prompt


# -- the verdicts where the project has no test phase -------------------------

def test_with_no_test_phase_a_criterion_holds_the_run_as_in_any_project():
    """One nobody ruled on stops it after a nudge, and one the slice falls
    short of is a phase, which is delivered and ruled on in its turn."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(test=False, doc=False))
        write_criteria(slice_dir, PASSED, {})
        coded = [V["exec_done"], V["review_signoff"]]
        r = ScriptedLoop(slice_dir, [*coded, V["test_clean"]], repo_root=repo)
        nudges = []
        r._nudge = lambda prompt, *a, **kw: nudges.append(prompt)
        assert run_to_exit(r) == 3 and len(nudges) == 1
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "unverified"
        assert load_state(slice_dir)["run_phase"] == "acceptance"

        def finds(loop):
            append_phase("2", "Meet V02")(loop)
            write_criteria(slice_dir, PASSED, {
                "verdict": "fail", "rationale": "It does not.",
                "evidence": ["src/app.py: `ok = False`"]})
        r = ScriptedLoop(slice_dir, [
            ("test-agent", {"outcome": "findings", "summary": "V02"}, finds),
            *coded, (*V["test_clean"], records_verdicts)],
            resume=True, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "1"
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert (state["generation"], state["test_rounds"]) == (1, 3)
        assert [role for role, *_ in r.spawned] == [
            "test-agent", "code-writer", "code-reviewer", "test-agent"]


# -- a criterion that waits for a push ----------------------------------------

def test_a_criterion_can_wait_for_a_push_that_is_still_to_come():
    """`owed` with no `owed_after`, while a failed rollout keeps a repo back
    that it needs, and no longer once that repo is out. The lease is kept
    between the two rounds: nothing is left but a push."""
    def rules(**verdict):
        return (*V["test_clean"], lambda loop: write_criteria(
            loop.slice_dir, PASSED, verdict))
    waits = rules(verdict="owed", rationale="It needs Deploy's push.")
    for second, code in ((rules(**PASSED), 0), (waits, 3)):
        with door() as d, patched(DoorLoop, _nudge=lambda *a, **kw: None):
            assert d.runs([waits, second], commands={FOLLOW: [2]}) == code
            assert not d.r.script and d.out(d.deploy)
            first, last = prompts(d.r, "test-agent")
            assert "that needs them is `owed` here, its rationale naming" in \
                flat(first)
            assert "NOT PUSHED YET" not in last
            assert (d.slice_dir / "log.txt").read_text().count(
                "devlock ACQUIRED") == 1
            if code:
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "unverified"
                assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_an_owed_verdict_to_a_push_that_is_out_is_ruled_by_the_next_round():
    """One with an `owed_after` too, whose own `owed` it is not."""
    waits = {"verdict": "owed", "owed_after": "the release",
             "rationale": "It needs Deploy's push."}
    release = {**waits, "rationale": "Shown but for the release."}
    for second, code in ((waits, 3), (release, 0)):
        with door() as d, patched(DoorLoop, _nudge=lambda *a, **kw: None):
            def rules(verdict):
                return (*V["test_clean"], lambda loop: write_criteria(
                    loop.slice_dir, PASSED, verdict))
            assert d.runs([rules(waits), rules(second)],
                          commands={FOLLOW: [2]}) == code
            if code:
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert "V02: `owed` still to a push that is out" in \
                    bail["details"]
    # and one that the nudge over a `fail` had corrected to it
    fails = {"verdict": "fail", "owed_after": "the release",
             "rationale": "Not there.", "evidence": ["a look"]}

    def corrects(loop, *args, **kw):
        write_criteria(loop.slice_dir, PASSED, waits)
    with door() as d, patched(DoorLoop, _nudge=corrects):
        script = [(*V["test_clean"], lambda loop, verdict=verdict:
                   write_criteria(loop.slice_dir, PASSED, verdict))
                  for verdict in (fails, waits)]
        assert d.runs(script, commands={FOLLOW: [2]}) == 3


def rules_v02(**verdict):
    """A clean acceptance round that rules V02 so."""
    return (*V["test_clean"], lambda loop: write_criteria(
        loop.slice_dir, PASSED, verdict))


WAITS = {"verdict": "owed", "rationale": "It needs Deploy's push."}


def test_no_criterion_waits_for_a_push_where_nothing_is_left_to_push():
    """The rollout failed, and no round comes after this one: the run would
    end clean over a criterion that nobody ruled."""
    with door(ahead=("App",)) as d, patched(DoorLoop,
                                            _nudge=lambda *a, **kw: None):
        assert d.runs([rules_v02(**WAITS)], commands={FOLLOW: [2]}) == 3
        bail = json.loads((d.slice_dir / "bailout.json").read_text())
        assert "V02: `owed` with no `owed_after`" in bail["details"]


def test_a_nudge_can_have_a_criterion_wait_for_the_push_to_come():
    """Ruled by nobody at first, or `fail` for what the push would bring."""
    def corrects(loop, *args, **kw):
        write_criteria(loop.slice_dir, PASSED, WAITS)
    for first in ({}, {"verdict": "fail", "rationale": "It is not there.",
                       "evidence": ["the stage"]}):
        with door() as d, patched(DoorLoop, _nudge=corrects):
            assert d.runs([rules_v02(**first), rules_v02(**PASSED)],
                          commands={FOLLOW: [2]}) == 0
            assert d.out(d.deploy) and not d.r.script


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
