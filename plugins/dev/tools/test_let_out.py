"""Tests for let_out — what the slice's pushes took out, which the hold asks
nothing about again, over the slice at Delivery's door of testkit_delivery.py:
real git, each repo with an origin of its own, no session and no suite.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_let_out.py` or via pytest.
"""

import ast
import contextlib
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import kc_environment  # noqa: E402
import let_out  # noqa: E402
import owed  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from testkit_delivery import FOLLOW, conf, door, quiet  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import local_commit, pushed, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import append_phase  # noqa: E402


def enter(x, headline="A race", body="In `src/app.py`.", by="code-reviewer R1",
          kind="defect", area="sensitive", repo="App", **kw):
    return close_out_store.append_entry(
        x.slice_dir, kind, headline, body, consequence="two writers lose one",
        provenance="read — code-reviewer", by=by, proposal="Take the lock.",
        labels={"trigger": "rare-condition", "impact": "broken",
                "signal": "silent", "fix": "design", "area": area,
                "repo": repo}, **kw)


def changes(root, path="src/app.py", text="changed = 'by the finding'\n",
            subject=None):
    (root / path).parent.mkdir(exist_ok=True)
    (root / path).write_text(text)
    sh(root, "add", "-A")
    sh(root, "commit", "-qm", subject or f"touch {path}")


def phase_in_deploy(x, path="src/app.py", text="changed = 'by P2'\n"):
    """P2 of the slice, run and merged before its delivery: its commit in
    Deploy."""
    append_phase("2", "Deploy's part", "../Deploy")(x.r)
    x.merges("2")
    was = x.head(x.deploy)
    changes(x.deploy, path, text)
    state, now = x.r.state, x.head(x.deploy)
    state["phases"]["2"].update(target="../Deploy", landed={
        "root": str(x.deploy), "base": was, "head": now})
    state["known_phases"].append("2")
    state["gate_sweep"]["commits"][str(x.deploy)] = now
    state["review"] = {"runs": 1, "cycle": 1, "round": 0,
                       "reviewed": ["1", "2"], "fix_phases": {},
                       "unfunded": [], "question": None}
    x.r._save_state()


def cleared(x, *eids):
    """The wrap-up over and landed, with a clearing note on each entry."""
    for eid in eids:
        close_out_edits.add_note(x.slice_dir, eid, "wrap-up", "Nothing of it is new.",
                                 clears="push")
    x.r.state["wrap_up"] = {"outcome": "landed", "store": "s",
                            "entries": list(eids)}
    quiet(lambda: owed.stamp(x.r))


def to_come(x, eid):
    """Whether the hold takes the entry for one about a push still to come."""
    [entry] = [e for e in close_out_store._read_store(x.slice_dir)["entries"]
               if e["id"] == eid]
    return let_out.to_come(x.r)(entry)


def finds(*effects):
    """An acceptance round that found something: the session's step."""
    return ("test-agent", {"outcome": "findings", "summary": "one gap"},
            lambda loop: [effect(loop) for effect in effects])


def asked(x):
    """The ids the next round's hold stops on, none where it goes through."""
    try:
        assert x.deliver() is False
    except Bailout as bail:
        assert bail.reason == "owed_hold", bail.details
        return [ask["id"] for ask in bail.asks]
    return []


def test_what_a_push_took_out_is_not_asked_about_before_the_next():
    """A finding's phase changes the file it names, once the first push has it
    on origin: `Fix it first` over what had gone out (review of W3's fixes,
    blocking 6)."""
    with door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x)
        cleared(x, eid)
        assert asked(x) == [] and x.out(x.app)
        changes(x.app, text="changed = 'again'\n")
        assert asked(x) == [] and x.out(x.app)
            # an amendment makes it another fact
        close_out_edits.amend_entry(x.slice_dir, eid, amended_by="code-reviewer R2",
                                    note="another one", body="In `src/app.py`, twice.")
        assert asked(x) == [eid]


def test_a_push_lets_out_no_entry_about_a_repo_that_is_still_to_go_out():
    """App is out and its rollout failed. The finding's phase then writes the
    live password into the file of Deploy's that a cleared entry names, and it
    went out with no question (review of the driver's fixes, blocking 8)."""
    said = "`chart/values.yaml` sets the password by hand."
    with door() as x:
        phase_in_deploy(x, "chart/values.yaml", "password: placeholder\n")
        eid = enter(x, body=said, repo="Deploy")
        cleared(x, eid)
        assert x.runs(
            [finds(append_phase("3", "The password", "../Deploy")),
             (*V["exec_done"], lambda loop: changes(
                 x.deploy, "chart/values.yaml", "password: the-live-one\n")),
             V["review_signoff"]], commands={FOLLOW: [2]}) == 4
        assert x.out(x.app) and not x.out(x.deploy)
        [stop] = x.r.state["bailouts"]
        assert stop["reason"] == "owed_hold" and eid in stop["details"]
        assert "let_out" not in x.r.state


