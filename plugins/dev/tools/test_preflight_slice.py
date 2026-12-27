"""Tests for preflight_slice, the checks that need `--slice`: the folder it names; the repos its
plan targets, which then block the sync under plan; a pending phase's Target that config.yaml
declares and the pod has not cloned, which fails plan and run, where one that kc cannot place does
not; and a slice whose `slice.md` front matter `needs:` a slice that has not completed.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_slice.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_target  # noqa: E402
import preflight  # noqa: E402
import preflight_slice  # noqa: E402
import preflight_sync  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    CONFLICT,
    _checkout,
    _main,
    a_config,
    a_spec_repo,
    cloning_main,
    declared,
    failure_of,
    fake_subprocess,
    passed_over,
    planned,
    refused,
    repo_rules,
    run_main,
    scripted_subprocess,
    stubbed,
    synced,
)

PLAN = """# Slice 007 — the widget

### P1 — the widget's model ✅ DONE
Target: {target}

### P2 — a malformed repo Target, the plan loop's to name
Target: github:not-a-repo
"""


def a_slice_layout(tmp, target):
    """work/App (the target repo) and work/Sib beside it, and a spec repo
    holding slice 007, whose plan's (done) P1 targets `target`. Returns
    (app, sib, cfg)."""
    work = Path(tmp) / "work"
    app, sib = _checkout(work / "App"), _checkout(work / "Sib")
    spec = a_spec_repo(work, "007_widget")
    (spec / "slices" / "007_widget" / "plan.md").write_text(
        PLAN.format(target=target))
    return app, sib, a_config(spec_repo=spec)


def test_a_slice_whose_plan_targets_a_sibling_makes_that_sibling_block():
    """`--slice`: a sibling a Target names — a done phase's counts too — is
    one the plan may touch, so its refusal fails planning as under run."""
    with tempfile.TemporaryDirectory() as tmp:
        app, sib, cfg = a_slice_layout(tmp, "../Sib")
        strict = preflight_slice.strict_repos(app, cfg, "7")
        assert strict == {app.resolve(), cfg.spec_repo.resolve(),
                          sib.resolve()}
        subproc = scripted_subprocess(repo_rules("2\t3", first=[
            ((str(sib), "rebase", "@{u}"), CONFLICT)]))
        with synced(subproc, roots=(app, sib)):
            code, message = refused(preflight_sync.check_synced, app, cfg, strict)
    assert code == 1 and "`Sib`" in message and "do not rebase" in message


def test_a_slice_whose_plan_targets_a_github_repo_makes_its_scratch_clone_block():
    with tempfile.TemporaryDirectory() as tmp:
        app, sib, cfg = a_slice_layout(tmp, "github:acme/Widget")
        scratch = Path(tmp) / "work" / "scratch"
        clone = _checkout(scratch / "Widget")
        with patched(github_target, SCRATCH_ROOT=scratch):
            strict = preflight_slice.strict_repos(app, cfg, "7")
        assert strict == {app.resolve(), cfg.spec_repo.resolve(),
                          clone.resolve()}
        subproc = scripted_subprocess(repo_rules("2\t3", first=[
            ((str(clone), "rebase", "@{u}"), CONFLICT)]))
        with synced(subproc, roots=(app, sib, clone)):
            code, message = refused(preflight_sync.check_synced, app, cfg, strict)
    assert code == 1 and "`Widget`" in message


def test_a_slice_whose_plan_targets_a_component_leaves_the_siblings_warned():
    """A `kc project list` component is taken to live in the target repo —
    a component in a sibling is not looked up — so a sibling's refusal is
    still only a warning."""
    with tempfile.TemporaryDirectory() as tmp:
        app, sib, cfg = a_slice_layout(tmp, "frontend")
        strict = preflight_slice.strict_repos(app, cfg, "7")
        assert strict == {app.resolve(), cfg.spec_repo.resolve()}
        subproc = scripted_subprocess(repo_rules("2\t3", first=[
            ((str(sib), "rebase", "@{u}"), CONFLICT)]))
        said = planned(subproc, (app, sib), strict=strict, cfg=cfg)
    passed_over(said, "Sib")


def test_a_slice_number_finds_its_zero_padded_folder_and_a_path_is_taken_as_given():
    """The number the brief names, the folder's name a skill's `<slice>` is
    read as, and its path all find the one folder."""
    with tempfile.TemporaryDirectory() as tmp:
        _, _, cfg = a_slice_layout(tmp, "../Sib")
        folder = cfg.spec_repo / "slices" / "007_widget"
        for given in ("7", "007", "007_widget", str(folder)):
            assert preflight_slice.find_slice(cfg, given) == folder, given


def test_a_slice_that_names_no_folder_fails():
    """Exit 1, naming what was looked for and where."""
    with tempfile.TemporaryDirectory() as tmp:
        app, _, cfg = a_slice_layout(tmp, "../Sib")
        code, message = refused(preflight_slice.strict_repos, app, cfg, "8")
    assert code == 1
    assert "`--slice 8`" in message and "8 or 008" in message
    assert str(cfg.spec_repo) in message and "slices/backlog/" in message


def test_plan_hands_the_sync_its_strict_repos_and_run_hands_it_none():
    """main's wiring: under plan the target and spec repos block, plus what
    the `--slice` plan targets; under run every repo does (None), `--slice`
    or not."""
    with tempfile.TemporaryDirectory() as tmp:
        app, sib, cfg = a_slice_layout(tmp, "../Sib")
        handed = []
        quiet = {name: (lambda *a, **k: None) for name in (
            "check_kc", "check_kc_status", "check_manifest", "check_pointer",
            "remove_spec_tree_guard", "check_phase_pointers",
            "check_devlock", "check_clean_tree", "check_refactor",
            "check_baseline_build")}
        for profile, slice_ in (("plan", "7"), ("plan", None), ("run", None),
                                ("run", "7")):
            with stubbed(repo_root=lambda: app,
                         load_config=lambda root: cfg,
                         check_synced=lambda r, c, strict: handed.append(strict),
                         **quiet):
                code, _ = run_main(profile, fake_subprocess(), slice_)
            assert code is None, profile
    both = {app.resolve(), cfg.spec_repo.resolve()}
    assert handed == [both | {sib.resolve()}, both, None, None]


# -- a Target declared but not cloned ----------------------------------------
#
# A repo added to `.kubecoder/config.yaml` while the environment runs is
# cloned at the next pod start; until then a Target naming it passed here and
# the run loop took it for a wrong path.

CLONE_PLAN = """# Slice 007 — the rotator

