"""Tests for put_aside — what a resume finds in a repo and cannot tell for the
run's own, kept before the driver resets anything. Over real git, on the
scripted loop of test_run_loop.py: no session and no suite runs. What each step
of the run does with it is tested there, with that step.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_put_aside.py` or via pytest.
"""

import ast
import contextlib
import json
import sys
import tempfile
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out  # noqa: E402
import put_aside  # noqa: E402
import test_run_loop as t  # noqa: E402

BRANCH = t.DOCS


@contextlib.contextmanager
def on_a_branch(*commits):
    """A repo on BRANCH, cut from main, with a commit per subject of
    `commits`: (a loop over it, the repo, their shas)."""
    with tempfile.TemporaryDirectory() as tmp, t.plain_git():
        slice_dir, repo, _, _ = t.tail_world(tmp)
        r = t.RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main"}, "history": []}
        t.sh(repo, "checkout", "-qb", BRANCH)
        yield r, repo, [t.commit_file(repo, f"{n}.md", "x\n", subject)
                        for n, subject in enumerate(commits)]


def events(loop):
    return [e for e in json.loads((loop.slice_dir / "close-out.json")
                                  .read_text())["entries"]
            if e["kind"] == "event"]


def leave(loop, repo, mine):
    put_aside.leave(loop, "docs", repo, BRANCH, "main", mine)
    assert t.sh(repo, "branch", "--show-current") == "main"
    assert not t.sh(repo, "branch", "--list", BRANCH)


def asides(repo):
    return t.sh(repo, "branch", "--list", "aside/*",
                "--format=%(refname:short)").split()


def test_a_branch_goes_with_what_the_round_is_known_to_have_made():
    with on_a_branch("docs: one", "docs: two") as (r, repo, _):
        mine = put_aside.own(r, repo, BRANCH, "main")
        leave(r, repo, mine)
        assert not asides(repo) and "put_aside" not in r.state
        assert t.real_log(repo) == ["init"]


def test_a_branch_nothing_is_known_of_is_kept_whole():
    """The driver was killed with the session, so what it left was not read:
    none of it is taken for the run's, nor for a hand's that the base may
    take."""
    with on_a_branch("docs: one", "by hand") as (r, repo, shas):
        leave(r, repo, None)
        assert asides(repo) == ["aside/074-docs"]
        assert t.real_log(repo) == ["init"]
        [row] = r.state["put_aside"]
        assert [c["sha"] for c in row["commits"]] == shas


def test_a_commit_the_base_cannot_take_is_kept():
    """Made by hand on the branch, with another on the base since."""
    with on_a_branch("by hand") as (r, repo, shas):
        t.sh(repo, "checkout", "-q", "main")
        t.commit_file(repo, "base.md", "x\n", "on the base")
        leave(r, repo, {"commits": [], "tree": None})
        assert t.real_log(repo) == ["on the base", "init"]
        assert asides(repo) == ["aside/074-docs"]


def test_each_branch_has_a_name_of_its_own_and_no_commit_two():
    """A kill can fall behind the branch, or behind its row on record, and the
    resume comes past here again."""
    for told in (False, True):
        with on_a_branch("by hand") as (r, repo, shas):
            put = put_aside.keep if told else put_aside.name_tip
            put(r, "docs", repo, shas, BRANCH)
            leave(r, repo, None)
            assert asides(repo) == ["aside/074-docs"]
            assert len(r.state["put_aside"]) == 1

    with on_a_branch("by hand") as (r, repo, shas):
        leave(r, repo, None)
        t.sh(repo, "checkout", "-qb", BRANCH)
        t.commit_file(repo, "again.md", "x\n", "by hand again")
        leave(r, repo, None)
        assert asides(repo) == ["aside/074-docs", "aside/074-docs-2"]


def test_uncommitted_work_goes_only_where_it_is_as_the_round_left_it():
    for since, kept in ((None, False), ("more\n", True)):
        with on_a_branch() as (r, repo, _):
            (repo / "app.py").write_text("half\n")
            (repo / "new.md").write_text("half\n")
            mine = put_aside.own(r, repo, BRANCH, "main")
            assert mine["commits"] == [] and mine["tree"]
            if since:
                (repo / "new.md").write_text(since)
            leave(r, repo, mine)
            assert not t.sh(repo, "status", "--porcelain")
            aside = r.slice_dir / "set-aside"
            assert aside.exists() is kept
            if kept:
                assert "+half" in (aside / "docs-repo.patch").read_text()
                assert (aside / "docs-repo-untracked" / "new.md").read_text() \
                    == "more\n"
                assert (aside / ".gitignore").read_text() == "*\n"


