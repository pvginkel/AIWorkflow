"""Tests for run_sweep_apps — which apps of a repo with several the full test run is of: by what
the slice changed, by its plan, and by the run before it. What becomes of one that was left out is
test_run_left_out.py's.

Git is real, kc's process scripted (testkit_apps.py). Stdlib only; runs standalone and under
pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_sweep_apps.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_apps import EVERY_APP, apps  # noqa: E402
from testkit_driver import Bailout  # noqa: E402
from testkit_git import pushed, sh, with_origin  # noqa: E402
from testkit_slice import phase_section, rc  # noqa: E402

OTHERS = ["root", "projects", "docs"]       # all but core
CANNOT_TELL = "every app runs, since the driver cannot tell what the slice changed"


# -- what the slice changed ----------------------------------------------------

def test_an_app_that_the_slice_changed_runs_whole_and_no_other_does():
    """The backend's change runs the frontend too, and the record says which
    apps did not run, with no row of theirs."""
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        assert a.full_run() == ["core"]
        assert a.sweep["outcome"] == "green"
        assert {row["component"] for row in a.sweep["results"]} == {
            "core:backend", "core:frontend"}
        assert a.sweep["left_out"] == [
            {"repo": str(a.repo), "app": "root",
             "components": ["root", "pilot-ui"]},
            {"repo": str(a.repo), "app": "projects",
             "components": ["projects:backend"]},
            {"repo": str(a.repo), "app": "docs",
             "components": ["docs:core", "docs:root"]}]
        row = a.r.state["history"][-1]
        assert row["left_out"] == {str(a.repo): OTHERS}
        assert row["summary"] == ("6 command(s) (left out: repo's root, "
                                  "projects, docs)")
        assert ("[full test run] repo: core runs (changed by the slice); left "
                "out: root, projects, docs, nothing of which the slice "
                "changed") in a.log


def test_whose_a_changed_file_is_says_which_app_runs():
    for path, app in (
            ("apps/core/libs/chat/chat.ts", "core"),    # its own library
            ("apps/core/docs/page.md", "docs"),         # a group's in its folder
            ("libs/pilot-ui/button.ts", "root"),
            ("README.md", "root"),
            (".kubecoder/project.yaml", "root"),
            ("apps/dependencies.toml", "root"),
            ("apps/projects/new.py", "projects")):
        with apps() as a:
            a.phase("1", path)
            assert a.full_run() == [app], path


def test_it_goes_by_the_net_diff_of_every_phase():
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py", "apps/projects/backend/api.py")
        a.phase("2", "docs/page.md")
        sh(a.repo, "revert", "--no-edit", "HEAD~1")
        a.phase("3", "docs/page.md")
        assert a.full_run() == ["docs"]


def test_what_a_phases_branch_merged_of_origins_is_not_the_slices():
    """But where origin has a commit of the slice's by then, nothing tells
    the two apart any more, and the more runs."""
    for out, runs in ((False, ["core", "docs"]),
                      (True, ["core", "projects", "docs"])):
        with apps() as a:
            far = with_origin(a.tmp, a.repo)
            a.phase("1", "apps/core/backend/api.py")
            if out:
                sh(a.repo, "push", "-q", "origin", "main")
                sh(far, "pull", "-q")
            theirs = pushed(far, "apps/projects/theirs.py", "x = 1\n")
            sh(a.repo, "fetch", "-q")
            base = sh(a.repo, "rev-parse", "HEAD")
            sh(a.repo, "merge", "-q", "--no-ff", "--no-edit", "origin/main")
            a.phase("2", "docs/page.md")
            a.r.state["phases"]["2"]["landed"].update(base=base, origin=theirs)
            assert a.full_run() == runs, out


def test_a_component_that_names_a_file_has_its_app_run_beside_the_files_own():
    config = rc() + ('[[component_paths]]\ncomponent = "shell:app"\n'
                     'paths = ["apps/core/frontend/**"]\n')
    with apps(config=config) as a:
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {**real(cwd), "shell:app": Path(cwd)}
        a.phase("1", "apps/core/frontend/App.tsx")
        assert a.full_run() == ["core", "shell"]
        # what runs from the repo's root is no app of the files there
        a.phase("2", "README.md")
        a.r.state["gate_sweep"] = None
        assert a.full_run() == ["root", "core", "shell"]


def test_where_the_slice_made_nothing_no_app_runs():
    """The repo a run starts from is one of the run's, whether or not a phase
    works there. No command ran and none was owed: the run stands, and no
    commit since has it made again."""
    with apps() as a:
        other = a.sibling("Chart")
        a.phase("1", "chart.yaml", root=other, target="../Chart")
        assert a.full_run() == []
        assert a.left_out() == {"repo": EVERY_APP}
        assert a.apps_of("Chart") == ["root"], "a repo of one app runs"
        assert a.sweep["outcome"] == "green"
    with apps() as a:
        assert a.full_run() == [] and a.sweep["results"] == []
        assert (a.sweep["outcome"], a.sweep["green"]) == ("left_out", False)
        assert a.r.state["history"][-1]["outcome"] == "left_out"
        a.commit("apps/core/backend/api.py")
        assert not a.r._full_run_owed()


def test_a_repo_of_one_app_runs_whole_where_the_slice_made_nothing():
    """And nothing in its record, its history row or the log is about apps."""
    with apps() as a:
        a.lists["repo"] = lambda cwd: {
            "root": Path(cwd), "core": Path(cwd) / "apps" / "core"}
        assert a.full_run() == ["root"]
        assert len(a.r.ran) == 6
        assert set(a.sweep) == {"run", "commits", "outcome", "green", "ran_at",
                                "trees", "results"}
        assert "left_out" not in a.r.state["history"][-1]
        assert " app" not in a.log and "left out" not in a.log


def test_a_run_begun_before_an_app_could_be_left_out_is_of_every_one():
    """Whenever it is made, and one on record stands with its greens."""
    with apps() as a:
        del a.r.state["by_app"]
        a.phase("1", "apps/core/backend/api.py")
        assert a.full_run() == EVERY_APP
        assert "left_out" not in a.sweep and "every app runs" not in a.log
        assert a.full_run() == [], "it stands"
        ran, row = a.gate()
        assert ran == [] and row["outcome"] == "green"
        a.commit("apps/projects/backend/api.py")
        ran, _ = a.gate()
        assert {part for _, part, _ in ran} == {"projects:backend"}


def test_a_run_says_from_its_start_that_it_goes_by_the_apps():
    with apps() as a:
        a.r._slice_lock.driver = {}
        assert a.r._new_state()["by_app"] is True


# -- where the driver cannot tell -----------------------------------------------

def every_app(a, why):
    assert a.full_run() == EVERY_APP, why
    assert "left_out" not in a.sweep
    assert f"[full test run] repo: {CANNOT_TELL} there: {why}" in a.log, a.log


NO_RECORD = "a phase whose commits are not on record worked there, or may have"


def test_a_phase_there_with_no_range_on_record_has_every_app_run():
    """One phase of two is enough, also where the other's is known: the commit
    before the slice's work may then be a later one. In another repo it hides
    nothing here."""
    for target, known in (("root", ()), ("root", ("docs/page.md",)),
                          ("../Gone", ("docs/page.md",)),
                          (None, ("docs/page.md",))):
        with apps() as a:
            a.commit("apps/core/backend/api.py", subject="P1: work")
            a.r.state["phases"]["1"] = {"status": "merged", "target": target}
            if known:
                a.phase("2", *known)
            every_app(a, NO_RECORD)
    with apps() as a:
        a.sibling("Chart")
        a.r.state["phases"]["1"] = {"status": "merged", "target": "../Chart"}
        a.phase("2", "docs/page.md")
        assert a.full_run() == ["docs"]


def test_a_phase_that_the_plan_has_done_and_the_run_never_merged_is_one():
    """Somebody made it by hand, and stamped it."""
    with apps() as a:
        a.plan(phases=[phase_section("1", "By hand", "core:backend", True),
                       phase_section("2", "The docs", "docs:root", True)])
        a.phase("2", "docs/page.md")
        every_app(a, NO_RECORD)
        a.r.state["phases"]["1"] = {"status": "merged", "target": "core:backend",
                                    "landed": {"root": str(a.repo),
                                               "base": sh(a.repo, "rev-parse",
                                                          "HEAD~1"),
                                               "head": sh(a.repo, "rev-parse",
                                                          "HEAD~1")}}
        a.r.state["gate_sweep"] = None
        assert a.full_run() == ["docs"]


def test_a_commit_outside_a_target_counts_and_one_nobody_can_read_hides():
    for sha, runs in ((None, ["root", "core"]), ("ab" * 20, EVERY_APP)):
        with apps() as a:
            other = a.sibling("Chart")
            made = a.commit("apps/core/backend/api.py")
            a.commit("README.md", subject="P1, there too")
            a.phase("1", "chart.yaml", root=other, target="../Chart",
                    outside_commits=[
                        {"repo": str(a.repo), "sha": sha or made},
                        {"repo": str(a.repo),
                         "sha": sh(a.repo, "rev-parse", "HEAD")}])
            assert a.full_run() == runs, sha


def test_a_commit_of_its_own_behind_the_start_has_every_app_run():
    """A verdict can name the later of two commits first. The record then has
    the earlier one as the commit before the slice's work."""
    with apps() as a:
        other = a.sibling("Chart")
        first = a.commit("apps/core/backend/api.py", subject="the first")
        second = a.commit("README.md", subject="the second")
        a.phase("1", "chart.yaml", root=other, target="../Chart",
                outside_commits=[{"repo": str(a.repo), "sha": sha}
                                 for sha in (second, first)])
        every_app(a, f"a commit of its own is behind {first[:12]}")


