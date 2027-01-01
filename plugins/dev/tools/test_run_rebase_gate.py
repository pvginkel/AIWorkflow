"""Tests for run_rebase_gate — what the acceptance session's dispatch gives it for a rebase of its
own: for each repo that it may push the command that names what to gate, with the slice's apps
there, and beside it no text that says otherwise. What that command answers is
test_rebase_gate.py's.

Git is real, and kc's process is scripted (testkit_apps.py).

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_rebase_gate.py` or via pytest.
"""

import contextlib
import io
import re
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rebase_gate  # noqa: E402
from kc_environment import MANIFEST_REL  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from plugin_install import TOOLS_DIR  # noqa: E402
from sweep_prompts import (  # noqa: E402
    SWEEP_KEPT_NOTE,
    SWEEP_LEFT_OUT_NOTE,
    SWEEP_REBASE_NOTE,
    SWEEP_STANCE_REVIEW_GREEN,
    SWEEP_STANCE_TEST_GREEN,
)
from testkit_apps import EVERY_APP, VERBS, apps  # noqa: E402
from testkit_apps_run import USES, manifest, says, trial  # noqa: E402
from testkit_gate import apps_components  # noqa: E402
from testkit_git import moved, pushed, sh, with_origin  # noqa: E402
from testkit_loop import V, agent_prompt  # noqa: E402
from testkit_project_command import fence  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    flat,
    load_state,
    phase_section,
    rc,
)

API, PROJECTS_API = "apps/core/backend/api.py", "apps/projects/backend/api.py"
FILMS, MANIFEST = "apps/films/app.py", str(MANIFEST_REL)
# an app that is not there yet as the full test run is made
WITH_FILMS = says({**USES, "films": ["libs/pilot-ui"]})
CORE = ["core:backend", "core:frontend"]
HEAD = "<the head before the rebase>"
SINCE = "a gate of the driver's after the full test run"
BY_HAND = "## Push order\n\n- by hand — the stage's first deploy\n\n## Phases\n"


@contextlib.contextmanager
def world(config=""):
    with apps(config=rc(take_origin=True) + config) as a, fence(a.tmp):
        yield a


def listed(*names):
    """A manifest that has the components `names` beside those of
    `apps_components`, each in its app's folder."""
    return "projects:\n" + "".join(
        f'  "{name}": {{cwd: apps/{name.partition(":")[0]}}}\n'
        for name in names)


def by_manifest(cwd):
    """kc's list of the repo at `cwd` by the manifest there (`listed`)."""
    return {**apps_components(cwd), **{
        name: Path(cwd) / at for name, at in re.findall(
            r'"(\S+)": {cwd: (\S+)}', (Path(cwd) / MANIFEST).read_text())}}


def rows(a):
    """The dispatch's rows, by the repo's name: (the slice's components there,
    the other repos with theirs, what it says of the run that tested them
    last), and behind those, where it gives any, the apps that a gate alone
    ran, by their repo."""
    out = {}
    for line in a.r._rebase_gate_block().splitlines():
        if not line.startswith("  - "):
            continue
        root, _, rest = line.removeprefix("  - ").partition(": `")
        command, _, last = rest.partition("`")
        opening = f"python3 {TOOLS_DIR / 'rebase_gate.py'} {root} --before {HEAD}"
        assert command.startswith(opening), line
        given = {"slice": {}, "beside": {}, "gate-ran": {}, "without": {}}
        for each in " ".join(shlex.split(
                command.removeprefix(opening))).split("--")[1:]:
            flag, *words = each.split()
            if flag == "slice":
                words = [root, *words]
            given[flag][Path(words[0]).name] = words[1:]
        name = Path(root).name
        out[name] = (given["slice"].get(name, []), given["beside"],
                     last.removeprefix(". Tested last: "),
                     *filter(None, [given["gate-ran"]]))
    return out


def answers(command, before):
    """What the dispatch's `command` prints, asked with the head `before`."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = rebase_gate.main(
            shlex.split(command.replace(HEAD, before))[2:])
    assert code == 0
    return out.getvalue()


def command_of(a, root):
    """The dispatch's command for the repo at `root`."""
    [command] = [line.split("`")[1]
                 for line in a.r._rebase_gate_block().splitlines()
                 if line.startswith(f"  - {root}: ")]
    return command


