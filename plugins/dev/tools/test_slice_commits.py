"""Tests for slice_commits — which commits are the slice's, whatever a rebase
made of them, which pushes took them out, and the commits a phase made that no
verdict names, in real git, each repo with a bare origin of its own.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_slice_commits.py` or via pytest.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import slice_commits  # noqa: E402
import test_delivery as td  # noqa: E402
import test_run_loop as t  # noqa: E402
from test_over_a_stop import Loop  # noqa: E402
from test_run_loop import PROJECT, V, sh  # noqa: E402


def change(root, path, text, subject=None):
    file = Path(root) / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    sh(root, "add", path)
    sh(root, "commit", "-qm", subject or f"changes {path}")
    return sh(root, "rev-parse", "HEAD")


def entry(root, sha, **more):
    return {"repo": str(root), "sha": sha, **more}


# -- a commit, whatever sha it has ---------------------------------------------

PAGE = "one\ntwo\nthree\nfour\nfive\n"


def test_a_commit_is_known_again_after_a_rebase_beside_a_changed_line():
    """`git cherry` calls it new, since its patch has another context."""
    with td.door(ahead=()) as d:
        change(d.app, "page.md", PAGE)
        sh(d.app, "push", "-q")
        old = change(d.app, "page.md", PAGE.replace("four", "4"))
        sh(d.app_far, "pull", "-q")
        t.pushed(d.app_far, "page.md", PAGE.replace("one", "1"))
        sh(d.app, "pull", "-q", "--rebase")
        new = d.head(d.app)
        assert new != old
        assert sh(d.app, "cherry", old, "main").startswith("+")
        theirs = sh(d.app, "rev-parse", "main~1")
        assert slice_commits.same(d.r, d.app, [old], [theirs, new]) == {new}
        # an amend keeps it too, and other words make it another commit
        sh(d.app, "commit", "-q", "--amend", "--no-edit", "--allow-empty")
        assert slice_commits.same(d.r, d.app, [old], [d.head(d.app)])
        sh(d.app, "commit", "-q", "--amend", "-m", "other words")
        assert not slice_commits.same(d.r, d.app, [old], [d.head(d.app)])


def test_two_alike_on_one_line_of_history_are_two():
    """Made in one second, by one author and under one subject."""
    with td.door(ahead=()) as d:
        first = change(d.app, "a.py", "1\n", "a fix")
        second = change(d.app, "a.py", "2\n", "a fix")
        assert not slice_commits.same(d.r, d.app, [first], [second])
        assert slice_commits.same(
            d.r, d.app, [first, "f" * 40], [first, second]) == {first}


# -- the pushes ----------------------------------------------------------------

def test_the_pushes_out_of_the_checkout_are_told_from_those_made_elsewhere():
    with td.door(ahead=()) as d:
        start = d.head(d.app)
        one = change(d.app, "a.py", "1\n")
        two = change(d.app, "b.py", "2\n")
        d.r.state["phases"]["1"]["landed"] = {
            "root": str(d.app), "base": start, "head": two}
        sh(d.app, "push", "-q", "origin", "main")
        sh(d.app_far, "pull", "-q")
        t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app, "pull", "-q")
        # nor is the one from before the slice, which the log has as well
        assert slice_commits.pushes(d.r, d.app, "main") == [(start, two)]
        assert slice_commits.sent(d.r, d.app, "main") == {one, two}


def test_where_no_phase_made_anything_the_runs_begin_is_the_bound():
    with td.door(ahead=()) as d:
        assert d.r._slice_start(d.deploy) is None
        assert slice_commits.pushes(d.r, d.deploy, "main")
        d.r.state["created_at"] = "2099-01-01T00:00:00+00:00"
        assert not slice_commits.pushes(d.r, d.deploy, "main")


# -- the commits nobody reported -----------------------------------------------

def merged(d, pid="2"):
    """Phase `pid`, which landed nothing in its Target, as it merges."""
    ps = d.r.state["phases"][pid] = {"status": "merged",
                                     "target": PROJECT}
    slice_commits.find(d.r, pid, ps)
    return [(Path(e["repo"]).name, e["sha"], e.get("unreported", False))
            for e in ps.get("outside_commits") or ()]


def test_what_came_into_a_base_and_is_on_no_record_goes_on_the_phases():
    """A commit its verdict left out went out in no diff file and with no word
    (AIWF-342). What a session reported and what origin brought is no such
    one, nor one that stood there before."""
    with td.door() as d:
        slice_commits.watch(d.r, [d.app, d.deploy])
        assert merged(d) == []
        silent = change(d.deploy, "chart.yaml", "key: 1\n")
        said = change(d.deploy, "more.yaml", "key: 2\n")
        d.r.state["base_dispatches"] = [
            {"role": "test-fixer", "round": 1, "commits": [
                entry(d.deploy, said)]}]
        t.pushed(d.deploy_far, "src/theirs.py", "x = 1\n")
        sh(d.deploy, "pull", "-q", "--rebase")
        silent = sh(d.deploy, "rev-parse", "main~1")
        assert merged(d, "3") == [("Deploy", silent, True)]
        assert merged(d, "4") == [], "each once"
        assert slice_commits.mine(d.r, d.deploy, [silent])
        assert not slice_commits.mine(d.r, d.deploy, [silent], found=False)


def test_a_commit_that_was_pushed_before_the_phase_merged_is_found_too():
    with td.door(ahead=()) as d:
        slice_commits.watch(d.r, [d.deploy])
        sha = change(d.deploy, "chart.yaml", "key: 1\n")
        sh(d.deploy, "push", "-q", "origin", "main")
        assert merged(d) == [("Deploy", sha, True)]


def test_nothing_is_looked_for_where_other_sessions_commit():
    """In a shared repo and the spec repo their commits come the whole time."""
    with td.door() as d:
        d.r._is_shared = lambda root: Path(root) == d.deploy
        slice_commits.watch(d.r, [d.deploy, d.r.spec_root])
        change(d.deploy, "chart.yaml", "key: 1\n")
        change(d.r.spec_root, "page.md", "said\n")
        assert merged(d) == [] and d.r.state["base_seen"] == {}


# -- a phase's commits outside its Target, in a whole run ----------------------

@contextlib.contextmanager
def world(tail=(), body="", phases=None, origins=True, **config):
    """A slice whose P1 works on App, with a sibling Lib that no phase targets
    but where `phases` says so. Yields (what a run of the script is, App, Lib,
    the slice's folder)."""
    with tempfile.TemporaryDirectory() as tmp, t.plain_git():
        tmp = Path(tmp).resolve()
        slice_dir, repo = t.make_slice(
            tmp, phases=phases or [("1", "Backend", PROJECT, False, body)],
            config=td.conf(deploy=(), lease=False, **config))
        lib = t.make_sibling(tmp, name="Lib")
        specs = tmp / "specs"
        shutil.rmtree(lib / ".git", ignore_errors=True)
        shutil.rmtree(specs / ".git")
        for where in (specs, repo, lib):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init", "--allow-empty")
        t.with_origin(tmp, repo)
        if origins:
            t.with_origin(tmp, lib)

        def run(script, cls=t.FetchingLoop, **kw):
            r = cls(slice_dir, script, repo_root=repo, **kw)
            code = td.quiet(lambda: t.run_to_exit(r))
            r._slice_lock.release()
            return r, code
        yield run, repo, lib, slice_dir


def writes(repo, elsewhere, report=True):
    """The code-writer: a commit on its branch in `repo`, and one in
    `elsewhere`, which its verdict names given `report`."""
    verdict = {**V["exec_done"][1]}

    def effect(loop):
        change(repo, "src/work.py", "done\n")
        sha = change(elsewhere, "src/fix.py", "fixed\n", "fix it next door")
        if report:
            verdict["commits"] = [entry(elsewhere, sha)]
            for path in loop.slice_dir.glob("phases/P1/executor_result_r1.json"):
                path.write_text(json.dumps(verdict))    # the real `_spawn`'s
    return ("code-writer", verdict, effect)


def test_a_commit_in_a_repo_no_phase_targets_goes_out_with_the_slice():
    """It was on no origin at the run's end, and nobody was told. Left out of
    the verdict it had no row in the review's file either, where the repo is
    one the plan names."""
    for report in (True, False):
        phases = None if report else [
            ("1", "Backend", PROJECT, False, ""),
            ("2", "The library", "../Lib", False, "")]
        with world(phases=phases) as (run, repo, lib, slice_dir):
            more = [] if report else [(*V["exec_done"], lambda loop: change(
                lib, "src/more.py", "more\n"))]
            r, code = run([writes(repo, lib, report), *more,
                           V["review_signoff"], V["test_clean"]])
            assert code == 0 and not r.script
            sh(lib, "fetch", "-q")
            assert sh(lib, "rev-parse", "origin/main") == \
                sh(lib, "rev-parse", "main")
            state = t.load_state(slice_dir)
            assert state["bases"][str(lib)] == "main"
            text = (slice_dir / "review" / "diff_r1" / "Lib.diff").read_text()
            assert "+fixed" in text
            assert ("NO VERDICT NAMES" in text) is not report
            [review] = t.reviews_of(r)
            assert ("NO VERDICT NAMES" in review) is not report
            [told] = td.prompts(r, "test-agent")
            assert f"{lib}: `" in told and "NO COMMAND FOLLOWS" in told


def test_a_commit_the_run_cannot_push_is_an_action_of_the_operators():
    with world(origins=False) as (run, repo, lib, slice_dir):
        r, code = run([writes(repo, lib), V["review_signoff"],
                       V["test_clean"]])
        assert code == 0 and not r.script
        assert str(lib) not in t.load_state(slice_dir)["bases"]
        [action] = [e for e in json.loads((
            slice_dir / "close-out.json").read_text())["entries"]
            if e["kind"] == "action"]
        assert action["headline"].startswith("Take P1's commit ")
        assert "that repo has no `origin`" in " ".join(action["body"])


def last_week(root, path="src/waits.py", subject="073: held"):
    """A commit that stood there before the run."""
    then = "2020-01-01T00:00:00Z"
    change(root, path, "waits\n", subject)
    subprocess.run(["git", "commit", "-q", "--amend", "--no-edit", "--date", then],
                   cwd=root, check=True,
                   env={**os.environ, "GIT_COMMITTER_DATE": then})
    return sh(root, "rev-parse", "HEAD")


def test_what_waits_beside_a_phases_commit_does_not_go_out_with_it():
    """Another slice's commit, which its plan held back, or a person's of last
    week: the phase made the repo one of the run's, and the push took them all
    out. A repo that a later phase targets may be ahead, as preflight lets it."""
    for targeted in (False, True):
        phases = [("1", "Backend", PROJECT, False, ""),
                  ("2", "The library", "../Lib", False, "")]
        with world(phases=phases if targeted else None) as (
                run, repo, lib, slice_dir):
            held = last_week(lib)
            more = [(*V["exec_done"], lambda loop, lib=lib: change(
                lib, "src/more.py", "more\n"))] if targeted else []
            # the real `_spawn`, which puts down when each round began
            r, code = run([writes(repo, lib), *more, V["review_signoff"],
                           V["test_clean"]], cls=Loop)
            assert code == 0 and not r.script
            sh(lib, "fetch", "-q")
            out = held in sh(lib, "rev-list", "origin/main").split()
            state = t.load_state(slice_dir)
            assert out is targeted is (str(lib) in state["bases"])
            told = [e for e in json.loads((
                slice_dir / "close-out.json").read_text())["entries"]
                if e["kind"] == "action"]
            assert len(told) == (not targeted)
            if told:
                said = t.flat(" ".join(told[0]["body"]))
                assert f"`{held[:12]}` 073: held" in said
                assert "made before the phase" in said
            assert "+fixed" in (slice_dir / "review" / "diff_r1"
                                / "Lib.diff").read_text()


def touched(d, root, sha, targets=()):
    """What `_touch` says of phase 2's commit `sha` in `root`, which is no repo
    of the run's yet, and the base that it then has."""
    d.r.state["bases"].pop(str(root), None)
    d.r.state["target_roots"] = list(map(str, targets))
    return d.r._touch("2", root, sha), d.r.state["bases"].get(str(root))


def began(d):
    """Phase 2's first round began a day after `last_week`."""
    d.r.state["history"] = [{"phase": "2", "role": "code-writer",
                             "started_at": "2020-01-02T00:00:00+00:00"}]


def test_what_waits_is_told_by_what_origin_has_and_by_the_phases_time():
    with td.door(ahead=()) as d:
        began(d)
        # its own, one that no verdict names among them
        change(d.deploy, "a.py", "1\n")
        sha = change(d.deploy, "b.py", "2\n")
        assert touched(d, d.deploy, sha) == (None, "main")
        # what waited is out by now, and only the ref of this clone is old
        sh(d.deploy, "reset", "-q", "--hard", "HEAD~2")
        last_week(d.deploy)
        sha = change(d.deploy, "c.py", "3\n")
        why, base = touched(d, d.deploy, sha)
        assert "main there has 1 commit(s) that origin lacks" in why
        assert base is None
        far = sh(d.deploy, "remote", "get-url", "origin")
        sh(d.deploy, "push", "-q", far, "main~1:main")
        assert touched(d, d.deploy, sha) == (None, "main")
        # with no way to origin it goes by the refs it has, and stops nothing
        sh(d.deploy, "remote", "set-url", "origin", f"{far}-gone")
        assert touched(d, d.deploy, sha) == (None, "main")
        last_week(d.deploy, "src/again.py")
        why, _ = touched(d, d.deploy, change(d.deploy, "d.py", "4\n"))
        assert "main there has 1 commit(s) that origin lacks" in why
        assert td.logged(d, "origin not fetched in Deploy")


def test_a_base_that_origin_has_no_branch_of_waits_by_all_that_origin_has():
    """What stands on any branch there is out. Its upstream is main, as `checkout
    -b` from origin's main leaves it."""
    for waits in (False, True):
        with td.door(ahead=()) as d:
            began(d)
            sh(d.deploy, "checkout", "-q", "-b", "next", "origin/main")
            if waits:
                last_week(d.deploy)
            sha = change(d.deploy, "a.py", "1\n")
            why, base = touched(d, d.deploy, sha)
            assert base == (None if waits else "next")
            assert (why or "").count("next there has 1 commit(s)") == waits


def test_a_commit_on_somebodys_branch_makes_no_base_of_it():
    """Where the plan targets the repo later, its base is what the run found it
    on, and else a branch that preflight takes for one."""
    with td.door(ahead=()) as d:
        began(d)
        slice_commits.watch(d.r, [])
        sh(d.deploy, "checkout", "-q", "-b", "mine")
        sha = change(d.deploy, "a.py", "1\n")
        assert touched(d, d.deploy, sha) == (
            "mine is checked out there, which has no upstream", None)
        d.r.state["base_seen"][str(d.deploy)] = ["main", d.head(d.deploy)]
        assert touched(d, d.deploy, sha, [d.deploy]) == (
            "it is not on main, that repo's base", None)


def test_the_commit_before_the_slice_is_below_what_a_phase_made_next_door():
    """A red that a phase made outside its Target was "1 older than the
    slice", and went out. The spec repo has no such row: each session commits
    there."""
    with td.door(ahead=()) as d:
        start = d.head(d.deploy)
        next_door = change(d.deploy, "src/fix.py", "fixed\n")
        specs = change(d.r.spec_root, "page.md", "said\n")
        phases = d.r.state["phases"]
        phases["1"]["outside_commits"] = [
            entry(d.deploy, next_door), entry(d.r.spec_root, specs)]
        own = change(d.deploy, "src/own.py", "own\n")
        phases["2"] = {"status": "merged", "target": "../Deploy", "landed": {
            "root": str(d.deploy), "base": next_door, "head": own}}
        starts = d.r._slice_starts()
        assert starts[str(d.deploy)] == start
        assert str(d.r.spec_root) not in starts
        assert d.r._landed_here(d.deploy)[0] == [
            (start, next_door), (next_door, own)]


def test_the_commit_before_the_slice_is_found_again_and_not_counted():
    """The base had two of its own before the slice, and origin has one of them
    under another sha by now: the rebase drops it, and the slice's first commit
    was taken for the last of the two."""
    with td.door(ahead=()) as d:
        change(d.app, "x.py", "x\n", "picked elsewhere")
        change(d.app, "y.py", "y\n", "before the slice")
        before = d.head(d.app)
        landed = change(d.app, "src/slice.py", "s\n", "the slice's")
        d.r.state["phases"]["1"]["landed"] = {
            "root": str(d.app), "base": before, "head": landed}
        t.pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app_far, "fetch", "-q", str(d.app), "main")
        sh(d.app_far, "cherry-pick", "FETCH_HEAD~2")
        sh(d.app_far, "push", "-q", "origin", "main")
        d.r._take_test_origin()
        assert sh(d.app, "log", "-1", "--format=%s",
                  d.r._slice_start(d.app)) == "before the slice"


