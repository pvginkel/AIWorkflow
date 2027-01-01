"""Tests for planning_state: where a loop enters on a plan as it finds it, each pass's entry in
plan_debrief.json and its row in plan_state.json, and the run records the loop keeps.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_state.py` or via pytest.
"""

import contextlib
import io
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_session  # noqa: E402
import planning_basics  # noqa: E402
import run_records  # noqa: E402
from testkit_loop_log import THEIRS, replaced  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    INCOMING,
    NO_ANSWER,
    R_GO,
    R_ISSUES,
    W_DONE,
    W_Q,
    ScriptedLoop,
    SessionLoop,
    load_state,
    make_slice,
    records_in,
    run_sessions,
    run_to_exit,
    sends,
    spec_slice,
    took,
    write_phases,
)
from testkit_plugin_install import OURS  # noqa: E402
from testkit_slice import DEBRIEF_ASK  # noqa: E402


def test_existing_phased_plan_enters_at_review():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 0
        assert loop.spawned[0][0] == "plan-reviewer"


# -- the debrief ----------------------------------------------------------------
#
# The plan-writer and the plan-reviewer are asked for a debrief at their
# hand-back, and the loop keeps each pass's as an entry of its own in
# plan_debrief.json, beside plan_state.json (debrief.py).

def plan_debrief(slice_dir):
    data = json.loads((slice_dir / "plan_debrief.json").read_text())
    return [(e["section"], e["round"], e["role"], e.get("words"),
             e.get("why")) for e in data["entries"]]


def debriefs(step, words):
    return (step[0], dict(step[1], debrief=words), *step[2:])


def test_the_planners_are_asked_for_their_debrief():
    agents = kc_session.AGENTS_DIR
    for role in ("plan-writer", "plan-reviewer"):
        text = " ".join((agents / f"{role}.md").read_text().split())
        assert text.count(DEBRIEF_ASK) == 1, role
        assert '"debrief": "your debrief"' in text, role


def test_each_pass_is_an_entry_of_its_own_beside_the_state_file():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = SessionLoop(slice_dir, [
            debriefs(W_DONE, "Nine phases came out naturally.\n"),
            debriefs(R_ISSUES, "Sound, one gap.")])
        assert run_sessions(loop) == 4
        assert run_sessions(SessionLoop(slice_dir, [
            debriefs(W_DONE, "Quick and fair.")])) == 0
        assert plan_debrief(slice_dir) == [
            ("The plan", 1, "Plan writer", "Nine phases came out naturally.",
             None),
            ("The plan", 1, "Plan reviewer", "Sound, one gap.", None),
            ("The plan", 2, "Plan writer", "Quick and fair.",
             "Slice 031 and this plan build the login page differently; "
             "Requirement 1 has no criterion")]
        entries = json.loads(
            (slice_dir / "plan_debrief.json").read_text())["entries"]
        assert [e["step"] for e in entries] == ["write", "review", "write-2"]
        assert not any("debrief" in row
                       for row in load_state(slice_dir)["history"])


def test_a_pass_that_handed_back_no_debrief_or_no_verdict_has_neither():
    for payload, want in ((NO_ANSWER, planning_basics.TIMEOUTS["plan-writer"]),
                          (None, None),
                          ({"outcome": "done", "summary": "written"}, None)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            step = ("plan-writer", payload)
            script = ([(*step, write_phases), R_GO]
                      if isinstance(payload, dict) else [step])
            code = run_sessions(SessionLoop(slice_dir, script))
            assert code == (0 if isinstance(payload, dict) else 3)
            entry = json.loads((slice_dir / "plan_debrief.json").read_text())[
                "entries"][0]
            assert (entry["section"], entry["role"], "words" in entry) == (
                "The plan", "Plan writer", False)
            if want is not None:
                assert entry["duration"] == want


# -- the run records (AIWF-183, AIWF-185) ----------------------------------------
#
# The loop keeps plan_state.json whole in the installed plugin's data folder,
# as the run loop keeps state.json, and every history row says when its pass
# began, what it ran on and, for a writer pass, which kind of pass it was.

def iso(stamp):
    return datetime.fromisoformat(stamp)


def test_the_run_records_hold_the_plan_state_whole_at_every_save():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        folder = run_records.run_records_dir(slice_dir, data_dir=data)
        assert folder == data / "runs" / "Specs" / slice_dir.name
        seen = []

        def compares(loop):
            seen.append(json.loads((folder / "plan_state.json").read_text())
                        == load_state(slice_dir))

        def writes_and_compares(loop):
            write_phases(loop)
            compares(loop)

        with patch:
            loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writes_and_compares),
                                            (*R_GO, compares)])
            assert run_to_exit(loop) == 0
        assert seen == [True, True]
        mirror = json.loads((folder / "plan_state.json").read_text())
        assert mirror == load_state(slice_dir)
        assert mirror["exit"]["code"] == 0
        log = (slice_dir / "plan_log.txt").read_text()
        assert log.count("[records] run records kept in") == 1
        assert f"[records] run records kept in {folder}\n" in log


