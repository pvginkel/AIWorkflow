"""Tests for red_run — the full test run after a slice's phases, and the road
of each red in it, over the scripted loop of testkit_loop.py: no session, no
git and no suite runs. What a test-fixer's round is told and what the driver
makes of its commits is test_run_sweep_fixer.py's.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run.py` or via pytest.
"""

import ast
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_routes  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import red_run  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_driver import PROJECT, patched, run_loop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    flat,
    kc_lists,
    kc_said,
    load_state,
    make_slice,
    pushes,
    pytest_red,
    rc,
    rows_of,
    sibling_phase_slice,
)

RED = ("app", "test")
# The driver's own runs of a red row's failing tests, by where they put it.
TESTS = {
    "in_slice": [{"test": "a.spec › adds", "tree": "red", "base": "green",
                  "placed": "phase"}],
    "before_slice": [{"test": "a.spec › adds", "tree": "red", "base": "red",
                      "placed": "older"}],
}


def rerun(outcome="red", placed=None):
    """A red row's re-run: `outcome`, and where its failing tests ran on the
    commit before the slice as well, where they put it."""
    if placed is None:
        return {"outcome": outcome, "log": "/logs/rerun.log",
                "duration_s": 1, "reds": None}
    return {"outcome": outcome, "log": "/logs/rerun.log", "duration_s": 1,
            "list": "/logs/listed.txt", "tests": TESTS[placed],
            "base": {"sha": "base123", "log": "/logs/base.log",
                     "duration_s": 1}}


def fixer(outcome, placed=None, target=None, summary="measured", effect=None):
    """A test-fixer's step."""
    verdict = {"outcome": outcome, "summary": summary}
    verdict.update({k: v for k, v in (("placed", placed), ("target", target))
                    if v})
    return ("test-fixer", verdict, *([effect] if effect else []))


# What a suite prints of the one test it is red on, as its runner sums it up.
SAYS = kc_said("app", "FAILED", *pytest_red(T_OLD))


class RedLoop(ScriptedLoop):
    """ScriptedLoop whose red sweep rows carry the fields a test gives them:
    `row_facts`, (component, verb) → the row's own; and whose suites print
    `says` where they are red, here as on the commit before the slice."""

    def __init__(self, slice_dir, script, row_facts=None, says="", **kw):
        super().__init__(slice_dir, script, **kw)
        self.row_facts = dict(row_facts or {})
        self.says = says

    def _base_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._base_exec(argv, cwd, log_file, env)
        log_file.write(self.says if rc_ == 1 else "")
        return rc_

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        row = super()._run_sweep_cmd(root, component, verb, out_dir,
                                     component_dir)
        if row["outcome"] == "red":
            row.update(self.row_facts.get((component, verb), {}))
            with open(row["log"], "a") as log_file:
                log_file.write(self.says)
        return row


def fixed(*reds, head=None):
    """A step's effect: the reds are gone, and HEAD at `head` where the step
    committed."""
    def effect(loop):
        loop.sweep_reds -= set(reds)
        if head:
            loop.fake_git.head = head
    return effect


def work(head, *then):
    """A code-writer's round: done, HEAD moved, and what else it did."""
    def effect(loop):
        loop.fake_git.head = head
        for step in then:
            step(loop)
    return (*V["exec_done"], effect)


def roles(loop):
    return [role for role, *_ in loop.spawned]


def prompts(loop, role):
    return [p for r, p in loop.prompts if r == role]


def ran(loop):
    """The run to its end, its announcements kept off the suite's output."""
    with contextlib.redirect_stdout(io.StringIO()):
        return run_to_exit(loop)


# -- where a red belongs ------------------------------------------------------

def test_a_red_is_placed_by_the_fixer_then_the_driver_and_never_by_an_earlier_word():
    def rec(sweep, placed, as_="issues"):
        return {"sweep": sweep, "as": as_, "placed": placed}
    red, flaky = {"rerun": rerun()}, {"rerun": rerun("green")}
    ours, older = ({"rerun": rerun(placed=p)}
                   for p in ("in_slice", "before_slice"))

    def whole(outcome):
        return {"rerun": {**rerun(), "whole_base": {"outcome": outcome}}}
    for row, record, said in (
            # the fixer's word on this very red outweighs the driver's one run
            (older, rec(2, "in_slice"), "in_slice"),
            (ours, rec(2, "before_slice"), "before_slice"),
            # but one that placed nothing leaves the driver's measurement
            (ours, rec(2, "unplaced"), "in_slice"),
            (older, rec(2, "unplaced"), "before_slice"),
            (red, rec(2, "unplaced"), "unplaced"),
            # the whole suite there says it too, where it measured something
            (whole("red"), rec(1, "in_slice"), "before_slice"),
            (whole("green"), rec(1, "before_slice"), "in_slice"),
            (whole("other_red"), None, "in_slice"),
            (whole("no_test_ran"), None, "in_slice"),
            # red there with nothing to tell the two apart is no word on it
            (whole("unread"), None, "in_slice"),
            (whole("unread"), rec(2, "unplaced"), "unplaced"),
            (whole("not_run"), None, "in_slice"),
            # an earlier run's round measured another red, on another commit
            (ours, rec(1, "before_slice"), "in_slice"),
            (older, rec(1, "in_slice"), "before_slice"),
            # nobody placed it: red twice is the slice's until shown otherwise,
            # whatever that round found, after a fix that did not last and
            # after a round that named no place
            (red, rec(1, "before_slice"), "in_slice"),
            (red, rec(1, "unplaced"), "in_slice"),
            (red, rec(1, "in_slice", as_="clean"), "in_slice"),
            # a fix that is gone leaves what its round measured
            (red, rec(2, "before_slice", as_="clean"), "before_slice"),
            (red, rec(2, None), "in_slice"),
            (red, None, "in_slice"),
            ({}, None, "in_slice"),
            ({"rerun": rerun("timeout")}, None, "in_slice"),
            # and one that passed again is nobody's
            (flaky, rec(1, "in_slice"), "unplaced"),
            (flaky, rec(1, "before_slice", as_="clean"), "unplaced"),
            (flaky, rec(2, None), "unplaced")):
        assert red_run.placing(row, record, 2) == said, (row, record)


def test_a_placement_is_read_however_it_is_written_and_nothing_else_is_one():
    for given, said in (("in_slice", "in_slice"), ("In-slice", "in_slice"),
                        (" `before slice` ", "before_slice"),
                        ("UNPLACED", "unplaced"), ("the slice's", None),
                        ("", None), (None, None), (["in_slice"], None)):
        assert red_run.placement(given) == said, given


def test_a_verdict_that_names_no_place_lets_no_reproduced_red_out():
    """An `issues` with no `placed`, or one that says something else, is no
    `unplaced`: nobody looked and could not tell. Nor is a `clean` that names
    none and committed nothing. The red is the slice's."""
    for outcome, placed in (("issues", None), ("issues", "somewhere"),
                            ("issues", "in-slice"), ("clean", None)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [
                V["exec_done"], fixer(outcome, placed),
                work("red2", fixed(RED)), V["review_signoff"], *TAIL],
                repo_root=repo, sweep_reds={RED},
                row_facts={RED: {"rerun": rerun()}})
            assert ran(r) == 0, placed
            state = load_state(slice_dir)
            assert list(state["red_phases"]) == ["2"], placed
            assert "noted_reds" not in state


