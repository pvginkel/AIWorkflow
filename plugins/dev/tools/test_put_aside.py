"""Tests for put_aside — what the driver takes out of a repo, kept before it
resets anything, and told to the operator once. Over real git, on the scripted
loop of testkit_loop.py: no session and no suite runs. The rounds that are taken
back with somebody's work in them are played at the end, each by the real
`run()` or the fixes pass; what else each step does with it is tested with that
step.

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

import close_out_routes  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
import put_aside  # noqa: E402
from testkit_delivery import fixer  # noqa: E402
from testkit_driver import PROJECT, Bailout  # noqa: E402
from testkit_fixes_delivery import APP, SIB, enters, fixing  # noqa: E402
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import RealGitLoop, V, fixer_in  # noqa: E402
from testkit_over_a_stop import CHART, SUITE, commits_all, resumed, the_run  # noqa: E402
from testkit_slice import DOCS, load_state, tail_world  # noqa: E402

BRANCH = DOCS


@contextlib.contextmanager
def on_a_branch(*commits):
    """A repo on BRANCH, cut from main, with a commit per subject of
    `commits`: (a loop over it, the repo, their shas)."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, _, _ = tail_world(tmp)
        r = RealGitLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main"}, "history": []}
        sh(repo, "checkout", "-qb", BRANCH)
        yield r, repo, [commit_file(repo, f"{n}.md", "x\n", subject)
                        for n, subject in enumerate(commits)]


def events(loop):
    return [e for e in json.loads((loop.slice_dir / "close-out.json")
                                  .read_text())["entries"]
            if e["kind"] == "event"]


def leave(loop, repo, mine, **how):
    put_aside.leave(loop, "docs", repo, BRANCH, "main", mine, **how)
    assert sh(repo, "branch", "--show-current") == "main"
    assert not sh(repo, "branch", "--list", BRANCH)


def asides(repo):
    return sh(repo, "branch", "--list", "aside/*",
              "--format=%(refname:short)").split()


def test_a_branch_goes_with_what_the_rounds_verdict_lists():
    """What stood there as the round ended went whole, and with it a commit that
    somebody had made beside the session (L14 of the last review)."""
    with on_a_branch("docs: one", "docs: two") as (r, repo, shas):
        leave(r, repo, put_aside.own(r, repo, BRANCH, "main"), its=set(shas))
        assert not asides(repo) and "put_aside" not in r.state
        assert real_log(repo) == ["init"]
    with on_a_branch("docs: one", "by hand") as (r, repo, shas):
        leave(r, repo, put_aside.own(r, repo, BRANCH, "main"), its={shas[0]})
        [row] = r.state["put_aside"]
        assert [c["sha"] for c in row["commits"]] == shas[1:]
        assert asides(repo) == [row["branch"]]
        put_aside.report(r)
        [event] = events(r)
        assert close_out_routes.route(event)[0] == "operator:risk"


def test_what_a_round_that_was_cut_short_had_left_is_kept_and_asks_nobody():
    """It listed no commit, and is most likely the round's own: the record says
    where it is. With anything made there since, the operator is asked."""
    for since, asks in ((None, False), ("edit", True), ("commit", True)):
        with on_a_branch("docs: one") as (r, repo, shas):
            (repo / "app.py").write_text("half\n")
            mine = put_aside.own(r, repo, BRANCH, "main")
            if since == "edit":
                (repo / "new.md").write_text("by hand\n")
            elif since:
                shas.append(commit_file(repo, "new.md", "x\n", "by hand"))
            leave(r, repo, mine, cut=True)
            put_aside.report(r)
            tree, branch = r.state["put_aside"]
            assert "+half" in Path(tree["patch"]).read_text()
            assert [c["sha"] for c in branch["commits"]] == shas
            [event] = events(r)
            assert (close_out_routes.route(event)[0] == "operator:risk") is asks
            assert "`aside/074-docs`" in "\n".join(event["body"])


def test_a_branch_nothing_is_known_of_is_kept_whole():
    """The driver was killed with the session, so what it left was not read:
    none of it is taken for the run's, nor for a hand's that the base may
    take."""
    with on_a_branch("docs: one", "by hand") as (r, repo, shas):
        leave(r, repo, None)
        assert asides(repo) == ["aside/074-docs"]
        assert real_log(repo) == ["init"]
        [row] = r.state["put_aside"]
        assert [c["sha"] for c in row["commits"]] == shas


