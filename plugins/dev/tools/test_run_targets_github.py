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

import close_out_store  # noqa: E402
import github_target  # noqa: E402
import plan_phases  # noqa: E402
from plan_phases import parse_plan  # noqa: E402
from testkit_driver import RunLoop, patched, run_loop  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, dry_run_repo, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    GITHUB,
    adds_manifest,
    load_report,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
    ruled_plan,
)

# -- GitHub repo targets (AIWF-22) ---------------------------------------------
#
# `Target: github:<owner>/<repo>` is cloned into the scratch root and is a
# sibling repo path from then on. The clone itself is github_target's (its own
# suite runs real git); here `ensure_clone` is faked onto a sibling-shaped dir.

def fake_clone(tmp, manifest=True):
    """(the clone, the `ensure_clone` calls as (target, owned), the patch)
    — a GitHub Target resolving to a checkout under a tmp scratch root."""
    scratch = Path(tmp) / "scratch"
    clone = scratch / "Widget"
    (clone / ".git").mkdir(parents=True)
    if manifest:
        (clone / ".kubecoder").mkdir()
        (clone / ".kubecoder" / "project.yaml").write_text("projects: []\n")
    calls = []

    def ensure(target, *, owned=False):
        calls.append((target, owned))
        return clone

    return clone, calls, patched(github_target, SCRATCH_ROOT=scratch,
                                 ensure_clone=ensure)


def clone_headline(clone):
    return (f"The driver left a scratch clone at {clone.resolve()} "
            f"(`Target: {GITHUB}`)")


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


def test_a_github_phase_runs_in_its_clone_and_reports_it_once():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First", GITHUB), ("2", "Second", GITHUB)])
        clone, _, patch = fake_clone(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        with patch:
            assert run_to_exit(r) == 0
            branch_ops = [root for root, c in r.fake_git.calls
                          if c[0] == "checkout"
                          and any("phase/074-P" in a for a in c)]
            assert branch_ops and all(str(root) == str(clone.resolve())
                                      for root in branch_ops)
            report = load_report(slice_dir)
            assert report.count(clone_headline(clone)) == 1
            # an event that describes no problem: the record, nothing asked
            record = report[report.index("\n## Record\n"):]
            assert f"### E1 — {clone_headline(clone)}\n" in record
            entry = next(e for e in json.loads(
                (slice_dir / "close-out.json").read_text())["entries"]
                if e["headline"] == clone_headline(clone))
            assert entry["kind"] == "event" and entry["proposal"] is None
            assert entry["labels"] == dict.fromkeys(
                ("trigger", "impact", "signal"), "none")
            assert entry["consequence"].startswith("none — the clone is where")
            assert (entry["evidence"], entry["author"]) == (
                "witnessed", "the driver's target resolution")
            body = " ".join(entry["body"])
            assert f"`Target: {GITHUB}`" in body
            assert ("The run loop removes it at the run's end when its tree is "
                    "clean and every commit on its branches is on origin, and "
                    "says so under this entry") in body
            # the run's end looked at it: a clone git cannot read stays
            assert clone.is_dir()
            assert entry["notes"][-1]["by"] == "the run loop"
            assert " ".join(entry["notes"][-1]["text"]).startswith(
                "Left in place at the run's end: `git status` failed")
            assert load_state(slice_dir)["scratch_clones_reported"] == [
                str(clone.resolve())]
            assert close_out_store.live_entries(slice_dir, "Outstanding actions") == []
            assert close_out_store.prerun_actions(slice_dir) == []
            # a later run whose state lost the record finds the entry
            again = ScriptedLoop(slice_dir, [], repo_root=repo)
            again.state = {"bases": {}}
            again._report_scratch_clone(again._resolve_target(GITHUB))
            assert load_report(slice_dir).count(clone_headline(clone)) == 1


def test_a_github_phase_with_no_manifest_and_no_gate_ruling_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=[("1", "First", GITHUB)])
        _, _, patch = fake_clone(tmp, manifest=False)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        with patch:
            assert run_to_exit(r) == 4
            assert r.spawned == [], "nothing dispatched on an ungated clone"
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "plan_doc" and bail["question"] is True
            assert "has no `.kubecoder/project.yaml`" in bail["details"]
            assert (f"`- gate {GITHUB} — <substitute or none> — <why>`"
                    in bail["details"])

            # the operator's gate ruling lifts it
            ruled_plan(slice_dir, f"gate {GITHUB} — none — no suite there",
                       body=phase_section("1", "First", GITHUB))
            r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                          *TAIL], resume=True, repo_root=repo)
            assert run_to_exit(r2) == 0
            assert load_state(slice_dir)["phases"]["1"]["status"] == "merged"