def base_suites(loop):
    """The components whose suite ran whole on the commit before the slice."""
    return [argv[-1] for argv, _ in loop.base_runs]


def test_a_red_nobody_measured_is_measured_before_it_buys_a_phase():
    """The project's tests list no names and the round named no place: the
    suite runs whole on the commit before the slice. Red there on the test its
    runner names here too it is noted. Green, measuring nothing, or red with
    nothing that tells the two reds apart it is the slice's, so that none goes
    out unlooked at, and the phase's brief says what that run came to."""
    for on_base, says, said in (
            (False, SAYS, None), (True, SAYS, "GREEN: the slice's red."),
            (False, "", "RED, its tests not named: nothing says whether it is "
                        "this red, or older than the slice."),
            (3, "", "nothing ran."), (2, "", "not run.")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [
                V["exec_done"], fixer("issues"),
                *([work("red2", fixed(RED))] if said else []),
                V["review_signoff"], *TAIL], repo_root=repo,
                sweep_reds={RED}, row_facts={RED: {"rerun": rerun()}},
                base_gates=[on_base], says=says)
            assert ran(r) == 0, on_base
            assert base_suites(r) == ["app"]
            state = load_state(slice_dir)
            log = slice_dir / "sweeps" / "r1" / "repo_app_test_base.log"
            if said is None:
                [note] = state["noted_reds"]
                assert note["placed"] == "before_slice"
                assert "red_phases" not in state
                [row] = [row for row in state["gate_sweep"]["results"]
                         if row["outcome"] == "red"]
                assert {k: v for k, v in row["rerun"]["whole_base"].items()
                        if k != "duration_s"} == {
                    "sha": "base123", "outcome": "red", "log": str(log)}
                store = json.loads((slice_dir / "close-out.json").read_text())
                [entry] = store["entries"]
                assert entry["headline"] == \
                    "repo/app's tests fail, and did before this slice"
                body = "\n".join(entry["body"])
                said = "RED: older than the slice by this measurement."
            else:
                assert "noted_reds" not in state
                body = (slice_dir / "plan.md").read_text()
                body = body[body.index("### P2"):]
            assert "`kc project test --project app` went red in the full test run, " \
                "and again when the driver ran it whole on the same tree. " \
                "The whole suite on base123, the commit before the slice, " \
                f"came to: {said}" in " ".join(body.split())
            assert "- the whole suite on the commit before the slice, " \
                f"base123: {log}" in body


def test_a_red_that_is_placed_or_passed_again_is_not_run_on_the_base():
    """Nor a lint, nor a red whose second run came to nothing: its suite says
    as little there."""
    for step, facts in ((fixer("issues", "in_slice"), rerun()),
                        (fixer("issues", "before_slice"), rerun()),
                        (fixer("issues", "unplaced"), rerun()),
                        (fixer("issues"), rerun(placed="in_slice")),
                        (fixer("issues"), rerun(placed="before_slice")),
                        (fixer("issues"), rerun("green")),
                        (fixer("issues"), rerun("timeout"))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [V["exec_done"], step], repo_root=repo,
                        sweep_reds={RED, ("app", "lint")},
                        row_facts={RED: {"rerun": facts}})

            def killed(kind, why, records, section):
                if records:
                    raise KeyboardInterrupt
                return False
            r._append_phases = killed
            assert ran(r) == 130
            assert not r.base_runs, (step, facts)


def test_a_run_on_the_base_is_made_once_a_row_a_full_run():
    """A stop behind it, and one that measured nothing, leave it on record."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, repo = make_slice(tmp)
        web = ("web", "test")
        facts = {RED: {"rerun": rerun()}, web: {"rerun": rerun()}}
        r = RedLoop(slice_dir, [V["exec_done"], fixer("issues")],
                    repo_root=repo, sweep_reds={RED}, row_facts=facts,
                    base_gates=[2])
        real = red_run.plan

        def killed(*args):
            raise KeyboardInterrupt
        with patched(red_run, plan=killed):
            assert ran(r) == 130
        assert base_suites(r) == ["app"]
        r2 = RedLoop(slice_dir, [work("red2", fixed(RED)),
                                 V["review_signoff"], *TAIL],
                     resume=True, repo_root=repo, sweep_reds={RED},
                     row_facts=facts)
        assert red_run.plan is real
        assert ran(r2) == 0
        assert not r2.base_runs


def test_an_older_suite_red_on_a_later_commit_is_noted_again_not_a_phase():
    """In a project whose tests list no names and whose runner prints them.
    Its phase would be gated on that same red suite, and the run end on
    `gate_red`."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, repo = make_slice(tmp)
        lint = ("web", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice",
                                  summary="red 5 of 5 on both"),
            work("red2", fixed(lint)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED, lint}, says=SAYS,
            row_facts={RED: {"rerun": rerun()}}, base_gates=[False])
        assert ran(r) == 0
        state = load_state(slice_dir)
        [note] = state["noted_reds"]
        assert (note["sweep"], note["head"], note["placed"]) == (
            2, "red2", "before_slice")
        assert [[row["verb"] for row in rec["rows"]]
                for rec in state["red_phases"].values()] == [["lint"]]
        assert base_suites(r) == ["app"], "the fixer placed the first red"


def test_a_mix_of_older_and_whole_suite_reds_is_placed_nowhere():
    row = {"rerun": rerun(placed="before_slice")}
    assert red_run.placed_by_driver(row) == "before_slice"
    row["rerun"]["tests"] = [*TESTS["before_slice"],
                             {"test": "b", "placed": "suite_only"}]
    assert red_run.placed_by_driver(row) is None
    row["rerun"]["tests"].append(TESTS["in_slice"][0])
    assert red_run.placed_by_driver(row) == "in_slice"


class Shared:
    """What `course` asks of a loop, for a suite in a shared repo."""

    def _suite_fixer(self, row):
        return None

    def _is_shared(self, root):
        return True

    def _fix_sweep_red(self, *args):
        raise AssertionError("a fixer's commit cannot be taken back there")


def test_a_shared_repos_red_takes_no_fixer():
    """A phase takes it, but for one the driver measured as older than the
    slice, which no phase of the slice caused."""
    row = {"repo": "/work/Shared", "component": "root", "verb": "test"}
    sweep = {"run": 1}
    assert red_run.course(Shared(), sweep, row) == red_run.PHASE
    assert red_run.course(Shared(), sweep, {
        **row, "rerun": rerun(placed="in_slice")}) == red_run.PHASE
    assert red_run.course(Shared(), sweep, {
        **row, "rerun": rerun(placed="before_slice")}) == red_run.NOTED


# -- a red phase --------------------------------------------------------------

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


# -- the operator's question --------------------------------------------------

