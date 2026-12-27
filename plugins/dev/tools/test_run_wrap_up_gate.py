"""Tests for run_wrap_up_gate.py: the gate on the wrap-up's commits, in the primary repo and in a
sibling: a red once and twice, a command past its time, a ruling, and a container lost under it.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_wrap_up_gate.py` or via pytest.
"""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import driver_config  # noqa: E402
import loop_errors  # noqa: E402
from testkit_doc_gate import (  # noqa: E402
    gate_record,
    in_the_split,
    log_of,
    lost_on_test,
    selecting_tail,
)
from testkit_driver import PROJECT, RunLoop  # noqa: E402
from testkit_environment import LOST_LINE  # noqa: E402
from testkit_gate import APP_TEST, CEXEC_MISSING  # noqa: E402
from testkit_git import plain_git, sh  # noqa: E402
from testkit_loop import ScriptedLoop, run_to_exit, same_repos  # noqa: E402
from testkit_slice import (  # noqa: E402
    component_argv,
    entries_in_full,
    load_state,
    make_slice,
    phase_section,
    plant_waiting,
    rc,
    records_in,
    rows_of,
    ruled_plan,
    sibling_phase_slice,
)
from testkit_sweep import counted, kc_pytest_out, verbs  # noqa: E402
from testkit_wrap_up import (  # noqa: E402
    SW1,
    W1,
    WRAP,
    WRAP_DONE,
    left_out_event,
    left_out_run,
    main_of,
    wrap_script,
    wrap_up_branches,
    wrap_up_fixes,
)


def test_a_red_sibling_gate_leaves_the_whole_wrap_up_out():
    with tempfile.TemporaryDirectory() as tmp:
        r, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
            "and is green without them (output in ", "done",
            wrap_gates=[False, False])
        # the primary, gated last, was never reached
        assert r.doc_gate_calls == []
        rows = [h for h in load_state(r.slice_dir)["history"]
                if h["role"] == "wrap-up-gate"]
        assert [(h["outcome"], h.get("without")) for h in rows] == [
            ("red", None), ("red", None), ("green", APP_TEST)]


