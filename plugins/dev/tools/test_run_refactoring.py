"""Tests for run_refactoring.py: what the refactor check finds after the plan's last phase, split
before the full test run.
"""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_document  # noqa: E402
import close_out_routes  # noqa: E402
import close_out_slices  # noqa: E402
import kc_environment  # noqa: E402
import plan_phases  # noqa: E402
import plugin_install  # noqa: E402
import project_config  # noqa: E402
import refactor_check  # noqa: E402
import refactor_split  # noqa: E402
from run_prompts import LIMIT_LINE  # noqa: E402
from testkit_driver import PROJECT, RunLoop, patched  # noqa: E402
from testkit_gate import apps_components, split_components  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    ScriptedLoop,
    V,
    dry_run_from,
    dry_run_repo,
    run_to_exit,
)
from testkit_script import rewrites_rc  # noqa: E402
from testkit_slice import flat, load_state, make_slice, rc  # noqa: E402

# -- Refactoring: what the run grew, split before the full test run ------------
#
# Once the plan's last phase has merged, the refactor check counts the files
# the stage repo's `[refactor]` table holds; each Target holding one gets a
# split phase, and once those merged the check counts again: a file still a
# finding is a decision for the operator. The check is faked (`counting`)
# but where a test says otherwise: it has its own suite.

Finding = refactor_check.Finding


def over(path, value=1512, repo="repo", bar=1000):
    """A finding of the refactor check: `path` over the line limit."""
    return Finding(repo=repo, path=path, kind="file_lines", value=value,
                   bar=bar)


def counting(*answers):
    """`refactor_check.check`, faked: each call takes the next answer — the
    findings, or an exception it raises — and finds nothing once they are
    spent; `calls` holds each call's (root, spec_root)."""
    queue = list(answers)

    def check(root, *, spec_root=None):
        check.calls.append((Path(root), spec_root))
        answer = queue.pop(0) if queue else []
        if isinstance(answer, BaseException):
            raise answer
        return list(answer)
    check.calls = []
    return check


LIMIT_RC = rc() + '[refactor]\nmax_lines = 1000\npaths = ["**/*.py"]\n'


def spawn_kinds(loop):
    """Each dispatch's (role, phase, kind), as `_spawn` is given them."""
    kinds = []
    spawn = loop._spawn

    def spy(role, prompt, cwd, verdict_path, phase_id, round_, **kw):
        kinds.append((role, phase_id, kw.get("kind")))
        return spawn(role, prompt, cwd, verdict_path, phase_id, round_, **kw)
    loop._spawn = spy
    return kinds


