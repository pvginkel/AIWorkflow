"""Tests for run_push_check.py: what an acceptance round left unpushed, and whether the project
pushes at all by the time it is over.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_push_check.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
from tail_prompts import PUSH_CHECK_LINE  # noqa: E402
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import specs_phase  # noqa: E402
from testkit_script import rewrites_rc  # noqa: E402
from testkit_slice import (  # noqa: E402
    flat,
    load_report,
    load_state,
    make_slice,
    pushes,
    rc,
    sibling_phase_slice,
)

# -- the push check: every repo the slice touched is on its origin ------------
#
# Nothing in the driver pushes a code phase — `_run_phase` ff-merges locally
# in whichever repo the phase targeted — so the push is Acceptance's, per
# its procedure doc. A reviewed-but-unpushed sibling commit never reaches the
# deploy it was meant for (one run's dev roll crash-looped that way), so the
# driver checks once Acceptance is over.

def test_unpushed_sibling_is_nudged_back_to_the_test_session():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "1"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append((session_id, prompt))
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1
        session_id, prompt = nudges[0]
        assert session_id == "sess-test", "the test agent's own session"
        assert str(sib) in prompt and "1 commit(s)" in prompt
        assert "Do not start other work" in prompt
        # the check probed the sibling, not just the invoking repo
        assert any(str(root) == str(sib) and c[0] == "rev-list"
                   for root, c in r.fake_git.calls)


def test_still_unpushed_past_the_cap_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(sib)] = "3"
        nudges = []
        r._nudge = lambda *a, **kw: nudges.append(a)
        assert run_to_exit(r) == 3
        cap = driver_config.PUSH_NUDGE_CAP
        assert len(nudges) == cap
        # each nudge says which it is of the cap, and what follows it
        for n, (prompt, *_) in enumerate(nudges, 1):
            assert (f"This is push nudge {n} of {cap}: work still unpushed "
                    "after the last one stops the run.") in flat(prompt), n
        # and the test agent's own dispatch said so before it reported
        test_prompt = flat(next(p for role, p in r.prompts
                                if role == "test-agent"))
        assert (f"{flat(PUSH_CHECK_LINE.format(cap=cap))}"
                in test_prompt)
        assert ("A repo that does not is nudged back to this session, at "
                f"most {cap} times; still unpushed after the last nudge, the "
                "run stops.") in test_prompt
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and bail["question"] is False
        assert str(sib) in bail["details"] and "3 commit(s)" in bail["details"]
        assert load_state(slice_dir)["run_phase"] == "acceptance"
        assert not r.fake_git.mutations("push")


def test_a_repo_with_no_origin_branch_at_all_counts_as_unpushed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.no_origin.add(str(sib))
        prompts = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            prompts.append(prompt)
            r.fake_git.no_origin.clear()

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(prompts) == 1 and "no origin/main at all" in prompts[0]


def test_push_check_skips_the_spec_repo():
    """The spec repo's commits are the slice's own record — the run pushes
    them itself (`_push_spec`) and nothing deploys from them."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir,
                         [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        specs = specs_phase(slice_dir, tmp)
        r.fake_git.unpushed[str(specs)] = "4"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("the spec repo must not be push-checked"))
        assert run_to_exit(r) == 0
        # never probed against origin (it is still fetched at phase start,
        # like any target repo the driver points an agent at, and the merge
        # still measures the branch against its LOCAL base)
        assert not [c for root, c in r.fake_git.calls
                    if c[0] == "rev-list" and str(root) == str(specs)
                    and any(a.startswith("origin/") for a in c)]


def test_clean_test_phase_checks_the_invoking_repo_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [V["exec_done"], V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "2"
        r._nudge = lambda *a, **kw: None
        assert run_to_exit(r) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "unpushed" and str(repo) in bail["details"]


# -- a project that does not push, or starts to in the run --------------------

def test_a_project_that_never_pushes_reports_no_outstanding_keystroke():
    """A standing mode is not an outstanding action: `push.enabled = false`
    says every run stays local, so there is nothing for the operator to do
    later — unlike a plan hold, which is one slice's exception."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert "hold lifts" not in load_report(slice_dir)


def test_push_disabled_leaves_every_commit_local():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(
            tmp, config=rc(test=False, doc=False, push=False))
        script = [V["exec_done"], V["review_signoff"], V["test_clean"]]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        assert run_to_exit(r) == 0
        assert pushes(r) == []


# A phase that switches `[push] enabled = true` on — every project's first
# deploy slice does — got no push check: `cfg` is read once, at the run's start
# (AIWF-80). The driver reads `push.enabled` again at each push point — the
# push check, and its own push with `test_phase` off — and nothing else in the
# config.

def test_a_phase_that_switches_push_on_gets_the_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc(push=False))
        script = [(*V["exec_done"], rewrites_rc(rc())), V["review_signoff"],
                  *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        r.fake_git.unpushed[str(repo)] = "3"
        nudges = []

        def fake_nudge(prompt, cwd, session_id, label, role):
            nudges.append(prompt)
            r.fake_git.unpushed.clear()   # the nudged session pushes

        r._nudge = fake_nudge
        assert run_to_exit(r) == 0
        assert len(nudges) == 1 and "3 commit(s)" in nudges[0]
        assert pushes(r) == []


def test_a_phase_that_switches_push_off_gets_no_push_check():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        script = [(*V["exec_done"], rewrites_rc(rc(push=False))),
                  V["review_signoff"], *TAIL]
        r = ScriptedLoop(slice_dir, script, repo_root=repo)
        # pushing, this would be nudged
        r.fake_git.unpushed[str(repo)] = "3"
        r._nudge = lambda *a, **kw: (_ for _ in ()).throw(
            AssertionError("a project that stopped pushing is not nudged"))
        assert run_to_exit(r) == 0
        assert pushes(r) == []


def test_a_config_broken_mid_run_bails_at_the_push_check_and_resumes():
    """Not the exit 2 a config broken before the run gives: the run's own
    work broke it, so fixing the file and resuming is the way out. Broken by
    the review, after Refactoring read it, Delivery is the next to read it;
    broken by the test agent, the push check behind that session."""
    broken = rewrites_rc(rc() + "[push]\nenable = false\n")
    for script, stage in (
            ([(*V["review_signoff"], broken), *TAIL], "delivery"),
            ([V["review_signoff"], V["doc_done"], (*V["test_clean"], broken)],
             "acceptance")):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], *script],
                             repo_root=repo)
            assert run_to_exit(r) == 3
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert bail["reason"] == "protocol_failure"
            assert "unknown key(s): `enable`" in bail["details"]
            assert "`push.enabled`" in bail["details"]
            assert "fix it, then resume" in bail["details"]
            assert load_state(slice_dir)["run_phase"] == stage
            assert pushes(r) == []

            (repo / ".aiworkflowrc").write_text(rc())
            r2 = ScriptedLoop(slice_dir, [V["test_clean"]], resume=True,
                              repo_root=repo)
            assert run_to_exit(r2) == 0
            assert load_state(slice_dir)["run_phase"] == "done"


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