def test_what_an_entry_can_be_about_is_what_its_label_and_its_files_say():
    """All that was to go out, where they say nothing. App is pushed over a
    stop, and Deploy is not."""
    for repo, body, waits in (
            ("App", "The token is printed.", False),
            ("App", "In `only/there.py`.", True),
            ("App", "In `Deploy/src/slice.py`.", True),
            ("Deploy", "In `src/app.py`.", True),
            ("Elsewhere", "In `src/app.py`.", False),
            ("Elsewhere", "The token is printed.", True),
            ("none", "In `src/app.py`.", False),
            ("none", "The token is printed.", True)):
        with door() as x:
            changes(x.app)
            phase_in_deploy(x, "only/there.py")
            eid = enter(x, body=body, repo=repo, due="push")
            cleared(x, eid)
            quiet(x.r._owed_hold)
            sh(x.app, "push", "-q", "origin", "main")
            quiet(x.r._owed_hold)
            assert to_come(x, eid) is waits, (repo, body)
            sh(x.deploy, "push", "-q", "origin", "main")
            quiet(x.r._owed_hold)
            # one about a repo with nothing to go out stays what it was
            assert to_come(x, eid) is (repo == "Elsewhere" and waits), (
                repo, body)


def test_a_sensitive_entry_holds_a_repo_however_the_run_came_to_it():
    """It has a base branch of every repo it pushes. One a phase committed in
    beside its Target has no landed range of its own, and nor has the primary
    repo where every phase has another Target."""
    for landed, repo, holds in (("app", "Deploy", True), ("app", "../Deploy", True),
                                ("app", "deploy", True), ("deploy", "App", True),
                                ("app", "Elsewhere", False)):
        with door() as x:
            root = getattr(x, landed)
            x.r.state["phases"]["1"]["landed"].update(
                root=str(root), base=x.start[root], head=x.head(root))
            x.r._save_state()
            eid = enter(x, repo=repo)
            assert asked(x) == ([eid] if holds else []), (landed, repo)
            assert (x.out(x.app) or x.out(x.deploy)) is not holds


HOLD = "## Push holds\n\n- ../Deploy — once the stage is up"
KEYS = "chart/keys.yaml"


def lifts(x):
    """The operator takes the hold out of the plan."""
    plan = x.slice_dir / "plan.md"
    plan.write_text(plan.read_text().replace(HOLD, ""))


def keys_in_deploy(x, *texts):
    """A finding's phase: a commit of Deploy's file per text, None to take the
    file away."""
    was = x.head(x.deploy)
    for text in texts:
        if text is None:
            sh(x.deploy, "rm", "-q", KEYS)
            sh(x.deploy, "commit", "-qm", "take it away")
        else:
            changes(x.deploy, KEYS, text)
    x.r.state["phases"]["3"] = {
        "status": "merged", "target": "../Deploy",
        "landed": {"root": str(x.deploy), "base": was,
                   "head": x.head(x.deploy)}}
    x.r._save_state()


def test_one_repos_push_lets_out_nothing_of_a_repo_that_did_not_go_out():
    """App goes out while Deploy, whose file the cleared entry names with no
    `repo` on its label, is held by the plan or has nothing yet. A later phase
    writes the key into that file, for good or in a commit under one that takes
    it away, and it went out with no question."""
    for held in (True, False):
        for texts in (("key: it does now\n",), ("key: it did\n", None)):
            with door(plan=HOLD if held else "", ahead=("App",)) as x:
                if held:
                    phase_in_deploy(x, KEYS, "key: none\n")
                else:       # it stands on origin since long
                    changes(x.deploy, KEYS, "key: none\n")
                    sh(x.deploy, "push", "-q", "origin", "main")
                eid = enter(x, body=f"`Deploy/{KEYS}` is where it would stand.",
                            repo="unknown")
                cleared(x, eid)
                assert asked(x) == [] and x.out(x.app), (held, texts)
                lifts(x)
                keys_in_deploy(x, *texts)
                x.again()
                assert asked(x) == [eid], (held, texts)
                assert not x.out(x.deploy)


