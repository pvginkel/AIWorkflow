"""Tests for run_fix_phases.py: the phases a slice review's findings fund, from a finding's Target
to what the phase refutes.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import plan_phases  # noqa: E402
import step_lists  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import write_review_file  # noqa: E402
from testkit_slice import (  # noqa: E402
    entries_in_full,
    flat,
    load_state,
    make_slice,
    reviewed,
    reviews_of,
)
from testkit_step_lists import whys  # noqa: E402
from testkit_verdicts import (  # noqa: E402
    ADVISORY,
    BLOCKER,
    MAJOR,
    MINOR,
    RAISED,
    RAISED_SAID,
    REVIEW_FINDINGS,
)


def test_review_issues_round1_appends_a_fix_phase_and_reviews_it():
    """AIWF-290: round 1's blocking findings fund a fix phase the driver
    appends on the reviewed phases' Target, spending no generation; it runs
    like any phase, and the cycle's round 2 reads what it shipped."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["phases"]["1"]["executor_rounds"] == 1
        assert state["phases"]["2"]["status"] == "merged"
        assert state["generation"] == 0
        rv = state["review"]
        assert (rv["runs"], rv["cycle"], rv["round"]) == (2, 1, 0)
        assert rv["reviewed"] == ["1", "2"]
        assert rv["fix_phases"]["2"] == {
            "review": 1, "cycle": 1, "round": 1, "target": PROJECT,
            "ids": [], "broadcast": [], "appended": True}
        plan = (slice_dir / "plan.md").read_text()
        assert f"### P2 — Resolve slice review 1's findings in {PROJECT}" \
            in plan
        assert plan.index("### P1") < plan.index("### P2")
        section = plan_phases.phase_section_text(plan, "2")
        assert f"Target: {PROJECT}" in section
        assert ("The driver appended this phase for slice review 1 "
                "(`review/code_review_r1.md`): resolve its findings tagged "
                f"blocking in `{PROJECT}`") in flat(section)
        writer = flat([p for role, p in r.prompts if role == "code-writer"][1])
        assert writer.startswith(
            "Execute phase P2 of slice 074_test_slice: the driver appended it "
            f"for the findings of slice review 1 that land in {PROJECT}.")
        assert "resolve every finding tagged blocking." in writer
        first, second = (flat(p) for p in reviews_of(r))
        assert first.startswith(
            "Review what slice 074_test_slice's phases shipped: P1 in `app`.")
        assert second.startswith(
            "Re-review slice 074_test_slice: review 1 found issues")
        assert "What they shipped — P2 in `app` — is this round's subject" \
            in second
        assert ("Verify that every review-1 finding tagged blocking is "
                "actually resolved") in second
        assert [(h["phase"], h["round"], h.get("cycle_round"))
                for h in state["history"] if h["role"] == "code-reviewer"] \
            == [(None, 1, 1), (None, 2, 2)]
        log = (slice_dir / "log.txt").read_text()
        assert "appended fix phase(s) P2 to the plan" in log
        # the cycle runs out before Acceptance
        order = [role for role, *_ in r.spawned]
        assert order == ["code-writer", "code-reviewer", "code-writer",
                         "code-reviewer", "doc-writer", "test-agent"]


def test_findings_across_two_targets_get_a_fix_phase_each():
    """Each funded finding goes to the Target its `target` names; one that
    names none is nudged for once, and still none is the operator's — whose
    `fix once more` funds it in every Target the review read."""
    both = {"app": None, "web": None}

    def dirs(cwd):
        return {name: Path(cwd) for name in both}
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=dirs):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        routed = reviewed(dict(BLOCKER, target="app"),
                          dict(MAJOR, target="`web`"))
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"], routed, V["exec_done"],
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        fixes = load_state(slice_dir)["review"]["fix_phases"]
        assert {pid: (f["target"], f["ids"]) for pid, f in fixes.items()} \
            == {"3": ("app", ["F1"]), "4": ("web", ["F2"])}
        plan = (slice_dir / "plan.md").read_text()
        assert "### P3 — Resolve slice review 1's findings in app" in plan
        assert "### P4 — Resolve slice review 1's findings in web" in plan
    # a finding naming no Target: one nudge, then the operator's question
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=dirs):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"],
            reviewed(dict(BLOCKER, target="app"), MAJOR)], repo_root=repo)
        nudged = []
        r._nudge = lambda prompt, *a, **kw: nudged.append(flat(prompt))
        assert run_to_exit(r) == 4
        [nudge] = nudged
        assert "F2" in nudge and "`app`, `web`" in nudge
        state = load_state(slice_dir)
        assert state["review"]["question"]["asked"] == ["F1", "F2"]
        assert "Slice review 1 funded F2, and its verdict names no Target" \
            in state["review"]["question"]["why"]
        assert not state["review"]["fix_phases"]
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["exec_done"],
                                      V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        fixes = load_state(slice_dir)["review"]["fix_phases"]
        assert {pid: (f["target"], f["ids"], f["broadcast"])
                for pid, f in fixes.items()} == {
            "3": ("app", ["F1"], ["F2"]), "4": ("web", [], ["F2"])}
        web = flat(plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "4"))
        assert "resolve its findings F2 in `web`" in web
        assert "F2 named no Target the driver could route" in web


