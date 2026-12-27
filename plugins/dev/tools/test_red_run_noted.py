"""Tests for red_run.py: a red that is older than the slice or that nobody could place, noted with
its entry in the close-out report, and what a later full test run makes of the note.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_red_run_noted.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_routes  # noqa: E402
import kc_environment  # noqa: E402
import red_run  # noqa: E402
from testkit_delivery import prompts  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_loop import TAIL, V, roles  # noqa: E402
from testkit_red_run import RED, RedLoop, base_suites, fixed, fixer, ran, rerun, work  # noqa: E402
from testkit_slice import flat, kc_lists, load_state, make_slice  # noqa: E402


def test_an_older_red_is_noted_with_its_card_and_the_run_goes_on():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice",
                                  summary="red 4 of 5 on both"),
            V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 0
        state = load_state(slice_dir)
        assert state["sweep_runs"] == 1 and "red_phases" not in state
        [note] = state["noted_reds"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        entry = next(e for e in store["entries"] if e["id"] == note["entry"])
        assert entry["headline"] == \
            "repo/app's tests fail, and did before this slice"
        assert entry["proposal"].startswith("card: make repo/app's tests pass")
        assert any("red 4 of 5 on both" in line for line in entry["body"])
        for role in ("code-reviewer", "test-agent"):
            [prompt] = prompts(r, role)
            assert f"RED (reproduced, the failing tests alone: 1 of 1 red " \
                f"again; 1 older than the slice), noted (close-out " \
                f"{note['entry']})" in prompt
            assert "A RED row marked noted" in prompt


def test_a_stop_before_a_note_is_on_record_leaves_its_entry_written_once():
    class Dies(RedLoop):
        def _report(self, section, *args, **kw):
            eid = super()._report(section, *args, **kw)
            if section == "defect":
                raise KeyboardInterrupt
            return eid

    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        facts = {"sweep_reds": {RED}, "row_facts": {RED: {
            "rerun": rerun(placed="before_slice")}}}
        assert ran(Dies(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice")],
            repo_root=repo, **facts)) == 130
        assert "noted_reds" not in load_state(slice_dir)
        r = RedLoop(slice_dir, [V["review_signoff"], *TAIL],
                    repo_root=repo, resume=True, **facts)
        assert ran(r) == 0
        store = json.loads((slice_dir / "close-out.json").read_text())
        [eid] = [e["id"] for e in store["entries"] if e["kind"] == "defect"]
        [note] = load_state(slice_dir)["noted_reds"]
        assert note["entry"] == eid


def test_a_noted_suite_measured_older_on_another_head_keeps_its_entry():
    """Its red goes on after a red phase for the lint moved the head, and the
    driver's runs put it before the slice there too: noted again, with no
    second fixer and no second entry."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        lint = ("app", "lint")
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("issues", "before_slice"),
            work("red2", fixed(lint)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED, lint},
            row_facts={RED: {"rerun": rerun(placed="before_slice")}})
        assert ran(r) == 0
        [note] = load_state(slice_dir)["noted_reds"]
        assert (note["sweep"], note["head"]) == (2, "red2")
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["headline"] for e in store["entries"]] == [
            "repo/app's tests fail, and did before this slice"]


def test_a_noted_suite_red_again_with_nothing_measured_is_the_slices():
    """What a fixer found on an earlier commit says nothing of this one, nor
    does a red that had only passed its re-run there, or a round that measured
    nothing. The phase's brief says whose red that round had."""
    for step, first in ((fixer("issues", "before_slice"), rerun()),
                        (fixer("issues", "unplaced"), rerun("green")),
                        (fixer("blocked"), rerun("green"))):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            lint = ("app", "lint")

            def reproduces(loop):
                loop.row_facts[RED] = {"rerun": rerun()}
            r = RedLoop(slice_dir, [
                V["exec_done"], step, work("red2", fixed(lint), reproduces),
                work("red3", fixed(RED)), V["review_signoff"], *TAIL],
                repo_root=repo, sweep_reds={RED, lint},
                row_facts={RED: {"rerun": first}})
            assert ran(r) == 0, step
            state = load_state(slice_dir)
            assert [[row["verb"] for row in rec["rows"]]
                    for rec in state["red_phases"].values()] == [
                ["lint"], ["test"]], step
            assert "- The test-fixer's round (r1, on full test run r1) " \
                "answered" in (slice_dir / "plan.md").read_text()


