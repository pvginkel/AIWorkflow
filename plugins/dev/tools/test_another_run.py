#!/usr/bin/env python3
"""Tests for another_run — what another run left on a base that this one is
about to push, asked of a person before it goes out — and for the row that each
run has beside its repos (check_table.py), by which that is known. Over
Delivery's own world (testkit_delivery.py), in real git, each repo with a bare
origin; no session and none of a project's commands runs.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_another_run.py` or via pytest.
"""

import contextlib
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import another_run  # noqa: E402
import check_table  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_check_table import HOLD, WAITING, answers, beside, checks, delivers, document, makes  # noqa: E402
from testkit_delivery import SCAN, conf, door, logged, quiet  # noqa: E402
from testkit_fixes_delivery import labels  # noqa: E402
from testkit_git import local_commit, sh  # noqa: E402
from testkit_loop import V  # noqa: E402
from testkit_slice import append_phase  # noqa: E402

PLAIN = conf()                      # no check before a push
READ = conf(app=("before", "follow"))
LET, KEEP = another_run.LET, another_run.KEEP


def rows(root):
    """The file beside `root`: {a run's slice: its row}."""
    path = root / WAITING
    return {name.split()[0]: row for name, row in json.loads(
        path.read_text()).items()} if path.exists() else {}


def stopped(d, reason="review_question"):
    """The run of `d` stopped for `reason`, its phase's commit on App's base."""
    d.r.state["bailouts"].append({"reason": reason, "question": True})
    d.r.state["exit"] = {"code": 4}
    d.r._stand()
    d.r._save_state()


def next_slice(d, root=None):
    """The next slice in the same checkouts, with a commit of its own in
    `root`."""
    two = beside(d)
    two.r.state.update(bailouts=[], exit=None)
    makes(two, "1", root or d.app)
    return two


def asks(two):
    """The next slice stops before anything goes out: its one ask."""
    [ask] = two.stops("another_run").asks
    assert not two.out(two.app) and not two.r.did
    return ask


# -- the question ----------------------------------------------------------------

def test_what_a_stopped_run_left_goes_out_on_a_persons_word_alone():
    """Slice 074 stood at a finding of its review, and 075's push of the same
    base took that commit out, with exit 0 and no word of it (L3 of the last
    review). It is asked whether or not the project names a check."""
    for config, reason, said in (
            (PLAIN, "review_question", "a finding of its slice review"),
            (READ, "owed_hold", "owed before its push"),
            (PLAIN, "operator_question", "a question to you"),
            (PLAIN, "blocked", "`blocked`")):
        with door(config, ahead=("App",)) as d:
            stopped(d, reason)
            two = next_slice(d)
            ask = asks(two)
            assert labels(ask) == [KEEP, LET] and ask["recommend"] == KEEP
            assert "slice 074" in ask["headline"], ask["headline"]
            assert "taking slice 074 up first" in ask["body"]
            assert said in ask["body"], ask["body"]
            assert "- App: local: src/slice.py" in ask["body"], ask["body"]
            assert "another.py" not in ask["body"], "its own"
            # Pilot's answer opens nothing, and the next stop says why
            answers(document(two), LET, by=None)
            two.again()
            assert "because Pilot answered it" in asks(two)["body"]
            answers(document(two), KEEP)
            two.again()
            asks(two)
            answers(document(two), LET)
            two.again()
            delivers(two)
            assert two.out(two.app)
            assert logged(two, "what the run 074_test_slice left goes out")


def test_once_they_are_gone_or_that_run_is_over_nothing_is_asked():
    """The resume looks again."""
    def over(d):
        d.r.state["run_phase"] = "done"
        d.r._save_state()

    def closed(d):
        over(d)
        home = d.slice_dir.parent / "completed"
        home.mkdir()
        d.slice_dir.rename(home / d.slice_dir.name)

    for does in (over, closed,
                 lambda d: sh(d.app, "push", "-q", "origin", "main~1:main"),
                 lambda d: sh(d.app, "rebase", "-q", "--onto", "origin/main",
                              "main~1")):
        with door(PLAIN, ahead=("App",)) as d:
            stopped(d)
            two = next_slice(d)
            asks(two)
            does(d)
            two.again()
            delivers(two)
            assert two.out(two.app)