def test_an_entry_on_two_repos_goes_out_with_each_by_itself():
    """What App's push took out is not asked about again for as long as Deploy
    has nothing to go out, or nobody may push it. Deploy's own push is asked
    about, and once that is out too nothing is."""
    for held in (True, False):
        with door(plan=HOLD if held else "", ahead=("App",)) as x:
            changes(x.app)
            if held:
                phase_in_deploy(x, KEYS, "key: none\n")
            else:
                changes(x.deploy, KEYS, "key: none\n")
                sh(x.deploy, "push", "-q", "origin", "main")
            eid = enter(x, body=f"In `src/app.py`, and in `Deploy/{KEYS}`.")
            cleared(x, eid)
            assert asked(x) == [] and x.out(x.app), held
            changes(x.app, text="changed = 'again'\n")
            assert asked(x) == [] and x.out(x.app), held
            lifts(x)
            keys_in_deploy(x, "key: it does now\n")
            x.again()
            assert asked(x) == [eid] and not x.out(x.deploy), held
            cleared(x, eid)
            assert asked(x) == [] and x.out(x.deploy), held
            keys_in_deploy(x, "key: another\n")
            assert asked(x) == [] and x.out(x.deploy), held


def test_what_a_hand_pushed_of_a_held_repo_went_out_with_its_entries():
    with door(plan=HOLD, ahead=("App",)) as x:
        phase_in_deploy(x, KEYS, "key: none\n")
        eid = enter(x, body=f"In `Deploy/{KEYS}`.", repo="Deploy")
        cleared(x, eid)
        assert asked(x) == [] and x.out(x.app)
        sh(x.deploy, "push", "-q", "origin", "main")
        lifts(x)
        keys_in_deploy(x, "key: another\n")
        x.again()
        assert asked(x) == [] and x.out(x.deploy)


def test_an_amendment_that_went_out_with_one_repo_is_news_for_the_other():
    with door(ahead=("App",)) as x:
        phase_in_deploy(x, KEYS, "key: none\n")
        eid = enter(x, body=f"In `src/slice.py`, and in `Deploy/{KEYS}`.")
        cleared(x, eid)
        assert asked(x) == [] and x.out(x.app) and x.out(x.deploy)
        close_out_edits.amend_entry(x.slice_dir, eid, amended_by="code-reviewer R2",
                                    note="the live key", body="The live key, in "
                                    f"`src/slice.py` and in `Deploy/{KEYS}`.")
        cleared(x, eid)
        local_commit(x.app, "src/other.py")
        assert asked(x) == [] and x.out(x.app)
        changes(x.app, "src/slice.py", "again = 1\n")
        assert asked(x) == [] and x.out(x.app)
        keys_in_deploy(x, "key: it does now\n")
        assert asked(x) == [eid] and not x.out(x.deploy)


def test_an_acceptance_entry_on_a_repo_the_plan_held_waits_for_its_push():
    """The stage had none of that repo's commits when the session wrote it."""
    with door(plan=HOLD, ahead=("App",)) as x:
        phase_in_deploy(x, KEYS, "key: the live one\n")
        assert asked(x) == [] and x.out(x.app)
        eid = enter(x, by="test-agent test r1", repo="Deploy", due="push",
                    body="The live key.")
        local_commit(x.app, "src/other.py")
        assert asked(x) == [] and x.out(x.app)
        lifts(x)
        x.again()
        assert asked(x) == [eid] and not x.out(x.deploy)


def test_a_repo_whose_push_the_plan_holds_keeps_no_entry_from_going_out():
    """Nothing of it goes out in this run, whatever is committed there."""
    with door(plan="## Push holds\n\n- ../Deploy — once the stage is up"
              ) as x:
        phase_in_deploy(x)
        eid = enter(x, body="The token is printed.", repo="none")
        cleared(x, eid)
        assert asked(x) == [] and x.out(x.app) and not x.out(x.deploy)
        quiet(x.r._owed_hold)
        assert not to_come(x, eid)


def test_a_repo_behind_its_origin_is_no_push_of_the_slices():
    """Every commit of it is in Deploy, and another slice moved App's origin:
    every entry was let out, with nothing pushed (blocking 9)."""
    for moved in (True, False):
        with door(ahead=("Deploy",)) as x:
            phase_in_deploy(x)
            eid = enter(x, repo="Deploy")
            cleared(x, eid)
            if moved:
                pushed(x.app_far, "theirs.py", "x = 1\n")
                sh(x.app, "fetch", "-q")
            quiet(x.r._owed_hold)
            changes(x.deploy, text="changed = 'by a red phase'\n")
            assert asked(x) == [eid], moved
            assert not x.out(x.deploy)
            assert list(x.r.state["owed_passed"]["repos"]) == [str(x.deploy)]