def test_a_sibling_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """One red is one sample (AIWF-143): the same tree is gated once more
    before anything is left out, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False, True])
        assert run_to_exit(r) == 0
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))] * 2
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        assert main_of(r, repo) == ["d1", W1, "m0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert [h["outcome"] for h in state["history"]
                if h["role"] == "wrap-up-gate"] == ["red", "green"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()


def test_a_primary_gate_red_with_its_commits_and_green_without():
    with tempfile.TemporaryDirectory() as tmp:
        r, slice_dir, *_ = left_out_run(
            tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
            f"`{APP_TEST}` in repo is red with its commits on two runs, and "
            "is green without them", "done", doc_gates=[False, False])
        # red on the wrap-up branch twice, the same tree; the sibling's gate
        # was green, and its commits are left out too
        assert r.wrap_gate_calls
        assert r.doc_gate_calls == [False, False]
        assert r.bare_gate_calls == [APP_TEST.split()]
        assert (f"[wrap-up] `{APP_TEST}` in repo is red with its commits — "
                "once more on the same tree before anything is concluded") \
            in (slice_dir / "log.txt").read_text()
        # the entry the wrap-up fixed says so in the document, never that no
        # wrap-up reached it
        doc = (slice_dir / "close-out.md").read_text()
        assert "Not reached" not in doc
        assert ("**Reached, not landed.** The wrap-up reached this entry and "
                f"fixed it in `{W1}`, and was left out of the landing: "
                f"`{APP_TEST}` in repo is red with its commits on two runs, "
                "and is green without them (output in "
                f"{slice_dir / 'doc_gate_r2.log'}). What it committed stays on "
                f"`{WRAP}`, unmerged, and the entry is back as it stood before "
                "the wrap-up.\n\nIn its words: fixed\n\n**Unlabelled.** The "
                "entry carries no labels") in doc


def test_a_primary_gate_red_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 031 (AIWF-143): one timeout in 497 tests red the gate with
    the wrap-up's commits, the run without them was green, and five fixes
    were thrown away on one sample. The same tree is gated once more first,
    and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=[False, True])
        assert run_to_exit(r) == 0
        # red, then green on the same branch — no run without its commits
        assert r.doc_gate_calls == [False, True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert main_of(r, sib) == [SW1, "s0"]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        assert "base_reds" not in state["wrap_up"]


def test_a_siblings_lint_red_with_the_wrap_ups_commits_leaves_it_out():
    """No test is: its suites are never reached."""
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        r, repo = selecting_tail(tmp, rc())
        wrap_up_branches(repo)
        r.repo_root = Path(tmp) / "primary"
        ran = []

        def gate(argv, cwd, log_file, env=None):
            ran.append((f"{argv[4]} {argv[2]}",
                        sh(repo, "rev-parse", "--abbrev-ref", "HEAD")))
            return 1 if ran[-1] == ("backend lint", WRAP) else 0

        r._wrap_up_gate_exec = gate
        try:
            with in_the_split(r):
                r._wrap_up_gate(gate_record(r), repo, WRAP, "main")
            raise AssertionError("it landed")
        except loop_errors.WrapUpLeftOut as e:
            assert e.reason.startswith(
                "`kc project lint --project backend` in repo is red with its "
                "commits on two runs, and is green without them (")
        assert ran == [("frontend lint", WRAP), ("backend lint", WRAP),
                       ("backend lint", WRAP), ("backend lint", "main")]


def test_a_siblings_lint_whose_tool_this_pod_lacks_is_no_red():
    """As in the primary repo: nothing the wrap-up changed can fix it, and the
    gate goes on to the suites, where a red one of its own leaves it out."""
    for broke in (False, True):
        with tempfile.TemporaryDirectory() as tmp, plain_git():
            r, repo = selecting_tail(tmp, rc())
            wrap_up_branches(repo)
            r.repo_root = Path(tmp) / "primary"
            ran = []

            def gate(argv, cwd, log_file, env=None, broke=broke, repo=repo,
                     ran=ran):
                ran.append(f"{argv[4]} {argv[2]}")
                if argv[2] == "lint":
                    log_file.write(CEXEC_MISSING)
                    return 1
                return int(broke and ran[-1] == "backend test" and sh(
                    repo, "rev-parse", "--abbrev-ref", "HEAD") == WRAP)

            r._wrap_up_gate_exec = gate
            wu, reason = gate_record(r), None
            try:
                with in_the_split(r):
                    r._wrap_up_gate(wu, repo, WRAP, "main")
            except loop_errors.WrapUpLeftOut as e:
                reason = e.reason
            assert "[wrap-up] `kc project lint --project backend` in repo " \
                "unrunnable — cexec tool" in log_of(r)
            assert "base_reds" not in wu and (reason is not None) is broke
            assert ("is green without them" in reason) if broke else \
                ran == verbs("frontend", "backend")


def test_a_red_a_ruling_accepts_leaves_no_wrap_up_out_in_a_sibling_either():
    """Passed over after its one run, as in the primary repo: no run without
    the commits, no defect and no card."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        why = "red before this slice, ANS-99"
        ruled_plan(slice_dir, f"accept {PROJECT} test — {why}",
                   f"accept ../Sibling test — {why}",
                   body=phase_section("1", "Chart change", "../Sibling"))
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         sweep_reds={(PROJECT, "test")},
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         wrap_gates=[False])
        assert run_to_exit(r) == 0 and not r.script
        assert r.wrap_gate_calls == [(component_argv(PROJECT), str(sib))]
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert "base_reds" not in state["wrap_up"]
        assert state["sweep_runs"] == 1
        assert main_of(r, sib) == [SW1, "s0"]
        store = json.loads((slice_dir / "close-out.json").read_text())
        assert [e["id"] for e in store["entries"]
                if e["kind"] == "defect"] == ["B1"]
        assert (f"[wrap-up] `{APP_TEST}` in Sibling is red, accepted by "
                f"plan.md's `## Driver rulings` ({why}) — the gate goes on") \
            in (slice_dir / "log.txt").read_text()