### P1 — rotated once ✅ DONE
Target: {done}

### P2 — rotate the secrets
Target: {pending}

### P3 — a scratch clone, the loop's to make
Target: github:acme/Widget

### P4 — a component, the plan loop's to name
Target: frontend
"""


def a_cloning_layout(tmp, pending, done="../Sib"):
    """work/App (the target repo), work/Sib beside it, and a spec repo whose
    slice 007 plan has a done phase on `done` and a pending one on
    `pending`. Returns (app, cfg)."""
    work = Path(tmp) / "work"
    app = _checkout(work / "App")
    _checkout(work / "Sib")
    spec = a_spec_repo(work, "007_widget")
    (spec / "slices" / "007_widget" / "plan.md").write_text(
        CLONE_PLAN.format(done=done, pending=pending))
    return app, a_config(spec_repo=spec)


def kc_never_asked():
    raise AssertionError("kc must not be asked")


def kc_down():
    raise ValueError("`kc env describe --output=json` failed (rc=1)")


def test_a_slice_whose_plan_targets_a_declared_uncloned_repo_fails_plan_and_run():
    """An environment fault (exit 2), naming the phase, the repo and the
    fix; the done phase's Target, declared and missing too, is not named."""
    with tempfile.TemporaryDirectory() as tmp:
        app, cfg = a_cloning_layout(tmp, "../SecretRotator", done="../Gone")
        rotator = app.parent / "SecretRotator"
        for profile in ("plan", "run"):
            code, message = cloning_main(
                profile, app, cfg, "7",
                declared(rotator, app.parent / "Gone"))
            assert code == 2, profile
            assert "declares but has not cloned" in message.splitlines()[0]
            assert ("- phase P2: Target `../SecretRotator` is declared but "
                    "not cloned") in message
            assert (f"git clone https://github.com/acme/SecretRotator "
                    f"{rotator.resolve()}") in message
            assert f"kc project setup` in {rotator.resolve()}" in message
            assert "phase P1" not in message, "a done phase is not checked"


def test_a_missing_target_preflight_cannot_place_passes():
    """Not declared, or kc not answering: the loop names it, as before."""
    with tempfile.TemporaryDirectory() as tmp:
        app, cfg = a_cloning_layout(tmp, "../SecretRotator")
        for declares in (declared(app.parent / "Elsewhere"), kc_down):
            for profile in ("plan", "run"):
                code, message = cloning_main(profile, app, cfg, "7", declares)
                assert code is None, (profile, message)


def test_a_cloned_target_and_a_done_phase_ask_kc_nothing():
    with tempfile.TemporaryDirectory() as tmp:
        app, cfg = a_cloning_layout(tmp, "../Sib", done="../Gone")
        for profile in ("plan", "run"):
            code, message = cloning_main(profile, app, cfg, "7",
                                         kc_never_asked)
            assert code is None, (profile, message)


def test_without_a_slice_the_clone_check_reads_no_plan():
    with tempfile.TemporaryDirectory() as tmp:
        app, cfg = a_cloning_layout(tmp, "../SecretRotator")
        for profile in ("plan", "run"):
            code, message = cloning_main(profile, app, cfg, None,
                                         kc_never_asked)
            assert code is None, (profile, message)


