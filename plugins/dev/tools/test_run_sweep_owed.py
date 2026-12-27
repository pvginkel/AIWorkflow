"""Tests for run_sweep_owed.py: the full test run that stands, and the one made again.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import gate_commands  # noqa: E402
from testkit_doc_gate import gate_record, in_the_split, log_of, selecting_tail  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_gate import APP_TEST  # noqa: E402
from testkit_git import (  # noqa: E402
    local_commit,
    plain_git,
    pushed,
    real_log,  # noqa: E402
    sh,
    with_origin,
)
from testkit_lease import LeasedLoop, leased_slice, origin_loop  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    RealGitLoop,  # noqa: E402
    ScriptedLoop,
    V,
    run_to_exit,
)
from testkit_script import (  # noqa: E402  # noqa: E402
    FIXER_UNPLACED,
    coded,
    committing_in,
    fixes_the_suite,
    mends,
    pushes_the_slice,
)
from testkit_slice import (  # noqa: E402  # noqa: E402
    GEN_BAR_OPENING,
    append_phase,
    component_argv,  # noqa: E402
    flat,
    load_state,
    make_slice,
    sibling_phase_slice,
    tail_world,
    the_one_entry,
)
from testkit_sweep import sweep_fixer_records  # noqa: E402
from testkit_verdicts import BLOCKER  # noqa: E402
from testkit_wrap_up import WRAP_DONE, wrap_up_branches, wrap_up_gated, wraps_up  # noqa: E402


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


# -- a run made again for a red under the wrap-up's gate ----------------------

APP_BUILD = f"kc project build --project {PROJECT}"


class BuildingLoop(RealGitLoop):
    """RealGitLoop whose code repo has a build that reads its tree: red while
    app.ini says `broken`, in the full test run and under the wrap-up's gate
    alike, where it is the one command that can be red."""

    def _broken(self):
        ini = self.repo_root / "app.ini"
        return ini.exists() and ini.read_text() == "broken\n"

    def _run_sweep_cmd(self, root, component, verb, *args):
        self.sweep_reds = ({(component, "build")} if self._broken()
                           and Path(root) == self.repo_root else set())
        return super()._run_sweep_cmd(root, component, verb, *args)

    def _run_doc_gate(self, ds, *args, older=None, at=None, **kw):
        self.doc_gates = [APP_BUILD in (older or {}) or not self._broken()]
        ran = super()._run_doc_gate(ds, *args, older=older, at=at, **kw)
        if at is not None:
            at["cmd"] = APP_BUILD
        return ran

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.bare_gates = [not self._broken()]
        return super()._doc_gate_exec(argv, log_file, env)


def stops_behind_the_wrap_up(loop):
    """`_commit_report` that a stop meets at the wrap-up's last commit, the
    stage's outcome on record."""
    real = loop._commit_report

    def commit_report(message, *args, **kw):
        if message.endswith("after the wrap-up"):
            raise KeyboardInterrupt
        return real(message, *args, **kw)

    return commit_report


def fixed_after_review(repo, sib, rel, text, at=None):
    """The world's coding, and a finding of its review whose fix phase commits
    `text` to `rel` in the code repo, or in the sibling where `at` is that
    one, behind the full test run."""
    *coding, _ = coded(repo, sib)
    return [*coding, ("code-reviewer", {
                "outcome": "issues", "summary": "gaps",
                "findings": [dict(BLOCKER, target="../Sibling" if at == sib
                                  else PROJECT)]}),
            (*V["exec_done"], committing_in(at or repo, rel, text,
                                            "P3: the gap")),
            V["review_signoff"]]


