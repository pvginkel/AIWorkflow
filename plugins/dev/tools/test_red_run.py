"""Tests for red_run — the full test run after a slice's phases, and the road
of each red in it, over the scripted loop of testkit_loop.py: no session, no
git and no suite runs. What a test-fixer's round is told and what the driver
makes of its commits is test_run_sweep_fixer.py's. A red phase, the operator's
question, a noted red and a run that stands have a suite each, test_red_run_*.py.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run.py` or via pytest.
"""

import ast
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import red_run  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_loop import TAIL, SpawningLoop, V, roles  # noqa: E402
from testkit_red_run import (  # noqa: E402
    RED,
    SAYS,
    TESTS,
    RedLoop,
    base_suites,
    fixed,
    fixer,
    ran,
    rerun,
    reviewed_twice,
    work,
)
from testkit_slice import (  # noqa: E402
    kc_lists,
    load_state,
    make_slice,
    pushes,
    rc,
    rows_of,
    sibling_phase_slice,
)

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
                        "project_command", "same_red", "sweep_prompts"}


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
