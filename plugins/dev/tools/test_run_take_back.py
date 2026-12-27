"""Tests for run_take_back.py: what a left-out wrap-up, or a stopped one that starts over, wrote in
the store and in the criteria, and what others wrote there meanwhile.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_take_back.py` or via pytest.
"""

import contextlib
import io
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_entry  # noqa: E402
import close_out_store  # noqa: E402
import close_out_wrap_up  # noqa: E402
import take_back  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import plain_git, real_log, sh  # noqa: E402
from testkit_loop import WEEKLY_LIMIT_TEXT, RealGitLoop, V, run_to_exit  # noqa: E402
from testkit_script import coded, committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    append_phase,
    entry_of_store,
    load_state,
    tail_world,
    write_criteria,
)
from testkit_wrap_up import (  # noqa: E402
    WRAP_DONE,
    criterion,
    left_out_event,
    wording,
    words,
    wraps_up,
)


def test_what_was_written_over_a_wrap_ups_stop_stays_when_it_starts_over():
    """The operator adds a phase with its criterion, enters an entry, strikes
    one and notes on another while the run stands stopped in the wrap-up, by a
    limit or an interrupt. The resume takes back what the wrap-up wrote, its
    rewording and its strike, and nothing of theirs: the phase is ruled on its
    criterion. A criterion they reworded after the session is as they left it,
    and the log names the commit that holds what the other replaced."""
    for ends in ("limit", "interrupt"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            for headline in ("struck by hand", "noted by hand"):
                close_out_store.append_entry(slice_dir, "Bugs", headline, "body",
                                             consequence="c", provenance="read P1")
            sh(specs, "add", "-A")
            sh(specs, "commit", "-qm", "the criteria")

            def wrote(loop, slice_dir=slice_dir, ends=ends):
                words(slice_dir, "V02", "The chart is 2.")
                close_out_wrap_up.leave_entry(slice_dir, "B3", "wrap-up", "looked at it")
                close_out_store.append_entry(slice_dir, "Bugs", "the wrap-up's own",
                                             "b", consequence="c", by="wrap-up")
                if ends == "interrupt":
                    raise KeyboardInterrupt

            _, session = wraps_up(repo, sib, wrote)
            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[(WEEKLY_LIMIT_TEXT if ends == "limit"
                                       else WRAP_DONE, session)])
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(r) == (7 if ends == "limit" else 130)
            assert load_state(slice_dir)["run_phase"] == "wrap-up"
            assert list(load_state(slice_dir)["wrap_up"]["reworded"]) == [
                "V01", "V02"]
            assert wording(slice_dir)["V01"] == "The page says 6."

            append_phase("3", "Added over the stop")(r)
            words(slice_dir, "V04", "The gap is closed.")
            words(slice_dir, "V02", "The chart is 7.")
            words(slice_dir, "V03", "The door is open.")
            sh(specs, "commit", "-qam", "plan: P3 and V04")
            close_out_edits.strike_entry(slice_dir, "B2", "not worth it")
            close_out_edits.add_note(slice_dir, "B3", "the operator", "seen on dev")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c", provenance="witnessed")
            theirs = {"V01": "The page says 5.", "V02": "The chart is 7.",
                      "V03": "The door is open.", "V04": "The gap is closed."}

            def finds(loop, slice_dir=slice_dir, theirs=theirs):
                assert wording(slice_dir) == theirs
                assert close_out_store.live_ids(slice_dir) == {"B1", "B3", "B5", "E1"}
                assert "had left in repo and Sibling as it was cut short" in \
                    entry_of_store(slice_dir, "E1")["headline"]
                assert entry_of_store(slice_dir, "B2")["strike"]["reason"] \
                    == "not worth it"
                b3 = entry_of_store(slice_dir, "B3")
                assert not b3["wrap_up"]
                assert [n["text"] for n in b3["notes"]] == [["seen on dev"]]
                assert entry_of_store(slice_dir, "B5")["headline"] \
                    == "entered by hand"

            r2 = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "gap.py", "gap = 0\n",
                                                "P3: the gap", finds)),
                V["review_signoff"], V["doc_done"],
                (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo,
                wrap_ups=[wraps_up(repo, sib)])
            assert run_to_exit(r2) == 0 and not r2.script
            ruled_on = json.loads((slice_dir / "verification.json").read_text())
            assert {i["id"]: i["verdict"] for i in ruled_on["items"]} \
                == dict.fromkeys(theirs, "pass")
            [line] = [line for line in (slice_dir / "log.txt").read_text()
                      .splitlines() if "is worded as it was before" in line]
            assert "criterion V01 " in line
            held = sh(specs, "show", f"{line.split()[-1]}:./"
                      + str((slice_dir / 'verification.json').relative_to(specs)))
            assert "The page says 6." in held and "The gap is closed." in held


