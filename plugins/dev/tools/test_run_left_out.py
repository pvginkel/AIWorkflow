"""Tests for run_left_out — an app that the full test run left out: what the gates after that run
make of it, that nothing takes it for green, and what the dispatches, a red phase, the operator's
question and the dashboard have of it. Which apps a run leaves out is test_run_sweep_apps.py's.

Git is real, kc's process scripted (testkit_apps.py). Stdlib only; runs standalone and under
pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_left_out.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery  # noqa: E402
import delivery_gate  # noqa: E402
import delivery_told  # noqa: E402
import labeller_index  # noqa: E402
import labeller_units  # noqa: E402
import red_run  # noqa: E402
from sweep_prompts import (  # noqa: E402
    SWEEP_LEFT_OUT_NOTE,
    SWEEP_STANCE_LEFT_OUT,
    SWEEP_STANCE_REVIEW_GREEN,
)
from testkit_apps import EVERY_APP, VERBS, apps  # noqa: E402
from testkit_git import sh  # noqa: E402
from testkit_loop import TAIL, V  # noqa: E402
from testkit_script import commit_file  # noqa: E402
from testkit_slice import component_argv, flat, phase_section, rc  # noqa: E402

CORE = ["core:backend", "core:frontend"]
OTHERS = ["root", "projects", "docs"]       # all but core


def swept(a, *paths):
    """A slice that changed `paths`, core's backend by default, and its full
    test run."""
    a.phase("1", *(paths or ["apps/core/backend/api.py"]))
    a.full_run()


def of(*parts):
    """Every command of the components `parts`, as a gate goes over them."""
    return [("repo", part, verb) for verb in VERBS for part in parts]


# -- the gates after the full test run -----------------------------------------

def test_a_gate_leaves_out_an_app_of_which_nothing_changed():
    """The log and the history row say so, and a component that ran keeps its
    green beside it."""
    with apps() as a:
        swept(a)
        a.commit("apps/core/frontend/App.tsx")
        ran, row = a.gate()
        assert ran == of("core:frontend")
        assert row["outcome"] == "green" and row["left_out"] == OTHERS
        assert set(row["reused"]) == {
            f"kc project {verb} --project core:backend" for verb in VERBS}
        log = (a.slice_dir / "doc_gate_r1.log").read_text()
        assert ("projects → left out, no green: full test run r1 did not run "
                "it, and nothing of it changed since (projects:backend)\n"
                ) in log
        assert "docs → left out" in log and "(docs:core, docs:root)" in log
        assert ("left out, nothing changed since the full test run: root, "
                "projects, docs") in a.log


def test_after_any_change_of_it_a_left_out_app_runs_whole():
    """One of text alone too: none of its components has a green."""
    for path, app, parts in (
            ("apps/projects/NOTES.md", "projects", ["projects:backend"]),
            ("docs/page.md", "docs", ["docs:core", "docs:root"]),
            ("README.md", "root", ["root", "pilot-ui"]),
            (".kubecoder/project.yaml", "root", ["root", "pilot-ui"])):
        with apps() as a:
            swept(a)
            a.commit(path)
            ran, row = a.gate()
            assert ran == of(*parts), path
            assert row["left_out"] == [o for o in OTHERS if o != app]


def test_what_a_gate_had_green_since_is_not_run_again():
    """A fix phase's gate ran one component, and the gate behind it the other.
    Once it changed back to what was left out, it is left out."""
    with apps() as a:
        swept(a, "docs/page.md")
        a.commit("apps/core/backend/api.py")
        tree = a.r._tree_now(a.repo)
        a.r._note_greens(a.repo, tree, [
            (["kc", "project", verb, "--project", "core:backend"], "green",
             "p2.log") for verb in ("lint", "test")], "P2 gate r1")
        ran, row = a.gate()
        assert ran == [("repo", "core:frontend", "lint"),
                       ("repo", "core:backend", "build"),
                       ("repo", "core:frontend", "build"),
                       ("repo", "core:frontend", "test")]
        assert set(row["reused"].values()) == {"P2 gate r1", "sweep r1"}
        a.commit("apps/core/frontend/App.tsx")
        assert a.gate()[0] == of("core:frontend"), "as any component by then"
        sh(a.repo, "revert", "--no-edit", "HEAD", "HEAD~1")
        ran, row = a.gate()
        assert ran == [] and "core" in row["left_out"]


def test_a_gate_with_nothing_but_left_out_apps_is_no_green_and_no_red():
    """Nor the "nothing ran" that says a tree is unverified."""
    with apps() as a:
        a.full_run()
        assert a.left_out() == {"repo": EVERY_APP}
        ran, row = a.gate()
        assert ran == [] and row["outcome"] == "left_out"
        assert "gate #1 → left out (0s)" in a.log
        a.commit("apps/projects/backend/api.py")
        ran, row = a.gate()
        assert ran == of("projects:backend") and row["outcome"] == "green"


def test_a_component_that_runs_from_the_repos_root_is_a_gates_by_itself():
    """For a file that no app's folder holds: that changes the root app, and
    the rest of the component's own stays out."""
    with apps() as a:
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {
            **real(cwd), "shell:app": Path(cwd),
            "shell:kit": Path(cwd) / "libs" / "kit"}
        swept(a)
        a.commit("README.md")
        ran, row = a.gate()
        assert ran == of("root", "pilot-ui", "shell:app")
        assert row["left_out"] == ["projects", "docs", "shell"]
        assert "(shell:kit)" in (a.slice_dir / "doc_gate_r1.log").read_text()


