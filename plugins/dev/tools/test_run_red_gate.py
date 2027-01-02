"""Tests for run_red_gate.py: the road of a red phase gate, round by round.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import loop_git  # noqa: E402
import red_measurement  # noqa: E402
from loop_errors import Halted  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_gate import TREE, fixer_prompt, gate_fix_prompts  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    ScriptedLoop,
    SpawningLoop,
    V,
    roles,
    run_real,
    run_to_exit,
)
from testkit_measured import ListingLoop, listing_run, measurement, one_suite  # noqa: E402
from testkit_script import FIXER_FIXES, FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    T_OLD,
    T_RACE,
    entries_in_full,
    flat,
    load_state,
    make_slice,
    ruled_plan,
    the_one_entry,
)

# -- a red phase gate: measured, then the test-fixer, then the writer --------
#
# The code-writer no longer gates itself. A red gate is measured by the
# driver — the red commands again on the tree, and once on the merge base —
# and goes to the Sonnet test-fixer with that measurement and the writer's
# handover; only what the fixer hands back as issues reaches an Opus round.

def test_red_gate_spawns_fresh_executor_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], FIXER_ISSUES,   # initial, the fixer,
                  V["exec_done"], V["review_signoff"], *TAIL]   # gate fix
        r = ScriptedLoop(slice_dir, script, gates=[False, True],
                         repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        # the gate, the measurement's re-gate, the gate after the fix round
        assert r.gate_calls == [("1", False), ("1", False), ("1", True)]
        fix_prompt = [p for role, p in r.prompts if role == "code-writer"][1]
        assert "gate_r1.log" in fix_prompt and "red" in fix_prompt
        assert "without weakening" in fix_prompt
        state = load_state(slice_dir)
        assert state["phases"]["1"]["gate_fix_rounds"] == 1
        assert state["phases"]["1"]["executor_rounds"] == 2


def test_gate_fix_cap_bails_red():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        cap = driver_config.GATE_FIX_CAP
        script = [V["exec_done"]] + [FIXER_ISSUES, V["exec_done"]] * cap
        r = ScriptedLoop(slice_dir, script, gates=[False] * (cap + 1),
                         repo_root=repo)
        assert run_to_exit(r) == 3
        assert not r.script
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "gate_red"
        assert bail["phase"] == "1"
        assert not bail["question"]
        assert f"after {cap} gate-fix rounds" in bail["details"]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == cap
        assert [m["round"] for m in ps["measurements"]] == [1, 2, 3]
        # the fixer and the writer of every round are told which round
        # it is of the cap, and what a red after the last one does
        for role in ("test-fixer", "code-writer"):
            fixes = [flat(p) for who, p in r.prompts if who == role]
            fixes = fixes[1:] if role == "code-writer" else fixes
            assert len(fixes) == cap, role
            for n, prompt in enumerate(fixes, 1):
                assert (f"This is gate-fix round {n} of {cap}: a gate still "
                        f"red after round {cap} stops the run.") in prompt, \
                    (role, n)


def test_a_green_first_gate_dispatches_no_fixer_and_measures_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        assert r.gate_calls == [("1", True)] and r.base_runs == []
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 0
        assert "measurements" not in ps and "gate_fix_open" not in ps
        assert not list((slice_dir / "phases" / "P1").glob("measure_r*"))


PORT_CLASH = ("test-fixer", {"outcome": "blocked",
                             "summary": "port 5432 is taken by the harness"})


def blocked_event(slice_dir):
    """The one event of a test-fixer blocked on a red that passed, and where
    the table sends it."""
    entry, route = the_one_entry(slice_dir)
    assert entry["kind"] == "event"
    assert "port 5432 is taken by the harness" in flat("\n".join(entry["body"]))
    return entry, route


def test_a_fixer_blocked_on_a_gates_red_that_passed_its_re_gate_stops_nothing():
    """PilotApp slice 080's P10 stopped for an hour on a port clash in the test
    harness, its re-gate green (AIWF-335)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], PORT_CLASH,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[True])
        assert run_to_exit(r) == 0 and not r.script
        # the measurement's re-gate is the phase's green: none runs after it
        assert r.gate_calls == [("1", False), ("1", True)]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["status"] == "merged" and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        assert "gate_fix_open" not in ps
        [m] = ps["measurements"]
        assert (m["older"], m["passed"], m["fixer"]["as"]) \
            == (False, True, "blocked")
        entry, route = blocked_event(slice_dir)
        assert entry["headline"] == (
            f"The test-fixer was blocked on {repo.name}/{PROJECT}'s red in "
            "P1's gate, which then passed, and the run went on")
        # the wrap-up looks whether what blocked it has its card
        assert route == "wrap-up:look"
        shown = entries_in_full(slice_dir)
        for log in ("gate_r1.log", "gate_r2.log"):
            assert str(slice_dir / "phases" / "P1" / log) in shown


