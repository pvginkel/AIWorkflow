"""Tests for planning_incoming: a ruling from a sibling slice folded into the plan.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_incoming.py` or via pytest.
"""

import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    INCOMING,
    PHASE_BLOCK,
    PLAN_HEADER,
    R_GO,
    R_ISSUES,
    W_DONE,
    DirtyGitLoop,
    RealGitLoop,
    ScriptedLoop,
    load_state,
    make_slice,
    quiet,
    run_to_exit,
    send,
    sends,
    took,
)

# -- a ruling from a sibling slice (AIWF-169) -----------------------------------
#
# Another slice's planning that rules a change to this slice while its loop
# runs commits it as incoming_rulings.md in this folder: this plan.md is the
# writer's. The loop folds it into the rulings section before every writer
# pass, and once more at the end, where one more writer pass takes it in.

SECOND = INCOMING.replace("038", "041").replace("the queue", "a batch")


def folded(*rulings):
    """PLAN_HEADER with `rulings` at the end of its rulings section."""
    return PLAN_HEADER.replace(
        "verbatim.\n\n## Ordering",
        "verbatim.\n\n" + "\n".join(rulings) + "\n## Ordering")


def rulings_log(slice_dir):
    return [line.split("] ", 1)[1] for line in
            (slice_dir / "plan_log.txt").read_text().splitlines()
            if "[rulings]" in line]


def test_a_sibling_slices_ruling_is_folded_in_before_the_first_writer_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "\n  \n" + INCOMING + "\n\n")
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen), R_GO])
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING)]
        assert not (slice_dir / "incoming_rulings.md").exists()
        rulings = str(loop.slice_dir / "incoming_rulings.md")
        plan = str(loop.plan_path)
        assert [c for c in loop.git_calls if c[0] in ("rm", "add", "commit")] \
            == [("add", str(loop.slice_dir / "close-out.json")),
                ("commit", "-m", "slice 099: close-out report"),
                ("rm", "-q", "--", rulings), ("add", "--", plan),
                ("commit", "-m", "slice 099: fold 1 ruling from slice 038 "
                 "into plan.md's rulings", "--", rulings, plan)]
        state = load_state(slice_dir)
        [row] = state["folded_rulings"]
        assert row == {"ts": row["ts"], "commit": "sha123", "rulings": 1,
                       "from": ["038"], "before": "plan-writer r1"}
        assert "fold_pass" not in state
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md folded into plan.md's rulings "
            "section before plan-writer r1: 1 ruling from slice 038 — commit "
            "sha123"]
        assert [s[0] for s in loop.spawned] == ["plan-writer", "plan-reviewer"]


def test_a_sibling_slices_ruling_is_folded_in_before_the_fix_pass():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert quiet(ScriptedLoop(slice_dir, [W_DONE, R_ISSUES]))[0] == 4
        send(slice_dir)
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen)])
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING) + PHASE_BLOCK]
        assert loop.spawned == [("plan-writer", 2, "done")]
        assert loop.prompts[0][1].startswith(
            "The operator has ruled on the plan-reviewer's findings")
        assert [r["before"] for r in load_state(slice_dir)["folded_rulings"]] \
            == ["plan-writer r2"]


def test_a_ruling_folded_in_at_the_end_takes_one_more_writer_pass_then_done():
    """The review is behind the plan: the fold sends it through one fix
    pass, unreviewed, and back to done; a file arriving during that pass
    takes another, and none after it takes none."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        seen = []
        loop = ScriptedLoop(slice_dir, [
            W_DONE, (*R_GO, sends(INCOMING)),
            took(seen, then=sends(SECOND)), took(seen)])
        assert run_to_exit(loop) == 0
        assert loop.spawned == [("plan-writer", 1, "done"),
                                ("plan-reviewer", 1, "go"),
                                ("plan-writer", 2, "done"),
                                ("plan-writer", 3, "done")]
        assert seen == [folded(INCOMING) + PHASE_BLOCK,
                        folded(INCOMING, SECOND) + PHASE_BLOCK]
        prompt = loop.prompts[2][1]
        assert prompt.startswith(
            "Rulings another slice's planning sent were folded into the "
            "rulings section\nof slice 099_test_slice's plan.md after its "
            "review. Slice folder: ")
        assert "plan_review_r1.md" in prompt
        state = load_state(slice_dir)
        assert (state["phase"], state["review_rounds"],
                 state["exit"]["code"]) == ("done", 1, 0)
        assert "fold_pass" not in state
        assert [(r["before"], r["from"]) for r in state["folded_rulings"]] \
            == [("exit", ["038"]), ("exit", ["041"])]
        assert {s["code"]: s.get("why") for s in state["progress"]}[
            "write-2"] == "Follows 1 ruling from slice 038, folded in after " \
                          "the review"
        assert rulings_log(slice_dir).count(
            "[rulings] folded after the review — one more plan-writer fix "
            "pass takes them in, unreviewed") == 2


def test_a_heading_in_the_incoming_rulings_bails_naming_the_file_and_line():
    """A fenced block's `#` is no heading; one outside it is refused before
    anything is written. A plan without the rulings section is refused
    too."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "```\n# a shell comment\n```\n" + INCOMING
             + "\n## From slice 038's planning\n")
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            f"{loop.slice_dir / 'incoming_rulings.md'} holds a Markdown "
            "heading on line 9: `## From slice 038's planning` — ")
        assert (slice_dir / "plan.md").read_text() == PLAN_HEADER
        assert (slice_dir / "incoming_rulings.md").exists()
        assert not [c for c in loop.git_calls if c[0] == "rm"]
        assert load_state(slice_dir)["writer_rounds"] == 0
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            PLAN_HEADER.replace("## Requirements / rulings", "## Rulings"))
        send(slice_dir)
        loop = ScriptedLoop(slice_dir, [])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert (bail["reason"], bail["details"]) == (
            "protocol_failure",
            f"{loop.plan_path} has no `## Requirements / rulings` section for "
            f"{loop.slice_dir / 'incoming_rulings.md'} to fold into — "
            "restore it and rerun")