def test_the_wrap_ups_gate_in_a_sibling_leaves_out_the_same():
    def books(cwd):
        return {"books:app": Path(cwd) / "books",
                "films:app": Path(cwd) / "films"}

    with apps() as a:
        sib = a.sibling("Library", lists=books)
        a.phase("1", "books/a.py", root=sib, target="../Library")
        a.full_run()
        sh(sib, "checkout", "-qb", "wrap")
        a.r.ran.clear()
        gate = lambda: a.quietly(lambda: a.r._wrap_up_sibling_gate(  # noqa: E731
            sib, "wrap", "main"))
        assert gate()[0] is True and a.r.ran == []
        assert a.r.state["history"][-1]["left_out"] == ["films"]
        sh(sib, "checkout", "-q", "wrap")
        a.commit("films/a.py", root=sib)
        assert gate()[0] is True
        assert a.r.ran == [("Library", "films:app", verb) for verb in VERBS]
        assert "left_out" not in a.r.state["history"][-1]
        # nothing but left out
        a.sweep["left_out"].append({"repo": str(sib), "app": "books",
                                    "components": ["books:app"]})
        sh(sib, "branch", "-f", "wrap", "main")
        assert gate()[0] is True
        assert a.r.state["history"][-1]["outcome"] == "left_out"


def test_a_tree_that_git_cannot_compare_has_no_app_left_out_of_a_gate():
    with apps() as a:
        swept(a)
        a.commit("docs/page.md")
        a.sweep["trees"] = {str(a.repo): "0" * 40}
        ran, row = a.gate()
        assert {part for _, part, _ in ran} == {
            *a.components(a.repo)} - {*CORE}, "which it ran"
        assert "left_out" not in row
        assert ("[gate] repo: no app is left out, since the driver cannot "
                "tell what changed since the full test run: ") in a.log


# -- a component whose files another repo holds --------------------------------

def test_a_gate_of_some_repos_takes_such_an_app_whole():
    """One of the repos in the round, or one of the fixes pass's, holds a
    component's files, and the repo that lists it has no turn of its own."""
    with apps() as a:
        root = a.sibling("Client", manifest=False)
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {**real(cwd), "core:client": root}
        swept(a, "docs/page.md")
        assert a.left_out() == {"repo": ["root", "core", "projects"]}
        rnd = {"only": [str(root)], "accepted": [], "round": 1}
        parts = [*CORE, "core:client"]
        assert delivery_gate._gated(a.r, rnd) == [(a.repo, set(parts))]
        a.r._pass_repos = {str(root): {"base": "main"}}
        assert delivery_gate._gated(a.r, {}) == [(a.repo, set(parts))]
        a.r._pass_repos = None
        ran, row = a.gate(within=set(parts))
        assert ran == [] and row["left_out"] == ["core"], "it did not move"
        a.commit("a.txt", root=root)
        ran, row = a.gate(within=set(parts))
        assert sorted(ran) == sorted(of(*parts)) and "left_out" not in row
        # nor is it taken for green once the other repo is read again
        a.commit("b.txt", root=root)
        ran, _ = a.gate()
        assert ran == of("core:client")


# -- never a green -------------------------------------------------------------

def test_a_left_out_app_gives_no_green():
    with apps() as a:
        swept(a)
        tree = a.r._tree_now(a.repo)
        for tail in (False, True):
            assert a.r._earlier_green(
                a.repo, component_argv("projects:backend"), tree,
                tail=tail) is None
            assert a.r._earlier_green(a.repo, ["kc", "project", "test"], tree,
                                      tail=tail) is None
            assert a.r._earlier_green(a.repo, component_argv("core:backend"),
                                      tree, tail=tail)["outcome"] == "green"
        assert not any(g["component"].startswith("projects")
                       for g in a.r.state["gate_greens"])