def test_trees_that_git_cannot_compare_have_every_app_run():
    with apps() as a:
        a.phase("1", "docs/page.md")
        a.r.state["phases"]["1"]["landed"]["base"] = "0" * 40
        assert a.full_run() == EVERY_APP
        assert CANNOT_TELL in a.log


# -- the plan ------------------------------------------------------------------

def test_an_app_that_the_plan_names_runs_too():
    for named, runs in ((["projects — it reads the API"], ["core", "projects"]),
                        (["root — its page uses it", "projects — the API"],
                         ["root", "core", "projects"]),
                        # changed as well: once
                        (["core — by name"], ["core"])):
        with apps() as a:
            a.plan(*named)
            a.phase("1", "apps/core/backend/api.py")
            assert a.full_run() == runs, named
            assert ("projects runs (named by the plan)" in a.log) == (
                "projects" in runs)


def test_an_app_of_another_repo_is_named_with_it():
    def books(cwd):
        return {"root": Path(cwd), "books:app": Path(cwd) / "books",
                "core:app": Path(cwd) / "core"}

    with apps() as a:
        sib = a.sibling("Library", lists=books)
        a.plan("../Library:core — it reads the API")
        a.phase("1", "books/a.py", root=sib, target="../Library")
        assert a.full_run() == [], "core of the repo it starts from is another"
        assert a.apps_of("Library") == ["books", "core"]
        assert a.left_out() == {"repo": EVERY_APP, "Library": ["root"]}


