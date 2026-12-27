"""Tests for close_out_author — what the command refuses of an author's text, proposal, check
and commit.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_author.py` or via pytest.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import close_out_author  # noqa: E402
import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    ACTION,
    AMENDS,
    DECISION,
    DEFECT,
    FOR_PLANNED,
    IMPROVEMENT,
    WU,
    _amend,
    _amend_refused,
    _files,
    _refused,
    entry_of,
    make_slice,
    places,
    plan,
    route_of,
    run_cli,
    run_repo,
    store,
    with_flags,
)

# -- append: the refusals -------------------------------------------------------

def test_the_cli_refuses_an_authors_line_number_and_the_loops_api_does_not():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, with_flags(DEFECT, body="it breaks at controller.py:88"),
                 "--body cites a line by its number (`controller.py:88`)",
                 "spec-tree.md § Citing a line")
        _refused(slice_dir, with_flags(DEFECT, consequence="status.go:12 shows it wrong"),
                 "--consequence cites")
        _refused(slice_dir, with_flags(IMPROVEMENT, proposal="Drop helpers.py:3-9 now."),
                 "--proposal cites")
        # a command's output in a fenced block is evidence, not a citation
        code, out, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body="the gate:\n\n```\ntests/t.py:4: AssertionError\n```"))
        assert code == 0, err
        eid = out.strip()
        # a container image's tag is no line
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body="the runtime is mcr.microsoft.com/dotnet/aspnet:9.0 still"))
        assert code == 0, err
        # an amend is checked on what it changes
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--body", "now in x.py:3")
        assert code == 2 and "--body cites" in err, err
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--headline",
                               "controller: wrong")
        assert code == 0, err
        code, _, err = run_cli("amend", slice_dir, eid, "--amended-by", "me", "--note",
                               "see z.py:9", "--headline", "controller: still wrong")
        assert code == 2 and "--note cites" in err, err
        # a passage is read where it lands: evidence in the fence, a citation outside
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--replace",
                               "tests/t.py:4", "tests/t.py:7")
        assert code == 0, err
        code, _, err = run_cli("amend", slice_dir, eid, *AMENDS, "--replace",
                               "the gate:", "the gate, in y.py:8:")
        assert code == 2 and "--replace cites" in err and "t.py" not in err, err
        for argv, says in [
            (("note", slice_dir, eid, "--by", "me", "--text", "see w.py:1"), "the note cites"),
            (("note", slice_dir, eid, "--by", "me", "--left", "--text", "w.py:1"),
             "the note cites"),
            (("propose", slice_dir, eid, "--by", "me", "--text", "fix v.py:2"),
             "the proposal cites"),
        ]:
            code, _, err = run_cli(*argv)
            assert code == 2 and says in err, (argv, err)
        # nothing refused left a note: these are the two amends that were taken
        assert [n.get("history") for n in entry_of(slice_dir, eid)["notes"]] == \
            ["amend", "amend"]
        # the loops' API quotes tool output and is not checked
        close_out_edits.add_note(slice_dir, eid, "the run loop", "the gate said x.py:3")
        close_out_store.append_entry(slice_dir, "event", "the gate failed", "at y.py:9",
                                     consequence="none")


def test_the_cli_refuses_an_authors_escaped_or_cut_short_quote_and_the_loops_api_does_not():
    line = '<PackageReference Include="MQTTnet" Version="5.0.1.1416" />'
    escaped = '"' + line.replace('"', '\\"') + '"'
    cut = 'it reads "var now = DateTime.Now.ToString(" first'
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, with_flags(DEFECT, body=f"Foo.csproj holds {escaped}"),
                 "--body quotes", "with a backslash before a double quote",
                 "spec-tree.md § Citing a line")
        _refused(slice_dir, with_flags(DEFECT, consequence=cut),
                 "--consequence quotes", "ends in an opening parenthesis or quote mark")
        # the same line in a backtick span, as it stands in the file, passes
        code, out, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, body=f"Foo.csproj holds `{line}`"))
        assert code == 0, err
        eid = out.strip()
        for argv, says in [
            (("note", slice_dir, eid, "--by", "me", "--text", cut), "the note quotes"),
            (("propose", slice_dir, eid, "--by", "me", "--text", f"set {escaped}"),
             "the proposal quotes"),
        ]:
            code, _, err = run_cli(*argv)
            assert code == 2 and says in err, (argv, err)
        assert entry_of(slice_dir, eid)["notes"] == []
        # the loops' API quotes tool output and is not checked
        close_out_edits.add_note(slice_dir, eid, "the run loop", f"the build said {escaped}")
        close_out_store.append_entry(slice_dir, "event", "the gate failed", cut,
                                     consequence="none")


def test_append_takes_a_for_naming_a_planned_slice_and_routes_it_to_the_operator():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "051_planned"))
        plan(slice_dir.parent / "051_planned")
        close_out_store.init_report(slice_dir)
        code, out, err = run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "51"}))
        assert code == 0, err
        assert entry_of(slice_dir, out.strip())["labels"]["for"] == "051"
        code, out, err = run_cli("append", slice_dir, *with_flags(
            IMPROVEMENT, **{"for": "051_planned"}))
        assert code == 0, err
        assert places(slice_dir) == {"Comes to you": ["B1", "I1"]}
        assert route_of(slice_dir, "B1") == route_of(slice_dir, "I1") == FOR_PLANNED


def test_an_actions_check_is_the_vocabularys_and_one_before_the_run_needs_one():
    """AIWF-88: an action's check is a fact the tree or the pod shows — never
    a commit, which a push rebases, nor an environment, which may not be the
    one that runs the slice — and an action owed before the run states one,
    or says `manual`."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        run_repo(slice_dir)
        close_out_store.init_report(slice_dir)
        _refused(slice_dir, [*ACTION, "--check", "the job runs"],
                 "--check: `the job runs` is no check", "`slice <NNN> completed`")
        _refused(slice_dir, [*ACTION, "--check", "origin . main:x contains 45a9ab3"],
                 "45a9ab3, a commit")
        _refused(slice_dir, [*ACTION, "--check", "manual", "--check", "env A"],
                 "`manual` stands alone")
        prerun = with_flags(ACTION, headline="Before /dev:run-slice: restart the pod")
        _refused(slice_dir, prerun, "an action owed before the run needs --check")
        _refused(slice_dir, [*prerun, "--check", "restart pvginkel-pilotapp-addac6"],
                 "an environment")
        code, out, err = run_cli("append", slice_dir, *prerun,
                                 "--check", "env PILOT_TOKEN", "--check",
                                 "origin ../PilotApp main:.kubecoder/config.yaml "
                                 "contains PILOT_TOKEN")
        assert code == 0, err
        assert entry_of(slice_dir, "A1")["check"] == (
            "env PILOT_TOKEN; origin ../PilotApp main:.kubecoder/config.yaml "
            "contains PILOT_TOKEN")
        code, out, err = run_cli("append", slice_dir, *with_flags(
            prerun, headline="Before `/dev:run-slice`: approve the spend"),
            "--check", "manual")
        assert code == 0, err
        # an action after the run may go without one
        assert run_cli("append", slice_dir, *ACTION)[0] == 0
        # the loops' own path takes a pre-run action without one: the run
        # loop reads it as one a person strikes
        close_out_store.append_entry(slice_dir, "action", "Before /dev:run-slice: x", "b",
                                     consequence="c")
        assert [(a["id"], a["check"], a["struck"])
                for a in close_out_store.prerun_actions(slice_dir)] == [
            ("A1", entry_of(slice_dir, "A1")["check"], False),
            ("A2", "manual", False), ("A4", None, False)]
        close_out_edits.strike_entry(slice_dir, "A2", "approved", by="op")
        assert [a["struck"] for a in close_out_store.prerun_actions(slice_dir)] == \
            [False, True, False]
    assert close_out_store.prerun_actions(Path("/nonexistent")) == []



