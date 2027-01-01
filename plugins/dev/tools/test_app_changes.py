"""Tests for app_changes — which apps of a repository a change touches: what its project says they
use, asked of a real command and held to the contract, and the apps that a change is of by it.

Git is real. Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_app_changes.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app_changes  # noqa: E402
import kc_environment  # noqa: E402
from kc_environment import MANIFEST_REL  # noqa: E402
from repo_apps import RepoApps  # noqa: E402
from testkit_apps import FILES  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_gate import apps_components  # noqa: E402
from testkit_git import edit, plain_git, sh  # noqa: E402
from testkit_project_command import a_folder, left  # noqa: E402

UI, CHAT = "libs/pilot-ui", "apps/core/libs/chat"
USES = {"root": (), "core": (UI,), "projects": (CHAT, UI), "docs": ()}
ITS = "the command of `[apps] libraries` "


@contextlib.contextmanager
def a_repo(command=None):
    """A repository with the apps of `apps_components` and a file in each of
    its folders, whose `.aiworkflowrc` names `command`."""
    with a_folder() as tmp, plain_git():
        repo = tmp / "App"
        for rel in FILES:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text("one\n")
        sh(repo, "init", "-q", "-b", "main")
        says(repo, command)
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "init")
        yield repo


def says(repo, command):
    """The `.aiworkflowrc` of `repo` names `command`, or nothing."""
    (repo / ".aiworkflowrc").write_text(
        f"[apps]\nlibraries = {json.dumps(command)}\n" if command else "")


def printing(answer):
    return f"echo '{json.dumps(answer)}'"


def no_answer(repo):
    try:
        said = app_changes.libraries(repo)
    except app_changes.NoAnswer as e:
        return str(e), e.output
    raise AssertionError(f"{said} was taken for an answer")


# -- what the project says ---------------------------------------------------------

def test_a_project_that_names_no_command_says_nothing():
    with a_repo() as repo:
        assert app_changes.libraries(repo) is None
        (repo / ".aiworkflowrc").write_text("[apps]\n")
        assert app_changes.libraries(repo) is None
        (repo / ".aiworkflowrc").unlink()
        assert app_changes.libraries(repo) is None


def test_the_command_answers_on_the_tree_that_is_there():
    """From the repository's root, with what it says beside its answer left
    aside; and by the file as that tree has it, so a key that comes in
    counts from then on."""
    with a_repo() as repo:
        (repo / "uses.json").write_text(json.dumps(
            {"root": [], "core": [UI + "/"], "mcp": ["apps/dependencies.toml"]}))
        assert app_changes.libraries(repo) is None
        says(repo, "echo reading uses.json >&2; cat uses.json")
        assert app_changes.libraries(repo) == {
            "root": (), "core": (UI + "/",), "mcp": ("apps/dependencies.toml",)}
        (repo / "uses.json").write_text("{}")
        assert app_changes.libraries(repo) == {}


def test_a_command_that_fails_gives_no_answer_and_says_why():
    with a_repo("echo '{}'; echo looking >&2; echo no manifest >&2; exit 3") as repo:
        assert no_answer(repo) == (ITS + "exited 3: no manifest",
                                   "{}\nlooking\nno manifest")
        says(repo, "exit 1")
        assert no_answer(repo) == (ITS + "exited 1", "")
        says(repo, "scripts/not-there")
        assert no_answer(repo)[0].startswith(ITS + "exited 127: ")


def test_a_command_that_outlives_its_cap_is_ended_and_gives_no_answer():
    with a_repo(printing({}) + "; (sleep 50) & sleep 50") as repo, \
            patched(app_changes, ANSWER_S=0.5):
        assert no_answer(repo) == (ITS + "still ran after 0.5 seconds", "{}")
        assert left(repo) == []


def test_anything_but_an_object_of_lists_of_paths_is_no_answer():
    with a_repo() as repo:
        for command in ("true", "echo core uses libs/pilot-ui",
                        "echo checked; " + printing({"core": [UI]}),
                        printing([UI]), printing("core"), "echo null",
                        printing({"core": UI}), printing({"core": {UI: 1}}),
                        printing({"core": [UI, 1]}), printing({"core": [""]}),
                        printing({"core": None})):
            says(repo, command)
            why, _ = no_answer(repo)
            assert why == (ITS + "printed something else than one JSON object "
                           "with a list of paths for each app"), command


def test_a_path_outside_the_repository_or_not_in_its_tree_is_no_answer():
    """One that is on the disk alone too: an install that outlived the
    library around it, which no change ever touches."""
    with a_repo() as repo:
        (repo.parent / "Other").mkdir()
        (repo / "libs" / "gone" / "node_modules").mkdir(parents=True)
        (repo / "libs" / "gone" / "node_modules" / "x.js").write_text("")
        (repo / "libs" / "out").symlink_to(repo.parent / "Other")
        for path, why in (("../Other", "which lies outside the repository"),
                          ("libs/out", "which lies outside the repository"),
                          (str(repo.parent), "which lies outside the repository"),
                          ("libs/pilot-iu", "and git tracks no such file or folder"),
                          ("libs/gone", "and git tracks no such file or folder")):
            says(repo, printing({"root": [], "core": [UI, path]}))
            assert no_answer(repo)[0] == f"{ITS}names `{path}` for core, {why}"


def test_a_file_that_does_not_load_leaves_it_unknown():
    with a_repo(printing({})) as repo:
        with open(repo / ".aiworkflowrc", "a") as rc:
            rc.write('library = "x"\n')
        why, output = no_answer(repo)
        assert why.startswith("the .aiworkflowrc there does not load: ")
        assert "`library`" in why and output == ""


# -- what a change touches ---------------------------------------------------------

def touched(repo, uses=None, since="HEAD~1"):
    return app_changes.touched(RepoApps(apps_components(repo), repo), since,
                               "HEAD", USES if uses is None else uses)


def test_a_change_touches_the_app_whose_file_it_is_and_each_that_uses_the_library():
    own = "a file of its own changed"
    with a_repo() as repo:
        for path, apps in (
                ("apps/core/backend/api.py", {"core": own}),
                ("apps/projects/new.py", {"projects": own}),
                # a library of an app's, and one of the root's
                (f"{CHAT}/chat.ts",
                 {"core": own, "projects": f"it uses {CHAT}, which changed"}),
                (f"{UI}/button.ts",
                 {"root": own, "core": f"it uses {UI}, which changed",
                  "projects": f"it uses {UI}, which changed"}),
                # by the library and not by the app that it is in
                ("apps/core/libs/other/x.ts", {"core": own}),
                ("libs/pilot-ui-old/button.ts", {"root": own}),
                ("README.md", {"root": own}),
                (".kubecoder/project.yaml", {"root": own}),
                # another app's component in the folder of Core
                ("apps/core/docs/page.md", {"docs": own})):
            edit(repo, path, "two\n")
            assert touched(repo) == apps, path


def test_every_file_between_the_two_trees_counts():
    """Both ends of a rename, a deletion, and what a later commit put on
    top; and no change touches nothing."""
    with a_repo() as repo:
        sh(repo, "mv", f"{UI}/button.ts", "apps/core/frontend/button.ts")
        sh(repo, "commit", "-qm", "move")
        assert list(touched(repo)) == ["root", "core", "projects"]
        sh(repo, "rm", "-q", f"{CHAT}/chat.ts")
        sh(repo, "commit", "-qm", "delete")
        assert list(touched(repo)) == ["core", "projects"]
        edit(repo, "docs/page.md", "two\n")
        assert touched(repo, since="HEAD~3") == {
            "root": "a file of its own changed",
            "core": "a file of its own changed",
            "projects": f"it uses {CHAT} and {UI}, which changed",
            "docs": "a file of its own changed"}
        sh(repo, "revert", "--no-edit", "HEAD")
        assert touched(repo, uses={}, since="HEAD~2") == {}


def test_an_app_that_the_answer_does_not_have_is_touched_by_any_change():
    with a_repo() as repo:
        edit(repo, "README.md", "two\n")
        assert touched(repo, {"root": (), "core": ()}) == {
            "root": "a file of its own changed",
            "projects": "the project does not say what it uses",
            "docs": "the project does not say what it uses"}


def test_a_library_can_be_a_file_the_whole_repository_or_behind_a_link():
    """By where the link leads, and by the link itself."""
    with a_repo() as repo:
        edit(repo, "apps/dependencies.toml", "two\n")
        assert list(touched(repo, {**USES, "core": ("apps/dependencies.toml",),
                                   "docs": (".",)})) == ["root", "core", "docs"]
        (repo / "libs" / "ui").symlink_to("pilot-ui")
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "link")
        linked = {**USES, "core": ("./libs/ui/",)}
        edit(repo, f"{UI}/button.ts", "two\n")
        assert list(touched(repo, linked)) == ["root", "core", "projects"]
        (repo / "libs" / "ui").unlink()
        (repo / "libs" / "ui").symlink_to("../apps/core/docs")
        sh(repo, "commit", "-qam", "another")
        assert list(touched(repo, linked)) == ["root", "core"]


def test_a_component_that_names_a_file_has_its_app_touched_beside_the_files_own():
    with a_repo() as repo:
        (repo / ".aiworkflowrc").write_text(
            '[[component_paths]]\ncomponent = "shell:app"\n'
            'paths = ["apps/core/frontend/**"]\n'
            # counts for nothing, since it does not run from the root
            '[[component_paths]]\ncomponent = "docs:root"\n'
            'paths = ["apps/core/**"]\n')
        apps = RepoApps({**apps_components(repo), "shell:app": repo}, repo)
        uses = {**USES, "shell": ()}
        for path, named in (("apps/core/frontend/App.tsx", ["core", "shell"]),
                            ("apps/core/backend/api.py", ["core"])):
            sh(repo, "commit", "-q", "--allow-empty", "-am", "its paths")
            edit(repo, path, "two\n")
            assert list(app_changes.touched(apps, "HEAD~1", "HEAD", uses)
                        ) == named, path


def test_the_apps_that_another_tree_lists_are_those_of_its_own_manifest():
    """Which is checked out nowhere. A tree with none is the caller's to answer
    for."""
    with a_repo() as repo, patched(
            kc_environment, load_project_dirs=lambda cwd: {
                name: Path(cwd) for name in (
                    Path(cwd) / MANIFEST_REL).read_text().split()}):
        edit(repo, str(MANIFEST_REL), "root core:backend core:frontend\n")
        edit(repo, str(MANIFEST_REL), "films:app\n")
        assert app_changes.listed_on(repo, "HEAD~1") == {"root", "core"}
        assert app_changes.listed_on(repo, "HEAD^{tree}") == {"films"}
        try:
            app_changes.listed_on(repo, "HEAD~2")
        except ValueError as e:
            assert str(MANIFEST_REL) in str(e)
        else:
            raise AssertionError("a tree with no manifest lists no app")


def test_two_trees_that_git_cannot_compare_are_the_callers_to_answer_for():
    with a_repo() as repo:
        try:
            touched(repo, since="0" * 40)
        except ValueError as e:
            assert "git diff-tree" in str(e)
        else:
            raise AssertionError("it told what changed since no commit at all")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