def test_the_clone_check_runs_before_the_tree_and_sync_checks():
    """In run before the clean tree, in plan before the sync: the missing
    repo is the first thing to fix, and no repo is synced for a slice that
    cannot run."""
    run, plan = preflight.PROFILES["run"], preflight.PROFILES["plan"]
    assert run.index("targets_cloned") == run.index("clean_tree") - 1
    assert plan.index("targets_cloned") == plan.index("synced") - 1
    assert "targets_cloned" not in preflight.PROFILES["triage"]


# -- check_ready_to_plan -----------------------------------------------------

def a_needing_layout(tmp, front, *others):
    """A spec repo holding slice 031 in the backlog, whose slice.md front
    matter carries the line `front`, beside the slice folders `others`
    (paths under `slices/`). Returns the config."""
    spec = a_spec_repo(tmp, "backlog/031_widget", *others)
    (spec / "slices" / "backlog" / "031_widget" / "slice.md").write_text(
        f"---\nissue: KC-31\n{front}\n---\n\n# Widget\n\nThe widget.\n")
    return a_config(spec_repo=spec)


def test_a_slice_that_needs_an_unfinished_slice_is_not_ready_to_plan():
    """Exit 1: each slice `needs:` names that is not under completed/ is
    named with where it is — running, in the backlog, or nowhere — the
    completed one is not, and the fix gives both ways out."""
    with tempfile.TemporaryDirectory() as tmp:
        cfg = a_needing_layout(tmp, "needs: [028, 29, 030, 041]",
                               "028_running", "backlog/029_queued",
                               "completed/030_done")
        failure = failure_of(preflight_slice.check_ready_to_plan, cfg, "31")
    assert failure.code == 1 and failure.check == "ready_to_plan"
    assert failure.fact.startswith("Slice 031_widget must follow")
    lines = failure.fact.splitlines()[1:]
    assert lines == [
        "- 028, at slices/028_running, not completed",
        "- 029, at slices/backlog/029_queued, not completed",
        "- 041, under none of slices/, slices/backlog/ or slices/completed/"]
    assert "once each of them has completed" in failure.fix
    assert "take that slice off the `needs:` line" in failure.fix


def test_a_slice_whose_needs_have_all_completed_is_ready_to_plan():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = a_needing_layout(tmp, "needs: 030", "completed/030_done")
        preflight_slice.check_ready_to_plan(cfg, "031")


def test_a_slice_that_needs_nothing_is_ready_to_plan():
    """No `needs:` line, an empty one, one outside the front matter, no
    front matter, no slice.md, no `--slice`: nothing to wait for, though
    028 is pending throughout."""
    with tempfile.TemporaryDirectory() as tmp:
        for front in ("owner: someone", "needs:", "needs: []"):
            cfg = a_needing_layout(Path(tmp) / front.replace(":", ""), front,
                                   "028_running")
            preflight_slice.check_ready_to_plan(cfg, "31")
        slice_md = cfg.spec_repo / "slices" / "backlog" / "031_widget" / "slice.md"
        slice_md.write_text("---\nissue: KC-31\n---\n\nneeds: 028\n")
        preflight_slice.check_ready_to_plan(cfg, "31")
        slice_md.write_text("# Widget\n\nneeds: 028\n")
        preflight_slice.check_ready_to_plan(cfg, "31")
        slice_md.unlink()
        preflight_slice.check_ready_to_plan(cfg, "31")
        preflight_slice.check_ready_to_plan(cfg, None)


def test_a_needs_line_that_names_no_slice_number_fails():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = a_needing_layout(tmp, "needs: 028, auth", "completed/028_done")
        failure = failure_of(preflight_slice.check_ready_to_plan, cfg, "31")
    assert failure.code == 1 and failure.check == "ready_to_plan"
    assert "`auth`, which is not a slice number" in failure.fact
    assert "`needs: 028, 031`" in failure.fix


def test_the_ready_check_runs_under_plan_alone_after_the_sync():
    """After the sync, so a slice completed in another environment reads as
    completed; run and triage never ask it."""
    plan = preflight.PROFILES["plan"]
    assert plan.index("ready_to_plan") > plan.index("synced")
    assert "ready_to_plan" not in preflight.PROFILES["run"]
    assert "ready_to_plan" not in preflight.PROFILES["triage"]


def test_under_json_a_slice_not_ready_to_plan_is_one_failure_object():
    with tempfile.TemporaryDirectory() as tmp:
        cfg = a_needing_layout(tmp, "needs: 028", "028_running")
        quiet = {name: (lambda *a, **k: None) for name in (
            "check_kc", "check_kc_status", "check_manifest", "check_pointer",
            "remove_spec_tree_guard", "check_targets_cloned", "check_synced")}
        with stubbed(repo_root=lambda: Path(tmp),
                     load_config=lambda root: cfg, **quiet):
            code, stdout, stderr = _main("plan", fake_subprocess(), "31",
                                         as_json=True)
    report = json.loads(stdout)
    assert code == 1 and stderr == ""
    assert report["result"] == "fail" and report["check"] == "ready_to_plan"
    assert "- 028, at slices/028_running, not completed" in report["fact"]


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
