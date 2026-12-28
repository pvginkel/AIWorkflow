"""Tests for red_run.py: a suite red again after its red phase, which is the operator's question,
and what the driver makes of the answer.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run_question.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import red_run  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import prompts  # noqa: E402
from testkit_driver import patched, run_loop  # noqa: E402
from testkit_loop import TAIL, V, roles  # noqa: E402
from testkit_red_run import RED, RedLoop, asked, fixed, fixer, ran, rerun, work  # noqa: E402
from testkit_slice import (  # noqa: E402
    kc_lists,
    load_state,
    make_sibling,
    make_slice,
    sibling_phase_slice,
)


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


def test_a_component_of_an_app_reads_back_as_the_question_names_it():
    """In every repo a red can be in, the clone of a `github:` Target's among
    them, whatever other repo has a component of its name."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        clone = make_sibling(Path(tmp) / "scratch", "Widget")
        r = RedLoop(slice_dir, [], repo_root=repo)
        names = ["root", "core:backend"]
        with patched(kc_environment, load_project_dirs=kc_lists(
                repo=names, Sibling=[*names, "core:web"], Widget=names)):
            r.project_dirs = kc_environment.load_project_dirs(repo)
            for root, name, said in (
                    (repo, "core:backend", "core:backend"),
                    (sib, "core:web", "core:web"),
                    (sib, "core:backend", "../Sibling:core:backend"),
                    (clone, "core:backend", "../scratch/Widget:core:backend")):
                named = r._row_ruled({"repo": str(root), "component": name,
                                      "verb": "test"})
                assert named == said
                [(ruling, target)], errors = r._rulings(
                    f"## Driver rulings\n\n- accept {named} test — go on\n")
                assert errors == [] and ruling.verb == "test"
                assert (Path(target.git_root), target.name) == (root, name)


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