def test_a_push_that_did_not_go_out_lets_nothing_out():
    """Refused three times, and the file changed over that stop."""
    with door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x)
        cleared(x, eid)
        hook = Path(sh(x.app, "remote", "get-url", "origin")
                    ) / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        x.stops("blocked", question=False)
        assert x.rows and not any(row["pushed"] for row in x.rows)
        hook.unlink()
        changes(x.app, text="changed = 'over the stop'\n")
        x.again()
        assert asked(x) == [eid] and not x.out(x.app)


def test_a_file_that_origin_brought_a_change_to_asks_nothing_once_it_is_out():
    """Taken in behind the hold of the first round, by the round's own step."""
    with door(ahead=("App",)) as x:
        pushed(x.app_far, "src/app.py", "app = 'another slice'\n")
        cleared(x, enter(x))
        assert asked(x) == [] and x.out(x.app)
        local_commit(x.app, "src/other.py")
        assert asked(x) == [] and x.out(x.app)


def test_while_no_push_is_out_a_changed_file_asks_as_ever():
    """A stop between the hold and the push, over which the file changed."""
    with door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x)
        cleared(x, eid)
        quiet(x.r._owed_hold)
        assert x.r.state["owed_passed"]["notes"] == {eid: 1}
        changes(x.app, text="changed = 'over the stop'\n")
        assert asked(x) == [eid]
        assert "let_out" not in x.r.state


def test_an_entry_of_the_test_phases_holds_no_push():
    """It is written on what is deployed, and reaches the operator as written.
    One of its preconditions is asked about all the same."""
    for by in ("test-agent test r1", "test-agent, test r1", "the test agent"):
        with door(ahead=("App",)) as x:
            assert asked(x) == []
            enter(x, by=by)
            local_commit(x.app, "src/other.py")
            assert asked(x) == [], by
            due = enter(x, by=by, kind="action", area="plain", due="test")
            assert asked(x) == [due], by


def test_what_another_role_says_on_an_acceptance_entry_holds_the_next_push():
    """The writer of a finding's phase left the live token in a commit, and
    marked the entry that funded it, as its definition says. The token went out
    with no question, where the same mark on a reviewer's entry stops the run
    (blocking 10). What the session itself wrote on it holds nothing."""
    held = {}

    def enters(loop):
        held["id"] = enter(x, by="test-agent test r1", area="plain")
        close_out_edits.relabel_entry(x.slice_dir, held["id"], "test-agent test r1",
                                      "It is the token.", labels={"area": "sensitive"})

    def marks(loop):
        changes(x.app, text="token = 'live'\n")
        close_out_edits.add_note(x.slice_dir, held["id"], "code-writer P2 r1",
                                 "P2's first commit holds it.", unsettled="push")

    for says in (marks, lambda loop: changes(x.app)):
        with door(ahead=("App",)) as x:
            code = x.runs([
                finds(enters, append_phase("2", "The token")),
                (*V["exec_done"], says), V["review_signoff"],
                V["test_clean"]])
            assert code == (4 if says is marks else 0)
            assert x.out(x.app) is (says is not marks)


def test_an_acceptance_entry_on_a_repo_that_is_not_out_holds_its_push():
    """App's rollout failed, so the session read a stage with none of Deploy's
    commits on it, and found in them what must not go out (advisory 12). One on
    what is out is no question, whatever else is still to go."""
    for repo, waits in (("Deploy", True), ("App", False)):
        with door() as x:
            code = x.runs([
                (*V["test_clean"], lambda loop, repo=repo: enter(
                    x, by="test-agent test r1", repo=repo, due="push",
                    body="The live password.")),
                V["test_clean"]], commands={FOLLOW: [2]})
            assert code == (4 if waits else 0), repo
            assert x.out(x.app) and x.out(x.deploy) is not waits


