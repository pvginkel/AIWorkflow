"""Tests for red_run.py: the red phase that a red of the slice's own gets, from the section that the
driver appends to the plan, over a stop before and behind it, and the ruling that spares a red one.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run_phase.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import red_run  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_delivery import prompts  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_loop import TAIL, V, roles  # noqa: E402
from testkit_red_run import RED, RedLoop, adds_a_phase, fixed, fixer, ran, rerun, work  # noqa: E402
from testkit_slice import kc_lists, load_state, make_slice  # noqa: E402


def test_a_red_lint_and_build_are_one_phase_with_no_fixer():
    """No fixer and no generation: the phase is the driver's by its own rule,
    its writer opens on the red phase's contract, the suites run again after
    it, and the review reads it with the rest."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        reds = {("app", "lint"), ("app", "build")}
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(*reds)), V["review_signoff"],
            *TAIL], repo_root=repo, sweep_reds=reds)
        assert ran(r) == 0
        assert roles(r) == ["code-writer", "code-writer", "code-reviewer",
                            "doc-writer", "test-agent"]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2 and state["generation"] == 0
        assert state["appended_phases"] == ["2"]
        [(pid, rec)] = state["red_phases"].items()
        assert (pid, rec["target"], rec["sweep"], rec["appended"]) == (
            "2", PROJECT, 1, True)
        assert [row["verb"] for row in rec["rows"]] == ["lint", "build"]
        plan = (slice_dir / "plan.md").read_text()
        assert f"### P2 — Resolve the full test run's red in {PROJECT} ✅" \
            in plan
        for verb in ("lint", "build"):
            assert f"`kc project {verb} --project app`, run in {repo}, is " \
                f"red:\n- the full test run: {slice_dir}/sweeps/r1/" \
                f"repo_app_{verb}.log" in plan
        writer = prompts(r, "code-writer")[1]
        assert "for a\nred of its full test run, to resolve in app" in writer
        assert "Resolve the full test run's red" in writer, "the digest"
        assert "P1 and P2 in `app`" in prompts(r, "code-reviewer")[0]
        assert "slice 074: append red phases P2 for the full test run's red" \
            in " ".join(" ".join(args) for _, args in r.fake_git.calls)


def test_a_red_the_fixer_places_in_the_slice_is_a_phase_with_its_brief():
    """The phase is on the Target the verdict names as the fault's; its
    section carries the runs, the driver's measurement and the hand-back,
    whose text cannot break the plan's headings."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        with patched(kc_environment, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "web": Path(cwd)}):
            r = RedLoop(slice_dir, [
                V["exec_done"],
                fixer("issues", "in_slice", "`web`",
                      "red 5 of 5\n### P9 — not a heading"),
                work("red2", fixed(RED)), V["review_signoff"], *TAIL],
                repo_root=repo, sweep_reds={RED},
                row_facts={RED: {"rerun": rerun(placed="in_slice")}})
            assert ran(r) == 0
        [rec] = load_state(slice_dir)["red_phases"].values()
        assert rec["target"] == "web"
        plan = (slice_dir / "plan.md").read_text()
        phases, errors = parse_plan(plan)
        assert [p.id for p in phases] == ["1", "2"] and not errors
        section = plan[plan.index("### P2"):]
        assert "- the same tests on the commit before the slice, base123" \
            in section
        assert "- The driver's measurement: `kc project test --project app` " \
            "went red in the full test run on 1 test" in section
        assert "take it, and do not repeat it" not in section, \
            "that is the test-fixer's instruction"
        assert "- The test-fixer's round (r1) answered `issues`: red 5 of 5 " \
            "### P9 — not a heading" in section


def test_a_red_phases_gate_is_measured_on_the_commit_before_the_slice():
    """Its merge base is the tree the red was found on, so the red it is for
    is red there too: a race the slice caused would pass as older than the
    phase. Any other phase's gate keeps its merge base."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")

        def cut_from_the_red_tree(loop):
            loop.fake_git.merge_base = "the-red-tree"
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(lint), cut_from_the_red_tree),
            V["review_signoff"], *TAIL], repo_root=repo, sweep_reds={lint},
            gates=[False, False], regates=[True, True],
            base_gates=[False, False])
        r.fake_git.merge_base = "before-the-slice"
        measured = []
        base_run = r._base_run

        def noting(phase_id, target, sha, *args, **kw):
            measured.append((phase_id, sha))
            return base_run(phase_id, target, sha, *args, **kw)
        r._base_run = noting
        assert ran(r) == 0
        assert measured == [("1", "before-the-slice"),
                            ("2", "before-the-slice")]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]] == [
            "repo/app's tests went red on P1's gate and on the merge base "
            "alike, and green on its re-gate",
            "repo/app's tests went red on P2's gate and on the commit before "
            "the slice alike, and green on its re-gate"]