def test_a_check_whose_repo_is_no_directory_is_refused_when_it_is_written():
    """AIWF-324: seven reports of a run stopped on a check that could never
    hold, its sibling written without the `../`."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        app = run_repo(slice_dir).resolve()
        close_out_store.init_report(slice_dir)
        bare = [*ACTION, "--check", "env A", "--check", "file PilotApp:package.json"]
        _refused(slice_dir, bare, "Error: --check: `file PilotApp:package.json`: "
                 f"{app}/PilotApp is no directory: write a repo beside App as "
                 "`../<Repo>`, here `../PilotApp`, and App itself as `.`")
        # named together with every other refusal
        _refused(slice_dir, [*with_flags(bare, proposal=None), "--check", "the job runs"],
                 "an action needs --proposal", "is no check", "here `../PilotApp`")
        _refused(slice_dir, [*ACTION, "--check", "origin ../Gone main:x contains y"],
                 f"{app.parent}/Gone is no directory")
        assert run_cli("append", slice_dir, *ACTION, "--check",
                       "file ../PilotApp:package.json")[0] == 0                  # A1
        _amend_refused(slice_dir, "A1", ["--check", "file PilotApp:package.json"],
                       "here `../PilotApp`")
        # an amend of another field leaves the entry's own check alone
        (app.parent / "PilotApp").rmdir()
        assert _amend(slice_dir, "A1", "--due", "push")[0] == 0
        assert _amend(slice_dir, "A1", "--check", "")[0] == 0


def test_a_checks_repo_resolves_against_the_run_repo_wherever_the_author_stands():
    was = os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        beside = slice_dir.parents[2].resolve()
        try:
            # no repo names the spec repo: the checkout the author stands in
            (beside / "Lone" / "src").mkdir(parents=True)
            os.chdir(beside / "Lone" / "src")
            assert close_out_author._run_repo(slice_dir) not in (beside / "Lone", beside)
            (beside / "Lone" / ".git").write_text("gitdir: elsewhere\n")
            assert close_out_author._run_repo(slice_dir) == beside / "Lone"
            # one names it: that one, from the spec repo and from a worktree
            app = run_repo(slice_dir).resolve()
            run_repo(slice_dir, name="Other", spec_repo="../otherspecs")
            (beside / "Broken").mkdir()
            (beside / "Broken" / ".aiworkflowrc").write_text("not toml")
            for stand in (beside / "Lone", slice_dir, app):
                os.chdir(stand)
                assert close_out_author._run_repo(slice_dir) == app
            # two do: the one the author stands in, else the first
            web = run_repo(slice_dir, name="Web").resolve()
            assert close_out_author._run_repo(slice_dir) == app
            (web / ".git").mkdir()
            os.chdir(web)
            assert close_out_author._run_repo(slice_dir) == web
        finally:
            os.chdir(was)


def test_append_asks_a_proposal_of_an_action_a_decision_and_an_improvement():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for base, article in ((ACTION, "an action"), (IMPROVEMENT, "an improvement")):
            for missing in (None, " \n "):
                _refused(slice_dir, with_flags(base, proposal=missing),
                         f"Error: {article} needs --proposal: what you would do about "
                         "it and why, in a sentence or two")
        # said with the label refusals, in one error
        err = _refused(slice_dir, with_flags(IMPROVEMENT, proposal=None, felt=None),
                       "missing: --felt", "an improvement needs --proposal")
        assert err.count("Error:") == 1
        # a decision owes its options, two or more, and the one it recommends, and
        # takes no proposal
        bare = with_flags(ACTION, kind="decision", proposal=None)
        _refused(slice_dir, bare, "a decision needs its --option lines, two or more")
        _refused(slice_dir, [*bare, "--option", "Keep", "--recommend", "Keep"],
                 "a decision puts two options or more")
        _refused(slice_dir, [*bare, "--option", "Keep", "--option", "Change"],
                 "a decision needs --recommend")
        _refused(slice_dir, [*bare, "--option", "Keep", "--option", "Change",
                             "--recommend", "Drop"], "--recommend 'Drop' names no --option")
        _refused(slice_dir, [*DECISION, "--proposal", "Keep it."],
                 "a decision takes no --proposal")
        _refused(slice_dir, [*bare, "--option", "Keep", "a", "b"],
                 "--option takes a label and one line")
        # a question in an improvement's headline makes it a decision
        _refused(slice_dir, with_flags(IMPROVEMENT, headline="Drop the duplicate helper?"),
                 "a question in an improvement's headline makes it a decision")
        # the block's fields by kind
        _refused(slice_dir, [*DEFECT, "--check", "x"], "--check is an action's")
        _refused(slice_dir, [*DEFECT, "--recommend", "x"], "--recommend is a decision's")
        _refused(slice_dir, [*IMPROVEMENT, "--option", "a", "--option", "b"],
                 "--option is a decision or an action's")
        code, out, err = run_cli("append", slice_dir, *DECISION)
        assert code == 0 and out.strip() == "D1", err
        # a defect, prose, a test gap and an event owe none, and any kind takes --due
        for argv in (DEFECT, with_flags(DEFECT, kind="prose", area=None),
                     with_flags(DEFECT, kind="test-gap", due="test"),
                     with_flags(ACTION, kind="event", proposal=None, consequence="none",
                                trigger="none", impact="none", signal="none")):
            code, _, err = run_cli("append", slice_dir, *argv)
            assert code == 0, err
        # the loops' path refuses nothing about the proposal
        assert close_out_store.append_entry(slice_dir, "action", "Do X", "b",
                                            consequence="none") == "A1"
        assert entry_of(slice_dir, "A1")["proposal"] is None
        assert close_out_store.append_entry(slice_dir, "action", "Do Y", "b", consequence="none",
                                            proposal=" Do it\n now. ", due="push") == "A2"
        assert entry_of(slice_dir, "A2")["proposal"] == "Do it now."
        # ...but a field its kind does not take, it refuses too
        try:
            close_out_store.append_entry(slice_dir, "defect", "x", "b", check="y")
            raise AssertionError("a defect's check must raise")
        except ReportError as e:
            assert "--check is an action's" in str(e)


def test_a_proposal_is_one_line_of_at_most_the_bound():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        long = "Card it: " + "x" * asks_checks.PROPOSAL_MAX
        code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=long))
        assert code == 2 and "a proposal is a line of at most 300" in err, err
        assert store(slice_dir)["entries"] == []
        run_cli("append", slice_dir, *DEFECT)                                    # B1
        code, _, err = run_cli("amend", slice_dir, "B1", *AMENDS, "--proposal", long)
        assert code == 2 and "--proposal is" in err, err
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text", long)
        assert code == 2 and "the proposal is" in err, err
        assert entry_of(slice_dir, "B1")["proposal"] is None
        # a proposal over several lines is collapsed into one, then bounded
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text",
                               "Card it:\n  it needs a design.")
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["proposal"] == "Card it: it needs a design."
        # the functions the loops call are not bounded
        close_out_wrap_up.propose_entry(slice_dir, "B1", "the run loop", long)
        assert entry_of(slice_dir, "B1")["proposal"] == long


# -- strike --commit: a commit that a repository has --------------------------

def _committed(root, text):
    """A repository at `root` with one commit: its hash."""
    root.mkdir(parents=True, exist_ok=True)
    git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
    (root / "a").write_text(text)
    for args in (["init", "-q"], ["add", "a"], ["commit", "-qm", text]):
        subprocess.run([*git, *args], check=True, capture_output=True)
    return subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True,
                          text=True).stdout.strip()


def test_a_strike_on_a_commit_no_repository_has_is_refused():
    """It lifts the hold on the push, and named a commit nobody made. One of
    the slice's repositories, of one beside them or of the spec repo counts;
    and with no run on record nothing says where to look."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                       # B1
        work = Path(tmp) / "work"
        shas = [_committed(where, name) for where, name in (
            (work / "App", "the slice's"), (work / "Other", "beside it"),
            (slice_dir, "the spec repo's"))]
        strike = ("strike", slice_dir, "B1", "--reason", "fixed", "--commit")
        (slice_dir / "state.json").write_text(json.dumps(
            {"bases": {str(work / "App"): "main", str(work / "gone"): "main"}}))
        before = _files(slice_dir)
        code, out, err = run_cli(*strike, "deadbee")
        assert code == 2 and not out, out
        assert "--commit deadbee: no commit of App or of a repository beside them" in err
        assert _files(slice_dir) == before
        for commit in (*shas, shas[0][:7], f"App {shas[0]}, {shas[1][:12]}"):
            assert run_cli(*strike, commit)[0] == 0, commit
        # each hash of several is looked up, and a name that is none is no commit
        for commit, said in ((f"{shas[0]}, deadbee", "--commit deadbee: no commit of"),
                             ("App deadbee", "--commit deadbee: no commit of"),
                             ("HEAD~9", "--commit HEAD~9: no commit's hash"),
                             (shas[0][:6], "no commit's hash, of seven characters")):
            code, _, err = run_cli(*strike, commit)
            assert code == 2 and said in err, (commit, err)
        (slice_dir / "state.json").unlink()
        assert run_cli(*strike, "deadbee")[0] == 0