def test_a_label_that_has_an_entry_owed_since_the_push_holds_the_next():
    """It was plain when it went out, and a later phase made it what its
    reviewer calls it (blocking 10). Another label says nothing of that."""
    for labels, owes in (({"area": "sensitive"}, True),
                         ({"impact": "severe"}, False)):
        with door(ahead=("App",)) as x:
            changes(x.app)
            eid = enter(x, area="plain")
            assert asked(x) == [] and x.out(x.app)
            changes(x.app, text="print(token)\n")
            close_out_edits.relabel_entry(x.slice_dir, eid, "code-reviewer R2",
                                          "P2 has it print the token.", labels=labels)
            assert asked(x) == ([eid] if owes else [])
            if owes:        # and the operator reads why
                stop = x.stops("owed_hold")
                assert ("The last note on it, by code-reviewer R2, said:\n\n> "
                        "relabelled (area: plain → sensitive): P2 has it print "
                        "the token.") in stop.asks[0]["body"]


def test_what_a_phases_role_enters_after_a_push_holds_the_next():
    """It is about commits still to go out. So is a mark that one of them
    holds what an entry already out describes."""
    for by in ("code-writer P2 r1", "code-reviewer R2", "test-fixer r1"):
        with door(ahead=("App",)) as x:
            old = enter(x)
            cleared(x, old)
            assert asked(x) == []
            late = enter(x, by=by, headline="A token in the finding's phase")
            local_commit(x.app, "src/other.py")
            assert asked(x) == [late], by
            close_out_edits.strike_entry(x.slice_dir, late, "fixed", by=by)
            close_out_edits.add_note(x.slice_dir, old, by, "P2's commit holds one.",
                                     unsettled="push")
            assert asked(x) == [old], by


def test_an_entry_put_back_since_the_push_was_never_let_out():
    """It stood struck when the push went out, so the hold let nothing through."""
    with door(ahead=("App",)) as x:
        eid = enter(x)
        close_out_edits.strike_entry(x.slice_dir, eid, "fixed", by="code-writer P1")
        assert asked(x) == []
        close_out_edits.unstrike_entry(x.slice_dir, eid, "code-reviewer R2",
                                       "the commit is another's")
        local_commit(x.app, "src/other.py")
        assert asked(x) == [eid]


def test_a_strike_that_a_later_phase_made_and_its_reviewer_took_off_asks():
    """The entry was live when it went out. Its strike was about a commit that
    is still to go, and so is what its reviewer says of it (advisory 9)."""
    with door(ahead=("App",)) as x:
        eid = enter(x)
        cleared(x, eid)
        assert asked(x) == []
        changes(x.app)
        close_out_edits.strike_entry(x.slice_dir, eid, "it no longer prints it",
                                     by="code-writer P2 r1")
        close_out_edits.unstrike_entry(x.slice_dir, eid, "code-reviewer R2",
                                       "it prints it twice now")
        assert asked(x) == [eid]


def test_what_is_owed_before_the_test_phase_is_asked_after_a_push_as_before():
    with door(ahead=("App",)) as x:
        changes(x.app)
        eid = enter(x, area="plain", due="test")
        close_out_edits.add_note(x.slice_dir, eid, "wrap-up", "Worded right.",
                                 clears="test")
        quiet(lambda: owed.stamp(x.r))
        assert asked(x) == [] and x.out(x.app)
        changes(x.app, text="changed = 'again'\n")
        assert asked(x) == [eid]


def test_a_push_of_the_sessions_counts_by_what_origin_holds():
    """Where the acceptance session delivers, no row of the driver's says
    that its push went out. It may have rebased the commits first, and what
    it has not pushed is not out."""
    for how in ("as they stood", "rebased", "not at all"):
        with door(conf(app=(), deploy=(), lease=False, table=False),
                  ahead=("App",)) as x:
            changes(x.app)
            eid = enter(x)
            cleared(x, eid)
            assert asked(x) == []
            assert x.rounds[-1]["outcome"] == "agent" and not x.rows
            if how != "not at all":
                if how == "rebased":
                    pushed(x.app_far, "theirs.py", "x = 1\n")
                    sh(x.app, "pull", "-q", "--rebase", "origin", "main")
                sh(x.app, "push", "-q", "origin", "main")
            changes(x.app, text="changed = 'again'\n")
            assert asked(x) == ([eid] if how == "not at all" else []), how