def test_a_phase_whose_commit_changes_nothing_of_the_slices_landed_nothing():
    """A fix phase that refuted its findings had a second review where it
    reported its done-record's commit, or one that is nowhere."""
    with td.door(ahead=()) as d:
        head = d.head(d.app)
        note = change(d.r.spec_root, "slices/074_test_slice/notes.md", "n\n")
        ps = d.r.state["phases"]["1"]
        ps["landed"] = {"root": str(d.app), "base": head, "head": head}
        for made, empty in (([entry(d.r.spec_root, note)], True),
                            ([entry(d.app, "f" * 40)], True),
                            ([entry(d.r.spec_root, change(
                                d.r.spec_root, "page.md", "said\n"))], False)):
            ps["outside_commits"] = made
            assert d.r._landed_empty("1") is empty, made


def rounds(d, tmp, *verdicts, **ps):
    """`_keep_outside` over the verdicts on disk of phase 2's rounds."""
    for n, commits in enumerate(verdicts, 1):
        (Path(tmp) / f"executor_result_r{n}.json").write_text(
            json.dumps({"outcome": "done", "commits": commits}))
    ps = {"executor_rounds": len(verdicts), **ps}
    d.r._keep_outside("2", ps, Path(tmp), d.r._resolve_target(PROJECT), "main")
    return ps