# -- a proposal never reaches a phase still to run ---------------------------------

RUNNING_PLAN = ("# Plan\n\n## Requirements\n\n"
                "### P2 — lift the cache ✅ DONE\n\nTarget: app\n\n"
                "### P3 — the controller\n\nTarget: app\n\n"
                "### P4 — the lift\n\nTarget: app\n\n"
                "### P5 — the docs\n\nTarget: app\n")
TO_P4 = "fix now in P4, which edits the lift anyway"


def running(slice_dir, phases=None, state=True):
    """A slice mid-run: P2 merged and stamped, P3 under review, P4 and P5
    still to come — absent from state.json unless `phases` says otherwise.
    Without `state`, the plan loop's folder: plan.md and no state.json."""
    (slice_dir / "plan.md").write_text(RUNNING_PLAN)
    if state:
        (slice_dir / "state.json").write_text(json.dumps({
            "slice": slice_dir.name,
            "phases": phases or {"2": {"status": "merged"},
                                 "3": {"status": "in_progress"}}}))
    close_out_store.init_report(slice_dir)


def unrun(what, p):
    return (f"{what} names {p}, a phase of this run that has not run yet, and a proposal "
            f"never reaches a phase: write the fix you want from {p} into {p}'s section "
            f"of plan.md, in place, where its writer reads it, and give the entry a "
            f"proposal that leaves {p} out")