def test_a_push_counts_whatever_became_of_the_commits_on_the_way():
    """In a repo that other sessions commit to as well, by the slice's own
    commits; where the session's rebase had a conflict to resolve; and where it
    made one commit of two (advisory 13). A commit that somebody picked onto
    origin takes no other with it."""
    def as_it_stands(x):
        sh(x.app, "push", "-q", "origin", "main")

    def resolved(x):
        pushed(x.app_far, "src/app.py", "app = 'theirs'\n")
        sh(x.app, "fetch", "-q")
        with contextlib.suppress(subprocess.CalledProcessError):
            sh(x.app, "rebase", "origin/main")
        (x.app / "src/app.py").write_text("app = 'both'\n")
        sh(x.app, "add", "-A")
        sh(x.app, "-c", "core.editor=true", "rebase", "--continue")
        as_it_stands(x)

    def squashed(x):
        sh(x.app, "reset", "-q", "--soft", "origin/main")
        sh(x.app, "commit", "-qm", "all of it")
        as_it_stands(x)

    def picked(x):
        sh(x.app, "push", "-q", "origin", "main~1:refs/heads/side")
        for args in (("fetch", "-q"), ("checkout", "-q", "main"),
                     ("cherry-pick", "origin/side"), ("push", "-q")):
            sh(x.app_far, *args)
        sh(x.app, "fetch", "-q")

    def by_anothers_clone(x):
        sh(x.app, "push", "-q", "origin", "main:refs/heads/side")
        sh(x.app_far, "fetch", "-q")
        sh(x.app_far, "push", "-q", "origin", "origin/side:main")
        sh(x.app, "fetch", "-q")

    for goes, shared, out in (
            (as_it_stands, False, True), (as_it_stands, True, True),
            (resolved, False, True), (squashed, False, True),
            (by_anothers_clone, False, True), (picked, False, False)):
        with door(conf(app=(), deploy=(), lease=False, table=False),
                  ahead=()) as x, patched(
                        kc_environment, shared_repo_dirs=lambda x=x, shared=shared:
                        {x.app} if shared else set()):
            changes(x.app, "src/other.py")
            changes(x.app)
            x.r.state["phases"]["1"]["landed"]["head"] = x.head(x.app)
            eid = enter(x)
            cleared(x, eid)
            assert asked(x) == []
            goes(x)
            changes(x.app, text="changed = 'by P2'\n", subject="P2: it")
            assert asked(x) == ([] if out else [eid]), (goes.__name__, shared)


def test_in_a_shared_repo_the_slices_own_commits_alone_count():
    """Another session's push of what stood under them lets nothing out, and
    another session's commit on top of them, still to go, holds nothing
    back."""
    for theirs_first in (True, False):
        with door(conf(app=(), deploy=(), lease=False, table=False),
                  ahead=()) as x, patched(
                        kc_environment, shared_repo_dirs=lambda x=x: {x.app}):
            made = {}
            for whose in ("theirs", "ours") if theirs_first else (
                    "ours", "theirs"):
                was = x.head(x.app)
                if whose == "ours":
                    changes(x.app)
                else:
                    local_commit(x.app, "src/theirs.py")
                made[whose] = {"root": str(x.app), "base": was,
                               "head": x.head(x.app)}
            x.r.state["phases"]["1"]["landed"] = made["ours"]
            eid = enter(x)
            cleared(x, eid)
            assert asked(x) == []
            first = made["theirs" if theirs_first else "ours"]["head"]
            sh(x.app, "push", "-q", "origin", f"{first}:main")
            changes(x.app, text="changed = 'again'\n")
            assert asked(x) == ([eid] if theirs_first else [])


def test_the_module_reaches_the_driver_through_the_loop_alone():
    """run_loop runs as `__main__` (loop_errors.py says why)."""
    tree = ast.parse((TOOLS / "let_out.py").read_text())
    imported = {name for n in ast.walk(tree)
                for name in ([a.name for a in n.names]
                             if isinstance(n, ast.Import) else
                             [n.module] if isinstance(n, ast.ImportFrom)
                             else [])}
    assert imported == {"close_out_entry", "close_out_labels", "close_out_worklist",
                        "collections.abc", "pathlib", "re", "slice_commits"}


def test_commits_written_anew_with_nothing_pushed_let_nothing_out():
    """Somebody made one commit of the slice's two over a stop. Origin has
    neither, and the entry that a change since is about is still asked about."""
    with door(ahead=()) as x:
        changes(x.app, "src/other.py")
        changes(x.app)
        x.r.state["phases"]["1"]["landed"]["head"] = x.head(x.app)
        eid = enter(x)
        cleared(x, eid)
        quiet(x.r._owed_hold)
        sh(x.app, "reset", "-q", "--soft", "origin/main")
        changes(x.app, text="changed = 'again'\n", subject="all of it")
        assert asked(x) == [eid] and not x.out(x.app)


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
