"""Tests for run_slice_review.py: what a slice review reads, round by round, and what its verdict
comes to.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import review_funding  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_script import FIXER_IN_SLICE, mends  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    entries_in_full,
    flat,
    load_state,
    make_slice,
    resume_state,
    reviewed,
    reviews_of,
)
from testkit_verdicts import BLOCKER, REVIEW_FINDINGS  # noqa: E402

# -- a phase that an older plugin reviewed (AIWF-290) -------------------------

def test_a_phase_an_older_plugin_left_in_its_review_merges_at_its_gate():
    """AIWF-290: a phase a plugin before 0.10.145 left mid-review, its gate
    green, merges on resume — the merge re-gates the head — and the slice
    review at the tail reads it whole, at round 1; the round's leftovers go."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        state = resume_state(PROJECT)
        state["phases"]["1"].update(
            review_rounds=1, reviewed_head="old111", reviewed_base="mb0",
            gate_green_commit="abc123", gate_green_log="x",
            funded=["F1"], unfunded=[])
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.branches.add("phase/074-P1")
        assert run_to_exit(r) == 0 and not r.script
        assert [s[:3] for s in r.spawned][0] == ("code-reviewer", None, 1)
        assert reviews_of(r)[0].startswith(
            "Review what slice 074_test_slice's phases shipped: P1 in `app`.")
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged"
        assert not {"reviewed_head", "reviewed_base", "funded",
                    "unfunded"} & set(ps)
        assert load_state(slice_dir)["review"]["reviewed"] == ["1"]
        assert ("[P1] left in its per-phase review by an older plugin — it "
                "merges at its gate") in (slice_dir / "log.txt").read_text()


def test_a_merged_phase_an_older_plugin_reviewed_is_taken_as_read():
    """A resume of a run begun on a plugin that reviewed each phase: its
    merged phases with a review round on record were reviewed, and the
    slice review reads only what merged after."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "First", PROJECT, True), ("2", "Second", PROJECT, False)])
        state = resume_state(PROJECT, stage=None)
        state["known_phases"] = ["1", "2"]
        state["phases"]["1"].update(status="merged", review_rounds=1,
                                    reviewed_head="old111")
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        prompt = " ".join(reviews_of(r)[0].split())
        assert prompt.startswith(
            "Review what slice 074_test_slice's phases shipped: P2 in `app`. "
            "The slice's other phases (P1) were reviewed already")
        assert load_state(slice_dir)["review"]["reviewed"] == ["1", "2"]


# -- the rounds of a review ---------------------------------------------------

def test_a_round_whose_findings_clear_no_bar_passes_with_them_recorded():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  reviewed(dict(REVIEW_FINDINGS[0], impact="advisory"),
                           REVIEW_FINDINGS[1]), *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        state = load_state(slice_dir)
        assert sorted(state["phases"]) == ["1", "2"]
        assert state["review"]["round"] == 0
        # no session decided it
        assert [role for role, *_ in r.spawned][3:] == [
            "code-reviewer", "doc-writer", "test-agent"]
        report = entries_in_full(slice_dir)
        assert ("### E1 — The slice goes on with slice review 2's findings "
                "unresolved") in report
        assert ("Slice review 2 reported `issues`. From review round 2 on "
                "only a finding tagged blocking on an anchor other "
                "than `none` funds a fix phase, and none of round 2's "
                "findings is one.") in flat(report)
        assert "F1 [Major/advisory]: wrong branch on empty input" in report
        assert "F2 [Minor/advisory]: stale comment" in report
        assert "review/code_review_r2.md" in report
        assert ("**Provenance:** witnessed — the driver's review rule, slice "
                "review 2 (round 2 of its cycle); the review verdict's "
                "findings list in state.json") in report
        assert ("**Consequence:** the findings listed above are in the "
                "slice's tree as the reviewer left them") in report
        assert unresolved_event(slice_dir)["labels"] == dict.fromkeys(
            ("trigger", "impact", "signal"), "unknown")
        log = (slice_dir / "log.txt").read_text()
        assert "slice review 2 funds no fix phase — From review round 2" \
            in log


def test_work_landed_after_a_cycle_closed_gets_a_cycle_of_its_own():
    """A phase the acceptance round appends after the review passed is read by
    a review of its own at the next tail, from round 1, before Acceptance
    runs again; the review before it is context."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                  ("test-agent", {"outcome": "findings", "summary": "owed",
                                  "why": "R2 is owed"},
                   append_phase("2", "Owed work")),
                  V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["cycle"], rv["round"]) == (3, 2, 0)
        assert rv["reviewed"] == ["1", "2", "3"]
        assert rv["fix_phases"]["3"]["cycle"] == 2
        second = flat(reviews_of(r)[1])
        assert second.startswith(
            "Review what slice 074_test_slice's phases shipped: P2 in `app`. "
            "The slice's other phases (P1) were reviewed already; they are "
            "context, not review scope.")
        assert review_funding.reviewer_round_line(1) in second
        assert review_funding.reviewer_round_line(2) in flat(reviews_of(r)[2])