# -- a component whose files another repo holds --------------------------------

def client(a, **kw):
    """A repo `Client`, whose files the component `core:client` runs over."""
    root = a.sibling("Client", **kw)
    real = a.lists["repo"]
    a.lists["repo"] = lambda cwd: {**real(cwd), "core:client": root}
    return root


def test_the_slices_work_in_the_repo_that_holds_a_components_files_changes_its_app():
    for manifest in (False, True):
        with apps() as a:
            root = client(a, manifest=manifest)
            a.phase("1", "a.txt", root=root, target="../Client")
            assert a.full_run() == ["core"]
            assert a.left_out() == {"repo": OTHERS}
            assert a.sweep["commits"][str(root)] == sh(root, "rev-parse",
                                                       "HEAD")


def test_where_nobody_can_tell_what_the_slice_did_there_its_app_runs():
    """A phase landed in that repo with no range on record."""
    with apps() as a:
        client(a)
        a.r.state["phases"]["1"] = {"status": "merged", "target": "../Client"}
        a.phase("2", "docs/page.md")
        assert a.full_run() == ["core", "docs"]
        assert a.left_out() == {"repo": ["root", "projects"]}
        assert "core runs (changed by the slice)" in a.log


def test_an_app_with_such_a_component_is_left_out_on_both_trees():
    """The commit of the repo that holds it is on record as well: without it
    that repo would have moved for ever, and a run with a red in it be made
    again on every look."""
    with apps() as a:
        root = client(a, manifest=False, touched=False)
        a.phase("1", "docs/page.md")
        assert a.full_run() == ["docs"]
        [core] = [row for row in a.sweep["left_out"] if row["app"] == "core"]
        assert core["held"] == {str(root): sh(root, "rev-parse",
                                              "HEAD^{tree}")}
        assert a.r._moved_since_sweep(
            a.r._sweep_heads(a.r._sweep_targets())) == []
        said = a.r._sweep_block(a.sweep, "{every_row}")
        assert "- Client @" not in said
        assert ("  - core → left out, not run (core:backend, core:frontend, "
                "core:client)") in said
        a.commit("a.txt", root=root)
        assert a.r._moved_since_sweep(
            a.r._sweep_heads(a.r._sweep_targets())) == [str(root)]