def test_a_plan_run_with_no_data_folder_keeps_no_records_and_says_so_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = spec_slice(tmp)
        assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        log = (slice_dir / "plan_log.txt").read_text()
        assert log.count("[records] no run records kept: the installed "
                         "plugin's data folder cannot be told") == 1


def test_plan_records_that_cannot_be_written_never_stop_the_loop():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        data.write_text("a file where the folder would be\n")
        slice_dir = spec_slice(tmp)
        with patch:
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert load_state(slice_dir)["exit"]["code"] == 0
        log = (slice_dir / "plan_log.txt").read_text()
        failed = [line for line in log.splitlines()
                  if "not written to the run records" in line]
        assert len(failed) == 1, failed
        assert "[records] plan_state.json not written" in failed[0]


def slice_facts(data, slice_dir):
    return json.loads((run_records.run_records_dir(slice_dir, data_dir=data)
                       / "slice.json").read_text())


def two_criteria(loop):
    write_phases(loop)
    (loop.slice_dir / "verification.json").write_text(json.dumps(
        {"items": [{"id": "V01"}, {"id": "V02"}]}))


def test_the_plan_keeps_the_slices_card_and_title_at_its_start_and_its_size_at_its_end():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        (slice_dir / "slice.md").write_text(
            "---\nissue: P-371\nneeds: 044\n---\n\n# The workflow's labels\n\n## Asks\n")
        folder = run_records.run_records_dir(slice_dir, data_dir=data)
        folder.mkdir(parents=True)
        # a key another writer put there stays
        (folder / "slice.json").write_text(json.dumps({"close_out": {"entries": 1}}))
        starts = []
        with patch:
            loop = ScriptedLoop(slice_dir, [
                (*W_DONE[:2], lambda lp: (starts.append(slice_facts(data, slice_dir)),
                                          two_criteria(lp))),
                R_GO])
            assert run_to_exit(loop) == 0
        assert starts[0]["card"] == "P-371" and "plan" not in starts[0]
        facts = slice_facts(data, slice_dir)
        assert {k: facts[k] for k in ("slice", "card", "title", "plan", "close_out")} == {
            "slice": slice_dir.name, "card": "P-371", "title": "The workflow's labels",
            "plan": {"phases": 1, "acceptance_criteria": 2},
            "close_out": {"entries": 1}}
        assert facts["plugin_version"] == OURS and iso(facts["updated_at"])


