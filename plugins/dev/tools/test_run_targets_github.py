"""Tests for run_targets — a GitHub repo as a Target, its clone faked.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_targets_github.py` or via pytest.
"""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_target  # noqa: E402
import plan_phases  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_driver import RunLoop, patched, run_loop  # noqa: E402
from testkit_github import fake_clone  # noqa: E402
from testkit_loop import ScriptedLoop, dry_run_repo  # noqa: E402
from testkit_slice import (  # noqa: E402
    GITHUB,
    make_sibling,
    make_slice,
    phase_section,
)

# -- GitHub repo targets (AIWF-22) ---------------------------------------------
#
# `Target: github:<owner>/<repo>` is cloned into the scratch root and is a
# sibling repo path from then on. The clone itself is github_target's (its own
# suite runs real git); here `ensure_clone` is faked onto a sibling-shaped dir.

def test_a_github_target_resolves_as_a_sibling_at_its_clone():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        clone, calls, patch = fake_clone(tmp)
        bare, _, bare_patch = fake_clone(Path(tmp) / "bare", manifest=False)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch:
            target = r._resolve_target(GITHUB)
        assert (target.name, target.kind) == (GITHUB, "sibling")
        assert target.git_root == target.gate_cwd == clone.resolve()
        assert target.gate_argv == ["kc", "project", "test"]
        assert calls == [(GITHUB, False)]
        with bare_patch:
            assert r._resolve_target(GITHUB).gate_argv is None
            assert r._resolve_target(GITHUB).git_root == bare.resolve()


def test_a_github_target_is_never_a_component_name():
    """`Creates:` names a component; a GitHub target is a repo."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        _, _, patch = fake_clone(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch:
            target = r._resolve_target(GITHUB, creates=[GITHUB])
        assert target.kind == "sibling"
        phases, _ = parse_plan("# p\n\n" + phase_section("1", "X", GITHUB)
                               + "\nCreates: " + GITHUB + "\n")
        assert plan_phases.creation_claim(phases, 0) == (None, None)


def test_the_runs_own_clone_is_resolved_owned_and_a_dry_run_reads_it():
    """A resume over the run's own clone must not sync it (its base holds
    the merged, unpushed phases) — and neither may a dry run started while
    that run is live, which holds no state of its own."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        clone, calls, patch = fake_clone(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch:
            r.state = {"bases": {str(clone.resolve()): "main"}}
            r._resolve_target(GITHUB)
            r.state = {}
            r._resolve_target(GITHUB)
            (slice_dir / "state.json").write_text(json.dumps(
                {"bases": {str(clone.resolve()): "main"}}))
            r._resolve_target(GITHUB)
        assert calls == [(GITHUB, True), (GITHUB, False), (GITHUB, True)]


# AIWF-48: a ledger phase commits to /work/scratch clones no phase targets, so
# none of them is in `bases`. A `github:` hold on one was synced, refused for
# the commits origin lacks, and bailed the run as a plan structure error.

HELD_GITHUB_PLAN = (f"# plan\n\n## Push holds\n\n- {GITHUB} — the ledger's\n\n"
                    + phase_section("1", "Ledger work", "../Sibling"))


def test_an_existing_held_github_clone_resolves_owned_with_no_bases():
    with tempfile.TemporaryDirectory() as tmp:
        make_sibling(tmp)
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(HELD_GITHUB_PLAN)
        clone, calls, patch = fake_clone(tmp)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out = io.StringIO()
        with patch:
            assert loop._push_holds(HELD_GITHUB_PLAN) == (
                {str(clone.resolve()): "the ledger's"}, [])
            with contextlib.redirect_stdout(out):
                try:
                    run_loop.cmd_dry_run(loop)
                except SystemExit as e:
                    raise AssertionError(
                        f"dry run must pass, exited {e.code}") from None
        assert calls == [(GITHUB, True), (GITHUB, True)]
        assert (f"  hold  {GITHUB}  root={clone.resolve()}  not pushed: "
                "the ledger's") in out.getvalue()


def test_a_held_github_clone_not_there_yet_is_cloned():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        clone, _, patch = fake_clone(tmp)
        shutil.rmtree(clone)
        calls = []

        def ensure(target, *, owned=False):
            calls.append((target, owned))
            (clone / ".git").mkdir(parents=True)
            return clone

        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch, patched(github_target, ensure_clone=ensure):
            assert r._push_holds(HELD_GITHUB_PLAN)[0] == {
                str(clone.resolve()): "the ledger's"}
        assert calls == [(GITHUB, False)]


def test_a_github_target_the_plan_also_holds_still_resolves_as_a_target():
    """`held` is the hold's resolution only: a phase's Target outside
    `bases` is synced as before, held or not."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(HELD_GITHUB_PLAN)
        _, calls, patch = fake_clone(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch:
            r.state = {}
            r._resolve_target(GITHUB)
        assert calls == [(GITHUB, False)]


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
