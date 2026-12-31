"""Tests for run_sweep_merge — what origin's commits leave to be tested again where the project says
what its apps use: which apps a full test run made again is of and which stay as an earlier run left
them, what the gates after it make of those and of the apps left out, and what every dispatch, the
log, the history and the dashboard have of them. A run made again in any other repo is
test_run_sweep_apps.py's, and whole runs of the driver test_apps_whole_run.py's.

Git is real, each repo with an origin of its own, and kc's process is scripted (testkit_apps.py).
Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_sweep_merge.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import delivery_told  # noqa: E402
import labeller_index  # noqa: E402
import labeller_units  # noqa: E402
import loop_git  # noqa: E402
import red_run  # noqa: E402
import slice_commits  # noqa: E402
from kc_environment import MANIFEST_REL  # noqa: E402
from sweep_prompts import (  # noqa: E402
    SWEEP_KEPT_NOTE,
    SWEEP_LEFT_OUT_NOTE,
    SWEEP_STANCE_KEPT,
    SWEEP_STANCE_REVIEW_GREEN,
)
from testkit_apps import EVERY_APP, VERBS, apps, of  # noqa: E402
from testkit_apps_run import USES, says  # noqa: E402
from testkit_git import (  # noqa: E402
    commit_file,
    moved,
    plain_git,
    pushed,
    sh,
    with_origin,
)
from testkit_project_command import fence  # noqa: E402
from testkit_slice import component_argv, flat, rc  # noqa: E402

API, PROJECTS_API = "apps/core/backend/api.py", "apps/projects/backend/api.py"
CORE = ["core:backend", "core:frontend"]
MANIFEST = str(MANIFEST_REL)
SELECTS = "\n[doc_gate]\nselection = true\n"


class World:
    """An `Apps` whose project says what its apps use, each repo of it with an
    origin and another clone of that in `far`."""

    def __init__(self, a):
        self.a, self.far = a, {}
        self.origin(a.repo)
        a.r.state["base_seen"] = {}

    def origin(self, root):
        self.far[str(root)] = with_origin(self.a.tmp, root)

    def ran(self, *phases, **kw):
        """The slice's phases, each the files it changed, and its first full
        test run: the apps that it was of."""
        for n, paths in enumerate(phases, 1):
            self.a.phase(str(n), *paths)
        return self.a.full_run(**kw)

    def theirs(self, *paths, root=None, text="theirs\n"):
        """Others push changes of `paths`, and the driver takes them in."""
        root = root or self.a.repo
        far = self.far[str(root)]
        sh(far, "pull", "-q", "--rebase")
        for path in paths:
            pushed(far, path, text)
        self.take(root)

    def take(self, root=None):
        """As the driver does before a push, and at a phase's start in a repo
        whose base has nothing of its own."""
        root = root or self.a.repo
        sh(root, "fetch", "-q")
        if sh(root, "rev-list", "--count", "origin/main..main") == "0":
            assert self.a.r._note_origin(root)
            sh(root, "merge", "-q", "--ff-only", "origin/main")
        else:
            assert self.a.quietly(self.a.r._take_test_origin), self.a.log

    def push(self, root=None):
        """The driver's push of the base."""
        sh(root or self.a.repo, "push", "-q", "origin", "main")

    def again(self, *paths, **kw):
        """The run made again for a push of others': the apps it is of."""
        self.theirs(*paths, **kw)
        return self.a.full_run(self.a.r._full_run_for_push)

    def kept(self):
        """The apps left as they were, each with its run."""
        return {row["app"]: row["run"] for row in self.a.sweep.get("kept", ())}

    def head(self, root=None):
        return sh(root or self.a.repo, "rev-parse", "HEAD")


@contextlib.contextmanager
def world(answer=USES, more=""):
    with apps(config=rc(take_origin=True) + more + (
            says(answer) if answer is not None else "")) as a, fence(a.tmp):
        yield World(a), a


def tells(repo, command):
    """The `.aiworkflowrc` of `repo` names `command` from here on."""
    path = repo / ".aiworkflowrc"
    head = path.read_text().partition("\n[apps]")[0]
    path.write_text(f"{head}\n[apps]\nlibraries = {json.dumps(command)}\n"
                    if command else head)


# -- which apps run ------------------------------------------------------------

def test_an_app_runs_again_for_a_file_of_its_own_and_for_a_library_it_uses():
    """Whole, and no other of the slice's does. The library is one of the root
    app's or of Core's, and the app that it is in is not added for it."""
    for path, runs, why in (
            ("README.md", [], ""),
            ("apps/core/frontend/App.tsx", ["core"],
             "a file of its own changed"),
            ("libs/pilot-ui/button.ts", ["core"],
             "it uses libs/pilot-ui, which changed"),
            ("apps/projects/NOTES.md", ["projects"],
             "a file of its own changed"),
            ("docs/page.md", [], ""),
            (".kubecoder/project.yaml", [], "")):
        with world() as (w, a):
            assert w.ran([API], [PROJECTS_API]) == ["core", "projects"]
            at = w.head()
            assert w.again(path) == runs, path
            assert a.left_out() == {"repo": ["root", "docs"]}, path
            assert w.kept() == {app: 1 for app in ("core", "projects")
                                if app not in runs}, path
            assert {row["commits"][str(a.repo)]
                    for row in a.sweep["kept"]} == {at}
            if why:
                assert (f"{runs[0]} runs (origin's commits since full test run "
                        f"r1: {why})") in a.log, a.log
    # the library in Core's folder is Core's own, and Projects uses it
    with world() as (w, a):
        w.ran([API], [PROJECTS_API])
        assert w.again("apps/core/libs/chat/chat.ts") == ["core", "projects"]
        assert "kept" not in a.sweep


