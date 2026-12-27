"""Tests for over_a_stop — what a person did in the run's repos while it stood
stopped is told from the run's own, wherever the stop fell. The real `run()`
stopped in one of its rounds and resumed, over real git and the scripted loop of
testkit_loop.py: no session and no suite runs. What they committed or checked out
is test_over_a_stop_commits.py's, and what they did while the run was at work
test_over_a_stop_working.py's.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_over_a_stop.py` or via pytest.
"""

import contextlib
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import loop_git  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import fixer, prompts  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, real_log, sh  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_over_a_stop import (  # noqa: E402
    AS_LEFT,
    CHART,
    SUITE,
    at_work,
    commits_all,
    cut,
    gone,
    is_aside_alone,
    phase_two,
    rest,
    resumed,
    stands,
    stopped_at,
    the_run,
)
from testkit_slice import DOCS, flat, load_state, make_slice, put_asides  # noqa: E402

# -- an edit -------------------------------------------------------------------

def test_an_edit_over_a_stop_is_neither_a_test_fixers_nor_thrown_away():
    """Before its round as while its session was open, on a red of the full run
    as of Delivery's gate: an `issues` had the tree cleaned of it, and a `clean`
    sent it out with the fix (blocking 15 of the review of the driver's
    fixes)."""
    for at, begun, outcome in (
            ("sweep", False, "issues"), ("sweep", True, "issues"),
            ("sweep", True, "clean"), ("delivery", False, "clean"),
            ("delivery", True, "issues")):
        with the_run() as d:
            assert stopped_at(d, at, [at_work("test-fixer")] if begun else (),
                              prep=None if begun else cut("_fix_sweep_red")
                              ) == 130
            (d.app / "src" / "slice.py").write_text("by hand\n")
            red = ({"sweep_reds": {SUITE}} if at == "sweep" else
                   {} if begun else {"delivery_gates": [False]})
            assert resumed(d, [
                fixer("clean", "in_slice", commits_all(d.app))
                if outcome == "clean" else fixer("issues", "unplaced"),
                *rest(at)], **red) == 0 and not d.r.script
            is_aside_alone(d, d.app, "by hand")
            assert real_log(d.app, "origin/main") == [
                *(["session: src/fix.py"] if outcome == "clean" else []),
                "local: src/slice.py", "init"]


def test_an_edit_beside_what_a_session_had_left_half_done_is_aside_alone():
    """An interrupted writer finds its own work as it left it, and the patch of
    the edit goes on top of that: it was given the two as its own (blocking 16).
    Nothing is staged, or its next commit took along what a person had."""
    with the_run() as d:
        page, left, found = d.app / "docs" / "app.md", [], []

        def half(loop):
            page.parent.mkdir()
            page.write_text("".join(f"line {n}\n" for n in range(9)))
            sh(d.app, "add", "docs")
            page.write_text(page.read_text().replace("line 1", "line one"))
            (d.app / "docs" / "new.md").write_text("half a page\n")
            (d.app / "philosophy.md").write_text("half a word\n")
            left.append(loop_git.content_tree(d.app))

        # as the last of its drivers left it, not the first
        assert d.runs([at_work("doc-writer")], at="docs") == 130
        assert resumed(d, [at_work("doc-writer", half)]) == 130
        page.write_text(page.read_text().replace("line 8", "by hand"))
        (d.app / "notes.md").write_text("by hand\n")
        (d.app / "src" / "slice.py").unlink()
        sh(d.app, "add", "-A")
        edited = loop_git.content_tree(d.app)

        def finishes(loop):
            found.append(loop_git.content_tree(d.app))
            assert not sh(d.app, "diff", "--cached")
            [patch] = (d.slice_dir / "set-aside").glob("*.patch")
            sh(d.app, "apply", str(patch))
            assert loop_git.content_tree(d.app) == edited
            sh(d.app, "apply", "-R", str(patch))
            commits_all(d.app, "docs/new.md")(loop)

        assert resumed(d, [(*V["doc_done"], finishes), V["test_clean"]]) == 0
        assert found == left
        is_aside_alone(d, d.app, "by hand")
        assert sh(d.app, "show", "origin/main:docs/app.md").splitlines()[1] \
            == "line one"
        assert AS_LEFT in d.r.session_prompts[0][1]