def test_a_verdict_that_a_stop_kept_from_being_read_is_read_by_the_next():
    """The commit was on no record, and the verdict on disk named it."""
    with td.door(ahead=()) as d, tempfile.TemporaryDirectory() as tmp:
        one = change(d.deploy, "a.py", "1\n")
        two = change(d.deploy, "b.py", "2\n")
        ps = rounds(d, tmp, [entry(d.deploy, one)], [entry(d.deploy, two)])
        assert [e["sha"] for e in ps["outside_commits"]] == [one, two]
        assert ps["outside_read"] == 2
        again = rounds(d, tmp, [entry(d.deploy, one)], [entry(d.deploy, two)],
                       outside_read=1)
        assert [e["sha"] for e in again["outside_commits"]] == [two]


def test_another_sessions_older_commit_named_by_mistake_is_left_out():
    """In a shared repo it sent the base out with all that stood on it."""
    with td.door(ahead=()) as d, tempfile.TemporaryDirectory() as tmp:
        theirs = change(d.deploy, "a.py", "1\n")
        d.r.state["history"] = [{"phase": "2", "role": "code-writer",
                                 "started_at": "2099-01-01T00:00:00+00:00"}]
        assert "outside_commits" not in rounds(
            d, tmp, [entry(d.deploy, theirs)])
        d.r.state["history"][0]["started_at"] = "2020-01-01T00:00:00+00:00"
        assert rounds(d, tmp, [entry(d.deploy, theirs)])["outside_commits"]


def test_an_entry_of_another_shape_ends_no_start():
    with td.door(ahead=()) as d, tempfile.TemporaryDirectory() as tmp:
        ps = rounds(d, tmp, [{"repo": str(d.deploy), "sha": ["a", "list"]},
                             {"repo": str(d.deploy), "sha": "f" * 40}, 7])
        assert len(ps["outside_commits"]) == 3
        d.r.state["phases"]["2"] = {**ps, "status": "merged",
                                    "target": PROJECT}
        assert not slice_commits.own(d.r, d.deploy)
        assert d.deliver() is False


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