def test_with_no_refactor_table_a_run_counts_nothing_and_tells_no_limit():
    """The real check, over a config with no `[refactor]` table: nothing is
    appended, nothing logged, no writer told a limit — and the record says
    the step ran, so it never counts later in the run."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        state = load_state(slice_dir)
        assert state["refactor"] == {"phases": {}, "left": None}
        assert state["known_phases"] == ["1"]
        assert state["appended_phases"] == []
        assert not any("split" in " ".join(c) for c in r.fake_git.specs_ops())
        assert "[refactor]" not in (slice_dir / "log.txt").read_text()
        assert all("line limit" not in p for _, p in r.prompts)


def test_the_files_over_the_limit_get_a_split_phase_per_target():
    """One phase per Target holding a finding, at the plan's end, from the
    check's own title and text: a repo file's Target is the component that
    holds it, as the gate maps a diff, and a spec page's the spec repo as a
    plan names it. Committed in the spec repo, it spends no generation and
    is no `appended_phases` entry; it runs like any phase, on the code-writer's
    first-round contract, and the slice review reads it with the rest."""
    found = [over("README.md"), over("frontend/App.tsx", 1210),
             over("frontend/big.ts", 1050),
             over("design/database.md", 2400, repo="spec")]
    check = counting(found)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check), \
            patched(kc_environment, load_project_dirs=split_components):
        slice_dir, repo = make_slice(
            tmp, phases=[("1", "First phase", "frontend")])
        r = ScriptedLoop(slice_dir, [V["exec_done"]] * 4
                         + [V["review_signoff"], *TAIL], repo_root=repo)
        kinds = spawn_kinds(r)
        assert run_to_exit(r) == 0 and not r.script
        specs = (Path(tmp) / "specs").resolve()
        assert check.calls == [(repo, specs), (repo, specs)]
        state = load_state(slice_dir)
        targets = {"2": ("root", found[:1]), "3": ("frontend", found[1:3]),
                   "4": ("../specs", found[3:])}
        assert state["refactor"] == {
            "phases": {pid: {"target": target,
                             "findings": [refactor_split.finding_record(f)
                                          for f in mine],
                             "appended": True}
                       for pid, (target, mine) in targets.items()},
            "left": []}
        plan = (slice_dir / "plan.md").read_text()
        for pid, (target, mine) in targets.items():
            section = plan_phases.phase_section_text(plan, pid)
            assert section.startswith(
                f"### P{pid} — Split the files over 1,000 lines in {target}"
                " ✅ DONE")
            assert f"Target: {target}" in section
            assert refactor_check.phase_text(mine) in section
        assert plan.index("### P1") < plan.index("### P2") \
            < plan.index("### P3") < plan.index("### P4")
        assert any(c[2] == "commit" and "append split phases P2, P3, P4 for "
                   "the refactor check's findings" in c[-1]
                   for c in r.fake_git.specs_ops())
        assert "appended split phase(s) P2, P3, P4 to the plan" \
            in (slice_dir / "log.txt").read_text()
        assert state["generation"] == 0
        assert state["appended_phases"] == []
        assert state["known_phases"] == ["1", "2", "3", "4"]
        assert all(state["phases"][pid]["status"] == "merged"
                   for pid in targets)
        assert ("code-writer", "3", "first") in kinds
        writers = [p for role, p in r.prompts if role == "code-writer"]
        assert flat(writers[2]).startswith(
            "Execute phase P3 of slice 074_test_slice: implement exactly "
            "that phase. Its Target is frontend;")
        # every split phase ran before the full test run, and the one review
        # read them all
        assert [role for role, *_ in r.spawned] == [
            "code-writer"] * 4 + ["code-reviewer", "doc-writer",
                                  "test-agent"]
        assert state["review"]["reviewed"] == ["1", "2", "3", "4"]
        steps = [s["code"] for s in state["progress"]]
        assert steps.index("P4.code") < steps.index("sweep")
        p3 = next(s for s in state["progress"] if s["code"] == "P3.code")
        assert (p3["label"], p3["kind"]) == (
            "P3 · Split the files over 1,000 lines in frontend",
            "code-writer")
        assert "4 phases (1 planned, P2, P3, P4 appended)" \
            in close_out_document.run_header(state)


def split_targets(repo_components, *paths):
    """The Target that fixes a finding in each of `paths`, as the driver picks
    it in a repo of these components."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.project_dirs = repo_components(repo)
        return {f.path: target for target, mine in r._split_targets(
            [over(path) for path in paths]).items() for f in mine}


def test_a_finding_in_an_apps_folder_goes_to_that_app():
    """In none of the app's components, it is its first one's in kc's order,
    and no longer root's."""
    assert split_targets(
        apps_components, "apps/core/libs/chat.py", "apps/core/docs/page.md",
        "apps/core/frontend/App.tsx", "apps/projects/README.md",
        "apps/dependencies.toml", "libs/other/x.py") == {
            "apps/core/libs/chat.py": "core:backend",
            "apps/core/docs/page.md": "docs:core",
            "apps/core/frontend/App.tsx": "core:frontend",
            "apps/projects/README.md": "projects:backend",
            "apps/dependencies.toml": "root", "libs/other/x.py": "root"}

    # never to a component that no phase can target
    def elsewhere(cwd):
        return {"root": cwd, "core:client": cwd.parent / "Client",
                "core:backend": cwd / "apps" / "core" / "backend"}

    assert split_targets(elsewhere, "apps/core/libs/chat.py") == {
        "apps/core/libs/chat.py": "core:backend"}