def after(a, root, *paths):
    """What the dispatch's command for the repo at `root` prints once changes of
    `paths` came in there."""
    command = command_of(a, root)
    before = sh(root, "rev-parse", "HEAD")
    a.commit(*paths, root=root)
    sh(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return answers(command, before)


def books(cwd):
    return {name: Path(cwd) / name.partition(":")[0]
            for name in ("books:app", "films:app", "music:app")}


# -- the slice's apps in a repo ------------------------------------------------

def test_the_slices_apps_are_those_of_its_full_test_run():
    """One that a merge of the driver's left as it was is one of them, with the
    run that its results are of, and one that was left out is none."""
    with world(says()) as a:
        far = with_origin(a.tmp, a.repo)
        a.r.state["base_seen"] = {}
        a.phase("1", API)
        a.phase("2", PROJECTS_API)
        assert a.full_run() == ["core", "projects"]
        assert rows(a) == {"repo": (
            [*CORE, "projects:backend"], {},
            "core, projects in full test run r1")}
        pushed(far, "apps/projects/new.py", "theirs\n")
        sh(a.repo, "fetch", "-q")
        assert a.quietly(a.r._take_test_origin)
        assert a.full_run(a.r._full_run_for_push) == ["projects"]
        assert rows(a) == {"repo": (
            ["projects:backend", *CORE], {},
            "projects in full test run r2 and core in full test run r1")}


def test_an_app_that_the_run_left_out_is_none_of_them():
    """Nor once the slice changes it. It is given beside them then, with the
    gate before the push, which has run it whole."""
    with world(says()) as a:
        assert a.full_run() == []
        assert a.left_out() == {"repo": EVERY_APP}
        assert rows(a) == {"repo": ([], {}, "")}
        a.phase("1", "docs/page.md")
        assert rows(a) == {"repo": ([], {}, f"docs in {SINCE}",
                                    {"repo": ["docs"]})}
    with world(says()) as a:
        a.phase("1", API)
        a.full_run()
        a.commit(PROJECTS_API)
        a.gate(role="delivery-gate", stem="delivery_gate")
        assert rows(a) == {"repo": (
            CORE, {}, f"core in full test run r1 and projects in {SINCE}, which "
            "the log of the one before the push names, "
            f"{a.slice_dir / 'delivery_gate_r1.log'}",
            {"repo": ["projects"]})}


def test_a_left_out_app_that_a_gate_ran_is_named_and_not_gated():
    """Whether what came in touches it or not, and no word that it is spared
    the gate for having nothing to do with that."""
    for path, whole, said in (
            (PROJECTS_API, None, "a file of its own changed"),
            ("apps/core/libs/chat/chat.ts", "a file of its own changed",
             "it uses apps/core/libs/chat, which changed"),
            ("docs/page.md", None, "nothing that came in is a file of it or of "
                                   "a library it uses")):
        with world(says()) as a:
            a.phase("1", API)
            assert a.full_run() == ["core"]
            a.commit(PROJECTS_API)
            answer = after(a, a.repo, path)
            assert (f"in {a.repo}. The slice's full test run ran none of "
                    "these, and "
                    "a gate of the driver's ran them since:\n"
                    f"- projects (projects:backend): {said}\n") in answer
            assert ("- core, whole" in answer) is bool(whole), answer
            assert ("Nothing is to be gated" in answer) is not whole
            assert (f"Spared, in {a.repo}: core. " in answer) is not whole
            assert "projects, whole" not in answer


def test_one_that_only_origin_changed_is_not_given():
    """What the session itself took in and pushed is origin's too, in the round
    after it. Where the project's answer cannot be had the gate runs such an
    app, and so it is given."""
    for more, ran in ((says(), ["docs"]),
                      ('\n[apps]\nlibraries = "exit 1"\n',
                       ["projects", "docs"])):
        with world(more) as a:
            far = with_origin(a.tmp, a.repo)
            a.phase("1", API)
            assert a.full_run() == ["core"]
            a.commit("docs/page.md", subject="the docs")
            pushed(far, PROJECTS_API, "theirs\n")
            sh(a.repo, "fetch", "-q")
            sh(a.repo, "rebase", "-q", "origin/main")
            sh(a.repo, "push", "-q", "origin", "main")
            assert rows(a)["repo"][3:] == ({"repo": ran},), more


def test_an_app_that_the_slice_added_after_the_run_is_named_and_not_gated():
    """Whether what came in touches it or not. That run did not leave it out,
    and nothing says that it did. The root's, which has the manifest, it did
    leave out."""
    for path, whole, said in (
            (FILMS, False, "a file of its own changed"),
            ("libs/pilot-ui/button.ts", True,
             "it uses libs/pilot-ui, which changed"),
            ("docs/page.md", False, "nothing that came in is a file of it or "
                                    "of a library it uses")):
        with world(WITH_FILMS) as a:
            a.lists["repo"] = by_manifest
            a.phase("1", API)
            assert a.full_run() == ["core"]
            assert rows(a) == {"repo": (CORE, {}, "core in full test run r1")}
            a.commit(MANIFEST, text=listed("films:app"))
            a.commit(FILMS)
            ran, _ = a.gate(role="delivery-gate", stem="delivery_gate")
            assert {("repo", "films:app", verb) for verb in VERBS} <= {*ran}
            assert rows(a) == {"repo": (
                CORE, {}, f"core in full test run r1 and root, films in "
                f"{SINCE}, which the log of the one before the push names, "
                f"{a.slice_dir / 'delivery_gate_r1.log'}",
                {"repo": ["root", "films"]})}
            answer = after(a, a.repo, path)
            its = answer.partition(
                "Not gated for what came in, and not tested on this head, in "
                f"{a.repo}. The slice's full test run ran none of these, and a "
                "gate of the driver's ran them since:\n- root (")[2]
            assert f"\n- films (films:app): {said}\n" in its, answer
            assert ("- core, whole" in answer) is whole
            assert ("Nothing is to be gated" in answer) is not whole
            assert "films, whole" not in answer and "left out" not in answer


def test_an_app_that_origin_alone_added_is_none_of_the_slices():
    """What the session took in earlier and pushed. The slice's own beside it
    is given: one that it added, by its files or by the manifest alone, and one
    of origin's that it then changed."""
    def of_the_slice(a, wrote=(), more=(), lists=by_manifest):
        """What is given once origin has brought `music`, and the slice a
        change of the files `wrote` and an app for each of `more`."""
        a.lists["repo"] = lists
        far = with_origin(a.tmp, a.repo)
        a.phase("1", API)
        assert a.full_run() == ["core"]
        pushed(far, MANIFEST, listed("music:app"))
        pushed(far, "apps/music/app.py", "theirs\n")
        sh(a.repo, "fetch", "-q")
        sh(a.repo, "rebase", "-q", "origin/main")
        sh(a.repo, "push", "-q", "origin", "main")
        if more:
            a.commit(MANIFEST, text=listed("music:app", *more))
        a.commit(*wrote)
        return [app for given in rows(a)["repo"][3:] for app in given["repo"]]

    for wrote, more, given in (
            ((), (), []), ((FILMS,), ("films:app",), ["root", "films"]),
            ((), ("films:app",), ["root", "films"]),
            (("apps/music/ours.py",), (), ["music"])):
        with world(says()) as a:
            assert of_the_slice(a, wrote, more) == given, (wrote, more)
            assert "[apps]" not in a.log
    with world(says()) as a:
        def there_alone(cwd):
            if Path(cwd).resolve() != a.repo:
                raise Bailout("protocol_failure", details="kc cannot list it")
            return by_manifest(cwd)
        assert of_the_slice(a, lists=there_alone) == ["music"]
        assert ("[apps] repo: every app that came after full test run r1 "
                "counts as the slice's, since the driver cannot tell what "
                "origin brought: kc cannot list it") in a.log


def test_an_app_that_origin_moved_a_change_of_the_slices_into_is_given():
    """In a repo that sessions share, where another one took that in: no full
    test run is made again for it, and the gate has the app. `films` came into
    being with the move, and `projects` was left out."""
    for to, app in (("apps/films/README.md", "films"),
                    ("apps/projects/backend/README.md", "projects")):
        for path in ("README.md", "docs/page.md"):
            with world(WITH_FILMS) as a:
                a.lists["repo"] = by_manifest
                far = with_origin(a.tmp, a.repo)
                a.phase("1", API, "README.md")
                assert a.full_run() == ["root", "core"]
                a.r._shared = {a.repo}
                moved(far, path, to, **{MANIFEST: listed("films:app")})
                sh(a.repo, "pull", "-q", "--no-rebase", "--no-edit")
                assert a.full_run(a.r._full_run_for_push) == []
                ran, _ = a.gate()
                mine = path == "README.md"
                assert (app in {part.partition(":")[0] for _, part, _ in ran}
                        ) is (mine or app == "films")
                assert rows(a)["repo"][3:] == (
                    ({"repo": [app]},) if mine else ()), (to, path)


def test_the_command_has_what_stood_there_but_for_the_slices_change():
    """For each repo of the run that the slice changed, whichever is asked
    about, and with what origin brought since. Where the driver cannot tell
    what the slice changed there it has none, and the log says so."""
    def given(a, root):
        words = shlex.split(command_of(a, root))
        return {Path(words[at + 1]).name: tuple(words[at + 2:at + 4])
                for at, word in enumerate(words) if word == "--without"}

    def now(root):
        return sh(root, "rev-parse", "HEAD^{tree}")

    with world(says()) as a:
        far = with_origin(a.tmp, a.repo)
        sib, other = (a.sibling(name, lists=books)
                      for name in ("Library", "Other"))
        pushed(far, PROJECTS_API, "theirs\n")
        without = {"repo": sh(far, "rev-parse", "HEAD^{tree}"),
                   "Library": now(sib)}
        a.phase("1", API)
        a.phase("2", "books/a.py", root=sib, target="../Library")
        a.full_run()
        sh(a.repo, "fetch", "-q")
        sh(a.repo, "rebase", "-q", "origin/main")
        for root in (a.repo, sib, other):
            assert given(a, root) == {
                at.name: (without[at.name], sh(at, "rev-parse", "HEAD"))
                for at in (a.repo, sib)}
        assert "[acceptance]" not in a.log
        a.r.state["phases"]["2"].pop("landed")
        assert given(a, a.repo).keys() == {"repo"}
        assert ("[acceptance] Library: an app that others move a change of the "
                "slice's into is named after a rebase of the session's only "
                "where the change is not on origin before it, since") in a.log


def test_a_change_that_went_out_before_others_moved_it_is_named_where_it_is():
    """In a round after the one that pushed it: the session's rebase takes the
    move in, and what the session itself pushes is another commit."""
    with world(says()) as a:
        far = with_origin(a.tmp, a.repo)
        a.phase("1", API)
        assert a.full_run() == ["core"]
        sh(a.repo, "push", "-q", "origin", "main")
        command = command_of(a, a.repo)
        sh(far, "pull", "-q", "--ff-only")
        moved(far, API, "apps/projects/backend/shared.py")
        before = a.commit("apps/core/late.py")
        sh(a.repo, "fetch", "-q")
        sh(a.repo, "rebase", "-q", "origin/main")
        for pushes in (False, True):
            if pushes:
                sh(a.repo, "push", "-q", "origin", "main")
            assert ("though a change of the slice's is in these by now:\n"
                    "- projects (projects:backend): a file of its own changed\n"
                    ) in answers(command, before), pushes


def test_every_left_out_app_is_given_where_the_driver_cannot_tell():
    """A gate leaves none out then."""
    with world(says()) as a:
        a.phase("1", API)
        a.full_run()
        assert rows(a) == {"repo": (CORE, {}, "core in full test run r1")}
        del a.sweep["trees"]
        assert rows(a)["repo"][3:] == ({"repo": ["root", "projects", "docs"]},)
        assert ("[acceptance] repo: every app that the full test run left out "
                "counts as run by a gate since, since the driver cannot tell "
                "what changed there: full test run r1 kept no tree of it"
                ) in a.log


def test_a_repo_of_one_app_is_told_of_no_run():
    """Nothing is spared there."""
    with world() as a:
        a.lists["repo"] = lambda cwd: {"root": Path(cwd),
                                       "web": Path(cwd) / "web"}
        a.phase("1", API)
        a.full_run()
        assert rows(a) == {"repo": (["root", "web"], {}, "")}


def test_where_no_full_run_took_the_repo_in_they_are_those_the_slice_changed():
    """Beside them the app that the plan names; and all of them where the
    driver cannot tell what the slice changed, or began on a plugin that knew
    no app."""
    def told(a):
        return rows(a)["Library"]

    with world(says()) as a:
        a.phase("1", API)
        a.full_run()
        sib = a.sibling("Library", lists=books)
        a.phase("2", "books/a.py", root=sib, target="../Library")
        a.plan("../Library:music — its suite plays the books")
        assert told(a) == (["books:app", "music:app"], {},
                           "books, music in the driver's gate before the push")
        a.gate(sib, role="delivery-gate", stem="delivery_gate")
        assert told(a)[2] == (
            "books, music in the driver's gate before the push, "
            f"{a.slice_dir / 'delivery_gate_r1.log'}")
        a.r.state["phases"]["2"].pop("landed")
        assert told(a)[0] == ["books:app", "films:app", "music:app"]
        assert "[acceptance] Library: every app counts as the slice's" in a.log
    with world(says()) as a:
        a.phase("1", API)
        a.full_run()
        sib = a.sibling("Library", lists=books)
        a.phase("2", "books/a.py", root=sib, target="../Library")
        del a.r.state["by_app"]
        assert told(a)[0] == ["books:app", "films:app", "music:app"]


def test_what_came_in_there_has_those_of_them_gated_that_it_touches():
    """Every other of the slice's is spared, and one that it alone changed is
    not named. Where the project says nothing, what differs is."""
    for answer, gated, spared in (
            ({"books": [], "films": [], "music": []},
             "- music, whole (music:app): a file of its own changed",
             "books"),
            (None, "\n".join(
                f"- {app}:app: its files differ between the two heads"
                for app in ("films", "music")), None)):
        with world() as a:
            a.phase("1", API)
            a.full_run()
            sib = a.sibling("Library", lists=books)
            if answer:
                (sib / ".aiworkflowrc").write_text(says(answer))
                a.commit(root=sib)
            a.phase("2", "books/a.py", root=sib, target="../Library")
            a.plan("../Library:music — its suite plays the books")
            said = after(a, sib, "music/a.py", "films/a.py")
            assert f"Gate, in {sib}:\n{gated}\n" in said, said
            assert (f"Spared, in {sib}: {spared}. " in said if spared
                    else "Spared" not in said), said


# -- the repos ------------------------------------------------------------------

def test_each_repo_that_the_session_may_push_has_a_row():
    """One with no manifest too, and none that the plan holds."""
    with world() as a:
        chart = a.sibling("Chart", manifest=False)
        a.phase("1", API)
        a.phase("2", "a.txt", root=chart, target="../Chart")
        a.full_run()
        assert rows(a) == {"repo": (CORE, {}, "core in full test run r1"),
                           "Chart": ([], {}, "")}
        plan = a.slice_dir / "plan.md"
        text = plan.read_text()
        plan.write_text(text.replace(
            "## Phases", "## Push holds\n\n- ../Chart — later\n\n## Phases"))
        assert list(rows(a)) == ["repo"]
        plan.write_text(text.replace(
            "## Phases", "## Push holds\n\n- ../Chart — later\n- root — later"
                         "\n\n## Phases"))
        assert a.r._rebase_gate_block() == ""


def test_a_repo_whose_manifest_went_after_the_run_has_no_app_that_kc_is_asked_for():
    def books_by_manifest(cwd):
        if not (Path(cwd) / MANIFEST).is_file():
            raise Bailout("protocol_failure", details="no manifest")
        return books(cwd)

    with world(says()) as a:
        sib = a.sibling("Library", lists=books_by_manifest)
        a.phase("1", "books/a.py", root=sib, target="../Library")
        a.full_run()
        (sib / MANIFEST).unlink()
        a.commit(root=sib)
        assert rows(a)["Library"] == (["books:app"], {},
                                      "books in full test run r1")


def test_one_whose_files_another_repo_holds_is_given_for_that_one_too():
    """The slice changed it there after the full test run, and what comes in
    there is a change of it. An app with no files there is not given for it."""
    with world(says()) as a:
        client = a.sibling("Client", manifest=False)
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {**real(cwd), "core:client": client}
        a.phase("1", PROJECTS_API)
        assert a.full_run() == ["projects"]
        assert rows(a)["Client"] == ([], {"repo": []}, "")
        a.commit("a.txt", root=client)
        a.commit("docs/page.md")
        assert rows(a) == {
            "repo": (["projects:backend"], {}, "projects in full test run r1 "
                     f"and core, docs in {SINCE}", {"repo": ["core", "docs"]}),
            "Client": ([], {"repo": []}, "", {"repo": ["core"]})}
        said = after(a, client, "b.txt")
        assert ("- core (core:backend, core:frontend, core:client): Client "
                "changed, which holds files of it\nNothing is to be gated"
                ) in said, said


def test_a_new_app_whose_files_another_repo_holds_is_given_for_that_one_too():
    """The manifest alone has it, and what comes in there is a change of it."""
    with world(says()) as a:
        client = a.sibling("Client", manifest=False)
        a.phase("1", API)
        assert a.full_run() == ["core"]
        real = a.lists["repo"]
        a.lists["repo"] = lambda cwd: {**real(cwd), "films:web": client}
        a.commit(MANIFEST, text=listed("films:web"))
        assert rows(a)["repo"][3:] == ({"repo": ["root", "films"]},)
        assert rows(a)["Client"] == ([], {"repo": []}, "",
                                     {"repo": ["films"]})
        assert ("- films (films:web): Client changed, which holds files of it\n"
                "Nothing is to be gated") in after(a, client, "b.txt")


def test_the_repo_that_holds_anothers_files_has_that_one_beside_it():
    """With the components of the slice's app there, and with none where the
    full test run left that app out."""
    for paths, theirs in (((API,), [*CORE, "core:client"]),
                          ((PROJECTS_API,), [])):
        with world(says()) as a:
            client = a.sibling("Client", manifest=False)
            real = a.lists["repo"]
            a.lists["repo"] = lambda cwd, real=real, client=client: {
                **real(cwd), "core:client": client}
            a.phase("1", *paths)
            a.phase("2", "notes.md", root=a.sibling("Notes", manifest=False),
                    target="../Notes")
            a.full_run()
            told = rows(a)
            assert told["Client"] == ([], {"repo": theirs}, ""), paths
            assert told["Notes"] == ([], {}, "")
            assert told["repo"][1] == {}
            said = after(a, client, "b.txt")
            assert (f"Gate, in {a.repo}:\n- core, whole (core:backend, "
                    "core:frontend, core:client): Client changed" in said
                    if theirs else "Nothing is to be gated" in said), said


# -- what the dispatch says beside it ------------------------------------------

def test_the_note_on_an_app_not_run_gives_way_to_a_rebase_of_the_sessions():
    """For the session that pushes alone, and only where there is such an
    app."""
    with world(says()) as a:
        a.phase("1", API)
        a.full_run()
        told = a.r._sweep_block(a.sweep, SWEEP_STANCE_TEST_GREEN, True)
        assert told.endswith(f"{SWEEP_LEFT_OUT_NOTE}\n\n{SWEEP_REBASE_NOTE}")
        assert SWEEP_REBASE_NOTE not in a.r._sweep_block(
            a.sweep, SWEEP_STANCE_REVIEW_GREEN)
        a.sweep["kept"] = a.r._stood(a.sweep, a.repo)
        del a.sweep["left_out"]
        a.sweep["results"] = []
        assert a.r._sweep_block(
            a.sweep, SWEEP_STANCE_TEST_GREEN, True).endswith(
            f"{SWEEP_KEPT_NOTE}\n\n{SWEEP_REBASE_NOTE}")
    with world() as a:
        a.phase("1", *(["README.md", API, PROJECTS_API, "docs/page.md"]))
        assert a.full_run() == EVERY_APP
        assert SWEEP_REBASE_NOTE not in a.r._sweep_block(
            a.sweep, SWEEP_STANCE_TEST_GREEN, True)


def rebases(t, said, path=None, resolves=None):
    """The acceptance session's effect: others push a change of `path`, where
    one is given, it takes origin in as its dispatch has it, ending by
    `resolves` a rebase that stops on a conflict, and pushes."""
    def effect(loop):
        if path:
            t.others_push(path)(loop)
        before = sh(t.repo, "rev-parse", "HEAD")
        sh(t.repo, "fetch", "-q")
        if resolves:
            t.r._git_attempt("rebase", "-q", "origin/main", root=t.repo)
            resolves()
        else:
            sh(t.repo, "rebase", "-q", "origin/main")
        [row] = [line for line in agent_prompt(loop, -1).splitlines()
                 if "rebase_gate.py" in line]
        said.append(answers(row.split("`")[1], before))
        sh(t.repo, "push", "-q", "origin", "main")
    return effect


def test_a_whole_run_whose_session_delivers_has_it_gate_what_came_in_touched():
    """The command in its dispatch, asked after a real rebase: in a project
    that says what its apps use, and in one that does not."""
    whole = "- core, whole (core:backend, core:frontend): "
    for more, path, gated, spared in (
            (says(), "libs/pilot-ui/button.ts",
             whole + "it uses libs/pilot-ui, which changed", False),
            (says(), PROJECTS_API, None, True),
            ("", PROJECTS_API,
             "- projects:backend: its files differ between the two heads",
             False)):
        with trial(more) as t:
            t.plan(phases=[phase_section("1", "The API", "core:backend")])
            plan = t.slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace("## Phases\n", BY_HAND))
            said = []
            assert t.starts([
                (*V["exec_done"], t.writes(API)), V["review_signoff"],
                V["doc_done"], (*V["test_clean"], rebases(t, said, path))
            ]) == 0, t.log[-3000:]
            assert load_state(t.slice_dir)["delivery"]["rounds"][-1][
                "outcome"] == "agent"
            [answer] = said
            assert (f"Gate, in {t.repo}:\n{gated}\n" in answer if gated
                    else "Nothing is to be gated" in answer), answer
            assert ("Spared, in" in answer) is spared
            prompt = flat(agent_prompt(t.r))
            assert flat(SWEEP_REBASE_NOTE) in prompt
            assert "so after one you run the gate that the command given for " \
                "that repo names, and no more of these suites than your " \
                "procedure doc orders beside it" in prompt
            assert "core in full test run r1" in prompt


