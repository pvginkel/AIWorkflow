"""Tests for the tail's mark, the refusal of a tail an older plugin began, and
the steps Pilot is shown ahead: a state read as it is on disk, and a run whose
state an older plugin left, resumed by this driver. Runs under pytest or
standalone: python3 test_run_tail.py"""

import importlib.util
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pilot_progress  # noqa: E402
import run_tail  # noqa: E402

_spec = importlib.util.spec_from_file_location("test_run_loop",
                                               HERE / "test_run_loop.py")
t = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t)
V, TAIL, patched, run_to_exit, load_state = (
    t.V, t.TAIL, t.patched, t.run_to_exit, t.load_state)


def step(code, state="pending", label=None):
    return pilot_progress.make_step(code, label or code, state)


# The closing steps as plugin 0.10.187 lists them, the last before the tail
# was rebuilt.
OLD_CLOSING = [step("sweep", label="Gate sweep"),
               step("review", label="Slice review"), step("consult"),
               step("test"), step("docs"), step("wrap-up")]
CLOSING = ["sweep", "review", "wrap-up", "docs", "delivery", "acceptance"]


MERGED = {"status": "merged", "stage": None, "branch": None,
          "target": t.PROJECT, "executor_rounds": 1, "gate_fix_rounds": 0,
          "gate_runs": 1, "gate_green_commit": "abc123", "gate_green_log": "x",
          "reviewed_head": None}


def coding(**extra):
    """A state 0.10.187 left between two of its phases, its keys those of
    PilotApp slice 104's, which stood halted there on 2026-12-24."""
    return {
        "slice": "074_test_slice", "created_at": "t",
        "plugin_version": "0.10.187", "orchestrator": None,
        "run_phase": "phases", "bases": {}, "known_phases": ["1", "2"],
        "phases": {"1": MERGED}, "generation": 0,
        "test_rounds": 0, "sweep_runs": 0, "gate_sweep": None,
        "rulings_reported": [], "consult_seq": 0, "in_flight": None,
        "bailouts": [], "appended_phases": [],
        "history": [{"role": "code-writer", "phase": "1", "round": 1,
                     "plugin_version": "0.10.187"}],
        "review": {"runs": 0, "cycle": 0, "round": 0, "reviewed": [],
                   "phases": [], "fix_phases": {}, "question": None},
        "refactor": {"phases": {}, "left": None}, "gate_greens": [],
        "progress": [step("P1.code", "done"), step("P2.code"),
                     *OLD_CLOSING]} | extra


def closing(taken, active=None):
    """The old list with the closing steps in `taken` done and `active`
    begun."""
    return [step("P1.code", "done"), step("P2.code", "done"), *(
        {**s, "state": "done" if s["code"] in taken else
         "active" if s["code"] == active else "pending"}
        for s in OLD_CLOSING)]


# -- what an older plugin's state has on record --------------------------------

def test_a_state_in_its_coding_phases_has_nothing_of_the_tail():
    """Whatever of the coding it stopped in: the review's record is there from
    the start, empty, and refactoring is no step of the old order."""
    for extra in (
            {}, {"refactor": {"phases": {"2": {"appended": True}},
                              "left": None}},
            {"halts": [{"at": "before P2"}], "exit": {"code": 7}},
            {"bailouts": [{"reason": "blocked", "phase": "2",
                           "run_phase": "phases"}]},
            {"in_flight": {"phase": "2", "role": "code-reviewer"},
             # a review of the phase, before the slice review (0.10.145)
             "history": [{"role": "code-reviewer", "phase": "2"},
                         {"role": "consult", "phase": "2"},
                         {"role": "test-fixer", "phase": "2"}],
             "progress": [step("P2.review", "active"), *OLD_CLOSING]},
            # the rows of the first plugins, which name no phase as one
            {"history": [{"role": "code-reviewer", "cp": "1"},
                         {"role": "consult", "cp": "1"}]},
            {"progress": "none"}, {"progress": [None, {"state": "done"}]},
            {"run_phase": None, "review": None, "history": None}):
        assert run_tail.begun_before(coding(**extra)) == [], extra
    assert run_tail.begun_before({}) == []


def test_each_record_an_older_tail_leaves_tells_it():
    """Alone, since a run stops between two writes."""
    row = {"phase": None, "round": 1}
    for extra, said in (
            ({"sweep_runs": 1}, "the full test run"),
            ({"gate_sweep": {"run": 1}}, "the full test run"),
            ({"progress": closing((), "sweep")}, "the full test run"),
            ({"history": [{**row, "role": "sweep"}]}, "the full test run"),
            ({"run_phase": "review"}, "the slice review"),
            ({"review": {"runs": 1}}, "the slice review"),
            ({"history": [{**row, "role": "code-reviewer"}]},
             "the slice review"),
            ({"history": [{"role": "test-agent", "round": 1}]},
             "the test phase"),
            ({"run_phase": "consult"}, "the completion consult"),
            ({"consult_complete": {"known_phases": ["1"]}},
             "the completion consult"),
            ({"run_phase": "test"}, "the test phase"),
            ({"test_rounds": 1}, "the test phase"),
            ({"run_phase": "docs"}, "the doc phase"),
            ({"doc_phase": {"stage": "writer"}}, "the doc phase"),
            ({"history": [{**row, "role": "doc-gate"}]}, "the doc phase"),
            ({"wrap_up": {"round": 1}}, "the wrap-up"),
            ({"run_phase": "done"}, "the run's end")):
        assert run_tail.begun_before(coding(**extra)) == [said], extra