def noted_and_unread(tmp, *second, prep=lambda loop: None):
    """A run whose `app` the test-fixer places before the slice, which is noted,
    and whose lint has its red phase, so that the full run is made again. The
    suite is red there too, and on the commit before the slice, and prints
    nothing that tells the two reds apart. `second` is the sessions from there,
    and `prep` is given the loop before them: (its slice folder, its loop)."""
    slice_dir, repo = make_slice(tmp)
    lint = ("app", "lint")
    return slice_dir, RedLoop(slice_dir, [
        V["exec_done"], fixer("issues", "before_slice"),
        work("red2", fixed(lint), prep), *second], repo_root=repo,
        sweep_reds={RED, lint}, base_gates=[False],
        row_facts={RED: {"rerun": rerun()}})


def test_a_noted_red_the_driver_cannot_read_is_measured_by_the_fixer_again():
    """It was taken for the slice's: a phase that nothing could turn green, its
    gate on that same suite, and the run ended there (blocking 14 of the review
    of the driver's fixes). Where the round places it in the slice, a new red
    beside the old one, it has that phase, whose brief is that round's."""
    review = V["review_signoff"], *TAIL
    for said, reds in (
            (fixer("issues", "before_slice"), []),
            (fixer("issues", "unplaced"), []),
            (fixer("clean", "before_slice", effect=fixed(RED, head="fix2")),
             []),
            (fixer("issues", "in_slice", summary="test_total is new"),
             ["test"])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r = noted_and_unread(tmp, said, *(
                [work("red3", fixed(RED))] if reds else []), *review)
            assert ran(r) == 0, said
            state = load_state(slice_dir)
            assert [row["verb"] for rec in state["red_phases"].values()
                    for row in rec["rows"]] == ["lint", *reds], said
            assert base_suites(r) == ["app"], "the driver looked first"
            store = json.loads((slice_dir / "close-out.json").read_text())
            [note] = state["noted_reds"]
            assert [e["id"] for e in store["entries"]
                    if e["kind"] == "defect"] == [note["entry"]]
            assert (note["sweep"], note["head"]) == (
                (2, "red2") if said[1]["outcome"] == "issues" and not reds
                else (1, "abc123")), said
            plan = flat((slice_dir / "plan.md").read_text())
            assert ("The test-fixer's round (r2) answered `issues`: "
                    "test_total is new" in plan) is bool(reds)


def test_a_red_no_run_had_noted_has_no_second_round_of_the_fixers():
    """A fix that did not last: the suite is the slice's, and has its phase."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("clean", "in_slice", effect=fixed(head="fix1")),
            work("red2", fixed(RED)), V["review_signoff"], *TAIL],
            repo_root=repo, sweep_reds={RED}, base_gates=[False],
            row_facts={RED: {"rerun": rerun()}})
        assert ran(r) == 0
        assert roles(r).count("test-fixer") == 1
        assert list(load_state(slice_dir)["red_phases"]) == ["2"]


def test_a_stop_in_a_fixers_second_round_has_the_resume_finish_it():
    """The first one's record is the suite's too, and is over."""
    def killed(*args, **kw):
        raise KeyboardInterrupt
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, r = noted_and_unread(tmp, prep=lambda loop: setattr(
            loop, "_spawn", killed))
        assert ran(r) == 130
        r2 = RedLoop(slice_dir, [
            fixer("issues", "before_slice"), V["review_signoff"], *TAIL],
            resume=True, repo_root=r.repo_root)
        r2.fake_git.head = "red2"
        assert ran(r2) == 0
        rounds = [(rec["round"], rec["sweep"], rec["placed"]) for rec in
                  load_state(slice_dir)["base_dispatches"]
                  if rec["role"] == "test-fixer"]
        assert rounds == [(1, 1, "before_slice"), (2, 2, "before_slice")]


def two_suites(tmp, second, *then, other="web"):
    """A run whose `app` is noted as older than the slice and whose `other`
    gets a fixer's commit, `app`'s row being `second` from then on, and `then`
    what follows: (its slice folder, its loop)."""
    slice_dir, repo = make_slice(tmp)
    suite = (other, "test")

    def breaks_app(loop):
        fixed(suite, head="fix1")(loop)
        loop.row_facts[RED] = second
    rounds = {RED: fixer("issues", "before_slice"),
              suite: fixer("clean", "in_slice", effect=breaks_app)}
    return slice_dir, RedLoop(
        slice_dir, [V["exec_done"], *(rounds[k] for k in sorted(rounds)),
                    *then],
        repo_root=repo, sweep_reds={RED, suite},
        row_facts={RED: {"rerun": rerun(placed="before_slice")}})


def test_a_note_does_not_follow_another_suites_fix():
    """The commit the note was judged on is not the one that fix made: what it
    broke is measured, and has its phase, whether that suite's row comes after
    the noted one or before it, its commit made by then."""
    for fixed_suite in ("web", "api"):
        with tempfile.TemporaryDirectory() as tmp, patched(
                kc_environment, load_project_dirs=kc_lists(
                    repo=["api", "app", "web"])):
            slice_dir, r = two_suites(
                tmp, {"rerun": rerun(placed="in_slice")},
                work("red2", fixed(RED)), V["review_signoff"], *TAIL,
                other=fixed_suite)
            assert ran(r) == 0
            state = load_state(slice_dir)
            assert [(note["component"], note["head"])
                    for note in state["noted_reds"]] == [("app", "abc123")]
            [rec] = state["red_phases"].values()
            assert [(row["component"], row["verb"])
                    for row in rec["rows"]] == [RED]


def test_a_note_hides_no_containers_kill():
    """Neither on another suite's commit nor on its own, where the run is made
    again for another repo's red."""
    kill = {"killed": [{"name": "postgres", "kind": "service",
                        "memoryLimit": "512Mi"}]}
    with tempfile.TemporaryDirectory() as tmp, patched(
            kc_environment, load_project_dirs=kc_lists(repo=["app", "web"])):
        slice_dir, r = two_suites(tmp, kill)
        assert ran(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "service_oom_killed"
    row = {"repo": "/r", "component": "app"}
    state = {"noted_reds": [{**row, "sweep": 1, "head": "abc"}]}
    assert red_run.noted(state, row, {"/r": "abc"})
    assert not red_run.noted(state, row, {"/r": "def"})
    assert not red_run.noted(state, {**row, **kill}, {"/r": "abc"})


def test_a_fixer_blocked_on_a_red_that_passed_again_stops_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"], fixer("blocked", summary="no browser here"),
            V["review_signoff"], *TAIL], repo_root=repo, sweep_reds={RED},
            row_facts={RED: {"rerun": rerun("green")}})
        assert ran(r) == 0
        state = load_state(slice_dir)
        [rec] = [d for d in state["base_dispatches"]
                 if d["role"] == "test-fixer"]
        assert (rec["outcome"], rec["as"]) == ("blocked", "issues")
        [noted] = state["noted_reds"]
        # and it is told, once, beside the red's own entry
        event, card = sorted(json.loads((slice_dir / "close-out.json"
                                         ).read_text())["entries"],
                             key=lambda e: e["kind"] != "event")
        assert card["id"] == noted["entry"]
        assert event["headline"] == (
            "The test-fixer was blocked on repo/app's red in full test run r1, "
            "which then passed, and the run went on")
        assert "no browser here" in flat("\n".join(event["body"]))
        assert close_out_routes.route(event)[0] == "record"