def asked(tmp, **kw):
    """A run stopped on a suite red again after its red phase."""
    slice_dir, repo = make_slice(tmp)
    r = RedLoop(slice_dir, [
        V["exec_done"], fixer("issues", "in_slice", summary="red 5 of 5"),
        work("red2")], repo_root=repo, sweep_reds={RED}, **kw)
    assert ran(r) == 4
    return slice_dir, repo, r


def test_a_row_red_again_after_its_phase_is_the_operators_question():
    """One red phase a row (C9). The document names the row, the phase and
    what was measured; the bail's details name the ruling that `Go on` is."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(
            tmp, row_facts={RED: {"rerun": rerun(placed="in_slice")}})
        assert roles(r) == ["code-writer", "test-fixer", "code-writer"], \
            "no second fixer, no second phase, no review"
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"]) == ("red_question", True)
        assert "- repo/app test: P2 was appended for it, and it is red again " \
            "in full test run r2" in bail["details"]
        assert "`- accept app test — <their words>`" in bail["details"]
        doc = Path(bail["document"]).read_text()
        assert Path(bail["document"]).name.endswith("red-question.md")
        assert "How the slice goes on with repo/app test still red" in doc
        assert "`kc project test --project app` fails on the slice's tree. " \
            "P2 was appended for it" in " ".join(doc.split())
        assert "What was measured: `kc project test --project app` went red" \
            in " ".join(doc.split())
        for option in ("Fix once more", "Go on", "Stop the slice"):
            assert option in doc
        state = load_state(slice_dir)
        assert state["run_phase"] == "sweep"
        assert state["red_question"] == {
            "sweep": 2, "commits": {str(repo): "red2"},
            "rows": [[str(repo), "app", "test"]]}


def test_fix_once_more_is_one_further_phase_and_red_after_it_asks_again():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        r2 = RedLoop(slice_dir, [work("red3")], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 4
        assert roles(r2) == ["code-writer"], "no sweep's fixer had again"
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2", "3"]
        assert state["sweep_runs"] == 3
        assert state["red_question"]["sweep"] == 3
        plan = (slice_dir / "plan.md").read_text()
        assert "- P2 was appended for it before this one, and it is red " \
            "again. The operator funded this phase" in plan
        assert "P2 and P3 were appended for it" in json.loads(
            (slice_dir / "bailout.json").read_text())["details"]


def test_go_on_accepts_the_row_and_the_slice_goes_on_to_its_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        plan = slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            "## Phases", "## Driver rulings\n\n- accept app test — go on\n\n"
            "## Phases"))
        r2 = RedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                     repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 0
        assert not r2.sweep_calls, "the run on record stands"
        assert "accepted by ruling (go on)" in prompts(r2, "code-reviewer")[0]
        state = load_state(slice_dir)
        assert "red_question" not in state
        assert "check" not in state["why_next"], \
            "no run takes the stop's line, so none is left for a later one"


def test_a_row_red_again_after_its_phase_is_asked_wherever_it_is_measured():
    """One red phase a row, then the question (C9), with no way past it. The
    driver's one run on the base can miss a race: a test-fixer put this very
    test in the slice, 7 of 14 against 0 of 5, over a run on the base that
    happened to be red."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice",
                                  summary="red 7 of 14 here, 0 of 5 there"),
            work("red2")], repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 4
        state = load_state(slice_dir)
        assert state["red_question"]["rows"] == [[str(repo), "app", "test"]]
        assert "noted_reds" not in state
        doc = Path(json.loads((slice_dir / "bailout.json").read_text())
                   ["document"]).read_text()
        assert "red 7 of 14 here, 0 of 5 there" in doc


def test_the_question_names_the_target_its_phase_will_have():
    """The one the fixer's verdict names as the fault's, where the first phase
    was too; the ruling that accepts the red names the red command's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        with patched(kc_environment,
                     load_project_dirs=kc_lists(repo=["app", "web"])):
            r = RedLoop(slice_dir, [
                V["exec_done"], fixer("issues", "in_slice", "web"),
                work("red2")], repo_root=repo, sweep_reds={RED})
            assert ran(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert "One further phase in `web`" in Path(
                bail["document"]).read_text()
            assert "`- accept app test — <their words>`" in bail["details"]
            r2 = RedLoop(slice_dir, [work("red3", fixed(RED)),
                                     V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo, sweep_reds={RED})
            r2.fake_git.head = r.fake_git.head
            assert ran(r2) == 0
        assert {rec["target"] for rec in load_state(slice_dir)[
            "red_phases"].values()} == {"web"}


def test_a_fixers_bare_component_is_the_one_of_the_repo_it_worked_in():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = RedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = {"app": repo, "web": repo}
        row = {"repo": str(sib), "component": "app", "verb": "test"}
        with patched(kc_environment, load_project_dirs=kc_lists(
                repo=["app", "web"], Sibling=["app", "lib"])):
            for named, target in (("app", "../Sibling"), ("`lib`", "lib"),
                                  ("web", "web"), ("../Sibling", "../Sibling"),
                                  ("the backend", None), (None, None)):
                assert r._fault_target(row, named) == target, named


def test_going_on_accepts_the_asked_suite_alone_in_a_repo_named_by_its_path():
    """A sibling's component whose name the primary has too has no Target of
    its own: `../Sibling` is the whole repo. The ruling names both, so that it
    covers no other suite there, and two of them are two rulings."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = RedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = {"app": repo, "web": repo}
        with patched(kc_environment, load_project_dirs=kc_lists(
                repo=["app", "web"], Sibling=["app", "web", "lib"])):
            rows = [{"repo": str(sib), "component": c, "verb": "lint"}
                    for c in ("app", "web", "lib")]
            named = [r._row_ruled(row) for row in rows]
            assert named == ["../Sibling:app", "../Sibling:web", "lib"]
            rulings, errors = r._rulings("## Driver rulings\n\n" + "".join(
                f"- accept {name} lint — go on\n" for name in named[:2]))
            assert not errors and len(rulings) == 2
            assert [r._covering(rulings, sib, c) is not None
                    for c in ("app", "web", "lib")] == [True, True, False]
            assert r._covering(rulings, repo, "app") is None
            [error] = r._rulings("## Driver rulings\n\n"
                                 "- accept ../Sibling:nope lint — go on\n")[1]
            assert "`nope` is no `kc project list` component of" in error


def test_going_on_says_how_far_the_word_reaches():
    """An `accept` covers its suite to the run's end: one given at the full
    test run let a build out that was red on another test, and its option did
    not say so."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        doc = Path(json.loads((slice_dir / "bailout.json").read_text())
                   ["document"]).read_text()
        assert ("This accepts any red test of repo/app for the rest of the "
                "run, one in a later build too.") in doc
        lint = {"repo": str(repo), "component": "app", "verb": "lint",
                "log": "lint.log"}
        try:
            red_run.ask(r, {"run": 2, "commits": {}}, [lint])
        except Bailout as bail:
            assert bail.asks[0]["options"][1]["line"].endswith(
                "This accepts any red `lint` of repo/app for the rest of the "
                "run.")


def test_a_stop_while_the_answers_phase_is_written_leaves_no_second_one():
    """The phase's record and the question's end are one write, so that a red
    after that phase asks again, also where the phase moved no commit, so that
    the question's stand."""
    for writes in (work("red3"), V["exec_done"]):
        stopped_on_the_answers_phase(writes)