def test_append_refuses_a_proposal_naming_a_phase_of_the_run_still_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        # P4 not yet in state.json: the run loop creates it when it gets there
        err = _refused(slice_dir, with_flags(DEFECT, proposal=TO_P4), unrun("--proposal", "P4"))
        assert "P5" not in err and "P3" not in err
        # one line per phase named, reported with the other refusals
        err = _refused(slice_dir, with_flags(DEFECT, proposal="fix in P5 or in P4",
                                             trigger=None),
                       "--trigger", unrun("--proposal", "P5"), unrun("--proposal", "P4"))
        assert err.count("Error:") == 1
        assert err.index("names P5") < err.index("names P4")
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir, phases={"2": {"status": "merged"}, "3": {"status": "in_progress"},
                                   "4": {"status": "pending"}})
        _refused(slice_dir, with_flags(DEFECT, proposal=TO_P4), unrun("--proposal", "P4"))


def test_a_proposal_may_name_a_phase_run_or_running_an_entry_for_another_slice_or_a_plan():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        for proposal in ("fix now in P3, the phase under review",
                         "reopen P2's lift: it is merged"):
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=proposal))
            assert code == 0, err
        # a phase stamped done is not refused whatever state.json says
        (slice_dir / "state.json").write_text(json.dumps({"phases": {}}))
        code, _, err = run_cli("append", slice_dir,
                               *with_flags(DEFECT, proposal="reopen P2's lift"))
        assert code == 0, err
        # an entry for another slice reaches that slice, not this run's P4
        code, out, err = run_cli("append", slice_dir,
                                 *with_flags(DEFECT, proposal=TO_P4, **{"for": "12"}))
        assert code == 0, err
        assert entry_of(slice_dir, out.strip())["proposal"] == TO_P4
        # the functions the loops call are not checked
        close_out_store.append_entry(slice_dir, "Bugs", "h", "b", consequence="c", proposal=TO_P4)
    for state in (False, "{not json"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            running(slice_dir, state=False)
            if state:
                (slice_dir / "state.json").write_text(state)
            # no state.json is the plan loop, before any run; an unreadable one
            # is not checked
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=TO_P4))
            assert code == 0, err


