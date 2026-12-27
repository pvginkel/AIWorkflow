"""Tests for over_a_stop — what a person did in the run's repos while it stood
stopped is told from the run's own, wherever the stop fell. The real `run()`
stopped in one of its rounds and resumed, over real git and the scripted loop of
testkit_loop.py: no session and no suite runs.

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

import close_out_routes  # noqa: E402
import loop_git  # noqa: E402
import slice_commits  # noqa: E402
import testkit_delivery  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import door, entries, fixer, logged, prompts  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_fixes_delivery import APP, cut_short, fix, fixing  # noqa: E402
from testkit_git import local_commit, real_log, sh  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_over_a_stop import (  # noqa: E402
    CHART,
    CONF,
    SUITE,
    Loop,
    at_work,
    commits_all,
    cut,
    gone,
    resumed,
    stopped_at,
    the_run,
)
from testkit_slice import DOCS, append_phase, flat, load_state, make_slice, put_asides, reported  # noqa: E402

AS_LEFT = "The working tree is exactly as you left it."


def stands(root):
    """What is uncommitted in `root`, what of it is staged, and all it holds."""
    return (sh(root, "status", "--porcelain"), sh(root, "diff", "--cached"),
            loop_git.content_tree(root))


def is_aside_alone(d, root, text):
    """What was edited by hand in `root`, `text`, is in one patch that the
    report asks the operator about, and in no commit and no tree."""
    [row], [event] = put_asides(d.slice_dir)
    assert row["repo"] == str(root)
    assert f"+{text}" in Path(row["patch"]).read_text()
    assert Path(row["patch"]).name in "\n".join(event["body"])
    assert close_out_routes.route(event)[0] == "operator:risk"
    assert not sh(root, "log", "--all", f"-S{text}", "--format=%s")
    assert not sh(root, "status", "--porcelain")


def rest(at):
    """The sessions of the run behind a test-fixer's round there."""
    return [*([V["doc_done"]] if at == "sweep" else []), V["test_clean"]]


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

def phase_two(d):
    append_phase("2", "More")(d.r)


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


# -- while a phase's gate runs --------------------------------------------------

def beside_gates(*effects):
    """A `prep`: what goes on in the phase's checkout while its nth gate runs, a
    measurement's too."""
    left = list(effects)

    def prep(loop):
        real = loop._run_gate

        def gate(*args, **kw):
            does = left.pop(0) if left else None
            if does:
                does(loop.repo_root)
            return real(*args, **kw)
        loop._run_gate = gate
    return prep


def by_hand(root):
    (root / "philosophy.md").write_text("by hand\n")
    (root / "mine.md").write_text("my notes\n")


def leaves(n):
    """The suite's own, in a folder of its own that git does not ignore."""
    def effect(root):
        (root / "out" / f"run-{n}").mkdir(parents=True)
        (root / "out" / f"run-{n}" / "report.txt").write_text(f"red, run {n}\n")
    return effect


def fixes(d, *names, outcome="clean"):
    return [fixer(outcome, "in_slice", commits_all(d.app, f"src/{name}.py"))
            for name in names]


REST = [V["review_signoff"], V["doc_done"], V["test_clean"]]


def test_an_edit_during_a_phases_gate_is_not_the_fix_rounds_to_commit():
    """Nobody stopped the driver: somebody edits on the phase's branch while its
    suite runs, or while the red is measured, and the session that fixes the red
    committed it as the phase's (left of L15)."""
    for at in (0, 1):
        with the_run() as d:
            phase_two(d)
            assert d.runs([
                (*V["exec_done"], commits_all(d.app, "src/two.py")),
                *fixes(d, "fix"), *REST], at="phases", gates=[False],
                prep=beside_gates(*[None] * at, by_hand)) == 0
            assert not d.r.script
            [row], [event] = put_asides(d.slice_dir)
            assert "+by hand" in Path(row["patch"]).read_text()
            assert (Path(row["untracked"]) / "mine.md").read_text() == "my notes\n"
            assert Path(row["patch"]).name in (body := "\n".join(event["body"]))
            assert "while a phase's gate" in body, body
            assert close_out_routes.route(event)[0] == "operator:risk"
            assert sorted(sh(d.app, "ls-files", "src", "mine.md").split()) == [
                "src/fix.py", "src/slice.py", "src/two.py"]
            assert not sh(d.app, "log", "--all", "-Sby hand", "--format=%s")