def left_nothing_on_record(slice_dir):
    """The state as a driver killed with the wrap-up's session leaves it."""
    state = load_state(slice_dir)
    for key in ("reworded", "added", "removed"):
        del state["wrap_up"][key]
    (slice_dir / "state.json").write_text(json.dumps(state))


def criteria_event(slice_dir):
    return [e for e in json.loads((slice_dir / "close-out.json").read_text())[
        "entries"] if e["headline"].startswith("Acceptance criteria went back")]


def test_a_criterion_changed_over_a_drivers_death_goes_back_with_its_commit():
    """The driver died with the wrap-up's session, so nothing on record says
    what the session left: each criterion worded otherwise goes back, the log
    names it, and the commit it names holds the words."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        words(slice_dir, "V01", "The page says 7.")
        seen = []
        r2 = RealGitLoop(slice_dir, [
            V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: (
                seen.append(criterion(slice_dir))))])
        assert run_to_exit(r2) == 0
        assert seen == ["The page says 5."]
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 7." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_what_went_back_over_a_drivers_death_is_an_event_with_both_wordings():
    """The slice is ruled on words the operator had replaced, and only the log
    said so (review of W3's fixes, advisory 15). One they took out comes back
    too, and one that came stays, since nothing says whose it is. A stop with
    the session's end on record enters nothing: it tells theirs apart."""
    for killed in (True, False):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            write_criteria(slice_dir, {"description": "The page says 5."},
                           {"description": "The chart is 1."},
                           {"description": "The door is shut."})
            sh(specs, "commit", "-qam", "the criteria")

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            if killed:
                left_nothing_on_record(slice_dir)
            words(slice_dir, "V02", "The chart is 7.\nFor good.")
            words(slice_dir, "V04", "The gap is closed.")
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [i for i in data["items"] if i["id"] != "V03"]
            path.write_text(json.dumps(data))
            seen = []
            r2 = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(
                    WRAP_DONE, lambda loop, seen=seen, slice_dir=slice_dir:
                    seen.append(wording(slice_dir)))])
            assert run_to_exit(r2) == 0
            if not killed:
                assert seen == [{"V01": "The page says 5.",
                                 "V02": "The chart is 7.\nFor good.",
                                 "V04": "The gap is closed."}]
                assert criteria_event(slice_dir) == []
                continue
            assert seen == [{
                "V01": "The page says 5.", "V02": "The chart is 1.",
                "V03": "The door is shut.", "V04": "The gap is closed."}]
            [event] = criteria_event(slice_dir)
            assert event["headline"].endswith(": V01, V02 and V03")
            body = "\n".join(event["body"])
            assert ("**V02** read:\n\n> The chart is 7.\n> For good.\n\nand "
                    "reads again:\n\n> The chart is 1.") in body
            assert ("**V03** was gone, and reads again:\n\n> The door is "
                    "shut.") in body
            sha = re.search(r"spec repo's `([0-9a-f]{12})`", body).group(1)
            assert "The chart is 7." in sh(
                specs, "show", f"{sha}:./{path.relative_to(specs)}")
            log = (slice_dir / "log.txt").read_text()
            assert ("criterion V04 came since the wrap-up began, and nothing "
                    "says who added it: it stays") in log
            assert "criterion V03 is there again as it was before" in log


