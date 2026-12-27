"""Tests for run_wrap_up.py: what the wrap-up answers for, its branches landed in the bases, and
what a stop in it leaves for the resume.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_wrap_up.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
import close_out_worklist  # noqa: E402
import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
from testkit_docs import halted_before  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit, same_repos  # noqa: E402
from testkit_script import coded, committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOCS,
    append_phase,
    component_argv,
    doc_run,
    flat,
    held_sibling_slice,
    load_report,
    load_state,
    make_slice,
    merged_state,
    plant_waiting,
    pushes,
    put_asides,
    rc,
    sibling_phase_slice,
    tail_world,
)
from testkit_wrap_up import (  # noqa: E402
    SW1,
    W1,
    WRAP,
    WRAP_DONE,
    criterion,
    left_out_event,
    main_of,
    wrap_script,
    wrap_up_fixes,
    wraps_up,
)

# -- the wrap-up ----------------------------------------------------------------
#
# One `dev:wrap-up` session between the slice review and the doc phase, on
# branches of its own, landed in the bases or left out whole — and never
# a reason to stop a run (run-loop.md § Wrap-up). The session is
# faked at `run_kc_session` (ScriptedLoop.run); from the hand-back before it on,
# the repos run on FakeGit's ref model, so what reached which branch can be
# read off the refs.

def test_the_wrap_up_is_skipped_when_nothing_waits():
    """No entry in the report, and one struck: nothing to reconcile. An entry
    the table keeps from it is reason enough to dispatch it."""
    for plant, dispatched in ((lambda d: None, False),
                              (lambda d: (plant_waiting(d),
                                          close_out_edits.strike_entry(
                                              d, "B1", "resolved")), False),
                              (lambda d: close_out_store.append_entry(
                                  d, "Notable events", "a stop", "body",
                                  consequence="none", provenance="witnessed"),
                               True)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            close_out_store.init_report(slice_dir)
            plant(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
            assert run_to_exit(r) == 0
            assert bool(r.wrap_up_sessions) is dispatched
            state = load_state(slice_dir)
            assert (state["wrap_up"]["outcome"] == "skipped") is not dispatched
            assert ("[wrap-up] the close-out report holds no live entry — "
                    "skipped" in (slice_dir / "log.txt").read_text()) \
                is not dispatched
            # the run goes on: the docs, Acceptance
            assert r.doc_gate_calls == []
            assert main_of(r, repo) == ["d1", "m0"]
            assert state["doc_phase"]["stage"] == "done"
            if not dispatched:
                assert not r.fake_git.specs_commits
                assert "wrap-up" not in load_report(slice_dir).split(
                    "\n## ")[0]


def test_the_wrap_up_answers_for_its_work_list_and_for_what_is_owed():
    """Entries the table closes but their author set as due before the push
    or Acceptance are its to settle too. The rest of the report it only
    reconciles."""
    closed = {"trigger": "fault", "impact": "none", "signal": "loud",
              "fix": "design", "area": "plain", "repo": "repo"}
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        plant_waiting(slice_dir)
        for headline, extra in (("V01 is worded wrong", {"due": "test"}),
                                ("an address in the tests", {"due": "push"}),
                                ("a slow page", {})):
            close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                         consequence="c", provenance="read P1",
                                         labels=closed, **extra)
        assert [e["id"] for e, _ in close_out_worklist.worklist(slice_dir)] == ["B1"]
        r = ScriptedLoop(slice_dir, wrap_script(repo), repo_root=repo)
        assert run_to_exit(r) == 4, "neither settled: the hold"
        assert close_out_store.live_ids(slice_dir) == {"B1", "B2", "B3", "B4"}
        assert load_state(slice_dir)["wrap_up"]["entries"] == [
            "B1", "B3", "B2"]
        prompt = flat(r.wrap_up_sessions[0]["prompt"])
        assert "1 entry owed before the push — " in prompt
        assert "B3 — an address in the tests" in prompt
        assert "B2 — V01 is worded wrong" in prompt
        assert "a slow page" not in prompt


def test_a_phase_added_while_the_wrap_up_or_the_docs_are_made_runs_first():
    """By the session, or by the operator meanwhile. The wrap-up runs once,
    and the docs again for what merged after them. It runs before Delivery
    looks at anything: its hold would stop the run on what the phase settles."""
    for adder, roles, ds in (
            ("wrap-up", ["code-writer", "code-reviewer", "doc-writer",
                         "test-agent"], (1, ["1", "2"])),
            ("doc-writer", ["doc-writer", "code-writer", "code-reviewer",
                            "doc-writer", "test-agent"], (2, ["2"]))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            in_wrap_up = adder == "wrap-up"

            def adds(loop, slice_dir=slice_dir):
                append_phase("2", "Added")(loop)
                close_out_store.append_entry(slice_dir, "Bugs", "an address goes out",
                                             "b", consequence="it is public",
                                             due="push")

            def settles(loop, slice_dir=slice_dir):
                [eid] = [eid for eid, headline in close_out_store.live_entries(
                    slice_dir, "Bugs") if headline == "an address goes out"]
                close_out_edits.strike_entry(slice_dir, eid, "taken out",
                                             by="code-writer P2 r1")

            script = [V["exec_done"], V["review_signoff"],
                      *([] if in_wrap_up else [(*V["doc_done"], adds)]),
                      (*V["exec_done"], settles), V["review_signoff"], *TAIL]
            r = ScriptedLoop(slice_dir, script, repo_root=repo, wrap_ups=[
                (WRAP_DONE, *([adds] if in_wrap_up else []))])
            assert run_to_exit(r) == 0 and not r.script, adder
            assert [role for role, *_ in r.spawned][2:] == roles
            assert len(r.wrap_up_sessions) == 1
            state = load_state(slice_dir)
            assert (state["doc_phase"]["run"],
                    state["doc_phase"]["phases"]) == ds
            last = [p for role, p in r.prompts if role == "doc-writer"][-1]
            assert ("It committed:\n  (no commit on record)\n" in last) \
                is not in_wrap_up
            assert "### P2 — Added ✅ DONE" in (
                slice_dir / "plan.md").read_text()


def test_a_green_wrap_up_lands_in_the_bases_before_the_docs():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        g = r.fake_git
        # cut in each repo from its base
        assert [(str(root), c) for root, c in g.calls
                if c[:3] == ("checkout", "-b", WRAP)] == [
            (str(repo), ("checkout", "-b", WRAP, "m0")),
            (str(sib), ("checkout", "-b", WRAP, "s0"))]
        # the dispatch: the role's model and timeout, the work list, a row
        # per repo, the verbs, the spec repo and the verdict file
        [session] = r.wrap_up_sessions
        assert (session["agent"], session["model"], session["effort"],
                session["timeout"]) == ("wrap-up", "opus", "xhigh", 7200)
        prompt = session["prompt"]
        assert prompt.startswith("Slice 074_test_slice is built")
        assert ("- What waits for you, as `worklist` prints it now, what is "
                "owed before the\n  push and the test phase under it. `list` "
                "prints the whole report, which is\n  yours to reconcile:\n"
                "  1 entry waits for the wrap-up\n"
                "  B1 · label — give it its labels from its text\n") in prompt
        for root in (repo, sib):
            assert (f"  - {root} — branch {WRAP} — check: the "
                    "targeted tests of what you changed, in one process, then "
                    f"`kc project lint` and `kc project build` from {root}, "
                    "each with `--project <component>`") in prompt
        # the suites are the driver's alone (AIWF-313)
        assert prompt.count("`kc project test`") == 2 == prompt.count(
            "Not `kc project test`: the driver runs the suites once, after "
            "your hand-back.")
        # every row naming a `--project <component>` gate says what exit 3 is
        assert prompt.count(gate_commands.NOTHING_RAN_HINT) == 2
        verbs = "\n".join("  " + v for v in close_out.verb_usage(
            "worklist", "show", "list", "relabel", "restate", "propose", "fold",
            "amend").splitlines())
        assert ("  The other verbs the wrap-up uses, with their arguments:\n"
                + verbs + "\n") in prompt
        # note and strike are the dispatch line's, once
        assert prompt.count("close_out.py note <close-out.md> <id>") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert f"The spec repo is {r.spec_root}." in prompt
        assert "a fold into another slice — goes on" in prompt
        assert "The plan holds" not in prompt
        assert f"Write your verdict to {slice_dir / 'wrap_up_result.json'}." \
            in prompt
        # gated: the sibling with a whole-repo phase's gate, the primary with
        # its own on the wrap-up branch, each once
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        assert r.doc_gate_calls == [True] and r.bare_gate_calls == []
        # landed: each base fast-forwarded, the docs written over it, and
        # nothing pushed by the driver
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        assert pushes(r) == []
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]
        state = load_state(slice_dir)
        wu = state["wrap_up"]
        assert (wu["outcome"], wu["entries"], wu["session"], wu["green"]) == \
            ("landed", ["B1"], "sess-wrap-1", True)
        assert wu["repos"] == {
            str(root): {"branch": WRAP, "base": base, "head": made,
                        "own": {"commits": [made], "tree": None}}
            for root, base, made in ((repo, "m0", W1), (sib, "s0", SW1))}
        assert wu["store"] == "spec1"
        assert g.specs_commits[0] == \
            "slice 074: close-out report before the wrap-up"
        rows = [h for h in state["history"]
                if h["role"] in ("wrap-up", "wrap-up-gate")]
        assert [(h["role"], h["outcome"]) for h in rows] == \
            [("wrap-up", "done"), ("wrap-up-gate", "green")]
        assert rows[0]["fixed"] == ["B1"] and rows[0]["left"] == []
        assert rows[0]["words"] == ["P2"]
        assert "unknown_key" not in rows[0]
        assert rows[0]["session"] == "sess-wrap-1" and rows[0]["transcript"]
        assert rows[1]["repo"] == str(sib)
        # rendered and committed after it, with the strike
        report = load_report(slice_dir)
        assert "### ~~B1 — a page reads wrong~~" in report
        assert "slice 074: close-out report after the wrap-up" \
            in g.specs_commits
        assert "wrap-up landed · doc phase done · 1 delivery · " in " ".join(report.split())
        assert state["doc_phase"]["stage"] == "done"


def test_no_wrap_up_goes_into_a_repo_with_uncommitted_changes():
    """In any repo it would branch: it would carry them into its commits, or
    the driver discard them behind it. They are put aside, and it goes in."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2],
            (*V["review_signoff"], lambda loop: (sib / "notes.txt").write_text(
                "the operator's, uncommitted\n")),
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        [row], [event] = put_asides(slice_dir)
        assert (row["repo"], row["step"]) == (str(sib), "found")
        assert (Path(row["untracked"]) / "notes.txt").read_text() \
            == "the operator's, uncommitted\n"
        assert "as the run came to work there" in "\n".join(event["body"])
        assert not (sib / "notes.txt").exists()


