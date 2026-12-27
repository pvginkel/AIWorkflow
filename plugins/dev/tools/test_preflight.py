"""Tests for preflight, the command: which profile runs which check, and what it says.

Triage dispatches nothing, so the control plane is not its to check; plan and run check it before
the repo is resolved. A failure is data, its check, its fact, its fix and the output it captured,
read on stderr as one message, or with `--json` as one object on stdout, pass or fail, with the
notes a pass carries. No profile checks the session's plugin copy any more. What each check finds
is in the suite of its module, `test_preflight_<subject>.py`.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_preflight.py` or via pytest.
"""

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import preflight  # noqa: E402
import preflight_answer  # noqa: E402
import preflight_config  # noqa: E402
import project_config  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_preflight import (  # noqa: E402
    DAEMON_DOWN,
    _main,
    a_config,
    fake_subprocess,
    run_json,
    run_main,
    stubbed,
)

# -- profile membership ------------------------------------------------------

def test_plan_and_run_gate_on_the_control_plane_and_triage_does_not():
    """Triage dispatches nothing and touches no kc surface — gating intake on
    live controller reachability would fail work that needs none of it."""
    assert "kc_status" in preflight.PROFILES["plan"]
    assert "kc_status" in preflight.PROFILES["run"]
    assert "kc_status" not in preflight.PROFILES["triage"]


def test_run_gates_on_both_procedure_doc_pointers():
    """The run loop resolves its test and doc phases through these pointers;
    a missing one is caught here, before any session is spawned."""
    assert "phase_pointers" in preflight.PROFILES["run"]
    assert "test_phase.strategy" in preflight_config.POINTERS
    assert "doc_phase.plan" in preflight_config.POINTERS


def test_triage_never_shells_out_to_kc_status():
    """A broken control plane cannot stop intake: triage goes straight from the
    PATH check to the repo (here a failing `git rev-parse`, its own exit 2)."""
    subproc = fake_subprocess(1, DAEMON_DOWN)
    code, message = run_main("triage", subproc)
    assert subproc.calls == [["git", "rev-parse", "--show-toplevel"]]
    assert code == 2 and "control plane" not in message


def test_the_control_plane_is_checked_before_the_repo_is_resolved():
    """Neither environment check needs the repo, and the whole run is doomed
    without a control plane — so it fails there, not on a later git/kc call."""
    for profile in ("plan", "run"):
        subproc = fake_subprocess(1, DAEMON_DOWN)
        code, message = run_main(profile, subproc)
        assert code == 2, f"{profile}: expected exit 2, got {code}"
        assert subproc.calls == [["kc", "status"]], (
            f"{profile}: nothing may run after the control plane fails")
        assert "control plane" in message


def test_slice_under_triage_is_a_usage_error():
    """`--slice` names the plan whose Targets plan and run check; triage
    reads no plan, so it is refused by argparse (exit 2) before anything
    runs."""
    stderr = io.StringIO()
    argv = ["preflight.py", "--for", "triage", "--slice", "7"]
    with patched(sys, argv=argv), \
            contextlib.redirect_stderr(stderr):
        try:
            preflight.main()
            raise AssertionError("expected SystemExit")
        except SystemExit as exit_:
            assert exit_.code == 2
    assert ("--slice applies to --for plan and --for run only"
            in stderr.getvalue())


# -- the output: a failure as data, --json ------------------------------------

def test_a_failure_under_json_is_one_object_on_stdout_and_nothing_on_stderr():
    """The check that failed, the fact it found, the fix and the output it
    captured, each a field a stage renders into an `action` document; the
    exit code is the failure's, as without --json."""
    code, report, stderr = run_json("run", fake_subprocess(1, DAEMON_DOWN))
    assert code == 2 and stderr == "", stderr
    assert report["result"] == "fail" and report["profile"] == "run"
    assert report["code"] == 2 and report["check"] == "kc_status"
    assert "broken control plane" in report["fact"]
    assert report["fix"].startswith("Mend the half")
    assert "connection refused" in report["output"]
    assert report["notes"] == []
    assert preflight_answer.NOTES is None, "a --json run leaves printing as it was"


def test_without_json_the_message_is_the_fact_then_the_fix_then_the_output():
    code, stdout, stderr = _main("run", fake_subprocess(1, DAEMON_DOWN))
    assert code == 2 and stdout == ""
    lines = stderr.splitlines()
    assert "broken control plane" in lines[0]
    assert lines[1].startswith("Mend the half")
    assert "connection refused" in stderr.split(lines[1], 1)[1]


def triage_stubs(calls, notes=()):
    """The triage profile's checks stubbed: each records its name, and the
    guard's removal makes the notes in `notes` as the real one does."""
    def guard(cfg):
        calls.append("remove_spec_tree_guard")
        for text in notes:
            preflight_answer.note("spec_tree_guard", text, warning=False)
    return {"check_kc": lambda: calls.append("check_kc"),
            "repo_root": lambda: Path("/work/App"),
            "load_config": lambda root: None,
            "check_pointer": lambda cfg, key: calls.append(key),
            "remove_spec_tree_guard": guard}