def test_a_repo_that_the_plan_of_a_slice_that_is_over_holds_is_asked_about():
    with door(PLAIN, ahead=("App",), plan=HOLD) as d:
        d.r._stand()
        d.r.state["run_phase"] = "done"
        d.r._save_state()
        d.r._stand()
        two = next_slice(d)
        path = two.slice_dir / "plan.md"
        path.write_text(path.read_text().replace(HOLD, ""))
        ask = asks(two)
        assert "Slice 074 is over, and its plan holds that push" in ask["body"]
        assert "waits for a word" in ask["body"] and ask["recommend"] == KEEP


def test_what_a_run_with_no_record_left_is_asked_about_too():
    """Its state was deleted: nobody can say that it was settled, and nobody can
    take it up."""
    with door(PLAIN, ahead=("App",)) as d:
        stopped(d)
        two = next_slice(d)
        (d.slice_dir / "state.json").unlink()
        ask = asks(two)
        assert "its run is on record no more" in ask["body"]
        assert ask["recommend"] == KEEP


def test_the_answer_holds_for_the_commits_it_was_given_on():
    with door(PLAIN, ahead=("App",)) as d:
        stopped(d)
        two = next_slice(d)
        asks(two)
        answers(document(two), LET)
        d.merges("2", d.app, "src/more.py")
        d.r._stand()
        two.again()
        ask = asks(two)
        assert "local: src/more.py" in ask["body"]
        assert "local: src/slice.py" not in ask["body"], "it was let out"


def test_what_a_person_committed_by_hand_goes_out_as_before():
    """Over the other run's stop, and before it began."""
    with door(PLAIN, ahead=()) as d:
        stopped(d)
        local_commit(d.app, "src/by_hand.py")
        two = next_slice(d)
        delivers(two)
        assert two.out(two.app)


def test_of_two_stopped_slices_the_second_is_told_to_let_the_firsts_out():
    """Each holds the other's commits, and a stop with no way out would lock
    both."""
    with door(PLAIN, ahead=("App",)) as d:
        stopped(d)
        two = next_slice(d)
        asks(two)
        d.again()
        ask = asks(d)
        assert ask["recommend"] == LET
        assert "each waits for the other" in ask["body"]
        assert "slice 075" in ask["headline"]
        answers(document(d), LET)
        d.again()
        delivers(d)
        assert d.out(d.app)
        two.again()
        delivers(two)               # what is out needs no word


def test_it_comes_before_a_session_pushes_too():
    with door(PLAIN, ahead=("App",),
              plan="## Push order\n\n- by hand — the stage's first deploy") as d:
        stopped(d)
        asks(next_slice(d))


def test_a_repo_that_sessions_share_is_not_asked_about():
    """Others' commits stand there the whole time. That the fixes pass asks
    nothing either is in test_check_table.py, where another run's commit waits
    on the base that its fixes stand beside."""
    with door(PLAIN, ahead=("App",)) as d:
        stopped(d)
        two = next_slice(d)
        two.r._is_shared = lambda root: True
        another_run.hold(two.r, [(two.app, "main")])


# -- the row ---------------------------------------------------------------------

def test_a_row_stands_from_a_runs_start_until_it_is_over():
    """It was written as a step landed something, and while that waited: what a
    session committed behind the last step had none, and a run's stayed where
    the acceptance session had pushed all of it (L4 of the last review)."""
    with door(READ, ahead=()) as d:
        assert d.runs([("test-agent", {"outcome": "blocked", "summary": "x"},
                        lambda loop: local_commit(d.app, "src/late.py"))],
                      at="acceptance") == 3
        [row] = rows(d.app).values()
        assert row == {"slice": str(d.slice_dir), "checks": [SCAN],
                       "commits": []}, "on no record: its verdict named none"
        assert d.runs([V["test_clean"]], commands={SCAN: [0]}) == 0
        assert not rows(d.app) and not rows(d.deploy)


def test_a_commit_of_a_session_that_the_run_stopped_behind_is_in_the_row():
    with door(READ, ahead=()) as d:
        def commits(loop):
            made.append(local_commit(d.app, "src/late.py"))
            verdict["commits"] = [{"repo": str(d.app), "sha": made[0]}]

        made, verdict = [], {"outcome": "blocked", "summary": "x"}
        assert d.runs([("test-agent", verdict, commits)], at="acceptance") == 3
        assert rows(d.app)["074_test_slice"]["commits"] == made
        two = next_slice(d)
        two.r.state["delivery"]["table_at"] = d.head(d.app)
        asks(two)