def test_a_commit_the_base_cannot_take_is_kept():
    """Made by hand on the branch, with another on the base since."""
    with on_a_branch("by hand") as (r, repo, shas):
        sh(repo, "checkout", "-q", "main")
        commit_file(repo, "base.md", "x\n", "on the base")
        leave(r, repo, {"commits": [], "tree": None})
        assert real_log(repo) == ["on the base", "init"]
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
        sh(repo, "checkout", "-qb", BRANCH)
        commit_file(repo, "again.md", "x\n", "by hand again")
        leave(r, repo, None)
        assert asides(repo) == ["aside/074-docs", "aside/074-docs-2"]


def test_nothing_uncommitted_goes_without_a_copy():
    """Not what stood there as the round ended either: somebody can have worked
    beside its session."""
    for since in ("half\n", "more\n"):
        with on_a_branch() as (r, repo, _):
            (repo / "app.py").write_text("half\n")
            (repo / "new.md").write_text("half\n")
            mine = put_aside.own(r, repo, BRANCH, "main")
            assert mine["commits"] == [] and mine["tree"]
            (repo / "new.md").write_text(since)
            leave(r, repo, mine)
            assert not sh(repo, "status", "--porcelain")
            aside = r.slice_dir / "set-aside"
            assert "+half" in (aside / "docs-repo.patch").read_text()
            assert (aside / "docs-repo-untracked" / "new.md").read_text() \
                == since
            assert (aside / ".gitignore").read_text() == "*\n"


def test_a_name_that_was_told_of_is_no_other_things():
    """The operator applied the patch and deleted both. What is put aside after
    that had their names, and read as told."""
    with on_a_branch("by hand") as (r, repo, shas):
        for n in range(2):
            (repo / "app.py").write_text(f"by hand {n}\n")
            put_aside.tree(r, "docs", repo)
            put_aside.keep(r, "docs", repo, shas, BRANCH)
            put_aside.report(r)
            assert len(events(r)) == n + 1
            for patch in (r.slice_dir / "set-aside").glob("*.patch"):
                patch.unlink()
            sh(repo, "branch", "-D", *asides(repo))
        assert [row.get("branch") or Path(row["patch"]).name
                for row in r.state["put_aside"]] == [
            "docs-repo.patch", "aside/074-docs",
            "docs-repo-2.patch", "aside/074-docs-2"]


def test_what_an_entry_or_a_stop_names_has_no_event_of_its_own():
    """`report` finds who told of it, and enters what nobody did."""
    with on_a_branch("by hand") as (r, repo, shas):
        rows = put_aside.back(r, "test-fixer", repo, sh(
            repo, "rev-parse", "main"))
        (repo / "app.py").write_text("by hand\n")
        rows += put_aside.back(r, "test-fixer", repo, "main")
        (repo / "new.md").write_text("by hand\n")
        put_aside.tree(r, "docs", repo)
        close_out_store.append_entry(
            r.slice_dir, "Bugs", "The suite is red now and then",
            put_aside.said(rows[:1]), consequence="c", provenance="read P1")
        r.state["bailouts"] = [{"ts": "today", "details":
                                put_aside.said(rows[1:])}]
        put_aside.report(r)
        [event] = events(r)
        assert [row["entry"] for row in r.state["put_aside"]] == [
            "B2", "the stop of today", event["id"]]
        assert "docs-repo-untracked" in event["body"][-1]
        assert len([line for line in event["body"]
                    if line.startswith("- ")]) == 1