def test_a_session_is_told_where_what_a_kill_took_out_of_its_tree_is():
    """Nobody can tell its own work from an edit by then, so all of it is aside.
    It was told that the tree was as it left it, with a person's edits in it, and
    committed them (blocking 16). That is what it hears where nothing of its own
    went."""
    for killed, half, by_hand in ((True, True, True), (True, False, False),
                                  (False, False, True), (False, True, False)):
        with the_run() as d:
            def page(loop, d=d):
                (d.app / "half.md").write_text("half a page\n")
                word = d.app / "philosophy.md"
                was = word.read_text()
                word.write_text("half a word\n")
                sh(d.app, "add", "philosophy.md")
                word.write_text(was)

            assert d.runs([at_work("doc-writer", *([page] if half else []),
                                   killed=killed)], at="docs") == 130
            if by_hand:
                (d.deploy / CHART).write_text("by hand\n")
                (d.deploy / "new.yaml").write_text("by hand\n")
            left, found = stands(d.app), []

            def finds(loop, d=d, found=found):
                found.extend(stands(root) for root in (d.app, d.deploy))
                commits_all(d.app, "docs/app.md")(loop)

            assert resumed(d, [(*V["doc_done"], finds), V["test_clean"]]) == 0
            assert d.head(d.deploy) == d.start[d.deploy]
            assert not found[1][0] and (
                not found[0][0] if killed else found[0] == left)
            rows, _ = put_asides(d.slice_dir)
            assert len(rows) == (half and killed) + by_hand
            prompt = d.r.session_prompts[0][1]
            assert (AS_LEFT in prompt) is not (half and killed)
            for row in rows:        # an empty patch is none `git apply` takes
                for kept in ("untracked", "staged"):
                    assert (row.get(kept, "new.yaml") in prompt) is (
                        killed and kept in row)
                assert (row["patch"] in prompt) is (
                    killed and row["repo"] == str(d.deploy))


def test_a_commit_beside_what_a_session_had_left_half_done_leaves_it_there():
    """The commit made the session's own work read as somebody's edit, so it
    was put aside. With an edit beside the commit nobody can tell the two apart,
    and all of it goes aside, but for the commit."""
    for edited in (False, True):
        with the_run() as d:
            half, found = d.app / "half.md", []

            def begins(loop, d=d, half=half):
                half.write_text("half a page\n")
                sh(d.app, "add", "half.md")
                (d.app / "philosophy.md").write_text("half a word\n")

            assert d.runs([at_work("doc-writer", begins)], at="docs") == 130
            left = stands(d.app)
            (d.app / "src" / "slice.py").write_text("committed by hand\n")
            sh(d.app, "commit", "-qm", "by hand", "--", "src/slice.py")
            if edited:
                (d.app / "test-plan.md").write_text("by hand\n")

            def finds(loop, d=d, found=found):
                found.append(stands(d.app))
                commits_all(d.app, "docs/app.md")(loop)

            assert resumed(d, [(*V["doc_done"], finds), V["test_clean"]]) == 0
            assert found[0][:2] == (("", "") if edited else left[:2])
            assert (AS_LEFT in d.r.session_prompts[0][1]) is not edited
            assert len(put_asides(d.slice_dir)[0]) == edited
            assert real_log(d.app, "origin/main") == [
                "session: docs/app.md", "by hand", "local: src/slice.py",
                "init"]
            assert sh(d.app, "show", "origin/main:src/slice.py") \
                == "committed by hand"
            if not edited:
                assert sh(d.app, "show", "origin/main:half.md") \
                    == "half a page"


