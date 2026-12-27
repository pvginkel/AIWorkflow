"""Tests for run_handover.py: what a code-writer's verdict stops the run with, and what the
driver keeps of it.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import step_lists  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import flat, load_state, make_sibling, make_slice, rc, reviews_of  # noqa: E402
from testkit_verdicts import ledger  # noqa: E402

# -- a phase's commits outside its Target, by its writer's word (AIWF-342) -----

def commits_there(repo, *files, on=None):
    """A commit in `repo` that changes `files`, each to a line of its own, on
    the branch `on` or the one checked out; its sha."""
    if on:
        sh(repo, "checkout", "-q", "-B", on)
    for name in files:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{name} now\n")
        sh(repo, "add", name)
    sh(repo, "commit", "-qm", f"changes {', '.join(files)}")
    return sh(repo, "rev-parse", "HEAD")


def outside_run(tmp, made, body="", tail=TAIL, outcome="done"):
    """A phase on the code repo whose writer commits there and, by `made`, given
    the specs repo and the code repo, elsewhere: what `made` answers is its
    verdict's `commits`. The review and the docs run after it, over real git."""
    slice_dir, repo = make_slice(
        tmp, phases=[("1", "Backend", PROJECT, False, body)],
        config=rc(push=False))
    specs = (Path(tmp) / "specs").resolve()
    shutil.rmtree(specs / ".git")
    (specs / "golden").mkdir()
    for name in ("card.md", "private.md"):
        (specs / "golden" / name).write_text(f"{name} before\n")
    for where in (specs, repo):
        sh(where, "init", "-q", "-b", "main")
        sh(where, "add", "-A")
        sh(where, "commit", "-qm", "init")
    verdict = {"outcome": outcome, "summary": "built"}

    def works(loop):
        commits_there(repo, "src/work.py")
        verdict["commits"] = made(specs, repo)
    r = RealGitLoop(slice_dir, [
        ("code-writer", verdict, works),
        *([V["review_signoff"], *tail] if outcome == "done" else [])],
        repo_root=repo)
    return slice_dir, specs, r, run_to_exit(r)


def named(repo, sha):
    return {"repo": str(repo), "sha": sha}


def test_a_phases_commit_outside_its_target_is_in_the_reviews_and_the_docs_files():
    """RecipeImportServer slice 004's P3 targeted the backend and moved a golden
    card in the spec repo, which can turn the suite green by itself: no file
    held it and no row said so. A commit on the phase's own branch is in its
    range, and one of the slice's folder alone in no file, as before."""
    seen = {}

    def made(specs, repo):
        seen["card"] = commits_there(specs, "golden/card.md")
        note = commits_there(specs, "slices/074_test_slice/notes.md")
        return [named(specs, seen["card"][:12]), named(specs, note),
                named(repo, sh(repo, "rev-parse", "HEAD"))]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(tmp, made)
        assert code == 0 and not r.script
        kept = load_state(slice_dir)["phases"]["1"]["outside_commits"]
        assert kept[0] == named(specs, seen["card"]) and len(kept) == 2
        for role, folder in (("code-reviewer", "review/diff_r1"),
                             ("doc-writer", "doc_phase")):
            files = sorted(f.name for f in (slice_dir / folder).glob("*.diff"))
            assert files == ["repo.diff", "specs.diff"], role
            text = (slice_dir / folder / "specs.diff").read_text()
            assert text.startswith(
                f"{specs} — P1, a commit outside its Target: git diff "), role
            assert f"..{seen['card'][:12]}\n" in text
            assert "+golden/card.md now" in text and "notes.md" not in text
            assert text.count("git diff ") == 1
            [prompt] = [p for who, p in r.prompts if who == role]
            assert f"- {specs}: {slice_dir / folder / 'specs.diff'} (P1" \
                in prompt
            assert "changes nothing but paths" not in prompt
        [review] = reviews_of(r)
        assert f"the driver ran no suite in {specs}" in flat(review)