def test_nor_where_the_driver_is_stopped_in_that_gate():
    """It took the edit down as how it had left the tree, so the next driver found
    nothing new there, and handed it to the phase's writer. In the gate, in the
    measurement of its red, and as the edit is put aside."""
    def interrupts(root):
        by_hand(root)
        raise KeyboardInterrupt

    def stops(loop):
        beside_gates(by_hand)(loop)
        real = loop._reset_tracked

        def once(root):
            loop._reset_tracked = real
            raise KeyboardInterrupt
        loop._reset_tracked = once

    for prep in (beside_gates(interrupts), beside_gates(None, interrupts), stops):
        with the_run() as d:
            phase_two(d)
            assert d.runs([(*V["exec_done"], commits_all(d.app, "src/two.py"))],
                          at="phases", gates=[False], prep=prep) == 130
            assert resumed(d, [*fixes(d, "fix"), *REST], gates=[False]) == 0
            assert not d.r.script
            rows, events = put_asides(d.slice_dir)
            assert {row["step"] for row in rows} == {"gate"}
            assert "+by hand" in Path(rows[-1]["patch"]).read_text()
            assert Path(rows[-1]["patch"]).name in "\n".join(events[0]["body"])
            assert "mine.md" not in sh(d.app, "ls-files")
            assert not sh(d.app, "log", "--all", "-Sby hand", "--format=%s")
            assert not list(d.slice_dir.glob("phases/P2/set-aside/*"))


def test_what_the_suite_leaves_each_time_is_told_of_once_and_hides_no_edit():
    """A red suite leaves its reports in the tree, others each time. An event a
    round over those would bury the one over an edit."""
    def both(root):
        leaves(3)(root)
        (root / "philosophy.md").write_text("by hand\n")

    for edited in (False, True):
        with the_run() as d:
            phase_two(d)
            assert d.runs([
                (*V["exec_done"], commits_all(d.app, "src/two.py")),
                *fixes(d, "f1", "f2", "f3"), *REST],
                at="phases", gates=[False] * 3, prep=beside_gates(
                    leaves(1), None, both if edited else leaves(3), None,
                    leaves(5))) == 0
            assert not d.r.script
            rows, events = put_asides(d.slice_dir)
            assert [row["new"] for row in rows] == [["out"]] * 3
            assert [row["entry"] for row in rows] == [
                "E1", "E2" if edited else "tests", "tests"]
            events = [event for event in events if event]
            assert len(events) == 1 + edited
            assert "out/" not in sh(d.app, "log", "--all", "--name-only",
                                    "--format=")
            if edited:
                assert Path(rows[1]["patch"]).name in "\n".join(events[1]["body"])
                assert "+by hand" in Path(rows[1]["patch"]).read_text()


def test_what_a_stopped_round_left_there_stays_for_whoever_is_told_of_it():
    """Both are in the tree as the gate begins: the new file of a dead round, which
    the phase's next writer is told of, and the half of a fix round's writer that
    goes on."""
    def half(root):
        (root / "half.md").write_text("half a page\n")

    found = []

    def finds(loop):
        found.append(stands(loop.repo_root)[0])
        commits_all(loop.repo_root, "src/end.py")(loop)

    with the_run() as d:
        phase_two(d)
        assert d.runs([(*V["exec_done"], commits_all(d.app, "src/two.py"))],
                      at="phases", prep=cut("_run_gate", killed=True)) == 130
        half(d.app)
        assert resumed(d, [fixer("clean", "in_slice", finds), *REST],
                       gates=[False], prep=beside_gates(by_hand)) == 0
        assert found == ["?? half.md"]
        [row] = [r for r in put_asides(d.slice_dir)[0] if r["step"] == "gate"]
        assert "+by hand" in (said := Path(row["patch"]).read_text())
        assert "+my notes" in said and "half a page" not in said
    with the_run() as d:
        phase_two(d)
        assert d.runs([
            (*V["exec_done"], commits_all(d.app, "src/two.py")), fixer("issues"),
            at_work("code-writer", lambda loop: half(d.app))],
            at="phases", gates=[False]) == 130
        found.clear()
        assert resumed(d, [(*V["exec_done"], finds), *REST], gates=[False],
                       prep=beside_gates(by_hand)) == 0 and not d.r.script
        assert found == ["?? half.md"]
        [row], [_] = put_asides(d.slice_dir)
        assert "+by hand" in Path(row["patch"]).read_text()