def test_what_another_session_does_in_a_shared_repo_is_none_of_the_wrap_ups():
    """A code repo kc marks shared, which the wrap-up never branches: a commit
    another session makes on its base while the wrap-up works, and an edit it
    leaves uncommitted, stay, and the wrap-up lands."""
    for work in (lambda sib: commit_file(sib, "other.yaml", "o\n", "another's"),
                 lambda sib: ((sib / "chart.yaml").write_text("another's\n"),
                              (sib / "new.yaml").write_text("another's\n"))):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, _ = tail_world(tmp)

            def in_worktree(loop):
                [chart] = loop.worktree_root.rglob("chart.yaml")
                commit_file(chart.parent, "chart.yaml", "chart: 2\n",
                            "P2: the chart")

            before = []

            def meanwhile(loop, sib=sib, work=work, before=before):
                work(sib)
                before.append((real_log(sib), sh(sib, "status", "--porcelain")))

            r = RealGitLoop(slice_dir, [
                coded(repo, sib)[0], (*V["exec_done"], in_worktree),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page", meanwhile))])
            with patched(kc_environment, shared_repo_dirs=lambda sib=sib: {
                    sib.resolve()}):
                assert run_to_exit(r) == 0
            wu = load_state(slice_dir)["wrap_up"]
            assert (wu["outcome"], wu["reason"]) == ("landed", None)
            assert list(wu["repos"]) == [str(repo)]
            assert before == [(real_log(sib), sh(sib, "status", "--porcelain"))]
            assert real_log(repo)[0] == "B1: the page"


def test_a_project_without_a_doc_phase_runs_the_wrap_up_and_lands_it():
    """Or lands nothing of one left out: no doc branch, no doc phase on
    record, and nothing pushed by the driver."""
    for verdict, main in ((WRAP_DONE, [W1, "m0"]),
                          ({"outcome": "blocked", "summary": "no"}, ["m0"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(doc=False))
            plant_waiting(slice_dir)
            script = wrap_script(repo)
            r = ScriptedLoop(slice_dir, [*script[:2], script[3]],
                             repo_root=repo,
                             wrap_ups=[(verdict, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0 and not r.script
            landed = verdict is WRAP_DONE
            assert r.doc_gate_calls == ([True] if landed else [])
            assert main_of(r, repo) == main
            assert DOCS not in r.fake_git.refs[str(repo)]
            assert not pushes(r)
            state = load_state(slice_dir)
            assert "doc_phase" not in state
            outcome = "landed" if landed else "left_out"
            assert state["wrap_up"]["outcome"] == outcome
            assert state["run_phase"] == "done"
            report = " ".join((slice_dir / "close-out-record.md").read_text()
                              .split())
            header = report[report.index("Run:"):report.index("## ")]
            assert f"wrap-up {outcome.replace('_', ' ')}" in header
            assert "doc phase" not in header


def test_a_held_repo_gets_no_wrap_up_branch_and_is_named_in_the_prompt():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = held_sibling_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
        assert run_to_exit(r) == 0
        assert not [c for root, c in r.fake_git.calls
                    if str(root) == str(sib) and c[:3] == ("checkout", "-b",
                                                           WRAP)]
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert ("- The plan holds these repos (`## Push holds`): they are not "
                "yours to\n  change, and the driver cut no branch in them:\n"
                "  - ../Sibling — a push deploys dev and prd together\n") \
            in prompt
        assert "yours to push" not in prompt
        assert f"  - {sib} — branch" not in prompt
        assert list(load_state(slice_dir)["wrap_up"]["repos"]) == [str(repo)]
        assert main_of(r, repo) == ["d1", W1, "m0"]


def test_a_resume_into_the_wrap_up_starts_it_again_from_a_clean_slate():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)

        def interrupted(loop):
            loop.fake_git.dirty_roots[str(repo)] = " M half-done.py"
            raise KeyboardInterrupt

        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(
                             repo, sib, then=interrupted))])
        assert run_to_exit(r) == 130
        state = load_state(slice_dir)
        assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
        assert state["wrap_up"]["store"] == "spec1"
        assert not close_out_worklist.worklist(slice_dir), "the attempt struck B1"

        r2 = ScriptedLoop(slice_dir, r.script, resume=True, repo_root=repo,
                          wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        same_repos(r2, r)
        r2.fake_git.parents.pop(W1)
        r2.fake_git.parents.pop(SW1)
        assert run_to_exit(r2) == 0
        g = r2.fake_git
        calls = [(str(root), c) for root, c in g.calls]
        # the tree it left put back, its changes discarded, its branches
        # deleted before they are cut again
        first_cut = calls.index((str(repo), ("checkout", "-b", WRAP, "m0")))
        assert calls.index((str(repo), ("reset", "--hard", "HEAD"))) < first_cut
        assert calls.index((str(repo), ("branch", "-D", WRAP))) < first_cut
        assert calls.index((str(sib), ("branch", "-D", WRAP))) < first_cut
        # the store back to where it stood: B1 waits again, and the second
        # dispatch is told so
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert any("back to where it stood before the wrap-up (spec1)" in m
                   for m in g.specs_commits)
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_resume_past_the_wrap_up_never_dispatches_it():
    """Once a run, whatever became of it, though an entry of its waits."""
    docs, landing, done = (doc_run(), doc_run("landing", phases=["1"],
                                              heads={}),
                           doc_run("done", phases=["1"]))
    for run_phase, ds, outcome in (("docs", docs, "left_out"),
                                   ("docs", landing, "landed"),
                                   ("delivery", done, "left_out"),
                                   ("test", done, "skipped")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First", PROJECT,
                                                       True)])
            plant_waiting(slice_dir)
            (slice_dir / "state.json").write_text(json.dumps(merged_state(
                repo, run_phase, doc_phase=ds, wrap_up={
                    "outcome": outcome, "reason": None, "session": None,
                    "entries": ["B1"], "store": None, "repos": {}})))
            r = ScriptedLoop(slice_dir, TAIL if ds is docs else TAIL[1:],
                             resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script, run_phase
            assert not r.wrap_up_sessions, run_phase
            assert close_out_worklist.worklist(slice_dir), "B1 still waits"
            state = load_state(slice_dir)
            assert state["wrap_up"]["outcome"] == outcome
            assert state["doc_phase"]["stage"] == "done"


# -- the tail over real git -----------------------------------------------------
#
# What reaches which base from the wrap-up to Acceptance, what each session
# is handed of it, and what a stop leaves: the code repo and a sibling, each
# with an origin.

def killed_between_merges(slice_dir, repo, sib):
    """The world's run up to a stop with the wrap-up merged in the code repo
    and not yet in the sibling."""
    r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                    wrap_ups=[wraps_up(repo, sib)])
    real = r.git

    def git(*args, root=None, check=True):
        if args[:1] == ("merge",) and WRAP in args and root == sib:
            raise KeyboardInterrupt
        return real(*args, root=root, check=check)

    r.git = git
    assert run_to_exit(r) == 130


def test_what_was_done_by_hand_over_a_stop_in_the_wrap_up_is_kept():
    """In each repo it had branched. Its own commit and its own half edit are
    kept too, as the stage starts over, and nobody is asked about a repo that
    holds those alone."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (sib / "chart.yaml").write_text("chart: half\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        sha = commit_file(repo, "hotfix.py", "by = 'hand'\n", "by hand")
        (repo / "app.py").write_text("app = 3  # an experiment\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r2) == 0 and not r2.script
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert real_log(repo, "aside/074-wrap-up")[0] == "by hand"
        rows, [event] = put_asides(slice_dir)
        assert close_out_routes.route(event)[0] == "operator:risk"
        theirs = [row for row in rows if not row.get("cut")]
        assert {row["repo"] for row in theirs} == {str(repo)}
        [made] = [row["commits"] for row in theirs if "commits" in row]
        assert [c["subject"] for c in made] == ["B1: the page", "by hand"]
        assert made[-1]["sha"] == sha
        assert ["an experiment" in Path(row["patch"]).read_text()
                for row in theirs if "patch" in row] == [True]
        assert {row["repo"] for row in rows if row.get("cut")} == {str(sib)}

    # none of its session's on the branch: the base takes the commit
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        halted_before(tmp, slice_dir, repo, sib, lambda loop: commit_file(
            sib, "values.yaml", "by hand\n", "by hand"), step="wrap-up",
            wrap_ups=[wraps_up(repo, sib)])
        assert real_log(sib) == ["B1: the chart", "by hand", "P2: the chart",
                                 "init"]
        assert put_asides(slice_dir) == ([], [])


def test_a_commit_the_wrap_up_is_taken_off_a_base_with_is_kept():
    """Its session, or somebody beside it, commits on the base itself: the
    base goes back and the wrap-up is left out, but the commit has a branch."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def on_the_base(loop):
            sh(sib, "checkout", "-q", "main")
            commit_file(sib, "values.yaml", "by hand\n", "by hand")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib, on_the_base)])
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(sib) == ["P2: the chart", "init"]
        assert real_log(sib, "aside/074-wrap-up") == ["by hand",
                                                      "P2: the chart", "init"]
        [event] = left_out_event(slice_dir)
        assert "kept on `aside/074-wrap-up`" in event["headline"]