def test_a_whole_run_names_the_app_that_the_docs_changed_as_not_tested():
    """The full test run left it out, the gate before the push ran it, and then
    others' change of it comes in."""
    with trial(says()) as t:
        t.plan(phases=[phase_section("1", "The API", "core:backend")])
        plan = t.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace("## Phases\n", BY_HAND))
        said = []
        assert t.starts([
            (*V["exec_done"], t.writes(API)), V["review_signoff"],
            (*V["doc_done"], t.writes("apps/projects/NOTES.md")),
            (*V["test_clean"], rebases(t, said, PROJECTS_API))
        ]) == 0, t.log[-3000:]
        assert t.full_runs() == [["core"]]
        assert t.before_push() == (
            [("repo", "projects:backend", verb) for verb in VERBS],
            ["root", "docs"])
        [answer] = said
        assert (f"Spared, in {t.repo}: core. " in answer
                and "- projects (projects:backend): a file of its own changed\n"
                    "Nothing is to be gated" in answer), answer
        assert (f"projects in {SINCE}, which the log of the one before the push "
                f"names, {t.slice_dir / 'delivery_gate_r1.log'}"
                ) in flat(agent_prompt(t.r))


def test_a_whole_run_names_the_app_that_a_later_phase_added_as_not_tested():
    """Acceptance finds that the app is missing. The full test run is not made
    again for its phase, the gate before the push runs it, and then others'
    change of it comes in."""
    with trial(WITH_FILMS) as t:
        t.plan(phases=[phase_section("1", "The API", "core:backend")])
        plan = t.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace("## Phases\n", BY_HAND))

        def adds(loop):
            t.lists["repo"] = lambda cwd: {
                **apps_components(cwd), "films:app": Path(cwd) / "apps/films"}
            t.commit(MANIFEST, text=manifest(t.lists["repo"](t.repo), t.repo))
            t.commit(FILMS)

        said = []
        assert t.starts([
            (*V["exec_done"], t.writes(API)), V["review_signoff"],
            V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "no films"},
             append_phase("2", "The films", "root")),
            (*V["exec_done"], adds), V["review_signoff"], V["doc_done"],
            (*V["test_clean"], rebases(t, said, "apps/films/theirs.py"))
        ]) == 0, t.log[-3000:]
        assert t.full_runs() == [["core"]]
        [answer] = said
        assert (f"Spared, in {t.repo}: core. " in answer
                and "- films (films:app): a file of its own changed\n"
                    "Nothing is to be gated" in answer), answer
        prompt = flat(agent_prompt(t.r, -1))
        assert f"core in full test run r1 and root, films in {SINCE}" in prompt
        assert "films → left out" not in prompt


