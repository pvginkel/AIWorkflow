#!/usr/bin/env python3
"""Tests for check_table — which of the project's checks run before a push of the
slice's and of its fixes', what an answer retires, and what the operator is told
of a table that changed. Over Delivery's own world (test_delivery.py) and the
fixes pass's (test_fixes_delivery.py), in real git, each repo with a bare
origin; no session and none of a project's commands runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_check_table.py` or via pytest.
"""

import copy
import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import check_table  # noqa: E402
import close_out  # noqa: E402
import delivery  # noqa: E402
import test_fixes_delivery as f  # noqa: E402
import test_run_loop as t  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from test_delivery import (  # noqa: E402
    FOLLOW,
    SCAN,
    SCANNED,
    conf,
    door,
    entries,
    quiet,
    rewrites_the_table,
)
from test_fixes_delivery import APP, LEAVE, SIB, Killed, fix, fixing, labels  # noqa: E402
from test_run_loop import V, sh  # noqa: E402

LICENCES = "licences"
TWO = SCANNED.replace(f'["{SCAN}"]', f'["{SCAN}", "{LICENCES}"]')
BARE = conf()
GONE = "This check is no longer in `.aiworkflowrc`"
BROKEN = SCANNED + "\n[delivery\n"
HOLD = "## Push holds\n\n- app — waits for a word"
WAITING = ".git/aiworkflow-checks.json"


def checks(loop):
    """The project's checks the loop ran, in order."""
    return [step for step in loop.did
            if step.split()[0] in (SCAN, LICENCES)]


def log(slice_dir, words=""):
    return [line for line in (slice_dir / "log.txt").read_text().splitlines()
            if words in line]


def edits(root, config, subject="the table, edited"):
    """The project's file as `config`, committed on the base of `root`."""
    (root / ".aiworkflowrc").write_text(config)
    sh(root, "commit", "-qam", subject)
    return sh(root, "rev-parse", "HEAD")


def lands(d, pid, root, base):
    """What `root` has since `base` is phase `pid`'s."""
    d.r.state["phases"][pid] = {
        "status": "merged", "target": t.PROJECT,
        "landed": {"root": str(root), "base": base, "head": d.head(root)}}
    d.r._save_state()


def beside(d):
    """Another slice in the clones of `d`, with a record of its own and nothing
    made yet."""
    two = copy.copy(d)
    two.slice_dir = d.slice_dir.with_name("075_another_slice")
    two.slice_dir.mkdir()
    for name in ("plan.md", "verification.json"):
        (two.slice_dir / name).write_text((d.slice_dir / name).read_text())
    two.r = two.loop()
    two.r.state = {**copy.deepcopy(d.r.state), "slice": two.slice_dir.name,
                   "phases": {}}
    two.r._owned = two.r._owns_state = True
    two.r._ensure_report()
    return two


def makes(d, pid, root, path="src/another.py"):
    """Phase `pid`'s one commit in `root`, landed there."""
    was = d.head(root)
    t.local_commit(root, path)
    lands(d, pid, root, was)


def delivers(d):
    """Delivery to its end, and the slice over: the checks it ran."""
    assert d.deliver() is False
    delivery.tested(d.r)
    d.r.devlock.release(lambda *_: None)
    return checks(d.r)


def document(d):
    return Path(json.loads((d.slice_dir / "bailout.json").read_text())
                ["document"])


def answers(path, label, by="ada", at="2026-12-24T09:00:00Z"):
    """The one ask of the document at `path` answered, as Pilot writes it."""
    text = path.read_text()
    [block] = re.findall(r"^```decision id=\S+\n.*?^```$", text, re.M | re.S)
    lines = [f"answer: {label}", *([f"by: {by}"] if by else []), f"at: {at}"]
    path.write_text(text.replace(block, "\n".join(
        [block.removesuffix("```").rstrip("\n"), *lines, "```"])))


def stopped(d, label=None, by="ada", **kw):
    """Delivery stops on a check and its document is answered `label`: the
    ask."""
    [ask] = d.stops("delivery_hold").asks
    if label:
        answers(document(d), label, by)
    d.again(**kw)
    return ask


def lets_out(d):
    """What another run left there goes along, on a person's word."""
    stop = d.stops("another_run")
    answers(document(d), "Let them out")
    d.again(commands=d.r.commands)
    return stop


def holds(d):
    """That the check the slice took off holds its next push of App, which has
    a commit it finds something in."""
    d.again(commands={SCAN: [1]})
    d.stops("delivery_hold")
    assert checks(d.r) == [f"{SCAN} App"] and not d.out(d.app)
    return True


# -- the commit whose table is held against ------------------------------------

def test_what_an_earlier_slice_left_unpushed_is_no_table_of_before():
    """Its edit is on the base this slice's first phase is cut from. The scan
    held its push, or the plan did, and this slice pushes both."""
    for plan, scanned in (("", [1]), (HOLD, [0])):
        with door(SCANNED, plan=plan, commands={SCAN: scanned}) as d:
            edits(d.app, BARE, "the slice before: the table")
            if plan:
                assert d.deliver() is False and not d.out(d.app)
            else:
                d.stops("delivery_hold")
            # the next slice, in the same clones
            path = d.slice_dir / "plan.md"
            path.write_text(path.read_text().replace(HOLD, ""))
            was = d.head(d.app)
            t.local_commit(d.app, "src/another.py")
            del d.r.state["delivery"]
            lands(d, "1", d.app, was)
            assert holds(d)