def test_a_kill_between_two_repos_merges_lands_the_rest_on_resume():
    """Its gates were green, so the wrap-up's work is done: no session, no
    gate and nothing taken back, and its commits on record once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        wu = load_state(slice_dir)["wrap_up"]
        assert wu["green"] is True and wu["outcome"] is None
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "P2: the chart"

        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert not r2.wrap_up_sessions
        assert r2.wrap_gate_calls == [] == r2.doc_gate_calls
        assert real_log(repo)[0] == "B1: the page"
        assert real_log(sib)[0] == "B1: the chart"
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [rec] = [rec for rec in state["base_dispatches"]
                 if rec["role"] == "wrap-up"]
        assert [c["sha"] for c in rec["commits"]] == [
            sh(root, "log", "--format=%H", "--grep=^B1:")
            for root in (repo, sib)]
        assert "~~B1" in load_report(slice_dir)
        assert criterion(slice_dir) == "The page says 6."


def test_a_commit_made_by_hand_over_a_stop_is_never_undone_with_the_wrap_up():
    """The operator's, on the sibling's base while the run stood between the
    two merges: the wrap-up's branch no longer fast-forwards there, so all of
    it is left out, its merge in the other repo undone, and that commit
    stays. What lay uncommitted beside it is put aside."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        assert real_log(repo)[0] == "B1: the page"
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        (sib / "notes.txt").write_text("the operator's, uncommitted\n")
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        assert real_log(repo) == ["P1: the app", "init"]
        assert real_log(sib) == ["the operator's", "P2: the chart", "init"]
        # what lay uncommitted beside it is no session's to commit
        assert not sh(sib, "status", "--porcelain")
        [row], [_] = put_asides(slice_dir)
        assert (Path(row["untracked"]) / "notes.txt").read_text() == \
            "the operator's, uncommitted\n"
        assert left_out_event(slice_dir)


