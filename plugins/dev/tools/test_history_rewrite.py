"""Tests for history_rewrite — a finding of the slice review taken out of the
commit that has it, on the operator's answer, and the run that goes on over
the rewritten history. Git is real; the sessions are testkit_loop.py's. What
becomes of the driver's record where commits are not found again is
test_history_rewrite_follow.py's.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_history_rewrite.py` or via
pytest.
"""

import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import asks  # noqa: E402
import asks_checks  # noqa: E402
import history_rewrite  # noqa: E402
import review_funding  # noqa: E402
import run_questions  # noqa: E402
from plan_rulings import parse_rulings  # noqa: E402
from testkit_delivery import conf, door, entries, fixer, logged, prompts  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_git import local_commit, pushed, real_log, sh  # noqa: E402
from testkit_history_rewrite import ASKS, LEAK, PRIVATE, handed, write  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_over_a_stop import CONF, at_work, cut, gone, resumed, stopped_at, the_run  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    entries_in_full,
    flat,
    load_state,
    plant_waiting,
    reviewed,
)

BUG = dict(LEAK, id="F2", anchor="failing-test", summary="the row is lost")
TAKEN = "rewrite R1 F1 — take it out"
GO_ON = "proceed R1 — go on with the rest"


def leaks(d):
    """Phase 1 as it landed: a commit that carries the private text, in a
    file and in its message, and one after it."""
    base = d.head(d.app)
    write(d.app, "notes.md", f"{PRIVATE}\n")
    write(d.app, "src/slice.py", "ONE = 1\n")
    sh(d.app, "commit", "-qm", f"The slice's code, after {PRIVATE!r}")
    write(d.app, "src/more.py", "TWO = 2\n")
    sh(d.app, "commit", "-qm", "More of it")
    d.r.state["phases"]["1"]["landed"] = {
        "root": str(d.app), "base": base, "head": d.head(d.app)}
    d.r.state["gate_sweep"]["commits"][str(d.app)] = d.head(d.app)
    d.r.state["review"] = {
        "runs": 0, "cycle": 0, "round": 0, "fix_phases": {},
        "reviewed": [pid for pid in d.r.state["phases"] if pid != "1"],
        "unfunded": [], "question": None}
    d.r._save_state()


def take_out(d):
    """By hand, as the session does it: the first commit with an example of
    its own in place of the text, and the second on top of it."""
    first, last = sh(d.app, "rev-parse", "main~1", "main").split()
    sh(d.app, "checkout", "-q", "--detach", f"{first}~1")
    sh(d.app, "cherry-pick", first)
    write(d.app, "notes.md", "an example\n")
    sh(d.app, "commit", "-q", "--amend", "-m", "The slice's code")
    sh(d.app, "cherry-pick", last)
    sh(d.app, "checkout", "-q", "-B", "main")


def rules(d, *rulings):
    plan = d.slice_dir / "plan.md"
    plan.write_text(plan.read_text().replace(
        "## Phases\n", "## Driver rulings\n\n" + "".join(
            f"- {ruling}\n" for ruling in rulings) + "\n## Phases\n"))
    sh(d.slice_dir, "add", "-A")
    sh(d.slice_dir, "commit", "-qm", "the operator's answer")


def asked(d, *findings):
    """The run up to the review's question, and its bail."""
    leaks(d)
    assert d.runs([reviewed(*findings, outcome="critical")],
                  at="review") == 4
    bail = json.loads((d.slice_dir / "bailout.json").read_text())
    assert bail["reason"] == "review_question"
    return bail


def test_what_was_taken_out_of_its_commit_gets_no_fix_phase():
    """No option of the stop took it out, and once the commits were rewritten
    by hand the resume funded a fix phase for it all the same (review of
    P1)."""
    with door(conf()) as d:
        asked(d, LEAK)
        assert PRIVATE in handed(d, d.r)
        first = d.head(d.app)
        take_out(d)
        rules(d, TAKEN)
        assert d.runs([V["test_clean"]], at="review") == 0
        assert not d.r.script and not prompts(d.r, "code-writer")
        assert "Resolve slice review" not in (
            d.slice_dir / "plan.md").read_text()
        state = load_state(d.slice_dir)
        assert state["review"]["question"] is None
        # it went out without the text, and nobody is handed the old commits
        assert d.out(d.app)
        assert PRIVATE not in sh(d.app, "log", "-p", "origin/main")
        landed = state["phases"]["1"]["landed"]
        assert landed["head"] == d.head(d.app) != first
        assert sh(d.app, "rev-list", "--count",
                  f"{landed['base']}..{landed['head']}") == "2"
        assert "ONE = 1" in handed(d, d.r) and PRIVATE not in handed(d, d.r)
        report = flat(entries_in_full(d.slice_dir))
        assert "Slice review 1's F1 was taken out of the history" in report
        assert "`- rewrite R1 F1 — take it out`" in report
        assert "findings unresolved" not in report