def test_a_file_the_split_phases_left_over_is_a_decision_for_the_operator():
    """The count after the split phases appends no second phase: each file
    it still finds is one decision in the close-out report, written by the
    driver — exclude it, the check's own waiver, or split it — routed to the
    operator, either answer a `fix now` for the fixes pass."""
    big, page = over("src/big.py"), over("design/database.md", 2400,
                                         repo="spec")
    check = counting([big, page], [over("src/big.py", 1100), page])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]] * 3
                         + [V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        assert len(check.calls) == 2
        state = load_state(slice_dir)
        assert state["known_phases"] == ["1", "2", "3"]
        assert state["refactor"]["left"] == [
            {**refactor_split.finding_record(over("src/big.py", 1100)),
             "reported": True},
            {**refactor_split.finding_record(page), "reported": True}]
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [(e["id"], e["kind"]) for e in entries] == [
            ("D1", "decision"), ("D2", "decision")]
        mine, spec = entries
        assert mine["headline"] == \
            "Exclude `src/big.py` from the line limit, or split it?"
        assert spec["headline"] == ("Exclude the spec repo's "
                                    "`design/database.md` from the line "
                                    "limit, or split it?")
        assert [o["label"] for o in mine["options"]] == ["Exclude it",
                                                         "Split it"]
        assert mine["recommend"] == "Exclude it"
        assert all(o["line"].startswith("Fix now: ") for o in mine["options"])
        assert ('add `"src/big.py"` to `exclude` in `.aiworkflowrc`\'s '
                "`[refactor]` table") in mine["options"][0]["line"]
        assert ("narrow `spec_paths` in `.aiworkflowrc`'s `[refactor]` table "
                "so that it no longer names `design/database.md`") \
            in spec["options"][0]["line"]
        body = flat(" ".join(mine["body"]))
        assert body.startswith(
            "After the split phase P2 the count still finds it: `src/big.py`: "
            "1,100 lines, over the limit of 1,000.")
        assert "P2's done-record in `plan.md`" in body
        assert "the split phase P3" in " ".join(spec["body"])
        assert mine["consequence"] == refactor_check.left_over(
            over("src/big.py", 1100)).consequence
        assert mine["evidence"] == "witnessed"
        assert mine["labels"] == {**refactor_split.LEFT_OVER_LABELS,
                                  "repo": repo.name}
        assert [close_out_routes.route(e, close_out_slices.touched_repos(slice_dir))[0]
                for e in entries] == ["operator:decision"] * 2
        assert "counted again after the split phases: 2 finding(s) left" \
            in (slice_dir / "log.txt").read_text()


def test_a_resume_neither_appends_the_split_phases_nor_counts_twice():
    """A run stopped after the split phases went on record — here at their
    commit — appends no section twice; a resume after the second count
    neither counts again nor enters its file twice."""
    check = counting([over("src/big.py")], [over("src/big.py", 1100)])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        message = ("slice 074: append split phases P2 for the refactor "
                   "check's findings")
        r.fake_git.fails.add(("-C", str(slice_dir), "commit", "-m", message))
        assert run_to_exit(r) == 3
        state = load_state(slice_dir)
        assert state["refactor"]["phases"]["2"]["appended"] is False
        assert len(check.calls) == 1

        r2 = ScriptedLoop(slice_dir, [
            V["exec_done"], V["review_signoff"], V["doc_done"],
            ("test-agent", {"outcome": "blocked", "summary": "stop"})],
            resume=True, repo_root=repo)
        assert run_to_exit(r2) == 3 and not r2.script
        plan = (slice_dir / "plan.md").read_text()
        assert plan.count("### P2 — Split the files over 1,000 lines") == 1
        state = load_state(slice_dir)
        assert state["refactor"]["phases"]["2"]["appended"] is True
        assert state["appended_phases"] == []
        assert len(check.calls) == 2

        r3 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                          repo_root=repo)
        assert run_to_exit(r3) == 0 and not r3.script
        assert len(check.calls) == 2
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [e["headline"] for e in entries if e["kind"] == "decision"] \
            == ["Exclude `src/big.py` from the line limit, or split it?"]
        assert load_state(slice_dir)["known_phases"] == ["1", "2"]


