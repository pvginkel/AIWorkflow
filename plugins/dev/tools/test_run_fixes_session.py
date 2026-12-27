"""Tests for run_fixes_session.py: what the fixes pass's session is told and held to, a fix it takes
back, and a pass that is left out.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_fixes_session.py` or via pytest.
"""

import contextlib
import io
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import detached_run  # noqa: E402
import driver_config  # noqa: E402
from testkit_driver import PROJECT  # noqa: E402
from testkit_fixes import (  # noqa: E402
    FIXES,
    FIXES_DONE,
    FixesLoop,
    doing,
    entry_in,
    fix_in,
    fixes_to_exit,
    fixes_world,
    ruled_fix,
    takes_back,
)
from testkit_git import commit_file, plain_git, real_log, sh  # noqa: E402
from testkit_loop import TIMED_OUT, wait  # noqa: E402
from testkit_slice import load_state, with_state  # noqa: E402


def test_a_fix_the_wrap_up_takes_back_is_carded_and_the_other_lands():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "the page reads wrong")
            ruled_fix(w.slice_dir, "the status line is stale")

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   takes_back("B2")))])
        assert fixes_to_exit(r) == 0
        b1_sha = sh(w.repo, "rev-parse", "origin/main")
        assert sh(w.repo, "log", "-1", "--format=%s", b1_sha) \
            == "B1: the ruled change"
        assert entry_in(w.slice_dir, "B1")["strike"]["commit"] == b1_sha
        # the one it took back: its card request stands, its ruling uncarried
        b2 = entry_in(w.slice_dir, "B2")
        assert b2["wrap_up"]["outcome"] == "card" and b2["wrap_up"]["by"] == "wrap-up"
        assert b2["restated"]["headline"] == "B2 needs a design"
        assert not b2["strike"] and not b2["ruling"].get("did")
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["outcome"] == "partial"
        assert fx["entries"]["B2"] == {
            "state": "carded", "landing": False, "commit": None, "repo": None,
            "card": "wrap-up", "written": True,
            "reason": "the wrap-up took the fix back: Tried the ruled change; "
                      "test_page went red on it."}
        code, out, _ = wait(w.slice_dir)
        assert out.splitlines() == [
            "ended: exit 0", f"landed: B1 {b1_sha}",
            "carded: B2 — the wrap-up took the fix back: Tried the ruled "
            "change; test_page went red on it."]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            detached_run.cmd_status(types.SimpleNamespace(slice_dir=str(w.slice_dir)))
        out = printed.getvalue()
        assert "  fixes pass: stage done, partial" in out.splitlines()
        assert f"    landed: B1 {b1_sha}" in out.splitlines()


def test_a_soft_failure_of_the_fixes_pass_lands_nothing():
    if shutil.which("git") is None:
        return
    # the session timed out after it committed
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before = sh(w.repo, "rev-parse", "main")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(TIMED_OUT, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        assert not r.delivery_gate_calls
        assert sh(w.repo, "rev-parse", "origin/main") == before
        assert sh(w.repo, "log", "-1", "--format=%s", FIXES) == "B1: the ruled change"
        fx = load_state(w.slice_dir)["fixes"]
        why = f"the session timed out after {driver_config.TIMEOUTS['wrap-up']}s"
        assert fx["reason"] == why
        assert fx["entries"]["B1"]["reason"] == (
            f"{why}. `{sh(w.repo, 'rev-parse', FIXES)[:12]}` is on the branch "
            f"`{FIXES}` in repo")
        assert entry_in(w.slice_dir, "B1")["wrap_up"]["outcome"] == "card"
    # uncommitted work in a repo it would branch: no dispatch at all
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        (w.repo / "a.txt").write_text("someone's edit\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo)
        assert fixes_to_exit(r) == 0
        assert not r.wrap_up_sessions
        assert (w.repo / "a.txt").read_text() == "someone's edit\n", "left as found"
        fx = load_state(w.slice_dir)["fixes"]
        assert fx["reason"] == "uncommitted changes in repo before its dispatch"
        assert fx["entries"]["B1"]["state"] == "carded"


def test_the_fixes_pass_leaves_a_shared_repo_to_its_sessions():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True)
        with_state(w.slice_dir, shared_repos=[str(w.sib)])

        def another(loop):
            commit_file(w.sib, "other.yaml", "o\n", "another session's")
            (w.sib / "chart.yaml").write_text("another session's, uncommitted\n")

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, doing(fix_in(w.repo, "B1"),
                                                   another))])
        assert fixes_to_exit(r) == 0
        fx = load_state(w.slice_dir)["fixes"]
        assert (fx["outcome"], fx["reason"]) == ("landed", None)
        assert list(fx["repos"]) == [str(w.repo)]
        assert real_log(w.sib)[0] == "another session's"
        assert (w.sib / "chart.yaml").read_text() \
            == "another session's, uncommitted\n"


def test_the_fixes_session_is_told_what_never_to_print():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        def plant(w):
            ruled_fix(w.slice_dir, "a page")
            plan = w.slice_dir / "plan.md"
            plan.write_text(plan.read_text().replace(
                f"Target: {PROJECT}\n",
                f"Target: {PROJECT}\nNever print: keys/x.pem\n", 1))

        w = fixes_world(tmp, plant=plant)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "redact_secrets.py --root <repo> <range>" in prompt
        assert "`keys/x.pem`" in prompt and ":(exclude)keys/x.pem" in prompt


def test_a_commit_the_fixes_session_makes_outside_its_branch_is_kept():
    """Its base goes back to where it stood, and nothing of the pass lands."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"))
        before, made = sh(w.repo, "rev-parse", "main"), []

        def astray(loop):
            sh(w.repo, "checkout", "-q", "main")
            made.append(commit_file(w.repo, "b.txt", "astray\n", "astray"))

        r = FixesLoop(w.slice_dir, [], repo_root=w.repo,
                      wrap_ups=[(FIXES_DONE, astray)])
        assert fixes_to_exit(r) == 0
        assert sh(w.repo, "rev-parse", "main") == before
        assert sh(w.repo, "rev-parse", "aside/074-fixes") == made[0]
        [b1] = load_state(w.slice_dir)["fixes"]["entries"].values()
        assert "kept on `aside/074-fixes`" in b1["reason"]


def test_a_repo_the_plan_holds_gets_no_fixes_branch():
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp, plant=lambda w: ruled_fix(w.slice_dir, "a page"),
                        sibling=True,
                        holds="\n## Push holds\n\n- ../Sibling — the operator "
                              "pushes the chart\n")
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, doc_gates=[True],
                      wrap_ups=[(FIXES_DONE, fix_in(w.repo, "B1"))])
        assert fixes_to_exit(r) == 0
        prompt = r.wrap_up_sessions[0]["prompt"]
        assert "- The plan holds these repos (`## Push holds`)" in prompt
        assert "  - ../Sibling — the operator pushes the chart" in prompt
        assert f"  - {w.sib} — branch" not in prompt
        fx = load_state(w.slice_dir)["fixes"]
        assert list(fx["repos"]) == [str(w.repo)]
        assert not sh(w.sib, "branch", "--list", FIXES)
        assert {repo for repo, _ in r.delivery_gate_calls} == {"repo"}
        assert fx["entries"]["B1"]["state"] == "landed"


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
