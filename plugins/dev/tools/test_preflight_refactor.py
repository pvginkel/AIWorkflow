"""Tests for preflight_refactor: a file over the `[refactor]` limit fails plan and is one warning
line under run, a check that cannot count fails both, and no table is silent.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight_refactor.py` or via pytest.
"""

import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight  # noqa: E402
import preflight_answer  # noqa: E402
import preflight_refactor  # noqa: E402
import project_config  # noqa: E402
import refactor_check  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_git import plain_git  # noqa: E402
from testkit_preflight import (  # noqa: E402
    APP,
    a_config,
    fake_subprocess,
    run_json,
    run_main,
    stubbed,
)

# -- check_refactor ----------------------------------------------------------

def a_finding(path, lines, repo="repo"):
    rc = refactor_check
    return rc.Finding(repo=repo, path=path, kind=rc.FILE_LINES, value=lines,
                      bar=1000)


FINDINGS = [a_finding("backend/app.py", 1512),
            a_finding("design/database.md", 12218, repo="spec")]


def counting(answer):
    """`refactor_check.check` answering `answer` — its findings, or an
    exception to raise — for any root."""
    def check(root, **kwargs):
        if isinstance(answer, BaseException):
            raise answer
        return answer
    return patched(refactor_check, check=check)


def refactor(planning, root=APP):
    """check_refactor for `root`: (its Failure or None, what it printed)."""
    stdout = io.StringIO()
    with contextlib.redirect_stdout(stdout), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            preflight_refactor.check_refactor(root, planning)
        except preflight_answer.Failure as failure:
            return failure, stdout.getvalue()
    return None, stdout.getvalue()


def recording(calls):
    """Every check main runs stubbed to record its name in `calls` — a
    pointer by its key, the refactor check as (name, root, planning) — over
    /work/App and a config with nothing on disk."""
    def recorder(name):
        return lambda *a, **k: calls.append(name)
    stubs = {name: recorder(name) for name in (
        "check_kc", "check_kc_status", "check_manifest",
        "remove_spec_tree_guard", "check_phase_pointers", "check_devlock",
        "check_migrations", "check_component_paths", "check_delivery",
        "check_targets_cloned", "check_clean_tree", "check_synced",
        "check_ready_to_plan", "check_shared_setup",
        "check_baseline_build")}
    stubs.update(
        repo_root=lambda: APP, load_config=lambda root: a_config(),
        check_pointer=lambda cfg, key: calls.append(key),
        check_refactor=lambda root, planning: calls.append(
            ("check_refactor", root, planning)))
    return stubs


def test_under_plan_a_file_over_the_limit_fails_naming_each_with_its_count():
    """The catch-all for what grew outside a run: exit 1, a line a file with
    its count, the spec repo's named as such, and the fix the ad hoc run
    that fixes them."""
    with counting(FINDINGS):
        failure, said = refactor(planning=True)
    assert failure.code == 1 and failure.check == "refactor"
    assert failure.fact.splitlines()[0] == (
        "The refactor check finds what is over the bars of `.aiworkflowrc`'s "
        "`[refactor]` table, and no slice is planned while it does — a run "
        "fixes what it grows, and planning refuses what grew outside one:")
    assert failure.fact.splitlines()[1:] == [
        "- `backend/app.py`: 1,512 lines, over the limit of 1,000",
        "- the spec repo's `design/database.md`: 12,218 lines, over the "
        "limit of 1,000"]
    assert failure.fix == ("Run `/dev:refactor`, the ad hoc refactoring run "
                           "that fixes them, then plan the slice again.")
    assert failure.output == "" and said == ""


