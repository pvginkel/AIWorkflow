"""Tests for run_gate.py — the checks a phase's gate runs beside the suites: the plugin's spec
check before them, on a phase of the spec repo, and the project's migration check after them.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
import loop_git  # noqa: E402
import plugin_install  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_gate import (  # noqa: E402
    BARE_ARGV,
    BARE_LINT_ARGV,
    MIGRATION_ARGV,
    KcExitLoop,
    gate_entry,
    gate_rows,
    outputs_of,
    spec_gate_run,
)
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import spec_check_cmd, spec_check_hint, specs_phase  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    MIGRATIONS_RC,
    component_argv,
    flat,
    lint_argv,
    load_state,
    make_slice,
    rc,
)

# -- a spec-repo phase's gate: the plugin's spec check (AIWF-68) -------------
#
# AnsibleSpecs has no manifest, script or CI, so every phase there wrote a
# throwaway check of its own, and the driver's gate had nothing to run. A
# phase on the spec repo is gated by the plugin's spec_check.py over what it
# changed since the review's base, then by the repo's own `kc project test`
# where the phase's tree has a manifest.

def spec_entry(work, outcome, base="base123"):
    return {"project": gate_commands.SPEC_CHECK_NAME,
            "cmd": spec_check_cmd(work, base), "outcome": outcome}


def test_a_spec_repo_phase_is_gated_by_the_spec_check_against_its_base():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL])
        assert code == 0 and not r.script
        check = gate_commands.spec_check_argv("base123", work)
        assert check == ["python3", str(plugin_install.TOOLS_DIR / "spec_check.py"),
                         "--base", "base123", str(work)]
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] \
            == [(check, work)]
        cmd = " ".join(check)
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_cmd"] == cmd
        assert ps["gate_projects"] == [spec_entry(work, "green")]
        assert ps["gate_green_commit"] == r.fake_git.head
        assert Path(ps["gate_green_log"]).read_text() \
            == f"=== the spec check: `{cmd}` ===\n{cmd}: exit 0\n"
        assert f"[P1] gate #1 running ({cmd})\n" \
            in (slice_dir / "log.txt").read_text()


def test_a_spec_repo_with_a_manifest_runs_its_own_gate_after_the_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], manifest=True)
        assert code == 0 and not r.script
        check = gate_commands.spec_check_argv("base123", work)
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] \
            == [(check, work), (BARE_ARGV, work)]
        cmd = " ".join(check)
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_cmd"] == "kc project test"
        # the repo's own lint beside its test (AIWF-105); the check none
        assert [(argv, cwd) for argv, cwd, _ in r.phase_lint_runs] \
            == [(BARE_LINT_ARGV, work)]
        assert ps["gate_projects"] == [
            spec_entry(work, "green"),
            {"project": "../specs", "cmd": "kc project test",
             "outcome": "green",
             "lint": {"cmd": "kc project lint", "outcome": "nothing_ran"}}]
        assert Path(ps["gate_green_log"]).read_text() == (
            f"=== the spec check: `{cmd}` ===\n{cmd}: exit 0\n"
            f"\n=== `kc project test` from {work} ===\n"
            "kc project test: exit 0\n"
            f"\n=== `kc project lint` from {work} ===\n"
            "kc project lint: exit 3\n")
        assert (f"[P1] gate #1 running ({cmd}, then kc project test, then "
                "kc project lint)\n") in (slice_dir / "log.txt").read_text()


def test_a_spec_gate_is_red_on_either_red_and_the_fix_round_names_it():
    def writers(loop):
        return [p for role, p in loop.prompts if role == "code-writer"]

    script = [V["exec_done"], FIXER_ISSUES, V["exec_done"],
              V["review_signoff"], *TAIL]
    # the check red: a fix round, told what went red and how to re-gate
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(tmp, script, [1, 1, 0])
        assert code == 0 and not r.script
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        fix = writers(r)[1]
        assert f"The gate went red on `{spec_check_cmd(work)}`;" in fix
        assert spec_check_hint(work) in fix
    # the check green, the repo's own red: red on that alone
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, script, [0, 1, 0, 1, 0, 0], manifest=True)
        assert code == 0 and not r.script
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]
        assert "The gate went red on `kc project test`;" in writers(r)[1]
    # both red: both ran, and both are named
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, script, [1, 1, 1, 1, 0, 0], manifest=True)
        assert code == 0
        assert len(r.phase_gate_runs) == 6
        assert (f"The gate went red on `{spec_check_cmd(work)}`, `kc project "
                "test`;") in writers(r)[1]
    # the repo's own ran nothing: green on the check, the repo unverified
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(
            tmp, [V["exec_done"], V["review_signoff"], *TAIL], [0, 3],
            manifest=True)
        assert code == 0 and not r.script
        ps = load_state(slice_dir)["phases"]["1"]
        assert [p["outcome"] for p in ps["gate_projects"]] \
            == ["green", "nothing_ran"]
        assert ps["gate_green_commit"] == r.fake_git.head
    # the check's usage error is the driver's bug, never a red
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, work, r, code = spec_gate_run(tmp, [V["exec_done"]], [2])
        assert code == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert f"`{spec_check_cmd(work)}` rejected its arguments" \
            in bail["details"]


def test_a_spec_check_red_is_never_asked_as_a_missing_service():
    """The spec repo's config may declare a service the pod does not run;
    a red of the check, which calls none, is a fix round all the same."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        (Path(tmp) / "specs" / ".kubecoder").mkdir()
        (Path(tmp) / "specs" / ".kubecoder" / "config.yaml").write_text(
            "services:\n  - use: postgres\n")
        specs_phase(slice_dir, tmp)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        with patched(kc_environment, running_services=set):
            assert run_to_exit(r) == 0
        assert not (slice_dir / "bailout.json").exists()
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]


