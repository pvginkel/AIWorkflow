"""Tests for red_run — the full test run after a slice's phases, and the road
of each red in it, over the scripted loop of test_run_loop.py: no session, no
git and no suite runs. What a test-fixer's round is told and what the driver
makes of its commits is that suite's.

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

import red_run  # noqa: E402
import test_run_loop as t  # noqa: E402

V, PROJECT = t.V, t.PROJECT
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


class RedLoop(t.ScriptedLoop):
    """ScriptedLoop whose red sweep rows carry the fields a test gives them:
    `row_facts`, (component, verb) → the row's own."""

    def __init__(self, slice_dir, script, row_facts=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.row_facts = dict(row_facts or {})

    def _run_sweep_cmd(self, root, component, verb, out_dir,
                       component_dir=None):
        row = super()._run_sweep_cmd(root, component, verb, out_dir,
                                     component_dir)
        if row["outcome"] == "red":
            row.update(self.row_facts.get((component, verb), {}))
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
        return t.run_to_exit(loop)


# -- where a red belongs ------------------------------------------------------

def test_a_red_is_placed_by_the_fixer_then_the_driver_then_an_earlier_word():
    def rec(sweep, placed, as_="issues"):
        return {"sweep": sweep, "as": as_, "placed": placed}
    red, flaky = {"rerun": rerun()}, {"rerun": rerun("green")}
    ours, older = ({"rerun": rerun(placed=p)}
                   for p in ("in_slice", "before_slice"))
    for row, record, said in (
            # the fixer's word on this very red outweighs the driver's one run
            (older, rec(2, "in_slice"), "in_slice"),
            (ours, rec(2, "before_slice"), "before_slice"),
            # but one that placed nothing leaves the driver's measurement
            (ours, rec(2, "unplaced"), "in_slice"),
            (older, rec(2, "unplaced"), "before_slice"),
            (red, rec(2, "unplaced"), "unplaced"),
            # an earlier run's round counts after the driver's own
            (ours, rec(1, "before_slice"), "in_slice"),
            (red, rec(1, "before_slice"), "before_slice"),
            # nobody placed it: red twice is the slice's until shown otherwise,
            # after a fix that did not last and a round that came to nothing
            (red, rec(1, "in_slice", as_="clean"), "in_slice"),
            (red, rec(2, None), "in_slice"),
            (red, None, "in_slice"),
            ({}, None, "in_slice"),
            ({"rerun": rerun("timeout")}, None, "in_slice"),
            # and one that passed again is nobody's
            (flaky, rec(1, "before_slice", as_="clean"), "unplaced"),
            (flaky, rec(2, None), "unplaced")):
        assert red_run.placing(row, record, 2) == said, (row, record)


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
    assert red_run.course(Shared(), 1, row) == red_run.PHASE
    assert red_run.course(Shared(), 1, {
        **row, "rerun": rerun(placed="in_slice")}) == red_run.PHASE
    assert red_run.course(Shared(), 1, {
        **row, "rerun": rerun(placed="before_slice")}) == red_run.NOTED


# -- a red phase --------------------------------------------------------------

def test_a_red_lint_and_build_are_one_phase_with_no_fixer():
    """No fixer and no generation: the phase is the driver's by its own rule,
    its writer opens on the red phase's contract, the suites run again after
    it, and the review reads it with the rest."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        reds = {("app", "lint"), ("app", "build")}
        r = RedLoop(slice_dir, [
            V["exec_done"], work("red2", fixed(*reds)), V["review_signoff"],
            *t.TAIL], repo_root=repo, sweep_reds=reds)
        assert ran(r) == 0
        assert roles(r) == ["code-writer", "code-writer", "code-reviewer",
                            "test-agent", "doc-writer"]
        state = t.load_state(slice_dir)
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
                f"red:\n- the sweep's run: {slice_dir}/sweeps/r1/" \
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
        slice_dir, repo = t.make_slice(tmp)
        with t.patched(t.run_loop, load_project_dirs=lambda cwd: {
                "app": Path(cwd), "web": Path(cwd)}):
            r = RedLoop(slice_dir, [
                V["exec_done"],
                fixer("issues", "in_slice", "`web`",
                      "red 5 of 5\n### P9 — not a heading"),
                work("red2", fixed(RED)), V["review_signoff"], *t.TAIL],
                repo_root=repo, sweep_reds={RED},
                row_facts={RED: {"rerun": rerun(placed="in_slice")}})
            assert ran(r) == 0
        [rec] = t.load_state(slice_dir)["red_phases"].values()
        assert rec["target"] == "web"
        plan = (slice_dir / "plan.md").read_text()
        phases, errors = t.parse_plan(plan)
        assert [p.id for p in phases] == ["1", "2"] and not errors
        section = plan[plan.index("### P2"):]
        assert "- the same tests on the commit before the slice, base123" \
            in section
        assert "- The driver's measurement: `kc project test --project app` " \
            "went red in the sweep on 1 test" in section
        assert "take it, and do not repeat it" not in section, \
            "that is the test-fixer's instruction"
        assert "- The test-fixer's round (r1) answered `issues`: red 5 of 5 " \
            "### P9 — not a heading" in section


def test_a_target_the_driver_cannot_resolve_leaves_the_rows_own():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice", "the backend, I think"),
            work("red2", fixed(RED)), V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 0
        [rec] = t.load_state(slice_dir)["red_phases"].values()
        assert rec["target"] == PROJECT


def test_a_fix_and_a_phase_in_one_pass_take_one_further_run():
    """The fixer's commit does not have the suites run before the phase the
    lint owes has merged too."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("clean", "in_slice", effect=fixed(RED, head="fix1")),
            work("red2", fixed(lint)), V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED, lint})
        assert ran(r) == 0
        state = t.load_state(slice_dir)
        assert state["sweep_runs"] == 2
        assert [row["verb"] for row in state["red_phases"]["2"]["rows"]] == [
            "lint"]