def stopped_on_the_answers_phase(writes):
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        r2 = RedLoop(slice_dir, [], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        saved = r2._save_state

        def killed_once_recorded():
            saved()
            if "3" in red_run.phases(r2.state):
                raise KeyboardInterrupt
        r2._save_state = killed_once_recorded
        assert ran(r2) == 130
        r3 = RedLoop(slice_dir, [writes], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r3.fake_git.head = r.fake_git.head
        assert ran(r3) == 4
        assert list(load_state(slice_dir)["red_phases"]) == ["2", "3"]


def test_a_stop_before_the_question_is_on_record_asks_it_on_resume():
    """Nobody was asked, so nothing was answered."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"), work("red2")],
            repo_root=repo, sweep_reds={RED})

        def killed():
            raise SystemExit(130)
        r._restore_bases = killed       # what a bail does before its record
        assert ran(r) == 130
        r2 = RedLoop(slice_dir, [], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 4
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2"]
        assert state["red_question"]["rows"] == [[str(repo), "app", "test"]]


def test_the_answer_is_acted_on_before_another_suites_fixer_commits():
    """That commit is the driver's own and makes no other red of the one the
    operator answered on: a stop behind it asks nobody again."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(
                repo=["api", "app", "web"])):
        slice_dir, repo = make_slice(tmp)
        api, web = ("api", "test"), ("web", "test")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            work("red2", lambda loop: loop.sweep_reds.update({api, web}))],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 4
        r2 = RedLoop(slice_dir, [
            fixer("clean", "in_slice", effect=fixed(api, head="fix1")),
            fixer("blocked", summary="no browser")], resume=True,
            repo_root=repo, sweep_reds={RED, api, web})
        r2.fake_git.head = "red2"
        assert ran(r2) == 3
        state = load_state(slice_dir)
        assert "red_question" not in state
        assert list(state["red_phases"]) == ["2", "3"]
        r3 = RedLoop(slice_dir, [work("red3", fixed(RED)),
                                 V["review_signoff"], *TAIL],
                     resume=True, repo_root=repo, sweep_reds={RED})
        r3.fake_git.head = "fix1"
        assert ran(r3) == 0
        assert [b["reason"] for b in load_state(slice_dir)["bailouts"]] == [
            "red_question", "blocked"]


def test_a_question_that_failed_while_it_was_written_was_asked_of_nobody():
    """The error is the stop on record, and its resume asks."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"), work("red2")],
            repo_root=repo, sweep_reds={RED})

        def fails(row):
            raise run_loop.Bailout("protocol_failure",
                                   details="`kc project list` failed")
        r._row_ruled = fails
        assert ran(r) == 3
        assert "red_question" not in load_state(slice_dir)
        r2 = RedLoop(slice_dir, [], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 4
        assert list(load_state(slice_dir)["red_phases"]) == ["2"]


def test_a_commit_since_the_question_makes_the_red_a_new_one_to_ask_about():
    """The operator's own fix that did not hold funds no phase."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        r2 = RedLoop(slice_dir, [], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = "by-hand"
        assert ran(r2) == 4
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2"]
        assert state["red_question"]["commits"] == {str(repo): "by-hand"}


def test_other_sessions_commits_in_a_shared_repo_leave_the_answer_standing():
    class Loop:
        state = {"red_question": {
            "rows": [["/work/App", "app", "test"]],
            "commits": {"/work/App": "a1", "/work/Shared": "s1"}}}

        def _is_shared(self, root):
            return root.name == "Shared"
    row = {"repo": "/work/App", "component": "app", "verb": "test"}
    for app, shared, said in (("a1", "s1", True), ("a1", "s2", True),
                              ("a2", "s1", False)):
        sweep = {"commits": {"/work/App": app, "/work/Shared": shared}}
        assert red_run.answered(Loop(), sweep, row) is said
        assert not red_run.answered(Loop(), sweep, {**row, "verb": "lint"})


def test_the_answer_is_acted_on_before_a_run_made_again_for_anothers_commit():
    """Another session's commit in a shared repo has the full run made again,
    and this once it passes: the phase they asked for comes first. A commit in
    a repo that is the run's alone may be their own fix, and is run first."""
    for shared in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            with patched(kc_environment, load_project_dirs=kc_lists(
                    repo=["app"], Sibling=["lib"]),
                    shared_repo_dirs=lambda sib=sib, shared=shared:
                    {sib} if shared else set()):
                r = RedLoop(slice_dir, [
                    V["exec_done"], fixer("issues", "in_slice"), work("red2")],
                    repo_root=repo, sweep_reds={RED})
                assert ran(r) == 4
                r2 = RedLoop(slice_dir, [
                    *([work("red3")] if shared else []), V["review_signoff"],
                    *TAIL], resume=True, repo_root=repo)
                r2.fake_git.head = r.fake_git.head
                r2._sweep_heads = lambda targets, r2=r2, sib=sib: {
                    str(root): "theirs" if root == sib else r2.fake_git.head
                    for root in targets}
                assert ran(r2) == 0, shared
            state = load_state(slice_dir)
            assert list(state["red_phases"]) == ["2", "3"][:1 + shared]
            assert state["sweep_runs"] == 3 and "red_question" not in state


def test_of_two_rows_red_again_the_one_not_asked_about_gets_no_phase():
    """The question named one of them; the other went red behind it. Both are
    put together, and nothing is appended on an answer nobody gave."""
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, repo = make_slice(tmp)
        lint = ("web", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            work("red2", fixed(lint)), work("red3")],
            repo_root=repo, sweep_reds={RED, lint})
        assert ran(r) == 4
        assert load_state(slice_dir)["red_question"]["rows"] == [
            [str(repo), "app", "test"]]
        sweep = r.state["gate_sweep"]
        rows = [{**row, "outcome": "red", "green": False}
                for row in sweep["results"]
                if (row["component"], row["verb"]) in (RED, lint)]
        assert red_run.answered(r, sweep, rows[0])
        try:
            red_run.route(r, sweep, rows)
            raise AssertionError("nobody was asked")
        except run_loop.Bailout as bail:
            assert bail.reason == "red_question"
        assert list(r.state["red_phases"]) == ["2", "3"]
        assert r.state["red_question"]["rows"] == [
            [str(repo), *RED], [str(repo), *lint]]


# -- a noted red --------------------------------------------------------------