def test_a_function_finding_keeps_its_name_and_lines_across_a_resume():
    """state.json keeps the check's own record of a finding: a resume
    appends the phase and enters the decision from it alone, the function's
    name and lines kept, and the log names the function."""
    rc_ = refactor_check
    function = Finding(repo="repo", path="src/app.py",
                       kind=rc_.FUNCTION_COMPLEXITY, value=41, bar=35,
                       function="handle", line=10, end=90)
    left = Finding(repo="repo", path="src/app.py",
                   kind=rc_.FUNCTION_COMPLEXITY, value=38, bar=35,
                   function="handle", line=12, end=80)
    check = counting([function], [left])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        message = ("slice 074: append split phases P2 for the refactor "
                   "check's findings")
        r.fake_git.fails.add(("-C", str(slice_dir), "commit", "-m", message))
        assert run_to_exit(r) == 3
        [record] = load_state(slice_dir)["refactor"]["phases"]["2"]["findings"]
        assert (record["function"], record["line"], record["end"]) == (
            "handle", 10, 90)

        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        section = plan_phases.phase_section_text(
            (slice_dir / "plan.md").read_text(), "2")
        assert section.startswith(
            "### P2 — Cut the functions at complexity 35 or over in ")
        assert rc_.phase_text([function]) in section
        assert load_state(slice_dir)["refactor"]["left"] == [
            {**refactor_split.finding_record(left), "reported": True}]
        entries = json.loads(
            (slice_dir / "close-out.json").read_text())["entries"]
        assert [e["headline"] for e in entries if e["kind"] == "decision"] \
            == ["Allow `handle` in `src/app.py` (line 12) to stay whole, or "
                "cut it?"]
        log = (slice_dir / "log.txt").read_text()
        assert "— `src/app.py` `handle`" in log
        assert ("1 finding(s) left, each a decision in the close-out report "
                "— `src/app.py` `handle`") in log


def test_a_check_error_with_a_fix_carries_it_to_the_bail_and_the_refusal():
    """The check's own fix rides under its message: in the bail's details,
    and in the refusal of a plan with no phases, before what was said."""
    missing = refactor_check.CheckError(
        refactor_check.QLTY_MISSING,
        fix=refactor_check.QLTY_MISSING_FIX)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=counting(missing)):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"] == (
            "the refactor check could not count after the plan's last phase: "
            f"{missing} — fix it, then resume\n{missing.fix}")
    failed = refactor_check.CheckError(
        "qlty could not run in /repo (rc=99).", "Error: no config\n",
        fix="Run it to see qlty's error.")
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=counting(failed)):
        slice_dir, repo = no_phase_slice(tmp)
        code, err = refused_at_preflight(slice_dir, repo)
        assert code == 2
        assert ("could not count: qlty could not run in /repo (rc=99).\n"
                "  Run it to see qlty's error.\n  Error: no config") in err

