"""Tests for run_sweep_owed.py: the full test run that stands, and the one made again.
"""

import contextlib
import io
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, plain_git, pushed, sh, with_origin  # noqa: E402
from testkit_lease import LeasedLoop, leased_slice, origin_loop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_script import fixes_the_suite, mends  # noqa: E402
from testkit_slice import (  # noqa: E402
    GEN_BAR_OPENING,
    append_phase,
    component_argv,  # noqa: E402
    flat,
    load_state,
    make_slice,
)
from testkit_sweep import sweep_fixer_records  # noqa: E402


def test_a_green_full_run_stands_over_what_a_test_round_commits():
    """The acceptance round commits mechanical residue and appends a phase,
    whose merge moves the head once more: neither has the suites run again, and
    the next acceptance round is told that the tree has moved since the run."""
    def commits_and_appends(loop):
        loop.fake_git.head = "def456"
        append_phase("2", "The gap")(loop)

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "one gap"},
             commits_and_appends),
            (*V["exec_done"], lambda lp: setattr(lp.fake_git, "head",
                                                 "p2fix9")),
            V["review_signoff"], *TAIL,
        ]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.sweep_calls) == 3, "one full run"
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1
        assert state["gate_sweep"]["commits"] == {str(repo): "abc123"}
        first, second = (flat(p) for role, p in r.prompts
                         if role == "test-agent")
        moved = f"{repo.name} moved since that run"
        assert moved not in first and moved in second
        assert str(slice_dir / "sweeps" / "r1") in second


def test_a_green_full_run_stands_across_a_resume():
    """The heads match, or the tree moved while the run was stopped: the
    resume re-enters the test stage on the run on record."""
    for head in ("abc123", "def456"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            script = [V["exec_done"], V["review_signoff"], V["doc_done"],
                      ("test-agent", {"outcome": "blocked",
                                      "summary": "stuck"})]
            r1 = ScriptedLoop(slice_dir, script, repo_root=repo)
            assert run_to_exit(r1) == 3
            assert len(r1.sweep_calls) == 3
            r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                              repo_root=repo)
            r2.fake_git.head = head
            assert run_to_exit(r2) == 0
            assert r2.sweep_calls == []


# -- a run made again after a red's fix ----------------------------------------
#
# PilotApp slice 008's driver was killed in a sweep that a commit made at the
# tail owed. What was done about a red is on record before the run it owes is
# made, so a resume makes that run and repeats nothing before it. None of it
# spends a generation.

def killed_at_sweep_call(loop, n):
    """The driver dies at its sweep command number `n` (from 0), as slice
    008's was killed from outside mid-sweep."""
    real = loop._run_sweep_cmd

    def cmd(*args, **kw):
        if len(loop.sweep_calls) == n:
            raise KeyboardInterrupt
        return real(*args, **kw)
    loop._run_sweep_cmd = cmd


def killed_in_the_resweep(slice_dir, repo):
    """A first run whose test-fixer committed the fix of a red suite, killed
    in the sweep that commit owes (its second command)."""
    r = ScriptedLoop(slice_dir, [V["exec_done"], ("test-fixer", {
        "outcome": "clean", "summary": "awaited it"}, fixes_the_suite)],
                     repo_root=repo, sweep_reds={(PROJECT, "test")})
    killed_at_sweep_call(r, 4)
    with contextlib.redirect_stderr(io.StringIO()):
        assert run_to_exit(r) == 130
    return r


def test_a_resume_in_the_resweep_makes_it_and_dispatches_no_second_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        killed_in_the_resweep(slice_dir, repo)
        state = load_state(slice_dir)
        assert state["run_phase"] == "sweep"
        assert sweep_fixer_records(state)[0]["as"] == "clean"

        r = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo)
        r.fake_git.head = "fix456"   # the fixer's commit is still there
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-reviewer", "doc-writer", "test-agent"]
        assert len(r.sweep_calls) == 3, "the fix is swept, once"
        state = load_state(slice_dir)
        assert state["generation"] == 0
        assert state["gate_sweep"]["commits"] == {str(repo): "fix456"}
        test_prompt = next(p for role, p in r.prompts if role == "test-agent")
        assert str(slice_dir / "sweeps" / "r3") in test_prompt
        assert GEN_BAR_OPENING in test_prompt