def test_an_app_that_the_plan_names_is_one_of_the_slices():
    """It is held against what came in as the others are."""
    for path, runs in (("apps/core/theirs.py", ["core"]),
                       (PROJECTS_API, ["projects"])):
        with world() as (w, a):
            a.plan("projects — it reads the API")
            assert w.ran([API]) == ["core", "projects"]
            assert w.again(path) == runs


def test_a_left_out_app_comes_in_for_the_slices_change_and_the_plans_word_alone():
    """A change of the slice's to a file that origin changed too counts."""
    with world() as (w, a):
        w.ran([API])
        assert w.again(PROJECTS_API, "libs/pilot-ui/NOTES.md") == ["core"]
        assert a.left_out() == {"repo": ["root", "projects", "docs"]}
        assert "projects" not in str(a.r.ran)
        a.commit("apps/projects/backend/mine.py")
        assert w.again("docs/page.md") == ["projects"]
        assert ("projects runs (changed since full test run r2, and not by "
                "origin alone)") in a.log
        assert w.kept() == {"core": 2}
        a.plan("docs — a page is a contract")
        assert a.full_run(a.r._full_run_for_push) == ["projects", "docs"]
        assert "docs runs (named by the plan)" in a.log
        assert w.kept() == {"core": 2}


def test_what_the_slice_changed_of_its_own_app_since_is_not_the_merges():
    """The gate before the push has it."""
    with world() as (w, a):
        w.ran([API])
        a.commit("apps/core/frontend/App.tsx")
        assert w.again(PROJECTS_API) == [] and w.kept() == {"core": 1}
        ran, row = a.gate()
        assert ran == of("core:frontend") and row["outcome"] == "green"
        assert set(row["kept"].values()) == {"sweep r1"}


def test_an_app_with_other_components_by_now_runs_whole():
    """What it has on record is not all of it any more."""
    with world() as (w, a):
        w.ran([API])
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {
            **real(cwd), "core:mcp": Path(cwd) / "apps" / "core" / "mcp"}
        assert w.again("docs/page.md") == ["core"]
        assert ("core runs (its components are not those that full test run r1 "
                "had)") in a.log


def test_an_app_that_came_with_the_merge_is_none_of_the_slices():
    with world() as (w, a):
        w.ran([API])
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {
            **real(cwd), "films:app": Path(cwd) / "apps" / "films"}
        assert w.again("apps/films/a.py") == []
        assert a.left_out() == {"repo": ["root", "projects", "docs", "films"]}


def test_an_app_that_came_after_the_run_is_the_slices_where_it_had_a_hand_in_it():
    """A session took `music` in with a rebase of its own, which moves no start
    of the slice's: the slice's diff holds it then. `films` the slice listed
    over files that were there."""
    for mine, runs in (((), []), (("films:app",), ["root", "films"])):
        with world() as (w, a):
            real = a.lists["repo"]
            a.lists["repo"] = lambda cwd, real=real: {**real(cwd), **{
                f"{app}:app": Path(cwd) / "apps" / app
                for app in ("music", "films")
                if f"{app}:app" in (Path(cwd) / MANIFEST).read_text()}}
            w.ran([API])
            far = w.far[str(a.repo)]
            pushed(far, MANIFEST, "music:app\n")
            pushed(far, "apps/music/app.py", "theirs\n")
            sh(a.repo, "pull", "-q", "--rebase")
            w.push()
            if mine:
                a.commit(MANIFEST, text="\n".join(("music:app", *mine)))
            a.r._note_origin_come(a.repo, "main")
            assert a.full_run(a.r._full_run_for_push) == runs, a.log[-900:]
            assert "music" in a.left_out()["repo"]
            assert w.kept() == {"core": 1}
            assert ("films runs (it came after full test run r1, and not by "
                    "origin alone)" in a.log) is bool(mine)


def test_a_left_out_app_that_origin_moved_a_change_of_the_slices_into_runs():
    """Whoever took that in, and also where the slice's commit was on origin by
    then, with a file that it made too. Any other file that origin moves there
    is origin's alone."""
    made, other = "apps/core/backend/made.py", "apps/core/frontend/App.tsx"
    for changed, path, delivered in ((API, API, False), (API, API, True),
                                     (made, made, True), (made, other, False)):
        for by_session in (False, True):
            with world() as (w, a):
                w.ran([changed])
                if delivered:
                    w.push()
                far = w.far[str(a.repo)]
                sh(far, "pull", "-q")
                moved(far, path, "apps/projects/backend/shared.py")
                if by_session:
                    sh(a.repo, "pull", "-q", "--rebase")
                    a.r._note_origin_come(a.repo, "main")
                else:
                    w.take()
                case = (changed, path, delivered, by_session)
                runs = ["core", "projects"] if path == changed else ["core"]
                assert a.full_run(a.r._full_run_for_push) == runs, case
                assert ("projects runs (changed by the slice)" in a.log) is (
                    path == changed), case
                assert a.left_out() == {"repo": [
                    app for app in EVERY_APP if app not in runs]}