def test_the_drivers_spec_gate_runs_the_real_check_on_the_phases_tree():
    """No scripted exit code: the driver's gate runs spec_check.py itself,
    in a real tree, and reads its exit code."""
    class RealCheckLoop(ScriptedLoop):
        _run_gate = RunLoop._run_gate

    with tempfile.TemporaryDirectory() as tmp, plain_git():
        slice_dir, repo = make_slice(tmp)
        work = Path(tmp) / "scratch" / "worktrees" / "specs" / "074-P1"
        work.mkdir(parents=True)
        (work / "README.md").write_text("# specs\n")
        sh(work, "init", "-q", "-b", "main")
        sh(work, "add", "-A")
        sh(work, "commit", "-qm", "base")
        base = sh(work, "rev-parse", "HEAD")
        r = RealCheckLoop(slice_dir, [], repo_root=repo)
        r.state = {"phases": {}, "history": []}
        specs = loop_git.spec_root_for(slice_dir)
        target = gate_commands.ResolvedTarget(
            "../specs", "sibling", specs, None, specs,
            manifest_gate=True).in_worktree(work)
        ps = r._phase_state("1")
        outputs = outputs_of(r)
        outputs.mkdir(parents=True)
        (work / "page.md").write_text("| a | b |\n|---|---|\n| 1 |\n")
        green, log = r._run_gate("1", ps, outputs, target, base)
        assert not green
        assert "page.md:3: a table row with 1 cell, its header 2\n" \
            in log.read_text()
        assert ps["gate_projects"] == [spec_entry(work, "red", base)]
        assert ps["gate_green_commit"] is None
        (work / "page.md").write_text("| a | b |\n|---|---|\n| 1 | 2 |\n")
        green, log = r._run_gate("1", ps, outputs, target, base)
        assert green
        assert (f"spec_check: clean — 1 file changed since {base[:12]}\n"
                in log.read_text())
        assert [h["outcome"] for h in r.state["history"]] == ["red", "green"]


# -- the migration check (AIWF-140) -------------------------------------------
#
# PilotApp slice 036's migrations from P1 and P5 reused the revision ids
# origin's already had, and no gate said so before the test phase's push. A
# project names where its migrations live and the command that checks their
# head in `.aiworkflowrc`; a phase whose diff adds one closes its gate with
# it.

def migration_entry(outcome):
    return {"project": gate_commands.MIGRATION_CHECK_NAME, "cmd": "heads-are-one",
            "outcome": outcome}


def test_a_phase_that_adds_a_migration_closes_its_gate_with_the_migration_check():
    """Red on its exit 1: a fix round naming it, then green. Run last, from
    the phase's tree, after the diff was asked for the files the phase adds
    under the project's globs; the reviewer's green names it and counts it
    as no project."""
    app = component_argv(PROJECT)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc() + MIGRATIONS_RC)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[0, 1, 0, 1, 0, 0])
        r.fake_git.diff_files = "db/versions/0024_two.py\n"
        assert run_to_exit(r) == 0 and not r.script
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] \
            == [(app, repo), (MIGRATION_ARGV, repo)] * 3
        assert [argv for argv, _, _ in r.phase_gate_order[:3]] \
            == [app, lint_argv(PROJECT), MIGRATION_ARGV]
        assert ("diff", "--name-only", "--no-renames", "--diff-filter=A",
                "base123..HEAD", "--", ":(top,glob)db/versions/*.py") \
            in [args for _, args in r.fake_git.calls]
        writers = [flat(p) for role, p in r.prompts if role == "code-writer"]
        assert ("and last, where the phase's diff adds a file under "
                "`db/versions/*.py`, the project's migration check "
                f"`heads-are-one` from {repo}, red on any exit but 0") \
            in writers[0]
        assert "The gate went red on `heads-are-one`;" in writers[1]
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"] == [gate_entry(PROJECT, "green"),
                                       migration_entry("green")]
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]
        assert ("\n=== the phase adds db/versions/0024_two.py under "
                "`migrations.paths`: the migration check `heads-are-one` from "
                f"{repo} ===\nsh -c heads-are-one: exit 1\n") \
            in (outputs_of(r) / "gate_r1.log").read_text()
        assert ("[P1] gate #1 running (kc project test --project app, then kc "
                "project lint --project app), then the migration check for "
                "the 1 migration(s) the phase adds: `heads-are-one`\n") \
            in (slice_dir / "log.txt").read_text()