def test_a_phases_commit_the_driver_cannot_diff_has_a_row_that_says_so():
    def made(specs, _):
        commits_there(specs, "golden/card.md", on="side")
        sh(specs, "checkout", "-q", "main")
        commits_there(specs, "api.md")
        sh(specs, "merge", "-q", "--no-edit", "side")
        return [named(specs, "f" * 40),
                named(specs, sh(specs, "rev-list", "--max-parents=0", "HEAD")),
                named(specs, sh(specs, "rev-parse", "HEAD")),
                named(specs.parent / "gone", "a" * 40), "the golden card"]
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(tmp, made)
        assert code == 0 and not r.script
        for role in ("code-reviewer", "doc-writer"):
            [prompt] = [flat(p) for who, p in r.prompts if who == role]
            for what in (f"{specs} {'f' * 40} — no such commit there",
                         "— a root commit, with no parent",
                         "— a merge commit, whose diff",
                         f"{'a' * 40} — not a git checkout",
                         '"the golden card" — unreadable'):
                assert what in prompt, (role, what)
            assert prompt.count(
                "- P1, a commit its writer reported outside its Target: ") == 5
            assert "changed nothing in" not in prompt
        assert not (slice_dir / "review" / "diff_r1" / "specs.diff").exists()
    # and a report that is no list at all
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        _, _, r, code = outside_run(tmp, lambda *_: "one in the specs")
        assert code == 0
        assert '"one in the specs" — unreadable' in flat(reviews_of(r)[0])


def test_a_commit_outside_a_target_holds_back_what_is_never_to_be_printed():
    """By a `Review:` line or the writer's word, in the review as in the docs;
    where nothing else is in it, a row says so."""
    for ledgered in (False, True):
        def made(specs, _, ledgered=ledgered):
            both = [commits_there(specs, "golden/card.md", "golden/private.md"),
                    ""]
            (specs / "golden" / "private.md").write_text("once more\n")
            sh(specs, "commit", "-qam", "private")
            both[1] = sh(specs, "rev-parse", "HEAD")
            if not ledgered:
                return [named(specs, sha) for sha in both]
            path = specs / "slices" / "074_test_slice" / "ledger.md"
            path.write_text(ledger(*(("it", str(specs), sha)
                                     for sha in both)))
            sh(specs, "add", "-A")
            sh(specs, "commit", "-qm", "the ledger")
            return []
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, specs, r, code = outside_run(
                tmp, made, "Never print: golden/private.md\n"
                + ("Review: ledger.md\n" if ledgered else ""))
            assert code == 0 and not r.script
            for role, folder in (("code-reviewer", "review/diff_r1"),
                                 ("doc-writer", "doc_phase")):
                text = (slice_dir / folder / "specs.diff").read_text()
                assert "+golden/card.md now" in text, (role, ledgered)
                assert "private" not in text, (role, ledgered)
                [prompt] = [flat(p) for who, p in r.prompts if who == role]
                assert "`golden/private.md`" in prompt
                assert "changes nothing but paths that plan.md marks never to " \
                    "print, so no file above has it" in prompt


def test_the_paths_a_repos_own_phase_never_prints_are_out_of_anothers_commit():
    """P1 landed in Deploy and names a path of it; P2, on the code repo, made a
    commit there too."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "Chart", "../Deploy", True, "Never print: keys.txt\n"),
            ("2", "Backend", PROJECT, True)])
        deploy = make_sibling(tmp, name="Deploy")
        specs = (Path(tmp) / "specs").resolve()
        for where in (specs, deploy):
            shutil.rmtree(where / ".git", ignore_errors=True)
        for where in (specs, deploy, repo):
            sh(where, "init", "-q", "-b", "main")
            sh(where, "add", "-A")
            sh(where, "commit", "-qm", "init", "--allow-empty")
        start = sh(deploy, "rev-parse", "HEAD")
        landed = commits_there(deploy, "chart.yaml", "keys.txt")
        (deploy / "keys.txt").write_text("another\n")
        (deploy / "chart.yaml").write_text("the backend's\n")
        sh(deploy, "commit", "-qam", "for the backend")
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main", str(deploy): "main"},
                   "phases": {
            "1": {"status": "merged", "target": "../Deploy", "landed": {
                "root": str(deploy), "base": start, "head": landed}},
            "2": {"status": "merged", "target": PROJECT, "outside_commits": [
                named(deploy, sh(deploy, "rev-parse", "HEAD"))]}}}
        _, held_out, _, clones = r._write_review_diffs(1, ["2"])
        text = (slice_dir / "review" / "diff_r1" / "Deploy.diff").read_text()
        assert "+the backend's" in text and "another" not in text
        assert "`keys.txt`" in held_out
        assert clones == [], "Deploy has a manifest, so it is swept"


def test_a_commit_outside_the_target_outlives_the_round_that_made_it():
    """A writer that asks, or whose round comes to nothing more, has made it all
    the same; and a phase that made one landed something."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, specs, r, code = outside_run(
            tmp, lambda specs, _: [named(specs, commits_there(
                specs, "golden/card.md"))], outcome="question")
        assert code == 4
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["outside_commits"] == [
            named(specs, sh(specs, "log", "-1", "--format=%H", "--",
                            "golden/card.md"))]
        ps.update(status="merged", landed={
            "root": str(r.repo_root), "base": "HEAD", "head": "HEAD"})
        r.state["phases"]["1"] = ps
        assert not r._landed_empty("1") and r._ledger_gained("1", ps)
        del ps["outside_commits"]
        assert r._landed_empty("1") and not r._ledger_gained("1", ps)