def test_an_edit_made_ahead_of_the_first_phase_there_is_the_slices_own():
    """Another repo's phase committed it on the primary's base, and the landing
    that follows starts from it."""
    with door(SCANNED, ahead=("Deploy",)) as d:
        lands(d, "1", d.deploy, d.start[d.deploy])
        was = edits(d.app, BARE)
        t.local_commit(d.app, "src/key.py")
        lands(d, "2", d.app, was)
        assert holds(d)
        assert d.r.state["delivery"]["table_at"] == d.start[d.app]


def test_a_phase_that_lands_behind_a_delivery_moves_no_table_of_before():
    """The docs took the check off, their push was read, and a finding's phase
    is the first to land in the primary repo."""
    with door(SCANNED, ahead=("Deploy",)) as d:
        lands(d, "1", d.deploy, d.start[d.deploy])
        rewrites_the_table(d, BARE)
        assert d.deliver() is False and d.out(d.app)
        delivery.tested(d.r)
        d.merges("2", d.app)
        assert holds(d)


def test_a_check_that_origin_retired_is_retired_here_too():
    """Another slice's, before this one has anything on origin there. The
    driver takes it in between two looks at the checks, so that its own reading
    of the file, made as it started, is behind by then."""
    with door(SCANNED, commands={SCAN: [0, 0, 1, 1, 1]}) as d:
        tip = t.pushed(d.app_far, ".aiworkflowrc", BARE)
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
        assert checks(d.r) == [f"{SCAN} App", f"{SCAN} Deploy"], (
            "over what stood there before origin was taken in")
        assert d.r.state["delivery"]["table_at"] == tip
        assert not entries(d, "From the next slice on"), "it is not this one's"


def test_a_check_that_origin_retired_behind_the_slices_push_still_runs():
    """What the slice has out may be the very edit, so the table stays."""
    with door(SCANNED, ahead=("App",)) as d:
        assert d.deliver() is False and d.out(d.app)
        delivery.tested(d.r)
        sh(d.app_far, "pull", "-q")
        t.pushed(d.app_far, ".aiworkflowrc", BARE)
        d.merges("2", d.app)
        d.again(commands={SCAN: [0, 1]})
        [ask] = d.stops("delivery_hold").asks
        assert "Retire it" in labels(ask) and not d.out(d.app)
        assert d.r.state["delivery"]["table_at"] == d.start[d.app]


def test_a_phases_start_that_brings_the_base_up_to_origin_moves_it_too():
    """With no commit of its own a base is fast-forwarded there."""
    for ahead, moves in ((("Deploy",), True), (("App", "Deploy"), False)):
        with door(SCANNED, ahead=ahead) as d:
            assert d.deliver() is False
            sh(d.app_far, "pull", "-q")
            tip = t.pushed(d.app_far, ".aiworkflowrc", BARE)
            sh(d.app, "fetch", "-q")
            quiet(lambda d=d: d.r._sync_base("2", d.app, "main"))
            assert d.head(d.app) == tip
            check_table.before(d.r, d.app)
            assert (d.r.state["delivery"]["table_at"] == tip) is moves, ahead


def test_another_slices_push_takes_no_check_off_the_one_that_goes_on():
    """It stood at a question, the table edited in its first phase, and the push
    of another slice took that edit to origin before it ever delivered. What it
    committed then went out unread, in either repo (blocking 9 of the review of
    W6's fixes)."""
    for target, name in ((t.PROJECT, "App"), ("../Deploy", "Deploy")):
        with door(SCANNED, ahead=()) as d:
            two, root = beside(d), d.app.with_name(name)
            t.append_phase("2", "The table")(d.r)
            t.append_phase("3", "The key", target)(d.r)
            assert d.runs([
                (*V["exec_done"], lambda loop, d=d: edits(d.app, BARE)),
                ("code-writer", {"outcome": "question", "summary": "Which?"})],
                at="phases") == 4
            makes(two, "1", d.app)
            lets_out(two)
            assert delivers(two) == [f"{SCAN} App"] and d.out(d.app)
            assert SCAN not in sh(d.app, "show", "origin/main:.aiworkflowrc")
            assert d.runs([
                (*V["exec_done"], lambda loop, root=root: t.local_commit(
                    root, "src/key.py")), V["review_signoff"],
                V["test_clean"]], at="phases", commands={SCAN: [1]}) == 4
            assert checks(d.r) == [f"{SCAN} {name}"] and not d.out(root)


def test_a_held_commit_made_anew_and_pushed_by_hand_moves_no_table_of_before():
    """The operator cleared App's hold by a commit of their own words and date
    and pushed that, and the table of before took it for origin's: Deploy's scan
    was gone with it, and its commit went out unread (L8 of the last review)."""
    for by in ("hand", "the next slice"):
        with door(SCANNED) as d:
            rewrites_the_table(d, conf(app=("before", "follow")))
            d.again(commands={SCAN: [1]})
            d.stops("delivery_hold")
            sh(d.app, "reset", "-q", "--soft", "origin/main")
            sh(d.app, "commit", "-qm", "all of it, without the key", "--date",
               "2026-12-24T10:00:00Z")
            if by == "hand":
                sh(d.app, "push", "-q", "origin", "main")
            else:
                two = beside(d)
                del two.r.state["bases"][str(d.deploy)]
                makes(two, "1", d.app)
                assert delivers(two) == [f"{SCAN} App"] and two.out(d.app)
            d.again(commands={SCAN: [1]})
            d.stops("delivery_hold")
            assert checks(d.r) == [f"{SCAN} Deploy"] and not d.out(d.deploy), by
            assert d.r.state["delivery"]["table_at"] == d.start[d.app]