def test_a_count_that_cannot_count_bails_and_the_resume_counts_again():
    """Never a silent pass: a glob git refuses, or a config the run's own
    phase broke, stops the run `protocol_failure` with what to fix, and the
    resume counts again."""
    refused = refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths` in "
        "`.aiworkflowrc`'s `[refactor]` table. Fix the glob it names.",
        "fatal: bad pathspec\n")
    check = counting(refused)
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"]], repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert bail["details"].startswith(
            "the refactor check could not count after the plan's last phase: "
            "`git ls-files` in /repo refused the globs")
        assert "fix it, then resume\nfatal: bad pathspec" in bail["details"]
        assert "refactor" not in load_state(slice_dir)

        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert len(check.calls) == 2
    # the real check, over a config the slice's phase broke
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        broken = rc() + "[refactor]\nmax_lines = 0\npaths = [\"*.py\"]\n"
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], rewrites_rc(broken))],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "`refactor.max_lines`" in bail["details"]
        (repo / ".aiworkflowrc").write_text(rc())
        r2 = ScriptedLoop(slice_dir, [V["review_signoff"], *TAIL],
                          resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0 and not r2.script
        assert load_state(slice_dir)["refactor"] == {"phases": {},
                                                     "left": None}


def test_the_code_writer_is_told_the_line_limit_read_at_its_dispatch():
    """Wherever the stage repo's table is on, as it reads at the dispatch:
    P1's writer adds the table, so P2's writer is told the limit and P1's
    was not. Only the code-writer is told: it is guidance for what it
    writes, and no other role writes code in a phase."""
    check = counting()
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = make_slice(tmp, phases=[("1", "First"),
                                                  ("2", "Second")])
        r = ScriptedLoop(slice_dir, [(*V["exec_done"], rewrites_rc(LIMIT_RC)),
                                     V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0 and not r.script
        line = LIMIT_LINE.format(max_lines=1000)
        assert "A file you create stays within 1,000 lines" in line
        first, second = [p for role, p in r.prompts if role == "code-writer"]
        assert line not in first and line in second
        assert all(line not in p for role, p in r.prompts
                   if role != "code-writer")
        assert len(check.calls) == 1


# A plan with no phases — the one /dev:refactor writes — is Refactoring's
# to plan: preflight lets it start where the check finds something, and the
# run reaches the step at once.

NO_PHASES_PLAN = ("# Slice 074 — split what is over the line limit\n\n"
                  "## Requirements / rulings\n\n"
                  "- R1: split every file over the line limit\n\n"
                  "## Not in scope\n\n- anything else\n")


def no_phase_slice(tmp, **kw):
    """make_slice's slice, its plan the one /dev:refactor writes."""
    slice_dir, repo = make_slice(tmp, **kw)
    (slice_dir / "plan.md").write_text(NO_PHASES_PLAN)
    return slice_dir, repo


def refused_at_preflight(slice_dir, repo):
    """A fresh run of the slice: (its exit code, its stderr), the run
    having spawned nothing and written no state.json."""
    r = ScriptedLoop(slice_dir, [], repo_root=repo)
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = run_to_exit(r)
    assert r.spawned == [] and not (slice_dir / "state.json").exists()
    return code, err.getvalue()


def test_a_plan_with_no_phases_starts_at_the_split_step():
    """Preflight counts and, finding a file over the limit, lets the run
    start, recording nothing; Refactoring counts for itself and appends
    its phase, which runs like any phase and merges, the count after it finds
    nothing left, and the run goes on to its full test run."""
    big = over("src/big.py")
    check = counting([big], [big], [])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, repo = no_phase_slice(tmp)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        kinds = spawn_kinds(r)
        assert run_to_exit(r) == 0 and not r.script
        specs = (Path(tmp) / "specs").resolve()
        assert check.calls == [(repo, specs)] * 3
        state = load_state(slice_dir)
        assert state["refactor"] == {
            "phases": {"1": {"target": PROJECT,
                             "findings": [refactor_split.finding_record(big)],
                             "appended": True}},
            "left": []}
        assert state["known_phases"] == ["1"]
        assert state["appended_phases"] == [] and state["generation"] == 0
        assert state["phases"]["1"]["status"] == "merged"
        plan = (slice_dir / "plan.md").read_text()
        assert plan.startswith(NO_PHASES_PLAN.rstrip("\n"))
        section = plan_phases.phase_section_text(plan, "1")
        assert section.startswith(
            f"### P1 — Split the files over 1,000 lines in {PROJECT} ✅ DONE")
        assert f"Target: {PROJECT}" in section
        assert refactor_check.phase_text([big]) in section
        assert ("code-writer", "1", "first") in kinds
        assert [role for role, *_ in r.spawned] == [
            "code-writer", "code-reviewer", "doc-writer", "test-agent"]
        assert state["review"]["reviewed"] == ["1"]
        steps = [s["code"] for s in state["progress"]]
        assert steps.index("P1.code") < steps.index("sweep")
        log = (slice_dir / "log.txt").read_text()
        assert ("[refactor] the plan has no phases: the refactor check finds "
                "1 finding(s), which the refactoring plans") in log
        assert "appended split phase(s) P1 to the plan" in log
        assert "counted again after the split phases: nothing left" in log


def test_a_plan_with_no_phases_and_nothing_to_split_is_refused():
    """No `[refactor]` table (the real check), or no file over its limit: a
    plan with no phases has nothing to run, and preflight says both."""
    for check in (refactor_check.check, counting([])):
        with tempfile.TemporaryDirectory() as tmp, \
                patched(refactor_check, check=check):
            slice_dir, repo = no_phase_slice(tmp)
            code, err = refused_at_preflight(slice_dir, repo)
            assert code == 2
            plan = (slice_dir / "plan.md").resolve()
            assert (f"Error: {plan} has no `### P<id> — <title>` phases, and "
                    "the refactor check finds nothing for the run's "
                    "refactoring to plan.") in err


