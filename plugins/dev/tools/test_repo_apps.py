"""Tests for repo_apps: which app a component is of by its name, what an app's folder is, and
whose a file is, on made-up repositories and on PilotApp's own components.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_repo_apps.py` or via pytest.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from repo_apps import RepoApps, app_of  # noqa: E402

REPO = Path("/work/App")

# PilotApp's components, but for its two of docs.
PILOT = {"root": ".",
         "core:backend": "apps/core/backend",
         "core:frontend": "apps/core/frontend",
         "projects:backend": "apps/projects/backend",
         "projects:collector": "apps/projects/collector",
         "projects:frontend": "apps/projects/frontend",
         "projects:frontend-unit": "apps/projects/frontend",
         "projects:sidecar": "apps/projects/sidecar",
         "projects:codeproxy": "apps/projects/codeproxy"}
DOCS = {"docs:projects": "apps/projects/docs", "docs:root": "docs"}
PROJECTS = [name for name in PILOT if name.startswith("projects:")]


def repo_of(components):
    return RepoApps({name: REPO / cwd for name, cwd in components.items()}, REPO)


def folders(components):
    """Each app's folder, relative to the repository."""
    return {app: str(at.relative_to(REPO))
            for app, at in repo_of(components).folders.items()}


# -- a component's app -------------------------------------------------------------

def test_a_components_app_is_what_stands_before_its_first_colon():
    assert [app_of(name) for name in (
        "core:backend", "core:backend:unit", "root:docs")] == ["core", "core", "root"]
    # without a colon it is the root app's, `root` itself among them
    assert [app_of(name) for name in ("root", "pilot-ui", "github")] == ["root"] * 3


def test_a_repository_without_a_colon_is_one_app():
    apps = repo_of({"root": ".", "frontend": "frontend", "backend": "backend",
                    "manual": "."})
    assert apps.parts == {"root": ["root", "frontend", "backend", "manual"]}
    assert not apps.several and apps.folders == {}
    for path, taken in (("frontend/App.tsx", ["frontend"]), ("README.md", []),
                        ("docs/page.md", [])):
        assert apps.takers(path) == taken
        assert apps.apps_of(path) == ["root"]
    # nor does a part of the root app's own make it several
    assert not repo_of({"root": ".", "root:docs": "docs"}).several
    assert repo_of({"root": ".", "core:backend": "core/backend"}).several


# -- an app's folder ---------------------------------------------------------------

def test_the_folders_of_pilotapps_apps():
    apps = repo_of(PILOT)
    assert list(apps.parts) == ["root", "core", "projects"]
    assert folders(PILOT) == {"core": "apps/core", "projects": "apps/projects"}
    # what is in an app's folder and in none of its components is every
    # component's of that app
    for path in ("apps/projects/docs/pages/overview.md",
                 "apps/projects/libs/chat/chat.py", "apps/projects/README.md"):
        assert apps.takers(path) == PROJECTS, path
        assert apps.apps_of(path) == ["projects"]
    assert apps.takers("apps/core/libs/x.py") == ["core:backend", "core:frontend"]
    # two components of one app in one directory
    assert apps.takers("apps/projects/frontend/src/App.tsx") == [
        "projects:frontend", "projects:frontend-unit"]
    # and in no app's
    for path in ("apps/dependencies.toml", "docs/suites.md", "libs/ui/index.ts",
                 ".kubecoder/project.yaml", "apps/projects-old/x.py"):
        assert apps.takers(path) == [], path
        assert apps.apps_of(path) == ["root"]


def test_a_group_of_docs_has_its_components_folders_alone():
    """The docs are components of a group of their own: Projects keeps its
    folder though one of them sits in it, and the group has none."""
    components = {**PILOT, **DOCS}
    apps = repo_of(components)
    assert folders(components) == {"core": "apps/core", "projects": "apps/projects"}
    assert apps.takers("apps/projects/docs/pages/overview.md") == ["docs:projects"]
    assert apps.apps_of("apps/projects/docs/pages/overview.md") == ["docs"]
    assert apps.apps_of("docs/suites.md") == ["docs"]
    assert apps.takers("apps/projects/README.md") == PROJECTS
    assert apps.takers("apps/core/docs/page.md") == ["core:backend", "core:frontend"]
    assert apps.apps_of("apps/dependencies.toml") == ["root"]


def test_an_app_that_runs_from_one_folder():
    for components, folder in (
            # named after the app
            ({"agents:app": "apps/agents"}, "apps/agents"),
            ({"agents:app": "apps/agents", "agents:unit": "apps/agents"}, "apps/agents"),
            # and named after its part
            ({"agents:backend": "apps/agents/backend"}, "apps/agents"),
            ({"core-libs:chat": "libs/chat"}, "libs")):
        assert folders(components) == {next(iter(components)).split(":")[0]: folder}