def test_an_older_red_is_noted_with_its_card_and_the_run_goes_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice",
                                  summary="red 4 of 5 on both"),
            V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 0
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1 and "red_phases" not in state
        [note] = state["noted_reds"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        entry = next(e for e in store["entries"] if e["id"] == note["entry"])
        assert entry["headline"] == \
            "repo/app's tests fail, and did before this slice"
        assert entry["proposal"].startswith("card: make repo/app's tests pass")
        assert any("red 4 of 5 on both" in line for line in entry["body"])
        for role in ("code-reviewer", "test-agent"):
            [prompt] = prompts(r, role)
            assert f"RED (reproduced, the failing tests alone: 1 of 1 red " \
                f"again; 1 older than the slice), noted (close-out " \
                f"{note['entry']})" in prompt
            assert "A RED row marked noted" in prompt


def test_a_stop_before_a_note_is_on_record_leaves_its_entry_written_once():
    class Dies(RedLoop):
        def _report(self, section, *args, **kw):
            eid = super()._report(section, *args, **kw)
            if section == "defect":
                raise KeyboardInterrupt
            return eid

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        facts = {"sweep_reds": {RED}, "row_facts": {RED: {
            "rerun": rerun(placed="before_slice")}}}
        assert ran(Dies(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice")],
            repo_root=repo, **facts)) == 130
        assert "noted_reds" not in load_state(slice_dir)
        r = RedLoop(slice_dir, [V["review_signoff"], *TAIL],
                    repo_root=repo, resume=True, **facts)
        assert ran(r) == 0
        store = json.loads((slice_dir / "close-out.json").read_text())
        [eid] = [e["id"] for e in store["entries"] if e["kind"] == "defect"]
        [note] = load_state(slice_dir)["noted_reds"]
        assert note["entry"] == eid


def test_a_noted_suite_measured_older_on_another_head_keeps_its_entry():
    """Its red goes on after a red phase for the lint moved the head, and the
    driver's runs put it before the slice there too: noted again, with no
    second fixer and no second entry."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice"),
            work("red2", fixed(lint)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED, lint},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 0
        [note] = load_state(slice_dir)["noted_reds"]
        assert (note["sweep"], note["head"]) == (2, "red2")
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]] == [
            "repo/app's tests fail, and did before this slice"]


def test_a_noted_suite_red_again_with_nothing_measured_is_the_slices():
    """What a fixer found on an earlier commit says nothing of this one, nor
    does a red that had only passed its re-run there, or a round that measured
    nothing. The phase's brief says whose red that round had."""
    for step, first in ((fixer("issues", "before_slice"), rerun()),
                        (fixer("issues", "unplaced"), rerun("green")),
                        (fixer("blocked"), rerun("green"))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            lint = ("app", "lint")

            def reproduces(loop):
                loop.row_facts[RED] = {"rerun": rerun()}
            r = RedLoop(slice_dir, [
                V["exec_done"], step, work("red2", fixed(lint), reproduces),
                work("red3", fixed(RED)), V["review_signoff"], *TAIL],
                repo_root=repo, sweep_reds={RED, lint},
                row_facts={RED: {"rerun": first}})
            assert ran(r) == 0, step
            state = load_state(slice_dir)
            assert [[row["verb"] for row in rec["rows"]]
                    for rec in state["red_phases"].values()] == [
                ["lint"], ["test"]], step
            assert "- The test-fixer's round (r1, on full test run r1) " \
                "answered" in (slice_dir / "plan.md").read_text()


def noted_and_unread(tmp, *second, prep=lambda loop: None):
    """A run whose `app` the test-fixer places before the slice, which is noted,
    and whose lint has its red phase, so that the full run is made again. The
    suite is red there too, and on the commit before the slice, and prints
    nothing that tells the two reds apart. `second` is the sessions from there,
    and `prep` is given the loop before them: (its slice folder, its loop)."""
    slice_dir, repo = make_slice(tmp)
    lint = ("app", "lint")
    return slice_dir, RedLoop(slice_dir, [
        V["exec_done"], fixer("issues", "before_slice"),
        work("red2", fixed(lint), prep), *second], repo_root=repo,
        sweep_reds={RED, lint}, base_gates=[False],
        row_facts={RED: {"rerun": rerun()}})


def test_a_noted_red_the_driver_cannot_read_is_measured_by_the_fixer_again():
    """It was taken for the slice's: a phase that nothing could turn green, its
    gate on that same suite, and the run ended there (blocking 14 of the review
    of the driver's fixes). Where the round places it in the slice, a new red
    beside the old one, it has that phase, whose brief is that round's."""
    review = V["review_signoff"], *TAIL
    for said, reds in (
            (fixer("issues", "before_slice"), []),
            (fixer("issues", "unplaced"), []),
            (fixer("clean", "before_slice", effect=fixed(RED, head="fix2")),
             []),
            (fixer("issues", "in_slice", summary="test_total is new"),
             ["test"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r = noted_and_unread(tmp, said, *(
                [work("red3", fixed(RED))] if reds else []), *review)
            assert ran(r) == 0, said
            state = load_state(slice_dir)
            assert [row["verb"] for rec in state["red_phases"].values()
                    for row in rec["rows"]] == ["lint", *reds], said
            assert base_suites(r) == ["app"], "the driver looked first"
            store = json.loads((slice_dir / "close-out.json").read_text())
            [note] = state["noted_reds"]
            assert [e["id"] for e in store["entries"]
                    if e["kind"] == "defect"] == [note["entry"]]
            assert (note["sweep"], note["head"]) == (
                (2, "red2") if said[1]["outcome"] == "issues" and not reds
                else (1, "abc123")), said
            plan = flat((slice_dir / "plan.md").read_text())
            assert ("The test-fixer's round (r2) answered `issues`: "
                    "test_total is new" in plan) is bool(reds)


def test_a_red_no_run_had_noted_has_no_second_round_of_the_fixers():
    """A fix that did not last: the suite is the slice's, and has its phase."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("clean", "in_slice", effect=fixed(head="fix1")),
            work("red2", fixed(RED)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED}, base_gates=[False],
            row_facts={RED: {"rerun": rerun()}})
        assert ran(r) == 0
        assert roles(r).count("test-fixer") == 1
        assert list(load_state(slice_dir)["red_phases"]) == ["2"]


def test_a_stop_in_a_fixers_second_round_has_the_resume_finish_it():
    """The first one's record is the suite's too, and is over."""
    def killed(*args, **kw):
        raise KeyboardInterrupt
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r = noted_and_unread(tmp, prep=lambda loop: setattr(
            loop, "_spawn", killed))
        assert ran(r) == 130
        r2 = RedLoop(slice_dir, [
            fixer("issues", "before_slice"), V["review_signoff"], *TAIL],
            resume=True, repo_root=r.repo_root)
        r2.fake_git.head = "red2"
        assert ran(r2) == 0
        rounds = [(rec["round"], rec["sweep"], rec["placed"]) for rec in
                  load_state(slice_dir)["base_dispatches"]
                  if rec["role"] == "test-fixer"]
        assert rounds == [(1, 1, "before_slice"), (2, 2, "before_slice")]


def two_suites(tmp, second, *then, other="web"):
    """A run whose `app` is noted as older than the slice and whose `other`
    gets a fixer's commit, `app`'s row being `second` from then on, and `then`
    what follows: (its slice folder, its loop)."""
    slice_dir, repo = make_slice(tmp)
    suite = (other, "test")

    def breaks_app(loop):
        fixed(suite, head="fix1")(loop)
        loop.row_facts[RED] = second
    rounds = {RED: fixer("issues", "before_slice"),
              suite: fixer("clean", "in_slice", effect=breaks_app)}
    return slice_dir, RedLoop(
        slice_dir, [V["exec_done"], *(rounds[k] for k in sorted(rounds)),
                    *then],
        repo_root=repo, sweep_reds={RED, suite},
        row_facts={RED: {"rerun": rerun(placed="before_slice")}})


def test_a_note_does_not_follow_another_suites_fix():
    """The commit the note was judged on is not the one that fix made: what it
    broke is measured, and has its phase, whether that suite's row comes after
    the noted one or before it, its commit made by then."""
    for fixed_suite in ("web", "api"):
        with tempfile.TemporaryDirectory() as tmp, patched(
                kc_environment, load_project_dirs=kc_lists(
                    repo=["api", "app", "web"])):
            slice_dir, r = two_suites(
                tmp, {"rerun": rerun(placed="in_slice")},
                work("red2", fixed(RED)), V["review_signoff"], *TAIL,
                other=fixed_suite)
            assert ran(r) == 0
            state = load_state(slice_dir)
            assert [(note["component"], note["head"])
                    for note in state["noted_reds"]] == [("app", "abc123")]
            [rec] = state["red_phases"].values()
            assert [(row["component"], row["verb"])
                    for row in rec["rows"]] == [RED]


def test_a_note_hides_no_containers_kill():
    """Neither on another suite's commit nor on its own, where the run is made
    again for another repo's red."""
    kill = {"killed": [{"name": "postgres", "kind": "service",
                        "memoryLimit": "512Mi"}]}
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, r = two_suites(tmp, kill)
        assert ran(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "service_oom_killed"
    row = {"repo": "/r", "component": "app"}
    state = {"noted_reds": [{**row, "sweep": 1, "head": "abc"}]}
    assert red_run.noted(state, row, {"/r": "abc"})
    assert not red_run.noted(state, row, {"/r": "def"})
    assert not red_run.noted(state, {**row, **kill}, {"/r": "abc"})


def test_a_fixer_blocked_on_a_red_that_passed_again_stops_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("blocked", summary="no browser here"),
            V["review_signoff"], *TAIL], repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun("green")}})
        assert ran(r) == 0
        state = load_state(slice_dir)
        [rec] = [d for d in state["base_dispatches"]
                 if d["role"] == "test-fixer"]
        assert (rec["outcome"], rec["as"]) == ("blocked", "issues")
        [noted] = state["noted_reds"]
        # and it is told, once, beside the red's own entry
        event, card = sorted(json.loads((slice_dir / "close-out.json"
                                         ).read_text())["entries"],
                             key=lambda e: e["kind"] != "event")
        assert card["id"] == noted["entry"]
        assert event["headline"] == (
            "The test-fixer was blocked on repo/app's red in full test run r1, "
            "which then passed, and the run went on")
        assert "no browser here" in flat("\n".join(event["body"]))
        assert close_out_routes.route(event)[0] == "record"


def test_a_blocked_fixers_event_is_entered_once_and_never_for_a_red_again():
    """A red it was blocked on that did not pass stops the run, whose stop is
    told by the resume; and one a phase is appended for is told as that."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("blocked", "in_slice", summary="no browser here"),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={RED}, row_facts={RED: {"rerun": rerun("green")}})
        real = r._append_phases

        def cured(*args):
            made = real(*args)
            if made:
                r.sweep_reds.clear()
            return made
        r._append_phases = cured
        assert ran(r) == 0 and not r.script
        [event] = [e for e in json.loads((slice_dir / "close-out.json"
                                          ).read_text())["entries"]
                   if "was blocked on" in e["headline"]]
        [pid] = load_state(slice_dir)["red_phases"]
        assert f"P{pid}" in flat(event["consequence"])


def test_a_noted_red_with_nothing_green_beside_it_is_not_said_to_have_run_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main"}, "noted_reds": [
            {"repo": str(repo), "component": "app", "head": "abc123",
             "sweep": 1, "entry": "B1"}]}
        row = {"repo": str(repo), "component": "app"}
        said = r._sweep_block({"commits": {str(repo): "abc123"}, "results": [
            {**row, "verb": "lint", "outcome": "nothing_ran"},
            {**row, "verb": "test", "outcome": "red"}]}, "GREEN-STANCE")
        assert "app test → RED, noted (close-out B1)" in said
        assert "No row above passed" in said
        assert "Nothing ran — no swept repo" not in said
        assert "GREEN-STANCE" not in said


# -- a container's kill --------------------------------------------------------

def test_a_kill_is_the_operators_and_the_resume_runs_the_suites_again():
    """No fixer is sent at a memory limit and no phase is appended for it. The
    memory moves no head, so the record goes with the stop."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        kill = [{"name": "postgres", "kind": "service",
                 "memoryLimit": "512Mi"}]
        r = RedLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                    sweep_reds={RED}, row_facts={RED: {"killed": kill}})
        assert ran(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "service_oom_killed"
        assert "`kc project test --project app` in" in bail["details"]
        assert load_state(slice_dir)["gate_sweep"] is None

        r2 = RedLoop(slice_dir, [V["review_signoff"], *TAIL], resume=True,
                     repo_root=repo)
        assert ran(r2) == 0
        assert load_state(slice_dir)["sweep_runs"] == 2


# -- a run that stands, and origin taken in since -----------------------------

def reviewed_twice(*effects):
    """A script whose first review funds a fix phase, `effects` its round's."""
    finding = {"id": "F1", "severity": "major", "impact": "blocking",
               "category": "correctness", "anchor": "failing-test",
               "summary": "off by one"}
    return [V["exec_done"],
            ("code-reviewer", {"outcome": "issues", "summary": "gaps",
                               "findings": [finding]}),
            work("fix2", *effects), V["review_signoff"]]


def test_a_green_run_stands_over_the_fix_phases_and_the_dispatches_say_so():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL], repo_root=repo)
        assert ran(r) == 0
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert state["gate_sweep"]["commits"] == {str(repo): "abc123"}
        first, second = prompts(r, "code-reviewer")
        said = ("repo moved since that run: each phase merged there since "
                "passed its own\ngate, what the wrap-up fixed passed one of "
                "its own, and what was committed after\nthem, the docs with "
                "it, passes the driver's gate before the push. The suites\n"
                "have not run whole on the tree as it stands.")
        assert said not in first and said in second
        assert said in prompts(r, "test-agent")[0]