def test_a_plan_with_no_phases_whose_check_cannot_count_is_refused():
    """A glob git refuses, with what git said, or a table that does not
    load: preflight refuses with the check's own words, never a pass."""
    refused = refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths` in "
        "`.aiworkflowrc`'s `[refactor]` table. Fix the glob it names.",
        "fatal: bad pathspec\n")
    broken = project_config.ConfigError(
        "`refactor.max_lines` must be a positive integer")
    for answer, said in ((refused, "`git ls-files` in /repo refused the "
                                   "globs of `paths`"),
                         (broken, "`refactor.max_lines` must be a positive "
                                  "integer")):
        check = counting(answer)
        with tempfile.TemporaryDirectory() as tmp, \
                patched(refactor_check, check=check):
            slice_dir, repo = no_phase_slice(tmp)
            code, err = refused_at_preflight(slice_dir, repo)
            assert code == 2 and len(check.calls) == 1
            assert ("phases, and the refactor check, whose findings the run's "
                    f"refactoring would plan, could not count: {said}") in err
            # what git said rides under the message, indented
            assert ("Fix the glob it names.\n  fatal: bad pathspec" in err) \
                == (answer is refused)


def dry_run_no_phases(tmp, check, components=None):
    """(exit code, stdout, stderr) of a dry run of a plan with no phases,
    the check faked by `check`, from a code repo with an `.aiworkflowrc`;
    and the slice folder."""
    slice_dir, _ = no_phase_slice(tmp, repo=False)
    root = dry_run_repo(tmp)
    (root / ".aiworkflowrc").write_text(rc())
    loop = RunLoop(slice_dir, resume=False)
    # the suite's spec tree is no git repo: its root, as git would say it
    loop._spec_root = (Path(tmp) / "specs").resolve()
    with patched(refactor_check, check=check), \
            patched(kc_environment, load_project_dirs=components
                    or kc_environment.load_project_dirs):
        return (*dry_run_from(loop, root), slice_dir)


def test_a_dry_run_of_a_plan_with_no_phases_lists_the_split_phases():
    """What `/dev:run-slice` reads the repos a run pushes from: a phase per
    Target Refactoring will append, by the check's title, each with the
    Target line a pending phase gets — and nothing written."""
    found = [over("README.md"), over("frontend/App.tsx", 1210),
             over("design/database.md", 2400, repo="spec")]
    check = counting(found)
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err, slice_dir = dry_run_no_phases(
            tmp, check, components=split_components)
        root, specs = Path(tmp) / "repo", (Path(tmp) / "specs").resolve()
        assert code == 0, err
        assert check.calls == [(root, specs)]
        assert out.splitlines() == [
            "slice 074_test_slice: 0 phase(s)",
            "  split  Split the files over 1,000 lines in root",
            f"        target=root [project]  root={root}  gate: kc project "
            "test --project root (else every other component's own when it "
            "runs nothing)",
            "  split  Split the files over 1,000 lines in frontend",
            f"        target=frontend [project]  root={root}  gate: kc "
            "project test --project frontend",
            "  split  Split the files over 1,000 lines in ../specs",
            f"        target=../specs [sibling]  root={specs}  gate: python3 "
            f"{plugin_install.TOOLS_DIR / 'spec_check.py'} --base <the phase's "
            "base> <its worktree>"]
        assert (slice_dir / "plan.md").read_text() == NO_PHASES_PLAN
        assert sorted(p.name for p in slice_dir.iterdir()) == [
            "plan.md", "verification.json"]


def test_a_dry_run_says_whose_tests_stand_in_for_roots_among_several_apps():
    with tempfile.TemporaryDirectory() as tmp:
        code, out, err, _ = dry_run_no_phases(
            tmp, counting([over("README.md")]), components=apps_components)
        assert code == 0, err
        assert out.splitlines()[-1].endswith(
            "gate: kc project test --project root (else the root app's other "
            "components' own when it runs nothing)")


def test_a_dry_run_of_a_plan_with_no_phases_and_nothing_to_split_fails():
    """Nothing found, or a count that cannot be made: a plan problem, exit 2,
    as preflight would refuse the run. A plan with phases is not counted."""
    refused = refactor_check.CheckError(
        "`git ls-files` in /repo refused the globs of `paths`.",
        "fatal: bad pathspec\n")
    for answer, problem in (
            ([], "  - no phases, and the refactor check finds nothing for "
                 "the refactoring to plan"),
            (refused, "  - no phases, and the refactor check could not "
                      "count: `git ls-files` in /repo refused the globs of "
                      "`paths`.\n    fatal: bad pathspec")):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err, _ = dry_run_no_phases(tmp, counting(answer))
            assert code == 2
            assert out == "slice 074_test_slice: 0 phase(s)\n"
            assert f"plan problems:\n{problem}\n" in err
    check = counting([over("src/big.py")])
    with tempfile.TemporaryDirectory() as tmp, \
            patched(refactor_check, check=check):
        slice_dir, _ = make_slice(tmp, repo=False)
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                      dry_run_repo(tmp))
        assert code == 0, err
        assert check.calls == [] and "split" not in out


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