def test_what_is_beside_a_commit_is_the_sessions_only_as_it_left_it_there():
    """On a branch of somebody's own, with another line of the half-done page
    committed, the page stood in the way of the run's branch and git refused the
    checkout. And two versions of a binary file read as one, so that a person's
    went to the session as its own."""
    for how in ("branch", "binary"):
        with the_run() as d:
            page, shot = d.app / "page.md", d.app / "half.png"
            lines = [f"line {n}\n" for n in range(20)]

            def begins(loop, d=d, page=page, shot=shot, lines=lines, how=how):
                page.write_text("".join(lines))
                sh(d.app, "add", "page.md")
                sh(d.app, "commit", "-qm", "docs: the page")
                if how == "branch":
                    page.write_text("".join([*lines[:-1], "half a line\n"]))
                else:
                    shot.write_bytes(b"\0half a shot")

            assert d.runs([at_work("doc-writer", begins)], at="docs") == 130
            if how == "branch":
                sh(d.app, "checkout", "-q", "-b", "mine")
                page.write_text("".join(["by hand\n", *lines[1:]]))
                sh(d.app, "commit", "-qm", "by hand", "--", "page.md")
                page.write_text("".join(["by hand\n", *lines[1:-1],
                                         "half a line\n"]))
            else:
                local_commit(d.app, "src/by_hand.py")
                shot.write_bytes(b"\0by hand")
            found = []

            def finds(loop, d=d, found=found):
                found.append((sh(d.app, "branch", "--show-current"),
                              sh(d.app, "status", "--porcelain")))
                commits_all(d.app, "docs/app.md")(loop)

            assert resumed(d, [(*V["doc_done"], finds), V["test_clean"]]) == 0
            assert found == [(DOCS, "")]
            [row], _ = put_asides(d.slice_dir)
            prompt = d.r.session_prompts[0][1]
            assert AS_LEFT not in prompt
            if how == "branch":
                assert "+half a line" in Path(row["patch"]).read_text()
                assert row["patch"] in prompt
                assert real_log(d.app, "mine")[0] == "by hand"
            else:
                assert (Path(row["untracked"]) / "half.png").read_bytes() \
                    == b"\0by hand"
                assert row["untracked"] in prompt
            assert real_log(d.app, "origin/main") == [
                "session: docs/app.md",
                *(["local: src/by_hand.py"] if how == "binary" else []),
                "docs: the page", "local: src/slice.py", "init"]


def test_an_edit_on_a_phases_branch_over_an_interrupt_is_not_its_writers():
    """The writer was told that all it found was its own, and committed it. What
    it had half done itself is there for it."""
    with the_run() as d:
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().rstrip() + "\n\n### P2 — More\n"
                        f"Target: {PROJECT}\n\nMore of it.\n")
        half = d.app / "half.py"
        assert d.runs([at_work("code-writer", lambda loop: half.write_text(
            "half = 1\n"))], at="phases") == 130
        assert sh(d.app, "branch", "--show-current") == "phase/074-P2"
        (d.app / "philosophy.md").write_text("by hand\n")
        found = []

        def finishes(loop):
            found.append(sh(d.app, "status", "--porcelain"))
            commits_all(d.app, "src/two.py")(loop)

        assert resumed(d, [(*V["exec_done"], finishes), V["review_signoff"],
                           V["doc_done"], V["test_clean"]]) == 0
        assert found == ["?? half.py"]
        is_aside_alone(d, d.app, "by hand")


def test_an_edit_in_a_sibling_between_the_docs_end_and_their_landing_is_aside():
    """The writer was over, and was told to commit it all the same."""
    with the_run() as d:
        assert d.runs([(*V["doc_done"], commits_all(d.app, "docs/app.md"))],
                      at="docs", prep=cut("_land_docs")) == 130
        (d.deploy / CHART).write_text("by hand\n")
        assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
        is_aside_alone(d, d.deploy, "by hand")
        assert real_log(d.app, "origin/main")[0] == "session: docs/app.md"


