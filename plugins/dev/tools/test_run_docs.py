"""Tests for run_docs.py: the doc-writer's dispatch, its round taken up again, and a run of the
docs for each phase that merges after the last.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_docs.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out  # noqa: E402
import driver_config  # noqa: E402
import kc_session  # noqa: E402
import plugin_install  # noqa: E402
from tail_prompts import STARTS_LINE, STARTS_ROW  # noqa: E402
from testkit_diffs import LEDGER_SUMMARY, OWN, OWN_LINE, one_line_diff, unread_lines  # noqa: E402
from testkit_docs import documents  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, SpawningLoop, V, run_to_exit  # noqa: E402
from testkit_script import (  # noqa: E402
    FIXER_IN_SLICE,
    coded,
    committing_in,
    mends,
    pushes_the_slice,
    rewrites_rc,
)
from testkit_slice import (  # noqa: E402
    DOCS,
    append_phase,
    doc_phase_resume,
    doc_run,
    flat,
    green_sweep,
    landed_in,
    load_state,
    make_slice,
    rc,
    review_diff,
    reviews_of,
    tail_world,
    with_state,
)
from testkit_wrap_up import criterion, wraps_up  # noqa: E402

# -- the doc phase: its prompt ------------------------------------------------

def test_doc_phase_prompt_states_diff_files_digest_verbs_and_doc():
    """The doc-writer's dispatch carries the driver's deterministic facts:
    the diff on disk per repo, a section per merged phase (stat, then that
    phase's own diff, over the range the phase landed — never the base
    branch, and never HEAD, which is the doc branch), the whole-plan digest
    with every done-record, the close-out verbs' argument shapes, and the
    branch it works on."""
    def done_record(loop):
        loop.plan_path.write_text(
            loop.plan_path.read_text().rstrip("\n")
            + "\n\n**Done (P1).** Shipped the thing; the flag is `--x`.\n")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "slice.md").write_text("# S\n\nnot the writer's\n")
        script = [(*V["exec_done"], done_record), V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.stat = (" a.py | 2 +-\n"
                           " 1 file changed, 1 insertion(+), 1 deletion(-)")
        r.fake_git.diff = ("diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
                           "@@ -1 +1 @@\n-x\n+y")
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert "doc-plan.md" in prompt
        assert "phase/074-docs" in prompt
        assert "Never push" in prompt
        # the diff file: stat on top, then the diff, over P1's landed range
        diff_file = slice_dir / "doc_phase" / "repo.diff"
        text = diff_file.read_text()
        assert text.startswith(f"{repo} — P1: git diff base123..abc123\n")
        assert text.index(" a.py | 2 +-") < text.index("diff --git a/a.py")
        assert (f"- {repo}: {diff_file} (P1: "
                "1 file changed, 1 insertion(+), 1 deletion(-))") in prompt
        assert [c for _, c in r.fake_git.calls
                if c[:2] == ("diff", "base123..abc123")]
        assert not [c for _, c in r.fake_git.calls if c[0] == "diff"
                    and any("main" in a or "HEAD" in a for a in c)]
        # the whole-plan digest, with the done-record and not the intent
        assert "# Orientation digest — the whole slice" in prompt
        assert "**Done (P1).** Shipped the thing" in prompt
        assert "not the writer's" not in prompt
        assert "slice.md is not your input" in prompt
        # the close-out verbs' argument shapes, from the tool's own parser,
        # once each — all in the dispatch line
        assert prompt.count("close_out.py append <close-out.md> --kind {") == 1
        assert "--consequence: what an operator or user experiences" in prompt
        line = close_out.dispatch_line(slice_dir / "close-out.md")
        # where the repo stood before the slice, for a test-fixer's measure
        starts = STARTS_LINE.format(
            rows=STARTS_ROW.format(root=repo, sha="base123"))
        assert f"- {line}\n{starts}- Work on branch" in prompt
        assert "The other verbs" not in prompt
        assert prompt.count("close_out.py note <close-out.md> <id> --by BY") == 1
        assert prompt.count("close_out.py strike <close-out.md> <id>") == 1
        assert "close_out.py strike <close-out.md> <id> --reason REASON" in prompt
        assert ("--reason: why — resolved/refuted names the commit and the "
                "re-run") in prompt
        # the report is rendered, never written by hand: no Summary, no Focus
        assert "Focus" not in prompt and "Summary" not in prompt


def test_doc_phase_prompt_gives_the_spec_check_over_the_writers_own_files():
    """AIWF-249: the doc-writer edits the spec repo on its base branch in the
    shared tree, beside other runs' files and this run's own record. Its
    dispatch names the spec check over the files it changed, against the
    spec repo's HEAD as the writer found it — recorded in the phase's state
    at the first dispatch, and kept by a resume."""
    tool = plugin_install.TOOLS_DIR / "spec_check.py"

    def command(specs, sha):
        return (f"`python3 {tool} --base {sha} {specs} --paths "
                "<each file you changed there>`")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead1"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert f"A doc edit in the spec repo, {specs}, is checked" in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"

    # A resume into the writer keeps the base the first dispatch recorded,
    # though the spec repo's HEAD moved since.
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs = (Path(tmp) / "specs").resolve()
        doc_phase_resume(slice_dir, repo,
                         {"1": landed_in(repo, "base123", "abc123")})
        state = load_state(slice_dir)
        state["doc_phase"].update(spec_base="spechead1")
        (slice_dir / "state.json").write_text(json.dumps(state))
        r = ScriptedLoop(slice_dir, TAIL, resume=True, repo_root=repo)
        r.fake_git.refs[str(specs)] = {"main": "spechead2"}
        assert run_to_exit(r) == 0
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert command(specs, "spechead1") in prompt
        assert "spechead2" not in prompt
        assert load_state(slice_dir)["doc_phase"]["spec_base"] == "spechead1"


# -- the doc phase: its round and its runs ------------------------------------

def test_an_interrupted_doc_writer_is_reattached_to_its_branch():
    """What it committed there stands: the branch is not cut again, and the
    run it is in keeps the phases it was handed. With no session to go back
    to, the branch is cut anew."""
    for session in ("sess-crashed", None):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            with_state(slice_dir, doc_phase=doc_run(
                phases=["1"], spec_base="s0"),
                in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(slice_dir / "doc_phase_result.json"),
                    "session": session, "started_at": "t"} if session
                else None)
            r = SpawningLoop(slice_dir, [V["doc_done"], V["test_clean"]],
                             resume=True, repo_root=repo)
            r.fake_git.branches.add(DOCS)
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script
            calls = [c for _, c in r.fake_git.calls]
            if session:
                assert ("doc-writer", "sess-crashed",
                        driver_config.TIMEOUTS["doc-writer"]) in r.session_resumes
                assert calls.index(("checkout", DOCS)) < calls.index(
                    ("merge", "--ff-only", DOCS))
                assert ("checkout", "-b", DOCS, "main") not in calls
                assert calls.count(("branch", "-D", DOCS)) == 1, "the landing"
            else:
                assert calls.index(("branch", "-D", DOCS)) < calls.index(
                    ("checkout", "-b", DOCS, "main"))
            assert load_state(slice_dir)["doc_phase"]["phases"] == ["1"]


def test_a_phase_a_stop_added_in_the_docs_has_a_run_of_them_of_its_own():
    """The run the stop fell in is finished before that phase runs: its
    session reattached, its verdict on disk taken, or its branch landed. The
    phase's own review and run of the docs follow."""
    for stage, session, wrote in (
            ("writer", "sess-crashed", False), ("writer", "sess-hung", True),
            ("writer", None, True), ("landing", None, False)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                      ("2", "Added")])
            doc_phase_resume(slice_dir, repo,
                             {"1": landed_in(repo, "base123", "abc123")})
            verdict_path = slice_dir / "doc_phase_result.json"
            if wrote:
                verdict_path.write_text(json.dumps(V["doc_done"][1]))
            with_state(slice_dir, **green_sweep(repo), doc_phase=doc_run(
                stage, phases=["1"], spec_base="s0"), in_flight={
                    "phase": None, "role": "doc-writer", "round": 1,
                    "verdict_path": str(verdict_path),
                    "session": session, "started_at": "t"}
                if stage == "writer" else None)
            r = SpawningLoop(slice_dir, [
                *([V["doc_done"]] if stage == "writer" and not wrote else []),
                V["exec_done"], V["review_signoff"], *TAIL], resume=True,
                repo_root=repo)
            r.fake_git.branches.add(DOCS)
            landed = []
            r.announce = lambda text, r=r, landed=landed: landed.append(
                len(r.fake_git.mutations("merge"))) \
                if text.startswith("P2 code-writer") else None
            with patched(kc_session, run_kc_session=r.run_kc_session):
                assert run_to_exit(r) == 0 and not r.script, stage
            assert landed == [1], "the docs landed before the phase ran"
            ds = load_state(slice_dir)["doc_phase"]
            assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["2"])
            assert [run["phases"] for run in ds["earlier"]] == [["1"]]