def test_a_kill_between_that_event_and_the_criteria_leaves_one_event():
    """It is entered first, so that no change goes unsaid, and once."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)

        def killed(loop):
            raise KeyboardInterrupt

        r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                        wrap_ups=[wraps_up(repo, sib, killed)])
        assert run_to_exit(r) == 130
        left_nothing_on_record(slice_dir)
        with patched(take_back, take_criteria=lambda *a: killed(r)):
            assert run_to_exit(RealGitLoop(slice_dir, [], resume=True,
                                           repo_root=repo)) == 130
        assert criterion(slice_dir) == "The page says 6."
        assert len(criteria_event(slice_dir)) == 1
        assert run_to_exit(RealGitLoop(
            slice_dir, [V["doc_done"],
                        (*V["test_clean"], pushes_the_slice(repo, sib))],
            resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])) == 0
        assert criterion(slice_dir) == "The page says 5."
        assert len(criteria_event(slice_dir)) == 1


def test_a_file_a_hand_edit_broke_over_a_wrap_ups_stop_stops_the_resume():
    """One comma too many, and what was written there over the stop was put
    away under the file as it stood before (review of W3's fixes, advisory
    16). Put right, the resume takes back the wrap-up's and nothing else. One
    that ran to its end and left a file broken is taken back as ever."""
    for name in ("close-out.json", "verification.json"):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)

            def stops(loop):
                raise KeyboardInterrupt

            r = RealGitLoop(slice_dir, coded(repo, sib), repo_root=repo,
                            wrap_ups=[wraps_up(repo, sib, stops)])
            assert run_to_exit(r) == 130
            words(slice_dir, "V02", "The gap is closed.")
            close_out_store.append_entry(slice_dir, "Bugs", "entered by hand", "b",
                                         consequence="c")
            path = slice_dir / name
            good = path.read_text()
            broken = good[:good.rindex("]")] + "," + good[good.rindex("]"):]
            path.write_text(broken)
            sh(specs, "commit", "-qam", "by hand")
            with contextlib.redirect_stderr(io.StringIO()):
                assert run_to_exit(RealGitLoop(
                    slice_dir, [], resume=True, repo_root=repo)) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert bail["details"].startswith(
                f"{path} is not valid JSON: "), bail["details"]
            assert path.read_text() == broken
            path.write_text(good)
            r = RealGitLoop(slice_dir, [
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                resume=True, repo_root=repo, wrap_ups=[(WRAP_DONE,)])
            assert run_to_exit(r) == 0
            assert wording(slice_dir) == {"V01": "The page says 5.",
                                          "V02": "The gap is closed."}
            assert entry_of_store(slice_dir, "B2")["headline"] \
                == "entered by hand"
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            slice_dir / "verification.json").write_text("{"))
        assert given == {"V01": "The page says 5."}


def test_a_criterion_a_left_out_wrap_up_added_goes_and_one_it_took_out_is_back():
    """Neither did, and no line said so."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)

        def splits(loop):
            path = slice_dir / "verification.json"
            data = json.loads(path.read_text())
            data["items"] = [{**data["items"][0], "id": vid}
                             for vid in ("V02", "V03")]
            path.write_text(json.dumps(data))

        _, given = left_out_for_a_red(slice_dir, repo, sib, splits)
        assert given == {"V01": "The page says 5."}
        log = (slice_dir / "log.txt").read_text()
        assert ("criterion V01 is there again as it was before the wrap-up; "
                "the file without it is in ") in log
        for vid in ("V02", "V03"):
            assert (f"criterion {vid}, which the wrap-up added, is taken out; "
                    "it is in ") in log