def test_an_empty_incoming_rulings_is_deleted_and_committed_folding_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir, "\n\n")
        seen = []
        loop = ScriptedLoop(slice_dir, [took(seen), R_GO])
        assert run_to_exit(loop) == 0
        assert seen == [PLAN_HEADER]
        rulings = str(loop.slice_dir / "incoming_rulings.md")
        assert ("commit", "-m", "slice 099: drop an empty incoming_rulings.md",
                "--", rulings) in loop.git_calls
        assert not [c for c in loop.git_calls
                    if c[:2] == ("add", "--")]
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md is empty — deleted, nothing folded "
            "— commit sha123"]


def test_an_uncommitted_incoming_rulings_is_left_and_trips_no_cleanliness_check():
    """A file its sender is still writing is neither the loop's to commit
    nor its writer's work left uncommitted: the start passes it by, and so
    does every check after a dispatch (`_slice_dirty_paths`)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        send(slice_dir)
        loop = DirtyGitLoop(slice_dir, [W_DONE, R_GO],
                            porcelain="?? specs/099/incoming_rulings.md\0")
        assert loop._slice_dirty_paths() == []
        assert run_to_exit(loop) == 0
        assert (slice_dir / "incoming_rulings.md").read_text() == INCOMING
        assert not [c for c in loop.git_calls if c[0] == "rm"]
        assert "folded_rulings" not in load_state(slice_dir)
        assert rulings_log(slice_dir) == [
            "[rulings] incoming_rulings.md is untracked — left alone this "
            "time: the loop folds only a file its sender committed"] * 2
        loop.porcelain = " M specs/099/incoming_rulings.md\0"
        loop.state = load_state(slice_dir)
        assert loop._fold_incoming("exit") is None
        assert rulings_log(slice_dir)[-1].startswith(
            "[rulings] incoming_rulings.md has uncommitted changes (M) — ")


def test_the_folds_commit_holds_the_file_and_the_plan_alone():
    """The spec tree is shared: what another session staged there stays
    staged, out of the fold's commit."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        specs = Path(tmp) / "specs"
        slice_dir = make_slice(specs)
        close_out_store.init_report(slice_dir)
        send(slice_dir)
        sh(specs, "init", "-q", "-b", "main")
        sh(specs, "add", "-A")
        sh(specs, "commit", "-qm", "init")
        (specs / "theirs.md").write_text("another session's\n")
        sh(specs, "add", "--", "theirs.md")
        seen = []
        loop = RealGitLoop(slice_dir, [took(seen), R_GO])
        loop._push_spec = lambda: None
        assert run_to_exit(loop) == 0
        assert seen == [folded(INCOMING)]
        assert sh(specs, "log", "-1", "--format=%s") == (
            "slice 099: fold 1 ruling from slice 038 into plan.md's rulings")
        assert sh(specs, "show", "--name-status", "--format=",
                  "HEAD").splitlines() == [
            "D\t099_test_slice/incoming_rulings.md",
            "M\t099_test_slice/plan.md"]
        assert sh(specs, "show", "HEAD:099_test_slice/plan.md") == \
            folded(INCOMING).rstrip("\n")
        assert sh(specs, "diff", "--cached", "--name-only") == "theirs.md"
        assert load_state(slice_dir)["folded_rulings"][0]["commit"] == \
            sh(specs, "rev-parse", "HEAD")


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