def test_an_app_that_origin_lists_over_a_change_of_the_slices_runs():
    """Over a folder of the root's that the slice had changed a file in, and
    over another repo that it had changed. Over one that it had not, that app
    is origin's alone."""
    for theirs, runs in ((False, ["music", "films"]), (True, [])):
        with world() as (w, a):
            sib, real = a.sibling("Client", manifest=False), a.lists["repo"]
            w.origin(sib)
            a.lists["repo"] = lambda cwd, real=real, sib=sib: {
                **real(cwd), **({"music:web": sib,
                                 "films:app": Path(cwd) / "libs/films"}
                                if "films" in (Path(cwd) / MANIFEST).read_text()
                                else {})}
            if theirs:
                w.ran([API])
                w.theirs("b.txt", root=sib)
                w.theirs("libs/films/a.py")
            else:
                a.phase("0", "b.txt", root=sib, target="../Client")
                w.ran([API], ["libs/films/a.py"])
            w.theirs(MANIFEST, text="films")
            assert [app for app in a.full_run(a.r._full_run_for_push)
                    if app in ("music", "films")] == runs, a.log[-900:]
            assert ("films runs (changed by the slice)" in a.log) is not theirs


def test_a_repos_first_run_for_origins_commits_is_of_the_slices_apps():
    def books(cwd):
        return {name: Path(cwd) / name.partition(":")[0]
                for name in ("books:app", "films:app", "music:app")}

    for answer, runs in (({"books": [], "films": [], "music": []}, ["books"]),
                         (None, ["books", "films"])):
        with world() as (w, a):
            w.ran([API])
            sib = a.sibling("Library", lists=books)
            if answer:
                (sib / ".aiworkflowrc").write_text(says(answer))
                a.commit(root=sib, text="")
            w.origin(sib)
            a.phase("2", "books/a.py", root=sib, target="../Library")
            w.again("films/a.py", root=sib)
            assert a.apps_of("Library") == runs
            assert {repo for repo, *_ in a.r.ran} == {"Library"}


def test_each_repo_goes_by_its_own_word():
    """The other one's apps are as they were (`since`), and those that a merge
    left alone before stay so on the record."""
    with world() as (w, a):
        sib = a.sibling("Chart")
        w.origin(sib)
        a.phase("1", API)
        a.phase("2", "a.txt", root=sib, target="../Chart")
        a.full_run()
        assert w.again(PROJECTS_API) == [] and w.kept() == {"core": 1}
        assert w.again("b.txt", root=sib) == []
        assert {repo for repo, *_ in a.r.ran} == {"Chart"}
        assert a.sweep["since"] == {str(a.repo): 2} and w.kept() == {"core": 1}
        ran, row = a.gate()
        assert ran == [] and row["outcome"] == "left_out"


# -- a second merge, and a run made for something else ---------------------------

def test_a_second_merge_is_held_against_what_the_app_last_ran_on():
    """Nothing of the first is missed: Core came to use the library meanwhile
    that it had changed."""
    with world({"root": [], "core": [], "projects": [], "docs": []}) as (w, a):
        w.ran([API])
        assert w.again("libs/pilot-ui/button.ts") == []
        assert w.again("docs/page.md") == [] and w.kept() == {"core": 1}
        tells(a.repo, f"echo '{json.dumps(USES)}'")
        a.commit(subject="core uses the library")
        assert w.again("docs/other.md") == ["root", "core"]
        assert ("core runs (origin's commits since full test run r1: it uses "
                "libs/pilot-ui, which changed)") in a.log


def test_a_run_made_for_a_red_has_the_slices_apps_as_ever_and_adds_none():
    """But one that a merge left as it was stays so, until something of it
    changes, or of a library that it uses."""
    for path, runs in ((None, ["projects"]),
                       ("apps/core/frontend/App.tsx", ["core", "projects"]),
                       ("libs/pilot-ui/button.ts", ["root", "core", "projects"])):
        with world() as (w, a):
            w.ran([API], [PROJECTS_API])
            a.r.reds = {("repo", "projects:backend", "lint")}
            assert w.again("apps/projects/new.py", "docs/page.md") == [
                "projects"]
            assert w.kept() == {"core": 1} and a.r._sweep_reds(a.sweep)
            a.r.reds.clear()
            a.commit(path or "apps/projects/fix.py")
            if path:
                a.commit("apps/projects/fix.py")
            assert a.r._full_run_owed()
            assert a.full_run() == runs, path
            assert w.kept() == ({"core": 1} if "core" not in runs else {})
            assert "docs" in a.left_out()["repo"]


