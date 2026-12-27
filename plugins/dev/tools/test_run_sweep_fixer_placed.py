"""Tests for run_sweep_fixer.py: what becomes of a red that its round did not settle, by where the
test-fixer placed it: a red phase of the slice, or a card.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_phases  # noqa: E402
import red_measurement  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import APP_TEST, fixer_rows, split_components  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SWEEP_RED, selecting_run  # noqa: E402
from testkit_script import sweep_fix  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    T_SORT,
    entries_in_full,
    flat,
    load_state,
    make_slice,
    reported,
    the_one_entry,
)
from testkit_step_lists import whys  # noqa: E402
from testkit_sweep import sweep_fixer_records  # noqa: E402
from testkit_verdicts import SHA_A  # noqa: E402


def test_a_red_the_sweeps_fixer_hands_back_as_the_slices_becomes_a_red_phase():
    """`issues`, and a `clean` that committed nothing: no commit stays, none
    is credited, and the driver appends a phase whose section carries the
    hand-back. It spends no generation; the sweep after it is green, and the
    slice review reads it with the rest."""
    def commits_two(loop):
        loop.fake_git.head = "fixer2"
        loop.fake_git.ahead["abc123..HEAD"] = "2"

    idle = "it answered clean and committed nothing — a re-run to green is " \
           "no fix"
    for verdict, effect, taken, said in (
            ({"outcome": "issues", "summary": "the product\nsorts wrong"},
             commits_two, 2, "the product sorts wrong"),
            ({"outcome": "clean", "summary": "green now"},
             lambda loop: None, 0, idle)):
        with tempfile.TemporaryDirectory() as tmp:
            verdict.update(placed="in_slice", commits=reported("/r", SHA_A))
            slice_dir, r, code = selecting_run(
                tmp, [V["exec_done"], ("test-fixer", verdict, effect),
                      V["exec_done"], V["review_signoff"], *TAIL],
                suites=SWEEP_RED)
            if taken:
                assert (r.repo_root, ("reset", "--hard", "abc123")) \
                    in r.fake_git.mutations("reset")
            assert code == 0 and not r.script
            assert [(role, phase) for role, phase, *_ in r.spawned][1:4] == [
                ("test-fixer", None), ("code-writer", "2"),
                ("code-reviewer", None)]
            state = load_state(slice_dir)
            [rec] = sweep_fixer_records(state)
            assert (rec["outcome"], rec["as"], rec["taken_back"],
                    rec["placed"], rec["commits"]) == (
                verdict["outcome"], "issues", taken, "in_slice", [])
            assert state["selection_reds"][0]["fixer"] == "issues"
            [row] = fixer_rows(slice_dir)
            assert row.get("as") == (None if taken else "issues")
            assert row.get("taken_back") == (taken or None)
            log = (slice_dir / "log.txt").read_text()
            assert ("leaves no commit (their tip was fixer2)" in log) \
                is bool(taken)
            assert ("→ `issues`"
                    + ("" if taken else " (it answered `clean`)")
                    + ": it placed the red in_slice\n") in log
            # the phase, its writer's brief, and what the run made of it
            assert state["generation"] == 0 and state["sweep_runs"] == 2
            assert state["gate_sweep"]["outcome"] == "green"
            assert (state["red_phases"]["2"]["target"],
                    state["red_phases"]["2"]["sweep"]) == (PROJECT, 1)
            text = (slice_dir / "plan.md").read_text()
            assert (f"### P2 — Resolve the full test run's red in {PROJECT} "
                    "✅ DONE") in text
            handed = ("- The test-fixer's round (r1) answered "
                      f"`{verdict['outcome']}`"
                      + ("" if taken else ", taken as `issues`")
                      + f": {said}\n")
            assert handed in text
            writer = [p for role, p in r.prompts if role == "code-writer"][1]
            assert handed in writer
            assert "Resolve each red failure-first" in writer
            assert whys(state)["sweep-2"] == (
                f"Follows P2, for full test run 1's red: repo/{PROJECT} test")
            assert state["review"]["reviewed"] == ["1", "2"]
            assert "made by the test-fixer" not in "".join(
                f.read_text() for f in (slice_dir / "doc_phase").glob("*.diff"))


def test_a_suite_red_again_after_its_fix_is_a_red_phase_and_another_has_its_round():
    """One round per suite per run: the second sweep's red on the fixed suite
    is a red phase's, told of the round; another suite's gets its own, and a
    phase on its own Target."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(),
                  ("test-fixer", {"outcome": "issues", "summary": "a race"}),
                  V["exec_done"], V["exec_done"], V["review_signoff"],
                  *TAIL],
            target="frontend", components=split_components, suites={
                ("frontend", "sweep"): [(1, [T_SORT]), (1, [T_RACE])],
                ("frontend", "sweep alone"): [(1, [T_SORT]), (1, [T_RACE])],
                ("backend", "sweep"): [(0, []), (1, [T_OLD])],
                ("backend", "sweep alone"): [(1, [T_OLD])]},
            touched=["frontend/a.ts"], tree=None)
        assert code == 0 and not r.script
        state = load_state(slice_dir)
        assert [(rec["round"], rec["sweep"], rec["component"], rec["as"])
                for rec in sweep_fixer_records(state)] == [
            (1, 1, "frontend", "clean"), (2, 2, "backend", "issues")]
        assert [(red["sweep"], red["cmd"].split()[-1], red.get("fixer"))
                for red in state["selection_reds"]] == [
            (1, "frontend", "clean"), (2, "frontend", None),
            (2, "backend", "issues")]
        assert [(pid, rec["target"], rec["rows"][0]["fixer"])
                for pid, rec in state["red_phases"].items()] == [
            ("2", "frontend", "The test-fixer's round (r1, on full test run "
                              "r1) answered `clean`: the new order"),
            ("3", "backend", "The test-fixer's round (r2) answered `issues`: "
                             "a race")]
        assert state["sweep_runs"] == 3