def test_a_blocked_fixers_event_is_entered_once_and_never_for_a_red_again():
    """A red it was blocked on that did not pass stops the run, whose stop is
    told by the resume; and one a phase is appended for is told as that."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [
            V["exec_done"],
            fixer("blocked", "in_slice", summary="no browser here"),
            V["exec_done"], V["review_signoff"], *TAIL], repo_root=repo,
            sweep_reds={RED}, row_facts={RED: {"rerun": rerun("green")}})
        real = r._append_phases

        def cured(*args):
            made = real(*args)
            if made:
                r.sweep_reds.clear()
            return made
        r._append_phases = cured
        assert ran(r) == 0 and not r.script
        [event] = [e for e in json.loads((slice_dir / "close-out.json"
                                          ).read_text())["entries"]
                   if "was blocked on" in e["headline"]]
        [pid] = load_state(slice_dir)["red_phases"]
        assert f"P{pid}" in flat(event["consequence"])


def test_a_noted_red_with_nothing_green_beside_it_is_not_said_to_have_run_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = RedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(repo): "main"}, "noted_reds": [
            {"repo": str(repo), "component": "app", "head": "abc123",
             "sweep": 1, "entry": "B1"}]}
        row = {"repo": str(repo), "component": "app"}
        said = r._sweep_block({"commits": {str(repo): "abc123"}, "results": [
            {**row, "verb": "lint", "outcome": "nothing_ran"},
            {**row, "verb": "test", "outcome": "red"}]}, "GREEN-STANCE")
        assert "app test → RED, noted (close-out B1)" in said
        assert "No row above passed" in said
        assert "Nothing ran — no swept repo" not in said
        assert "GREEN-STANCE" not in said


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