def test_under_plan_findings_of_every_kind_are_listed_by_their_own_words():
    """A finding of qlty's kinds is refused as a file over the limit is,
    each on the line `describe` gives it."""
    rc = refactor_check
    function = rc.Finding("repo", "backend/app.py", rc.FUNCTION_COMPLEXITY, 41,
                          35, function="handle", line=10, end=90)
    copies = rc.Finding("repo", "a.py", rc.IDENTICAL_CODE, 28, 15, line=1,
                        end=28, others=("b.py:3-30",))
    with counting([FINDINGS[0], function, copies]):
        failure, _ = refactor(planning=True)
    assert failure.fact.splitlines()[1:] == [
        "- `backend/app.py`: 1,512 lines, over the limit of 1,000",
        "- `backend/app.py`, `handle` (lines 10–90): complexity 41, at or "
        "over the bar of 35",
        "- `a.py` lines 1–28: identical to `b.py` lines 3–30"]


def a_function(name, value=37):
    rc = refactor_check
    return rc.Finding("repo", "scripts/roll-check.py", rc.FUNCTION_COMPLEXITY,
                      value, 35, function=name, line=10, end=90)


def test_under_plan_one_or_two_functions_alone_are_split_in_a_plain_commit():
    """Two functions over the complexity bar and nothing else owe no slice
    of their own: planning is refused all the same, and the fix is a plain
    commit, never `/dev:refactor`."""
    for names, what in ((["main"], "the function"),
                        (["main", "wait"], "the two functions")):
        with counting([a_function(name) for name in names]):
            failure, _ = refactor(planning=True)
        assert (failure.code, failure.check) == (1, "refactor"), names
        assert failure.fact.splitlines()[1:] == [
            f"- `scripts/roll-check.py`, `{name}` (lines 10–90): complexity "
            f"37, at or over the bar of 35" for name in names]
        assert failure.fix == (
            f"Split {what} in a plain commit with the repo's gate green "
            "(`kc project lint` and `kc project test`), then plan the slice "
            "again.")


def test_under_plan_anything_more_than_two_functions_is_the_refactoring_runs():
    """A third function, or a finding of another kind beside or in place of
    one, is `/dev:refactor`'s."""
    rc = refactor_check
    copies = rc.Finding("repo", "a.py", rc.IDENTICAL_CODE, 28, 15, line=1,
                        end=28, others=("b.py:3-30",))
    for findings in ([a_function("a"), a_function("b"), a_function("c")],
                     [a_function("a"), FINDINGS[0]],
                     [a_function("a"), copies],
                     [FINDINGS[0]], [copies]):
        with counting(findings):
            failure, _ = refactor(planning=True)
        assert (failure.code, failure.check) == (1, "refactor"), findings
        assert failure.fix.startswith("Run `/dev:refactor`"), findings


def test_under_run_files_over_the_limit_are_one_warning_line_with_the_count():
    """A planned slice runs as planned, and the run's own refactoring splits
    what is over the limit: one line, the count and the limit, and a pass."""
    with counting([*FINDINGS, a_finding("frontend/page.tsx", 1001)]):
        failure, said = refactor(planning=False)
    assert failure is None
    assert said.count("\n") == 1 and said.startswith("warning: ")
    assert "files over 1,000 lines: 3" in said
    assert "the run goes on as planned" in said
    assert said.rstrip().endswith("its refactoring fixes them before it ends")


def test_a_refactor_check_that_cannot_count_fails_plan_and_run():
    """A glob git refuses, a spec repo that is not there, a config the sync
    broke: exit 1 under both profiles, never a silent pass — the error's
    message the fact, what git said the output."""
    refused_glob = refactor_check.CheckError(
        "`git ls-files` in /work/App refused the globs of `paths` or "
        "`exclude` in `.aiworkflowrc`'s `[refactor]` table. Fix the glob it "
        "names.", "fatal: bad pathspec\n")
    broken = project_config.ConfigError(
        "`refactor.max_lines` in /work/App/.aiworkflowrc must be a positive "
        "whole number")
    for planning in (True, False):
        with counting(refused_glob):
            failure, _ = refactor(planning)
        assert (failure.code, failure.check) == (1, "refactor"), planning
        assert failure.fact == str(refused_glob)
        assert failure.output == "fatal: bad pathspec"
        assert failure.fix.startswith("Correct `.aiworkflowrc`'s `[refactor]` "
                                      "table")
        with counting(broken):
            failure, _ = refactor(planning)
        assert (failure.code, failure.check) == (1, "refactor"), planning
        assert failure.fact == str(broken)
        assert failure.fix == preflight_answer.CONFIG_FIX