def test_a_red_that_no_ruling_covers_any_more_has_its_app_run():
    """So has a waiver that was withdrawn, and the wrap-up's gate's red."""
    def withdrawn(w, a):
        a.plan()

    def met(w, a):
        a.sweep["red_since"] = [{
            "repo": str(a.repo), "head": "h", "moved": [str(a.repo)],
            "cmd": "kc project test --project core:backend", "tests": None,
            "logs": ["1.log", "2.log", "3.log"]}]

    for ruling, red, asks, why in (
            ("accept core:backend lint — known", "lint", withdrawn,
             "No ruling covers a red any more in an app that full test run 2 "
             "left as it was"),
            ("gate core:backend — none — no database here", None, withdrawn,
             "A gate ruling full test run 2 waived was withdrawn"),
            (None, None, met, "The wrap-up's gate met repo/core:backend test "
             "red without the wrap-up's commits, on bases full test run 2 "
             "never ran on")):
        with world() as (w, a):
            a.plan(rulings=[ruling] if ruling else ())
            if red:
                a.r.reds = {("repo", "core:backend", red)}
            w.ran([API])
            assert w.again(PROJECTS_API) == [] and w.kept() == {"core": 1}
            assert not a.r._full_run_owed()
            a.r.reds.clear()
            asks(w, a)
            assert a.r._full_run_owed()
            assert a.r._resweep_why(a.r._sweep_heads([a.repo])) == why
            assert a.full_run() == ["core"], ruling
            assert "kept" not in a.sweep and not a.r._full_run_owed()


def test_a_noted_red_holds_nothing_up_after_the_merge():
    """It is noted on the commit that its app last ran on, which the record of
    the app has."""
    with world() as (w, a):
        a.r.reds = {("repo", "core:backend", "test")}
        w.ran([API])
        [row] = [row for row in a.sweep["results"] if row["outcome"] == "red"]
        a.r.state["noted_reds"] = [{
            "repo": row["repo"], "component": row["component"], "sweep": 1,
            "head": w.head(), "entry": "B1", "logs": [row["log"]]}]
        assert a.r._sweep_reds(a.sweep) == []
        assert w.again(PROJECTS_API) == [] and w.kept() == {"core": 1}
        assert a.r._sweep_reds(a.sweep) == [] and not a.r._full_run_owed()
        block = a.r._sweep_block(a.sweep, SWEEP_STANCE_REVIEW_GREEN)
        assert "core:backend test → RED" in block
        assert "noted (close-out B1)" in block
        assert "A RED row marked noted" in flat(block)


def test_a_record_that_is_dropped_owes_such_an_app_no_run_either():
    with world() as (w, a):
        w.ran([API], [PROJECTS_API])
        w.again("apps/projects/new.py")
        a.r._drop_sweep()
        assert a.sweep is None
        assert a.full_run() == ["projects"]
        assert w.kept() == {"core": 1} and "sweep_dropped" not in a.r.state


# -- where the driver goes on as before ------------------------------------------

def test_a_project_that_says_nothing_has_all_run_as_ever():
    with world(answer=None) as (w, a):
        w.ran([API])
        assert w.again(PROJECTS_API) == ["core", "projects"]
        assert "kept" not in a.sweep and "spared" not in a.log
        assert ("core runs (changed by the slice), projects runs (changed "
                "since full test run r1)") in a.log


def test_an_answer_that_cannot_be_had_spares_no_app():
    """And the log says why, once a run."""
    for command, why in (
            ("echo no manifest >&2; exit 3",
             "the command of `[apps] libraries` exited 3: no manifest"),
            ("echo '[]'", "the command of `[apps] libraries` printed something "
             "else than one JSON object with a list of paths for each app"),
            ("echo '{\"core\": [\"libs/gone\"]}'",
             "the command of `[apps] libraries` names `libs/gone` for core, "
             "and git tracks no such file or folder")):
        with world() as (w, a):
            w.ran([API])
            tells(a.repo, command)
            a.commit(subject="the command")
            assert w.again(PROJECTS_API) == ["root", "core", "projects"]
            assert a.log.count(
                "[full test run] repo: no app is spared a run for origin's "
                f"commits, since nobody can tell what its apps use: {why}"
            ) == 1, a.log


def test_an_app_that_the_answer_does_not_have_runs_after_any_merge():
    with world({"projects": []}) as (w, a):
        w.ran([API], [PROJECTS_API])
        assert w.again("docs/page.md") == ["core"]
        assert "the project does not say what it uses" in a.log
        assert w.kept() == {"projects": 1}


def test_where_the_driver_cannot_tell_what_origin_brought_every_app_runs():
    """A phase worked there whose commits are not on record; and a run that
    began before an app could be left out, whose record has no app left out."""
    def unrecorded(a):
        a.r.state["phases"]["2"] = {"status": "merged", "target": "root"}

    def older(a):
        del a.r.state["by_app"], a.sweep["left_out"]

    for change, why in (
            (unrecorded, "the driver cannot tell what origin brought from what "
             "the slice changed: a phase whose commits are not on record"),
            (older, "the run began on a plugin that left no app out of its "
             "full test run")):
        with world() as (w, a):
            w.ran([API])
            change(a)
            assert w.again("docs/page.md") == EVERY_APP
            assert "no app is spared a run for origin's commits, since " \
                + why in a.log, a.log


# -- what origin brought -------------------------------------------------------