def test_a_full_run_that_stands_leaves_a_question_of_deliverys_to_be_answered():
    """The answer is acted on where that red is met again, and a phase added
    over the stop has the loop pass here first."""
    for asked, kept in ((1, False), ("Delivery r1's gate", True)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [], repo_root=repo)
            r.state = {"history": [], "bases": {str(repo): "main"},
                       "phases": {}, "red_question": {
                           "sweep": asked, "commits": {}, "rows": []}}
            with contextlib.redirect_stdout(io.StringIO()):
                assert red_run.full_test_run(r) is False
            assert ("red_question" in r.state) is kept


def order_of(loop, **calls):
    """What `loop` did, in order, as its run goes: each session's role, and a
    word for each call of the methods named in `calls`."""
    order = []

    def noting(method, word):
        real = getattr(loop, method)

        def call(*args, **kw):
            order.append(args[0] if word is None else word)
            return real(*args, **kw)
        setattr(loop, method, call)
    for method, word in calls.items():
        noting(method, word)
    assert ran(loop) == 0
    return order


def test_origin_taken_in_since_has_the_suites_run_before_the_push():
    """Taken at the start of a fix phase, whose review does not wait for it;
    the push does, in a project with `test_phase` off too."""
    def origin_taken(loop):
        loop._note_origin(loop.repo_root)
    for config in (None, rc(test=False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = RedLoop(slice_dir, [
                *reviewed_twice(origin_taken), *TAIL], repo_root=repo)
            assert order_of(r, _spawn=None, _run_gate_sweep="sweep") == [
                "code-writer", "sweep", "code-reviewer", "code-writer",
                "code-reviewer", "doc-writer", "sweep", "test-agent"]
            assert "origin_since" not in load_state(slice_dir)["gate_sweep"]


def test_a_red_on_what_origin_brought_is_routed_and_never_the_test_agents():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)

        def origin_breaks(loop):
            loop._note_origin(repo)
            loop.sweep_reds.add(RED)
        r = RedLoop(slice_dir, [
            *reviewed_twice(origin_breaks), V["doc_done"],
            fixer("clean", "in_slice", effect=fixed(RED, head="fix3")),
            V["test_clean"]], repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[-3:] == ["doc-writer", "test-fixer", "test-agent"]
        assert load_state(slice_dir)["sweep_runs"] == 3


def test_a_moved_origin_is_taken_before_a_run_that_is_owed():
    """And not before the loop passes over a run that stands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(devlock=True, take_origin=True))
        (Path(tmp) / "specs" / "scripts").mkdir()   # the lease's folder
        r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL], repo_root=repo)
        order = order_of(r, _take_test_origin="take",
                         _run_gate_sweep="sweep")
        assert order[:2] == ["take", "sweep"]
        assert order.count("sweep") == 1
        assert set(order[2:]) == {"take"}, "before the lease, and in its wait"


def test_a_run_in_which_nothing_ran_is_made_again_once_a_head_moved():
    """It proved nothing, so it does not stand as a green one does: a fix
    phase may have brought the first command there is to run."""
    for outcome, runs in (("nothing_ran", 2), ("green", 1)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [*reviewed_twice(), *TAIL],
                        repo_root=repo)
            real = r._run_sweep_cmd

            def ran_it(*args, real=real, outcome=outcome, **kw):
                return {**real(*args, **kw), "outcome": outcome}
            r._run_sweep_cmd = ran_it
            assert ran(r) == 0
            assert load_state(slice_dir)["sweep_runs"] == runs, outcome


# -- the plan is the queue to the end ------------------------------------------

ADDED = "\n### P2 — Added\n\nTarget: app\n"


def adds_a_phase(loop):
    """The operator's edit, made while a session runs."""
    loop.plan_path.write_text(loop.plan_path.read_text() + ADDED)


def test_a_phase_added_while_the_review_runs_is_run_and_reviewed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], (*V["review_signoff"], adds_a_phase),
            work("added"), V["review_signoff"], *TAIL], repo_root=repo)
        assert ran(r) == 0
        assert roles(r) == ["code-writer", "code-reviewer", "code-writer",
                            "code-reviewer", "doc-writer", "test-agent"]
        assert "### P2 — Added ✅ DONE" in (slice_dir / "plan.md").read_text()