def test_what_else_the_review_asked_for_still_gets_its_fix_phase():
    with door(conf()) as d:
        asked(d, LEAK, BUG)
        take_out(d)
        rules(d, TAKEN)
        code = d.runs([(*V["exec_done"], lambda loop: local_commit(
            loop.repo_root, "src/fix.py")), V["review_signoff"],
            V["test_clean"]], at="review")
        assert code == 0 and not d.r.script
        [(_, fix)] = load_state(
            d.slice_dir)["review"]["fix_phases"].items()
        assert fix["ids"] == ["F2"]


def test_one_is_taken_out_and_the_slice_goes_on_with_the_rest():
    """The `proceed` answered the question before the `rewrite` beside it was
    read: the docs were written from the old commits, the text in them, and the
    report had it among the unresolved (blocking 1 of the review of the driver's
    fixes). A rest that nobody was asked about is recorded as well."""
    for rest in (BUG, dict(BUG, severity="Minor", impact="advisory")):
        with door(conf()) as d:
            asked(d, LEAK, rest)
            take_out(d)
            rules(d, TAKEN, GO_ON)
            assert d.runs([V["test_clean"]], at="review") == 0
            assert not prompts(d.r, "code-writer") and d.out(d.app)
            text = handed(d, d.r)
            assert "ONE = 1" in text and PRIVATE not in text
            assert entries(d, "review 1's F1 was taken out of the history")
            [left] = entries(d, "findings unresolved")
            said = " ".join(left["body"])
            assert BUG["summary"] in said and LEAK["summary"] not in said


def test_nothing_is_said_to_be_unresolved_where_all_of_it_was_taken_out():
    with door(conf()) as d:
        asked(d, LEAK)
        take_out(d)
        rules(d, TAKEN, GO_ON)
        assert d.runs([V["test_clean"]], at="review") == 0 and d.out(d.app)
        assert entries(d, "review 1's F1 was taken out of the history")
        assert not entries(d, "findings unresolved")


def test_a_phase_that_comes_with_the_answer_is_reviewed_before_it_goes_out():
    """It ran first, and the answer then closed the cycle with it among what was
    read (blocking 2 of the review of the driver's fixes)."""
    for ruling in (TAKEN, GO_ON):
        with door(conf()) as d:
            asked(d, LEAK)
            take_out(d)
            append_phase("2", "Read it from the environment")(d.r)
            rules(d, ruling)
            assert d.runs([
                (*V["exec_done"], lambda loop: local_commit(
                    loop.repo_root, "src/env.py")),
                V["review_signoff"], V["test_clean"]], at="review") == 0
            assert not d.r.script and d.out(d.app)
            assert d.r.did.index("code-reviewer") < d.r.did.index("push App")
            assert load_state(d.slice_dir)["review"]["reviewed"] == ["1", "2"]


def test_a_commit_outside_a_target_follows_the_rewrite_too():
    """What its phase reported is what the review and the docs are handed."""
    with door(conf()) as d:
        leaks(d)
        phase = d.r.state["phases"]["1"]
        old = sh(d.app, "rev-parse", "main~1")
        phase["outside_commits"] = [{"repo": str(d.app), "sha": old}]
        d.r.state["phases"]["2"] = {
            "status": "merged", "target": "../Deploy",
            "outside_commits": phase.pop("outside_commits")}
        d.r._save_state()
        asked_on = history_rewrite.heads(d.r)
        take_out(d)
        history_rewrite.follow(d.r, asked_on)
        [made] = d.r.state["phases"]["2"]["outside_commits"]
        assert made["sha"] == sh(d.app, "rev-parse", "main~1") != old