def test_a_driver_that_ends_before_it_looked_takes_nothing_down_of_its_own():
    """The start behind the stop ended on an error, and the edit was there by
    then: what the driver before it took down stands, and where that one was
    killed there is nothing, so that nobody takes the edit for the session's."""
    def refuses(loop):
        def raises():
            raise Bailout("missing_agents", details="kc does not answer")
        loop._assert_agents = raises

    for killed in (False, True):
        with the_run() as d:
            half = d.app / "half.md"
            assert d.runs([at_work("doc-writer", lambda loop, half=half:
                                   half.write_text("half a page\n"),
                                   killed=killed)], at="docs") == 130
            (d.app / "philosophy.md").write_text("by hand\n")
            assert resumed(d, prep=refuses) == 3
            found = []

            def finds(loop, d=d, found=found):
                found.append(sh(d.app, "status", "--porcelain"))
                commits_all(d.app, "docs/app.md")(loop)

            assert resumed(d, [(*V["doc_done"], finds), V["test_clean"]]) == 0
            assert found == ["" if killed else "?? half.md"]
            is_aside_alone(d, d.app, "by hand")
            assert (AS_LEFT in d.r.session_prompts[0][1]) is not killed


def test_an_edit_there_as_the_driver_stopped_with_no_session_open_is_aside():
    """It was in the tree that the driver took down, and passed for a session's:
    the test-fixer, sent into it, committed it."""
    with the_run() as d:
        assert stopped_at(d, "sweep", prep=cut("_fix_sweep_red", does=[
            lambda loop: (d.app / "src" / "slice.py").write_text("by hand\n")
            ])) == 130
        assert resumed(d, [fixer("clean", "in_slice", commits_all(d.app)),
                           *rest("sweep")], sweep_reds={SUITE}) == 0
        assert not d.r.script
        is_aside_alone(d, d.app, "by hand")


def test_what_a_session_that_is_over_left_is_still_the_drivers_to_settle():
    """The doc-writer left a page of the sibling uncommitted, and the driver was
    stopped before it asked for the commit: that page is no edit of somebody's."""
    with the_run() as d:
        assert d.runs([(*V["doc_done"], lambda loop: (
            d.deploy / "page.md").write_text("the docs'\n"))],
            at="docs", prep=cut("_land_docs")) == 130
        assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
        assert "session: src/fix.py" in real_log(d.deploy, "origin/main")
        assert sh(d.deploy, "show", "origin/main:page.md") == "the docs'"
        assert put_asides(d.slice_dir) == ([], [])
    # and a test-fixer's, whose fix was clean but for the commit
    with the_run() as d:
        assert stopped_at(d, "sweep", [fixer("clean", "in_slice", lambda loop: (
            d.app / "src" / "slice.py").write_text("mended\n"))],
            prep=cut("_ensure_committed")) == 130
        assert resumed(d, rest("sweep"), sweep_reds={SUITE}) == 0
        assert sh(d.app, "show", "origin/main:src/slice.py") == "mended"
        assert not d.r.script and put_asides(d.slice_dir) == ([], [])


# -- on a phase's own branch, after a kill -------------------------------------

def told_nothing(d, how):
    """What a driver leaves that was killed, or that a plugin ran which took
    nothing down: no `stood`."""
    if how == "older":
        state = load_state(d.slice_dir)
        assert state.pop("stood")
        (d.slice_dir / "state.json").write_text(json.dumps(state))


def test_an_edit_on_a_phases_branch_after_a_kill_is_not_its_writers():
    """The writer that was taken up again was told that the tree was as it had
    left it, and committed the edit as the phase's."""
    for how in ("killed", "older"):
        with the_run() as d:
            phase_two(d)
            half = d.app / "half.py"
            assert d.runs([at_work("code-writer", lambda loop, half=half:
                                   half.write_text("half = 1\n"),
                                   killed=how == "killed")], at="phases") == 130
            told_nothing(d, how)
            (d.app / "philosophy.md").write_text("by hand\n")
            found = []

            def finishes(loop, d=d, found=found):
                found.append(sh(d.app, "status", "--porcelain"))
                commits_all(d.app, "src/two.py")(loop)

            assert resumed(d, [(*V["exec_done"], finishes), V["review_signoff"],
                               V["doc_done"], V["test_clean"]]) == 0
            assert found == [""]
            is_aside_alone(d, d.app, "by hand")
            [row], _ = put_asides(d.slice_dir)
            prompt = d.r.session_prompts[0][1]
            assert AS_LEFT not in prompt
            assert row["patch"] in prompt and row["untracked"] in prompt