def test_a_ruling_on_another_command_accepts_no_red_suite_in_a_sibling():
    """On that repo's lint, or on the primary's component of the same name:
    the suite the wrap-up broke there leaves it out."""
    for ruling in (f"accept {PROJECT} test", "accept ../Sibling lint"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo, sib = sibling_phase_slice(tmp)
            ruled_plan(slice_dir, f"{ruling} — red before this slice, ANS-99",
                       body=phase_section("1", "Chart change", "../Sibling"))
            plant_waiting(slice_dir)
            r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False, False, True])
            assert run_to_exit(r) == 0 and not r.script
            wu = load_state(slice_dir)["wrap_up"]
            assert wu["outcome"] == "left_out", ruling
            assert wu["reason"].startswith(
                f"`{APP_TEST}` in Sibling is red with its commits on two runs, "
                "and is green without them (")


def test_a_primary_gate_timed_out_once_and_green_on_its_rerun_lands_the_wrap_up():
    """Slice 038 (AIWF-176): the gate with the wrap-up's commits ran
    `kc project test` past GATE_TIMEOUT, and the wrap-up was left out on
    that one run. A timeout there is a red: the same tree is gated once
    more, and a green there lands the wrap-up."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout", True])
        assert run_to_exit(r) == 0
        assert not (slice_dir / "bailout.json").exists()
        # timed out, then green on the same branch — no run without its
        # commits
        assert r.doc_gate_calls == ["timeout", True]
        assert r.bare_gate_calls == []
        assert main_of(r, repo) == ["d1", W1, "m0"]
        assert r.fake_git.refs[str(sib)]["main"] == SW1
        state = load_state(slice_dir)
        assert state["wrap_up"]["outcome"] == "landed"
        assert not left_out_event(slice_dir)
        narration = (slice_dir / "log.txt").read_text()
        assert ("[wrap-up] gate #1 timed out — doc gate `kc project "
                f"test` exceeded {driver_config.GATE_TIMEOUT}s (output in "
                f"{slice_dir / 'doc_gate_r1.log'})") in narration
        assert (f"[wrap-up] `{APP_TEST}` in repo timed out with its commits — "
                "once more on the same tree before anything is concluded") \
            in narration
        assert "is red with its commits" not in narration


def test_a_primary_gate_timed_out_twice_goes_to_the_run_without_its_commits():
    """Timed out on both runs with its commits, the wrap-up goes on as two
    reds do: once more without them, which tells whose red it is."""
    # a timeout and a red, either way round, say that there was one of each
    mixed = "went red and timed out with its commits"
    for gates, went in ((["timeout", "timeout"],
                         "timed out with its commits on two runs"),
                        (["timeout", False], mixed),
                        ([False, "timeout"], mixed)):
        with tempfile.TemporaryDirectory() as tmp:
            r, slice_dir, *_ = left_out_run(
                tmp, lambda repo, sib: (WRAP_DONE, wrap_up_fixes(repo, sib)),
                f"`{APP_TEST}` in repo {went}, and is green without them "
                "(output in ", "done", doc_gates=gates)
            assert r.doc_gate_calls == gates
            assert (f"[wrap-up] `{APP_TEST}` in repo {went} — once on main "
                    "without them") in (slice_dir / "log.txt").read_text()
            assert (f"(output in {slice_dir / 'doc_gate_r2.log'})"
                    in load_state(slice_dir)["wrap_up"]["reason"])
    # past the time without them too: the base's, and the wrap-up lands
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = ScriptedLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                         wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                         doc_gates=["timeout"] * 2, bare_gates=["timeout"])
        assert run_to_exit(r) == 0
        assert main_of(r, repo) == ["d1", W1, "m0"]
        [red] = load_state(slice_dir)["wrap_up"]["base_reds"]
        assert red["tests"] is None


# -- a tool container lost, and the gates beyond the phase gate (AIWF-259) ------
#
# PilotApp slice 066's sweep row read `PilotApp/frontend test → RED
# (reproduced)` when the modern-app tool container had died at its 8Gi limit:
# the loop-tail sweep, the doc gate and the wrap-up gate never asked, and kc
# keeps no termination for a tool container — cexec's lost-connection line at
# the end of the command's output is its one sign. Every gate now reads both,
# and a killed sweep row names the kill and is not re-run.

class RealDocGateLoop(ScriptedLoop):
    """ScriptedLoop running the driver's own gates after the full test run,
    their kc runs scripted by `doc_exec(argv, log_file) → rc` (all green when
    None); each command run is in `doc_exec_calls`."""

    _run_doc_gate = RunLoop._run_doc_gate

    def __init__(self, slice_dir, script, doc_exec=None, **kw):
        super().__init__(slice_dir, script, **kw)
        self.doc_exec = doc_exec
        self.doc_exec_calls = []

    def _doc_gate_exec(self, argv, log_file, env=None):
        self.doc_exec_calls.append(" ".join(argv))
        return self.doc_exec(argv, log_file) if self.doc_exec else 0


ALL_DOC_GATE = [f"kc project {verb} --project {PROJECT}"
                for verb in ("lint", "build", "test")]


class LostWrapGateLoop(ScriptedLoop):
    """ScriptedLoop whose red wrap-up gate commands end on cexec's line for
    the modern-app tool container, lost while they ran."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        if rc_:
            log_file.write(LOST_LINE)
        return rc_