def test_a_green_from_before_it_was_left_out_does_not_stand_for_it():
    """The last phase put back what an earlier one had changed, and its gate
    ran on the very tree. Nobody took that green, and a change of text alone
    has the app run."""
    with apps() as a:
        a.phase("1", "docs/page.md")
        a.r._note_greens(a.repo, a.r._tree_now(a.repo), [
            (component_argv(part), "green", "p3.log") for part in CORE],
            "P3 gate r1")
        a.full_run()
        assert a.left_out() == {"repo": ["root", "core", "projects"]}
        a.commit("apps/core/libs/chat/NOTES.md")
        ran, row = a.gate()
        assert ran == of(*CORE) and "reused" in row
        assert not any("--project core:" in cmd for cmd in row["reused"])


def test_a_selection_has_no_such_green_to_count_from():
    with apps(config=rc() + "[doc_gate]\nselection = true\n") as a:
        swept(a)
        a.commit("apps/projects/backend/api.py", "apps/core/backend/api.py")
        a.gate()
        assert ("projects:backend test (whole: no full green of it since the "
                "full test run) → GREEN") in a.log
        assert "core:backend test (a selection, by 2 path(s)" in a.log


# -- a red in it ---------------------------------------------------------------

def test_a_red_that_the_wrap_ups_gate_meets_there_owes_a_full_test_run():
    """No base moved, so in an app that ran it would have been a flake."""
    for path, owed in (("apps/projects/backend/api.py", True),
                       ("apps/core/backend/api.py", False)):
        with apps() as a:
            swept(a)
            part = path.split("/")[1] + ":backend"
            a.r.reds = {("repo", part, "build")}
            sh(a.repo, "checkout", "-qb", "phase/074-wrap-up")
            a.commit(path)
            sh(a.repo, "checkout", "-q", "main")
            wu = a.r.state["wrap_up"] = {"gate_runs": 0}
            a.quietly(lambda wu=wu: a.r._wrap_up_gate(
                wu, a.repo, "phase/074-wrap-up", "main"))
            assert len(wu["base_reds"]) == 1
            a.r._wrap_up_decide(wu, "landed")
            assert bool(a.sweep.get("red_since")) is owed, path
            assert a.r._full_run_owed() is owed


def test_what_a_red_leads_to_says_no_suite_ran_that_was_left_out():
    """The fixer's dispatch, the red phase and its writer's dispatch, and the
    operator's question."""
    for named, whole in ((["root — a", "projects — b", "docs — c"], True),
                         ([], False)):
        with apps() as a:
            a.plan(*named)
            a.phase("1", "apps/core/backend/api.py")
            a.r.reds = {("repo", "core:backend", "test")}
            a.full_run()
            [row] = [row for row in a.sweep["results"]
                     if row["outcome"] == "red"]
            a.r._review_secrets = lambda *args, **kw: ""
            fixer = flat(a.r._sweep_fixer_prompt(row, "main", None, None, 1,
                                                 a.slice_dir / "v.json"))
            rec = {"target": "core:backend", "sweep": 1, "rows": [
                {"repo": row["repo"], "component": row["component"],
                 "verb": "test", "evidence": [], "measured": "",
                 "fixer": None, "after": []}]}
            section = flat(red_run.section(a.r, "2", rec, "", []))
            writer = flat(red_run.writer_prompt(
                a.r, "2", rec, a.r._resolve_target("core:backend"), "b", "",
                "", a.slice_dir / "v.json"))
            asked = red_run.Asked(a.r, 1, row).ask()["options"][0]["line"]
            for text, every, some in (
                    (fixer, "the driver's run of every suite once the plan's",
                     "the driver's run of every suite of each app that it "
                     "owes once the plan's"),
                    (fixer, "The driver runs everything again on your commit",
                     "The driver runs those suites again on your commit"),
                    (section, "Every suite runs again once it has merged.",
                     "The full test run is made again once it has merged."),
                    (writer, "the driver runs every suite again, and",
                     "the driver runs the full test run again, and"),
                    (asked, "then every suite again.",
                     "then the full test run again.")):
                assert (every in text, some in text) == (whole, not whole), (
                    whole, text)


# -- what it is told as --------------------------------------------------------