def test_a_slice_md_with_no_issue_line_names_no_card_and_a_bail_keeps_no_size():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        (slice_dir / "slice.md").write_text("# A slice of no card\n")
        with patch, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_to_exit(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        facts = slice_facts(data, slice_dir)
        assert (facts["card"], facts["title"]) == (None, "A slice of no card")
        assert "plan" not in facts


def test_the_plan_copies_the_projects_file_class_rules_whole_at_its_start():
    with tempfile.TemporaryDirectory() as tmp:
        data, patch = records_in(tmp)
        slice_dir = spec_slice(tmp)
        repo = Path(tmp) / "CodeRepo"
        repo.mkdir()
        rc = repo / ".aiworkflowrc"
        rc.write_text('spec_repo = "../Specs"\n[[file_classes]]\nclass = "generated"\n'
                      'paths = ["backend/openapi-cache/**"]\n')
        rules = data / "projects" / "CodeRepo.json"
        with patch:
            loop = ScriptedLoop(slice_dir, [W_DONE, R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
            kept = json.loads(rules.read_text())
            assert kept["repo"] == "CodeRepo" and kept["plugin_version"] == OURS
            assert kept["file_classes"] == [
                {"class": "generated", "paths": ["backend/openapi-cache/**"]}]
            # a removed rule reaches the labeller: none is `[]`, over the last
            rc.write_text('spec_repo = "../Specs"\n')
            (slice_dir / "plan_state.json").unlink()
            loop = ScriptedLoop(slice_dir, [R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
            assert json.loads(rules.read_text())["file_classes"] == []
            # a config that does not load keeps nothing, and says so
            rc.write_text('nonsense = 1\n')
            (slice_dir / "plan_state.json").unlink()
            loop = ScriptedLoop(slice_dir, [R_GO])
            loop.repo_root = repo
            assert run_to_exit(loop) == 0
        assert json.loads(rules.read_text())["file_classes"] == []
        assert "[records] the project's file-class rules not kept" in \
            (slice_dir / "plan_log.txt").read_text()


def kinds(slice_dir):
    return [(h["role"], h["round"], h.get("kind"))
            for h in load_state(slice_dir)["history"]]


def test_every_plan_row_says_when_its_pass_began_what_ran_it_and_its_kind():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert run_sessions(SessionLoop(slice_dir, [W_DONE, R_ISSUES])) == 4
        # a state from an older plugin: its first plugin and its old rows
        # stay as they are
        state = load_state(slice_dir)
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-reviewer", 1, None)]
        old = {k: state["history"][0][k] for k in (
            "ts", "role", "round", "outcome", "summary", "session",
            "transcript", "duration_s")}
        state.update(plugin_version="0.0.1", history=[old,
                                                       state["history"][1]])
        (slice_dir / "plan_state.json").write_text(json.dumps(state))
        assert run_sessions(SessionLoop(slice_dir, [W_DONE])) == 0
        state = load_state(slice_dir)
        assert state["plugin_version"] == "0.0.1"
        assert state["history"][0] == old
        assert kinds(slice_dir)[1:] == [("plan-reviewer", 1, None),
                                        ("plan-writer", 2, "review-fix")]
        for row in state["history"][1:]:
            assert (row["model"], row["effort"]) == \
                planning_basics.MODELS[row["role"]]
            assert row["plugin_version"] == OURS
            assert iso(row["started_at"]) <= iso(row["ts"])


def test_a_fold_pass_and_a_pass_after_questions_are_their_kinds():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        assert run_sessions(SessionLoop(slice_dir, [
            W_DONE, (*R_GO, sends(INCOMING)), took(seen)])) == 0
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-reviewer", 1, None),
                                    ("plan-writer", 2, "fold")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            assert run_sessions(SessionLoop(slice_dir, [W_Q])) == 4
        # the pass after the writer's own questions is the pass that asked
        assert run_sessions(SessionLoop(slice_dir, [W_DONE, R_GO])) == 0
        assert kinds(slice_dir) == [("plan-writer", 1, "first"),
                                    ("plan-writer", 2, "first"),
                                    ("plan-reviewer", 1, None)]


def test_a_plan_log_replaced_under_a_loop_has_the_rest_of_the_planning():
    """As a run's log.txt (test_run_state.py)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, was = make_slice(tmp), []

        def writes(loop):
            W_DONE[2](loop)
            was.append(replaced(loop.log_path))

        loop = ScriptedLoop(slice_dir, [(*W_DONE[:2], writes), R_GO])
        assert run_to_exit(loop) == 0
        log = (slice_dir / "plan_log.txt").read_text()
        assert log.startswith(THEIRS)
        assert "plan complete" in log
        with was[0] as old:
            assert "plan complete" not in old.read()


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