def test_a_version_that_was_staged_and_then_edited_over_is_kept():
    """No file has it any more, and the patch of the tree has the later one
    alone: it was gone with the index (advisory 22 of the review of the driver's
    fixes). What was staged and stands so has no second patch."""
    staged, later = "app = 'staged'\n", "app = 'later'\n"
    for on_top, kept in ((later, [staged, later]), (staged, [staged]),
                         ("app = 1\n", [staged])):     # as HEAD has it
        with on_a_branch() as (r, repo, _):
            (repo / "app.py").write_text(staged)
            t.sh(repo, "add", "app.py")
            (repo / "app.py").write_text(on_top)
            leave(r, repo, None)
            put_aside.report(r)
            [event], found = events(r), []
            for patch in sorted((r.slice_dir / "set-aside").glob("*.patch")):
                holds = bool(patch.stat().st_size)
                assert (f"{patch.name}`" in event["body"][-1]) is holds
                if holds:
                    t.sh(repo, "apply", str(patch))
                    found.append((repo / "app.py").read_text())
                    t.sh(repo, "checkout", "-q", "app.py")
            assert found == kept


def test_an_event_over_new_files_alone_names_no_patch():
    """`git apply` refuses the empty one that it told the operator to apply."""
    with on_a_branch() as (r, repo, _):
        (repo / "new.md").write_text("by hand\n")
        leave(r, repo, None)
        put_aside.report(r)
        said = events(r)[0]["body"][-1]
        assert ("1 new file(s), in the slice folder's "
                "`set-aside/docs-repo-untracked`") in said
        assert "apply" not in said and ".patch" not in said


def test_a_save_that_fails_resets_nothing():
    with on_a_branch("by hand") as (r, repo, _):
        (repo / "app.py").write_text("by hand\n")
        (r.slice_dir / "set-aside").write_text("a file in the way\n")
        with contextlib.suppress(t.Bailout):
            put_aside.leave(r, "docs", repo, BRANCH, "main", None)
            raise AssertionError("no bail")
        assert (repo / "app.py").read_text() == "by hand\n"
        assert t.sh(repo, "branch", "--show-current") == BRANCH


def test_one_event_tells_the_operator_of_all_a_step_put_aside():
    """What, from which repo, and where it is. An event of the driver's goes to
    the record otherwise, where nobody looks for a commit of theirs."""
    with on_a_branch(*(f"by hand {n}" for n in range(12))) as (r, repo, shas):
        (repo / "app.py").write_text("by hand\n")
        leave(r, repo, None)
        put_aside.report(r)
        put_aside.report(r)
        [event] = events(r)
        assert close_out.route(event)[0] == "operator:risk"
        body = "\n".join(event["body"])
        assert body.count(f"- `{repo}`, as the doc phase started over") == 2
        assert "the slice folder's `set-aside/docs-repo.patch`" in body
        assert f"on the branch `aside/074-docs`, `{shas[0][:12]}` by hand 0; " \
            in body
        assert "by hand 9; 2 more" in body and "by hand 10" not in body
        assert {row["entry"] for row in r.state["put_aside"]} == {event["id"]}
        for row in r.state["put_aside"]:        # killed before that was saved
            row["entry"] = None
        put_aside.report(r)
        assert events(r) == [event]
        assert {row["entry"] for row in r.state["put_aside"]} == {event["id"]}


def test_an_event_that_could_not_be_written_is_the_next_calls():
    with on_a_branch("by hand") as (r, repo, _):
        leave(r, repo, None)
        store = close_out.store_path(r.slice_dir)
        held = store.read_text()
        store.write_text("an agent's edit\n")
        put_aside.report(r)
        assert r.state["put_aside"][0]["entry"] is None
        store.write_text(held)
        put_aside.report(r)
        assert len(events(r)) == 1 and r.state["put_aside"][0]["entry"]


def test_the_module_reaches_the_driver_through_the_loop_alone():
    """run_loop runs as `__main__`: a module that imports it raises errors its
    own copy of the driver does not catch (loop_errors.py)."""
    tree = ast.parse((TOOLS / "put_aside.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"shutil", "collections.abc", "pathlib", "close_out",
                        "loop_errors"}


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
