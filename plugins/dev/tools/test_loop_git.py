"""Tests for loop_git — the tree a working tree makes, what changed between two trees, and
the paths a refused merge names. Each runs over a real git repo, in a temporary folder.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_loop_git.py` or via pytest.
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import loop_git  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402


def split_repo(tmp):
    """A real repo laid out as split_components lays its components out,
    everything committed on main: (the repo, that commit)."""
    repo = Path(tmp) / "repo"
    for rel in ("frontend/App.tsx", "backend/api.py",
                "backend/worker/job.py", "README.md", ".gitignore"):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("*.log\n" if rel == ".gitignore" else f"{rel}\n")
    sh(repo, "init", "-q", "-b", "main")
    sh(repo, "add", "-A")
    sh(repo, "commit", "-qm", "init")
    return repo, sh(repo, "rev-parse", "HEAD")


def test_content_tree_is_the_tree_a_commit_of_the_working_tree_makes():
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo, _ = split_repo(tmp)
        clean = loop_git.content_tree(repo)
        assert clean == sh(repo, "rev-parse", "HEAD^{tree}")
        index = repo / ".git" / "index"
        before = index.read_bytes()
        (repo / "README.md").write_text("changed\n")
        (repo / "new.py").write_text("new\n")
        dirty = loop_git.content_tree(repo)
        assert dirty != clean
        assert index.read_bytes() == before, "the real index is untouched"
        # an ignored file, or a timestamp, is no part of it
        (repo / "run.log").write_text("noise\n")
        os.utime(repo / "README.md", (0, 0))
        assert loop_git.content_tree(repo) == dirty
        assert index.read_bytes() == before
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "work")
        assert sh(repo, "rev-parse", "HEAD^{tree}") == dirty
        assert loop_git.content_tree(repo) == dirty
        # a linked worktree has an index of its own, and a tree of its own
        work = Path(tmp) / "work"
        sh(repo, "worktree", "add", "-q", "-b", "side", str(work))
        assert loop_git.content_tree(work) == dirty
        (work / "side.py").write_text("side\n")
        work_index = Path(sh(work, "rev-parse", "--git-path", "index"))
        assert work_index.is_absolute()
        before = work_index.read_bytes()
        side = loop_git.content_tree(work)
        assert side != dirty and work_index.read_bytes() == before
        assert loop_git.content_tree(repo) == dirty
        sh(work, "add", "-A")
        sh(work, "commit", "-qm", "side")
        assert sh(work, "rev-parse", "HEAD^{tree}") == side
    # no index yet: what is there, as the first commit will hold it
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo = Path(tmp)
        sh(repo, "init", "-q", "-b", "main")
        (repo / "a.py").write_text("a\n")
        first = loop_git.content_tree(repo)
        assert not (repo / ".git" / "index").exists()
        sh(repo, "add", "-A")
        sh(repo, "commit", "-qm", "first")
        assert sh(repo, "rev-parse", "HEAD^{tree}") == first
    # outside git, or nowhere at all: git's own message, never a hash
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        for where in (Path(tmp), Path(tmp) / "gone"):
            try:
                loop_git.content_tree(where)
            except ValueError as e:
                assert "git rev-parse --git-path index" in str(e), e
            else:
                raise AssertionError(f"{where} hashed")


def test_behaviour_unchanged_is_markdown_and_python_comments_and_formatting():
    """The change across which a gate takes an earlier green `test`
    (AIWF-142, AIWF-223): `.md` files, and `.py` files whose parsed tree
    is the same — not a docstring, not a comment in any other language."""
    tree_now = loop_git.content_tree
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo, _ = split_repo(tmp)
        api = repo / "backend" / "api.py"
        code = ('def handler(x):\n'
                '    """Return x, doubled."""\n'
                '    return compute(x, 2)\n')
        api.write_text(code)
        sh(repo, "commit", "-qam", "real python")
        base = sh(repo, "rev-parse", "HEAD^{tree}")
        unchanged = loop_git.behaviour_unchanged

        def reset():
            sh(repo, "reset", "-q", "--hard")
            sh(repo, "clean", "-qfd")
            assert tree_now(repo) == base

        # Markdown alone
        (repo / "README.md").write_text("more\n")
        (repo / "docs").mkdir()
        (repo / "docs" / "page.md").write_text("page\n")
        docs = tree_now(repo)
        assert unchanged(repo, base, docs)
        reset()
        # a comment, and a reformat that leaves the parsed tree as it was
        api.write_text('# the handlers\n\n'
                       'def handler(x):  # one of them\n'
                       '    """Return x, doubled."""\n\n'
                       '    return compute(\n'
                       '        x,\n'
                       '        2,\n'
                       '    )\n')
        assert unchanged(repo, base, tree_now(repo))
        # Markdown and a comment together
        (repo / "README.md").write_text("more\n")
        assert unchanged(repo, base, tree_now(repo))
        reset()
        # a docstring re-wrapped is a change: a docstring can be behaviour
        api.write_text(code.replace('"""Return x, doubled."""',
                                    '"""Return x,\n    doubled."""'))
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # a change to code
        api.write_text(code.replace("2)", "3)"))
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # a `.py` added, a `.py` deleted
        (repo / "backend" / "new.py").write_text("# a comment\n")
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        api.unlink()
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # a `.py` that no longer parses
        api.write_text(code + "def broken(:\n")
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # a change of mode alone
        api.chmod(0o755)
        moded = tree_now(repo)
        assert moded != base and not unchanged(repo, base, moded)
        reset()
        # a comment in a language that is not Python
        (repo / "frontend" / "App.tsx").write_text(
            "// a comment\nfrontend/App.tsx\n")
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # a file renamed to Markdown: its old end counts
        sh(repo, "mv", "backend/worker/job.py", "backend/worker/job.md")
        assert not unchanged(repo, base, tree_now(repo))
        reset()
        # no change at all is none of these; git that cannot say is no
        assert not unchanged(repo, base, base)
        assert not unchanged(Path(tmp) / "gone", base, docs)


def test_text_changes_names_the_files_whose_docstrings_changed():
    """AIWF-313: a change of docstrings, beside Markdown, comments and
    formatting, is one of text, and names the files that hold them; any
    code in it, and it is none."""
    code = ('"""The api."""\n\n\nclass Api:\n    """Answers."""\n\n'
            '    async def get(self):\n        """One, by id."""\n'
            '        return "doc"\n')
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo, _ = split_repo(tmp)
        api, job = repo / "backend" / "api.py", repo / "backend/worker/job.py"
        api.write_text(code)
        job.write_text("run = 1\n")
        sh(repo, "commit", "-qam", "real python")
        base = sh(repo, "rev-parse", "HEAD^{tree}")

        def changes(api_text, job_text="run = 1\n"):
            api.write_text(api_text)
            job.write_text(job_text)
            return loop_git.text_changes(repo, base, loop_git.content_tree(repo))

        # the module's, a class's, an async method's, each re-wrapped or
        # reworded, and one taken out
        for old, new in (('"""The api."""', '"""The\napi."""'),
                         ('"""Answers."""', '"""Answers a read."""'),
                         ('"""One, by id."""', '"""One,\n        by id."""'),
                         ('    """Answers."""\n\n', "")):
            assert changes(code.replace(old, new)) == ("backend/api.py",), new
        # a comment elsewhere names no file; both files, where both changed
        assert changes(code.replace("The api", "An api"),
                       "run = 1  # once\n") == ("backend/api.py",)
        assert changes(code, "run = 1  # once\n") == ()
        (repo / "README.md").write_text("more\n")
        assert changes(code.replace("The api", "An api")) == ("backend/api.py",)
        # a string that is no docstring, a docstring beside code, and code in
        # another file
        assert changes(code.replace('return "doc"', 'return "docs"')) is None
        assert changes(code.replace("The api", "An api").replace(
            "get(self)", "get(self, x)")) is None
        assert changes(code.replace("The api", "An api"), "run = 2\n") is None
        # no change at all, and git that cannot say
        assert loop_git.text_changes(repo, base, base) is None
        assert loop_git.text_changes(Path(tmp) / "gone", base, base) is None


def test_what_stands_in_a_merges_way_is_read_off_either_refusal():
    tracked = ("Updating c4a5e87..6cfb80c\n"
               "error: Your local changes to the following files would be "
               "overwritten by merge:\n\tapi.md\n\tdocs/b c.md\n"
               "Please commit your changes or stash them before you merge.\n"
               "Aborting")
    untracked = ("error: The following untracked working tree files would be "
                 "overwritten by merge:\n\tnew.md\n"
                 "Please move or remove them before you merge.\nAborting")
    staged = ("error: Your local changes to the following files would be "
              "overwritten by merge:\n  staged.md\n"
              "Merge with strategy ort failed.")
    assert loop_git.overwritten_paths(tracked) == ["api.md", "docs/b c.md"]
    assert loop_git.overwritten_paths(untracked) == ["new.md"]
    assert loop_git.overwritten_paths(staged) == ["staged.md"]
    assert loop_git.overwritten_paths(
        "CONFLICT (content): Merge conflict in api.md\n"
        "Automatic merge failed; fix conflicts and then commit the "
        "result.") == []


def test_a_file_that_one_side_took_away_and_the_other_changed_is_like_neither():
    """Nor is one that the one side moved and the other has not: where only one
    of them has a file, a merge leaves it as that one has it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        repo, base = split_repo(tmp)

        def commit(change):
            sh(repo, "checkout", "-q", "--detach", base)
            change()
            sh(repo, "add", "-A")
            sh(repo, "commit", "-qm", "work")
            return sh(repo, "rev-parse", "HEAD")

        api, at = repo / "backend/api.py", "frontend/déjà vu.py"
        changed = commit(lambda: api.write_text("changed\n"))
        gone = commit(api.unlink)
        moved = commit(lambda: api.rename(repo / at))
        for now, tree, path in ((changed, gone, "backend/api.py"),
                                (gone, changed, "backend/api.py"),
                                (moved, gone, at)):
            met = loop_git.laid(repo, base, now, f"{tree}^{{tree}}")
            assert loop_git.changed_names(repo, met, tree) == (path,)
            assert path in loop_git.changed_names(repo, met, now)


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