def test_a_phase_added_beside_a_clean_test_phase_is_run_and_tested():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            (*V["test_clean"], adds_a_phase),
            work("added"), V["review_signoff"], *TAIL], repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[2:] == ["doc-writer", "test-agent", "code-writer",
                                "code-reviewer", "doc-writer", "test-agent"]
        assert "### P2 — Added ✅ DONE" in (slice_dir / "plan.md").read_text()


def test_a_stop_before_a_fix_phases_section_is_written_runs_it_on_resume():
    """The section is all the plan has of it: written by the resume, it is a
    phase to run, not one to find unread."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, reviewed_twice()[:2], repo_root=repo)
        real = r._append_phases

        def killed(kind, why, records, section):
            if records:
                raise KeyboardInterrupt
            return real(kind, why, records, section)
        r._append_phases = killed
        assert ran(r) == 130
        assert "### P2" not in (slice_dir / "plan.md").read_text()
        r2 = RedLoop(slice_dir, [*reviewed_twice()[2:], *TAIL], resume=True,
                     repo_root=repo)
        assert ran(r2) == 0
        assert roles(r2) == ["code-writer", "code-reviewer", "doc-writer",
                             "test-agent"]


def test_a_review_after_a_stop_in_the_test_phase_starts_on_no_red():
    """The stop took back the ruling that accepted a red and added a phase:
    the resume enters at Acceptance, and the review it owes waits for the
    red as any does."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        plan = slice_dir / "plan.md"
        asked_plan = plan.read_text()
        plan.write_text(asked_plan.replace(
            "## Phases", "## Driver rulings\n\n- accept app test — go on\n\n"
            "## Phases"))
        r2 = RedLoop(slice_dir, [V["review_signoff"], V["doc_done"], (
            "test-agent", {"outcome": "blocked", "summary": "no stage"})],
            resume=True, repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 3
        plan.write_text(asked_plan + ADDED.replace("P2", "P3"))
        r3 = RedLoop(slice_dir, [work("added")], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r3.fake_git.head = r2.fake_git.head
        assert ran(r3) == 4
        assert roles(r3) == ["code-writer"], "asked, and nothing reviewed"
        assert load_state(slice_dir)["bailouts"][-1]["reason"] \
            == "red_question"


# -- the rules over other verbs, suites and repos ------------------------------

def test_a_red_before_the_drivers_own_push_is_settled_before_it():
    """Where the project has `test_phase` off the driver pushes, after the full
    run it makes again for what origin brought. A red there goes back to the loop, which routes
    it as any other, and nothing is pushed over it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False))

        def origin_breaks(loop):
            loop._note_origin(repo)
            loop.sweep_reds.add(RED)

        def fixes(loop):
            assert not pushes(loop), "pushed over the red"
            fixed(RED, head="fix3")(loop)
        r = RedLoop(slice_dir, [
            *reviewed_twice(origin_breaks),
            fixer("clean", "in_slice", effect=fixes), V["test_clean"]],
            repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[-3:] == ["code-reviewer", "test-fixer", "test-agent"]
        assert load_state(slice_dir)["sweep_runs"] == 3
        assert pushes(r) == [(str(repo), "main")]


def test_a_red_in_a_sibling_repo_has_its_phase_there():
    """By the component's name where a plan's Target of that name is the
    sibling's; by the sibling's path where the primary repo has a component
    of the same name, which shadows it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        app, lib = ("app", "lint"), ("lib", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2"), work("red3", fixed(lib)),
            work("red4", fixed(app)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={app, lib})
        with patched(kc_environment, load_project_dirs=kc_lists(
                repo=["app"], Sibling=["app", "lib"])):
            assert ran(r) == 0
        state = load_state(slice_dir)
        landed = {rec["target"]: state["phases"][pid]["landed"]["root"]
                  for pid, rec in state["red_phases"].items()}
        assert landed == {"app": str(repo), "../Sibling": str(sib),
                          "lib": str(sib)}
        for rec in state["red_phases"].values():
            [row] = rec["rows"]
            assert row["repo"] == landed[rec["target"]]


def test_a_lint_and_a_build_have_one_red_phase_each_too():
    """Red again after it is the operator's question, as a suite is, though
    no fixer measured anything."""
    for verb in ("lint", "build"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = RedLoop(slice_dir, [V["exec_done"], work("red2")],
                        repo_root=repo, sweep_reds={("app", verb)})
            assert ran(r) == 4, verb
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["question"]) == ("red_question", True)
            state = load_state(slice_dir)
            assert list(state["red_phases"]) == ["2"]
            assert state["red_question"]["rows"] == [[str(repo), "app", verb]]


def test_a_kill_on_a_lint_or_a_build_is_the_operators_and_no_phases():
    """More memory is what it takes, whatever command the kill cut short."""
    for verb in ("lint", "build"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            row = ("app", verb)
            r = RedLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                        sweep_reds={row}, row_facts={row: {"killed": [
                            {"name": "modern-app", "kind": "tool",
                             "memoryLimit": None}]}})
            assert ran(r) == 4, verb
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "service_oom_killed"
            assert f"`kc project {verb} --project app` in" in bail["details"]
            assert "red_phases" not in load_state(slice_dir)
            assert "### P2" not in (slice_dir / "plan.md").read_text()


def test_a_shared_repos_red_suite_is_a_phase_over_a_whole_run():
    """No test-fixer is sent there: its commit could not be taken back
    without other sessions' work."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        suite = ("lib", "test")
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(suite)), V["review_signoff"],
            *TAIL], repo_root=repo, sweep_reds={suite})
        with patched(kc_environment, shared_repo_dirs=lambda: {sib},
                     load_project_dirs=kc_lists(Sibling=["lib"])):
            assert ran(r) == 0
        assert roles(r) == ["code-writer", "code-writer", "code-reviewer",
                            "doc-writer", "test-agent"]
        [rec] = load_state(slice_dir)["red_phases"].values()
        assert rec["target"] == "lib"
        [row] = rec["rows"]
        assert (row["repo"], row["verb"], row["fixer"]) == (
            str(sib), "test", None)


def test_the_question_comes_before_the_other_rows_fixers():
    """The answer may stop the slice, so nothing is spent on another suite's
    red before it, one ahead of the question's row in the run too."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            work("red2", lambda loop: loop.sweep_reds.add(("api", "test")))],
            repo_root=repo, sweep_reds={RED})
        with patched(kc_environment,
                     load_project_dirs=kc_lists(repo=["api", "app"])):
            assert ran(r) == 4
        assert roles(r) == ["code-writer", "test-fixer", "code-writer"]
        state = load_state(slice_dir)
        assert [row["component"] for row in state["gate_sweep"]["results"]
                if row["outcome"] == "red"] == ["api", "app"]
        assert state["red_question"]["rows"] == [[str(repo), "app", "test"]]
        assert list(state["red_phases"]) == ["2"]


def test_a_red_phases_writer_round_is_a_red_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")
        r = SpawningLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(lint)), V["review_signoff"],
            *TAIL], repo_root=repo, sweep_reds={lint})
        with patched(kc_session, run_kc_session=r.run_kc_session):
            assert ran(r) == 0
        assert [(h["phase"], h["kind"])
                for h in rows_of(slice_dir, "code-writer")] == [
            ("1", "first"), ("2", "red-fix")]