def test_the_table_of_before_is_origins_up_to_the_first_of_the_slices_own():
    """What another slice put there under it counts, and what came in behind
    it does not: by then it can be the slice's own table that they went by."""
    with door(SCANNED, ahead=("App",), commands={SCAN: [1]}) as d:
        d.stops("delivery_hold")
        sh(d.app, "reset", "-q", "--hard", "origin/main")
        was = d.head(d.app)
        edits(d.app, SCANNED + "# the slice's\n")
        lands(d, "1", d.app, was)
        under = t.pushed(d.app_far, ".aiworkflowrc", "# theirs\n" + TWO)
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")
        edits(d.app, BARE, "the slice's, by hand")
        sh(d.app, "push", "-q", "origin", "main")
        sh(d.app_far, "pull", "-q")
        t.pushed(d.app_far, "src/behind.py", "x = 1\n")
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")
        makes(d, "2", d.app)
        d.again(commands={LICENCES: [1]})
        d.stops("delivery_hold")
        assert checks(d.r) == [f"{SCAN} App", f"{LICENCES} App"]
        assert d.r.state["delivery"]["table_at"] == under


def test_what_somebody_brought_in_of_origins_table_by_hand_holds():
    """The table of before stood where the driver had first asked, but for what
    it took in itself. A check that another slice had added was gone, once the
    conflict in the file was settled with this one's text, and one that another
    slice had retired ran on (advisory 19 of the review of W6's fixes)."""
    one = TWO.replace(f'"{SCAN}", ', "")
    mine = one.replace(f'"{LICENCES}"]', f'"{LICENCES}", "mine"]')
    for was, theirs, edited, held in ((one, TWO, mine, [f"{SCAN} App"]),
                                      (TWO, one, TWO + "# mine\n", [])):
        with door(was, ahead=("App",), commands={LICENCES: [1]}) as d:
            at = d.head(d.app)
            edits(d.app, edited)
            lands(d, "1", d.app, at)
            d.again(commands={LICENCES: [1]})
            d.stops("delivery_hold")
            t.pushed(d.app_far, ".aiworkflowrc", theirs)
            sh(d.app, "fetch", "-q")
            sh(d.app, "rebase", "-q", "-X", "theirs", "origin/main")
            d.again(commands={SCAN: [1]})
            if held:
                assert SCAN not in (d.app / ".aiworkflowrc").read_text()
                d.stops("delivery_hold")
            else:
                assert d.deliver() is False and d.out(d.app)
            assert [step for step in checks(d.r) if SCAN in step] == held


# -- what another slice left waiting ----------------------------------------------

def leaves(d, over=lambda: None):
    """The slice took Deploy's scan off, which holds what it committed there
    since: the next slice, with a commit there too, made once `over` was."""
    two = beside(d)
    rewrites_the_table(d, conf(app=("before", "follow")))
    assert delivers(d) == [f"{SCAN} App"] and d.out(d.app)
    d.merges("2", d.deploy, "src/key.py")
    d.again(commands={SCAN: [1]})
    d.stops("delivery_hold")
    over()
    makes(two, "1", d.deploy)
    two.again(commands={SCAN: [1]})
    return two


def test_what_a_slice_left_behind_is_read_by_its_checks_before_the_next_push():
    """The push of the next slice took it along, by the table that no longer had
    the scan which held it (blocking 10 of the review of W6's fixes). A rebase
    since makes it no other."""
    def rebased():
        t.pushed(d.deploy_far, "pins.yaml", "dev-7\n")
        sh(d.deploy, "pull", "-q", "--rebase", "origin", "main")

    with door(SCANNED, ahead=("App",)) as d:
        two = leaves(d, rebased)
        lets_out(two)
        [ask] = two.stops("delivery_hold").asks
        assert checks(two.r) == [f"{SCAN} Deploy"] and not d.out(d.deploy)
        assert f"{d.slice_dir.name} left commits there that never went out" \
            in ask["body"]
        assert labels(ask)[1] == "Retire it"
        two.again()
        assert delivers(two) == [f"{SCAN} Deploy"] and d.out(d.deploy)
        two.merges("2", d.deploy)
        two.again()
        assert delivers(two) == [] and d.out(d.deploy)


def test_what_a_slice_left_and_somebody_took_away_holds_no_later_one():
    """Pushed by hand over the stop, or thrown away. The check ran for as long as
    anything at all waited there, and the stop said that the other's did."""
    for does in (("push", "-q", "origin", "main"),
                 ("reset", "-q", "--hard", "origin/main")):
        with door(SCANNED, ahead=("App",)) as d:
            two = leaves(d, lambda d=d, does=does: sh(d.deploy, *does))
            assert delivers(two) == [] and d.out(d.deploy), does


def test_a_held_commit_amended_under_a_message_of_its_own_is_still_read():
    """As one is that somebody cleared: by its subject it was no other's any
    more, and it went out unread. Taken off the base it holds nothing."""
    with door(SCANNED, ahead=("App",)) as d:
        two = leaves(d, lambda: sh(d.deploy, "commit", "-q", "--amend", "-m",
                                   "the key, said another way"))
        two.stops("delivery_hold")
        assert checks(two.r) == [f"{SCAN} Deploy"] and not d.out(d.deploy)
        sh(d.deploy, "rebase", "-q", "--onto", "origin/main", "main~1")
        two.again(commands={SCAN: [1]})
        assert delivers(two) == [] and d.out(d.deploy)