def test_the_slice_review_waits_for_a_full_run_that_holds_no_red():
    """A red is routed first: the test-fixer's round, then the red phase that
    round's hand-back becomes. The review starts on the green run after it,
    and reads that phase with the rest."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(
            slice_dir, [V["exec_done"], FIXER_IN_SLICE,
                        (*V["exec_done"], mends()), V["review_signoff"],
                        *TAIL],
            repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        [prompt] = reviews_of(r)
        assert "RED" not in prompt and f"{PROJECT} test → GREEN" in prompt
        assert "shipped: P1 and P2 in `app`." in flat(prompt)
        assert load_state(slice_dir)["review"]["reviewed"] == ["1", "2"]


def unresolved_event(slice_dir):
    """The store's first entry for findings the slice went on with."""
    return next(e for e in json.loads(
        (slice_dir / "close-out.json").read_text())["entries"]
        if e["headline"].startswith("The slice goes on with slice review"))


def test_finding_telemetry_persists_to_history():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            ("code-writer", {"outcome": "done", "summary": "built"}),
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": REVIEW_FINDINGS}),
            ("code-writer",
             {"outcome": "done", "summary": "refuted",
              "refuted": [{"id": "F1", "evidence": "cannot fail"}]}),
            ("doc-writer", {"outcome": "done", "summary": "docs"}),
            ("test-agent", {"outcome": "clean", "summary": "ok"}),
        ]
        r = SpawningLoop(slice_dir, script, repo_root=repo)
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert run_to_exit(r) == 0
        state = load_state(slice_dir)
        [reviewer_row] = [h for h in state["history"]
                          if h["role"] == "code-reviewer"]
        assert reviewer_row["findings"] == REVIEW_FINDINGS
        assert (reviewer_row["phase"], reviewer_row["round"],
                reviewer_row["cycle_round"]) == (None, 1, 1)
        fix_row = next(h for h in state["history"]
                       if h["role"] == "code-writer" and h["phase"] == "2")
        assert fix_row["refuted"] == [{"id": "F1", "evidence": "cannot fail"}]
        # rows without telemetry stay exactly as before — no empty keys
        first = next(h for h in state["history"]
                     if h["role"] == "code-writer" and h["phase"] == "1")
        assert "findings" not in first and "refuted" not in first
        assert "cycle_round" not in first


def test_review_round2_gets_delta_prompt():
    """Round 2 of a cycle reads the fix phases' landed ranges alone: its
    diff file holds the fix phase's section, not the reviewed phase's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_issues"], V["exec_done"],
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = " a.py | 2 +-\n 1 file changed"
        assert run_to_exit(r) == 0
        reviews = reviews_of(r)
        assert reviews[0].startswith("Review what slice")
        assert reviews[1].startswith("Re-review slice 074_test_slice")
        first = (slice_dir / "review" / "diff_r1" / "repo.diff").read_text()
        second = (slice_dir / "review" / "diff_r2" / "repo.diff").read_text()
        assert f"{repo} — P1: git diff" in first and "— P2:" not in first
        assert f"{repo} — P2: git diff" in second and "— P1:" not in second


def test_dead_review_round_advances_nothing():
    """A reviewer that reports blocked bails without banking the review —
    the review record stays where it was."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"],
                  ("code-reviewer", {"outcome": "blocked",
                                     "summary": "cannot review"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        rv = load_state(slice_dir)["review"]
        assert (rv["runs"], rv["cycle"], rv["round"], rv["reviewed"]) \
            == (0, 0, 0, [])


def test_the_slice_review_reads_the_sweep_as_fact():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "code-reviewer")
        flat = prompt.replace("\n", " ")
        # the sweep's report is the gate paragraph, stated as fact
        assert "Deterministic fact from the driver" in prompt
        assert "GREEN" in prompt
        assert "an established input, so do not re-run them" in flat
        assert "Targeted runs remain yours" in flat
        # the slice model is explicit: testing and docs run after it
        assert "The test phase verifies the slice end to end" in flat
        assert "their absence is not a finding" in flat


def test_no_kill_behind_a_review_loses_what_it_found():
    """Nor one behind the operator's answer: the phases it read are read once
    its fix phases, or its question, are on record with them, and the question
    is there until its phase is."""
    def killed_at(k, loop, armed):
        """The review's record, `loop` dead at the `k`th save once `armed`."""
        real, saves = loop._save_state, []

        def save():
            real()
            if armed(loop):
                saves.append(1)
                if len(saves) == k:
                    raise KeyboardInterrupt
        loop._save_state = save
        with contextlib.suppress(AssertionError, KeyboardInterrupt,
                                 SystemExit):
            loop.run()
        assert len(saves) >= k
        return load_state(loop.slice_dir)["review"]

    for k in range(1, 9):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], reviewed(BLOCKER)],
                             repo_root=repo)
            rv = killed_at(k, r, lambda loop: not loop.script)
            assert not rv["reviewed"] or rv["fix_phases"], k

    for k in range(1, 9):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [
                V["exec_done"], V["review_issues"], V["exec_done"],
                V["review_issues"]], repo_root=repo)
            assert run_to_exit(r) == 4
            r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
            rv = killed_at(k, r, lambda loop: True)
            assert rv["question"] or "3" in rv["fix_phases"], k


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