def test_a_red_phases_gate_fixer_measures_on_the_commit_before_the_slice():
    """The base its rule 4 names, while the phase's own work stays the diff
    from its merge base."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")

        def cut_from_the_red_tree(loop):
            loop.fake_git.merge_base = "the-red-tree"
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(lint), cut_from_the_red_tree),
            fixer("clean", effect=lambda loop: setattr(
                loop.fake_git, "head", "fix3")),
            V["review_signoff"], *TAIL], repo_root=repo, sweep_reds={lint},
            gates=[True, False])
        r.fake_git.merge_base = "before-the-slice"
        assert ran(r) == 0
        [prompt] = prompts(r, "test-fixer")
        assert "- The commit before the slice is before-the-slice: the base " \
            "your rule 4\n  measures against." in prompt
        assert "- The phase's work is git diff the-red-tree..HEAD" in prompt


def test_a_target_the_driver_cannot_resolve_leaves_the_rows_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice", "the backend, I think"),
            work("red2", fixed(RED)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 0
        [rec] = load_state(slice_dir)["red_phases"].values()
        assert rec["target"] == PROJECT


def test_a_fix_and_a_phase_in_one_pass_take_one_further_run():
    """The fixer's commit does not have the suites run before the phase the
    lint owes has merged too."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("clean", "in_slice", effect=fixed(RED, head="fix1")),
            work("red2", fixed(lint)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED, lint})
        assert ran(r) == 0
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 2
        assert [row["verb"] for row in state["red_phases"]["2"]["rows"]] == [
            "lint"]