# -- a question, a blocked and an action, which stop the run ------------------

def test_executor_question_bails_as_operator_question():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "question",
                                   "summary": "which auth scheme?"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "operator_question"
        assert bail["question"] is True
        assert "which auth scheme?" in bail["details"]


def test_executor_blocked_bails_as_error():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [("code-writer", {"outcome": "blocked",
                                   "summary": "harness broken"})]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and bail["question"] is False


def test_a_code_writers_action_bails_run_action_with_an_action_ask():
    cases = (
        ({"outcome": "action", "summary": "Run `terraform plan` in infra/.",
          "paste_back": "the plan's\n  summary line"},
         "## The code-writer's action in P1\n\nRun `terraform plan` in "
         "infra/.\n\n**What to paste back:** the plan's summary line"),
        ({"outcome": "action", "summary": "Rotate the key in the vault."},
         "## The code-writer's action in P1\n\nRotate the key in the vault."),
        ({"outcome": "action", "summary": "", "paste_back": " "},
         "## The code-writer's action in P1\n\n(the code-writer gave no "
         "text)"))
    for verdict, said in cases:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [("code-writer", verdict)],
                             repo_root=repo)
            assert run_to_exit(r) == 4
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "run_action" and bail["question"] is True
            assert bail["phase"] == "1"
            assert bail["details"] == verdict["summary"]
            document = Path(bail["document"])
            assert document == slice_dir / "asks" / "1-run-action.md"
            doc = document.read_text()
            assert "Slice 074: an action from the run" in doc
            assert said + "\n\n```action id=A1\n```" in doc, doc
            assert ("The run of slice 074 stopped in P1 on an action that has "
                    "to be done outside the run. Once it is done, what you "
                    "paste back with Done goes into plan.md's rulings, and "
                    "the run resumes where it stopped: the role after it "
                    "reads it there.") in doc.replace("\n", " ")
            if not verdict.get("paste_back", "").strip():
                assert "What to paste back" not in doc
            state = load_state(slice_dir)
            # an action at the executor stage leaves no review-stage marker
            assert "run_action" not in state["phases"]["1"]
            assert state["why_next"] == {"P1": step_lists.ACTION_WHY}


def test_a_code_writers_action_attaches_its_renders_as_a_question_does():
    verdict = {"outcome": "action", "summary": "Check the header on staging.",
               "paste_back": "yes or no",
               "renders": ["renders/P1/header.png", "renders/P1/gone.png"]}

    def draw(loop):
        path = loop.slice_dir / "renders" / "P1" / "header.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG")

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", verdict, draw)],
                         repo_root=repo)
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "run_action"
        assert bail["attach"] == ["renders/P1/header.png"]
        doc = Path(bail["document"]).read_text()
        assert ("Check the header on staging.\n\nOpen the render attached to "
                "this document before you answer: `renders/P1/header.png`."
                "\n\n**What to paste back:** yes or no") in doc
        log = (slice_dir / "log.txt").read_text()
        assert ("[P1] a render the action lists is not attached — "
                "renders/P1/gone.png: no such file") in log
        assert "[P1] the action attaches 1 render(s)" in log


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
