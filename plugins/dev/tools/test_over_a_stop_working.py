"""Tests for over_a_stop.py: what a person did in the run's repos while the run was at work, beside
a phase's gate and in a repo that it comes to work in. Git is real.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_over_a_stop_working.py` or via pytest.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import slice_commits  # noqa: E402
from testkit_delivery import door, fixer, logged  # noqa: E402
from testkit_git import real_log, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_over_a_stop import (  # noqa: E402
    CHART,
    CONF,
    SUITE,
    Loop,
    at_work,
    commits_all,
    cut,
    is_aside_alone,
    phase_two,
    resumed,
    stands,
    the_run,
)
from testkit_slice import append_phase, load_state, put_asides  # noqa: E402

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