# -- a run made again ----------------------------------------------------------

def again(a, *paths, root=None):
    """The run made again for a commit of origin's that changes `paths`."""
    a.take_origin(*paths, root=root)
    return a.full_run(a.r._full_run_for_push)


def test_a_run_made_again_is_of_the_same_apps_and_those_that_came_in_changed():
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        a.phase("2", "docs/page.md")
        assert a.full_run() == ["core", "docs"]
        # the slice's change to core is gone by then, and origin's came in
        sh(a.repo, "revert", "--no-edit", "HEAD~1")
        assert again(a, "apps/projects/backend/api.py") == [
            "core", "projects", "docs"]
        assert a.left_out() == {"repo": ["root"]}
        # nor does the next one leave out what this one ran
        assert again(a, "docs/page.md") == ["core", "projects", "docs"]
        assert ("core runs (in full test run r1 too), projects runs (changed "
                "since full test run r1)") in a.log


def test_a_text_alone_is_a_change_since():
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        a.full_run()
        assert again(a, "apps/projects/NOTES.md") == ["core", "projects"]


def test_the_first_run_in_a_repo_origin_came_into_takes_in_what_that_changed():
    """A later phase was the first to touch it, so no run had it."""
    def books(cwd):
        return {name: Path(cwd) / name.partition(":")[0]
                for name in ("books:app", "films:app", "music:app")}

    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        a.full_run()
        sib = a.sibling("Library", lists=books)
        a.phase("2", "books/a.py", root=sib, target="../Library")
        again(a, "films/a.py", root=sib)
        assert not a.r.ran or {repo for repo, *_ in a.r.ran} == {"Library"}
        assert a.apps_of("Library") == ["books", "films"]
        assert a.left_out() == {"repo": OTHERS, "Library": ["music"]}


