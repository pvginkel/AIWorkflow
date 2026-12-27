"""Tests for run_phase.py: the plan's phases run front to back, each to its stamp.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_slice import load_state, make_slice  # noqa: E402

# -- the phase loop -----------------------------------------------------------

def test_happy_path_two_phases():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First"), ("2", "Second")])
        script = [V["exec_done"], V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script, "not every scripted verdict was consumed"
        state = load_state(slice_dir)
        assert state["run_phase"] == "done"
        assert state["phases"]["1"]["status"] == "merged"
        assert state["phases"]["2"]["status"] == "merged"
        # one gate run per phase, green, ff-merges, driver stamps
        assert r.gate_calls == [("1", True), ("2", True)]
        merges = r.fake_git.mutations("merge")
        phase_merges = [c for _, c in merges if any(
            f"phase/074-P{p}" in a for p in ("1", "2") for a in c)]
        assert len(phase_merges) == 2
        assert all("--ff-only" in c for _, c in merges)
        plan = (slice_dir / "plan.md").read_text()
        assert plan.count("✅ DONE") == 2
        # the stamp is committed in the specs repo, plan.md staged by name;
        # the only other driver commit there is the close-out report's
        # creation, its store staged by name too
        specs = r.fake_git.specs_ops()
        adds = [c for c in specs if c[2] == "add"]
        commits = [c for c in specs if c[2] == "commit"]
        assert [[Path(a).name for a in c[3:]] for c in adds] == \
            [["close-out.json"], ["plan.md"], ["plan.md"]]
        assert any("stamp P1 done" in " ".join(c) for c in commits)
        assert any("close-out report" in " ".join(c) for c in commits)
        assert not (slice_dir / "bailout.json").exists()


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