def test_a_halt_behind_a_session_has_its_commit_in_the_row_too():
    with door(PLAIN, ahead=()) as d:
        d.r._stand()
        d.r._looked = True
        made = local_commit(d.app, "src/late.py")
        d.r.state["base_dispatches"] = [{
            "role": "test-agent", "round": 1, "outcome": "clean",
            "repo": str(d.app), "commits": [{"repo": str(d.app), "sha": made}]}]
        with contextlib.suppress(SystemExit):
            quiet(lambda: d.r._halt(Halted("before the next step")))
        assert rows(d.app)["074_test_slice"]["commits"] == [made]


def test_a_kill_behind_a_merge_leaves_the_merged_commits_in_the_row():
    with door(PLAIN, ahead=()) as d:
        base = d.head(d.app)
        sh(d.app, "checkout", "-q", "-b", "phase/074-P2")
        made = local_commit(d.app, "src/two.py")
        d.r.state["phases"]["2"] = ps = {"status": "in_progress"}
        d.r._about_to_land(ps, d.app, base, made, None)
        sh(d.app, "checkout", "-q", "main")
        sh(d.app, "merge", "-q", "--ff-only", "phase/074-P2")
        # killed here: the state says that the phase is under way
        assert rows(d.app)["074_test_slice"]["commits"] == [made]
        asks(next_slice(d))


def test_what_a_session_that_was_cut_short_left_is_read_by_that_runs_checks():
    """Nobody can say what it committed, so any commit that no session of the
    next run reported is held against the other's checks."""
    for cut, ran in ((True, [f"{SCAN} App"]), (False, [])):
        with door(READ, ahead=()) as d:
            d.r.state["in_flight"] = {"role": "test-agent"} if cut else None
            d.r._stand()
            d.r._save_state()
            two = beside(d)
            two.r.state["in_flight"] = None
            local_commit(d.app, "src/cut_short.py")
            makes(two, "1", d.app)
            # what the next slice goes by names no check any more
            path = d.app / ".aiworkflowrc"
            two.r.state.setdefault("delivery", {
                "gate_runs": 0, "gates": {}, "unsettled": {}, "rounds": []})
            path.write_text(PLAIN)
            sh(d.app, "commit", "-qam", "the table")
            makes(two, "2", d.app, "src/two.py")
            two.r.state["delivery"]["table_at"] = d.head(d.app)
            assert [f"{cmd} App" for cmd in check_table.before(
                two.r, d.app)] == ran, cut


def test_a_run_that_an_older_plugin_began_has_its_row_as_it_is_taken_up():
    """Released plugins wrote none. A slice halted in its coding stands with its
    merged phases on the base, and goes on."""
    with door(PLAIN, ahead=("App",)) as d:
        assert not rows(d.app)
        d.r.state.pop("delivery", None)
        append_phase("2", "More")(d.r)
        assert d.runs([("code-writer", {"outcome": "question", "summary": "?"})],
                      at="phases") == 4
        assert rows(d.app)["074_test_slice"]["commits"] == [d.head(d.app)]
        assert "a question to you" in asks(next_slice(d))["body"]


def test_a_commit_that_this_run_only_found_is_still_the_other_runs():
    """075's phase merged behind 074's commit, which went on 075's record as one
    that no verdict names, and 074's row went with it (L4)."""
    with door(READ, ahead=("App",)) as d:
        stopped(d, "delivery_hold")
        two = next_slice(d)
        two.r.state["phases"]["1"]["outside_commits"] = [
            {"repo": str(d.app), "sha": d.head(d.app, "main~1"),
             "unreported": True}]
        two.r._stand()
        assert set(rows(d.app)) == {"074_test_slice", "075_another_slice"}
        assert rows(d.app)["075_another_slice"]["commits"] == [d.head(d.app)]
        asks(two)
        answers(document(two), LET)
        two.again(commands={SCAN: [1]})
        two.stops("delivery_hold")
        assert checks(two.r) == [f"{SCAN} App"]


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