def test_a_fix_that_turns_another_row_red_has_that_red_routed():
    """The sweep on the fixer's commit holds a red of its own, and it goes the
    way of any: a red lint is a red phase, the run after it green, and no
    generation is spent."""
    def turns_the_lint_red(loop):
        loop.fake_git.head = "def456"
        loop.sweep_reds = {(PROJECT, "lint")}

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"],
            ("test-fixer", {"outcome": "clean", "summary": "awaited it"},
             turns_the_lint_red),
            (*V["exec_done"], mends()), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={(PROJECT, "test")})
        assert run_to_exit(r) == 0 and not r.script
        assert [role for role, *_ in r.spawned][:4] == [
            "code-writer", "test-fixer", "code-writer", "code-reviewer"]
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 3 and state["generation"] == 0
        assert state["gate_sweep"]["outcome"] == "green"
        [(pid, rec)] = state["red_phases"].items()
        assert (pid, rec["sweep"]) == ("2", 2)
        assert [row["verb"] for row in rec["rows"]] == ["lint"]


def test_a_phase_added_while_the_resweep_was_stopped_merges_before_it():
    """The operator's own, put in the plan while the run was down: the resume
    runs it first, and the run the fix owed is made once, on both."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r1 = killed_in_the_resweep(slice_dir, repo)
        append_phase("2", "The operator's own")(r1)

        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        r.fake_git.head = "fix456"
        assert run_to_exit(r) == 0
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "doc-writer", "test-agent"]
        assert len(r.sweep_calls) == 3
        state = load_state(slice_dir)
        assert state["known_phases"] == ["1", "2"]
        assert state["generation"] == 0


# -- a run made again for origin's commits ------------------------------------

def green_run_over(r, *repos):
    """A green full run on record over `repos` as they stand."""
    r.state.update(history=[], sweep_runs=1, gate_sweep={
        "run": 1, "outcome": "green", "green": True, "results": [],
        "commits": {str(root): sh(root, "rev-parse", "HEAD")
                    for root in repos}})


def test_origin_taken_into_a_repo_the_full_run_never_had_has_it_made_again():
    """A phase after the green run was the first to touch the sibling, so the
    run has no commit of it. Origin's commits there reach the push through
    the suites as they do anywhere."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _ = leased_slice(tmp)
        sib = Path(tmp) / "Sibling"
        (sib / ".kubecoder").mkdir(parents=True)
        (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
        sh(sib, "init", "-q", "-b", "main")
        sh(sib, "add", "-A")
        sh(sib, "commit", "-qm", "init")
        other = with_origin(tmp, sib)
        r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
        green_run_over(r, repo)
        assert r._full_run_for_push() and not r.swept, "it stands"
        local_commit(sib, "chart.yaml")
        pushed(other, "theirs.yaml", "theirs\n")
        assert r._take_test_origin() is True
        assert r._full_run_for_push()
        assert [(n, head) for n, head, _ in r.swept] == [
            (2, sh(sib, "rev-parse", "HEAD"))], "the sibling alone"
        assert set(r.state["gate_sweep"]["commits"]) == {str(repo), str(sib)}
        # a repo with no manifest has nothing for a run to cover
        shutil.rmtree(sib / ".kubecoder")
        r.state["gate_sweep"]["origin_since"] = [str(sib)]
        assert r._full_run_for_push() and len(r.swept) == 1


def test_a_run_made_again_for_origin_covers_the_repos_it_came_into():
    """Any other repo's rows, commit and trees stand as the run before had
    them, a red one the driver noted among them; so do the greens a later gate
    recorded there, which that repo's next gate takes. Of a run that held a
    red still, nothing stands."""
    if shutil.which("git") is None:
        return
    for red in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, _ = leased_slice(tmp)
            sib = Path(tmp) / "Sibling"
            (sib / ".kubecoder").mkdir(parents=True)
            (sib / ".kubecoder" / "project.yaml").write_text("projects: {}\n")
            sh(sib, "init", "-q", "-b", "main")
            sh(sib, "add", "-A")
            sh(sib, "commit", "-qm", "init")
            other = with_origin(tmp, sib)
            r = origin_loop(slice_dir, repo, sib, loop=LeasedLoop)
            r.state.update(history=[], run_phase="delivery")
            heads = r._sweep_heads([repo, sib])
            with contextlib.redirect_stdout(io.StringIO()):
                first = r._run_gate_sweep([repo, sib], heads)
                # what a gate since had green, on a tree of its own
                local_commit(repo, "src/fix.py")
                tree, argv = r._tree_now(repo), component_argv(PROJECT)
                r._note_greens(repo, tree, [(argv, "green", "log")],
                               "delivery-gate r1")
                if red:
                    first["results"][0].update(outcome="red", verb="lint")
                local_commit(sib, "chart.yaml")
                pushed(other, "theirs.yaml", "theirs\n")
                assert r._take_test_origin()
                r.swept.clear()
                assert r._full_run_for_push()
            again = r.state["gate_sweep"]
            ran = {str(sib), str(repo)} if red else {str(sib)}
            assert {head for _, head, _ in r.swept} == {
                sh(root, "rev-parse", "HEAD") for root in ran}
            assert again["run"] == 2
            assert r.state["run_phase"] == "delivery", "the wait's own"
            if red:
                assert "since" not in again
                continue
            assert again["commits"] == {
                str(repo): heads[str(repo)],
                str(sib): sh(sib, "rev-parse", "HEAD")}
            assert again["since"] == {str(repo.resolve()): 1}
            assert [row for row in again["results"]
                    if row["repo"] == str(repo)] == [
                row for row in first["results"] if row["repo"] == str(repo)]
            found = next(r._since_sweep(
                str(repo.resolve()), PROJECT, "test",
                r._green_rows(str(repo.resolve()), PROJECT, "test")))
            assert found[0] == tree and found[1]["run"] == "delivery-gate r1"


def test_origins_mark_is_on_record_before_the_base_moves():
    """Taken before the lease or at a phase's start, rebased or
    fast-forwarded: the full run is owed again, over a stop the moment git is
    done too, and is not where git left the base."""
    if shutil.which("git") is None:
        return
    for own, take in (
            (True, lambda r, repo: r._take_test_origin()),
            (True, lambda r, repo: r._sync_base("2", repo, "main")),
            (False, lambda r, repo: r._sync_base("2", repo, "main"))):
        for stopped in (False, True):
            with tempfile.TemporaryDirectory() as tmp, plain_git():
                slice_dir, repo, other = leased_slice(tmp)
                if own:
                    local_commit(repo, "src/local.py")
                tip = pushed(other, "src/one.py", "one = 1\n")
                sh(repo, "fetch", "-q")
                r = origin_loop(slice_dir, repo)
                green_run_over(r, repo)
                attempt = r._git_attempt

                def killed(*args, attempt=attempt, **kw):
                    attempt(*args, **kw)
                    raise KeyboardInterrupt
                if stopped:
                    r._git_attempt = killed
                with contextlib.suppress(KeyboardInterrupt):
                    take(r, repo)
                assert sh(repo, "rev-parse", "main~1" if own else "main") \
                    == tip
                assert load_state(slice_dir)["gate_sweep"]["origin_since"] \
                    == [str(repo)], (own, stopped)
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(tmp)
        (repo / "docs" / "runbook.md").write_text("restart: locally\n")
        sh(repo, "commit", "-qam", "local: runbook")
        pushed(other, "docs/runbook.md", "restart: theirs\n")
        r = origin_loop(slice_dir, repo)
        green_run_over(r, repo)
        assert r._take_test_origin() is False
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]
        # nor at a phase's start over a file the fast-forward would overwrite
        sh(repo, "reset", "-q", "--hard", "main~1")
        (repo / "docs" / "runbook.md").write_text("restart: uncommitted\n")
        r._sync_base("2", repo, "main")
        assert "origin_since" not in load_state(slice_dir)["gate_sweep"]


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
            print(f"FAIL {_fn.__name__}: {e}")
    print(f"\n{len(_tests) - failures} passed, {failures} failed")
    if failures:
        sys.exit(1)