def test_a_slice_run_anew_is_held_by_what_its_last_run_left():
    """Its record was deleted. The table of before had the slice's own edit by
    then, and that wrote over what stood beside the commits: the word went
    out."""
    with door(SCANNED, ahead=("App",)) as d:
        d.r.state["created_at"] = "2026-12-23T09:00:00+01:00"
        leaves(d)
        d.r.state.update(created_at="2026-12-24T09:00:00+01:00", phases={})
        del d.r.state["delivery"]
        makes(d, "1", d.deploy, "src/more.py")
        d.again(commands={SCAN: [1]})
        [ask] = d.stops("delivery_hold").asks
        assert checks(d.r) == [f"{SCAN} Deploy"] and not d.out(d.deploy)
        assert f"{d.slice_dir.name} left commits there" in ask["body"]


def test_a_persons_answer_retires_a_check_of_what_another_slice_left_too():
    with door(SCANNED, ahead=("App",)) as d:
        two = leaves(d)
        lets_out(two)
        stopped(two, "Retire it")
        assert delivers(two) == [] and d.out(d.deploy)


def test_the_fixes_pass_runs_no_check_for_what_waits_on_the_base():
    """It pushes its own branch, and takes nothing of the base along."""
    with fixing(of(SCANNED), commands={SCAN: [1]}) as p:
        p.stops(4, "delivery_hold")
        waits = t.local_commit(p.repos[APP], "src/waits.py")
        (p.repos[APP] / WAITING).write_text(json.dumps(
            {"073_left": {"commits": [waits], "checks": [LICENCES]}}))
        assert p.delivers() == {"B1": "landed"}
        assert checks(p.r) == [f"{SCAN} {APP}"]


def test_a_check_retired_on_purpose_runs_before_no_later_slices_push():
    """The slice that took it off left nothing there, whether it had something
    to push from that repo or not."""
    for ahead in (("App", "Deploy"), ("App",)):
        with door(SCANNED, ahead=ahead) as d:
            two = beside(d)
            rewrites_the_table(d, conf(app=("before", "follow")))
            assert delivers(d) == [f"{SCAN} {name}" for name in ahead]
            makes(two, "1", d.deploy)
            two.again()
            assert delivers(two) == [] and d.out(d.deploy), ahead


def test_a_file_of_waiting_checks_that_does_not_read_holds_the_push():
    """Whatever is wrong with it: one of another shape was a traceback."""
    with door(SCANNED, ahead=("Deploy",)) as d:
        for text in ('{"073_left": [', "[]", '{"073_left": ["scan"]}',
                     '{"073_left": {"checks": ["scan"]}}'):
            (d.deploy / WAITING).write_text(text)
            bail = d.stops("blocked", question=False)
            assert f"{d.deploy / WAITING} does not read" in bail.details, text
            d.again()
        (d.deploy / WAITING).unlink()
        assert not d.out(d.deploy)
        assert delivers(d) == [f"{SCAN} Deploy"] and d.out(d.deploy)


# -- a table that does not read --------------------------------------------------

def test_a_broken_table_of_origins_ends_no_run_for_good():
    """Whoever mends it, and wherever: the commit that broke it stays the one
    the table is read at, and nobody can change that."""
    def here(d):
        edits(d.app, BARE, "the table put right")

    def there(d):
        t.pushed(d.app_far, ".aiworkflowrc", BARE)

    def pulled(d):
        there(d)
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")

    for mends in ((here,), (here, there), (pulled,)):
        with door(SCANNED) as d:
            tip = t.pushed(d.app_far, ".aiworkflowrc", BROKEN)
            d.stops("protocol_failure", question=False)
            for mend in mends:
                mend(d)
            r = d.again()
            assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
            if here in mends[:1] and there not in mends:
                assert d.r.state["delivery"]["table_at"] == tip
                assert f"{SCAN} App" in r.did, "the last that read has the scan"
            else:           # come in, by whoever's hand, with what it retires
                assert d.r.state["delivery"]["table_at"] == \
                    d.head(d.app_far)


def test_the_last_table_that_read_is_taken_and_that_is_said_once():
    for broken in (BROKEN, "delivery = 1\n", None):
        with door(SCANNED, ahead=("App",)) as d:
            if broken is None:          # gone from origin, and here again
                sh(d.app_far, "rm", "-q", ".aiworkflowrc")
                sh(d.app_far, "commit", "-qm", "the file, deleted")
                sh(d.app_far, "push", "-q", "origin", "main")
            else:
                t.pushed(d.app_far, ".aiworkflowrc", broken)
            sh(d.app, "pull", "-q", "--rebase", "origin", "main")
            tip = d.head(d.app_far)
            (d.app / ".aiworkflowrc").write_text(BARE)
            sh(d.app, "add", "-A")
            sh(d.app, "commit", "-qm", "the table put right")
            for _ in range(2):
                r = d.again(commands={SCAN: [1]})
                d.stops("delivery_hold")
                assert checks(r) == [f"{SCAN} App"]
            [said] = log(d.slice_dir, "the last commit before it where the "
                                      "file reads")
            assert tip[:12] in said and d.start[d.app][:12] in said
            assert d.r.state["delivery"]["table_read"] == {
                tip: d.start[d.app]}