def test_a_repo_the_run_is_not_made_again_in_keeps_its_left_out_apps():
    """As it keeps its rows, on the tree they were left out on."""
    with apps() as a:
        sib = a.sibling("Chart")
        a.phase("1", "apps/core/backend/api.py")
        a.phase("2", "a.txt", root=sib, target="../Chart")
        a.full_run()
        tree = a.sweep["trees"][str(a.repo)]
        a.commit("apps/projects/backend/api.py")
        assert again(a, "b.txt", root=sib) == ["core"], "as they were"
        assert {repo for repo, *_ in a.r.ran} == {"Chart"}
        assert a.sweep["run"] == 2
        assert a.left_out() == {"repo": OTHERS}
        assert a.sweep["trees"][str(a.repo)] == tree
        # so that its next gate still finds what changed since
        ran, row = a.gate()
        assert {part for _, part, _ in ran} == {"projects:backend"}
        assert row["left_out"] == ["root", "docs"]


def test_origin_in_the_repo_that_holds_its_files_has_a_left_out_app_run():
    """Whole, with the repo that lists it as it stands: its other apps' greens
    are taken, and one still left out stays out."""
    with apps() as a:
        root = client(a)
        a.phase("1", "docs/page.md")
        assert a.full_run() == ["docs"]
        assert again(a, "a.txt", root=root) == ["core", "docs"]
        assert a.left_out() == {"repo": ["root", "projects"]}
        assert {row["component"] for row in a.sweep["results"]
                if row.get("reused")} == {"docs:core", "docs:root"}


def test_origins_commits_there_that_come_to_nothing_leave_it_out():
    """The run is made again for that repo, whose tree is as it was, and the
    record has no row of an app that it has as left out."""
    with apps() as a:
        root = client(a)
        a.phase("1", "docs/page.md")
        assert a.full_run() == ["docs"]
        a.commit("a.txt", root=root)
        a.commit("a.txt", root=root, text="one\n")
        assert again(a, root=root) == ["docs"]
        assert a.sweep["run"] == 2 and a.r.ran == []
        assert a.left_out() == {"repo": ["root", "core", "projects"]}


def test_the_app_of_the_red_it_is_made_again_for_runs():
    """The wrap-up's gate met it, on the base too, in an app that the run left
    out, and its own commit there was left out of the slice."""
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        a.full_run()
        a.r.reds = {("repo", "projects:backend", "test")}
        wu = a.r.state["wrap_up"] = {"gate_runs": 0}
        sh(a.repo, "checkout", "-qb", "phase/074-wrap-up")
        a.commit("apps/projects/backend/api.py")
        sh(a.repo, "checkout", "-q", "main")
        a.r._is_primary = lambda root: False
        a.quietly(lambda: a.r._wrap_up_gate(wu, a.repo, "phase/074-wrap-up",
                                            "main"))
        [red] = wu["base_reds"]
        assert red["left_out"] is True and "moved" not in red
        a.r._wrap_up_decide(wu, "left_out")
        assert ("repo/projects:backend's test is red on "
                f"{red['head'][:12]}, in an app that the full test run left "
                "out — the run is made again before the docs") in a.log
        assert a.r._resweep_why({}) == (
            "The wrap-up's gate met repo/projects:backend test red without "
            "the wrap-up's commits, in an app that full test run 1 never ran "
            "on")
        a.r.reds.clear()
        assert a.full_run() == ["core", "projects"]
        assert a.left_out() == {"repo": ["root", "docs"]}


def test_a_waiver_withdrawn_has_its_suite_run_though_nothing_changed():
    """The app ran for the plan's word alone, which is gone by then too."""
    with apps() as a:
        a.plan("projects — the API",
               rulings=["gate projects:backend — none — no database here"])
        a.phase("1", "apps/core/backend/api.py")
        assert a.full_run() == ["core", "projects"]
        a.plan()
        assert a.r._full_run_owed()
        assert a.full_run() == ["core", "projects"]
        assert a.r.ran == [("repo", "projects:backend", "test")]


def test_a_red_that_its_phase_changed_nothing_for_is_run_again():
    with apps() as a:
        a.plan("projects — the API")
        a.phase("1", "apps/core/backend/api.py")
        a.r.reds = {("repo", "projects:backend", "lint")}
        a.full_run()
        assert a.sweep["outcome"] == "red"
        a.plan()        # named no more
        a.r.state["red_phases"] = {"2": {"target": "projects:backend",
                                         "sweep": 1, "rows": []}}
        assert a.r._full_run_owed()
        a.full_run()
        assert ("repo", "projects:backend", "lint") in a.r.ran
        assert a.sweep["run"] == 2 and a.sweep["outcome"] == "red"


