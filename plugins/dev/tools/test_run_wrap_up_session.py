"""Tests for run_wrap_up_session.py: what the wrap-up's session is told, of the criteria, of the
files the slice changed and of what it checks a fix with.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_wrap_up_session.py` or via pytest.
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import gate_commands  # noqa: E402
import plugin_install  # noqa: E402
from tail_prompts import MECHANICAL_RESIDUE  # noqa: E402
from testkit_driver import PROJECT, patched  # noqa: E402
from testkit_git import commit_file, plain_git, sh  # noqa: E402
from testkit_loop import RealGitLoop, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_measured import SELECTING_RC  # noqa: E402
from testkit_script import coded, committing_in, pushes_the_slice  # noqa: E402
from testkit_slice import (  # noqa: E402
    DOC_SELECTING_RC,
    make_slice,
    plant_waiting,
    rc,
    sibling_phase_slice,
    tail_world,
)
from testkit_wrap_up import WRAP, WRAP_DONE, wrap_script, wrap_up_fixes  # noqa: E402


def test_the_wrap_up_is_told_that_no_full_run_follows_a_doc_gate_that_selects():
    """In the primary repo alone, whose gate on the wrap-up's branch is the one
    that selects; off, its check is word for word what it was. In the fixes pass
    a sibling's gate selects too, by the sibling's own file."""
    checks = ("the targeted tests of what you changed, in one process, then "
              "`kc project lint` and `kc project build` from {root}, each with "
              "`--project <component>` for the component you changed. "
              + gate_commands.NOTHING_RAN_HINT + ". Not `kc project test`: ")
    once = "the driver runs the suites once, after your hand-back."
    selects = ("after your hand-back the driver runs a selection of the "
               "suites, what the project selects from the paths changed, and "
               "no full run follows before the push. So every existing test "
               "your change can break is one of your targeted tests.")
    for config, runs in ((rc(), once), (SELECTING_RC, once),
                         (DOC_SELECTING_RC, selects)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            for root in (repo, sib):
                (root / ".aiworkflowrc").write_text(config)
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            assert r._wrap_up_gate_text(repo) \
                == checks.format(root=repo) + runs
            assert r._wrap_up_gate_text(sib) == checks.format(root=sib) + once
            assert r._wrap_up_gate_text(sib, fixes=True) \
                == checks.format(root=sib) + runs


def test_the_wrap_up_is_told_of_the_criteria_whatever_phases_the_project_runs():
    """They are ruled after it, and it rewords one that says otherwise than
    the plan."""
    for test in (True, False):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp, config=rc(test=test))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo),
                             repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))])
            assert run_to_exit(r) == 0
            [session] = r.wrap_up_sessions
            assert (f"the slice folder is {slice_dir}.\n"
                    "- The slice's acceptance criteria are in "
                    f"{slice_dir / 'verification.json'}. They are ruled\n"
                    "  after you, each as it is worded.\n- Never push") \
                in session["prompt"]
            assert (f"- Mechanical residue is {MECHANICAL_RESIDUE}."
                    "\n") in session["prompt"]


def test_the_wrap_up_is_named_the_files_the_slice_changed_and_no_diff():
    """The files of what its phases landed and its own rounds committed, never
    what stood on the base beside them, such as another slice's work taken in
    from origin. A diff it reads goes through the redactor, and a path the plan
    marks never to print is held out of it and of the list."""
    for never, cap in ((True, 40), (False, 1)):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            slice_dir, repo, sib, specs = tail_world(tmp)
            if never:
                plan = slice_dir / "plan.md"
                plan.write_text(plan.read_text().replace(
                    f"Target: {PROJECT}\n", f"Target: {PROJECT}\nNever print: "
                    "deploy/key.enc, deploy/pass.txt\n", 1))
                sh(specs, "commit", "-qam", "the plan")
            (repo / "deploy").mkdir()

            def key(loop, repo=repo):
                commit_file(repo, "deploy/key.enc", "k3y\n", "P1: the key")

            def beside(loop, repo=repo):
                commit_file(repo, "other.py", "o\n", "another slice's")
                sha = commit_file(repo, "test_app.py", "t\n", "a fixer's")
                loop._base_dispatch("test-fixer", 1)["commits"] = [
                    {"repo": str(repo), "sha": sha}]

            r = RealGitLoop(slice_dir, [
                (*V["exec_done"], committing_in(repo, "app.py", "app = 2\n",
                                                "P1: the app", key)),
                coded(repo, sib)[1], (*V["review_signoff"], beside),
                V["doc_done"], (*V["test_clean"], pushes_the_slice(repo, sib))],
                repo_root=repo, wrap_ups=[(WRAP_DONE, lambda loop: None)])
            with patched(driver_config, SLICE_FILES_CAP=cap):
                assert run_to_exit(r) == 0 and not r.script
            [session] = r.wrap_up_sessions
            prompt = session["prompt"]
            listed = slice_dir / "wrap_up_files.txt"
            named = ("`app.py`, `test_app.py`" if never
                     else f"3, listed in {listed}")
            assert (f"  - {repo} — branch {WRAP} — the files the slice changed "
                    f"there: {named} — check: ") in prompt
            assert (f"  - {sib} — branch {WRAP} — the files the slice changed "
                    "there: `chart.yaml` — check: ") in prompt
            assert listed.exists() is not never
            if not never:
                assert listed.read_text().splitlines() == [
                    f"{repo}/{name}"
                    for name in ("app.py", "deploy/key.enc", "test_app.py")]
            assert "what the slice changed there" not in prompt
            tool = plugin_install.TOOLS_DIR / "redact_secrets.py"
            assert (f"git -C <repo> diff <range> -- <path> | python3 {tool} "
                    "--root <repo> <range>") in prompt
            assert ("never to print" in prompt) is never
            assert (f"  - {repo}: `deploy/key.enc`, `deploy/pass.txt` — `-- . "
                    "':(exclude)deploy/key.enc' ':(exclude)deploy/pass.txt'`\n"
                    in prompt) is never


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