def test_a_check_error_with_its_own_fix_fails_with_that_fix():
    """A check that cannot count for a cause of its own — qlty asked for and
    not on the PATH — fails with the check's fix, not the table's."""
    missing = refactor_check.CheckError(
        refactor_check.QLTY_MISSING,
        fix=refactor_check.QLTY_MISSING_FIX)
    for planning in (True, False):
        with counting(missing):
            failure, _ = refactor(planning)
        assert (failure.code, failure.check) == (1, "refactor"), planning
        assert failure.fact == str(missing)
        assert failure.fix == missing.fix


def test_with_no_refactor_table_the_check_is_silent():
    """The real count over a real repo: a 1,500-line file with no table is
    nothing to either profile. The same repo with the table fails plan on
    it and warns under run."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        root = Path(tmp) / "App"
        root.mkdir()
        (root / "big.py").write_text("x = 1\n" * 1500)
        (root / ".aiworkflowrc").write_text("")
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        for planning in (True, False):
            assert refactor(planning, root) == (None, ""), planning
        (root / ".aiworkflowrc").write_text(
            '[refactor]\nmax_lines = 1000\npaths = ["**/*.py"]\n')
        failure, _ = refactor(True, root)
        assert failure.fact.splitlines()[1:] == [
            "- `big.py`: 1,500 lines, over the limit of 1,000"]
        failure, said = refactor(False, root)
        assert failure is None and "files over 1,000 lines: 1" in said


def test_the_refactor_check_runs_after_the_sync_under_plan_and_run_alone():
    """After the sync, so it counts the tree as pulled: under plan last,
    after the ready check, refusing; under run straight after the sync,
    before the baseline, warning. Triage never counts."""
    plan, run = preflight.PROFILES["plan"], preflight.PROFILES["run"]
    assert plan.index("refactor") > plan.index("ready_to_plan") \
        > plan.index("synced")
    assert run.index("refactor") == run.index("synced") + 1
    assert "refactor" not in preflight.PROFILES["triage"]
    for profile in ("triage", "plan", "run"):
        calls = []
        with stubbed(**recording(calls)):
            code, message = run_main(profile, fake_subprocess())
        assert code is None, (profile, message)
        counted = [c for c in calls if isinstance(c, tuple)]
        if profile == "triage":
            assert counted == []
            continue
        at = calls.index(counted[0])
        assert counted == [("check_refactor", APP, profile == "plan")]
        assert calls[at - 1] == ("check_ready_to_plan" if profile == "plan"
                                 else "check_synced"), calls
        assert calls[at + 1:] == ([] if profile == "plan" else
                                  ["check_shared_setup",
                                   "check_baseline_build"]), calls


def test_under_json_the_refusal_is_a_failure_object_and_the_warning_a_note():
    stubs = recording([])
    del stubs["check_refactor"]
    with stubbed(**stubs), counting(FINDINGS):
        code, report, stderr = run_json("plan", fake_subprocess())
        assert code == 1 and stderr == ""
        assert report["result"] == "fail" and report["check"] == "refactor"
        assert ("- `backend/app.py`: 1,512 lines, over the limit of 1,000"
                in report["fact"])
        assert report["fix"].startswith("Run `/dev:refactor`")
        code, report, stderr = run_json("run", fake_subprocess())
    assert code is None and stderr == ""
    assert report["result"] == "pass"
    [note] = report["notes"]
    assert note["check"] == "refactor"
    assert "files over 1,000 lines: 2" in note["note"]
    assert not note["note"].startswith("warning:")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