def test_a_run_back_in_a_phase_its_old_tail_appended_is_past_its_coding():
    """The consult appended P3 and the run codes it: `run_phase` says so, and
    the full test run and the consult it had are on record."""
    state = coding(
        run_phase="phases", sweep_runs=1, consult_complete=None,
        history=[{"role": "sweep", "phase": None},
                 {"role": "consult", "phase": None},
                 {"role": "code-writer", "phase": "3"}])
    assert run_tail.begun_before(state) == ["the full test run",
                                            "the completion consult"]


def test_a_marked_run_is_this_plugins_whatever_is_on_record():
    for extra in ({"sweep_runs": 2, "run_phase": "docs"},
                  {"run_phase": "done", "test_rounds": 1}):
        assert run_tail.begun_before(coding(tail=2, **extra)) == []
        assert run_tail.ahead(coding(tail=2, **extra), True) is None


# -- the refusal ---------------------------------------------------------------

def left_by_the_old(slice_dir, **extra):
    (slice_dir / "state.json").write_text(json.dumps(coding(**extra)))


def test_a_tail_an_older_plugin_began_is_refused_before_anything_is_touched():
    """Stopped in the docs, whose branch the old plugin takes up again: no
    repo is looked at, the session stays on record, and the stop says which
    plugin finishes the run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp, phases=[
            ("1", "First", t.PROJECT, True), ("2", "Second", t.PROJECT, True)])
        flight = {"phase": None, "role": "doc-writer", "round": 1,
                  "verdict_path": "x", "session": "sess-old",
                  "started_at": "2026-12-20T09:00:00+01:00"}
        steps = closing(("sweep", "review", "consult", "test"), "docs")
        old = {"run_phase": "docs", "sweep_runs": 1, "test_rounds": 1,
               "gate_sweep": {"run": 1, "commits": {}},
               "doc_phase": {"stage": "writer", "run": 1},
               "bases": {str(repo): "main"}, "in_flight": flight,
               "progress": steps, "exit": {"code": 130, "ts": "t"},
               "history": [{"role": "code-writer", "phase": "1",
                            "plugin_version": "0.10.185"},
                           {"role": "sweep", "phase": None,
                            "plugin_version": "0.10.186"}]}
        left_by_the_old(slice_dir, **old)
        r = t.ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        started = []
        r.on_start = lambda: started.append(True)
        assert run_to_exit(r) == 3
        assert started, "a `wait` tells the session of the stop"
        assert not r.spawned and not r.fake_git.calls
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"], bail["phase"]) == (
            "protocol_failure", False, None)
        assert ("on plugin 0.10.186, and has on record from there: the full "
                "test run, the slice review, the completion consult, the test "
                "phase, the doc phase.") in bail["details"]
        # neither way out goes through a door that is shut by then: the home is
        # every run's, and the old plugin cannot read a file with the table
        said = t.flat(bail["details"])
        assert "Do not install plugin 0.10.186 again" in said
        assert "has no `[delivery]` table, with a copy of plugin 0.10.186" in said
        assert "Where it has one, which plugin 0.10.186 cannot read, by hand" \
            in said
        state = load_state(slice_dir)
        for key in ("run_phase", "doc_phase", "gate_sweep", "history",
                    "in_flight", "bases", "sweep_runs", "test_rounds"):
            assert state[key] == coding(**old)[key], key
        assert "tail" not in state and "delivery" not in state
        assert [s["code"] for s in state["progress"]] == [
            s["code"] for s in steps]
        assert state["exit"]["code"] == 3
        [stop] = state["bailouts"]
        assert (stop["reason"], stop["run_phase"]) == ("protocol_failure",
                                                       "docs")
        # and again, as often as it is tried
        r = t.ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 3 and not r.fake_git.calls


def test_the_plugin_named_is_the_runs_first_where_no_row_names_one():
    said = []

    class Loop:
        state = coding(history=[{"role": "sweep", "phase": None}])

        @staticmethod
        def _bail(bail):
            said.append(bail.details)
    run_tail.refuse(Loop, ["the full test run"])
    Loop.state = {"history": []}
    run_tail.refuse(Loop, ["the full test run"])
    assert "on plugin 0.10.187," in said[0]
    assert "on an older plugin," in said[1]
    assert "Do not install an older plugin again" in said[1]


# -- a run that comes over in its coding phases --------------------------------

def test_a_run_begun_on_an_older_plugin_goes_on_from_its_coding_phases():
    """Its list is brought to the steps this driver takes before the start is
    reported, its tail is marked before the first of them, and every step is
    done at the end, under its own kind."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp, phases=[
            ("1", "First", t.PROJECT, True), ("2", "Second")])
        left_by_the_old(slice_dir, bases={str(repo): "main"})
        r = t.ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                       *TAIL], resume=True, repo_root=repo)
        seen = []
        r.on_start = lambda: seen.append(load_state(slice_dir))
        marked = []
        run = r._full_test_run
        r._full_test_run = lambda: (
            marked.append(load_state(slice_dir).get("tail")), run())[1]
        assert run_to_exit(r) == 0 and not r.script
        assert "tail" not in seen[0]
        assert [(s["code"], s["state"]) for s in seen[0]["progress"]] == [
            ("P1.code", "done"), ("P2.code", "pending"),
            *((code, "pending") for code in CLOSING)]
        assert marked and set(marked) == {2}
        steps = load_state(slice_dir)["progress"]
        assert [s["code"] for s in steps] == ["P1.code", "P2.code", *CLOSING]
        assert all(s["state"] == "done"
                   and s["kind"] == pilot_progress.kind_of(s["code"])
                   for s in steps)


