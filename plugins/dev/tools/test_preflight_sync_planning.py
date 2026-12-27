"""Tests for preflight_sync under the plan profile: only the target, the spec repo and what the
`--slice` plan targets block; any other repo's refusal is a warning line, and a vanished repo or a
gone GitHub origin is skipped.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_sync_planning.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import github_target  # noqa: E402
import preflight_answer  # noqa: E402
import preflight_sync  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    APP,
    CONFLICT,
    HOLDER,
    OTHER,
    SIB,
    _checkout,
    a_config,
    a_spec_repo,
    held_run_lock,
    passed_over,
    planned,
    refused,
    repo_rules,
    scripted_subprocess,
    synced,
)

# -- planning: the repos that block it, the ones it passes over --------------

def test_under_plan_a_sibling_whose_rebase_conflicts_is_a_warning_and_the_sync_goes_on():
    """A repo no Target of the slice names cannot hold planning up: its
    refusal becomes one `warning:` line — the refusal's first line and why
    it was passed over, not git's output — and the repos after it sync."""
    subproc = scripted_subprocess(repo_rules("2\t3", first=[
        (("/work/Sib", "rebase", "@{u}"), CONFLICT)]))
    said = planned(subproc, (APP, SIB, OTHER), strict=(APP,))
    passed_over(said, "Sib")
    assert "do not rebase onto origin/main" in said and "CONFLICT" not in said
    assert subproc.called("/work/Sib", "rebase", "--abort")
    assert subproc.called("/work/Other", "rebase", "@{u}")


def test_under_plan_a_sibling_dirty_and_behind_is_a_warning_and_the_sync_goes_on():
    """Typically a sibling another process is pulling, or someone's work in
    progress there — neither is the plan's to settle."""
    subproc = scripted_subprocess(repo_rules("0\t3", first=[
        (("/work/Sib", "status", "--porcelain"), (0, " M x.py\n", ""))]))
    said = planned(subproc, (APP, SIB, OTHER), strict=(APP,))
    passed_over(said, "Sib")
    assert "uncommitted changes" in said and "x.py" not in said
    assert not subproc.called("/work/Sib", "merge")
    assert subproc.called("/work/Other", "merge", "--ff-only", "@{u}")


def test_under_plan_a_sibling_on_a_live_runs_phase_branch_is_a_warning():
    """A run working in a repo the plan does not touch: one line, naming the
    run's lock — the holder's note stays out of it — and nothing fetched."""
    with tempfile.TemporaryDirectory() as tmp:
        spec = a_spec_repo(tmp, "231_contract_slimming")
        lock = spec / "slices" / "231_contract_slimming" / "run.lock"
        subproc = scripted_subprocess(repo_rules("0\t3", first=[
            (("/work/Sib", "symbolic-ref"), (0, "phase/231-P1\n", ""))]))
        with held_run_lock(lock, HOLDER):
            said = planned(subproc, (APP, SIB, OTHER), strict=(APP, spec),
                           cfg=a_config(spec_repo=spec))
    passed_over(said, "Sib")
    assert "phase/231-P1" in said and "run is live" in said
    assert f"({lock} is held)." in said and "pid: 4242" not in said
    assert not subproc.called("/work/Sib", "fetch")
    assert subproc.called("/work/Other", "merge", "--ff-only", "@{u}")


def test_under_plan_the_same_refusal_in_the_target_or_spec_repo_still_fails():
    """The repos planning reads and writes block it — with the run profile's
    code and message, byte for byte."""
    specs = Path("/work/Specs")
    for repo in (APP, specs):
        outcomes = []
        for strict in (None, {APP.resolve(), specs.resolve()}):
            subproc = scripted_subprocess(repo_rules("2\t3", first=[
                ((str(repo), "rebase", "@{u}"), CONFLICT)]))
            with synced(subproc, roots=(APP, specs)):
                outcomes.append(refused(preflight_sync.check_synced, APP, None,
                                        strict))
        assert outcomes[0] == outcomes[1], repo
        assert outcomes[0][0] == 1 and f"`{repo.name}`" in outcomes[0][1]


FETCH_HEAD_GONE = (128, "", "error: cannot open '.git/FETCH_HEAD': No such "
                            "file or directory\n")


def test_under_plan_a_repo_that_vanished_mid_fetch_is_skipped_silently():
    """A transient /work dir removed while the sync fetched it: nothing left
    to sync and nothing to say, strict or not. Under run it is the fetch
    failure it always was."""
    with tempfile.TemporaryDirectory() as tmp:
        gone = Path(tmp) / "Gone"  # no longer there by the time it is looked at
        rules = [((str(gone), "fetch"), FETCH_HEAD_GONE)]
        for strict in ((APP,), (APP, gone)):
            subproc = scripted_subprocess(repo_rules("0\t3", first=rules))
            said = planned(subproc, (APP, gone, OTHER), strict=strict)
            assert said == "", strict
            assert subproc.called("/work/Other", "merge", "--ff-only", "@{u}")
        subproc = scripted_subprocess(repo_rules("0\t3", first=rules))
        with synced(subproc, roots=(APP, gone)):
            code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 2 and "FETCH_HEAD" in message


NOT_FOUND = (128, "", "remote: Repository not found.\nfatal: repository "
                      "'https://github.com/acme/Gone/' not found\n")


def test_under_plan_a_repo_whose_github_origin_is_gone_is_skipped_with_one_warning():
    """The repo was deleted or moved on GitHub — no retry brings it back, so
    planning goes on past it, strict or not, with one line saying so; a
    marked scratch clone's line says how to unmark it. Under run it is the
    exit-2 fetch failure it always was."""
    with tempfile.TemporaryDirectory() as tmp:
        gone = _checkout(Path(tmp) / "Gone")
        rules = [((str(gone), "fetch"), NOT_FOUND)]
        for strict in ((APP,), (APP, gone)):
            subproc = scripted_subprocess(repo_rules("0\t3", first=rules))
            said = planned(subproc, (APP, gone, OTHER), strict=strict)
            assert said.count("\n") == 1, said
            assert said.startswith(f"warning: `Gone` ({gone}) was not synced")
            assert '"Repository not found"' in said
            assert "deleted or moved on GitHub" in said
            assert "--unset" not in said
            assert subproc.called("/work/Other", "merge", "--ff-only", "@{u}")
        marked = [*rules, ((str(gone), "config", "--get",
                            github_target.MARK_KEY),
                           (0, "acme/Gone\n", ""))]
        said = planned(scripted_subprocess(repo_rules("0\t3", first=marked)),
                       (APP, gone), strict=(APP,))
        assert said.count("\n") == 1
        assert (f"`git -C {gone} config --unset aiworkflow.scratchClone` "
                f"unmarks it") in said
        subproc = scripted_subprocess(repo_rules("0\t3", first=rules))
        with synced(subproc, roots=(APP, gone)):
            code, message = refused(preflight_sync.check_synced, APP, None)
    assert code == 2 and "Repository not found" in message


def test_a_repo_planning_passes_over_is_a_note_of_the_sync_under_json():
    subproc = scripted_subprocess(repo_rules("2\t3", first=[
        (("/work/Sib", "rebase", "@{u}"), CONFLICT)]))
    with patched(preflight_answer, NOTES=[]):
        said = planned(subproc, (APP, SIB, OTHER), strict=(APP,))
        notes = preflight_answer.NOTES
    assert said == "", "under --json nothing is printed as it is made"
    assert [n["check"] for n in notes] == ["synced"], notes
    assert notes[0]["note"].startswith("`Sib` "), notes
    assert "planning goes on" in notes[0]["note"]


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