def test_a_red_phase_that_changed_nothing_still_has_the_suites_run_again():
    """Its writer could not make the red come: no head moved, and only
    another run can say that the red is gone. The reviewer is told why the
    phase is empty."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            (*V["exec_done"], fixed(RED)), V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 0
        assert t.load_state(slice_dir)["sweep_runs"] == 2
        assert "- P2: changed nothing — the red of the full test run it was " \
            "appended for did not come" in prompts(r, "code-reviewer")[0]


def test_a_stop_before_the_section_is_written_appends_it_on_resume():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [V["exec_done"], fixer("issues", "in_slice")],
                    repo_root=repo, sweep_reds={RED})

        def killed(kind, why, records, section):
            if records:
                raise KeyboardInterrupt
            return False
        r._append_phases = killed
        assert ran(r) == 130
        state = t.load_state(slice_dir)
        assert state["red_phases"]["2"]["appended"] is False
        assert "### P2" not in (slice_dir / "plan.md").read_text()

        r2 = RedLoop(slice_dir, [
            work("red2", fixed(RED)), V["review_signoff"], *t.TAIL],
            resume=True, repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 0
        assert t.load_state(slice_dir)["red_phases"]["2"]["appended"] is True
        assert (slice_dir / "plan.md").read_text().count("### P2") == 1


# -- the operator's question --------------------------------------------------

def asked(tmp, **kw):
    """A run stopped on a suite red again after its red phase."""
    slice_dir, repo = t.make_slice(tmp)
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
        state = t.load_state(slice_dir)
        assert state["run_phase"] == "sweep"
        assert state["red_question"] == {
            "sweep": 2, "rows": [[str(repo), "app", "test"]]}


def test_fix_once_more_is_one_further_phase_and_red_after_it_asks_again():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = asked(tmp)
        r2 = RedLoop(slice_dir, [work("red3")], resume=True, repo_root=repo,
                     sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 4
        assert roles(r2) == ["code-writer"], "no sweep's fixer had again"
        state = t.load_state(slice_dir)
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
        r2 = RedLoop(slice_dir, [V["review_signoff"], *t.TAIL], resume=True,
                     repo_root=repo, sweep_reds={RED})
        r2.fake_git.head = r.fake_git.head
        assert ran(r2) == 0
        assert not r2.sweep_calls, "the run on record stands"
        assert "accepted by ruling (go on)" in prompts(r2, "code-reviewer")[0]
        state = t.load_state(slice_dir)
        assert "red_question" not in state
        assert "check" not in state["why_next"], \
            "no run takes the stop's line, so none is left for a later one"


def test_a_red_measured_older_after_its_phase_is_noted_not_asked():
    """The suite's other failing test is older than the slice: what the phase
    was for is fixed, and there is nothing to ask."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)

        def another(loop):
            loop.row_facts[RED] = {"rerun": rerun(placed="before_slice")}
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "in_slice"),
            work("red2", another), V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED})
        assert ran(r) == 0
        state = t.load_state(slice_dir)
        [note] = state["noted_reds"]
        assert (note["placed"], note["sweep"], note["head"]) == (
            "before_slice", 2, "red2")


# -- a noted red --------------------------------------------------------------