def test_a_stop_inside_the_leave_out_of_a_green_wrap_up_starts_it_over():
    """Its branches did not land and were being undone: the resume does not
    try them again."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        killed_between_merges(slice_dir, repo, sib)
        commit_file(sib, "values.yaml", "by hand\n", "the operator's")
        r2 = RealGitLoop(slice_dir, [], resume=True, repo_root=repo)

        def stops(*args, **kw):
            raise KeyboardInterrupt

        r2._wrap_up_restore_store = stops
        assert run_to_exit(r2) == 130
        assert load_state(slice_dir)["wrap_up"]["outcome"] is None

        r3 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r3) == 0 and not r3.script
        assert len(r3.wrap_up_sessions) == 1
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert real_log(repo) == ["B1: the page", "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "the operator's",
                                 "P2: the chart", "init"]


def test_a_stopped_wrap_up_is_undone_before_a_phase_the_stop_added_runs():
    """The store and the criteria go back first, so what that phase's agents
    enter stays; the stage starts over on it when the run gets there."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def stopped(loop):
            (repo / "app.py").write_text("half done\n")
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, stopped)])
        assert run_to_exit(r) == 130
        assert criterion(slice_dir) == "The page says 6."
        append_phase("3", "Added over the stop")(r)

        def enters(loop):
            assert criterion(slice_dir) == "The page says 5."
            assert (repo / "app.py").read_text() == "app = 2\n"
            close_out_store.append_entry(slice_dir, "Bugs", "P3's own", "body",
                                         consequence="c", provenance="read P3")

        seen = []
        r2 = RealGitLoop(slice_dir, [
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap", enters)),
            V["review_signoff"], V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, lambda loop: seen.append(
                close_out_store.live_ids(slice_dir)))])
        assert run_to_exit(r2) == 0 and not r2.script
        assert "B1 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B2 · label" in r2.wrap_up_sessions[0]["prompt"]
        assert "B1" not in seen[0] and "B2" in seen[0]
        assert real_log(repo) == ["B1: the page", "P3: the gap",
                                  "P1: the app", "init"]
        assert real_log(sib) == ["B1: the chart", "P2: the chart", "init"]
        assert "P3's own" in load_report(slice_dir)
        assert load_state(slice_dir)["doc_phase"]["phases"] == ["1", "2", "3"]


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