def test_a_project_whose_file_is_the_slices_own_had_no_table():
    """And that is said: nothing goes out unread with no word of it."""
    with door(SCANNED, ahead=("App",)) as d:
        sh(d.app, "rm", "-q", "--cached", ".aiworkflowrc")
        sh(d.app, "reset", "-q", "--soft", d.start[d.app])
        sh(d.app, "commit", "-q", "--amend", "-m", "init, with no file")
        sh(d.app, "push", "-qf", "origin", "main")
        sh(d.app, "add", "-A")
        sh(d.app, "commit", "-qm", "the project's first table")
        r = d.again()
        assert d.deliver() is False and d.out(d.app)
        assert checks(r) == [f"{SCAN} App"]
        assert len(log(d.slice_dir, "there is no .aiworkflowrc at")) == 1
        assert len(log(d.slice_dir, "taken for none")) == 1


def test_a_pinned_commit_that_is_not_in_the_clone_is_pinned_anew():
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        lost = "0" * 39 + "1"
        d.r.state["delivery"] = {"gate_runs": 0, "gates": {}, "unsettled": {},
                                 "rounds": [], "table_at": lost}
        d.r._save_state()
        d.again(commands={SCAN: [1]})
        d.stops("delivery_hold")
        assert d.r.state["delivery"]["table_at"] == d.start[d.app]
        assert log(d.slice_dir, f"{lost[:12]}, whose table")
        assert log(d.slice_dir, f"the table at {d.start[d.app][:12]} from here")


def test_a_run_whose_commits_are_out_with_no_table_on_record_has_the_one_before():
    """An older plugin delivered them, and the resume is this one's first."""
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        assert delivers(d) == [f"{SCAN} App"] and d.out(d.app)
        del d.r.state["delivery"]["table_at"]
        d.merges("2", d.app)
        assert holds(d)


def test_a_base_that_shares_nothing_with_origin_has_no_table_and_says_so():
    with door(SCANNED, ahead=("App",)) as d:
        bare = sh(d.app, "remote", "get-url", "origin")
        sh(bare, "update-ref", "-d", "refs/heads/main")
        sh(d.app, "update-ref", "-d", "refs/remotes/origin/main")
        assert d.deliver() is False and d.out(d.app)
        assert d.r.state["delivery"]["table_at"] is None
        [said] = log(d.slice_dir, "shares no commit with origin")
        assert "those the file names now are all that run" in said


def test_a_repo_that_the_old_table_has_read_is_not_said_to_go_out_unread():
    others = conf(app=("before", "follow"), deploy=()).replace(
        "[delivery]\n", f'[delivery]\nothers = ["{LICENCES}"]\n')
    with door(others) as d:
        rewrites_the_table(d, conf(app=("before", "follow"), deploy=()))
        assert d.deliver() is False and d.out(d.deploy)
        assert checks(d.r) == [f"{SCAN} App", f"{LICENCES} Deploy"]
        assert not log(d.slice_dir, "no check of the project's reads")
        assert "NO CHECK" not in delivery.told(d.r)
    with door(others) as d:
        rewrites_the_table(d, conf(app=("before", "follow"), deploy=()))
        d.r.commands[LICENCES] = [1]
        stopped(d, "Retire it")
        assert d.deliver() is False and d.out(d.deploy)
        assert log(d.slice_dir, "no check of the project's reads")
        said = delivery.told(d.r)
        assert "NO CHECK" in said and LICENCES not in said


# -- the slice's own fixes pass --------------------------------------------------

def fixes_of(d, *also, **kw):
    """The fixes pass over `d`'s slice, whose run is over, its session's fix in
    App and what it does beside it: its loop, run, with its exit code."""
    d.r._slice_lock.release()
    eid = t.ruled_fix(d.slice_dir, "It reads wrong", repo="App")
    sh(d.slice_dir, "add", "-A", ".")
    sh(d.slice_dir, "commit", "-qm", "the close-out, answered")
    r = f.PassLoop(d.slice_dir, (), repo_root=d.app, wrap_ups=[
        (t.FIXES_DONE, t.doing(t.fix_in(d.app, eid, "src/slice.py"), *also))],
        **kw)
    return r, quiet(lambda: t.fixes_to_exit(r))


def test_the_fixes_of_a_slice_that_took_a_check_off_are_read_by_it():
    """Origin has the slice's table by then, and the fixes stand on it."""
    with door(SCANNED) as d:
        rewrites_the_table(d, BARE)
        assert d.runs([V["test_clean"]]) == 0 and d.out(d.app)
        assert d.r.state["delivery"]["table_left"] == d.head(d.app)
        left = d.head(d.app)
        r, code = fixes_of(d, commands={SCAN: [1]})
        assert code == 4 and checks(r) == [f"{SCAN} App"]
        assert d.head(d.app, "origin/main") == left == d.head(d.app)
        body = json.loads(document(d).with_suffix(".json").read_text()
                          )["entries"][0]["body"]
        assert GONE in body and "as this slice's delivery began" in body


def record(p, **more):
    """The record of Delivery that the slice's run left."""
    path = p.slice_dir / "state.json"
    state = json.loads(path.read_text())
    state["delivery"] = {"gate_runs": 0, "gates": {}, "unsettled": {},
                         "rounds": [], **more}
    path.write_text(json.dumps(state))
    sh(p.w.specs, "commit", "-qam", "the run's record")


def of(config):
    return config.replace("../Deploy", f"../{SIB}")