def test_only_the_proposal_names_a_phase_and_only_as_a_whole_token():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        code, _, err = run_cli("append", slice_dir, *with_flags(
            DEFECT, headline="P4 rewrites the lift", body="P4 reads it twice",
            consequence="P4 ships it wrong", proposal="Fix now: one edit."))
        assert code == 0, err
        for proposal in ("fold it into P40's rework", "P4a takes it",
                         "PilotApp reads it", "XP4 and P4_x are no phase"):
            code, _, err = run_cli("append", slice_dir, *with_flags(DEFECT, proposal=proposal))
            assert code == 0, (proposal, err)
        for proposal in ("in P4's lift", "in P4, now", "now (P4)", "in P4."):
            _refused(slice_dir, with_flags(DEFECT, proposal=proposal),
                     unrun("--proposal", "P4"))


def test_amend_and_propose_refuse_a_proposal_naming_a_phase_still_to_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        running(slice_dir)
        run_cli("append", slice_dir, *DEFECT)                                      # B1
        run_cli("append", slice_dir, *with_flags(DEFECT, **{"for": "12"}))         # B2
        _amend_refused(slice_dir, "B1", ["--proposal", TO_P4], unrun("--proposal", "P4"))
        # the entry's own for, or the one the amend gives, is in effect
        assert _amend(slice_dir, "B2", "--proposal", TO_P4)[0] == 0
        _amend_refused(slice_dir, "B2", ["--proposal", "fix in P5", "--for", "none"],
                       unrun("--proposal", "P5"))
        code, _, err = _amend(slice_dir, "B1", "--proposal", "fix in P5", "--for", "31")
        assert code == 0, err
        # an amend that gives no proposal is not checked, whatever the entry holds
        close_out_wrap_up.propose_entry(slice_dir, "B2", "the run loop", "fix in P4")
        assert _amend(slice_dir, "B2", "--for", "none")[0] == 0
        assert _amend(slice_dir, "B2", "--headline", "P4 rewrites the lift")[0] == 0
        # an entry that is not there is reported as such
        code, _, err = _amend(slice_dir, "B9", "--proposal", TO_P4)
        assert code == 2 and "no entry B9" in err and "names P4" not in err, err
        # propose: the stored entry's for is the one in effect
        before = _files(slice_dir)
        code, out, err = run_cli("propose", slice_dir, "B2", "--by", WU, "--text", "-",
                                 stdin="fix it\nin P4")
        assert code == 2 and not out and unrun("the proposal", "P4") in err, err
        assert _files(slice_dir) == before
        code, _, err = run_cli("propose", slice_dir, "B1", "--by", WU, "--text", TO_P4)
        assert code == 0, err
        assert entry_of(slice_dir, "B1")["proposal"] == TO_P4
        code, _, err = run_cli("propose", slice_dir, "B9", "--by", WU, "--text", TO_P4)
        assert code == 2 and "no entry B9" in err and "names P4" not in err, err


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