def test_a_ruling_over_a_history_nobody_rewrote_stops_the_run():
    """The text would go out on the word that it is gone. A `proceed` beside it
    answered first, and any base that had moved passed for the rewrite: one
    rebased with all it says, and one in another repo than the finding's
    (blocking 1 and advisory 1 of the review of the driver's fixes)."""
    def adds(d):
        local_commit(d.app, "src/more.py")

    def rebases(d):
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")

    def amends_another(d):
        sh(d.deploy, "commit", "-q", "--amend", "-m", "said another way")

    for does, *also in ((adds,), (adds, GO_ON), (rebases,), (amends_another,)):
        with door(conf()) as d:
            asked(d, LEAK, BUG)
            does(d)
            rules(d, TAKEN, *also)
            assert d.runs([], at="review") == 3, (does, also)
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "blocked"
            assert "base of App still holds what that review read" in \
                bail["details"]
            assert not d.out(d.app)


def test_a_finding_is_taken_out_where_a_phase_committed_outside_its_target():
    """No finding can name that repo: its Target is the phase's, whatever an
    earlier phase landed there, which this review did not read."""
    with door(conf()) as d:
        d.r.state["phases"]["0"] = {
            "status": "merged", "target": "../Deploy", "landed": {
                "root": str(d.deploy), "base": d.start[d.deploy],
                "head": d.head(d.deploy)}}
        write(d.deploy, "chart.md", f"{PRIVATE}\n")
        sh(d.deploy, "commit", "-qm", "The chart")
        d.r.state["phases"]["1"]["outside_commits"] = [
            {"repo": str(d.deploy), "sha": d.head(d.deploy)}]
        asked(d, LEAK)
        write(d.deploy, "chart.md", "an example\n")
        sh(d.deploy, "commit", "-q", "--amend", "-m", "The chart")
        rules(d, TAKEN)
        assert d.runs([V["test_clean"]], at="review") == 0
        assert d.out(d.deploy)
        [made] = d.r.state["phases"]["1"]["outside_commits"]
        assert made["sha"] == d.head(d.deploy)