def resume_wrap_up(r, slice_dir, repo, *roots, loop=ScriptedLoop, **kw):
    """The resume after a stop inside the wrap-up, on the ref model `r` left:
    the wrap-up's session commits again."""
    r2 = loop(slice_dir, r.script, resume=True, repo_root=repo,
              wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, *roots))], **kw)
    same_repos(r2, r)
    for sha in (W1, SW1):
        r2.fake_git.parents.pop(sha, None)
    return r2


def assert_stopped_in_the_wrap_up(slice_dir):
    """The wrap-up stopped for the operator, neither left out nor decided."""
    bail = json.loads((slice_dir / "bailout.json").read_text())
    assert (bail["reason"], bail["phase"], bail["question"]) \
        == ("service_oom_killed", None, True)
    state = load_state(slice_dir)
    assert state["run_phase"] == "wrap-up" and "doc_phase" not in state
    assert state["wrap_up"]["outcome"] is None, "not left out"
    assert not left_out_event(slice_dir)
    assert ("[wrap-up] stopped for the operator, not left out"
            in (slice_dir / "log.txt").read_text())
    return bail


def assert_stop_entered(slice_dir):
    """The resume entered that stop under the stage it was in."""
    assert "Run paused for an operator question in the wrap-up" \
        in entries_in_full(slice_dir)


def test_a_killed_wrap_up_sibling_gate_bails_and_the_resume_starts_it_over():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = LostWrapGateLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                             wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))],
                             wrap_gates=[False])
        assert run_to_exit(r) == 4
        bail = assert_stopped_in_the_wrap_up(slice_dir)
        assert (f"lost mid-run, during `kc project test --project {PROJECT}` "
                f"in {sib} (output in "
                f"{slice_dir / 'wrap_up_gate_r1.log'})") in bail["details"]
        # one run, no second: the same tree meets the same limit; the
        # sibling's tree back on its base, nothing landed
        assert len(r.wrap_gate_calls) == 1 and r.doc_gate_calls == []
        calls = [(str(root), c) for root, c in r.fake_git.calls]
        gated = calls.index((str(sib), ("checkout", WRAP)))
        assert (str(sib), ("checkout", "main")) in calls[gated:]
        assert r.fake_git.refs[str(sib)]["main"] == "s0"
        assert r.fake_git.refs[str(repo)]["main"] == "m0"
        assert ("[wrap-up] modern-app tool container lost mid-run while `kc "
                f"project test --project {PROJECT}` ran in Sibling — the "
                "environment's, not the "
                "commits': the run stops for the operator") \
            in (slice_dir / "log.txt").read_text()

        r2 = resume_wrap_up(r, slice_dir, repo, sib)
        assert run_to_exit(r2) == 0
        assert len(r2.wrap_up_sessions) == 1
        assert "the stage starts again from a clean slate" \
            in (slice_dir / "log.txt").read_text()
        assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
        assert_stop_entered(slice_dir)
        assert main_of(r2, sib) == [SW1, "s0"]
        assert main_of(r2, repo) == ["d1", W1, "m0"]