def test_a_check_that_a_later_slice_retired_does_not_hold_the_fixes():
    """That one's own pushes were read by it. A run of an older plugin says
    nothing of what it took off."""
    for known in (True, False):
        with fixing(of(TWO)) as p:
            root = p.repos[APP]
            was = p.head(APP)
            left = edits(root, of(TWO).replace(f'"{SCAN}", ', ""),
                         "the slice's: the scan is off")
            edits(root, of(BARE), "a later slice's: the licences too")
            sh(root, "push", "-q")
            record(p, **({"table_at": was, "table_left": left} if known
                         else {}))
            p.delivers()
            assert checks(p.r) == ([f"{SCAN} {APP}"] if known else [])


def test_the_pass_has_a_table_of_its_own_and_its_stop_says_whose():
    """Its fix took the check off, and somebody pushed that commit over the
    stop: what is left of the pass is still read by it."""
    def unchecks(loop):
        edits(loop.repo_root, of(BARE), "B1: the table")

    with fixing(of(SCANNED), commands={SCAN: [1]}) as p:
        at = p.head(APP)
        p.stops(4, "delivery_hold", wrap_ups=[(t.FIXES_DONE, t.doing(
            unchecks, t.fix_in(p.repos[APP], "B1")))])
        assert p.fx["table_at"] == at
        assert "table_at" not in p.state["delivery"]
        assert GONE in p.ask["body"]
        assert "as the delivery of these fixes began" in p.ask["body"]
        assert labels(p.ask) == ["Clear it", "Retire it", LEAVE]
        assert p.ask["recommend"] == "Clear it"
        sh(p.repos[APP], "push", "-q", "origin", f"{t.FIXES}~1:main")
        p.stops(4, "delivery_hold", commands={SCAN: [1]})
        assert p.fx["table_at"] == at and p.out(APP) == ["B1: the table"]


# -- a check retired on an answer --------------------------------------------------

def test_a_check_that_left_the_file_is_retired_by_a_persons_answer():
    """It went with its script, so neither the check nor its answer can clear
    it. The answer is for the slice, and for the repo it was given on: what the
    check would find in another, nobody has looked at (advisory 17 of the review
    of W6's fixes)."""
    with door(SCANNED) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        ask = stopped(d, "Retire it")
        assert labels(ask) == ["Clear it", "Retire it", "Stop the slice"]
        assert ask["recommend"] == "Clear it"
        assert ask["options"][1]["line"] == (
            "It was taken out on purpose. This slice goes out without it, and "
            "nothing it would have found is looked for.")
        body = t.flat(ask["body"])
        assert GONE in body and "accept it" not in body
        assert "It could not run, or found nothing that has to stay back, and "\
            "it was meant to go.** Retire it" in body
        assert "in the document itself" in d.r.state["bailouts"][-1]["details"]
        d.r.commands[SCAN] = [127]
        ask = stopped(d, "Retire it")
        assert "Deploy" in ask["headline"] and not d.out(d.app)
        assert d.deliver() is False and d.out(d.app) and d.out(d.deploy)
        assert checks(d.r) == []
        assert [(Path(row["repo"]).name, row["cmd"], row["by"]) for row in
                d.r.state["delivery"]["retired"]] == [
                    ("App", SCAN, "ada"), ("Deploy", SCAN, "ada")]
        assert SCAN not in delivery.told(d.r), "its run found nothing it says"
        # nor before a later push, whatever stops in between
        delivery.tested(d.r)
        d.merges("2", d.app)
        d.again()
        assert d.deliver() is False and checks(d.r) == []


def test_pilots_answer_retires_nothing_and_the_stop_says_that_it_is_put_again():
    for by in ("agent", None):
        with door(SCANNED, ahead=("App",)) as d:
            rewrites_the_table(d, BARE)
            d.r.commands[SCAN] = [127]
            assert "asked again" not in stopped(
                d, "Retire it", by, commands={SCAN: [127]})["body"]
            ask = stopped(d, "Retire it")
            assert "asked again because Pilot answered it" in ask["body"]
            assert "retired" not in d.r.state["delivery"] and not d.out(d.app)
            assert d.deliver() is False and d.out(d.app)