def test_a_red_phase_is_in_the_docs_as_any_phase_is():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [
            V["exec_done"], FIXER_IN_SLICE, (*V["exec_done"], mends()),
            V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={(PROJECT, "test")})
        r.fake_git.stat = f" a.py | 2 +-\n {LEDGER_SUMMARY}"
        r.fake_git.diff = one_line_diff("a.py")
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert list(state["red_phases"]) == ["2"]
        assert state["doc_phase"]["phases"] == ["1", "2"]
        path = slice_dir / "doc_phase" / "repo.diff"
        assert [line.partition(": git diff")[0]
                for line in path.read_text().splitlines()
                if line.startswith(f"{repo} — ")] == [
            f"{repo} — P1", f"{repo} — P2"]
        prompt = next(p for role, p in r.prompts if role == "doc-writer")
        assert (f"- {repo}: {path} (P1: {LEDGER_SUMMARY}; "
                f"P2: {LEDGER_SUMMARY})\n") in prompt


def test_the_docs_run_again_for_what_merges_after_them():
    """The first run is handed every phase and the wrap-up's commits; the one
    behind a phase the acceptance round appended, that phase alone, with the
    commits of the run before it as context. The docs land locally each time,
    and the test agent finds the whole slice unpushed. No review reads the
    wrap-up's commits, and no line says that one owed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        behind = []

        def tests(loop):
            behind.append([sh(root, "rev-list", "--count",
                              "origin/main..main") for root in (repo, sib)])

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib),
            documents((repo, "docs/app.md", "the app\n", "docs: the app"),
                      (sib, "docs/chart.md", "the chart\n",
                       "docs: the chart"),
                      (specs, "app.md", "ruled\n", "docs: the decision")),
            ("test-agent", {"outcome": "findings", "summary": "a gap",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "The gap")(loop))),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            V["review_signoff"],
            (*V["doc_done"], committing_in(repo, "docs/gap.md", "the gap\n",
                                           "docs: the gap")),
            ("test-agent", {"outcome": "clean", "summary": "ok",
                            "commits": []},
             lambda loop: (tests(loop), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, wrap_ups=[wraps_up(repo, sib)])
        assert run_to_exit(r) == 0 and not r.script
        assert len(r.wrap_up_sessions) == 1
        # each commit on its base in the order the run made it, and nothing
        # on an origin until the test agent put it there
        assert real_log(repo) == [
            "docs: the gap", "P3: the gap", "docs: the app", "B1: the page",
            "P1: the app", "init"]
        assert real_log(sib) == ["docs: the chart", "B1: the chart",
                                 "P2: the chart", "init"]
        assert behind == [["3", "3"], ["2", "0"]]
        assert sh(repo, "branch", "--list", DOCS) == ""

        # the first run's files: the phases, and the wrap-up closing each
        docs = slice_dir / "doc_phase"
        fixed = {root: sh(root, "log", "--format=%H", "--grep=^B1:")
                 for root in (repo, sib)}
        for root, phase in ((repo, "P1"), (sib, "P2")):
            text = (docs / f"{root.name}.diff").read_text()
            assert [line.partition(": git diff")[0]
                    for line in text.splitlines()
                    if line.startswith((f"{root} — ", "commit "))] == [
                f"{root} — {phase}", f"{root} — {OWN}",
                f"commit {fixed[root][:12]}, made by the wrap-up"]
        first, second = (p for role, p in r.prompts if role == "doc-writer")
        assert f"; wrap-up {fixed[repo][:12]}: " in first
        assert first.startswith("The phases of slice 074_test_slice are "
                                "merged and reviewed, and nothing of it\n")
        assert "docs were written before" not in first
        # the second's, beside them: P3 and nothing else
        assert sorted(p.name for p in (docs / "r2").iterdir()) == ["repo.diff"]
        text = (docs / "r2" / "repo.diff").read_text()
        assert text.startswith(f"{repo} — P3: git diff ") and "gap = 0" in text
        assert OWN not in text and "app = 3" not in text
        assert (docs / ".gitignore").read_text() == "*\n"
        assert second.startswith("Phases of slice 074_test_slice merged after "
                                 "its docs were written, and are\nreviewed.")
        words = {repo: "app", sib: "chart", specs: "decision"}
        made = {root: sh(root, "log", "-1", "--format=%H",
                         f"--grep=^docs: the {word}")
                for root, word in words.items()}
        assert "this run is for P3, merged\n  since. " in second
        rows = "\n".join(f"  - {root}: {made[root][:12]} docs: the {word}"
                         for root, word in words.items())
        assert f"It committed:\n{rows}\n- The slice's shipped work" in second
        assert ("bring it up to date in every repo it committed in, as in one "
                "a diff row names") in flat(second)
        assert str(docs / "r2" / "repo.diff") in second
        assert f"{slice_dir / 'doc_phase_result.json'}." in first
        assert f"{slice_dir / 'doc_phase_result_r2.json'}." in second

        state = load_state(slice_dir)
        ds = state["doc_phase"]
        assert (ds["run"], ds["stage"], ds["phases"]) == (2, "done", ["3"])
        [before] = ds["earlier"]
        assert (before["run"], before["phases"]) == (1, ["1", "2"])
        assert before["commits"] == [{"repo": str(root), "sha": made[root]}
                                     for root in words]
        assert [c["sha"] for c in ds["commits"]] == [
            sh(repo, "log", "-1", "--format=%H", "--grep=^docs: the gap")]
        assert [(rec["role"], rec["commits"])
                for rec in state["base_dispatches"]] == [
            ("wrap-up", [{"repo": str(root), "sha": fixed[root]}
                         for root in (repo, sib)]),
            ("test-agent", []), ("test-agent", [])]
        # the wrap-up's commits are in no review's files, and named nowhere
        assert "made by the wrap-up" not in review_diff(slice_dir, 2)
        assert OWN_LINE not in flat(reviews_of(r)[1])
        assert unread_lines(slice_dir) == []
        assert criterion(slice_dir) == "The page says 6."


def test_a_phase_that_landed_nothing_has_the_docs_run_no_second_time():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             lambda loop: (pushes_the_slice(repo, sib)(loop),
                           append_phase("3", "Nothing to change")(loop))),
            V["exec_done"], V["review_signoff"], V["test_clean"]],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        landed = state["phases"]["3"]["landed"]
        assert landed["base"] == landed["head"]
        assert state["doc_phase"]["run"] == 1


def test_a_phase_with_commits_in_its_ledger_alone_has_the_docs_run_again():
    """P3 lands nothing in its Target, and its `Review:` file gains a line
    for a commit in the sibling: the run after it holds that commit. So does
    a line naming two, which the driver cannot tell apart and found in the
    sibling's base itself. P4 landed nothing and added no line: no run is owed
    it, and none is handed it."""
    for twice in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            ledger = specs / "ledger.md"

            def adds(pid, title, ledger=ledger):
                def effect(loop):
                    append_phase(pid, title)(loop)
                    loop.plan_path.write_text(loop.plan_path.read_text()
                                              + f"\nReview: {ledger}\n")
                return effect

            def corrects(loop, sib=sib, specs=specs, ledger=ledger,
                         twice=twice):
                shas = []
                for n in range(2 if twice else 1):
                    commit_file(sib, "runbook.md", f"restart: {n}\n",
                                "P3: the runbook")
                    shas.append(sh(sib, "rev-parse", "HEAD"))
                commit_file(specs, "ledger.md",
                            f"- `{sib}` {' '.join(shas)}\n", "ledger")

            finds = ("test-agent", {"outcome": "findings", "summary": "a gap",
                                    "commits": []})
            r = RealGitLoop(slice_dir, [
                *coded(repo, sib), V["doc_done"],
                (*finds, adds("3", "The runbook")),
                (*V["exec_done"], corrects), V["review_signoff"],
                V["doc_done"], (*finds, adds("4", "Nothing to change")),
                V["exec_done"], V["review_signoff"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            state = load_state(slice_dir)
            for pid in ("3", "4"):
                landed = state["phases"][pid]["landed"]
                assert landed["base"] == landed["head"]
            ds = state["doc_phase"]
            assert (ds["run"], ds["phases"]) == (2, ["3"])
            second = [p for role, p in r.prompts if role == "doc-writer"][1]
            path = slice_dir / "doc_phase" / "r2" / "Sibling.diff"
            if twice:
                assert path.read_text().count("NO VERDICT NAMES") == 2
                assert "names more than one commit" not in second
            else:
                assert path.read_text().startswith(
                    f"{sib} — P3, ledger {ledger}: git diff ")
                assert f"- {sib}: {path} (P3 ledger " in second


# -- the doc phase switched off -----------------------------------------------

def test_a_project_with_no_doc_phase_ends_when_the_test_phase_is_clean():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(doc=False))
        script = [V["exec_done"], V["review_signoff"],
                  V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not [role for role, *_ in r.spawned if role == "doc-writer"]
        assert load_state(slice_dir)["run_phase"] == "done"


def test_a_phase_that_switches_the_doc_phase_off_still_gets_it():
    """Only `push.enabled` is read again: the rest of the config is the one
    the run started with."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(doc=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert [role for role, *_ in r.spawned][-2:] == ["doc-writer",
                                                         "test-agent"]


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