def test_the_slices_own_commits_on_origin_are_nothing_that_it_brought():
    """Delivered, and then others pushed on top of it: before the next push the
    app that the docs changed has the slice's change, and Core none of theirs."""
    with world() as (w, a):
        w.ran([API])
        was = w.head()
        a.commit("apps/projects/NOTES.md", subject="the docs")
        w.push()
        first = w.head()
        far = w.far[str(a.repo)]
        sh(far, "pull", "-q")
        theirs = [pushed(far, path, "theirs\n")
                  for path in ("docs/page.md", "docs/two.md")][-1]
        a.phase("2", "README.md")
        w.take()
        assert slice_commits.brought(a.r, a.repo, was, w.head()) == [
            (first, theirs)]
        assert a.full_run(a.r._full_run_for_push) == ["root", "projects"]
        assert w.kept() == {"core": 1} and a.left_out() == {"repo": ["docs"]}


def test_a_push_out_of_the_checkout_is_the_slices_until_the_run_is_over():
    with world() as (w, a):
        w.ran([API])
        was = w.head()
        slice_commits.leave_base(a.r, a.repo)
        a.commit("docs/new.md", subject="on no record")
        w.push()
        assert slice_commits.brought(a.r, a.repo, was, w.head()) == []
        a.r._pass_repos = {}
        assert slice_commits.brought(a.r, a.repo, was, w.head()) == [
            (was, w.head())]


def test_a_merge_that_brings_both_is_told_apart_or_not_at_all():
    """In a repo that sessions share, the driver's own merge brings origin's.
    One of somebody else's that holds the slice's too tells nothing."""
    with world() as (w, a):
        w.ran([API])
        was = w.head()
        a.phase("2", "README.md")
        a.r._shared = {a.repo}
        w.theirs(PROJECTS_API)
        merge = w.head()
        assert sh(a.repo, "rev-list", "--merges", "--count", "HEAD") == "1"
        w.push()
        assert slice_commits.brought(a.r, a.repo, was, merge) == [
            (sh(a.repo, "rev-parse", "HEAD^"), merge)]
        far = w.far[str(a.repo)]
        sh(far, "reset", "-q", "--hard", "HEAD~1")
        commit_file(far, "docs/apart.md", "theirs\n", "apart")
        sh(far, "pull", "-q", "--no-rebase", "--no-edit")
        sh(far, "push", "-q")
        sh(a.repo, "pull", "-q", "--ff-only")
        try:
            slice_commits.brought(a.r, a.repo, was, w.head())
        except ValueError as e:
            assert "holds commits of the slice's and of others alike" in str(e)
        else:
            raise AssertionError("it was told apart")


def test_origins_change_is_laid_on_a_tree_and_a_conflict_is_like_neither():
    with plain_git(), world() as (_, a):
        base = a.commit("x.txt", text="1\n2\n3\n4\n5\n")
        theirs = a.commit("x.txt", text="one\n2\n3\n4\n5\n")
        sh(a.repo, "reset", "-q", "--hard", base)
        ours = a.commit("x.txt", text="1\n2\n3\n4\nfive\n")
        clash = a.commit("x.txt", text="uno\n2\n3\n4\n5\n")
        both = loop_git.laid(a.repo, base, theirs, f"{ours}^{{tree}}")
        assert sh(a.repo, "show", f"{both}:x.txt") == "one\n2\n3\n4\nfive"
        met = loop_git.laid(a.repo, base, theirs, f"{clash}^{{tree}}")
        assert "<<<<<<<" in sh(a.repo, "show", f"{met}:x.txt")
        try:
            loop_git.laid(a.repo, "0" * 40, theirs, both)
        except ValueError as e:
            assert "merge-tree" in str(e)
        else:
            raise AssertionError("git compared with a commit that is not there")


# -- a component whose files another repo holds ----------------------------------

def client(w, a):
    """A repo `Client` with no manifest, whose files the component
    `core:client` runs over."""
    root = a.sibling("Client", manifest=False)
    w.origin(root)
    real = a.lists["repo"]
    a.lists["repo"] = lambda cwd: {**real(cwd), "core:client": root}
    return root


def test_a_change_there_is_one_of_the_components_app():
    """Of origin's the app runs whole, and any other of the slice's stays. One
    that was left out stays out, at the gate behind it too."""
    with world() as (w, a):
        root = client(w, a)
        assert w.ran([API], [PROJECTS_API]) == ["core", "projects"]
        assert w.again("theirs.txt", root=root) == ["core"]
        assert w.kept() == {"projects": 1}
        assert ("core runs (origin's commits since full test run r1: Client "
                "changed, which holds files of it)") in a.log
        assert w.again("docs/page.md") == []
        assert w.kept() == {"core": 2, "projects": 1}
        assert next(row for row in a.sweep["kept"] if row["app"] == "core")[
            "commits"][str(root)] == w.head(root)
    with world() as (w, a):
        root = client(w, a)
        assert w.ran([PROJECTS_API]) == ["projects"]
        assert w.again("theirs.txt", root=root) == [] and a.r.ran == []
        assert w.kept() == {"projects": 1}
        ran, row = a.gate()
        assert ran == [] and "core" in row["left_out"]
        # where nobody can tell any more, it runs whole as it did before
        # there was such a rule
        tells(a.repo, "exit 1")
        a.commit(subject="the command")
        assert w.again("more.txt", root=root) == ["root", "core", "projects"]
        assert "kept" not in a.sweep and "exited 1" in a.log
    with world() as (w, a):
        root = client(w, a)
        assert w.ran([PROJECTS_API]) == ["projects"]
        # the slice's own change there has it run at the gate
        a.commit("b.txt", root=root)
        ran, _ = a.gate()
        assert {part for _, part, _ in ran} == {*CORE, "core:client"}