def test_a_version_that_was_staged_and_then_edited_over_is_kept():
    """No file has it any more, and the patch of the tree has the later one
    alone: it was gone with the index (advisory 22 of the review of the driver's
    fixes). What was staged and stands so has no second patch."""
    staged, later = "app = 'staged'\n", "app = 'later'\n"
    for on_top, kept in ((later, [staged, later]), (staged, [staged]),
                         ("app = 1\n", [staged])):     # as HEAD has it
        with on_a_branch() as (r, repo, _):
            (repo / "app.py").write_text(staged)
            sh(repo, "add", "app.py")
            (repo / "app.py").write_text(on_top)
            leave(r, repo, None)
            put_aside.report(r)
            [event], found = events(r), []
            for patch in sorted((r.slice_dir / "set-aside").glob("*.patch")):
                holds = bool(patch.stat().st_size)
                assert (f"{patch.name}`" in event["body"][-1]) is holds
                if holds:
                    sh(repo, "apply", str(patch))
                    found.append((repo / "app.py").read_text())
                    sh(repo, "checkout", "-q", "app.py")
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
        with contextlib.suppress(Bailout):
            put_aside.leave(r, "docs", repo, BRANCH, "main", None)
            raise AssertionError("no bail")
        assert (repo / "app.py").read_text() == "by hand\n"
        assert sh(repo, "branch", "--show-current") == BRANCH


def test_one_event_tells_the_operator_of_all_a_step_put_aside():
    """What, from which repo, and where it is. An event of the driver's goes to
    the record otherwise, where nobody looks for a commit of theirs."""
    with on_a_branch(*(f"by hand {n}" for n in range(12))) as (r, repo, shas):
        (repo / "app.py").write_text("by hand\n")
        leave(r, repo, None)
        put_aside.report(r)
        put_aside.report(r)
        [event] = events(r)
        assert close_out_routes.route(event)[0] == "operator:risk"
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
        store = close_out_store.store_path(r.slice_dir)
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
    assert imported == {"contextlib", "json", "shutil", "collections.abc",
                        "pathlib", "close_out_store", "loop_errors"}


# -- each round that is taken back, with somebody at work beside it --------------

def works(root):
    """An effect: somebody edits a file of `root` while a session is at work,
    makes a new one, and commits a third."""
    def effect(*_):
        page = next(root / name for name in ("philosophy.md", CHART)
                    if (root / name).exists())
        commit_file(root, "theirs.txt", "by hand\n", "by hand")
        page.write_text(page.read_text() + "# an idea\n")
        (root / "idea.md").write_text("an idea\n")
    return effect


def lists_it(loop, verdict, root, sha):
    """The session's verdict, once it has made the commit that it lists."""
    loop._pending[1].write_text(json.dumps(
        {**verdict, "commits": [{"repo": str(root), "sha": sha}]}))


def kept(root, slice_dir):
    """All of that is somewhere: the edit and the new file in the slice's folder,
    each with its row, and the commit on a branch. The rows, and what told the
    operator of them."""
    rows = [row for row in load_state(slice_dir)["put_aside"]
            if row["repo"] == str(root)]
    [tree] = [row for row in rows if "patch" in row]
    assert "+# an idea" in Path(tree["patch"]).read_text()
    assert (Path(tree["untracked"]) / "idea.md").read_text() == "an idea\n"
    assert "by hand" in sh(root, "log", "--branches", "--format=%s")
    return rows, {row["entry"] for row in rows}


def entry(slice_dir, eid):
    return next(e for e in json.loads((slice_dir / "close-out.json").read_text(
        ))["entries"] if e["id"] == eid)


def names(text, rows):
    """Whether `text` says where each of the rows is."""
    return all(f"{Path(row['patch']).name}`" in text if "patch" in row
               else f"`{row['branch']}`" in text for row in rows)


