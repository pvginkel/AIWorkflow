"""Tests for rebase_gate — what the acceptance session gates after a rebase of its own: the slice's
apps that what came in touches, each component whose files differ where the project says nothing,
both where its answer cannot be had, and a component whose files the rebased repository holds.

Git is real, and so is the project's command. kc's list is made up. What the session's dispatch
gives this command is test_run_rebase_gate.py's.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_rebase_gate.py` or via pytest.
"""

import contextlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app_changes  # noqa: E402
import kc_environment  # noqa: E402
import rebase_gate  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_apps import FILES  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_gate import apps_components, split_components  # noqa: E402
from testkit_git import edit, plain_git, sh  # noqa: E402
from testkit_project_command import a_folder  # noqa: E402

UI, CHAT = "libs/pilot-ui", "apps/core/libs/chat"
USES = {"root": [], "core": [UI], "projects": [CHAT, UI], "docs": []}
API, PROJECTS_API = "apps/core/backend/api.py", "apps/projects/backend/api.py"
CORE = ["core:backend", "core:frontend"]
PROJECTS = ["projects:backend"]
SLICES = [*CORE, *PROJECTS]
DIFFER = "its files differ between the two heads"
ITS_OWN = "a file of its own changed"
NOTHING = "Nothing is to be gated for what came in."


def printing(answer):
    return f"echo '{json.dumps(answer)}'"