def test_a_killed_wrap_up_doc_gate_bails_and_the_resume_starts_it_over():
    """The gate with its commits, and the run without them: a kill in either
    says nothing of whose red it is."""
    def red_then_lost(argv, log_file):
        tests.append(argv)
        if len(tests) == 3:
            log_file.write(LOST_LINE)
        return 1

    for doc_exec, ran in (
            (lost_on_test, ALL_DOC_GATE),
            # red twice on the branch, then lost on the base
            (lambda argv, log_file: 0 if argv[2] != "test"
             else red_then_lost(argv, log_file),
             [*ALL_DOC_GATE, APP_TEST, APP_TEST])):
        with tempfile.TemporaryDirectory() as tmp:
            tests = []
            slice_dir, repo = make_slice(tmp)
            plant_waiting(slice_dir)
            r = RealDocGateLoop(slice_dir, wrap_script(repo), repo_root=repo,
                                wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo))],
                                doc_exec=doc_exec)
            assert run_to_exit(r) == 4
            assert_stopped_in_the_wrap_up(slice_dir)
            assert [cmd for cmd in r.doc_exec_calls
                    if cmd not in ALL_DOC_GATE[:2]] == ran[2:]
            # the tree back on the base, and nothing landed
            calls = [c for root, c in r.fake_git.calls
                     if str(root) == str(repo)]
            gated = calls.index(("checkout", WRAP))
            assert ("checkout", "main") in calls[gated:]
            assert main_of(r, repo) == ["m0"]

            r2 = resume_wrap_up(r, slice_dir, repo, loop=RealDocGateLoop)
            assert run_to_exit(r2) == 0
            assert len(r2.wrap_up_sessions) == 1
            # its own gate, then Delivery's
            assert r2.doc_exec_calls == ALL_DOC_GATE * 2
            # its count of gates goes on, so no earlier log is written over
            assert load_state(slice_dir)["wrap_up"]["gate_runs"] \
                == len(ran) // 2 + 1
            assert load_state(slice_dir)["wrap_up"]["outcome"] == "landed"
            assert main_of(r2, repo) == ["d1", W1, "m0"]


# -- the driver counts each suite's tests (D7) ---------------------------------
#
# The operator ruled (2026-11-16) that the driver reads each suite's test count
# from its own gate log as the gate ends, and keeps it in the gate's record and
# in each sweep row: `test_counts`, only where a count was read.

class WrapCountsLoop(ScriptedLoop):
    """ScriptedLoop whose wrap-up gate prints a pytest summary per
    component."""

    def _wrap_up_gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._wrap_up_gate_exec(argv, cwd, log_file)
        log_file.write(kc_pytest_out("chart", 4))
        return rc_


def test_a_wrap_up_gate_keeps_the_tests_its_command_counted():
    with tempfile.TemporaryDirectory() as tmp, records_in(tmp) as rec:
        slice_dir, repo, sib = sibling_phase_slice(tmp)
        plant_waiting(slice_dir)
        r = WrapCountsLoop(slice_dir, wrap_script(repo, sib), repo_root=repo,
                           wrap_ups=[(WRAP_DONE, wrap_up_fixes(repo, sib))])
        assert run_to_exit(r) == 0
        [gate] = rows_of(slice_dir, "wrap-up-gate")
        assert gate["outcome"] == "green"
        assert gate["test_counts"] == [counted(sib, "chart", 4)]
        kept = json.loads((rec.of(slice_dir) / "gates"
                           / "wrap-up-gate_1.json").read_text())
        assert kept["test_counts"] == gate["test_counts"]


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