# -- as the run comes to work in a repo ----------------------------------------

BY_HAND = "by hand\n"


def edits(d):
    (d.deploy / CHART).write_text(BY_HAND)


def branches(d):
    sh(d.deploy, "checkout", "-q", "-b", "mine")
    edits(d)
    sh(d.deploy, "commit", "-qam", "mine, and not ready")


def detaches(d):
    sh(d.deploy, "checkout", "-q", "--detach")
    edits(d)
    sh(d.deploy, "commit", "-qam", "mine, on no branch")


def not_begun_on(d):
    """Deploy is no repo of the run's yet."""
    del d.r.state["bases"][str(d.deploy)]
    del d.r.state["gate_sweep"]["commits"][str(d.deploy)]
    d.r._save_state()


def by_path(root, path):
    """A session's file, committed with nothing else that is there."""
    def effect(loop):
        (root / path).parent.mkdir(exist_ok=True)
        (root / path).write_text("the session's\n")
        sh(root, "add", "--", path)
        sh(root, "commit", "-qm", f"session: {path}", "--", path)
    return effect


def test_what_lies_in_a_repo_that_a_later_phase_takes_up_is_somebodys():
    """An edit there was committed as the phase's, and a branch of somebody's own
    became the run's base: it went out with their unfinished commits, and the
    phase's own never reached main. Over a stop, with no stop, and where the
    phase itself came over the stop."""
    for act in (edits, branches, detaches):
        for when in ("stopped", "working", "added"):
            with the_run() as d:
                not_begun_on(d)
                phase_two(d)
                if when != "added":
                    append_phase("3", "The chart", "../Deploy")(d.r)
                chart = (*V["exec_done"], commits_all(d.deploy, "new.yaml"))
                tail = [V["review_signoff"], V["doc_done"], V["test_clean"]]

                def two(loop, d=d, act=act, when=when):
                    by_path(d.app, "two.py")(loop)
                    if when == "working":
                        act(d)

                if when == "working":
                    code = d.runs([(*V["exec_done"], two), chart, *tail],
                                  at="phases")
                else:
                    if when == "added":     # the plan had it, and lost it again
                        slice_commits.watch(d.r, [d.deploy])
                    assert d.runs([("code-writer", {
                        "outcome": "question", "summary": "?"})],
                        at="phases") == 4
                    if when == "added":
                        append_phase("3", "The chart", "../Deploy")(d.r)
                    act(d)
                    code = resumed(d, [(*V["exec_done"], two), chart, *tail])
                assert code == 0 and not d.r.script, (act, when)
                assert real_log(d.deploy, "origin/main") == [
                    "session: new.yaml", "init"]
                assert not sh(d.deploy, "log", "origin/main", "-Sby hand",
                              "--format=%s")
                assert load_state(d.slice_dir)["bases"][str(d.deploy)] \
                    == "main"
                rows, _ = put_asides(d.slice_dir)
                if act is edits:
                    is_aside_alone(d, d.deploy, "by hand")
                    assert rows[0]["step"] == "found"
                    continue
                assert logged(d, "main checked out again")
                name = "mine"
                if act is detaches:
                    [name] = [row["branch"] for row in rows]
                else:
                    assert rows == []
                assert real_log(d.deploy, name)[0].startswith("mine, ")
                assert not sh(d.deploy, "ls-remote", "origin", name)


def test_an_edit_in_the_primary_while_the_review_reads_is_not_the_docs():
    """It went out with them, and no review reads the docs."""
    with the_run() as d:
        phase_two(d)

        def reads(loop):
            (d.app / "philosophy.md").write_text(BY_HAND)
            edits(d)        # the docs' session works in the siblings too

        assert d.runs([(*V["exec_done"], by_path(d.app, "two.py")),
                       (*V["review_signoff"], reads),
                       (*V["doc_done"], commits_all(d.app, "docs/app.md")),
                       V["test_clean"]], at="phases") == 0 and not d.r.script
        rows, [event] = put_asides(d.slice_dir)
        assert sorted(Path(row["repo"]).name for row in rows) == [
            "App", "Deploy"]
        for row in rows:
            assert "+by hand" in Path(row["patch"]).read_text()
            assert "as the run came to work there" in "\n".join(event["body"])
        for root in (d.app, d.deploy):
            assert not sh(root, "log", "--all", "-Sby hand", "--format=%s")
            assert not sh(root, "status", "--porcelain")