def test_the_report_of_the_run_names_each_app_that_was_left_out():
    with apps() as a:
        swept(a)
        block = a.r._sweep_block(a.sweep, SWEEP_STANCE_REVIEW_GREEN)
        assert ("  - projects → left out, not run (projects:backend)\n"
                ) in block
        assert "core:backend test → GREEN" in block
        assert "Every row that ran is GREEN" in block
        assert block.endswith(SWEEP_LEFT_OUT_NOTE)
    with apps() as a:
        a.full_run()
        block = a.r._sweep_block(a.sweep, SWEEP_STANCE_REVIEW_GREEN)
        assert block.count("→ left out, not run") == len(EVERY_APP)
        assert SWEEP_STANCE_LEFT_OUT in block and "unverified" not in block
        assert "GREEN" not in block


def test_the_gate_before_the_push_is_told_with_what_it_left_out():
    with apps() as a:
        swept(a)
        a.gate(role="delivery-gate", stem="delivery_gate")
        [row] = delivery_told._told_gates(a.r)
        assert row.endswith("delivery_gate_r1.log; not run, and no green: "
                            "root, projects, docs, of which nothing changed")


def test_the_dashboard_has_no_test_run_of_a_left_out_app():
    with apps() as a:
        swept(a)
        for row in a.sweep["results"]:
            if row["verb"] == "test":
                row["test_counts"] = [{
                    "repo": "repo", "component": row["component"],
                    "tests": 3, "passed": True}]
        record = labeller_index._reduce_sweep(json.loads(json.dumps(a.sweep)))
        assert {run["suite"] for run in labeller_units._sweep_runs(
            record, "run|sweep|1", 0, 1)} == {
            f"repo/{part}/test" for part in CORE}
        assert labeller_units._Units._outcome(
            {"role": "sweep", "outcome": "left_out"}) == "left_out"


# -- a run over it -------------------------------------------------------------

def writes(a, path):
    def effect(loop):
        commit_file(a.repo, path, "changed\n", "work")
    return effect


def whole_run(a, docs):
    """The whole of the real `run()` over one phase on core's backend, `docs`
    what the doc phase's session does."""
    a.plan(phases=[phase_section("1", "The API", "core:backend")])
    (a.slice_dir / "state.json").unlink(missing_ok=True)
    r = a.r = type(a.r)(a.slice_dir, [
        (*V["exec_done"], writes(a, "apps/core/backend/api.py")),
        V["review_signoff"], (*V["doc_done"], docs), TAIL[1]],
        repo_root=a.repo)
    assert a.quietly(lambda: a.exits(r)) == 0 and not r.script, a.log[-3000:]
    return r


def test_an_app_that_the_plan_names_behind_the_docs_runs_where_nothing_is_pushed():
    """Delivery's round makes the full test run again for it, the last there
    is, and what it ran by then is what Acceptance is told."""
    def names(loop):
        text = loop.plan_path.read_text()
        loop.plan_path.write_text(text.replace(
            "## Phases\n", "## Apps that run too\n\n- projects — it reads the "
            "API\n\n## Phases\n"))

    with apps(config=rc(push=False)) as a:
        r = whole_run(a, names)
        assert r.state["sweep_runs"] == 2
        assert a.apps_of() == ["core", "projects"]
        assert a.left_out() == {"repo": ["root", "docs"]}
        [prompt] = [p for who, p in r.prompts if who == "test-agent"]
        assert "projects:backend test → GREEN" in prompt


def test_a_run_leaves_the_other_apps_out_and_tells_its_review_so():
    """The docs change the root app after the full test run, which the gate
    before the push then runs, and no other."""
    with apps(config=rc(push=False)) as a:
        r = whole_run(a, writes(a, "README.md"))
        assert a.apps_of() == ["core"]
        assert a.left_out() == {"repo": OTHERS}
        for role in ("code-reviewer", "test-agent"):
            [prompt] = [p for who, p in r.prompts if who == role]
            assert "  - projects → left out, not run (projects:backend)" \
                in prompt, role
        gate = [h for h in r.state["history"]
                if h["role"] == "delivery-gate"][-1]
        assert gate["left_out"] == ["projects", "docs"]
        assert gate["outcome"] == "green"
        assert not [key for key in r.ran if key[1].startswith("projects")]


def test_delivery_goes_back_on_a_named_app_that_is_red():
    """It says so in its own words, and origin's red keeps its."""
    for origin in (False, True):
        with apps() as a:
            swept(a)
            a.plan("projects — it reads the API")
            a.r.reds = {("repo", "projects:backend", "lint")}
            if origin:
                a.take_origin("apps/projects/backend/api.py")
            assert a.quietly(lambda a=a: delivery._tested(a.r)) == (
                delivery.ORIGIN_RED if origin else delivery.NAMED_RED)
        with apps() as a:
            swept(a)
            a.plan("projects — it reads the API")
            assert a.quietly(lambda a=a: delivery._tested(a.r)) is None
            assert a.apps_of() == ["core", "projects"]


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