def test_a_whole_run_names_the_app_that_others_moved_the_slices_change_into():
    """They edited the file too, so that git sees no move: the driver leaves
    origin out, and the session puts the slice's line where the file is now. The
    app was left out, or came with the move."""
    for old, adds, line in (
            (API, {}, "projects (projects:backend)"),
            ("README.md", {"films:app": "apps/films"}, "films (films:app)")):
        new = f"apps/{line.partition(' ')[0]}/backend/shared.py"
        with trial(WITH_FILMS) as t:
            t.plan(phases=[phase_section("1", "The work", "root")])
            text, said = "theirs\n" * 9, []

            def moves(loop, t=t, old=old, new=new, adds=adds, text=text):
                t.others_move(old, new, adds)(loop)
                t.others_push(new, text)(loop)

            def resolves(t=t, old=old, new=new, text=text):
                (t.repo / new).write_text(text + "more\n")
                sh(t.repo, "rm", "-q", "--ignore-unmatch", old)
                sh(t.repo, "add", "-A")
                sh(t.repo, "-c", "core.editor=true", "rebase", "--continue")

            assert t.starts([
                (*V["exec_done"], t.writes(old)), V["review_signoff"],
                (*V["doc_done"], moves),
                (*V["test_clean"], rebases(t, said, resolves=resolves))
            ]) == 0, t.log[-3000:]
            assert "CONFLICT (modify/delete)" in t.log
            assert sh(t.repo, "show", "--name-only", "--format=",
                      "origin/main").splitlines() == [new]
            assert line.partition(" ")[0] not in t.apps_run()
            [answer] = said
            assert (f"in {t.repo}, though a change of the slice's is in these "
                    f"by now:\n- {line}: a file of its own changed\n"
                    ) in answer, answer