def test_a_red_a_fix_phase_made_goes_to_the_full_run_before_the_docs():
    """The review's fix phase breaks the build, which no phase gate runs, and
    the wrap-up's gate is the first to build since the full run. The slice did
    that, so it is no flake with a card: the full run is made again on the
    wrap-up's commits, its red has its red phase, and the docs and the test
    agent come after it. A stop right behind the wrap-up changes none of it,
    and the wrap-up runs once."""
    for stop in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            script = [
                *fixed_after_review(repo, sib, "app.ini", "broken\n"),
                (*V["exec_done"], committing_in(repo, "app.ini", "mended\n",
                                                "P4: the build")),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))]
            r = BuildingLoop(slice_dir, script, repo_root=repo,
                             wrap_ups=[wraps_up(repo, sib)])
            if stop:
                r._commit_report = stops_behind_the_wrap_up(r)
                assert run_to_exit(r) == 130
                assert load_state(slice_dir)["run_phase"] == "wrap-up"
                r = BuildingLoop(slice_dir, r.script, resume=True,
                                 repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            assert len(r.wrap_up_sessions) == (0 if stop else 1)
            assert real_log(repo) == ["P4: the build", "B1: the page",
                                      "P3: the gap", "P1: the app", "init"]
            state = load_state(slice_dir)
            [red] = state["wrap_up"]["base_reds"]
            assert (red["cmd"], red["head"]) == (APP_BUILD, sh(
                repo, "log", "-1", "--format=%H", "--grep=^P3:"))
            assert [h["role"] for h in state["history"] if h["role"] in (
                "sweep", "wrap-up", "code-reviewer", "doc-writer",
                "test-agent")] == [
                "sweep", "code-reviewer", "code-reviewer", "wrap-up", "sweep",
                "sweep", "code-reviewer", "doc-writer", "test-agent"]
            [phase] = state["red_phases"].values()
            assert [row["verb"] for row in phase["rows"]] == ["build"]
            assert "red_since" not in state["gate_sweep"]
            # nothing in the report calls it a flake
            store = json.loads((slice_dir / "close-out.json").read_text())
            assert [e["id"] for e in store["entries"]
                    if e["kind"] == "defect"] == ["B1"]
            log = (slice_dir / "log.txt").read_text()
            assert (f"[wrap-up] repo/{PROJECT}'s build is red on "
                    f"{red['head'][:12]}, with repo not as the full test run "
                    "had it — the run is made again before the docs") in log
            assert (f"The wrap-up's gate met repo/{PROJECT} build red without "
                    "the wrap-up's commits, on bases full test run 1 never ran "
                    "on") in json.dumps(state["progress"])


def test_a_red_the_full_run_made_again_does_not_have_was_a_flake():
    """Its entry is written then. A phase that merged in either repo has the
    run made again, since the suite may read the one beside it: in the red's
    repo and in each that moved, the other one's rows standing."""
    for beside in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)
            r = RealGitLoop(
                slice_dir, [*fixed_after_review(repo, sib, "gap.py",
                                                "gap = 0\n",
                                                at=sib if beside else repo),
                            V["doc_done"],
                            (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page"))],
                doc_gates=[False] * 2, bare_gates=[False])
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == "landed"
            assert state["sweep_runs"] == 2 and "red_phases" not in state
            everywhere = [(str(root), PROJECT, verb) for root in (sib, repo)
                          for verb in gate_commands.SWEEP_VERBS]
            assert r.sweep_calls == everywhere + [
                call for call in everywhere if beside or call[0] == str(repo)]
            assert state["gate_sweep"]["since"] == (
                {} if beside else {str(sib.resolve()): 1})
            assert state["gate_sweep"]["commits"] == {
                str(root): sh(root, "rev-parse", "main")
                for root in (repo, sib)}
            store = json.loads((slice_dir / "close-out.json").read_text())
            [entry] = [e for e in store["entries"] if e["kind"] == "defect"
                       and e["id"] != "B1"]
            assert entry["headline"].startswith(
                f"repo/{PROJECT}'s test was red under the wrap-up's gate, and")
            assert ("Full test run r2, made again after it, was green on it, "
                    "so it is a flake, or something in the environment went "
                    "wrong since.") in flat("\n".join(entry["body"]))
            [red] = state["wrap_up"]["base_reds"]
            assert red["moved"] == [str(sib if beside else repo)]


def test_the_run_made_again_covers_the_reds_repo_where_it_did_not_move():
    """The wrap-up was left out, and the phase that merged since is another
    repo's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(sib): "main"},
                   "gate_sweep": {
                       "run": 1, "results": [], "outcome": "green",
                       "commits": {str(repo): "a1", str(sib): "s1"}}}
        r._sweep_heads = lambda targets: {str(repo): "a1", str(sib): "s2"}
        assert not r._full_run_owed() and r._owed_again_in() is None
        r._owe_full_run({"repo": str(repo), "cmd": APP_TEST, "head": "a1",
                         "moved": [str(sib)]})
        assert r._full_run_owed()
        assert r._owed_again_in() == {str(repo), str(sib)}
        assert (f"[wrap-up] repo/{PROJECT}'s test is red on a1, with Sibling "
                "not as the full test run had it") in log_of(r)


def test_a_red_the_full_run_noted_has_no_run_made_again_over_a_moved_base():
    """It has its entry, and that run would only note it once more: before the
    docs of every slice with a fix phase, in every repo."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        script = [*fixed_after_review(repo, sib, "gap.py", "gap = 0\n"),
                  V["doc_done"],
                  (*V["test_clean"], pushes_the_slice(repo, sib))]
        script[2:2] = [FIXER_UNPLACED] * 2
        r = RealGitLoop(
            slice_dir, script, repo_root=repo, sweep_reds={(PROJECT, "test")},
            wrap_ups=[wraps_up(repo, sib)], doc_gates=[False] * 2,
            bare_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [red] = state["wrap_up"]["base_reds"]
        assert red["noted"] is True and red["moved"] == [str(repo)]
        assert state["sweep_runs"] == 1
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert {e["id"] for e in store["entries"] if e["kind"] == "defect"} \
            == {"B1", *(rec["entry"] for rec in state["noted_reds"])}


def test_a_green_the_run_made_again_took_is_said_to_be_that_ones():
    """A phase's gate had run the suite whole on the very tree: the run made
    again passes over it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("backend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        r._note_greens(repo, r._tree_now(repo), [
            (component_argv("backend"), "green", "/p3.log")], "P3 gate r1")
        wu = gate_record(r)
        assert wrap_up_gated(r, wu) is None
        r._wrap_up_decide(wu, "left_out")
        with in_the_split(r):
            assert r._ensure_gate_sweep()["run"] == 2
        assert ("backend", "sweep", None) not in r.selections
        entry, _ = the_one_entry(r.slice_dir)
        assert ("Full test run r2, made again after it, took the green P3 gate "
                "r1 had left on the same tree, so it is a flake, or something "
                "in the environment went wrong since.") in flat(
                    "\n".join(entry["body"]))


def test_a_red_in_a_repo_the_full_run_never_covered_goes_to_that_run():
    """A later phase was the first to touch the repo. The record holds the red
    once, and dies with the run it is on."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, suites={
            ("frontend", "gate"): [(1, None)] * 3})
        close_out_store.init_report(r.slice_dir)
        wrap_up_branches(repo)
        wu = gate_record(r)
        del r.state["gate_sweep"]["commits"][str(repo)]
        assert wrap_up_gated(r, wu) is None
        for _ in range(2):
            r._wrap_up_decide(wu, "landed")
        assert r.state["gate_sweep"]["red_since"] == wu["base_reds"]
        assert r._full_run_owed()
        assert not json.loads(
            (r.slice_dir / "close-out.json").read_text())["entries"]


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
