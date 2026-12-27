"""Tests for close_out_slices — the stages of the slices beside this one, and the repositories
that the run touched and can push.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_close_out_slices.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_slices  # noqa: E402
import close_out_store  # noqa: E402
from close_out_store import ReportError  # noqa: E402
from testkit_close_out import (  # noqa: E402
    SEEDED_PLAN,
    STATE,
    _clear,
    _owed,
    fix_labels,
    make_slice,
    plan,
    route_of,
)


def test_slice_stages_carries_each_slice_still_to_run_with_its_stage():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=("012_later_slice", "013_running"))
        root = slice_dir.parent
        (root / "backlog" / "031_in_the_backlog" / "slice.md").write_text("the ask\n")
        plan(root / "013_running")
        for name in ("040_seeded", "041_header_only", "042_odd"):
            (root / "backlog" / name).mkdir()
        plan(root / "backlog" / "040_seeded", how="plan")
        # a header and `###` lines that are no phase heading are no phases: the
        # requirements heading its preparer seeded, and no phase yet
        (root / "backlog" / "041_header_only" / "plan.md").write_text(
            "# Plan\n\n## Requirements\n\n## P1 — not a phase\n### P1 - hyphen\n")
        # a plan.md that cannot be read has no phases
        (root / "backlog" / "042_odd" / "plan.md").mkdir()
        to_run = {n: stage for n, stage in close_out_slices.slice_stages(slice_dir).items()
                  if stage[1] in ("planned", "planning", "unplanned")}
        assert to_run == {
            12: ("012", "unplanned"), 13: ("013", "planned"), 31: ("031", "unplanned"),
            40: ("040", "planned"), 41: ("041", "planning"), 42: ("042", "unplanned")}
        assert close_out_slices.slice_stages(Path(tmp) / "007_x") is None


def test_a_plan_md_its_preparer_seeded_with_no_phase_is_planning():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, later=())
        backlog = slice_dir.parent / "backlog"
        plans = {
            "061_seeded": SEEDED_PLAN,
            "062_phased": SEEDED_PLAN + "\n### P1 — the phase\n\nTarget: app\n",
            "063_no_heading": "# Slice 063\n\n## Task shape\n\nOne phase.\n",
            "064_fenced": "# Slice 064\n\n````\n## Requirements / rulings\n```\n````\n",
            "065_run": SEEDED_PLAN,
            "066_after_a_fence": "# Slice 066\n\n```\nx\n```\n\n## Requirements\n",
        }
        for name, text in plans.items():
            (backlog / name).mkdir()
            (backlog / name / "slice.md").write_text("the ask\n")
            (backlog / name / "plan.md").write_text(text)
        plan(backlog / "065_run")
        (backlog / "031_in_the_backlog" / "slice.md").write_text("the ask\n")
        stages = close_out_slices.slice_stages(slice_dir)
        # seeded, no phase: planning; a phase or a state.json wins: planned
        assert stages[61] == ("061", "planning")
        assert stages[66] == ("066", "planning")
        assert (stages[62], stages[65]) == (("062", "planned"), ("065", "planned"))
        # no rulings heading, or one only in a fence, and a slice.md alone: unplanned
        assert stages[63] == ("063", "unplanned")
        assert stages[64] == ("064", "unplanned")
        assert stages[31] == ("031", "unplanned")


def test_touched_repos_are_the_roots_of_the_state():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        assert close_out_slices.touched_repos(slice_dir) is None
        (slice_dir / "state.json").write_text(json.dumps({"phases": {}}))
        assert close_out_slices.touched_repos(slice_dir) is None
        (slice_dir / "state.json").write_text(json.dumps(STATE))
        # with the spec repo the slice folder sits in (make_slice's `specs`)
        assert close_out_slices.touched_repos(slice_dir) == {"KubeCoder", "KubeCoderSpecs", "specs"}


def test_touched_repos_add_the_repos_the_plans_pending_phases_target():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        state = slice_dir / "state.json"
        # the plan's targets alone: no phase has landed yet
        state.write_text(json.dumps({"phases": {}, "target_roots": [
            "/work/KubeCoderSpecs", "/work/scratch/ElasticsearchDeploy"]}))
        assert close_out_slices.touched_repos(slice_dir) == {
            "KubeCoderSpecs", "ElasticsearchDeploy", "specs"}
        # with the landed roots: the union
        state.write_text(json.dumps({**STATE, "target_roots": [
            "/work/KubeCoder", "/work/scratch/ElasticsearchDeploy"]}))
        assert close_out_slices.touched_repos(slice_dir) == {
            "KubeCoder", "KubeCoderSpecs", "ElasticsearchDeploy", "specs"}
        # an empty list, or junk in it, adds nothing — and names no root alone
        state.write_text(json.dumps({**STATE, "target_roots": []}))
        assert close_out_slices.touched_repos(slice_dir) == {"KubeCoder", "KubeCoderSpecs", "specs"}
        state.write_text(json.dumps({"phases": {}, "target_roots": ["", None, 3]}))
        assert close_out_slices.touched_repos(slice_dir) is None
        state.write_text(json.dumps({"phases": {}, "target_roots": "/work/KubeCoder"}))
        assert close_out_slices.touched_repos(slice_dir) is None


def test_touched_repos_add_the_spec_repo_the_slice_folder_sits_in():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "PilotAppSpecs" / "slices" / "completed" / "030_x"
        slice_dir.mkdir(parents=True)
        state = slice_dir / "state.json"
        # the doc phase and the wrap-up commit to it, though no phase landed there
        state.write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}},
            "4": {"landed": {"root": "/work/PilotProjects"}}}, "target_roots": []}))
        assert close_out_slices.touched_repos(slice_dir) == {
            "PilotApp", "PilotProjects", "PilotAppSpecs"}
        # it never stands alone: a state that names nothing, or none, is still None
        state.write_text(json.dumps({"phases": {}, "target_roots": []}))
        assert close_out_slices.touched_repos(slice_dir) is None
        state.unlink()
        assert close_out_slices.touched_repos(slice_dir) is None
        # a slice folder without a `slices` ancestor adds none
        bare = Path(tmp) / "PilotAppSpecs" / "030_x"
        bare.mkdir()
        (bare / "state.json").write_text(json.dumps({"phases": {
            "1": {"landed": {"root": "/work/PilotApp"}}}}))
        assert close_out_slices.touched_repos(bare) == {"PilotApp"}


def test_what_the_slice_can_push_is_not_where_it_worked():
    """Every phase targets Lib, one of them committed in Deploy beside it, which
    the run cannot push, and App is the primary repo, which has the docs alone.
    A sensitive entry on App is owed before the push and is no fix of the
    wrap-up's; one on Deploy is the other way round."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        for repo in ("App", "Deploy", "Lib", "Elsewhere"):                 # B1 to B4
            close_out_store.append_entry(slice_dir, "defect", "h", "b", consequence="c",
                                         labels=fix_labels(area="sensitive", repo=repo))
        state = {"bases": {"/work/App": "main", "/work/Lib": "main",
                           f"{tmp}/specs": "main"},
                 "phases": {"1": {"landed": {"root": "/work/Lib"},
                                  "outside_commits": [
                                      {"repo": "/work/Deploy", "sha": "a1b2c3d"},
                                      {"repo": "", "sha": "a1b2c3d"}, {}, "a1b2c3d", None]},
                            "2": {"outside_commits": None}}}
        (slice_dir / "state.json").write_text(json.dumps(state))
        assert close_out_slices.touched_repos(slice_dir) == {"Lib", "Deploy", "specs"}
        assert close_out_slices.pushed_repos(slice_dir) == {"App", "Lib", "specs"}
        assert set(_owed(slice_dir)) == {"B1", "B3"}
        assert [route_of(slice_dir, eid)[0] for eid in ("B1", "B2", "B3", "B4")] == [
            "card:table", "wrap-up:fix-or-card", "wrap-up:fix-or-card", "card:table"]
        # what is owed can be cleared, and what is not cannot
        _clear(slice_dir, "B1", "push")
        assert set(_owed(slice_dir)) == {"B3"}
        try:
            _clear(slice_dir, "B2", "push")
            raise AssertionError("nothing to clear")
        except ReportError as e:
            assert "a repository the slice can push" in str(e)
        # a run that has begun and landed nothing pushes what it has a base of
        (slice_dir / "state.json").write_text(json.dumps({"bases": state["bases"]}))
        assert close_out_slices.pushed_repos(slice_dir) == {"App", "Lib", "specs"}
        assert close_out_slices.touched_repos(slice_dir) is None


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