def test_no_other_answer_and_no_other_check_retires_one():
    with door(TWO, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands.update({SCAN: [127], LICENCES: [127]})
        both = {"commands": {SCAN: [127], LICENCES: [127]}}
        stopped(d, None, **both)
        stopped(d, "Clear it", **both)
        stopped(d, "Retire it", **both)
        [ask] = d.stops("delivery_hold").asks
        assert checks(d.r) == [f"{LICENCES} App"] and LICENCES in ask["body"]
        assert [row["cmd"] for row in
                d.r.state["delivery"]["retired"]] == [SCAN]
    with door(TWO, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        stopped(d, "Retire it", "agent", commands={LICENCES: [127]})
        [ask] = d.stops("delivery_hold").asks
        assert checks(d.r) == [f"{SCAN} App", f"{LICENCES} App"]
        assert "asked again" not in ask["body"], "the answer was on the scan"


def test_a_check_that_the_file_names_is_retired_by_nobody():
    """It is offered `Accept it`, which the check reads: the words written into
    its document by hand are none that the driver takes."""
    with door(SCANNED, ahead=("App",), commands={SCAN: [1]}) as d:
        ask = stopped(d, "Retire it", commands={SCAN: [1]})
        assert labels(ask)[1] == "Accept it"
        d.stops("delivery_hold")
        assert "retired" not in d.r.state["delivery"] and not d.out(d.app)
    # retired in one repo, it runs where the file still names it
    with door(SCANNED) as d:
        rewrites_the_table(d, conf(deploy=("before", "follow")))
        d.r.commands[SCAN] = [127]
        stopped(d, "Retire it", commands={SCAN: [1]})
        [ask] = d.stops("delivery_hold").asks
        assert checks(d.r) == [f"{SCAN} Deploy"]
        assert labels(ask)[1] == "Accept it" and GONE not in ask["body"]


def test_an_edit_that_nobody_committed_retires_no_check():
    """It took a check off that the slice's own commit had put there, and was
    enough for `Retire it` (advisory 20 of the review of W6's fixes)."""
    for before in (SCANNED, BARE):
        with door(before, ahead=("App",)) as d:
            if before == BARE:
                edits(d.app, SCANNED, "the slice's: a scan")
            rewrites_the_table(d, BARE, commit=False)
            d.r.commands[SCAN] = [1]
            [ask] = d.stops("delivery_hold").asks
            assert checks(d.r) == [f"{SCAN} App"]
            assert labels(ask)[1] == "Accept it" and GONE not in ask["body"]


def test_a_document_that_does_not_read_retires_nothing_and_that_is_said():
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        d.stops("delivery_hold")
        path = document(d)
        answers(path, "Retire it")
        path.write_text(path.read_text().replace("by: ada", "by ada"))
        d.again(commands={SCAN: [127]})
        [ask] = d.stops("delivery_hold").asks
        assert "because the last answer did not read" in ask["body"]
        assert len(log(d.slice_dir, "no answer is taken from it")) == 1


def test_a_driver_killed_before_the_stop_is_on_record_has_asked_nobody():
    """Its document stands in the slice's folder, and whatever is in it is no
    answer to a question that was never put."""
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        try:
            d.deliver()
        except Bailout as bail:
            answers(t.run_loop.render_question_document(
                d.slice_dir, bail, None), "Retire it")
        d.again(commands={SCAN: [127]})
        d.stops("delivery_hold")
        assert checks(d.r) == [f"{SCAN} App"] and not d.out(d.app)

    def dies(p):
        def stop(bail, then):
            answers(t.run_loop.render_question_document(
                p.slice_dir, bail, None, fixes=True), "Retire it")
            raise Killed
        return lambda loop: setattr(loop, "_fixes_stop", stop)

    with fixing(of(SCANNED), commands={SCAN: [127]}) as p:
        root = p.repos[APP]
        was, left = p.head(APP), edits(root, of(BARE))
        sh(root, "push", "-q")
        record(p, table_at=was, table_left=left)
        p.killed(prep=dies(p))
        p.stops(4, "delivery_hold", commands={SCAN: [127]})
        assert checks(p.r) == [f"{SCAN} {APP}"]


def test_the_fixes_pass_takes_the_answer_to_its_own_stop():
    with fixing(of(SCANNED), commands={SCAN: [127]}) as p:
        root = p.repos[APP]
        was, left = p.head(APP), edits(root, of(BARE))
        sh(root, "push", "-q")
        record(p, table_at=was, table_left=left)
        for by, said in (("agent", False), ("ada", True)):
            p.stops(4, "delivery_hold", commands={SCAN: [127]})
            assert labels(p.ask) == ["Clear it", "Retire it", LEAVE]
            assert ("because Pilot answered it" in p.ask["body"]) is said
            answers(Path(p.bail["document"]), "Retire it", by)
        # as it stood on record before the slice's folder moved
        path = p.slice_dir / "state.json"
        path.write_text(path.read_text().replace(
            "/slices/completed/", "/slices/"))
        assert p.delivers() == {"B1": "landed"}
        assert checks(p.r) == [] and fix("B1") in p.out(APP)
        [entry] = [e for e in p.entered() if "was retired" in e["headline"]]
        assert entry["id"] in [ask["id"] for ask in p.fx["asks"]], (
            "nobody reads the report again")


def test_what_the_run_retired_is_not_run_for_its_fixes():
    with door(SCANNED) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        stopped(d, "Retire it")
        assert d.runs([V["test_clean"]]) == 0 and d.out(d.app)
        r, code = fixes_of(d, commands={SCAN: [1]})
        assert code == 0 and checks(r) == [] and d.out(d.app)


# -- what the operator is told --------------------------------------------------

def refuses(root):
    """The repo's origin takes no push from here on."""
    hook = Path(sh(root, "remote", "get-url", "origin")) / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)


def changed(d):
    return entries(d, "From the next slice on")


def test_a_check_that_is_gone_or_another_one_is_told_once_it_is_out():
    """The slice's own push was read, and nothing else says that the next one
    is not."""
    edited = conf(app=("before", "follow"), deploy=("follow",)).replace(
        f'"{SCAN}"', '"scan --hard"')
    with door(TWO.replace('["scan", "licences"]', '["licences", "scan"]')
              .replace('[delivery]\n', '[delivery]\nothers = ["scan"]\n')) as d:
        rewrites_the_table(d, edited)
        seen = []       # before the primary repo's push, nothing of it is out
        d.r.gate_at = {3: lambda loop: seen.extend(changed(d))}
        d.r.commands[FOLLOW] = [2]      # and the round is over behind that push
        assert d.deliver() is False and not d.out(d.deploy)
        [entry] = changed(d)
        assert not seen and close_out.route(entry)[0] == "operator:risk"
        assert entry["headline"] == (
            "From the next slice on, pushes of App, Deploy and a repo that the "
            "file has no entry for go out without a check they had, or with "
            "another")
        body = entry["body"]
        assert "- before a push of App: `licences` and `scan`, changed to "\
            "`scan --hard`" in body
        assert "- before a push of Deploy: `licences` and `scan`, taken out" \
            in body
        assert "- before a push of a repo that the file has no entry for: "\
            "`scan`, taken out" in body
        assert "Each is still run before this slice's own pushes" in body[-1]
        delivery.tested(d.r)
        # killed behind the entry, before the record of it
        del d.r.state["delivery"]["table_told"]
        d.r._save_state()
        d.again()
        assert d.deliver() is False and d.out(d.deploy)
        assert len(changed(d)) == 1


def test_a_table_that_lost_nothing_is_no_event():
    for edited in (TWO, SCANNED.replace(f'["{SCAN}"]',
                                        f'["{LICENCES}", "{SCAN}"]'),
                   SCANNED + "# a comment\n"):
        with door(SCANNED) as d:
            rewrites_the_table(d, edited)
            assert d.deliver() is False and d.out(d.app)
            assert not changed(d)
    # nor is one that is not out, held or refused
    with door(SCANNED, plan=HOLD) as d:
        rewrites_the_table(d, BARE)
        assert d.deliver() is False and d.out(d.deploy)
        assert not changed(d)
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        refuses(d.app)
        d.stops("blocked", question=False)
        assert len(d.rows) == 3 and not changed(d)
    # nor a check that a later slice added to what this one had out
    with door(SCANNED) as d:
        assert d.runs([V["test_clean"]]) == 0
        edits(d.app, TWO, "a later slice's: one check more")
        sh(d.app, "push", "-q")
        r, code = fixes_of(d)
        assert code == 0 and LICENCES in " ".join(checks(r))
        assert not changed(d)


def test_a_push_that_the_driver_did_not_make_is_told_of_too():
    """The acceptance session's, and one by hand over a stop."""
    with door(conf(app=("before",), deploy=())) as d:
        rewrites_the_table(d, conf(table=False))
        assert d.deliver() is False and d.rounds[-1]["outcome"] == "agent"
        assert not changed(d)
        for root in (d.app, d.deploy):
            sh(root, "push", "-q", "origin", "main")
        delivery.tested(d.r)
        assert len(changed(d)) == 1
    with door(SCANNED, ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [1]
        d.stops("delivery_hold")
        sh(d.app, "push", "-q", "origin", "main")
        d.again()
        assert d.deliver() is False and len(changed(d)) == 1


def test_a_retired_check_has_an_event_of_its_own():
    with door(conf(app=("before", "follow")), ahead=("App",)) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        stopped(d, "Retire it")
        assert d.deliver() is False and d.out(d.app)
        assert not changed(d), "it has the one event"
        [entry] = entries(d, "was retired on an answer")
        assert close_out.route(entry)[0] == "operator:risk"
        assert f"- the check: `{SCAN}`" in entry["body"]
        assert "- the answer: `Retire it`, by ada, 2026-12-24T09:00:00Z, in "\
            "asks/1-push-check.md" in entry["body"]
        # killed behind the entry, before the record of it
        [row] = d.r.state["delivery"]["retired"]
        row["event"] = None
        delivery.tested(d.r)
        assert row["event"] == entry["id"]
        assert len(entries(d, "was retired on an answer")) == 1


def test_a_check_retired_for_one_repo_is_told_as_gone_from_the_other():
    """The answer let the other repo's push out unread as well, and neither event
    named it (advisory 17 of the review of W6's fixes)."""
    with door(SCANNED) as d:
        rewrites_the_table(d, BARE)
        d.r.commands[SCAN] = [127]
        stopped(d, "Retire it")
        assert delivers(d) == [f"{SCAN} Deploy"] and d.out(d.app)
        [retired] = entries(d, "was retired on an answer")
        assert "App's push" in retired["headline"]
        [gone] = changed(d)
        assert gone["headline"] == ("From the next slice on, pushes of Deploy go "
                                    "out without a check they had")


def test_a_fix_that_takes_a_check_off_is_told_of_and_the_slices_is_not_again():
    with door(TWO) as d:
        rewrites_the_table(d, SCANNED)
        assert d.runs([V["test_clean"]]) == 0
        [first] = changed(d)
        assert f"- before a push of App: `{LICENCES}`, taken out" \
            in first["body"]
        r, code = fixes_of(d, lambda loop: edits(d.app, BARE, "B1: no scan"))
        assert code == 0 and d.out(d.app)
        assert checks(r) == [f"{LICENCES} App", f"{SCAN} App"]
        _, second = changed(d)
        assert f"- before a push of App: `{SCAN}`, taken out" in second["body"]
        assert LICENCES not in " ".join(second["body"])


def test_a_check_that_a_later_phase_took_off_is_run_for_the_fixes_too():
    """The slice's first push had the old table, and its last one took the scan
    off: the fixes went out unread, as if nothing of the table had changed."""
    with door(SCANNED, ahead=("App",)) as x:
        assert x.deliver() is False and x.out(x.app)
        delivery.tested(x.r)
        was = x.head(x.app)
        edits(x.app, BARE, "a finding's phase: no scan")
        lands(x, "2", x.app, was)
        x.again()
        assert x.deliver() is False and x.out(x.app)
        x.r.state.update(run_phase="done",
                         exit={"code": 0, "ts": "2026-12-24T09:00:00Z"})
        x.r._save_state()
        x.r.devlock.release(lambda *_: None)
        r, code = fixes_of(x, commands={SCAN: [1]})
        assert (code, checks(r)) == (4, [f"{SCAN} App"])
        assert x.out(x.app), "the slice's push, and nothing of the fixes"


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