def test_the_slices_own_change_there_has_a_spared_app_in_a_run_made_for_a_red():
    """As one of the app's own files has it, and what the slice changed there
    before the app last ran has not."""
    for late, runs in ((True, ["core", "projects"]), (False, ["projects"])):
        with world() as (w, a):
            root = client(w, a)
            a.phase("0", "a.txt", root=root)
            assert w.ran([PROJECTS_API]) == ["core", "projects"]
            a.r.reds = {("repo", "projects:backend", "lint")}
            assert w.again("apps/projects/new.py") == ["projects"]
            assert w.kept() == {"core": 1}
            a.r.reds.clear()
            if late:
                a.phase("2", "b.txt", root=root)
            a.commit("apps/projects/fix.py")
            assert a.full_run() == runs
            assert w.kept() == ({} if late else {"core": 1})
            assert ("core runs (since full test run r2: Client changed, which "
                    "holds files of it)" in a.log) is late


# -- the gates after it ----------------------------------------------------------

def changed_files(a):
    """What the last gate's tests selected by, by component."""
    logs = sorted(a.slice_dir.glob("doc_gate_r*_changed-files.txt"))
    return {path.name.split("_")[3]: path.read_text().split()
            for path in logs}


def test_the_gate_runs_of_a_spared_app_what_it_runs_with_no_merge():
    """The same commands, over the same paths, though origin changed others."""
    ran = {}
    for merge in (False, True):
        with world(more=SELECTS) as (w, a):
            w.ran([API])
            if merge:
                assert w.again(PROJECTS_API, "apps/dependencies.toml") == []
            a.commit("apps/core/backend/api.py", "apps/core/backend/README.md")
            ran[merge] = a.gate()[0], changed_files(a)
            log = (a.slice_dir / "doc_gate_r1.log").read_text()
            assert ("not tested on the merged tree" in log) is merge
    assert ran[True] == ran[False]
    assert ran[True] == (of("core:backend"), {"core:backend": [
        "apps/core/backend/README.md", "apps/core/backend/api.py"]})


def test_a_component_that_runs_from_the_root_is_no_gates_for_origins_file():
    """It takes each file that no app's folder holds, and the slice changed
    none."""
    for paths, runs in (((), []), (("LICENSE",), of(
            "root", "pilot-ui", "core:e2e"))):
        with world() as (w, a):
            real = a.lists["repo"]
            a.lists["repo"] = lambda cwd, real=real: {
                **real(cwd), "core:e2e": Path(cwd)}
            w.ran([API])
            assert w.again("README.md") == [] and w.kept() == {"core": 1}
            if paths:
                a.commit(*paths)
            assert a.gate()[0] == runs


def test_what_comes_in_after_that_run_is_a_change_to_the_gate_as_any():
    """The fixes pass takes origin in and makes no full test run: its gate runs
    the component that changed, and no app for a library alone. A left-out app
    that only origin changed stays out."""
    with world() as (w, a):
        w.ran([API])
        assert w.again("docs/page.md") == [] and w.kept() == {"core": 1}
        w.theirs("apps/core/backend/theirs.py", PROJECTS_API,
                 "libs/pilot-ui/button.ts")
        ran, row = a.gate()
        assert ran == of("core:backend")
        assert row["left_out"] == ["root", "projects", "docs"]
        log = (a.slice_dir / "doc_gate_r1.log").read_text()
        assert ("projects → left out, no green: full test run r2 did not run "
                "it, and only origin changed it since (projects:backend)") in log
        assert ("left out, nothing changed since the full test run: docs; left "
                "out, only origin changed them since the full test run: root, "
                "projects") in a.log


def test_the_fixes_pass_tells_the_slices_change_from_origins():
    """The slice is on origin by then, with others' commits on top. The app that
    its docs changed after the full test run is a gate's, and one that origin
    alone changed is not; what the pass made is no commit of origin's."""
    with world() as (w, a):
        w.ran([API])
        a.commit("apps/projects/NOTES.md", subject="the docs")
        w.push()
        far = w.far[str(a.repo)]
        sh(far, "pull", "-q")
        pushed(far, "apps/projects/theirs.py", "theirs\n")
        pushed(far, "docs/theirs.md", "theirs\n")
        sh(a.repo, "checkout", "-qb", "phase/074-fixes")
        fix = a.commit("libs/pilot-ui/button.ts", subject="B1: the fix")
        sh(a.repo, "fetch", "-q")
        sh(a.repo, "rebase", "-q", "origin/main")
        a.r._pass_repos = {str(a.repo): {
            "base": "main", "branch": "phase/074-fixes", "commits": [
                [fix, "B1"]], "without": sh(a.repo, "rev-parse", "HEAD^")}}
        ran, row = a.gate()
        assert ran == of("root", "pilot-ui", "projects:backend")
        assert row["left_out"] == ["docs"]