def test_a_gates_red_that_passed_alone_has_its_gate_once_more_for_a_blocked_fixer():
    """The failing tests alone are no green of the gate. Red again there, or
    on the tree alone, the fixer's `blocked` stops the run."""
    whole = ["gate", "tree", "base", "gate"]
    for gate, tree, ran, code in (
            ([(1, [T_RACE])], (), whole, 0),
            ([(1, [T_RACE]), (1, [T_RACE])], (), whole, 3),
            ([(1, [T_RACE])], [(1, [T_RACE])], whole[:3], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, r, ended = listing_run(
                tmp, [V["exec_done"], PORT_CLASH,
                      *([V["review_signoff"], *TAIL] if code == 0 else [])],
                suites=one_suite(gate, tree=tree))
            assert (ended, r.script) == (code, []), ran
            assert [run[1] for run in r.test_runs] == ran
            ps = load_state(slice_dir)["phases"]["1"]
            assert "gate_fix_open" not in ps
            if code == 0:
                assert ps["gate_green_commit"] == r.fake_git.head
                assert ps["gate_green_log"].endswith("gate_r2.log")
                assert T_RACE in blocked_event(slice_dir)[0]["headline"] \
                    + "\n".join(blocked_event(slice_dir)[0]["body"])
                continue
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["phase"]) == ("blocked", "1")
            assert bail["details"].startswith(PORT_CLASH[1]["summary"])
            assert ("gate_r2.log" in bail["details"]) == (ran == whole)
            assert not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"]


def test_a_red_older_than_the_phase_skips_the_fixer_and_asks_for_a_card():
    """Green on the re-gate and red on the merge base: the red was there
    before the phase. No fixer, no writer round; the re-gate's green is the
    phase's gate, and the close-out report asks for the suite's card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL],
                         repo_root=repo, gates=[False], regates=[True],
                         base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert "test-fixer" not in [role for role, *_ in r.spawned]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_fix_rounds"] == 1 and ps["executor_rounds"] == 1
        assert ps["gate_green_commit"] == r.fake_git.head
        [m] = ps["measurements"]
        assert m["older"] is True and "fixer" not in m
        entry, route = the_one_entry(slice_dir)
        assert entry["kind"] == "defect" and route == "card:author"
        assert entry["headline"] == (
            f"{repo.name}/{PROJECT}'s tests went red on P1's gate and on the "
            "merge base alike, and green on its re-gate")
        assert entry["labels"] == {**red_measurement.FLAKE_LABELS,
                                   "repo": repo.name}
        assert entry["proposal"].startswith("card: make the tests of ")
        shown = entries_in_full(slice_dir)
        outputs = slice_dir / "phases" / "P1"
        for log in ("gate_r1.log", "gate_r2.log", "measure_r1_base.log"):
            assert str(outputs / log) in shown
        assert f"`kc project test --project {PROJECT}`" in shown
        assert "witnessed — P1's gate, gate-fix round 1" in shown


def test_a_red_on_the_base_that_the_re_gate_reproduces_goes_to_the_fixer():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], FIXER_FIXES,
                                     V["review_signoff"], *TAIL],
                         repo_root=repo, gates=[False, True],
                         regates=[False], base_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert ("red in 2 of 2 runs on the tree (the gate and its re-gate) and "
                "red on the merge base base123 too, and nothing there or here "
                "names a test that went red: nothing here says whether it is "
                "older than the phase.") in flat(fixer_prompt(r))
        assert "went red on P1's gate and on the merge base alike" \
            not in entries_in_full(slice_dir)


# -- a red measured before a stop, and a green gate once the run is resumed ---
#
# PilotApp slice 115 (AIWF-448): Pilot's halt stopped the run between the
# measurement and the test-fixer, the resume's gate passed by chance, and the
# slice went out with a new test that failed in 1 of 5 runs.

RACED = (1, [T_RACE])
AGED = (1, [T_OLD])
UNLISTED = (1, None)       # a suite that lists no failing test: full runs
OTHER_TREE = "0ff5" * 10
REVIEWED = [V["review_signoff"], *TAIL]


class HaltedLoop(ListingLoop, SpawningLoop):
    """ListingLoop with the real `_spawn`, which Pilot's halt stops where
    `halts`: before the first session that its script has no step for. `tree` is
    what every repo's content comes to."""

    halts, tree = False, TREE

    def _halt_point(self, where):
        if self.halts and not self.script and where.endswith("session"):
            raise Halted(where)


def moves_the_tree(loop):
    """A script step's effect: the session committed a change."""
    loop.tree = OTHER_TREE


def run_over(r):
    with patched(loop_git, content_tree=lambda root: r.tree):
        return run_real(r)


def halted(tmp, script, suites, **kw):
    """A run up to Pilot's halt, behind the last step of `script`: the slice
    and the repo."""
    slice_dir, repo = make_slice(tmp)
    r = HaltedLoop(slice_dir, script, suites=suites, repo_root=repo, **kw)
    r.halts = True
    assert run_over(r) == 7 and not r.script
    return slice_dir, repo


def resumed(slice_dir, repo, script, suites=None, tree=TREE, code=0):
    """The run resumed, over `suites` (green with none), to its exit `code`,
    7 at a halt behind the script."""
    r = HaltedLoop(slice_dir, script, suites=suites, repo_root=repo,
                   resume=True)
    r.fake_git.branches.add("phase/074-P1")
    r.tree, r.halts = tree, code == 7
    assert run_over(r) == code and not r.script
    return r


def of_p1(slice_dir):
    return load_state(slice_dir)["phases"]["1"]


def test_a_red_of_the_phases_goes_to_the_fixer_though_the_resumes_gate_is_green():
    """And so does one that nothing placed, as it does without a stop. Over
    any number of stops, and each time under the round's own number."""
    for suites, base, said in (
            # its failing tests alone, on the tree and on the base: the
            # phase's, and red only in the whole suite
            (one_suite([RACED], tree=[RACED]), {}, "the phase's red"),
            (one_suite([RACED]), {}, "red only in the whole suite"),
            # whole: the phase's, its re-gate green, which the resume's gate
            # takes in place of a run
            (one_suite([UNLISTED, (0, [])]), {},
             "the phase's red until a measurement of the failing tests alone"),
            # red on the base on another test, and no run there at all
            (one_suite([RACED, RACED], tree=[UNLISTED], whole_base=[AGED]), {},
             "on other tests, not on every one that went red here"),
            (one_suite([UNLISTED, RACED]), {"base_setup_rcs": [1]},
             "could not be run on the merge base"),
            # nothing tells the two reds apart, and the re-gate was red too
            (one_suite([UNLISTED, UNLISTED], whole_base=[UNLISTED]), {},
             "nothing here says whether it is older than the phase")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = halted(tmp, [V["exec_done"]], suites,
                                     **base)
            ps = of_p1(slice_dir)
            assert ps["gate_fix_open"] == 1, said
            [before] = ps["measurements"]
            assert before["tree"] == TREE and not before["older"], said
            resumed(slice_dir, repo, [], code=7)
            r = resumed(slice_dir, repo, [FIXER_FIXES, *REVIEWED])
            assert roles(r)[:2] == ["test-fixer", "code-reviewer"], said
            assert r.base_runs == [], "measured once"
            ps, prompt = of_p1(slice_dir), flat(fixer_prompt(r))
            assert ps["status"] == "merged" and ps["gate_fix_rounds"] == 1
            assert "gate_fix_open" not in ps
            [m] = ps["measurements"]
            assert (m["text"], m["fixer"]["as"]) == (before["text"], "clean")
            # what was measured, and that the gate has passed since
            assert said in prompt and flat(before["text"]) in prompt
            green = m["logs"]["resumed"]
            assert Path(green).name.startswith("gate_r") \
                and green != m["logs"]["gate"]
            assert ("The run was then stopped before this red was fixed. As "
                    "it was resumed, the gate came to GREEN on the same tree "
                    f"(its output: {green})") in prompt
            assert "This is gate-fix round 1 of 3" in prompt
            assert "before the stop: a flake that was found, and the round " \
                "goes on with the test-fixer" \
                in (slice_dir / "log.txt").read_text()
            assert not json.loads((slice_dir / "close-out.json").read_text())[
                "entries"]


def test_a_red_taken_up_over_a_stop_spends_the_cap_once():
    """The last round is still that one, and a gate that is red behind it
    stops the run."""
    cap = driver_config.GATE_FIX_CAP
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = halted(
            tmp, [V["exec_done"], *[FIXER_ISSUES, V["exec_done"]] * (cap - 1)],
            one_suite([RACED] * cap, tree=[RACED] * cap))
        assert of_p1(slice_dir)["gate_fix_open"] == cap
        r = resumed(slice_dir, repo, [
            FIXER_ISSUES, (*V["exec_done"], moves_the_tree)],
            one_suite([(0, []), RACED]), code=3)
        assert roles(r) == ["test-fixer", "code-writer"]
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "gate_red"
        assert of_p1(slice_dir)["gate_fix_rounds"] == cap


def test_a_fixers_issues_on_a_green_gate_go_to_the_writer_over_a_stop_too():
    """The writer is told of the green as the fixer was. Halted before its
    session, the red is still not left: the round goes on with the writer, and
    the fixer, which had it, gets it no second time."""
    for stops in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = halted(
                tmp, [V["exec_done"], *([FIXER_ISSUES] if stops else [])],
                one_suite([RACED], tree=[RACED]))
            r = resumed(slice_dir, repo, [*([] if stops else [FIXER_ISSUES]),
                                          V["exec_done"], *REVIEWED])
            assert roles(r)[:-3] == [*([] if stops else ["test-fixer"]),
                                     "code-writer"]
            ps = of_p1(slice_dir)
            assert (ps["gate_fix_rounds"], ps["executor_rounds"]) == (1, 2)
            assert ps["status"] == "merged" and "gate_fix_open" not in ps
            [fix] = map(flat, gate_fix_prompts(r))
            green = measurement(slice_dir)["logs"]["resumed"]
            assert "the gate came to GREEN on the same tree (its output: " \
                f"{green})" in fix
            assert FIXER_ISSUES[1]["summary"] in fix


def test_a_fixer_blocked_on_a_red_the_resumes_gate_passed_stops_nothing():
    """Though its failing test was red again alone, which stops the run where
    the gate has not passed on that tree (AIWF-335)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = halted(tmp, [V["exec_done"]],
                                 one_suite([RACED], tree=[RACED]))
        r = resumed(slice_dir, repo, [PORT_CLASH, *REVIEWED])
        assert [run[1] for run in r.test_runs] == ["gate"], "none after it"
        m = measurement(slice_dir)
        assert (m["fixer"]["as"], of_p1(slice_dir)["status"]) \
            == ("blocked", "merged")
        assert blocked_event(slice_dir)[1] == "wrap-up:look"
        assert f"its green run: {m['logs']['resumed']}" \
            in entries_in_full(slice_dir)


def test_a_red_measured_as_older_gets_its_entry_over_a_stop_and_no_fixer():
    """Its re-gate was red, so that the fixer was next, or the writer after it:
    the resume's gate is the green that was missing."""
    for suites, tested, fixer in (
            (one_suite([AGED, AGED], tree=[AGED], base=[AGED]), True, []),
            (one_suite([AGED, AGED], tree=[AGED], base=[AGED]), True,
             [FIXER_ISSUES]),
            # the list alone left none of its own, so whole on both trees
            (one_suite([AGED, AGED], tree=[UNLISTED], whole_base=[AGED]),
             False, [])):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = halted(tmp, [V["exec_done"], *fixer], suites)
            assert not measurement(slice_dir)["older"]
            assert not entries_in_full(slice_dir)
            r = resumed(slice_dir, repo, REVIEWED)
            assert roles(r)[0] == "code-reviewer"
            ps = of_p1(slice_dir)
            assert ps["status"] == "merged" and "gate_fix_open" not in ps
            entry, route = the_one_entry(slice_dir)
            assert (entry["kind"], route) == ("defect", "card:author")
            assert entry["headline"] == (
                f"{repo.name}/{PROJECT}'s tests went red on P1's gate and on "
                "the merge base alike, and green on its re-gate")
            shown = flat(entries_in_full(slice_dir))
            assert (T_OLD in shown) is tested
            assert ("The re-gate on the phase's tree was red, and the gate "
                    "went green there as the run was resumed after a stop. "
                    + ("The test-fixer had handed it back" if fixer else
                       "No test-fixer ran")) in shown
            logs = measurement(slice_dir)["logs"]
            for log in ("gate", "regate", "resumed"):
                assert logs[log] in shown


def test_an_older_reds_entry_is_written_once_wherever_a_stop_falls():
    """Before the entry or right after it, and whatever the tree is by the
    resume: the re-gate was green on the tree that was measured."""
    for written in (False, True):
        for tree in (TREE, OTHER_TREE):
            with tempfile.TemporaryDirectory() as tmp:
                slice_dir, repo = make_slice(tmp)
                r = HaltedLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                               suites=one_suite([AGED], tree=[AGED],
                                                base=[AGED]))

                def killed(*args, report=r._report_older_red,
                           written=written):
                    if written:
                        report(*args)
                    raise KeyboardInterrupt
                r._report_older_red = killed
                assert run_over(r) == 130
                assert measurement(slice_dir)["older"]
                r = resumed(slice_dir, repo, REVIEWED, tree=tree)
                assert "test-fixer" not in roles(r)
                assert "gate_fix_open" not in of_p1(slice_dir)
                entry, _ = the_one_entry(slice_dir)
                assert "went red on P1's gate and on the merge base alike" \
                    in entry["headline"]
                assert "resumed after a stop" not in flat(
                    entries_in_full(slice_dir))


def test_no_red_is_taken_up_that_was_not_measured_on_the_tree():
    """The tree changed over the stop; the record has no tree, an older
    plugin's; the round died before it had a record; or the fixer had answered
    already."""
    def drop(ps):
        del ps["measurements"]

    def older_plugins(ps):
        for key in ("tree", "reruns", "full_runs"):
            del ps["measurements"][0][key]

    def answered(ps):
        ps["measurements"][0]["fixer"] = {"as": "blocked", "summary": "-"}

    for change, tree in ((None, OTHER_TREE), (None, None), (drop, TREE),
                         (older_plugins, TREE), (answered, TREE)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = halted(tmp, [V["exec_done"]],
                                     one_suite([UNLISTED, (0, [])]))
            if change:
                path = slice_dir / "state.json"
                state = json.loads(path.read_text())
                change(state["phases"]["1"])
                path.write_text(json.dumps(state))
            r = resumed(slice_dir, repo, REVIEWED, tree=tree)
            assert "test-fixer" not in roles(r), (change, tree)
            ps = of_p1(slice_dir)
            assert ps["status"] == "merged" and "gate_fix_open" not in ps
            assert ps["gate_fix_rounds"] == 1


def test_a_red_that_the_operator_ruled_out_over_the_stop_is_not_taken_up():
    """The gate waived, which then runs nothing, though the last one on record,
    the re-gate, was green; and the red lint accepted, its gate green on the
    tests alone."""
    for suites, lint_rcs, ruling in (
            (one_suite([UNLISTED, (0, [])]), [],
             f"gate {PROJECT} — the build — it needs Postgres"),
            ({}, [1, 1],
             f"accept {PROJECT} lint — red before this slice, ANS-99")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = halted(tmp, [V["exec_done"]], suites,
                                     lint_rcs=lint_rcs)
            assert measurement(slice_dir)["tree"] == TREE
            ruled_plan(slice_dir, ruling)
            r = resumed(slice_dir, repo, REVIEWED)
            assert "test-fixer" not in roles(r), ruling
            assert of_p1(slice_dir)["status"] == "merged"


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