def killed(a, row):
    row["killed"] = [{"name": "postgres", "kind": "service",
                      "service": "postgres", "memoryLimit": "512Mi"}]
    a.r._sweep_killed_bail(row)


def blocked(a, row):
    a.r.script = [("test-fixer", {"outcome": "blocked", "summary": "no net"})]
    a.r._fix_sweep_red(a.sweep["run"], row, None)


def test_a_run_that_was_dropped_is_followed_as_any():
    """A container's death, or a blocked test-fixer, takes it off the record,
    and the tree did not move: the app that origin's commits had it run is in
    the next one too."""
    for drops in (killed, blocked):
        with apps() as a:
            a.phase("1", "apps/core/backend/api.py")
            a.full_run()
            again(a, "apps/projects/backend/api.py")
            row = next(row for row in a.sweep["results"]
                       if row["component"] == "projects:backend"
                       and row["verb"] == "test")
            row.update(outcome="red", green=False)
            try:
                a.quietly(lambda a=a, row=row, drops=drops: drops(a, row))
            except Bailout as bail:
                assert bail.reason in ("service_oom_killed", "blocked")
            assert a.sweep is None
            assert a.full_run() == ["core", "projects"], drops
            assert "sweep_dropped" not in a.r.state
            # of a repo of one app nothing is kept
            a.sweep.pop("left_out")
            for row in a.sweep["results"]:
                row["component"] = "app"
            a.r._drop_sweep()
            assert a.sweep is None and "sweep_dropped" not in a.r.state


def test_a_run_whose_tree_is_gone_has_every_app_run_again():
    with apps() as a:
        a.phase("1", "apps/core/backend/api.py")
        a.full_run()
        for tree, why in ((None, "full test run r1 kept no tree of it"),
                          ("0" * 40, "failed in ")):
            a.sweep["trees"] = {str(a.repo): tree} if tree else {}
            assert again(a, "docs/page.md") == EVERY_APP
            assert f"{CANNOT_TELL} there: " in a.log and why in a.log
            a.sweep["left_out"] = [{"repo": str(a.repo), "app": "docs",
                                    "components": ["docs:root"]}]


# -- an app that the plan names later ------------------------------------------

def test_an_app_named_after_a_run_left_it_out_has_the_run_made_again():
    """In its repo alone, and with the apps that the first one ran."""
    with apps() as a:
        sib = a.sibling("Chart")
        a.phase("1", "apps/core/backend/api.py")
        a.phase("2", "a.txt", root=sib, target="../Chart")
        a.full_run()
        assert not a.r._full_run_owed()
        a.plan("projects — it reads the API")
        assert a.r._full_run_owed()
        assert a.r._resweep_why({}) == (
            "The plan has an app run that full test run 1 left out")
        assert a.full_run() == ["core", "projects"]
        assert {part for _, part, _ in a.r.ran} == {"projects:backend"}
        assert a.sweep["since"] == {str(sib): 1}
        assert not a.r._full_run_owed()


def test_it_is_made_before_the_push_at_the_latest():
    """Under a step of its own, and a red in it is the full test run's."""
    for red in (False, True):
        with apps() as a:
            a.phase("1", "apps/core/backend/api.py")
            a.full_run()
            a.plan("projects — it reads the API")
            a.r.state["run_phase"] = "delivery"
            if red:
                a.r.reds = {("repo", "projects:backend", "lint")}
            assert a.full_run(a.r._full_run_for_push) == ["core", "projects"]
            assert bool(a.r._sweep_reds(a.sweep)) is red
            assert a.r.state["run_phase"] == ("sweep" if red else "delivery")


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