def left_out_for_a_red(slice_dir, repo, sib, *also, before=None):
    """The world's run to its end with the wrap-up left out for a red of its
    own, `before` a step's effect ahead of it and `also` the rest of its
    session; the loop, and the criteria as the hold found them."""
    given = []
    script = coded(repo, sib)
    if before:
        script[2] = (*V["review_signoff"], before)
    r = RealGitLoop(slice_dir, [
        *script, V["doc_done"],
        (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
        wrap_ups=[wraps_up(repo, sib, *also)], doc_gates=[False, False])
    r._owed_hold = lambda: given.append(wording(slice_dir))
    assert run_to_exit(r) == 0
    assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
    return r, given[0]


def test_a_criterion_not_committed_before_the_wrap_up_goes_back_to_its_words():
    """They are committed with the store before the dispatch, so that what a
    left-out wrap-up reworded goes back to them and not to the last commit."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, _ = tail_world(tmp)
        _, given = left_out_for_a_red(
            slice_dir, repo, sib, lambda loop: words(slice_dir, "V01", "Else."),
            before=lambda loop: words(slice_dir, "V01", "The page says 4."))
        assert given == {"V01": "The page says 4."}


def test_what_a_left_out_wrap_up_reworded_is_in_the_history():
    """Also where its session never committed it."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        _, given = left_out_for_a_red(slice_dir, repo, sib)
        assert given == {"V01": "The page says 5."}
        [line] = [line for line in (slice_dir / "log.txt").read_text()
                  .splitlines() if "criterion V01 is worded" in line]
        assert "The page says 6." in sh(
            specs, "show", f"{line.split()[-1]}:./"
            + str((slice_dir / "verification.json").relative_to(specs)))


def test_a_wrap_up_is_taken_back_where_there_were_no_criteria():
    """The store goes back, and no verification.json is made of nothing."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        path = slice_dir / "verification.json"

        def gone(loop):
            path.unlink()
            sh(specs, "commit", "-qam", "no criteria")

        there = []
        r = RealGitLoop(slice_dir, [
            *coded(repo, sib)[:2], (*V["review_signoff"], gone), V["doc_done"],
            (*V["test_clean"], lambda loop: (
                write_criteria(slice_dir, {}),
                pushes_the_slice(repo, sib)(loop)))],
            repo_root=repo, doc_gates=[False, False], wrap_ups=[(
                WRAP_DONE, committing_in(
                    repo, "app.py", "app = 3\n", "B1: the page",
                    lambda loop: close_out_edits.strike_entry(
                        slice_dir, "B1", "fixed", by="wrap-up")))])
        r._owed_hold = lambda: there.append(
            (path.exists(), close_out_store.live_ids(slice_dir)))
        assert run_to_exit(r) == 0
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "left_out"
        [(exists, live)] = there
        assert not exists and "B1" in live
        [event] = left_out_event(slice_dir)
        assert event["left_out"], "nothing failed on the way"


def test_a_left_out_wrap_up_gives_back_the_criteria_and_what_it_reconciled():
    """The criterion it reworded stands as it was worded, in the spec repo's
    commit too, and an entry it struck without being given it is live again,
    with a note of what it did."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        close_out_store.append_entry(slice_dir, "Notable events", "a stop", "body",
                                     consequence="none", provenance="witnessed")

        def reconciles(loop):
            close_out_edits.strike_entry(slice_dir, "E1", "resolved", by="wrap-up")

        r = RealGitLoop(slice_dir, [
            *coded(repo, sib), V["doc_done"],
            (*V["test_clean"], pushes_the_slice(repo, sib))], repo_root=repo,
            wrap_ups=[wraps_up(repo, sib, reconciles)],
            doc_gates=[False, False])
        given = []
        r._owed_hold = lambda: given.append(
            (criterion(slice_dir), sh(specs, "status", "--porcelain", "--",
                                      str(slice_dir / "verification.json"))))
        assert run_to_exit(r) == 0
        wu = load_state(slice_dir)["wrap_up"]
        assert (wu["outcome"], wu["entries"]) == ("left_out", ["B1"])
        assert given == [("The page says 5.", "")]
        assert {"B1", "E1"} <= close_out_store.live_ids(slice_dir)
        event = next(e for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
            if e["id"] == "E1")
        [note] = [n for n in event["notes"]
                  if n.get("history") == close_out_entry.DROPPED]
        assert "left out of the landing" in note["text"][0]
        assert real_log(repo) == ["P1: the app", "init"]


def test_an_entry_entered_while_a_left_out_wrap_up_worked_stays_once():
    """Another session's, in the store the leave-out takes back: it is there
    after it, and the landing the operator then asks for finds it on both
    sides, so it brings back no second one."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo, sib, specs = tail_world(tmp)
        left_out_for_a_red(slice_dir, repo, sib, lambda loop: (
            close_out_store.append_entry(slice_dir, "Bugs", "another session's", "b",
                                         consequence="c", by="the operator"),
            close_out_edits.add_note(slice_dir, "B1", "the operator", "seen on dev")))
        [event] = left_out_event(slice_dir)
        rec = event["left_out"]
        before, left = (json.loads(sh(specs, "show", f"{rec[key]}:{rec['path']}"))
                        for key in ("before", "store"))
        assert entry_of_store(slice_dir, "B2")["headline"] == "another session's"
        assert close_out_wrap_up.restore_wrap_up_writes(
            slice_dir, before, left, {}, "it landed") == ["B1"]
        b1 = entry_of_store(slice_dir, "B1")
        assert b1["strike"]["reason"] == "fixed"
        assert [n["text"] for n in b1["notes"] if not n.get("history")] == [
            ["seen on dev"]]
        assert [e["headline"] for e in json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]].count(
            "another session's") == 1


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