def test_a_github_phase_that_adds_the_manifest_runs_gated_by_it():
    """`Creates:` on a GitHub Target whose clone has no manifest is the
    phase writing one: it runs with no gate ruling and is gated by what it
    wrote. One that did not write it is a phase nothing verifies, so the
    gate stops the run on the operator's question, as the check before the
    writer stops an undeclared one (AIWF-77)."""
    phases = [("1", "Bootstrap", GITHUB, False, "Creates: root\n")]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=phases)
        clone, _, patch = fake_clone(tmp, manifest=False)
        writer = ("code-writer", {"outcome": "done", "summary": "built"},
                  adds_manifest(clone))
        r = ScriptedLoop(slice_dir, [writer, V["review_signoff"], *TAIL],
                         repo_root=repo)
        with patch:
            assert run_to_exit(r) == 0
        assert r.gate_calls == [("1", True)]
        assert r.gate_cwds == [clone.resolve()]
        assert load_state(slice_dir)["phases"]["1"]["status"] == "merged"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, phases=phases)
        _, _, patch = fake_clone(tmp, manifest=False)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        with patch:
            assert run_to_exit(r) == 4
        assert [s[0] for s in r.spawned] == ["code-writer"]
        assert r.gate_calls == [], "nothing passed unverified"
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"], bail["phase"]) == (
            "plan_doc", True, "1")
        assert "has no `.kubecoder/project.yaml`" in bail["details"]
    # the dry run reads the declaration the same way
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_github(tmp, body="Creates: root\n")
    assert code is None, err
    assert "gate: kc project test (gated once P1 adds the manifest)" in out
    assert "is cloned at" not in err


def dry_run_github(tmp, *rulings, manifest=False, body=""):
    """(exit code or None, stdout, stderr) of a dry run over a one-phase
    plan targeting GITHUB, its phase's body `body`."""
    root = dry_run_repo(tmp)
    slice_dir, _ = make_slice(tmp, repo=False)
    ruled_plan(slice_dir, *rulings,
               body=phase_section("1", "X", GITHUB, body=body))
    _, _, patch = fake_clone(tmp, manifest=manifest)
    loop = RunLoop(slice_dir, resume=False)
    loop.repo_root = root
    out, err = io.StringIO(), io.StringIO()
    code = None
    with patch, contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        try:
            run_loop.cmd_dry_run(loop)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def test_a_dry_run_lists_an_ungated_github_target_as_a_plan_problem():
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err = dry_run_github(tmp)
    assert code == 2
    assert f"target={GITHUB} [sibling]" in out
    assert "gate: (no deterministic gate)" in out
    assert f"phase P1: Target `{GITHUB}` is cloned at" in err
    assert f"`- gate {GITHUB} — <substitute or none> — <why>`" in err


def test_a_dry_run_passes_a_github_target_a_ruling_or_a_manifest_gates():
    with tempfile.TemporaryDirectory() as tmp:
        ruled = dry_run_github(tmp, f"gate {GITHUB} — none — no suite")
    with tempfile.TemporaryDirectory() as tmp:
        manifest = dry_run_github(tmp, manifest=True)
    assert ruled[0] is None, ruled[2]
    assert f"  ruling  gate {GITHUB}" in ruled[1]
    assert manifest[0] is None, manifest[2]
    assert "gate: kc project test" in manifest[1]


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