def test_a_pass_under_json_is_one_object_with_its_notes():
    """A note is printed as its line without --json, and is an entry of the
    object's `notes` with it — never both."""
    removed = "removed the retired spec-tree guard /work/Specs/.git/hooks/pre-commit"
    calls = []
    with stubbed(**triage_stubs(calls, [removed])):
        code, report, stderr = run_json("triage", fake_subprocess())
    assert code is None and stderr == ""
    assert report == {"result": "pass", "profile": "triage", "notes": [
        {"check": "spec_tree_guard", "note": removed}]}
    with stubbed(**triage_stubs([], [removed])):
        code, stdout, _ = _main("triage", fake_subprocess())
    assert code is None and stdout == removed + "\n"


def test_a_run_pass_under_json_says_what_the_runs_pushes_are():
    """`/dev:run-slice` asks first before a push that deploys while Pilot's
    auto pilot is off, so the run profile's pass says whether the run pushes
    and whether its push deploys, and whether the file says so or the
    default does; the other profiles' passes do not."""
    for over, said in (({}, {"enabled": True, "deploys": True, "deploys_stated": False}),
                       ({"push_deploys": False, "push_deploys_stated": True},
                        {"enabled": True, "deploys": False, "deploys_stated": True}),
                       ({"push": False, "push_deploys": False},
                        {"enabled": False, "deploys": False, "deploys_stated": False})):
        cfg = a_config(**over)
        with patched(preflight, run_profile=lambda args, cfg=cfg: cfg):
            code, report, stderr = run_json("run", fake_subprocess())
        assert code is None and stderr == ""
        assert report == {"result": "pass", "profile": "run", "notes": [], "push": said}
    with patched(preflight, run_profile=lambda args: a_config()):
        _, report, _ = run_json("plan", fake_subprocess())
    assert "push" not in report


def test_a_run_pass_under_json_says_that_the_phase_gates_select():
    """Only where they do: the object of a project that leaves the switch off
    is the one it always was."""
    for on in (True, False):
        cfg = a_config(gate_selection=on)
        with patched(preflight, run_profile=lambda args, cfg=cfg: cfg):
            _, run, _ = run_json("run", fake_subprocess())
            _, plan, _ = run_json("plan", fake_subprocess())
        assert run.get("phase_gate") == ({"selection": True} if on else None)
        assert ("phase_gate" in run) is on and "phase_gate" not in plan


def test_a_run_pass_under_json_says_that_the_doc_gate_selects():
    for on in (True, False):
        cfg = a_config(doc_gate_selection=on)
        with patched(preflight, run_profile=lambda args, cfg=cfg: cfg):
            _, run, _ = run_json("run", fake_subprocess())
            _, plan, _ = run_json("plan", fake_subprocess())
        assert run.get("doc_gate") == ({"selection": True} if on else None)
        assert ("doc_gate" in run) is on and "doc_gate" not in plan
        assert "phase_gate" not in run


def test_a_run_pass_under_json_says_that_the_run_takes_origin():
    for over, on in (({"take_origin": True}, True),
                     ({"test_phase": False}, True),
                     ({"test_phase": False, "push": False}, False),
                     ({}, False)):
        cfg = a_config(**over)
        with patched(preflight, run_profile=lambda args, cfg=cfg: cfg):
            _, run, _ = run_json("run", fake_subprocess())
            _, plan, _ = run_json("plan", fake_subprocess())
        assert run.get("devlock") == ({"take_origin": True} if on else None)
        assert ("devlock" in run) is on and "devlock" not in plan


def test_a_run_pass_under_json_names_the_repos_of_each_delivery_command():
    """By folder name, in the table's order; a command no repo names has no
    key, and a project with no table has no `delivery`. `others` says whether
    a repo with no entry is checked."""
    entry = project_config.RepoDelivery
    app = entry(Path("/work/App"), before=("scan",), follow="f")
    deploy = entry(Path("/work/AppDeploy"), follow="f")
    for table, others, said in (
            ((app, deploy), (), {"before": ["App"],
                                 "follow": ["App", "AppDeploy"],
                                 "others": False}),
            ((entry(Path("/work/App"), push="w"),), ("scan",),
             {"push": ["App"], "others": True}),
            ((), ("scan",), {"others": True}),
            ((), (), None)):
        cfg = a_config(delivery=table, delivery_others=others)
        with patched(preflight, run_profile=lambda args, cfg=cfg: cfg):
            _, run, _ = run_json("run", fake_subprocess())
            _, plan, _ = run_json("plan", fake_subprocess())
        assert run.get("delivery") == said
        assert ("delivery" in run) is bool(said) and "delivery" not in plan


def test_no_profile_checks_the_sessions_plugin_copy():
    """The stale-plugin line went with Pilot launching the plugin: no
    profile names a plugin check, and preflight has none to run."""
    for profile, checks in preflight.PROFILES.items():
        assert not any("plugin" in c for c in checks), profile
    assert not hasattr(preflight, "check_plugin_current")


if __name__ == "__main__":
    _tests = [v for k, v in sorted(globals().items())
              if k.startswith("test_") and callable(v)]
    for _fn in _tests:
        _fn()
        print(f"ok  {_fn.__name__}")
    print(f"\n{len(_tests)} passed")