def test_a_branch_that_is_no_base_stops_the_run_before_the_phase():
    """A repo that the run sees for the first time on somebody's own branch, or on
    none. Taken for the base, that went out. The resume looks again."""
    for act, why in ((branches, "mine is checked out there, which has no "
                                "upstream"),
                     (detaches, "no branch is checked out there")):
        with the_run() as d:
            not_begun_on(d)
            act(d)
            append_phase("2", "The chart", "../Deploy")(d.r)
            for _ in range(2):
                assert (d.runs if _ else resumed)(
                    *([] if _ else [d]), **({"at": "phases"} if _ else {})) == 3
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert bail["reason"] == "blocked" and why in bail["details"]
                assert str(d.deploy) not in load_state(d.slice_dir)["bases"]
            sh(d.deploy, "checkout", "-q", "main")
            assert resumed(d, [(*V["exec_done"], commits_all(
                d.deploy, "new.yaml")), V["review_signoff"], V["doc_done"],
                V["test_clean"]]) == 0 and not d.r.script
            assert real_log(d.deploy, "origin/main") == [
                "session: new.yaml", "init"]


class Reads(Loop):
    """The full test run and Delivery's gate as a suite has them: red on what the
    slice committed in App, and green on what somebody made of it."""

    @staticmethod
    def _red(root):
        page = Path(root) / "src" / "slice.py"
        return page.exists() and page.read_text() == "local\n"

    def _run_doc_gate(self, ds, *args, root=None, **kw):
        self.delivery_gates = [not self._red(root)]
        return super()._run_doc_gate(ds, *args, root=root, **kw)

    def _run_sweep_cmd(self, root, *args, **kw):
        self.sweep_reds = {SUITE} if self._red(root) else set()
        return super()._run_sweep_cmd(root, *args, **kw)


def test_the_full_test_run_reads_the_commits_that_go_out():
    """It was green on an edit that somebody had in the tree, and Delivery's gate
    runs nothing again where nothing was committed since. Its test-fixer is sent
    into a tree with the slice's work alone."""
    with door(config=CONF, loop=Reads, ahead=("App",)) as d:
        d.r.state["gate_sweep"] = None
        append_phase("2", "The chart", "../Deploy")(d.r)

        def works(loop):
            by_path(d.deploy, "new.yaml")(loop)
            (d.app / "src" / "slice.py").write_text(BY_HAND)

        def repairs(loop):
            (d.app / "src" / "slice.py").write_text("repaired\n")
            sh(d.app, "commit", "-qam", "session: the red repaired")

        assert d.runs([(*V["exec_done"], works),
                       fixer("clean", "in_slice", repairs), V["review_signoff"],
                       V["doc_done"], V["test_clean"]], at="phases") == 0
        assert not d.r.script
        assert real_log(d.app, "origin/main") == [
            "session: the red repaired", "local: src/slice.py", "init"]
        is_aside_alone(d, d.app, "by hand")


def test_delivery_gates_the_commit_that_it_pushes():
    """It ran on what was checked out, somebody's edit or their branch, and pushed
    the base: a red commit went out. Theirs comes in as Delivery begins, or while
    it follows a build."""
    def edit(root):
        (root / "src" / "slice.py").write_text(BY_HAND)

    def branch(root, name="mine"):
        sh(root, "checkout", "-q", "-b", name)
        edit(root)
        sh(root, "commit", "-qam", name)

    for act, code in ((edit, 4), (branch, 4),
                      (lambda root: branch(root, "phase/075-fixes"), 3)):
        with door(config=CONF, loop=Reads, ahead=("App",)) as d:
            def prep(loop, act=act, d=d):
                deliver = loop._deliver
                loop._deliver = lambda: (act(d.app), deliver())[1]

            assert d.runs([V["doc_done"], fixer("issues", "unplaced")],
                          at="docs", prep=prep) == code
            assert real_log(d.app, "origin/main") == ["init"]
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == ("red_question" if code == 4
                                      else "blocked")


# -- a commit, and another branch ----------------------------------------------

