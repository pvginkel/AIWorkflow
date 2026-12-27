"""Tests for run_github.py: a phase in a GitHub repo's scratch clone, the ruling it needs where
the clone has no gate, and the clone's removal at the run's end.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_github.py` or via pytest.
"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_store  # noqa: E402
import loop_git  # noqa: E402
from testkit_driver import RunLoop, run_loop  # noqa: E402
from testkit_github import fake_clone  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, dry_run_repo, run_to_exit  # noqa: E402
from testkit_slice import (  # noqa: E402
    GITHUB,
    adds_manifest,
    load_report,
    load_state,
    make_slice,
    phase_section,
    ruled_plan,
)


def clone_headline(clone):
    return (f"The driver left a scratch clone at {clone.resolve()} "
            f"(`Target: {GITHUB}`)")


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


def _git_in(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_the_run_removes_a_scratch_clone_with_nothing_of_its_own():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        bare = root / "remote.git"
        _git_in(root, "init", "--bare", "-b", "main", str(bare))
        clones = {}
        for name in ("Clean", "Ahead", "Dirty"):
            clone = root / "scratch" / name
            _git_in(root, "clone", str(bare), str(clone))
            _git_in(clone, "config", "user.email", "t@t")
            _git_in(clone, "config", "user.name", "t")
            (clone / "f").write_text(name)
            _git_in(clone, "add", "f")
            _git_in(clone, "commit", "-m", name)
            clones[name] = clone
        _git_in(clones["Clean"], "push", "origin", "HEAD:refs/heads/clean")
        _git_in(clones["Clean"], "fetch", "origin")
        (clones["Dirty"] / "f").write_text("changed")
        _git_in(clones["Dirty"], "push", "origin", "HEAD:refs/heads/dirty")
        _git_in(clones["Dirty"], "fetch", "origin")
        assert loop_git.scratch_clone_findings(clones["Clean"]) == []
        assert loop_git.scratch_clone_findings(clones["Ahead"]) == [
            "1 commit(s) on its branches are on no remote"]
        assert loop_git.scratch_clone_findings(clones["Dirty"]) == [
            "its tree has changes"]

        slice_dir, repo = make_slice(tmp)
        close_out_store.init_report(slice_dir)
        loop = ScriptedLoop(slice_dir, [], repo_root=repo)
        loop.state = {"scratch_clones_reported": [str(c) for c in clones.values()]}
        for clone in clones.values():
            close_out_store.append_entry(
                slice_dir, "event", f"The driver left a scratch clone at {clone} "
                f"(`Target: github:acme/{clone.name}`)", "b", consequence="none")
        loop._remove_scratch_clones()
        assert not clones["Clean"].exists()
        assert clones["Ahead"].is_dir() and clones["Dirty"].is_dir()
        notes = {e["headline"].split("scratch/")[1].split(" ")[0]:
                 " ".join(e["notes"][-1]["text"])
                 for e in json.loads((slice_dir / "close-out.json").read_text())["entries"]}
        assert notes["Clean"].startswith("Removed by the run loop at the run's end")
        assert notes["Ahead"] == ("Left in place at the run's end: 1 commit(s) on its "
                                  "branches are on no remote.")
        assert notes["Dirty"] == "Left in place at the run's end: its tree has changes."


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