def test_the_fixes_pass_takes_what_went_out_after_the_run_for_others():
    """The next slice works in the same checkout and is pushed out of it. What
    it changed is no more this slice's than a push from another clone is. What
    the run left in its base is, on whatever commit it went out, and so is what
    an earlier pass pushed."""
    path = "apps/projects/new.py"

    def elsewhere(w, a):
        w.theirs(path)

    def next_slice(w, a):
        a.commit(path, subject="the next slice's")
        w.push()

    def by_hand(w, a):
        sh(w.far[str(a.repo)], "pull", "-q")
        pushed(w.far[str(a.repo)], "docs/theirs.md", "theirs\n")
        sh(a.repo, "pull", "-q", "--rebase")
        w.push()

    def earlier_pass(w, a):
        was, now = w.head(), a.commit(path, subject="B2: fixed before")
        w.push()
        a.r.state["delivery"] = {"rounds": [{"pass": "fixes", "pushes": [
            {"repo": str(a.repo), "from": was, "commit": now,
             "pushed": True}]}]}

    for after, before, runs in (
            (elsewhere, (), False), (next_slice, (), False),
            (by_hand, (path,), True), (earlier_pass, (), True)):
        with world() as (w, a):
            w.ran([API])
            w.push()
            if before:
                a.commit(*before, subject="on no record")
            slice_commits.leave_base(a.r, a.repo)       # as the run ends
            after(w, a)
            sh(a.repo, "checkout", "-qb", "phase/074-fixes")
            fix = a.commit("libs/pilot-ui/button.ts", subject="B1: the fix")
            a.r._pass_repos = {str(a.repo): {
                "base": "main", "branch": "phase/074-fixes", "commits": [
                    [fix, "B1"]], "without": sh(a.repo, "rev-parse", "HEAD^")}}
            ran, row = a.gate()
            assert ran == of("root", "pilot-ui", *(
                ["projects:backend"] if runs else [])), after.__name__
            assert row["left_out"] == [
                *([] if runs else ["projects"]), "docs"], after.__name__


def test_a_gate_runs_the_app_that_origin_moved_a_change_of_the_slices_into():
    """In a repo that sessions share another one takes origin in, and no full
    test run is made again for that."""
    for path, runs in ((API, ["projects:backend"]),
                       ("apps/core/frontend/App.tsx", [])):
        with world() as (w, a):
            w.ran([API])
            a.r._shared = {a.repo}
            moved(w.far[str(a.repo)], path, "apps/projects/backend/shared")
            sh(a.repo, "pull", "-q", "--no-rebase", "--no-edit")
            a.r._note_origin_come(a.repo, "main")
            assert a.full_run(a.r._full_run_for_push) == []
            ran, row = a.gate()
            assert ("repo", "projects:backend", "test") in ran or not runs
            assert ("projects" in row["left_out"]) is not runs, path
            assert a.r._gate_ran_since(a.repo) == [
                name.partition(":")[0] for name in runs]


def test_a_red_the_wrap_ups_gate_meets_in_a_spared_app_is_on_a_moved_tree():
    """Nothing ran the app's suites on the merged tree, so the full test run is
    made again for it, as for any red on a base that moved."""
    for merged in (False, True):
        with world() as (w, a):
            w.ran([API])
            if merged:
                assert w.again(PROJECTS_API) == []
            a.r.reds = {("repo", "core:backend", "build")}
            sh(a.repo, "checkout", "-qb", "phase/074-wrap-up")
            a.commit("apps/core/backend/fix.py")
            sh(a.repo, "checkout", "-q", "main")
            wu = a.r.state["wrap_up"] = {"gate_runs": 0}
            a.quietly(lambda a=a, wu=wu: a.r._wrap_up_gate(
                wu, a.repo, "phase/074-wrap-up", "main"))
            [red] = wu["base_reds"]
            assert red.get("moved") == ([str(a.repo)] if merged else None)
            a.r._wrap_up_decide(wu, "landed")
            assert a.r._full_run_owed() is merged
            if merged:
                assert a.full_run() == ["core"]
                assert "core runs (red under the wrap-up's gate)" in a.log


def test_a_left_out_app_runs_at_the_gate_where_nobody_can_tell():
    """As it does where the project says nothing."""
    for command, why in ((None, None), ("exit 1", "exited 1")):
        with world() as (w, a):
            tells(a.repo, command)
            a.commit(subject="the key")
            a.r.state["bases"] = {str(a.repo): "main"}
            w.push()
            w.ran([API])
            w.theirs(PROJECTS_API)
            ran, row = a.gate()
            assert ran == of("projects:backend"), command
            assert row["left_out"] == ["root", "docs"]
            assert ("an app that origin changed since the full test run is not "
                    "left out, since nobody can tell" in a.log) is bool(why)
            assert why is None or why in a.log


def test_no_result_from_before_the_merge_is_a_green_of_the_merged_tree():
    """A gate has it as what it is, and is itself no green for it. No bare
    command stands on it, and the run made again takes none."""
    with world() as (w, a):
        w.ran([API])
        w.again(PROJECTS_API)
        tree = a.r._tree_now(a.repo)
        for tail in (False, True):
            assert a.r._earlier_green(a.repo, ["kc", "project", "test"], tree,
                                      tail=tail) is None
        assert a.r._earlier_green(a.repo, component_argv("core:backend"),
                                  tree) is None
        ran, row = a.gate(role="delivery-gate", stem="delivery_gate")
        assert ran == [] and row["outcome"] == "left_out"
        [told] = delivery_told._told_gates(a.r)
        assert told.endswith(
            "delivery_gate_r1.log; not run, and no green: root, projects, "
            "docs, of which the slice changed nothing; not tested on the merged "
            "tree, so no green of it, the last result from before it: "
            "core:backend (lint, build, test), core:frontend (lint, build, "
            "test)")
        assert "reused" not in row and row["kept"] == {
            f"kc project {verb} --project {part}": "sweep r1"
            for verb in VERBS for part in CORE}
        assert not [g for g in a.r.state["gate_greens"] if g["tree"] == tree]
        log = (a.slice_dir / "delivery_gate_r1.log").read_text()
        assert ("$ kc project test --project core:backend → not run: GREEN in "
                "sweep r1, which was before the merge: not tested on the merged "
                "tree") in log