def test_a_commit_over_a_stop_in_a_test_fixers_round_is_no_part_of_it():
    """Its session had committed nothing as it was stopped. The round was taken
    back from where it began, and the commit with it, also one that amended what
    stood there. One made on top of the session's own cannot stay without that,
    and has a branch."""
    for at, begun, amends in (
            ("sweep", False, False), ("delivery", False, False),
            ("sweep", False, True), ("sweep", True, False)):
        with the_run() as d:
            def tries(loop, d=d):
                commits_all(d.app, "src/a_try.py")(loop)

            assert stopped_at(d, at, [at_work(
                "test-fixer", *([tries] if begun else []))]) == 130
            if amends:
                (d.app / "src" / "slice.py").write_text("amended by hand\n")
                sh(d.app, "commit", "-qa", "--amend", "-m", "amended")
            else:
                local_commit(d.app, "src/by_hand.py")
            sha = d.head(d.app)

            def hands_back(loop, d=d, begun=begun):
                if not begun:
                    tries(loop)
                mine = sh(d.app, "log", "--format=%H", "--grep=^session:")
                (d.slice_dir / "test_fixer_result_r1.json").write_text(
                    json.dumps({"outcome": "issues", "placed": "unplaced",
                                "summary": "measured",
                                "commits": reported(d.app, mine)}))

            assert resumed(
                d, [fixer("issues", "unplaced", hands_back), *rest(at)],
                **({"sweep_reds": {SUITE}} if at == "sweep" else {})
            ) == 0 and not d.r.script
            assert real_log(d.app, "origin/main") == [
                *(["amended"] if amends else
                  [*([] if begun else ["local: src/by_hand.py"]),
                   "local: src/slice.py"]), "init"]
            assert [c["sha"] for row in put_asides(d.slice_dir)[0]
                    for c in row["commits"]] == ([sha] if begun else [])


def amended_below(root, *words, path="src/slice.py"):
    """The slice's commit in `root`, the first over origin's, with another text
    at `path`, and what stood on it on top again, as an interactive rebase leaves
    it."""
    first, *on_top = sh(root, "rev-list", "--reverse", "origin/main..HEAD").split()
    on = sh(root, "rev-parse", "--abbrev-ref", "HEAD")
    sh(root, "checkout", "-q", "--detach", first)
    (root / path).write_text("taken out by hand\n")
    sh(root, "commit", "-qa", "--amend", *(words or ["--no-edit"]))
    for sha in on_top:
        sh(root, "cherry-pick", sha)
    sh(root, "checkout", "-q", "-B", on)


def hands_back(d, outcome="issues"):
    """The test-fixer, taken up again: its attempt is its own by the sha that the
    rewrite gave it."""
    def effect(loop):
        mine = sh(d.app, "log", "--format=%H", "--grep=^session:")
        [verdict] = d.slice_dir.glob("test_fixer_result_r*.json")
        verdict.write_text(json.dumps({
            "outcome": outcome, "placed": "unplaced", "summary": "measured",
            "commits": reported(d.app, mine)}))
        loop.sweep_reds.clear()
    return fixer(outcome, "unplaced", effect)


def test_a_test_fixers_round_puts_back_no_history_that_was_rewritten():
    """It was taken back to where it had begun, and the text that somebody had
    taken out of the slice's commit went out: behind a commit of the session's, or
    after a kill, with one or without."""
    for at, killed, tried in (
            ("sweep", False, True), ("sweep", True, True),
            ("sweep", True, False), ("delivery", False, True),
            ("delivery", True, True)):
        with the_run() as d:
            assert stopped_at(d, at, [at_work("test-fixer", *(
                [commits_all(d.app, "src/a_try.py")] if tried else []),
                killed=killed)]) == 130
            amended_below(d.app)
            assert resumed(d, [hands_back(d), *rest(at)], **(
                {"sweep_reds": {SUITE}} if at == "sweep" else {})) == 0, (
                at, killed, tried)
            assert real_log(d.app, "origin/main") == ["local: src/slice.py",
                                                      "init"]
            assert sh(d.app, "show", "origin/main:src/slice.py") \
                == "taken out by hand"
            assert put_asides(d.slice_dir) == ([], [])