def test_what_no_writer_of_a_phase_was_given_is_in_the_report():
    """The driver was killed in the phase's gate, with nobody to go back to: the
    edit went into the phase's folder and the phase merged, and nobody was told.
    A red gate has a writer, who is, and the report has no event then. So it has
    where the kill fell behind the merge."""
    for gates in ([], [False], ["the stamp"]):
        with the_run() as d:
            phase_two(d)
            assert d.runs([(*V["exec_done"], commits_all(d.app, "src/two.py"))],
                          at="phases", prep=cut("_run_gate", killed=True)) == 130
            (d.app / "philosophy.md").write_text("by hand\n")
            red = gates == [False]
            if gates == ["the stamp"]:
                assert resumed(d, prep=cut("_stamp_done", killed=True)) == 130
            fixes = [fixer("issues"), (*V["exec_done"], commits_all(
                d.app, "src/three.py"))] if red else []
            assert resumed(d, [*fixes, V["review_signoff"], V["doc_done"],
                               V["test_clean"]],
                           **({"gates": gates} if red else {})) == 0
            assert not d.r.script
            [patch] = (d.slice_dir / "phases" / "P2" / "set-aside").glob("*.patch")
            assert "+by hand" in patch.read_text()
            assert not sh(d.app, "log", "--all", "-Sby hand", "--format=%s")
            assert "set_aside" not in load_state(d.slice_dir)["phases"]["2"]
            if red:
                assert put_asides(d.slice_dir) == ([], [])
                assert str(patch) in flat(prompts(d.r, "code-writer")[0])
            else:
                [row], [event] = put_asides(d.slice_dir)
                assert row["patch"] == str(patch)
                assert f"`phases/P2/set-aside/{patch.name}`" in \
                    "\n".join(event["body"])


# -- what the driver had come to -----------------------------------------------

def test_a_question_nobody_was_asked_is_put_over_any_number_of_starts():
    """The driver was cut short with it on record, and the start behind it ended
    on an error: the next one took the plan as it stood for the answer (advisory
    16 of the review of the driver's fixes)."""
    def refuses():
        raise Bailout("missing_agents", details="kc does not answer")

    for killed in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)

            def start(script=(), resume=True, slice_dir=slice_dir, repo=repo):
                return ScriptedLoop(slice_dir, script, resume=resume,
                                    repo_root=repo)

            r = start([("code-writer", {"outcome": "question",
                                        "summary": "which way?"})], False)
            save = r._save_state

            def dies(r=r, save=save, killed=killed):
                save()
                if r.state["bailouts"]:
                    gone(killed=killed)(r)
            r._save_state = dies
            with contextlib.suppress(KeyboardInterrupt):
                run_to_exit(r)
            asked = json.loads((slice_dir / "bailout.json").read_text())
            for _ in range(2):
                r = start()
                r._assert_agents = refuses
                assert run_to_exit(r) == 3
            r = start()
            assert run_to_exit(r) == 4
            assert json.loads((slice_dir / "bailout.json").read_text()) \
                == asked
            r = start([V["exec_done"], V["review_signoff"], *TAIL])
            assert run_to_exit(r) == 0 and not r.script


def test_docs_that_were_over_as_the_driver_was_killed_land():
    """The writer's row was on record, and what it had left was not: it was sent
    again, with its pages put aside as somebody's by hand. One that ended on a
    question is asked it again, since no document has it."""
    for asks in (False, True):
        with the_run() as d:
            ends = (("doc-writer", {"outcome": "question",
                                    "summary": "which way?"})
                    if asks else V["doc_done"])
            assert d.runs([(*ends, commits_all(d.app, "docs/app.md"))],
                          at="docs", prep=cut("_ensure_committed", killed=True)
                          ) == 130
            assert resumed(d, [ends if asks else V["test_clean"]]) == (
                4 if asks else 0) and not d.r.script
            if asks:
                assert "which way?" in (d.slice_dir / "bailout.json").read_text()
                continue
            assert real_log(d.app, "origin/main") == [
                "session: docs/app.md", "local: src/slice.py", "init"]
            assert put_asides(d.slice_dir) == ([], [])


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