def test_an_app_whose_folder_would_be_the_repository_has_none():
    for components in (
            {"core:backend": "backend", "core:frontend": "frontend"},
            {"core:backend": "backend"},
            {"core:backend": "apps/core/backend", "core:e2e": "."},
            {"core:e2e": "."}, {"App:e2e": "."}):
        assert folders(components) == {}, components
    # its components take their own files all the same
    apps = repo_of({"root": ".", "core:backend": "backend", "core:e2e": "."})
    assert apps.takers("backend/api.py") == ["core:backend"]
    assert apps.takers("README.md") == [] and apps.apps_of("README.md") == ["root"]


def test_an_app_with_a_part_in_another_apps_folder_inside_its_own_has_none():
    components = {"projects:backend": "apps/projects/backend",
                  "core:backend": "apps/core/backend",
                  "docs:projects": "apps/projects/docs", "docs:core": "apps/core/docs"}
    assert folders(components) == {"projects": "apps/projects", "core": "apps/core"}
    assert repo_of(components).apps_of("apps/dependencies.toml") == ["root"]
    # an app inside another's folder has its own, and leaves the other's be
    nested = {"core:backend": "apps/core/backend", "core:frontend": "apps/core/frontend",
              "chat:client": "apps/core/chat/client", "chat:server": "apps/core/chat/server"}
    assert folders(nested) == {"core": "apps/core", "chat": "apps/core/chat"}
    apps = repo_of(nested)
    assert apps.takers("apps/core/chat/protocol.md") == ["chat:client", "chat:server"]
    assert apps.takers("apps/core/README.md") == ["core:backend", "core:frontend"]
    # one that has no folder itself is in nobody's way
    assert folders({**nested, "chat:e2e": "e2e"}) == {"core": "apps/core"}
    assert folders({"docs:a": "apps/a/docs", "docs:b": "apps/b/docs",
                    "a:backend": "apps/a/backend", "a:cli": "cli"}) == {"docs": "apps"}


def test_two_apps_that_come_to_one_folder():
    projects = {"projects:backend": "apps/projects/backend",
                "projects:frontend": "apps/projects/frontend"}
    manual = {"manual:projects": "apps/projects/docs"}
    # it is the one's that it is named after
    for components in ({**projects, **manual}, {**manual, **projects}):
        assert folders(components) == {"projects": "apps/projects"}
    apps = repo_of({**projects, **manual})
    assert apps.takers("apps/projects/docs/page.md") == ["manual:projects"]
    assert apps.takers("apps/projects/README.md") == list(projects)
    # and nobody's where it is named after neither
    neither = {"web:backend": "apps/projects/backend", "web:ui": "apps/projects/ui", **manual}
    assert folders(neither) == {}
    assert repo_of(neither).apps_of("apps/projects/README.md") == ["root"]


def test_a_component_outside_the_repository_holds_none_of_its_files():
    components = {"root": ".", "core:backend": "apps/core/backend",
                  "core:client": "../Client", "all": ".."}
    apps = repo_of(components)
    # it has no say in where its app's folder is, and is run with the rest
    assert folders(components) == {"core": "apps/core"}
    assert apps.takers("apps/core/README.md") == ["core:backend", "core:client"]
    assert apps.takers("README.md") == []


# -- a file of two apps ------------------------------------------------------------

def test_a_file_that_two_apps_hold_alike_is_of_both():
    # two components in one directory
    apps = repo_of({"projects:lint": "apps/projects/docs", "docs:projects": "apps/projects/docs",
                    "projects:backend": "apps/projects/backend"})
    assert apps.takers("apps/projects/docs/page.md") == ["projects:lint", "docs:projects"]
    assert apps.apps_of("apps/projects/docs/page.md") == ["projects", "docs"]
    # one's component that runs from the other's folder itself
    apps = repo_of({"core:backend": "apps/core/backend", "core:frontend": "apps/core/frontend",
                    "docs:core": "apps/core", "docs:root": "docs"})
    assert apps.takers("apps/core/libs/x.py") == [
        "core:backend", "core:frontend", "docs:core"]
    assert apps.apps_of("apps/core/libs/x.py") == ["core", "docs"]
    assert apps.takers("apps/core/backend/x.py") == ["core:backend"]


def test_an_apps_folder_is_deeper_than_a_component_around_it():
    """The file is the innermost one's: a component of the root app over all
    apps takes what is in none of them."""
    apps = repo_of({"root": ".", "layout": "apps", "core:backend": "apps/core/backend",
                    "core:frontend": "apps/core/frontend"})
    assert apps.takers("apps/core/libs/x.py") == ["core:backend", "core:frontend"]
    assert apps.takers("apps/dependencies.toml") == ["layout"]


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