def test_a_round_whose_beginning_nobody_can_find_stops_the_run():
    """Another author's date and other words: which commit it is by now is the
    operator's to say. What the last driver took down stands until then."""
    with the_run() as d:
        assert stopped_at(d, "sweep", [at_work(
            "test-fixer", commits_all(d.app, "src/a_try.py"),
            lambda loop: sh(d.app, "commit", "-q", "--amend", "--no-edit",
                            "--date", "2002-01-01T00:00:00Z"))]) == 130
        stood = load_state(d.slice_dir)["stood"]
        amended_below(d.app, "-m", "in other words", "--date",
                      "2001-01-01T00:00:00Z")
        for _ in range(2):
            assert resumed(d, sweep_reds={SUITE}) == 3
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "blocked"
            assert "`head_before`" in bail["details"]
            state = load_state(d.slice_dir)
            assert state["stood"] == stood
        state["base_dispatches"][-1]["head_before"] = d.head(d.app, "main~1")
        (d.slice_dir / "state.json").write_text(json.dumps(state))
        assert resumed(d, [hands_back(d), *rest("sweep")],
                       sweep_reds={SUITE}) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == ["in other words", "init"]


def test_a_branch_somebody_checked_out_over_a_stop_stays_theirs():
    """The run's own is checked out again. The test-fixer committed on theirs,
    and Delivery's gate ran on it in place of what goes out."""
    for at in ("sweep", "delivery"):
        with the_run() as d:
            assert stopped_at(
                d, at, [at_work("test-fixer")] if at == "sweep" else (),
                prep=lambda loop: loop.gate_at.update({1: gone()})) == 130
            sh(d.app, "checkout", "-q", "-b", "mine")
            local_commit(d.app, "src/mine.py")
            on = []

            def sees(loop, d=d, on=on):
                on.append(sh(d.app, "branch", "--show-current"))

            assert resumed(
                d, [*([fixer("clean", "in_slice", commits_all(d.app))]
                      if at == "sweep" else []), *rest(at)],
                prep=lambda loop, sees=sees: loop.gate_at.update({1: sees}),
                **({"sweep_reds": {SUITE}} if at == "sweep" else {})
            ) == 0 and not d.r.script
            assert on == ["main"]
            assert real_log(d.app, "origin/main") == [
                *(["session: src/fix.py"] if at == "sweep" else []),
                "local: src/slice.py", "init"]
            assert real_log(d.app, "mine") == [
                "local: src/mine.py", "local: src/slice.py", "init"]
            assert put_asides(d.slice_dir) == ([], [])


def test_a_checkout_left_on_an_older_commit_loses_none_of_the_slices():
    """A look at one, over a stop before the test-fixer had a session: its round
    was counted from there, and its `issues` set the base back to that."""
    with the_run() as d:
        assert stopped_at(d, "sweep", prep=cut("run_kc_session")) == 130
        sh(d.app, "checkout", "-q", "--detach", "main~1")
        assert resumed(d, [fixer("issues", "unplaced"), *rest("sweep")],
                       sweep_reds={SUITE}) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == ["local: src/slice.py",
                                                  "init"]
        assert sh(d.app, "branch", "--show-current") == "main"
        assert put_asides(d.slice_dir) == ([], [])


def test_a_commit_on_a_detached_head_over_a_stop_has_a_branch():
    """On none, it was gone with the next checkout and nobody was told."""
    with the_run() as d:
        assert d.runs([at_work("doc-writer")], at="docs") == 130
        sh(d.app, "checkout", "-q", "--detach")
        sha = local_commit(d.app, "src/by_hand.py")
        assert resumed(d, [(*V["doc_done"], commits_all(d.app, "docs/app.md")),
                           V["test_clean"]]) == 0 and not d.r.script
        assert real_log(d.app, "origin/main") == [
            "session: docs/app.md", "local: src/slice.py", "init"]
        [row], [event] = put_asides(d.slice_dir)
        assert d.head(d.app, row["branch"]) == sha
        assert row["branch"] in "\n".join(event["body"])
        assert close_out_routes.route(event)[0] == "operator:risk"