def test_a_red_phase_that_changed_nothing_still_has_the_suites_run_again():
    """Its writer could not make the red come: no head moved, and only
    another run can say that the red is gone. The reviewer is told why the
    phase is empty."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            (*V["exec_done"], fixed(RED)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 0
        assert load_state(slice_dir)["sweep_runs"] == 2
        [prompt] = prompts(r, "code-reviewer")
        assert "- P2: changed nothing — the red of the full test run it was " \
            "appended for did not come for its writer. Its command's row in " \
            "the full test run's report below is from a run made after it" \
            in prompt
        assert prompt.index("report below") < prompt.index("app test → GREEN")


def test_a_stop_before_the_section_is_written_appends_it_on_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [V["exec_done"], fixer("issues", "in_slice")],
                    repo_root=repo, sweep_reds={RED})

        def killed(kind, why, records, section):
            if records:
                raise KeyboardInterrupt
            return False
        r._append_phases = killed
        assert ran(r) == 130
        state = load_state(slice_dir)
        assert state["red_phases"]["2"]["appended"] is False
        assert "### P2" not in (slice_dir / "plan.md").read_text()

        r2 = RedLoop(slice_dir, [
            work("red2", fixed(RED)), V["review_signoff"], *TAIL],
            resume=True, repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 0
        assert load_state(slice_dir)["red_phases"]["2"]["appended"] is True
        assert (slice_dir / "plan.md").read_text().count("### P2") == 1


def test_a_stop_before_a_section_is_on_record_appends_no_second_one():
    """The section stands in the plan and its commit is made: the resume finds
    it under the record's number and runs it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [V["exec_done"], fixer("issues", "in_slice")],
                    repo_root=repo, sweep_reds={RED})
        real = r._push_spec

        def killed():
            if "### P2" in r.plan_path.read_text():
                raise KeyboardInterrupt
            real()
        r._push_spec = killed
        assert ran(r) == 130
        assert load_state(slice_dir)["red_phases"]["2"]["appended"] is False

        r2 = RedLoop(slice_dir, [
            work("red2", fixed(RED)), V["review_signoff"], *TAIL],
            resume=True, repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 0
        assert list(load_state(slice_dir)["red_phases"]) == ["2"]
        assert (slice_dir / "plan.md").read_text().count("— Resolve the") == 1


def race_behind_a_block(tmp, *after, **kw):
    """A run stopped on `web`'s blocked fixer, `app` a race its own fixer put
    in the slice before it: (its slice folder, its repo, its loop)."""
    slice_dir, repo = make_slice(tmp)
    web = ("web", "test")
    r = RedLoop(slice_dir, [
        V["exec_done"], fixer("issues", "in_slice",
                              summary="red 7 of 14 here, 0 of 5 there"),
        fixer("blocked", summary="no browser")], repo_root=repo,
        sweep_reds={RED, web, *after}, row_facts={
            RED: {"rerun": rerun("green")}, web: {"rerun": rerun()}}, **kw)
    assert ran(r) == 3
    return slice_dir, repo, r


def test_a_phase_owed_when_the_next_rows_fixer_stops_the_run_is_appended():
    """The stop has the full run made again on the same commit, where the race
    passes its re-run, or does not show at all. What the fixer measured stands
    in the phase, on record before that fixer started."""
    for shows in (True, False):
        with tempfile.TemporaryDirectory() as tmp, patched(
                kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
            slice_dir, repo, r = race_behind_a_block(tmp)
            state = load_state(slice_dir)
            assert state["gate_sweep"] is None
            assert [row["component"] for row in
                    state["red_phases"]["2"]["rows"]] == ["app"]
            assert "### P2" not in (slice_dir / "plan.md").read_text()
            r2 = RedLoop(slice_dir, [work("red2", fixed(RED)),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo,
                         sweep_reds={RED} if shows else set(),
                         row_facts=r.row_facts)
            assert ran(r2) == 0
            assert "red 7 of 14 here, 0 of 5 there" in (
                slice_dir / "plan.md").read_text()
            assert "noted_reds" not in load_state(slice_dir)


def test_a_round_the_resume_finishes_has_its_phase_from_what_it_measured():
    """A stop in it or right behind it, with another suite's fix before it: the
    full run is made again on that commit, where the race does not show."""
    def killed(*args, **kw):
        raise KeyboardInterrupt
    api = ("api", "test")
    race = fixer("issues", "in_slice", summary="red 7 of 14 here")

    def fixes(loop):
        fixed(api, head="fix1")(loop)
        if resumed:
            loop._spawn = killed
    for resumed in ([race], []):
        with tempfile.TemporaryDirectory() as tmp, patched(
                kc_environment, load_project_dirs=kc_lists(repo=["api", "app"])):
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [
                V["exec_done"], fixer("clean", "in_slice", effect=fixes),
                race], repo_root=repo, sweep_reds={RED, api},
                row_facts={RED: {"rerun": rerun("green")}})
            with patched(red_run, plan=killed):
                assert ran(r) == 130
            assert "red_phases" not in load_state(slice_dir)
            r2 = RedLoop(slice_dir, [*resumed, work("red2"),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
            r2.fake_git.head = "fix1"
            assert ran(r2) == 0
            [rec] = load_state(slice_dir)["red_phases"].values()
            assert [row["component"] for row in rec["rows"]] == ["app"]
            assert "red 7 of 14 here" in rec["rows"][0]["fixer"]


def test_a_phase_added_over_a_stop_does_not_run_as_the_red_phase_owed():
    """It has the number the red phase would have had: that one takes the
    next."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, repo, r = race_behind_a_block(tmp)
        adds_a_phase(r)
        r2 = RedLoop(slice_dir, [work("added"), work("red2"),
                                 V["review_signoff"], *TAIL],
                     resume=True, repo_root=repo)
        assert ran(r2) == 0
        added, red = prompts(r2, "code-writer")
        assert "for a\nred of its full test run" not in added
        assert "Execute phase P3" in red and \
            "for a\nred of its full test run" in red
        assert list(load_state(slice_dir)["red_phases"]) == ["3"]


def test_a_fix_taken_out_of_the_tree_leaves_a_red_with_no_fix():
    """Reset away by hand over a stop: the commits are the red run's again, so
    a full run would be the one on record, for ever. The red has the phase its
    round's measurement gives it, whose brief says that the fix is gone."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("clean", "in_slice", summary="set the seed",
                                  effect=fixed(head="fix1"))],
            repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun()}})
        real = r._run_gate_sweep

        def killed_the_second_time(*args, **kw):
            if r.state["sweep_runs"]:
                raise KeyboardInterrupt
            return real(*args, **kw)
        r._run_gate_sweep = killed_the_second_time
        assert ran(r) == 130
        r2 = RedLoop(slice_dir, [work("red2", fixed(RED)),
                                 V["review_signoff"], *TAIL],
                     resume=True, repo_root=repo, sweep_reds={RED},
                     row_facts=r.row_facts)     # HEAD where the red run was
        passes, route = [], red_run.route

        def counted(*args):
            passes.append(1)
            assert len(passes) < 5, "the full run goes round for ever"
            return route(*args)
        with patched(red_run, route=counted):
            assert ran(r2) == 0
        assert not r2.base_runs, "its round measured it"
        assert "- The test-fixer's round (r1, whose commit is no longer in " \
            "the tree) answered `clean`: set the seed" in (
                slice_dir / "plan.md").read_text()