def test_a_run_stopped_in_its_refactoring_on_an_older_plugin_goes_on_here():
    """The phases the count added are coded, and the record of the count is
    read as this driver's own: it counts once after them, no second time."""
    counted = []

    def check(*args, **kwargs):
        counted.append(1)
        return []
    with tempfile.TemporaryDirectory() as tmp, \
            patched(t.run_loop.refactor_check, check=check):
        slice_dir, repo = t.make_slice(tmp, phases=[
            ("1", "First", t.PROJECT, True), ("2", "Split the files")])
        left_by_the_old(slice_dir, bases={str(repo): "main"}, refactor={
            "phases": {"2": {"target": t.PROJECT, "appended": True,
                             "findings": []}}, "left": None})
        r = t.ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                       *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert counted == [1]
        assert load_state(slice_dir)["refactor"]["left"] == []


def test_the_launcher_publishes_the_list_the_driver_is_about_to_make():
    """A resume's first publication, sent once its driver is spawned but read
    before, has the steps after the phases on it, so that Pilot sees each
    listed ahead. A list that is past them goes out as it stood."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        loop = t.ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)

        def codes(state):
            return [s["code"] for s in t.run_loop.steps_as_they_stood(
                loop, state)]
        assert codes(coding()) == ["P1.code", "P2.code", *CLOSING]
        old = ["P1.code", "P2.code", *(s["code"] for s in OLD_CLOSING)]
        assert codes(coding(sweep_runs=1)) == old, "refused: its list stands"
        ours = [step("P1.code", "done"), step("sweep", "done"),
                step("review", "active"), step("delivery")]
        assert codes(coding(tail=2, progress=ours)) == [
            s["code"] for s in ours]
        assert t.run_loop.steps_as_they_stood(loop, None) is None
        assert t.run_loop.steps_as_they_stood(loop, {"slice": "x"}) is None
        # a file that does not read is the driver's to refuse
        (repo / ".aiworkflowrc").write_text("[")
        assert codes(coding()) == old


def test_a_step_the_run_had_no_use_for_is_done_at_its_end():
    """The docs of a project that switched them off while the run stood
    stopped, listed at its start."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = t.make_slice(tmp)
        r = t.ScriptedLoop(slice_dir, [V["exec_done"], (
            "code-reviewer", {"outcome": "blocked", "summary": "stop"})],
            repo_root=repo)
        assert run_to_exit(r) == 3
        (repo / ".aiworkflowrc").write_text(t.rc(doc=False))
        r = t.ScriptedLoop(slice_dir, [V["review_signoff"], V["test_clean"]],
                           resume=True, repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        steps = {s["code"]: s for s in load_state(slice_dir)["progress"]}
        assert all(s["state"] == "done" for s in steps.values())
        assert "duration" not in steps["docs"]


def test_a_docs_step_nothing_will_run_is_not_listed():
    assert [s["code"] for s in run_tail.ahead(coding(), docs=False)] == [
        "P1.code", "P2.code", *(c for c in CLOSING if c != "docs")]
    assert run_tail.ahead({"run_phase": "phases"}, True) is None
    # a phase's own steps stand, the review of a plugin before 0.10.145 too
    steps = [step("P1.code", "done"), step("P1.review", "active"), *OLD_CLOSING]
    assert [s["code"] for s in run_tail.ahead(coding(progress=steps), True)
            ] == ["P1.code", "P1.review", *CLOSING]


def test_the_labels_are_the_operators_names():
    assert [run_tail.label(name) for name in run_tail.STEPS] == [
        "Full test run", "Slice review", "Wrap-up", "Doc phase", "Delivery",
        "Acceptance"]
    assert run_tail.label("delivery", 3) == "Delivery 3"
    assert [s["label"] for s in run_tail.closing_steps(True)] == list(
        run_tail.STEPS.values())
    assert set(run_tail.STEPS) <= set(pilot_progress.RUN_KINDS)


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as e:
                failed += 1
                print(f"FAIL {name}: {type(e).__name__}: {e}")
    sys.exit(1 if failed else 0)