# -- what it is told as ----------------------------------------------------------

def test_a_merge_that_touches_nothing_leaves_a_record_that_says_so():
    with world() as (w, a):
        w.ran([API])
        at = w.head()
        rows = a.sweep["results"]
        assert w.again(PROJECTS_API) == [] and a.r.ran == []
        assert (a.sweep["run"], a.sweep["outcome"], a.sweep["green"],
                a.sweep["results"]) == (2, "left_out", False, [])
        assert a.sweep["commits"] == {str(a.repo): w.head()}
        assert a.sweep["kept"] == [{
            "repo": str(a.repo), "app": "core", "components": CORE, "run": 1,
            "commits": {str(a.repo): at},
            "tree": sh(a.repo, "rev-parse", f"{at}^{{tree}}"),
            "results": rows}]
        assert not a.r._full_run_owed() and a.r._full_run_for_push()
        said = ("not tested on the merged tree: {}core (its results are full "
                f"test run r1's, on {at[:12]})")
        assert f"[full test run] repo: {said.format('')}; left out: root, " \
            "projects, docs" in a.log
        row = a.r.state["history"][-1]
        assert row["kept"] == {str(a.repo): {"core": {"run": 1, "commit": at}}}
        assert row["summary"] == (
            "0 command(s) (left out: repo's root, projects, docs) "
            f"({said.format(chr(114) + 'epo' + chr(39) + 's ')})")
        assert [r["sweep"] for r in a.r.state["test_origin"]] == [2]


def test_every_dispatch_has_such_an_app_as_not_tested():
    """Beside one that ran, whose green is no word on it."""
    for path, stance in ((PROJECTS_API, SWEEP_STANCE_KEPT),
                         ("apps/projects/new.py", None)):
        with world() as (w, a):
            w.ran(*([[API]] if stance else [[API], [PROJECTS_API]]))
            at = w.head()[:12]
            w.again(path)
            block = a.r._sweep_block(a.sweep, SWEEP_STANCE_REVIEW_GREEN)
            assert (f"  - core → NOT TESTED on this commit. The last full test "
                    f"run of it is r1, on {at}:\n    - core:backend lint → "
                    "GREEN") in block
            assert block.endswith(SWEEP_KEPT_NOTE)
            assert SWEEP_LEFT_OUT_NOTE in block
            if stance:
                assert stance in block and "is GREEN" not in block
            else:
                assert "Every row that ran on the commits above is GREEN" \
                    in block
            assert not a.r._ran_whole()
            [line] = a.r._test_origin_line(1).splitlines()[:1] or [""]
            told = flat(a.r._test_origin_line(1))
            assert "made the gate sweep below again on the result, but for " \
                "the apps it marks NOT TESTED there" in told, line


def test_the_dashboard_counts_no_test_run_of_it():
    """In a run made again in some repos, and in one made in every repo, which
    has no `since`."""
    for dropped in (False, True):
        with world() as (w, a):
            w.ran([API], [PROJECTS_API])
            for row in a.sweep["results"]:
                if row["verb"] == "test":
                    row["test_counts"] = [{
                        "repo": "repo", "component": row["component"],
                        "tests": 3, "passed": True}]
            w.again("apps/projects/new.py")
            if dropped:
                a.r._drop_sweep()
                a.full_run()
            assert ("since" in a.sweep) is not dropped
            for row in a.sweep["results"]:
                if row["verb"] == "test":
                    row["test_counts"] = [{
                        "repo": "repo", "component": row["component"],
                        "tests": 3, "passed": True}]
            record = labeller_index._reduce_sweep(
                json.loads(json.dumps(a.sweep)))
            assert {run["suite"] for run in labeller_units._sweep_runs(
                record, "run|sweep|2", 0, 1)} <= {"repo/projects:backend/test"}


def test_a_red_of_an_earlier_run_is_no_selections_red_of_this_one():
    config = "\n[phase_gate]\nselection = true\n"
    with world(more=config) as (w, a):
        a.plan(rulings=["gate core:backend — none — flaky"])
        a.r.reds = {("repo", "core:frontend", "test")}
        w.ran([API])
        assert [red["sweep"] for red in a.r.state["selection_reds"]] == [1]
        [row] = [row for row in a.sweep["results"] if row["outcome"] == "red"]
        a.r.state["noted_reds"] = [{
            "repo": row["repo"], "component": row["component"], "sweep": 1,
            "head": w.head(), "entry": None, "logs": [row["log"]]}]
        assert w.again(PROJECTS_API) == []
        assert [red["sweep"] for red in a.r.state["selection_reds"]] == [1]
        assert red_run.full_run_notes(a.r.state)[0]["sweep"] == 1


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