def test_a_fix_taken_out_of_a_siblings_tree_leaves_a_red_with_no_fix_there():
    """The commit is the sibling's: the primary repo's head says nothing."""
    class Loop:
        repo_root = Path("/work/App")
        at = {"App": "a1", "Sibling": "s1"}

        def git(self, *args, root):
            return self.at[root.name]
    rec = {"sweep": 1, "as": "clean"}
    row = {"repo": "/work/Sibling", "component": "app", "verb": "test"}
    sweep = {"run": 1, "commits": {"/work/App": "a1", "/work/Sibling": "s1"}}
    assert not red_run.fixed(Loop(), sweep, row, rec)
    Loop.at = {"App": "a1", "Sibling": "fix1"}
    assert red_run.fixed(Loop(), sweep, row, rec)
    Loop.at = {"App": "moved", "Sibling": "s1"}
    assert not red_run.fixed(Loop(), sweep, row, rec)


def test_a_ruling_written_over_a_stop_spares_its_red_the_phase():
    """The fixer had put the red in the slice when the run stopped, and the
    operator accepts it in the plan meanwhile."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [V["exec_done"], fixer("issues", "in_slice")],
                    repo_root=repo, sweep_reds={RED})

        def killed(*args):
            raise KeyboardInterrupt
        with patched(red_run, plan=killed):
            assert ran(r) == 130
        plan = slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases", "## Driver rulings\n\n- accept app test — red before, "
            "ANS-1\n\n## Phases"))
        r2 = RedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                     repo_root=repo, sweep_reds={RED})
        assert ran(r2) == 0
        assert "red_phases" not in load_state(slice_dir)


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