def test_a_whole_run_has_an_app_that_origin_alone_added_for_none_of_the_slices():
    """The session of the first round took it in and pushed. Neither the full
    test run made again for that nor the next round's session has it."""
    with trial(says()) as t:
        t.plan(phases=[phase_section("1", "The API", "core:backend")])
        plan = t.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace("## Phases\n", BY_HAND))
        with_music = manifest({**apps_components(t.repo), "music:app":
                               t.repo / "apps/music"}, t.repo)

        def takes_music(loop):
            t.lists["repo"] = lambda cwd: {
                **apps_components(cwd), "music:app": Path(cwd) / "apps/music"}
            t.others_push(MANIFEST, with_music)(loop)
            rebases(t, [], "apps/music/app.py")(loop)
            append_phase("2", "The gap", "core:backend")(loop)

        said = []
        assert t.starts([
            (*V["exec_done"], t.writes(API)), V["review_signoff"],
            V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             takes_music),
            (*V["exec_done"], t.writes("apps/core/backend/gap.py")),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], rebases(t, said, "apps/music/theirs.py"))
        ]) == 0, t.log[-3000:]
        assert t.full_runs() == [["core"], []]
        assert t.apps_run() == {"core"}
        [answer] = said
        assert "music" not in answer and "Nothing is to be gated" in answer


def test_what_a_session_pushed_last_is_in_the_base_as_the_run_left_it():
    """No step of the driver's comes behind it, and what goes out of the checkout
    from there on is somebody else's."""
    with trial() as t:
        t.plan(phases=[phase_section("1", "The API", "core:backend")])
        plan = t.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace("## Phases\n", BY_HAND))

        def delivers(loop):
            t.commit("apps/projects/late.py")
            sh(t.repo, "push", "-q", "origin", "main")
        assert t.starts([
            (*V["exec_done"], t.writes(API)), V["review_signoff"],
            V["doc_done"], (*V["test_clean"], delivers)]) == 0, t.log[-3000:]
        assert load_state(t.slice_dir)["base_left"][str(t.repo)] == sh(
            t.repo, "rev-parse", "main")


def test_a_session_behind_the_drivers_delivery_is_told_of_no_rebase():
    with trial(says()) as t:
        t.runs("core:backend", t.writes(API))
        prompt = agent_prompt(t.r)
        assert "rebase_gate.py" not in prompt
        assert SWEEP_REBASE_NOTE not in prompt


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