def test_a_red_phase_keeps_what_its_targets_phases_never_print():
    """Read as the plan's reader reads it: the paths of every phase of the
    slice on that Target, and of no other's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Keys", "app", False, "Never print: keys/x.pem\n"),
            ("2", "Page", "web", False, "Never print: web.env\n"),
            ("3", "Chart", "app", False, "Never print: secrets/ca.yaml\n")])
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            *[V["exec_done"]] * 3, work("red2", fixed(lint)),
            V["review_signoff"], *TAIL], repo_root=repo, sweep_reds={lint})
        with patched(kc_environment,
                     load_project_dirs=kc_lists(repo=["app", "web"])):
            assert ran(r) == 0
        phases, errors = parse_plan((slice_dir / "plan.md").read_text())
        assert not errors
        assert (phases[-1].id, phases[-1].never_print) == (
            "4", ["keys/x.pem", "secrets/ca.yaml"])


def test_a_question_over_two_rows_asks_for_each():
    """One ask a row, since one may be fixed once more and the other
    accepted; the record and the details name both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"), work("red2"),
            work("red3")], repo_root=repo, sweep_reds={RED, ("web", "lint")})
        with patched(kc_environment,
                     load_project_dirs=kc_lists(repo=["app", "web"])):
            assert ran(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        doc = Path(bail["document"]).read_text()
        asks = doc.split("\n## ")[1:]
        assert len(asks) == doc.count("```decision ") == 2
        for ask, (component, verb, pid) in zip(asks, (
                ("app", "test", "P2"), ("web", "lint", "P3")), strict=True):
            assert ask.startswith("How the slice goes on with "
                                  f"repo/{component} {verb} still red\n")
            assert f"{pid} was appended for it" in ask
            assert f"One further phase in `{component}`" in ask
            assert f"- repo/{component} {verb}: {pid} was appended for it" \
                in bail["details"]
            assert f"`- accept {component} {verb} — <their words>`" \
                in bail["details"]
        assert load_state(slice_dir)["red_question"]["rows"] == [
            [str(repo), "app", "test"], [str(repo), "web", "lint"]]


# -- the module ---------------------------------------------------------------

def test_it_never_imports_the_driver():
    """run_loop runs as `__main__`: a module that imports it raises errors its
    own copy of the driver does not catch (loop_errors.py)."""
    tree = ast.parse((TOOLS / "red_run.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"pathlib", "close_out_store", "loop_errors", "over_a_stop",
                        "project_command", "sweep_prompts"}


def test_no_text_of_a_run_is_read_as_a_full_test_run():
    """A red of Delivery's is named by the run it is of, everywhere."""
    assert red_run.run_said(3) == "full test run r3"
    assert red_run.run_said("Delivery r2's gate") == "Delivery r2's gate"
    row = {"repo": "/work/App", "component": None, "verb": "test"}
    assert red_run.suite(row) == "App"
    assert red_run.command(row) == "kc project test"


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