def test_the_migration_check_runs_only_where_a_migration_is_added_and_never_makes_a_gate_green():
    app = component_argv(PROJECT)
    # no migration added, and no `[migrations]` at all: never run, and with
    # no table the diff is not even asked
    for config, files in ((rc() + MIGRATIONS_RC, ""),
                          (rc(), "db/versions/0024_two.py\n")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=config)
            r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                       *TAIL], repo_root=repo)
            r.fake_git.diff_files = files
            assert run_to_exit(r) == 0 and not r.script
            assert [argv for argv, _, _ in r.phase_gate_runs] == [app]
            assert load_state(slice_dir)["phases"]["1"]["gate_projects"] \
                == [gate_entry(PROJECT, "green")]
            asked = any("--diff-filter=A" in args
                        for _, args in r.fake_git.calls)
            assert asked == (config != rc())
            writer = next(p for role, p in r.prompts if role == "code-writer")
            assert ("migration check" in writer) == (config != rc())
    # a Target that ran nothing: the check's green leaves the gate empty
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc() + MIGRATIONS_RC)
        r = KcExitLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                   *TAIL], repo_root=repo,
                       gate_rcs=[3, 0, 3, 0])
        r.fake_git.diff_files = "db/versions/0024_two.py\n"
        assert run_to_exit(r) == 0 and not r.script
        assert {h["outcome"] for h in gate_rows(slice_dir)} == {"nothing_ran"}
        ps = load_state(slice_dir)["phases"]["1"]
        assert ps["gate_projects"][-1] == migration_entry("green")
        assert not ps.get("gate_green_commit")


def test_a_phase_whose_start_took_origin_over_the_slices_migrations_owes_the_check():
    """The phase adds no migration, but its start took origin over P1's: the
    gate closes with the check, red takes the phase's fix round — the
    check measured on the tree alone, since it has no run on the base — and
    the writer is told why it is owed."""
    app = component_argv(PROJECT)
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc() + MIGRATIONS_RC)
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[0, 1, 0, 1, 0, 0])
        r._sync_base = lambda phase_id, root, base: {
            "how": "rebased", "base": "main", "own": 1, "behind": 1,
            "migrations": ["db/versions/0023_mine.py"]}
        assert run_to_exit(r) == 0 and not r.script
        assert [(argv, cwd) for argv, cwd, _ in r.phase_gate_runs] \
            == [(app, repo), (MIGRATION_ARGV, repo)] * 3
        assert r.base_runs == []
        writers = [flat(p) for role, p in r.prompts if role == "code-writer"]
        owed = ("Origin's commits came in alongside the slice's own "
                "migrations (`db/versions/0023_mine.py`), so this phase's "
                "gate closes with the project's migration check even if this "
                "phase adds none")
        assert all(owed in w for w in writers)
        assert "The gate went red on `heads-are-one`;" in writers[1]
        assert ("\n=== origin came in at this phase's start over the slice's "
                "own migrations db/versions/0023_mine.py: the migration check "
                f"`heads-are-one` from {repo} ===\nsh -c heads-are-one: exit "
                "1\n") in (outputs_of(r) / "gate_r1.log").read_text()
        assert (", then the migration check, owed for the slice's own "
                "migrations origin came in over at the phase's start: "
                "`heads-are-one`\n") in (slice_dir / "log.txt").read_text()
        assert ("`heads-are-one` went red in 2 of 2 runs on the tree (the "
                "gate and its re-gate), and has no run on the merge base: "
                "what it checks is the phase's diff, so its red is the "
                "phase's.") in writers[1]
        assert load_state(slice_dir)["phases"]["1"]["gate_projects"][-1] \
            == migration_entry("green")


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