def test_a_ruling_on_a_finding_the_review_did_not_make_stops_the_run():
    """A slip in an id had the report say that what nobody found was taken out,
    and what was found went on as it stood (advisory 5 of that review)."""
    with door(conf()) as d:
        asked(d, LEAK, BUG)
        take_out(d)
        rules(d, "rewrite R1 F1, F9 — take both out")
        assert d.runs([], at="review") == 3
        bail = json.loads((d.slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and not d.out(d.app)
        assert "names F9, which slice review 1 did not find (F1 and F2)" in \
            bail["details"]


def test_the_stop_offers_it_for_a_critical_alone():
    call = review_funding.review_call
    for verdict, n, offered in (
            ({"outcome": "critical", "findings": [LEAK]}, 1, True),
            ({"outcome": "issues", "findings": [LEAK]}, 3, False)):
        ask = run_questions.review_question_ask(
            1, n, call(n, verdict), "review/code_review_r1.md",
            critical=verdict["outcome"] == "critical")
        labels = [option["label"] for option in ask["options"]]
        assert labels == ["Fix once more", *(["Take it out"] if offered
                                             else []), "Go on",
                          "Stop the slice"]
        assert asks_checks.entry_problems(dict(ask, id="1")) == []


def test_a_rewrite_ruling_names_its_review_and_the_findings():
    text = ("## Driver rulings\n\n- rewrite R1 F1, `F3` — take both out\n"
            "- proceed R1 — the rest is fine\n- rewrite R2 — no finding\n")
    rulings, errors = parse_rulings(text)
    assert [(r.key, r.review, r.findings, r.why) for r in rulings] == [
        ("rewrite R1", 1, ("F1", "F3"), "take both out"),
        ("proceed R1", 1, (), "the rest is fine")]
    assert len(errors) == 1 and "`- rewrite R2 — no finding`" in errors[0]
    assert "`- rewrite R<n> <finding ids> — <why>`" in errors[0]


def test_what_the_rounds_reported_follows_and_a_lost_commit_goes_off_record():
    with door(conf()) as d:
        leaks(d)
        head, state = d.head(d.app), d.r.state
        state["base_dispatches"] = [{"role": "test-fixer", "round": 1,
                                     "commits": [{"repo": str(d.app),
                                                  "sha": head}]}]
        state["review"]["own_commits"] = [
            {"repo": str(d.app), "sha": head, "review": 1}]
        was = history_rewrite.heads(d.r)
        assert not history_rewrite.happened(d.r, was)
        start = state["phases"]["1"]["landed"]["base"]
        take_out(d)
        assert history_rewrite.happened(d.r, was)
        history_rewrite.follow(d.r, was)
        [made] = state["base_dispatches"][0]["commits"]
        assert made["sha"] == d.head(d.app)
        assert state["review"]["own_commits"][0]["sha"] == d.head(d.app)
        # made anew, with no date of the old ones: nobody can tell which it is
        was = history_rewrite.heads(d.r)
        sh(d.app, "reset", "-q", "--soft", start)
        sh(d.app, "commit", "-q", "--date", "2001-01-01T00:00:00Z", "-m", "one")
        history_rewrite.follow(d.r, was)
        assert "landed" not in state["phases"]["1"]
        assert state["base_dispatches"][0]["commits"] == []
        assert state["review"]["own_commits"] == []
        assert state["slice_starts"] == {str(d.app): start}


def test_a_history_rewritten_over_any_stop_has_the_record_follow():
    """Here at a writer's question, with no ruling to say so: the review and the
    docs were handed the old commits (advisory 3 of the review of the driver's
    fixes)."""
    with door(conf()) as d:
        leaks(d)
        append_phase("2", "The chart has it", "../Deploy")(d.r)
        assert d.runs([ASKS], at="phases") == 4
        take_out(d)
        assert d.runs([(*V["exec_done"], lambda loop: local_commit(
            d.deploy, "values.yaml")), V["review_signoff"], V["test_clean"]],
            at="phases") == 0
        read = "".join(path.read_text() for path in
                       (d.slice_dir / "review").rglob("*.diff"))
        for text in (read, handed(d, d.r)):
            assert "ONE = 1" in text and PRIVATE not in text


def stands(d):
    """Phase 2's writer has asked something, behind what `leaks` landed."""
    leaks(d)
    append_phase("2", "The rest of it")(d.r)
    assert d.runs([ASKS], at="phases") == 4


def test_an_open_phases_branch_brings_no_commit_back_that_was_taken_out():
    """It was cut from the base before, so the merge fast-forwarded the base to
    where the commit still was, and it went out."""
    with door(conf()) as d:
        stands(d)
        sh(d.app, "reset", "-q", "--hard", "main~1")
        for _ in range(2):          # and nothing was done about it
            assert d.runs([], at="phases") == 3
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", "2")
        [said] = re.findall(r"`git (rebase [^`]+)`", bail["details"])
        sh(d.app, *said.split())
        assert d.runs([(*V["exec_done"], lambda loop: local_commit(
            d.app, "src/rest.py")), V["review_signoff"], V["test_clean"]],
            at="phases") == 0 and d.out(d.app)
        assert "More of it" not in sh(d.app, "log", "--format=%s", "origin/main")
        assert (d.app / "src" / "rest.py").exists()


def test_nor_does_the_branch_of_the_docs_or_of_the_wrap_up():
    """What stood on it was taken for a commit that somebody had made there, and
    the base took it."""
    done = {"outcome": "done", "summary": "nothing to do"}
    for step, code, script, wrap_ups in (
            ("docs", 4, [("doc-writer", ASKS[1])], []),
            ("wrap-up", 130, [], [(done, gone())])):
        with door(CONF) as d:
            leaks(d)
            plant_waiting(d.slice_dir)
            assert d.runs([V["review_signoff"], *script], at="review",
                          wrap_ups=wrap_ups or [(done,)]) == code, step
            assert sh(d.app, "branch", "--list", f"phase/074-{step}")
            sh(d.app, "checkout", "-q", "main")
            sh(d.app, "reset", "-q", "--hard", "main~1")
            assert d.runs([], at=step) == 3, step
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", None)
            assert f"phase/074-{step}, cut from it before" in bail["details"]
            assert "More of it" not in sh(d.app, "log", "--format=%s", "main")


def test_a_base_rebased_onto_its_origin_stops_no_open_phase():
    """Every commit of it is another by then, and none was taken out."""
    with door(conf()) as d:
        stands(d)
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")
        assert d.runs([ASKS], at="phases") == 4 and not d.r.script


def test_a_history_rewritten_over_a_kill_is_seen_as_over_any_stop():
    """The driver had taken nothing down, so nobody saw it: the merge of the phase
    under way put the text back in the base, and the docs were handed the old
    commits. Where the run last had the base in hand stands in for it, which is
    behind the rebase where the phase's start took a moved origin."""
    for role, moved in (("code-writer", False), ("code-writer", True),
                        ("code-reviewer", False)):
        with the_run() as d:
            leaks(d)
            writes = role == "code-writer"
            if writes:
                append_phase("2", "The rest of it")(d.r)
            if moved:
                pushed(d.app_far, "src/theirs.py", "x = 1\n")
            at = "phases" if writes else "review"
            assert d.runs([at_work(role, killed=True)], at=at) == 130
            assert "stood" not in load_state(d.slice_dir)
            sh(d.app, "checkout", "-q", "main")
            take_out(d)
            if writes:
                for _ in range(2):
                    assert resumed(d) == 3
                    bail = json.loads((d.slice_dir / "bailout.json").read_text())
                    assert (bail["reason"], bail["phase"]) == ("blocked", "2")
                [said] = re.findall(r"`git (rebase [^`]+)`", bail["details"])
                sh(d.app, *said.split())
            assert resumed(d, [*([(*V["exec_done"], lambda loop, d=d:
                                   local_commit(d.app, "src/rest.py"))]
                                 if writes else []),
                               V["review_signoff"], V["doc_done"],
                               V["test_clean"]]) == 0 and not d.r.script
            assert d.out(d.app)
            assert PRIVATE not in sh(d.app, "log", "-p", "origin/main")
            text = "".join(path.read_text() for path in
                           (d.slice_dir / "doc_phase").glob("*.diff"))
            assert "ONE = 1" in text and PRIVATE not in text


def tidies(loop):
    """A session behind the last phase, two commits on what it works on, and the
    text in the first."""
    write(loop.repo_root, "src/tidy.py", f"{PRIVATE}\n")
    sh(loop.repo_root, "commit", "-qm", "B1: tidied")
    write(loop.repo_root, "src/more.py", "TWO = 2\n")
    sh(loop.repo_root, "commit", "-qm", "B2: more of it")
    loop.sweep_reds.clear()


def tidied(d, by, script=(), **kw):
    """The run from its full test run on, `by` the wrap-up or a test-fixer, whose
    commits `tidies` makes, killed in `script` or in `prep`."""
    plant_waiting(d.slice_dir)
    first = [] if by == "wrap-up" else [fixer("clean", "in_slice", tidies)]
    kw |= {"sweep_reds": set(), "wrap_ups": [
        ({"outcome": "done", "summary": "tidied"}, tidies)]} if not first else {}
    assert stopped_at(d, "sweep", [*first, *script], **kw) == 130
    assert "stood" not in load_state(d.slice_dir)
    assert real_log(d.app, "main")[:2] == ["B2: more of it", "B1: tidied"]
    sh(d.app, "checkout", "-q", "main")


def test_so_is_what_came_into_the_base_behind_the_last_phase():
    """What the wrap-up or a test-fixer had committed was taken off the base, the
    driver killed while the docs were written: their branch brought it back, and the
    push took it out. The run went by where the last phase had left the base."""
    def page(loop):
        write(loop.repo_root, "docs/app.md", "how it works\n")
        sh(loop.repo_root, "commit", "-qm", "docs: the page")

    def stops_until_taken_along():
        for _ in range(2):              # the first time nothing is done about it
            assert resumed(d) == 3, by
            bail = json.loads((d.slice_dir / "bailout.json").read_text())
            assert "phase/074-docs, cut from it before" in bail["details"]
        [said] = re.findall(r"`git (rebase [^`]+)`", bail["details"])
        sh(d.app, *said.split())

    for by in ("wrap-up", "test-fixer"):
        with the_run() as d:
            tidied(d, by, [at_work("doc-writer", page, killed=True)])
            seen = load_state(d.slice_dir)["base_seen"][str(d.app)]
            sh(d.app, "rebase", "-q", "--onto", "main~2", "main~1", "main")
            stops_until_taken_along()
            # killed once more, and what the rewrite made of the second goes too
            assert resumed(d, [at_work("doc-writer", killed=True)]) == 130
            sh(d.app, "checkout", "-q", "main")
            sh(d.app, "reset", "-q", "--hard", "main~1")
            stops_until_taken_along()
            assert resumed(d, [V["doc_done"], V["test_clean"]]) == 0 \
                and not d.r.script
            assert real_log(d.app, "origin/main") == [
                "docs: the page", "local: src/slice.py", "init"]
            # what no session reported is told by where the last phase left it
            assert load_state(d.slice_dir)["base_seen"][str(d.app)] == seen


def test_the_docs_are_not_handed_what_was_taken_out_before_they_began():
    """The driver was killed between the wrap-up's landing and the docs."""
    with the_run() as d:
        tidied(d, "wrap-up", prep=cut("_leave_doc_branch", killed=True))
        sh(d.app, "rebase", "-q", "--onto", "main~2", "main~1", "main")
        assert resumed(d, [V["doc_done"], V["test_clean"]]) == 0
        text = "".join(path.read_text() for path in
                       (d.slice_dir / "doc_phase").glob("*.diff"))
        assert "TWO = 2" in text and PRIVATE not in text


def test_a_phases_landing_is_where_a_kill_right_behind_it_is_held_against():
    """Before the run comes to the next step, which can be a session's: the split
    of what the slice grew."""
    with the_run() as d:
        append_phase("2", "The rest of it")(d.r)
        assert d.runs([(*V["exec_done"], lambda loop: local_commit(
            d.app, "src/rest.py"))], at="phases",
            prep=cut("_split_step", killed=True)) == 130
        assert load_state(d.slice_dir)["base_left"][str(d.app)] \
            == d.head(d.app, "main")


def test_the_drivers_own_rebase_before_a_kill_is_no_rewrite():
    """The base is not what the run last saw, and nobody took anything off it. The
    record stands: a range that holds origin's commits would go off it, and an open
    phase would stop the run. Where an older plugin ran it, the state has the base
    of before that rebase alone."""
    for older in (False, True):
        with the_run() as d:
            leaks(d)
            landed = d.r.state["phases"]["1"]["landed"]
            landed["origin"] = d.start[d.app]
            append_phase("2", "The rest of it")(d.r)
            was = d.head(d.app)
            pushed(d.app_far, "src/theirs.py", "x = 1\n")
            assert d.runs([at_work("code-writer", killed=True)],
                          at="phases") == 130
            state = load_state(d.slice_dir)
            assert state["base_seen"][str(d.app)] == ["main", was]
            assert state["base_left"][str(d.app)] == d.head(d.app, "main") != was
            assert state["phases"]["2"]["origin_taken"]
            if older:
                del state["base_left"]
                (d.slice_dir / "state.json").write_text(json.dumps(state))
            assert resumed(d, [(*V["exec_done"], lambda loop, d=d: local_commit(
                d.app, "src/rest.py")), V["review_signoff"], V["doc_done"],
                V["test_clean"]]) == 0 and not d.r.script
            assert load_state(d.slice_dir)["phases"]["1"]["landed"] == landed
            assert not logged(d, "[rewrite]")


def test_a_picture_replaced_in_its_commit_is_a_rewrite_and_a_rebased_one_is_not():
    """Git says of either picture that it differs, and no more."""
    with door(conf()) as d:
        picture = d.app / "shot.png"
        picture.write_bytes(b"\0a name")
        sh(d.app, "add", "shot.png")
        sh(d.app, "commit", "-qm", "The picture")
        was = history_rewrite.heads(d.r)
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")
        assert history_rewrite.happened(d.r, was) == []
        picture.write_bytes(b"\0no name")
        sh(d.app, "commit", "-q", "-a", "--amend", "--no-edit")
        assert history_rewrite.happened(d.r, was) == [d.app]


def test_a_never_print_path_is_held_out_though_its_phases_range_is_gone():
    """A later phase touched the file too, and the docs were handed what it has
    (blocking 3 of the review of the driver's fixes)."""
    with door(conf()) as d:
        plan = d.slice_dir / "plan.md"
        plan.write_text(plan.read_text().replace(
            f"Target: {PROJECT}\n",
            f"Target: {PROJECT}\nNever print: conf/keys.env\n"))
        leaks(d)
        append_phase("2", "The keys")(d.r)
        was, gone = d.head(d.app), d.head(d.app, "main~1")
        write(d.app, "conf/keys.env", f"{PRIVATE}\n")
        write(d.app, "src/keys.py", "THREE = 3\n")
        sh(d.app, "commit", "-qm", "The keys")
        d.r.state["phases"]["2"] = {
            "status": "merged", "target": PROJECT, "landed": {
                "root": str(d.app), "base": was, "head": d.head(d.app)}}
        stood = history_rewrite.heads(d.r)
        sh(d.app, "rebase", "-q", "--onto", f"{gone}~1", gone)
        history_rewrite.follow(d.r, stood)
        assert "landed" not in d.r.state["phases"]["1"]
        text = handed(d, d.r)
        assert "THREE = 3" in text and PRIVATE not in text


def test_a_commit_that_git_cannot_read_ends_no_resume():
    """A session named one that never was, or cleared what the old commits
    carried out of the clone with them: each resume stopped on git's error. The
    first keeps its row in the diff files, and where the range is off the record
    the commits that took its place are on it."""
    for pruned in (False, True):
        with door(conf()) as d:
            leaks(d)
            gone = d.head(d.app)
            d.r.state["phases"]["1"]["outside_commits"] = [
                {"repo": str(d.app), "sha": "f" * 40},
                {"repo": str(d.app), "sha": ["a", "list"]}]
            was = history_rewrite.heads(d.r)
            take_out(d)
            if pruned:
                sh(d.app, "reflog", "expire", "--expire=now", "--all")
                sh(d.app, "gc", "-q", "--prune=now")
                assert not d.r.git_ok("cat-file", "-e", gone, root=d.app)
            assert history_rewrite.happened(d.r, was) == [d.app]
            history_rewrite.follow(d.r, was)
            phase = d.r.state["phases"]["1"]
            assert [made["sha"] for made in phase["outside_commits"]] == [
                "f" * 40, ["a", "list"],
                *(sh(d.app, "rev-parse", "main~1", "main").split()
                  if pruned else ())]
            assert ("landed" in phase) is not pruned


def test_a_range_that_is_on_origin_by_now_is_found_too():
    """The driver had rebased it since it landed, and it was pushed. A take-out in
    a later round put it off the record, though nobody had touched it."""
    with door(conf()) as d:
        leaks(d)
        pushed(d.app_far, "src/theirs.py", "x = 1\n")
        sh(d.app, "pull", "-q", "--rebase", "origin", "main")
        sh(d.app, "push", "-q", "origin", "main")
        local_commit(d.app, "src/late.py")
        was, out = history_rewrite.heads(d.r), d.head(d.app, "origin/main")
        sh(d.app, "commit", "-q", "--amend", "-m", "said another way")
        history_rewrite.follow(d.r, was)
        assert d.r.state["phases"]["1"]["landed"]["head"] == out


def test_a_shared_repo_keeps_its_record():
    with door(conf()) as d:
        leaks(d)
        d.r._is_shared = lambda root: Path(root) == d.app
        landed = dict(d.r.state["phases"]["1"]["landed"])
        was = history_rewrite.heads(d.r)
        take_out(d)
        history_rewrite.follow(d.r, was)
        assert d.r.state["phases"]["1"]["landed"] == landed


def test_the_stop_itself_offers_to_take_a_critical_out():
    """No other option of it keeps the text out of the history: a fix phase
    leaves the commit that has it, which then goes out."""
    with door(conf()) as x:
        [ask] = asks.load(asked(x, LEAK)["document"])["entries"]
        assert "Take it out" in [option["label"] for option in ask["options"]]


def test_a_range_behind_the_rewritten_commit_starts_on_the_new_one():
    """The docs are handed the difference from where a phase's range starts: from
    the old commit it has the private text, as a line taken out."""
    with door(conf()) as x:
        leaks(x)
        phases, last = x.r.state["phases"], x.head(x.app)
        phases["1"]["landed"]["head"] = first = x.head(x.app, "main~1")
        phases["2"] = {"status": "merged", "target": PROJECT, "landed": {
            "root": str(x.app), "base": first, "head": last}}
        was = history_rewrite.heads(x.r)
        take_out(x)
        history_rewrite.follow(x.r, was)
        x.r._write_doc_diffs({"run": 1, "phases": ["1", "2"], "rounds": 0,
                              "commits": [], "earlier": []})
        said = "".join(path.read_text() for path in
                       (x.slice_dir / "doc_phase").glob("*.diff"))
        assert "TWO = 2" in said and PRIVATE not in said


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
