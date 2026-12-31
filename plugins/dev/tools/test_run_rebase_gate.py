"""Tests for run_rebase_gate — what the acceptance session's dispatch gives it for a rebase of its
own: for each repo that it may push the command that names what to gate, with the slice's apps
there, and beside it no text that says otherwise. What that command answers is
test_rebase_gate.py's.

Git is real, and kc's process is scripted (testkit_apps.py).

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_rebase_gate.py` or via pytest.
"""

import contextlib
import io
import shlex
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rebase_gate  # noqa: E402
from plugin_install import TOOLS_DIR  # noqa: E402
from sweep_prompts import (  # noqa: E402
    SWEEP_KEPT_NOTE,
    SWEEP_LEFT_OUT_NOTE,
    SWEEP_REBASE_NOTE,
    SWEEP_STANCE_REVIEW_GREEN,
    SWEEP_STANCE_TEST_GREEN,
)
from testkit_apps import EVERY_APP, apps  # noqa: E402
from testkit_apps_run import says, trial  # noqa: E402
from testkit_git import pushed, sh, with_origin  # noqa: E402
from testkit_loop import V, agent_prompt  # noqa: E402
from testkit_project_command import fence  # noqa: E402
from testkit_slice import flat, load_state, phase_section, rc  # noqa: E402

API, PROJECTS_API = "apps/core/backend/api.py", "apps/projects/backend/api.py"
CORE = ["core:backend", "core:frontend"]
HEAD = "<the head before the rebase>"
BY_HAND = "## Push order\n\n- by hand — the stage's first deploy\n\n## Phases\n"


@contextlib.contextmanager
def world(config=""):
    with apps(config=rc(take_origin=True) + config) as a, fence(a.tmp):
        yield a


def rows(a):
    """The dispatch's rows, by the repo's name: (the slice's components there,
    the other repos with theirs, what it says of the run that tested them
    last)."""
    out = {}
    lines = a.r._rebase_gate_block().splitlines()
    for line in lines[3:]:
        root, _, rest = line.removeprefix("  - ").partition(": `")
        command, _, last = rest.partition("`")
        opening = f"python3 {TOOLS_DIR / 'rebase_gate.py'} {root} --before {HEAD}"
        assert command.startswith(opening), line
        own, *beside = " ".join(shlex.split(
            command.removeprefix(opening))).split("--beside ")
        others = {Path(at).name: parts for at, *parts in
                  (each.split() for each in beside)}
        out[Path(root).name] = (own.split()[1:], others,
                                last.removeprefix(". Tested last: "))
    return out


def answers(command, before):
    """What the dispatch's `command` prints, asked with the head `before`."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = rebase_gate.main(
            shlex.split(command.replace(HEAD, before))[2:])
    assert code == 0
    return out.getvalue()


def after(a, root, *paths):
    """What the dispatch's command for the repo at `root` prints once changes of
    `paths` came in there."""
    [command] = [line.split("`")[1]
                 for line in a.r._rebase_gate_block().splitlines()
                 if line.startswith(f"  - {root}: ")]
    before = sh(root, "rev-parse", "HEAD")
    a.commit(*paths, root=root)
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
    """Nor once the slice changes it: the gate before the push has run it whole
    by then."""
    with world(says()) as a:
        assert a.full_run() == []
        assert a.left_out() == {"repo": EVERY_APP}
        assert rows(a) == {"repo": ([], {}, "")}
        a.phase("1", "docs/page.md")
        assert rows(a) == {"repo": ([], {}, "")}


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


def rebases(t, said, path):
    """The acceptance session's effect: others push a change of `path`, it
    takes that in as its dispatch has it, and pushes."""
    def effect(loop):
        t.others_push(path)(loop)
        before = sh(t.repo, "rev-parse", "HEAD")
        sh(t.repo, "fetch", "-q")
        sh(t.repo, "rebase", "-q", "origin/main")
        [row] = [line for line in agent_prompt(loop).splitlines()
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
            assert "so after one you gate what the command given for that " \
                "repo names, and no more of these suites than your procedure " \
                "doc orders beside it" in prompt
            assert "core in full test run r1" in prompt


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