def test_an_older_red_is_noted_with_its_card_and_the_run_goes_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice",
                                  summary="red 4 of 5 on both"),
            V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 0
        state = t.load_state(slice_dir)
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


def test_a_noted_suite_red_on_another_head_keeps_its_entry_and_its_round():
    """Its red goes on after a red phase for the lint moved the head: noted
    again, with no second fixer and no second entry."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "unplaced"),
            work("red2", fixed(lint)), V["review_signoff"], *t.TAIL],
            repo_root=repo, sweep_reds={RED, lint},
            row_facts={RED: {"rerun": rerun()}})
        assert ran(r) == 0
        [note] = t.load_state(slice_dir)["noted_reds"]
        assert (note["sweep"], note["head"]) == (2, "red2")
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]] == [
            "repo/app's tests fail, and nobody could tell since when"]


def test_a_fixer_blocked_on_a_red_that_passed_again_stops_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("blocked", summary="no browser here"),
            V["review_signoff"], *t.TAIL], repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun("green")}})
        assert ran(r) == 0
        state = t.load_state(slice_dir)
        [rec] = [d for d in state["base_dispatches"]
                 if d["role"] == "test-fixer"]
        assert (rec["outcome"], rec["as"]) == ("blocked", "issues")
        assert len(state["noted_reds"]) == 1


def test_a_noted_red_with_nothing_green_beside_it_is_not_said_to_have_run_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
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
        slice_dir, repo = t.make_slice(tmp)
        kill = [{"name": "postgres", "kind": "service",
                 "memoryLimit": "512Mi"}]
        r = RedLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                    sweep_reds={RED}, row_facts={RED: {"killed": kill}})
        assert ran(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "service_oom_killed"
        assert "`kc project test --project app` in" in bail["details"]
        assert t.load_state(slice_dir)["gate_sweep"] is None

        r2 = RedLoop(slice_dir, [V["review_signoff"], *t.TAIL], resume=True,
                     repo_root=repo)
        assert ran(r2) == 0
        assert t.load_state(slice_dir)["sweep_runs"] == 2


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
        slice_dir, repo = t.make_slice(tmp)
        r = RedLoop(slice_dir, [*reviewed_twice(), *t.TAIL], repo_root=repo)
        assert ran(r) == 0
        state = t.load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert state["gate_sweep"]["commits"] == {str(repo): "abc123"}
        first, second = prompts(r, "code-reviewer")
        said = "repo moved since that run: each phase merged there since " \
            "passed its own\ngate, and the suites have not run whole"
        assert said not in first and said in second
        assert said in prompts(r, "test-agent")[0]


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
    the push does, in a project with no test phase too."""
    def origin_taken(loop):
        loop._note_origin(loop.repo_root)
    for config, test in ((None, ["test-agent"]), (t.rc(test=False), [])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = t.make_slice(tmp, config=config)
            r = RedLoop(slice_dir, [
                *reviewed_twice(origin_taken),
                *(t.TAIL if test else [V["doc_done"]])], repo_root=repo)
            assert order_of(r, _spawn=None, _run_gate_sweep="sweep") == [
                "code-writer", "sweep", "code-reviewer", "code-writer",
                "code-reviewer", "sweep", *test, "doc-writer"]
            assert "origin_since" not in t.load_state(slice_dir)["gate_sweep"]


def test_a_red_on_what_origin_brought_is_routed_and_never_the_test_agents():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)

        def origin_breaks(loop):
            loop._note_origin(repo)
            loop.sweep_reds.add(RED)
        r = RedLoop(slice_dir, [
            *reviewed_twice(origin_breaks),
            fixer("clean", "in_slice", effect=fixed(RED, head="fix3")),
            *t.TAIL], repo_root=repo)
        assert ran(r) == 0
        assert roles(r)[-3:] == ["test-fixer", "test-agent", "doc-writer"]
        assert t.load_state(slice_dir)["sweep_runs"] == 3


def test_a_moved_origin_is_taken_before_a_run_that_is_owed():
    """And not before the loop passes over a run that stands."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(
            tmp, config=t.rc(devlock=True, take_origin=True))
        (Path(tmp) / "specs" / "scripts").mkdir()   # the lease's folder
        r = RedLoop(slice_dir, [*reviewed_twice(), *t.TAIL], repo_root=repo)
        order = order_of(r, _take_test_origin="take",
                         _run_gate_sweep="sweep")
        assert order[:2] == ["take", "sweep"]
        assert order.count("sweep") == 1
        assert set(order[2:]) == {"take"}, "before the lease, and in its wait"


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
    assert imported == {"pathlib", "loop_errors", "run_prompts"}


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