def test_a_signoff_over_a_raised_finding_funds_its_fix_phase():
    """AIWF-315, PilotApp slice 094: the reviewer signed off with a Major on
    a failing test tagged advisory. The driver funds a fix phase for it, says
    so to the writer, the next review and the log, and leaves the review's
    own record as the reviewer wrote it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], reviewed(RAISED, MINOR, outcome="signoff"),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        fix = state["review"]["fix_phases"]["2"]
        assert (fix["ids"], fix["review"]) == (["F1"], 1)
        first, second = (h for h in state["history"]
                         if h["role"] == "code-reviewer")
        assert first["outcome"] == "signoff"
        assert first["findings"] == [RAISED, MINOR]
        assert first["raised"] == ["F1"] and "raised" not in second
        section = flat(plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2"))
        assert "resolve its findings F1 in `app`" in section
        assert "slice review verifies them." + RAISED_SAID in section
        writer = flat([p for role, p in r.prompts if role == "code-writer"][1])
        assert ("in the close-out report." + RAISED_SAID
                + " The reviewer describes problems;") in writer
        delta = flat(reviews_of(r)[1])
        assert ("Verify that every review-1 finding tagged blocking is "
                "actually resolved") in delta
        assert "do not re-report them." + RAISED_SAID in delta
        assert whys(state)["review-2"] == "the reopened chat lacks its list"
        assert ("slice review 1:" + RAISED_SAID) in (
            slice_dir / "log.txt").read_text()


def test_a_raised_finding_no_target_takes_and_one_refuted_go_the_blocking_way():
    """The nudge for a Target, the question and the refutation read a raised
    finding as they read one tagged blocking."""
    with tempfile.TemporaryDirectory() as tmp, \
            patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "web": Path(cwd)}):
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Backend", "app"), ("2", "Frontend", "web")])
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], V["exec_done"],
            reviewed(RAISED, outcome="signoff")], repo_root=repo)
        nudged = []
        r._nudge = lambda prompt, *a, **kw: nudged.append(flat(prompt))
        assert run_to_exit(r) == 4
        assert len(nudged) == 1 and "findings F1 name no Target" in nudged[0]
        question = load_state(slice_dir)["review"]["question"]
        assert question["asked"] == ["F1"]
        assert question["why"].endswith(RAISED_SAID)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            (*reviewed(RAISED, outcome="signoff"), write_review_file()),
            ("code-writer", {"outcome": "done", "summary": "refuted",
                             "refuted": [{"id": "F1",
                                          "evidence": "cannot fail"}]}),
            *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert load_state(slice_dir)["review"]["runs"] == 1
        # a fix phase funded for every finding tagged blocking, with no ids,
        # settles on the raised one as well
        assert r._blocking_ids(1) == {"F1"}


def test_round_two_funds_a_fix_phase_for_the_findings_that_clear_the_bar():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(ADVISORY, BLOCKER, MINOR), V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert [state["phases"][p]["status"] for p in ("1", "2", "3")] \
            == ["merged"] * 3
        assert state["review"]["fix_phases"]["3"]["ids"] == ["F1"]
        assert "funded" not in state["review"]
        # the fix phase resolves the funded finding and no other
        first_fix, second_fix = [flat(p) for role, p in r.prompts
                                 if role == "code-writer"][1:]
        assert "resolve every finding tagged blocking." in first_fix
        assert ("the driver appended it for the findings of slice review 2 "
                "that land in app. Review round 2 is the last the loop funds "
                "a fix phase from on its own") in second_fix
        assert ("resolve the findings this phase is funded for, F1, and no "
                "other") in second_fix
        # the delta review verifies the funded finding alone
        third = flat(reviews_of(r)[2])
        assert third.startswith("Re-review slice 074_test_slice: review 2")
        assert ("Verify that each review-2 finding the fix phases were funded "
                "for (F1) is actually resolved") in third
        assert "Review 2's other findings are not yours to verify" in third
        # the review after the fix opens with the funded finding's own line
        assert whys(state)["review-3"] == "the empty input corrupts the row"
        # what it did not fund is recorded when the cycle closes
        report = entries_in_full(slice_dir)
        assert "The slice goes on with slice review 2's findings unresolved" \
            in report
        assert ("Slice review 2 reported `issues`. Review round 2 funded fix "
                "phases for F1 alone") in flat(report)
        assert "F2 [Major/advisory]: the limit contradicts R3" in report
        assert "F3 [Minor/advisory]: stale comment" in report
        assert "F1 [Blocker" not in report
        log = (slice_dir / "log.txt").read_text()
        assert "slice review 2 funds fix phases for F1 alone" in log


def test_review_fix_phase_is_failure_first():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        fix_prompt = flat(r.prompts[2][1])
        assert "witness the failure before changing code" in fix_prompt
        assert "`refuted` list" in fix_prompt
        assert "have no failure to witness" in fix_prompt


def test_all_blocking_refuted_without_code_change_settles_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": REVIEW_FINDINGS},
             write_review_file()),
            ("code-writer",
             {"outcome": "done", "summary": "refuted",
              "refuted": [{"id": "F1",
                           "evidence": "ran the repro; output correct"}]}),
            *TAIL,                       # no second review is spawned
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        rv = state["review"]
        assert (rv["runs"], rv["round"]) == (1, 0)
        assert rv["fix_phases"]["2"]["refuted"] == ["F1"]
        review = (slice_dir / "review" / "code_review_r1.md").read_text()
        assert "Refuted findings (fix phase P2 after review 1)" in review
        assert "F1: ran the repro; output correct" in review
        # The refutation is a Notable event carrying the reviewer's claim,
        # the writer's evidence, and the review file — nothing to chase.
        report = entries_in_full(slice_dir)
        assert "### E1 — Fix phase P2 refuted F1 of slice review 1" in report
        assert '"wrong branch on empty input"' in report
        assert "ran the repro; output correct" in report
        assert "code_review_r1.md" in report
        assert ("**Provenance:** witnessed — code-writer P2, the fix phase "
                "after slice review 1" in report)
        assert "**Consequence:** none the loop acts on" in report
        assert ("review cycle is settled"
                in (slice_dir / "log.txt").read_text())


def test_partial_refutation_funds_the_next_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        two_blocking = [
            REVIEW_FINDINGS[0],
            {"id": "F2", "severity": "Major", "impact": "blocking",
             "category": "functional", "anchor": "contradiction",
             "summary": "contract drift"},
        ]
        script = [
            V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": two_blocking},
             write_review_file()),
            ("code-writer",
             {"outcome": "done", "summary": "fixed F2",
              "refuted": [{"id": "F1", "evidence": "cannot fail"}]}),
            V["review_signoff"],         # review 2 verifies the fix
            *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["review"]["runs"] == 2
        delta_prompt = r.prompts[3][1]
        assert "refutation record" in flat(delta_prompt)
        review = (slice_dir / "review" / "code_review_r1.md").read_text()
        assert "- F1: cannot fail" in review


def test_a_fix_phases_writer_question_resumes_into_its_writer_round():
    """A fix phase's writer `question` stops the run like any phase's, and
    the resume dispatches its writer again, under the review-fix contract,
    never a review of the unchanged branch (operator ruling, post-125)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps"},
                   write_review_file("# Review r1\n\nfindings\n")),
                  ("code-writer", {"outcome": "question",
                                   "summary": "which mount point?"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"]) == ("operator_question", "2")
        assert "which mount point?" in bail["details"]

        # Job 3 wrote the ruling into the plan and resumed: the first
        # dispatch is P2's writer, its input the review report.
        script2 = [("code-writer", {"outcome": "done",
                                    "summary": "ruling applied"}),
                   V["review_signoff"], *TAIL]
        r2 = ScriptedLoop(slice_dir, script2, resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P2")
        assert run_to_exit(r2) == 0 and not r2.script
        assert r2.spawned[0][:2] == ("code-writer", "2")
        assert "code_review_r1.md" in r2.prompts[0][1]
        assert load_state(slice_dir)["phases"]["2"]["status"] == "merged"


def test_a_fix_phases_writer_action_resumes_into_its_writer_round():
    """A fix phase's writer `action` stops the run as any phase's does: the
    resume goes straight to its writer round, the review report its input,
    and the round's why follows the action."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "issues", "summary": "gaps"},
                   write_review_file("# Review r1\n\nfindings\n")),
                  ("code-writer", {"outcome": "action",
                                   "summary": "Read the mount point off the "
                                              "node.",
                                   "paste_back": "the path"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["phase"]) == ("run_action", "2")

        script2 = [("code-writer", {"outcome": "done",
                                    "summary": "paste-back applied"}),
                   V["review_signoff"], *TAIL]
        r2 = ScriptedLoop(slice_dir, script2, resume=True, repo_root=repo)
        r2.fake_git.branches.add("phase/074-P2")
        assert run_to_exit(r2) == 0 and not r2.script
        assert r2.spawned[0][:2] == ("code-writer", "2")
        assert "code_review_r1.md" in r2.prompts[0][1]
        state = load_state(slice_dir)
        assert state["phases"]["2"]["status"] == "merged"
        assert step_lists.ACTION_WHY in whys(state).values()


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
