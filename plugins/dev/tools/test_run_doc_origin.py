"""Tests for run_doc_origin.py: what a doc-writer's dispatch says of the commits on origin that its
docs are written without, why the driver left them out, and which docs they changed (AIWF-438).

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_doc_origin.py` or via pytest.
"""

import contextlib
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import tail_prompts  # noqa: E402
from testkit_docs import documents  # noqa: E402
from testkit_driver import PROJECT, Bailout  # noqa: E402
from testkit_git import commit_file, local_commit, moved, plain_git, pushed, sh  # noqa: E402
from testkit_lease import leased_slice, origin_loop  # noqa: E402
from testkit_loop import FetchingLoop, V, run_to_exit  # noqa: E402
from testkit_script import coded, committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOCS,
    append_phase,
    flat,
    load_state,
    rc,
    tail_world,
    with_state,
)

NO_DOCS = tail_prompts.DOC_ORIGIN_NO_DOCS
CONFLICT = ("git's rebase did not finish, and the tree stands as it did (CONFLICT "
            "(content): Merge conflict in {})")


def doc_prompts(r):
    return [p for role, p in r.prompts if role == "doc-writer"]


def said(root, behind, tip, why, docs=NO_DOCS, line=DOCS):
    return (f"- {root}: origin/main holds {behind} commit(s) that {line} lacks, up "
            f"to\n  `{tip[:12]}`, and the driver left them out: {why}. {docs}\n")


@contextlib.contextmanager
def world(config=None):
    """`tail_world` over plain git: the slice, the code repo, the sibling, and
    the clone of each that another environment pushes from."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(
            tmp, rc(take_origin=True) if config is None else config)
        yield (slice_dir, repo, sib, Path(tmp) / "repo-elsewhere",
               Path(tmp) / "Sibling-elsewhere")


@contextlib.contextmanager
def at_the_docs(config=None, own=True):
    """A loop at the doc-writer's dispatch, with the slice, the code repo and
    the other clone of it: the base with a commit of its own unless `own` is
    false, and the doc branch cut from it once `cut` is called."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, other = leased_slice(
            tmp, rc(devlock=True, take_origin=True) if config is None
            else config)
        if own:
            local_commit(repo, "src/local.py")
        yield origin_loop(slice_dir, repo), slice_dir, repo, other


def cut(repo):
    sh(repo, "checkout", "-q", "-b", DOCS, "main")


def takes_it_by_hand(repo):
    """Origin in the base, whatever stood in the way."""
    sh(repo, "rebase", "-q", "-X", "theirs", "origin/main")


# -- over a whole run ----------------------------------------------------------