class World:
    """The repository `repo` with the apps of `apps_components`, whose project
    says what they use by `command`, and those that `beside` puts next to
    it."""

    def __init__(self, tmp, command, lists=apps_components):
        self.tmp, self.lists = tmp, {}
        self.repo = self.beside("App", lists, command, FILES)

    def beside(self, name, lists=None, command=None, files=("a.txt",)):
        root = self.tmp / name
        for rel in files:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text("one\n")
        if lists:
            self.lists[root] = lists
            (root / ".kubecoder").mkdir()
            (root / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
        self.says(root, command)
        sh(root, "init", "-q", "-b", "main")
        sh(root, "add", "-A")
        sh(root, "commit", "-qm", "init")
        return root

    @staticmethod
    def says(root, command):
        (root / ".aiworkflowrc").write_text(
            f"[apps]\nlibraries = {json.dumps(command)}\n" if command else "")

    def rebased(self, *paths, root=None):
        """The slice's commit in `root` rebased onto others' changes of
        `paths`: the head before that."""
        root = root or self.repo
        fork = sh(root, "rev-parse", "HEAD")
        work = root / API
        edit(root, API, (work.read_text() if work.exists() else "")
             + "the slice's\n")
        before = sh(root, "rev-parse", "HEAD")
        sh(root, "checkout", "-q", "--detach", fork)
        for path in paths:
            edit(root, path, "theirs\n" if path != ".aiworkflowrc"
                 else (root / path).read_text() + "# theirs\n")
        theirs = sh(root, "rev-parse", "HEAD")
        sh(root, "checkout", "-q", "main")
        sh(root, "rebase", "-q", theirs)
        return before

    def asks(self, before, *slices, root=None, beside=()):
        """The command's answer: what it names in each repository, by the
        repository's name, as (the apps that are gated whole, the components
        by themselves, the apps that are spared)."""
        _, _, repos = rebase_gate.owed(root or self.repo, before, slices,
                                       beside)
        return {each.apps.root.name: (each.whole, each.alone, each.spared)
                for each in repos}

    def prints(self, *argv):
        """The command as a session runs it: (its exit, what it prints)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = rebase_gate.main([str(arg) for arg in argv])
        return code, out.getvalue() or err.getvalue()


@contextlib.contextmanager
def world(answer=USES, command=None, **kw):
    """A `World`, git real and what kc lists its own."""
    with a_folder() as tmp, plain_git():
        w = World(tmp, command or (printing(answer) if answer is not None
                                   else None), **kw)
        with patched(kc_environment, load_project_dirs=lambda cwd: w.lists[
                Path(cwd)](cwd)):
            yield w


# -- a project that says what its apps use -------------------------------------

def test_the_slices_apps_that_what_came_in_touches_are_gated_whole():
    """For a file of its own and for a library it uses, the root's or Core's,
    which has no other app of the slice's gated, nor one that is none of the
    slice's."""
    for path, whole, spared in (
            ("apps/core/frontend/App.tsx", {"core": ITS_OWN}, ["projects"]),
            (PROJECTS_API, {"projects": ITS_OWN}, ["core"]),
            (f"{UI}/button.ts", dict.fromkeys(
                ("core", "projects"), f"it uses {UI}, which changed"), []),
            ("docs/page.md", {}, ["core", "projects"]),
            (".kubecoder/project.yaml", {}, ["core", "projects"])):
        with world() as w:
            assert w.asks(w.rebased(path), *SLICES) == {
                "App": (whole, {}, spared)}, path
    with world() as w:
        assert w.asks(w.rebased(f"{CHAT}/chat.ts"), *PROJECTS) == {"App": (
            {"projects": f"it uses {CHAT}, which changed"}, {}, [])}


def test_the_slices_own_change_is_no_reason():
    """Core has the slice's commit, before and after the rebase alike."""
    with world() as w:
        before = w.rebased("docs/page.md")
        assert "the slice's" in (w.repo / API).read_text()
        assert w.asks(before, *CORE)["App"] == ({}, {}, ["core"])


def test_what_a_rebase_itself_changed_of_an_app_has_it_gated():
    """A conflict resolved, a migration renumbered: neither head's tests ran
    on it."""
    with world() as w:
        before = w.rebased("docs/page.md")
        edit(w.repo, "apps/core/backend/0002_more.py", "renumbered\n")
        assert w.asks(before, *SLICES)["App"] == (
            {"core": ITS_OWN}, {}, ["projects"])


def test_an_app_with_other_components_than_were_tested_is_gated_whole():
    """One that came in with the manifest, and one that is gone from it. An app
    that is gone whole is said to be."""
    with world() as w:
        before = w.rebased(".kubecoder/project.yaml")
        assert w.asks(before, *CORE, *PROJECTS, "projects:worker")["App"] == (
            {"projects": "it has other components by now than were tested"},
            {}, ["core"])
        assert w.asks(before, "core:backend")["App"][0].keys() == {"core"}
        code, said = w.prints(w.repo, "--before", before, "--slice", *CORE,
                              "films:app")
        assert code == 0 and f"No more in {w.repo}: films." in said


def test_an_app_that_the_answer_does_not_have_is_gated_after_any_rebase():
    with world(answer={"core": []}) as w:
        assert w.asks(w.rebased("docs/page.md"), *SLICES)["App"] == (
            {"projects": "the project does not say what it uses"}, {}, ["core"])


def test_the_key_is_the_rebased_trees_own():
    """One that came in counts at once."""
    with world(answer=None) as w:
        fork = sh(w.repo, "rev-parse", "HEAD")
        edit(w.repo, API, "the slice's\n")
        before = sh(w.repo, "rev-parse", "HEAD")
        sh(w.repo, "checkout", "-q", "--detach", fork)
        w.says(w.repo, printing(USES))
        edit(w.repo, f"{UI}/button.ts", "theirs\n")
        theirs = sh(w.repo, "rev-parse", "HEAD")
        sh(w.repo, "checkout", "-q", "main")
        sh(w.repo, "rebase", "-q", theirs)
        assert w.asks(before, *CORE)["App"] == (
            {"core": f"it uses {UI}, which changed"}, {}, [])


# -- an app that the full test run did not run and a gate did ------------------

UNTOUCHED = "nothing that came in is a file of it or of a library it uses"


def test_an_app_that_a_gate_ran_is_named_beside_the_gate_and_never_in_it():
    """With what of it came in, or that nothing did."""
    for path, core, projects in (
            (PROJECTS_API, None, ITS_OWN),
            (f"{UI}/button.ts", *[f"it uses {UI}, which changed"] * 2),
            ("docs/page.md", None, UNTOUCHED)):
        with world() as w:
            before = w.rebased(path)
            _, _, [here] = rebase_gate.owed(
                w.repo, before, CORE, ran=[(w.repo, ["projects"])])
            assert here.whole == ({"core": core} if core else {}), path
            assert here.gate_ran == {"projects": projects}
            assert here.spared == ([] if core else ["core"])
            assert here.alone == {} and here.gone == []


def test_where_the_answer_cannot_be_had_it_is_named_for_what_is_not_gated():
    """Each component whose files differ is gated then, one of such an app's
    too. An app of which every one is, is not told of as not tested."""
    with world(command="exit 1") as w:
        before = w.rebased("apps/core/docs/page.md", PROJECTS_API)
        code, said = w.prints(
            w.repo, "--before", before, "--slice", *CORE,
            "--gate-ran", w.repo, "projects", "docs")
        assert code == 0 and (
            f"Gate, in {w.repo}:\n- core, whole (core:backend, core:frontend): "
            f"it may use what came in\n- projects:backend: {DIFFER}\n"
            f"- docs:core: {DIFFER}\n") in said, said
        assert "ran them since:\n- docs (docs:root): it may use what came in\n" \
            in said, said
        assert "- projects (" not in said


def test_where_the_project_says_nothing_it_is_named_no_more_than_a_spared_one():
    with world(answer=None) as w:
        code, said = w.prints(
            w.repo, "--before", w.rebased(PROJECTS_API), "--slice", *CORE,
            "--gate-ran", w.repo, "projects", "docs")
        assert code == 0 and said.splitlines()[1:] == [
            f"Gate, in {w.repo}:", f"- projects:backend: {DIFFER}"]


def test_one_that_is_gone_with_the_rebase_is_said_to_be():
    with world() as w:
        code, said = w.prints(
            w.repo, "--before", w.rebased("docs/page.md"), "--gate-ran",
            w.repo, "films")
        assert code == 0 and said.splitlines()[1:] == [
            f"No more in {w.repo}: films.", NOTHING]


# -- a project that says nothing -----------------------------------------------

def test_with_no_key_each_component_whose_files_differ_is_gated():
    """As a gate maps a diff, whosever app it is, and none for a library that
    it uses."""
    for paths, alone in (
            ((PROJECTS_API,), PROJECTS),
            ((f"{UI}/button.ts", "apps/core/frontend/App.tsx"),
             ["pilot-ui", "core:frontend"]),
            ((f"{CHAT}/chat.ts",), CORE),
            (("README.md",), ["root"])):
        with world(answer=None) as w:
            assert w.asks(w.rebased(*paths), *CORE) == {"App": (
                {}, dict.fromkeys(alone, DIFFER), [])}, paths


def test_a_repo_of_one_app_goes_by_its_diff_whatever_the_project_says():
    with world(command="exit 1", lists=split_components) as w:
        before = w.rebased("backend/api.py")
        assert w.asks(before, "backend", "frontend", "root") == {
            "App": ({}, {"backend": DIFFER}, [])}


def test_a_component_that_names_its_files_is_gated_for_one_of_them():
    with world(answer=None) as w:
        w.lists[w.repo] = lambda cwd: {**apps_components(cwd),
                                       "e2e:suite": Path(cwd)}
        with open(w.repo / ".aiworkflowrc", "a") as rc:
            rc.write('[[component_paths]]\ncomponent = "e2e:suite"\n'
                     'paths = ["apps/*/frontend/**"]\n')
        sh(w.repo, "commit", "-qam", "the suite's files")
        before = w.rebased("apps/core/frontend/App.tsx")
        assert list(w.asks(before)["App"][1]) == ["core:frontend", "e2e:suite"]
        before = w.rebased("README.md")
        assert list(w.asks(before)["App"][1]) == ["root"]


# -- an answer that cannot be had ----------------------------------------------

def test_without_an_answer_every_app_of_the_slices_is_gated_and_what_differs():
    for command, why in (
            ("echo no manifest >&2; exit 3", "exited 3: no manifest"),
            ("echo core", "printed something else than one JSON object"),
            (printing({"core": ["libs/pilot-iu"]}),
             "names `libs/pilot-iu` for core"),
            (printing({}) + "; sleep 50", "still ran after")):
        with world(command=command) as w, patched(
                app_changes, ANSWER_S=0.5 if "sleep" in command else 60):
            before = w.rebased("docs/page.md", "apps/core/docs/page.md")
            assert w.asks(before, *CORE)["App"] == (
                {"core": "it may use what came in"},
                {"docs:core": DIFFER, "docs:root": DIFFER}, []), command
            code, said = w.prints(w.repo, "--before", before, "--slice", *CORE)
            assert code == 0 and (
                f"No app of the slice's is spared in {w.repo}, since nobody "
                "can tell what the apps there use: ") in said
            assert why in said, said
    with world() as w:      # a file that does not load
        edit(w.repo, ".aiworkflowrc", "nonsense = 1\n")
        before = w.rebased(API.replace("api", "more"))
        whole, alone, _ = w.asks(before, *PROJECTS)["App"]
        assert list(whole) == ["projects"] and list(alone) == ["core:backend"]


# -- a component whose files the rebased repository holds -----------------------

def server(w, command, name="Server"):
    """A repository whose app `client` has a component of which `Client`, that
    has no manifest, holds the files, beside another of its own and an app
    `api`."""
    client = w.tmp / "Client"
    if not client.exists():
        w.beside("Client")
    return client, w.beside(name, lambda cwd: {
        "root": Path(cwd), "api:app": Path(cwd) / "api",
        "client:e2e": Path(cwd) / "e2e", "client:web": client}, command)


WEB = ["client:e2e", "client:web"]


def test_a_component_that_another_repo_lists_is_gated_for_the_one_with_its_files():
    """With its whole app where that is one of the slice's and the project says
    what its apps use, and never as an app that only this change is of. By
    itself where it says nothing."""
    came, held = ("Client changed, which holds files of it",
                  "Client changed, which holds its files")
    says = printing({"root": [], "api": [], "client": []})
    for command, mine, answer in (
            (says, WEB, ({"client": came}, {}, [])),
            (says, [], ({}, {}, [])),
            (None, WEB, ({}, {"client:web": held}, [])),
            (None, [], ({}, {"client:web": held}, [])),
            ("exit 1", WEB, ({"client": "it may use what came in"}, {}, [])),
            ("exit 1", [], ({}, {"client:web": held}, []))):
        with world() as w:
            client, at = server(w, command)
            before = w.rebased("theirs.txt", root=client)
            assert w.asks(before, root=client, beside=[(at, mine)]) == {
                "Client": ({}, {}, []), "Server": answer}, (command, mine)


def test_an_app_there_that_a_gate_ran_is_named_with_the_rebased_repo():
    """The repository that lists it is asked about for what this one holds of
    it."""
    with world() as w:
        client, at = server(w, printing({"root": [], "api": [], "client": []}))
        before = w.rebased("theirs.txt", root=client)
        code, said = w.prints(client, "--before", before, "--beside", at,
                              "--gate-ran", at, "client")
        assert code == 0 and (
            f"in {at}. The slice's full test run ran none of these, and a gate "
            "of the driver's ran them since:\n- client (client:e2e, client:web): "
            f"Client changed, which holds files of it\n{NOTHING}\n") in said


def test_one_whose_files_another_repo_holds_is_none_of_this_ones():
    with world() as w:
        _, at = server(w, None)
        w.beside("Other")
        before = w.rebased("theirs.txt", root=w.tmp / "Other")
        assert w.asks(before, root=w.tmp / "Other", beside=[(at, WEB)]) == {
            "Other": ({}, {}, []), "Server": ({}, {}, [])}


# -- the command ---------------------------------------------------------------

def test_the_command_says_what_to_gate_where_and_why():
    with world() as w:
        client, at = server(w, printing({"root": [], "api": [], "client": []}))
        before = w.rebased("apps/core/frontend/App.tsx")
        after = sh(w.repo, "rev-parse", "HEAD")
        assert w.prints(w.repo, "--before", before, "--slice", *SLICES) == (0, (
            f"From {before[:12]} to {after[:12]}:\n"
            f"Gate, in {w.repo}:\n"
            f"- core, whole (core:backend, core:frontend): {ITS_OWN}\n"
            f"Spared, in {w.repo}: projects. Nothing that came in is a file of "
            "theirs or of a library they use. Not tested on this head.\n"
            "An app that is gated whole has `kc project lint`, `build` and "
            "`test` run for each of its components.\n"))
        code, said = w.prints(
            client, "--before", w.rebased("theirs.txt", root=client),
            "--beside", at, *WEB)
        assert code == 0 and (
            f"Gate, in {at}:\n- client, whole (client:e2e, client:web): Client "
            "changed, which holds files of it\n") in said and "Spared" not in said


def test_a_repo_in_which_nothing_is_to_be_gated_is_answered_as_that():
    with world() as w:
        bare = w.beside("Bare")
        code, said = w.prints(bare, "--before", w.rebased("b.txt", root=bare))
        assert code == 0 and said.splitlines()[1:] == [NOTHING]
        code, said = w.prints(w.repo, "--before", w.rebased("docs/page.md"),
                              "--slice", *CORE)
        assert code == 0 and "Spared, in" in said and said.endswith(
            NOTHING + "\n") and "Gate, in" not in said


def test_a_head_that_tells_nothing_is_refused():
    """The one that is there now, which would spare every app, and one that git
    does not know. So is a manifest that kc cannot read."""
    with world() as w:
        w.rebased(PROJECTS_API)
        for head, why in (("HEAD", "Ask once the rebase is made"),
                          ("0" * 40, "failed in")):
            code, said = w.prints(w.repo, "--before", head, "--slice", *CORE)
            assert code == 2 and said.startswith("Error: ") and why in said

        def broken(cwd):
            raise Bailout("protocol_failure", details="kc cannot list them")

        w.lists[w.repo] = broken
        assert w.prints(w.repo, "--before", "HEAD~1") == (
            2, "Error: kc cannot list them\n")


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