def test_a_phase_gates_test_fixer_takes_nothing_of_somebody_elses_back():
    """Its `issues` went on to the writer's round, and neither the commit nor
    the edit was anywhere (L14 of the last review). Its own commit, which its
    verdict lists, goes as before."""
    for lists in (False, True):
        with the_run() as d:
            verdict = fixer("issues")[1]

            def session(loop, d=d, lists=lists, verdict=verdict):
                if lists:
                    sha = commit_file(d.app, "try.py", "a = 1\n", "a try")
                    lists_it(loop, verdict, d.app, sha)
                else:
                    works(d.app)()

            plan = d.slice_dir / "plan.md"
            plan.write_text(plan.read_text().rstrip()
                            + f"\n\n### P2 — More\nTarget: {PROJECT}\n\nIt.\n")
            assert d.runs([
                (*V["exec_done"], commits_all(d.app, "src/two.py")),
                ("test-fixer", verdict, session),
                (*V["exec_done"], commits_all(d.app, "src/three.py")),
                V["review_signoff"], V["doc_done"], V["test_clean"]],
                at="phases", gates=[False], base_gates=[True]) == 0
            assert not d.r.script
            if lists:
                assert not load_state(d.slice_dir).get("put_aside")
                assert not asides(d.app)
                continue
            rows, told = kept(d.app, d.slice_dir)
            assert asides(d.app) == ["aside/074-test-fixer"]
            [event] = [entry(d.slice_dir, eid) for eid in told]
            assert close_out_routes.route(event)[0] == "operator:risk"
            assert names("\n".join(event["body"]), rows)
            assert not sh(d.app, "log", "origin/main", "--format=%s",
                          "--", "theirs.txt", "idea.md")
            [prompt] = [p for role, p in d.r.prompts if role == "test-fixer"]
            assert '"commits": [{"repo": "' + str(d.app) in prompt


def test_what_reports_a_reds_round_names_what_was_put_aside_in_it():
    """The full test run's and Delivery's. The entry on a red that is noted and
    the question say where it is, and there is no event beside them; where a red
    phase follows nobody else tells of it, so there is one."""
    for at, placed in (("sweep", "unplaced"), ("sweep", "in_slice"),
                       ("delivery", "unplaced")):
        with the_run() as d:
            red = (*fixer("issues", placed), works(d.app))
            if at == "sweep":
                d.r.state["gate_sweep"] = None
                phase = [(*V["exec_done"], commits_all(d.app)),
                         V["review_signoff"]] if placed == "in_slice" else []
                assert d.runs([red, *phase, V["doc_done"], V["test_clean"]],
                              at="sweep", sweep_reds={SUITE}) == 0
            else:
                assert d.runs([V["doc_done"], red], at="delivery",
                              delivery_gates=[False]) == 4
                rows, _ = kept(d.app, d.slice_dir)
                bail = json.loads((d.slice_dir / "bailout.json").read_text())
                assert names(Path(bail["document"]).read_text(), rows)
                # which funds a phase, as nothing in the plan says otherwise
                assert resumed(d, [
                    (*V["exec_done"], commits_all(d.app)),
                    V["review_signoff"], V["doc_done"], V["test_clean"]]) == 0
            assert not d.r.script
            rows, [by] = kept(d.app, d.slice_dir)
            if at == "delivery":
                assert by.startswith("the stop of ")
                continue
            told = entry(d.slice_dir, by)
            assert names("\n".join(told["body"]), rows)
            assert told["kind"] == (
                "defect" if placed == "unplaced" else "event")


def test_what_somebody_does_beside_the_wrap_ups_session_is_in_its_event():
    """In any repo of the run's. Its being left out was told, and the edit was
    gone."""
    for name in ("app", "deploy"):
        with the_run() as d:
            d.r.state["wrap_up"] = None
            enters()(d.slice_dir)
            d.r._save_state()
            root = getattr(d, name)
            assert d.runs([V["doc_done"], V["test_clean"]], at="sweep",
                          wrap_ups=[({"outcome": "done", "summary": "x"},
                                     works(root))]) == 0
            rows, [by] = kept(root, d.slice_dir)
            event = entry(d.slice_dir, by)
            assert event["headline"].startswith(
                "The wrap-up was left out of the landing: it left uncommitted "
                f"changes in {root.name}, or somebody made them there")
            assert names("\n".join(event["body"]), rows)