def test_the_doc_writer_hears_what_its_base_lacks_why_and_which_docs_changed():
    """The full test run's take met a conflict, and another slice had changed
    the doc plan itself: PilotApp slice 104 wrote its docs like that, and
    found it out by chance. The base is moved by nobody, and the run goes on."""
    if shutil.which("git") is None:
        return
    with world() as (slice_dir, repo, sib, other, _):
        tips, seen = [], {}

        def elsewhere(loop):
            pushed(other, "app.py", "app = 9\n")
            pushed(other, "docs/a.md", "a\n")
            pushed(other, "README.md", "read me\n")
            tips.append(pushed(other, "doc-plan.md", "another procedure\n"))

        def looks(loop):
            [seen["row"]] = loop.state["test_origin"]
            seen["cut_from"] = sh(repo, "rev-parse", "HEAD~1")

        phase, chart, review = coded(repo, sib)
        r = FetchingLoop(slice_dir, [
            phase, (*chart[:2], lambda loop: (chart[2](loop), elsewhere(loop))),
            review, documents((repo, "app.md", "the app\n", "docs: the app"),
                              also=[looks]),
            (*V["test_clean"], lambda loop: (
                takes_it_by_hand(repo), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert (seen["row"]["how"], seen["row"]["origin"]) == ("left", tips[0])
        assert seen["cut_from"] == seen["row"]["head"], "nobody moved the base"
        [prompt] = doc_prompts(r)
        line = said(repo, 4, tips[0], CONFLICT.format("app.py"),
                    "They changed 3 doc(s): `doc-plan.md`, which you execute, "
                    "`README.md`, `docs/a.md`.")
        assert flat(line) in flat(prompt)
        assert prompt.count("lacks, up to") == 1, "the sibling lacks nothing"


def test_a_base_that_lacks_nothing_changes_no_word_of_the_dispatch():
    if shutil.which("git") is None:
        return
    with world() as (slice_dir, repo, sib, other, _):
        phase, chart, review = coded(repo, sib)
        r = FetchingLoop(slice_dir, [
            phase, (*chart[:2], lambda loop: (
                chart[2](loop), pushed(other, "docs/a.md", "a\n"))),
            review, V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert load_state(slice_dir)["test_origin"][0]["how"] == "rebased"
        [prompt] = doc_prompts(r)
        assert ("so a doc that a build or a test reads is\n  yours to check.\n"
                "- A doc edit in the spec repo, ") in prompt
        assert "origin/main" not in prompt


def test_what_came_in_behind_the_full_test_run_is_fetched_and_told():
    """Another slice pushed during the review, to both repos. A doc edit in
    the sibling is committed on its base, so it has a line of its own."""
    if shutil.which("git") is None:
        return
    with world() as (slice_dir, repo, sib, other, sib_other):
        tips, taken = [], []
        *phases, review = coded(repo, sib)
        r = FetchingLoop(slice_dir, [
            *phases, (*review, lambda loop: tips.extend([
                pushed(other, "src/one.py", "one = 1\n"),
                pushed(sib_other, "README.md", "the chart\n")])),
            (*V["doc_done"], lambda loop: taken.extend(
                loop.state.get("test_origin") or [])),
            (*V["test_clean"], lambda loop: (
                takes_it_by_hand(repo), takes_it_by_hand(sib),
                pushes_the_slice(repo, sib)(loop)))], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        [prompt] = doc_prompts(r)
        untried = tail_prompts.DOC_ORIGIN_UNTRIED
        for line in (said(repo, 1, tips[0], untried),
                     said(sib, 1, tips[1], untried,
                          "They changed 1 doc(s): `README.md`.", line="main")):
            assert flat(line) in flat(prompt)
        assert not taken, "the fetch moves nothing"


def test_a_fetch_that_fails_before_the_docs_stops_nothing():
    if shutil.which("git") is None:
        return
    with world() as (slice_dir, repo, sib, other, _):
        *phases, review = coded(repo, sib)
        r = FetchingLoop(slice_dir, [
            *phases, (*review, lambda loop: pushed(other, "docs/a.md", "a\n")),
            V["doc_done"],
            (*V["test_clean"], lambda loop: (
                takes_it_by_hand(repo), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo)
        fetch = r._fetch_origin

        def no_network(root):
            if r.state["run_phase"] == "docs":
                raise Bailout("protocol_failure",
                              details="git fetch origin failed:\nno route")
            fetch(root)

        r._fetch_origin = no_network
        assert run_to_exit(r) == 0 and not r.script
        assert "origin/main" not in doc_prompts(r)[0]
        assert ("[doc-phase] origin not fetched in repo, the refs it has stand "
                "— git fetch origin failed: no route") in (
                    slice_dir / "log.txt").read_text()


def test_a_later_run_of_the_docs_is_told_of_origin_as_it_stands_then():
    """Acceptance's finding had a phase run after the first docs."""
    if shutil.which("git") is None:
        return
    with world(rc()) as (slice_dir, repo, sib, other, _):
        tips = []
        *phases, review = coded(repo, sib)
        r = FetchingLoop(slice_dir, [
            *phases, review, V["doc_done"],
            ("test-agent", {"outcome": "findings", "summary": "a gap"},
             append_phase("3", "The gap")),
            (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                            "P3: the gap")),
            (*V["review_signoff"], lambda loop: tips.append(
                pushed(other, "docs/a.md", "a\n"))),
            V["doc_done"],
            (*V["test_clean"], lambda loop: (
                takes_it_by_hand(repo), pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        first, second = doc_prompts(r)
        assert "origin/main" not in first
        assert flat(said(repo, 1, tips[0], tail_prompts.DOC_ORIGIN_OFF,
                         "They changed 1 doc(s): `docs/a.md`.")) in flat(second)


def test_a_round_dispatched_afresh_after_a_stop_is_told_what_came_in_over_it():
    """One whose session is taken up goes on from the dispatch that it has."""
    if shutil.which("git") is None:
        return
    for session in (None, "sess-1"):
        with world() as (slice_dir, repo, sib, other, _):
            def stops(loop):
                raise KeyboardInterrupt

            r = FetchingLoop(slice_dir, [
                *coded(repo, sib), (*V["doc_done"], stops)], repo_root=repo)
            assert run_to_exit(r) == 130
            assert "origin/main" not in doc_prompts(r)[0]
            with_state(slice_dir, in_flight={
                "phase": None, "role": "doc-writer", "round": 1,
                "verdict_path": str(slice_dir / "doc_phase_result.json"),
                "session": session, "started_at": "t"})
            tip = pushed(other, "docs/a.md", "a\n")
            r = FetchingLoop(slice_dir, [
                V["doc_done"],
                (*V["test_clean"], lambda loop, repo=repo, sib=sib: (
                    takes_it_by_hand(repo), pushes_the_slice(repo, sib)(loop)))],
                resume=True, repo_root=repo)
            assert run_to_exit(r) == 0 and not r.script
            [prompt] = doc_prompts(r)
            assert (flat(said(repo, 1, tip, tail_prompts.DOC_ORIGIN_UNTRIED,
                              "They changed 1 doc(s): `docs/a.md`."))
                    in flat(prompt)) is (session is None)


# -- why they were left out ----------------------------------------------------

def test_the_reason_is_the_last_try_s_while_the_base_lacks_what_it_was_of():
    """With how many commits have come in since; and once somebody took them by
    hand over a stop, it is the reason for nothing."""
    if shutil.which("git") is None:
        return
    with at_the_docs(own=False) as (r, _, repo, other):
        commit_file(repo, "docs/runbook.md", "restart: ours\n", "local: runbook")
        first = pushed(other, "docs/runbook.md", "restart: theirs\n")
        assert r._take_test_origin() is False
        cut(repo)
        why = CONFLICT.format("docs/runbook.md")
        runbook = "They changed 1 doc(s): `docs/runbook.md`."
        assert r._doc_origin_lines(DOCS) == said(repo, 1, first, why, runbook)
        pushed(other, "src/one.py", "one = 1\n")
        tip = pushed(other, "src/two.py", "two = 2\n")
        assert r._doc_origin_lines(DOCS) == said(
            repo, 3, tip, f"{why}. Of them, 2 came in after it tried", runbook)
        sh(repo, "rebase", "-q", "-X", "theirs", first)
        assert r._doc_origin_lines(DOCS) == said(
            repo, 2, tip, "it last tried to take origin in at "
            f"`{first[:12]}`, and they have come in since")


def test_what_came_in_behind_a_take_is_said_to_have():
    if shutil.which("git") is None:
        return
    with at_the_docs() as (r, _, repo, other):
        taken = pushed(other, "src/one.py", "one = 1\n")
        assert r._take_test_origin() is True
        cut(repo)
        assert r._doc_origin_lines(DOCS) == ""
        tip = pushed(other, "src/two.py", "two = 2\n")
        assert r._doc_origin_lines(DOCS) == said(
            repo, 1, tip, f"it last took origin in at `{taken[:12]}`, and they "
            "have come in since")


def test_a_try_at_a_phase_s_start_counts_as_the_last_one():
    """A fix phase runs after the full test run, whose own row then tells of an
    older try. Without `take_origin` it is the only kind there is."""
    if shutil.which("git") is None:
        return
    for config in (None, rc(devlock=True)):
        with at_the_docs(config, own=False) as (r, _, repo, other):
            start = pushed(other, "src/one.py", "one = 1\n")
            r._fetch_origin(repo)
            r._sync_base("1", repo, "main")             # fast-forwarded
            assert r.state["origin_tried"] == {
                str(repo): {"origin": start, "why": None}}
            pushed(other, "src/two.py", "two = 2\n")
            commit_file(repo, "src/two.py", "two = 'ours'\n", "local: two")
            if r.cfg.takes_origin:
                assert r._take_test_origin() is False
            tip = pushed(other, "src/three.py", "three = 3\n")
            r._fetch_origin(repo)
            assert r._sync_base("2", repo, "main") is None
            cut(repo)
            why = ("git's rebase did not finish, and the tree stands as it did "
                   "(CONFLICT (add/add): Merge conflict in src/two.py)")
            assert r._doc_origin_lines(DOCS) == said(repo, 2, tip, why)
            sh(repo, "checkout", "-q", "main")
            takes_it_by_hand(repo)
            taken = pushed(other, "src/four.py", "four = 4\n")
            r._fetch_origin(repo)
            assert r._sync_base("3", repo, "main")["how"] == "rebased"
            tip = pushed(other, "src/five.py", "five = 5\n")
            assert r._doc_origin_lines("main") == said(
                repo, 1, tip, f"it last took origin in at `{taken[:12]}`, and "
                "they have come in since", line="main")


def test_a_fast_forward_that_git_refused_is_the_reason():
    if shutil.which("git") is None:
        return
    with at_the_docs(own=False) as (r, _, repo, other):
        tip = pushed(other, "docs/runbook.md", "restart: theirs\n")
        (repo / "docs" / "runbook.md").write_text("restart: half an edit\n")
        r._fetch_origin(repo)
        r._sync_base("1", repo, "main")
        sh(repo, "checkout", "-q", "--", "docs/runbook.md")
        line = r._doc_origin_lines("main")
        assert line.startswith(said(repo, 1, tip, "main was not fast-forwarded "
                                    "(error: Your local changes ",
                                    line="main").partition(". None")[0]), line


def test_with_no_try_on_record_the_dispatch_says_why_there_is_none():
    """And makes up no other reason: a repo the plan holds, a project that
    pushes nothing, one that has the driver take origin at a phase's start
    alone, a base with nothing of its own."""
    if shutil.which("git") is None:
        return
    for config, own, hold, why in (
            (None, True, False, tail_prompts.DOC_ORIGIN_UNTRIED),
            (None, True, True, "the plan holds its push (prd rolls on this push)"),
            (rc(push=False), True, False, "the project does not push"),
            (rc(devlock=True), True, False, tail_prompts.DOC_ORIGIN_OFF),
            (None, False, False, "main has no commit of its own to push, and the "
                                 "driver passes such a repo over")):
        with at_the_docs(config, own) as (r, slice_dir, repo, other):
            if hold:
                with open(slice_dir / "plan.md", "a") as plan:
                    plan.write(f"\n## Push holds\n\n- {PROJECT} — prd rolls on "
                               "this push\n")
            cut(repo)
            tip = pushed(other, "src/one.py", "one = 1\n")
            assert r._doc_origin_lines(DOCS) == said(repo, 1, tip, why), why
            assert "origin_tried" not in r.state


def test_a_run_that_an_older_plugin_began_has_its_reason_in_test_origin():
    if shutil.which("git") is None:
        return
    with at_the_docs() as (r, _, repo, other):
        cut(repo)
        older = {"repo": str(repo), "origin": "0" * 40, "how": "left",
                 "why": "an older one"}
        tip = pushed(other, "src/one.py", "one = 1\n")
        r.state["test_origin"] = [
            older, {**older, "origin": tip, "why": "the tree in it is dirty"},
            {**older, "repo": "/elsewhere"}]
        assert r._doc_origin_lines(DOCS) == said(
            repo, 1, tip, "the tree in it is dirty")


# -- which docs they changed ---------------------------------------------------

def test_a_writer_that_merged_origin_into_its_branch_lacks_nothing():
    """What counts is the branch it writes on, not the base it was cut from."""
    if shutil.which("git") is None:
        return
    with at_the_docs() as (r, _, repo, other):
        cut(repo)
        pushed(other, "docs/a.md", "a\n")
        assert r._doc_origin_lines(DOCS)
        sh(repo, "merge", "-q", "--no-edit", "origin/main")
        assert r._doc_origin_lines(DOCS) == ""


def test_the_docs_are_named_up_to_a_limit_with_the_doc_plan_first():
    """Pages by their suffix and no other file of a docs folder; both paths of
    one that was moved; and the doc plan whatever it is called, past the limit
    too."""
    if shutil.which("git") is None:
        return
    with at_the_docs(rc(take_origin=True).replace(
            'plan = "doc-plan.md"', 'plan = "docs/zz-procedure.txt"')) as (
                r, _, repo, other):
        cut(repo)
        for name in ("docs/tool.py", "docs/notes.txt", "src/one.py"):
            pushed(other, name, "x\n")
        assert r._doc_origin_lines(DOCS).endswith(f"{NO_DOCS}\n")
        moved(other, "docs/runbook.md", "manual/Runbook.MDX",
              **{"guide.rst": "x\n", "docs/zz-procedure.txt": "x\n",
                 "docs/ä.md": "x\n"})
        line = r._doc_origin_lines(DOCS)
        assert line.endswith(
            "They changed 5 doc(s): `docs/zz-procedure.txt`, which you execute, "
            "`docs/runbook.md`, `docs/ä.md`, `guide.rst`, "
            "`manual/Runbook.MDX`.\n"), line
        for n in range(20):
            (other / "docs" / f"p{n:02}.md").write_text("x\n")
        sh(other, "add", "-A")
        sh(other, "commit", "-qm", "twenty pages")
        sh(other, "push", "-q", "origin", "main")
        line = r._doc_origin_lines(DOCS)
        assert "They changed 25 doc(s): `docs/zz-procedure.txt`, which" in line
        assert line.endswith("`docs/p18.md` and 5 more.\n"), line
        assert line.count("`docs/") == 20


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
