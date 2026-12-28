"""Tests for a repository with several apps in a whole run, from the first phase to the push: the
trial (testkit_apps_run.py). Which apps the full test run is of, and what the gate before the push
runs behind it and leaves out.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_apps_whole_run.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_apps import EVERY_APP, of  # noqa: E402
from testkit_apps_run import trial  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import phase_section  # noqa: E402

API, PROJECTS_API = "apps/core/backend/api.py", "apps/projects/backend/api.py"
CORE = ["core:backend", "core:frontend"]
PROJECTS, DOCS = ["projects:backend"], ["docs:core", "docs:root"]


def but(*apps):
    """Every app but `apps`."""
    return [app for app in EVERY_APP if app not in apps]


def test_a_change_to_one_app_runs_that_apps_tests_alone():
    """From its phase's gate, of the components that the change touches, to the
    push. So does one to the library at the top level, which is the root
    app's."""
    for target, path, touched, app in (
            ("core:backend", API, {"core:backend"}, "core"),
            ("core:backend", "apps/core/libs/chat/chat.ts", {*CORE}, "core"),
            ("pilot-ui", "libs/pilot-ui/button.ts", {"pilot-ui"}, "root")):
        with trial() as t:
            t.runs(target, t.writes(path))
            assert {part for _, part, _ in t.ran_in("P1")} == touched, path
            assert t.full_runs() == [[app]], path
            assert t.before_push() == ([], but(app)), path
            assert t.apps_run() == {app}, path


def test_a_slice_that_works_in_another_repo_alone_runs_none_of_the_apps():
    """The repo that it starts from is in its full test run and in the gate
    before the push all the same."""
    with trial() as t:
        chart = t.sibling("Chart", lists=lambda cwd: {"chart": cwd},
                          touched=False)
        t.runs("../Chart", t.writes("a.txt", root=chart))
        assert t.full_runs() == [[]] and t.full_runs("Chart") == [["root"]]
        assert t.before_push() == ([], EVERY_APP)
        assert t.before_push("Chart") == ([], [])
        assert t.apps_run() == set() and t.apps_run("Chart") == {"root"}


def test_what_origin_brings_of_another_app_has_that_one_run_too():
    """Before the push the full test run is made again, of the apps that the
    first was of and of those that came in changed."""
    for path, again in (
            (PROJECTS_API, ["core", "projects"]),
            ("apps/core/frontend/App.tsx", ["core"])):
        with trial() as t:
            t.runs("core:backend", t.writes(API), docs=t.others_push(path))
            assert t.full_runs() == [["core"], again], path
            assert t.before_push() == ([], but(*again)), path
            assert t.apps_run() == {*again}, path


def test_a_page_that_the_docs_write_has_its_app_run_before_the_push():
    """The app whose folder holds it, whole where the full test run left it
    out. A page of a component of the docs' group has that group run alone, in
    Core's folder too."""
    for target, changed, page, parts, out in (
            ("core:backend", API, "apps/projects/NOTES.md", PROJECTS,
             ["root", "docs"]),
            ("projects:backend", PROJECTS_API, "apps/core/backend/README.md",
             CORE, ["root", "docs"]),
            ("core:backend", API, "apps/core/docs/page.md", DOCS,
             ["root", "projects"]),
            ("projects:backend", PROJECTS_API, "apps/core/docs/page.md", DOCS,
             ["root", "core"])):
        with trial() as t:
            t.runs(target, t.writes(changed), docs=t.writes(page))
            assert t.full_runs() == [[target.partition(":")[0]]], page
            assert t.before_push() == (of(*parts), out), (target, page)


def test_an_app_that_the_plan_names_runs_too():
    """From the full test run on, or, named after that, before the push."""
    named = "projects — it reads Core's API"
    with trial() as t:
        t.runs("core:backend", t.writes(API), named=[named])
        assert t.full_runs() == [["core", "projects"]]
        assert t.before_push() == ([], ["root", "docs"])
    for step in ("review", "docs"):
        with trial() as t:
            t.runs("core:backend", t.writes(API), **{step: t.names(named)})
            assert t.full_runs() == [["core"], ["core", "projects"]], step
            assert t.before_push() == ([], ["root", "docs"]), step


# -- a run that an older plugin began --------------------------------------------

def stops(loop):
    """A session's effect: the run is interrupted in it."""
    raise KeyboardInterrupt


def test_a_run_that_an_older_plugin_began_goes_on_with_every_component():
    """Stopped in its first phase, before its full test run, and in its slice
    review, behind it. The later gates then go by the greens of that run."""
    for at in ("code-writer", "code-reviewer"):
        with trial() as t:
            t.plan(phases=[phase_section("1", "The API", "core:backend")])
            wrote = (*V["exec_done"], t.writes(API))
            stopped = {"code-writer": [(*V["exec_done"], stops)],
                       "code-reviewer": [wrote, (*V["review_signoff"], stops)]}
            assert t.starts(stopped[at], older=True) == 130
            before = t.full_runs()
            assert t.starts([
                *([wrote] if at == "code-writer" else []),
                V["review_signoff"],
                (*V["doc_done"], t.writes(PROJECTS_API)),
                V["test_clean"]], resume=True) == 0, t.log[-3000:]
            t.all_out()
            assert before + t.full_runs() == [EVERY_APP], at
            assert t.before_push() == (of(*PROJECTS), []), at
            assert "left out" not in t.log and "left_out" not in (
                t.slice_dir / "state.json").read_text()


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