def test_what_puts_a_blocked_fixer_right_over_the_gates_second_run_stays():
    """The gate runs again while the round stands open on record, and stopped
    there. The resume took the round back once more: the commit that lets the
    gate through was off the base, and an edit was thrown away (blocking 1 of
    the review of W6b)."""
    for ends in ("timeout", gone(), gone(killed=True)):
        with the_run() as d:
            past = ends == "timeout"
            assert stopped_at(
                d, "delivery", [fixer("blocked")],
                delivery_gates=[False, *(["timeout"] if past else [])],
                prep=lambda loop, at=({} if past else {2: ends}):
                    loop.gate_at.update(at)) == (3 if past else 130)
            local_commit(d.app, "src/by_hand.py")
            assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
            assert real_log(d.app, "origin/main") == [
                "local: src/by_hand.py", "local: src/slice.py", "init"]
            assert put_asides(d.slice_dir) == ([], [])
            # the green is that commit's, and no second look at the red
            assert not entries(d, "was blocked on")

    # behind that run's green, which is not made again and has its event
    with the_run() as d:
        assert stopped_at(d, "delivery", [fixer("blocked")],
                          delivery_gates=[False, True],
                          prep=cut("_mark_fixer_row", killed=True)) == 130
        (d.app / "src" / "slice.py").write_text("by hand\n")
        assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
        is_aside_alone(d, d.app, "by hand")
        assert len(entries(d, "was blocked on")) == 1
    # also where a commit moved the tree since: the resume ended on it
    for killed in (True, False):
        with the_run() as d:
            assert stopped_at(d, "delivery", [fixer("blocked")],
                              delivery_gates=[False, True],
                              prep=cut("_mark_fixer_row", killed=killed)) == 130
            local_commit(d.app, "src/by_hand.py")
            assert resumed(d, [V["test_clean"]]) == 0 and not d.r.script
            assert real_log(d.app, "origin/main")[0] == \
                "local: src/by_hand.py"
            assert len(entries(d, "was blocked on")) == 1


def test_a_stop_in_the_fixes_pass_is_looked_over_in_its_test_fixers_round():
    """The round was finished over whatever lay on the pass's branch by then: a
    commit was taken back with it, and an edit thrown away. What a person left
    there stops the pass, at each command until they put it away, and after a
    kill, where nobody can tell whose it is, the session is told where it
    went."""
    ends = {"script": [fixer("issues", "in_slice")], "delivery_gates": [False]}
    for left in ("a commit", "an edit", "an edit, killed"):
        with fixing(delivery_gates=[False] * 2) as p:
            root, killed = p.repos[APP], left.endswith("killed")
            for _ in range(2):      # as the last driver left it, not the first
                p.ends_at(130, prep=cut_short())
            if left == "a commit":
                local_commit(root, "src/by_hand.py")
            else:
                (root / "b.txt").write_text("by hand\n")
            if killed:
                forgets(p)
            if left == "an edit":
                for _ in range(2):
                    assert str(root) in p.stops(3, "blocked")["details"]
                    assert (root / "b.txt").read_text() == "by hand\n"
                sh(root, "stash", "-q")
            if left == "a commit":      # the gate is green on it
                assert p.delivers(**ends) == {"B1": "landed"}
                assert p.out(APP) == [fix("B1"), "local: src/by_hand.py"]
            else:
                assert p.delivers(**ends) == {"B1": "carded"}
                assert p.kept_on_its_branch(APP, fix("B1"))
            [prompt] = prompts(p.r, "test-fixer")
            assert (AS_LEFT in prompt) is not killed
            rows, _ = put_asides(p.slice_dir)
            assert len(rows) == killed
            for row in rows:
                assert "+by hand" in Path(row["patch"]).read_text()
                assert row["patch"] in prompt


def forgets(p):
    """The driver of the pass was killed: it took nothing down."""
    state = p.state
    del state["exit"]
    state.pop("stood", None)
    (p.slice_dir / "state.json").write_text(json.dumps(state))


def test_the_fixes_passs_branch_gets_no_text_back_that_was_taken_out_of_it():
    """Its test-fixer's round was taken back to the old commit of the fix."""
    for killed in (False, True):
        with fixing(delivery_gates=[False] * 2) as p:
            p.ends_at(130, prep=cut_short(testkit_delivery.fixes()))
            amended_below(p.repos[APP], path="a.txt")
            if killed:
                forgets(p)
            # the gate is green on what they made of it
            assert p.delivers(script=[fixer("issues", "in_slice")]) \
                == {"B1": "landed"}
            assert p.out(APP) == [fix("B1")]
            assert sh(p.repos[APP], "show", "origin/main:a.txt") \
                == "taken out by hand"


def test_an_edit_there_as_the_pass_stopped_with_no_session_open_stops_it():
    def edits_and_ends(loop):
        def spawn(*_, **kw):
            (loop.repo_root / "b.txt").write_text("by hand\n")
            raise KeyboardInterrupt
        loop._spawn = spawn

    with fixing(delivery_gates=[False] * 2) as p:
        p.ends_at(130, prep=edits_and_ends)
        for _ in range(2):
            assert "uncommitted changes" in p.stops(3, "blocked")["details"]
            assert (p.repos[APP] / "b.txt").read_text() == "by hand\n"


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