# -- a flake in the full test run: the test-fixer, then a card (AIWF-141) -----
#
# PilotApp slice 027: the frontend sweep was red twice on a spec a phase had
# already seen flake, found to be "a test race, not a product bug", and P9 was
# appended for it: two writer and review rounds and a second sweep, 72
# minutes. A red the test-fixer places before the slice or nowhere, and cannot
# settle, is a card request in the close-out report, never a phase.

def test_a_red_the_fixer_places_elsewhere_and_cannot_settle_is_a_card_request():
    """Before the slice, or nowhere: noted, its card asked for, no phase and
    no second full test run, and the review and Acceptance go on over it."""
    for placed, headline in (
            ("before_slice", "fail, and did before this slice"),
            ("unplaced", "fail, and nobody could tell since when")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            fixer = ("test-fixer", {"outcome": "issues", "placed": placed,
                                    "summary": "the page refetches"})
            script = [V["exec_done"], fixer, V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo,
                             sweep_reds={(PROJECT, "test")})
            assert run_to_exit(r) == 0
            assert not r.script
            assert "code-writer" not in [role for role, *_ in r.spawned[2:]]
            state = load_state(slice_dir)
            assert state["generation"] == 0 and "red_phases" not in state
            assert state["sweep_runs"] == 1, "nothing moved: nothing to sweep"
            assert state["noted_reds"] == [{
                "repo": str(repo), "component": PROJECT, "sweep": 1,
                "placed": placed, "entry": "B1", "head": r.fake_git.head,
                "logs": [str(slice_dir / "sweeps" / "r1"
                             / f"repo_{PROJECT}_test.log")]}]
            entry, route = the_one_entry(slice_dir)
            assert route == "card:author"
            assert entry["kind"] == "defect"
            assert entry["headline"] == f"repo/{PROJECT}'s tests {headline}"
            assert entry["labels"] == {**red_measurement.FLAKE_LABELS,
                                       "repo": repo.name}
            assert entry["proposal"].startswith("card: ")
            shown = flat(entries_in_full(slice_dir))
            assert "The test-fixer's round (r1) answered `issues`: the page " \
                "refetches" in shown
            # the row stays red, noted: the review and Acceptance read
            # that, not a red that owes a phase
            for role in ("code-reviewer", "test-agent"):
                prompt = next(p for rl, p in r.prompts if rl == role)
                assert (f"{PROJECT} test → RED, noted (close-out B1) — ") \
                    in prompt
                assert "It does not block the push" in flat(prompt)
                assert ("Every row that ran, but those a ruling covers or "
                        "marked noted, is GREEN") in flat(prompt)
            log = (slice_dir / "log.txt").read_text()
            assert ("close-out B1 asks for its card; the run goes on over it"
                    ) in log


def test_a_flake_whose_fix_did_not_hold_is_carded_and_not_fixed_twice():
    """One fixer round per suite per run: red again on the fixer's own commit,
    and again passing on its re-run, the suite goes to the card, not to a
    second round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], sweep_fix(), V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE]), (1, [T_RACE])]})
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned].count("test-fixer") == 1
        state = load_state(slice_dir)
        assert state["generation"] == 0 and "red_phases" not in state
        assert state["sweep_runs"] == 2
        [rec] = sweep_fixer_records(state)
        assert (rec["round"], rec["as"], rec["sweep"]) == (1, "clean", 1)
        row = next(row for row in state["gate_sweep"]["results"]
                   if row["verb"] == "test")
        assert state["noted_reds"] == [{
            "repo": str(r.repo_root), "component": PROJECT, "sweep": 2,
            "placed": "unplaced", "entry": "B1", "head": "fixer1",
            "logs": [row["log"], row["rerun"]["log"]]}]
        entry, route = the_one_entry(slice_dir)
        assert route == "card:author"
        assert entry["headline"] == (f"repo/{PROJECT}'s tests are flaky, and "
                                     "nobody made them deterministic")
        shown = flat(entries_in_full(slice_dir))
        assert f"red in full test run r2, on `{APP_TEST}`" in shown
        assert "The test-fixer's round (r1, on full test run r1) answered " \
            "`clean`: the new order" in shown
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert ", noted (close-out B1) — " in test_prompt


# -- a flake the fixer places in the slice owes a phase (AIWF-294) -----------
#
# PilotApp slice 039: a product regression was ruled a flake on a re-run that
# passed, the fixer named the product side and handed back `issues`, and the
# card it became let the branch go out red. The fixer's measurement routes it:
# placed in the slice, the red is a red phase's, and no card.

IN_SLICE = ("test-fixer", {"outcome": "issues", "placed": "in_slice",
                           "summary": "red 6 of 10 on main, 0 of 10 on "
                                      "base123: P1's pool deadlocks"})


def fixes_in_p2(loop):
    """The red phase's effect: its merge moves HEAD and the suite is green on
    it."""
    loop.fake_git.head = "p2fix9"
    loop.sweep_reds.discard((PROJECT, "test"))


def test_a_flake_the_fixer_places_in_the_slice_is_a_red_phase_and_no_card():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r, code = selecting_run(
            tmp, [V["exec_done"], IN_SLICE, (*V["exec_done"], fixes_in_p2),
                  V["review_signoff"], *TAIL],
            suites={(PROJECT, "sweep"): [(1, [T_RACE])]})
        assert code == 0 and not r.script
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer",
            "doc-writer", "test-agent"]
        state = load_state(slice_dir)
        [rec] = sweep_fixer_records(state)
        assert (rec["placed"], rec["as"]) == ("in_slice", "issues")
        assert state["generation"] == 0
        assert state["phases"]["2"]["status"] == "merged"
        assert "noted_reds" not in state
        assert not (slice_dir / "close-out.json").exists() \
            or not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"], "no card for the slice's own red"
        # the phase is told that the re-run passed, and what the fixer
        # measured, which outweighs it
        section = plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2")
        assert "- its re-run (flaky: passed on re-run; " in section
        assert ("- The test-fixer's round (r1) answered `issues`: "
                f"{IN_SLICE[1]['summary']}") in section
        log = (slice_dir / "log.txt").read_text()
        assert (f"[test-fixer] repo/{PROJECT} test → `issues`: it placed the "
                "red in_slice\n") in log


def test_a_resume_after_an_in_slice_placement_goes_on_in_its_red_phase():
    """Killed in the red phase's writer, and killed before the phase was in
    the plan: the resume runs that phase, with no second fixer round."""
    def killed(*args):
        raise KeyboardInterrupt

    for in_the_writer in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r1 = ScriptedLoop(slice_dir, [
                V["exec_done"], IN_SLICE,
                *([(*V["exec_done"], killed)] if in_the_writer else [])],
                repo_root=repo, sweep_reds={(PROJECT, "test")})
            if not in_the_writer:
                r1._append_phases = lambda kind, why, records, *_: (
                    killed() if kind == "red" and records else False)
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r1) == 130
            state = load_state(slice_dir)
            assert state["red_phases"]["2"]["appended"] is in_the_writer
            assert sweep_fixer_records(state)[0]["placed"] == "in_slice"

            r = ScriptedLoop(slice_dir, [
                (*V["exec_done"], fixes_in_p2), V["review_signoff"], *TAIL],
                resume=True, repo_root=repo, sweep_reds={(PROJECT, "test")})
            assert run_to_exit(r) == 0
            assert not r.script
            assert (r.spawned[0][0], r.spawned[0][1]) == ("code-writer", "2")
            assert IN_SLICE[1]["summary"] in r.prompts[0][1]
            assert load_state(slice_dir)["sweep_runs"] == 2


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