def test_a_commit_that_a_session_leaves_on_a_detached_head_has_a_branch():
    """The driver checks its own branch out again, and nothing named it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, _, sib, _ = tail_world(tmp)

        def tries(_):
            sh(sib, "checkout", "-q", "--detach")
            commit_file(sib, "values.yaml", "by hand\n", "by hand")
            return []

        rec = fixer_in(sib, slice_dir, tries)
        assert rec["as"] == "issues"
        assert sh(sib, "branch", "--show-current") == "main"
        assert real_log(sib, "aside/074-test-fixer")[0] == "by hand"
        assert "`aside/074-test-fixer`" in rec["summary"]
    with the_run() as d:
        d.r.state["wrap_up"] = None
        enters()(d.slice_dir)
        d.r._save_state()

        def session(loop):
            sh(d.app, "checkout", "-q", "--detach")
            commit_file(d.app, "values.yaml", "by hand\n", "by hand")

        assert d.runs([V["doc_done"], V["test_clean"]], at="sweep", wrap_ups=[
            ({"outcome": "done", "summary": "x"}, session)]) == 0
        state = load_state(d.slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        [row] = state["put_aside"]
        assert real_log(d.app, row["branch"])[0] == "by hand"
        assert names("\n".join(entry(d.slice_dir, row["entry"])["body"]), [row])


def test_what_somebody_does_beside_the_fixes_passes_session_is_on_the_card():
    """The likeliest place, since the pass runs just after the operator has
    answered. Where no card of the driver's says so, an event does."""
    for name, own_card in ((APP, False), (SIB, False), (SIB, True)):
        with fixing(fixes=(("B1", APP),)) as p:
            root = p.repos[name]

            def asks(loop, p=p, own_card=own_card):
                if own_card:
                    close_out_wrap_up.restate_entry(p.slice_dir, "B1", "wrap-up",
                                                    "It wants a design", "More of it.")
                    close_out_wrap_up.propose_entry(p.slice_dir, "B1", "wrap-up",
                                                    "Design it.", mark="card")

            assert p.run(also=(works(root), asks)) == 0
            rows, [by] = kept(root, p.slice_dir)
            assert p.fx["entries"]["B1"]["state"] == "carded"
            said = "\n".join(p.entry("B1")["restated"]["body"])
            if own_card:
                event = entry(p.slice_dir, by)
                assert close_out_routes.route(event)[0] == "operator:risk"
                assert by in [ask["id"] for ask in p.fx["asks"]]
                said = "\n".join(event["body"])
            else:
                assert by == "B1"
            assert names(said, rows)


def test_an_edit_from_before_the_pass_is_kept_where_its_base_goes_back():
    """In a repo that the plan holds nobody minds it, and it stays there. A
    commit that somebody made on that base beside the session is put aside by a
    reset, which dropped the edit."""
    hold = f"## Push holds\n\n- `../{SIB}` — the operator rolls it by hand"
    for moves in (True, False):
        with fixing(plan=hold, fixes=(("B1", APP),)) as p:
            root = p.repos[SIB]
            page = root / ".kubecoder" / "project.yaml"
            was = page.read_text()
            page.write_text(was + "# from before\n")
            assert p.run(also=(lambda _, root=root: commit_file(
                root, "byhand.txt", "by hand\n", "by hand"),) if moves else ()) == 0
            if not moves:
                assert "# from before" in page.read_text()
                continue
            rows = load_state(p.slice_dir)["put_aside"]
            [patch] = [row["patch"] for row in rows if "patch" in row]
            assert "+# from before" in Path(patch).read_text()
            assert names("\n".join(p.entry("B1")["restated"]["body"]), rows)


def test_what_somebody_does_beside_a_doc_writer_that_asks_is_kept():
    """Its branch is cut anew once it is answered, and went with all that was
    committed on it. The pages that its verdict lists still go."""
    with the_run() as d:
        verdict = {"outcome": "question", "summary": "which?"}

        def session(loop):
            lists_it(loop, verdict, d.app, commit_file(
                d.app, "page.md", "half\n", "docs: half"))
            works(d.app)()

        assert d.runs([("doc-writer", verdict, session)], at="docs") == 4
        assert resumed(d, [V["doc_done"], V["test_clean"]]) == 0
        assert real_log(d.app, "aside/074-docs")[0] != "docs: half"
        said = sh(d.app, "log", "--format=%s", "-p", "aside/074-docs")
        assert "by hand" in said and "+# an idea" in said
        [row] = load_state(d.slice_dir)["put_aside"]
        event = entry(d.slice_dir, row["entry"])
        assert close_out_routes.route(event)[0] == "operator:risk"
        assert "`aside/074-docs`" in "\n".join(event["body"])
        assert "docs: half" not in "\n".join(event["body"])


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
