"""Tests for run_needs — what a run checks before its first dispatch: the actions owed
before it, its repos' tools and services, and their setup.

Sessions, git, kc and the gate are faked (testkit_loop.py). Stdlib only; runs standalone and
under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_run_needs.py` or via pytest.
"""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_out_edits  # noqa: E402
import close_out_store  # noqa: E402
import kc_environment  # noqa: E402
import run_needs  # noqa: E402
from testkit_driver import (  # noqa: E402
    PROJECT,
    REAL_RUNNING_SERVICES,
    REAL_RUNNING_TOOLS,
    RUNNING_SERVICES,
    RunLoop,
    patched,
    run_loop,
)
from testkit_environment import (  # noqa: E402
    deploy_repo,
    host_config,
    host_services,
    inventory_repo,
)
from testkit_fixes import FixesLoop, fixes_world  # noqa: E402
from testkit_git import commit_file, plain_git, sh  # noqa: E402
from testkit_loop import (  # noqa: E402
    TAIL,
    ScriptedLoop,
    V,
    dry_run_from,
    dry_run_repo,
    run_to_exit,
)
from testkit_slice import (  # noqa: E402
    SETUP_ARGV,
    load_state,
    make_sibling,
    make_slice,
    phase_section,
    ruled_plan,
)

# -- open pre-run actions ---------------------------------------------------

PRERUN = "Before /dev:run-slice: push the toolchain commits, then kc env restart"
AFTER_RUN = "Push HelmCharts by hand when its hold lifts"


def report_with_actions(slice_dir, *headlines):
    """A close-out report whose actions hold `headlines` as A1, A2, … — live,
    as the plan loop leaves them."""
    close_out_store.init_report(slice_dir)
    for h in headlines:
        close_out_store.append_entry(slice_dir, "action", h, "body", consequence="x")


def test_an_open_pre_run_action_refuses_the_run_until_struck():
    """Slice 027's P1 writer was dispatched while its `Before /dev:run-slice`
    action was live and came back blocked on the tool it would have
    provided. The run stops before any dispatch — an operator question —
    and a resume with the entry still live stops again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        report_with_actions(slice_dir, AFTER_RUN, PRERUN)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "prerun_action" and bail["question"] is True
        assert f"- A2 — {PRERUN}: no check shows it done" in bail["details"]
        assert "A1" not in bail["details"], "an after-run action never refuses"
        # the document the session registers: an action per open one
        doc = Path(bail["document"]).read_text()
        assert Path(bail["document"]).parent == slice_dir / "asks"
        assert f"## {PRERUN}\n" in doc and "```action id=A2\n" in doc
        assert "**Open.** No check shows this done" in doc
        assert "A1" not in doc
        state = load_state(slice_dir)
        assert state["run_phase"] == "phases"
        assert state["bailouts"][-1]["reason"] == "prerun_action"

        r = ScriptedLoop(slice_dir, [], resume=True, repo_root=repo)
        assert run_to_exit(r) == 4
        assert not r.spawned
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "prerun_action"

        close_out_edits.strike_entry(
            slice_dir, "A2", "pushed and restarted", by="operator")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r) == 0
        assert r.spawned
        assert load_state(slice_dir)["prerun_held"] == ["A2"]


def test_an_after_run_action_alone_never_refuses_the_run():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        report_with_actions(slice_dir, AFTER_RUN,
                            "Settle V3 after the operator's DNS cutover")
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                     *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0


def test_the_pre_run_match_takes_backticks_and_any_case():
    for headline in ("Before `/dev:run-slice`: publish the image",
                     "before /DEV:RUN-SLICE — publish the image"):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            report_with_actions(slice_dir, headline)
            r = ScriptedLoop(slice_dir, [], repo_root=repo)
            assert run_to_exit(r) == 4, headline
            assert f"- A1 — {headline}" in json.loads(
                (slice_dir / "bailout.json").read_text())["details"]
    assert close_out_store.prerun_actions(Path("/nonexistent")) == []
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, _ = make_slice(tmp, repo=False)
        close_out_store.init_report(slice_dir)
        assert close_out_store.prerun_actions(slice_dir) == []


def test_a_dry_run_lists_open_pre_run_actions_without_failing():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        report_with_actions(slice_dir, AFTER_RUN, PRERUN)
        loop = RunLoop(slice_dir, resume=False)
        loop.repo_root = root
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                run_loop.cmd_dry_run(loop)
            except SystemExit as e:
                raise AssertionError(
                    f"dry run must pass, exited {e.code}") from None
        text = out.getvalue()
        assert ("  pre-run  A2  open — a real run evaluates it before it "
                "starts: " + PRERUN) in text
        assert "A1" not in text


def _prerun_with_check(slice_dir, check, headline=PRERUN):
    close_out_store.init_report(slice_dir)
    return close_out_store.append_entry(slice_dir, "action", headline, "body",
                                        consequence="x", check=check)


def test_a_pre_run_action_whose_checks_hold_is_struck_by_the_driver():
    """AIWF-88 D3: nobody comes back to strike what the pod already shows;
    the run starts, and the held actions are never evaluated again."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        _prerun_with_check(slice_dir, "env PILOT_TEST_TOKEN; slice 73 completed")
        (slice_dir.parent / "completed" / "073_done").mkdir(parents=True)
        r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"], *TAIL],
                         repo_root=repo)
        r.step = "T4"
        with patched(os, environ={**os.environ, "PILOT_TEST_TOKEN": "t"}):
            assert run_to_exit(r) == 0
        # the step the brief gave is the close-out's too
        assert json.loads((slice_dir / "close-out.json").read_text())["step"] == "T4"
        entry = json.loads((slice_dir / "close-out.json").read_text())["entries"][0]
        assert entry["strike"]["by"] == "the run loop"
        assert entry["strike"]["reason"] == (
            "its checks hold: env PILOT_TEST_TOKEN; slice 73 completed")
        assert load_state(slice_dir)["prerun_held"] == ["A1"]


def test_a_pre_run_check_that_fails_stops_the_run_struck_or_not():
    """D4: a check that fails is an open action, a strike notwithstanding —
    slice 007's was struck while the commit it waited on was unpushed. The
    document says which check and why."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        _prerun_with_check(slice_dir, "env PILOT_ABSENT_TOKEN")
        close_out_edits.strike_entry(slice_dir, "A1", "restarted", by="operator")
        env = {k: v for k, v in os.environ.items() if k != "PILOT_ABSENT_TOKEN"}
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.step = "T7"
        with patched(os, environ=env):
            assert run_to_exit(r) == 4
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "prerun_action"
        assert ("- A1 — " + PRERUN + ": `env PILOT_ABSENT_TOKEN` — "
                "PILOT_ABSENT_TOKEN is not set in this pod") in bail["details"]
        doc = Path(bail["document"]).read_text()
        assert doc.startswith("---\ntitle: \"Slice 074: owed before its run\"\n"
                              "step: T7\n---\n") or "step: T7" in doc.split("---")[1]
        assert "**Not met yet.**" in doc
        assert "- `env PILOT_ABSENT_TOKEN`: PILOT_ABSENT_TOKEN is not set in this pod" in doc
        assert "```action id=A1\ncheck: env PILOT_ABSENT_TOKEN\n```" in doc
        assert load_state(slice_dir)["step"] == "T7"
        assert load_state(slice_dir)["prerun_held"] == []


# -- tool containers: a Target repo's `cexec <tool>` against the pod (AIWF-24)
#
# FieldnotesApp slice 001's P6 gated FieldnotesDeploy from an environment
# without `aac-tools`: the code-writer handed back `blocked` after ten
# minutes, on a fix (config.yaml + `kc env restart`) that ends the session
# resuming the run. Ansible 033 bailed at the sweep on KubeCoder's missing
# `python`/`frontend`. The check asks the operator before any dispatch, and a
# gate that meets cexec's missing-tool line mid-run is never a red to fix.

def test_a_describe_that_fails_passes_the_check_with_a_warning():
    with tempfile.TemporaryDirectory() as tmp:
        sib = deploy_repo(tmp)

        def broken():
            raise ValueError("`kc env describe --output=json` failed (rc=1)")

        logged = []
        with patched(kc_environment, running_tools=broken):
            assert run_needs.tools_check([sib], [], Path(tmp),
                                         logged.append) is None
        assert logged and logged[0].startswith("warning: tool check skipped")
        # and the seam itself turns a kc that answers nonsense into the error
        bad = subprocess.CompletedProcess([], 0, stdout='{"name": "x"}',
                                          stderr="")
        with patched(kc_environment.subprocess, run=lambda *a, **kw: bad):
            try:
                REAL_RUNNING_TOOLS()
            except ValueError as e:
                assert "no `sections` list" in str(e)
            else:
                raise AssertionError("no sections must be a ValueError")
        good = subprocess.CompletedProcess(
            [], 0, stdout=json.dumps({"sections": [
                {"name": "python", "instructions": "", "ports": []}]}),
            stderr="")
        with patched(kc_environment.subprocess, run=lambda *a, **kw: good):
            assert REAL_RUNNING_TOOLS() == {"python"}


def tools_run(tmp, *, rulings=(), declared=(), resume=False, script=None):
    """A run whose one phase targets `../Deploy` (whose manifest calls
    `aac-tools`), from a host repo whose config declares `declared`."""
    deploy_repo(tmp)
    slice_dir, repo = make_slice(tmp)
    host_config(repo, *declared)
    body = phase_section("1", "Deploy change", "../Deploy")
    if rulings:
        ruled_plan(slice_dir, *rulings, body=body)
    else:
        (slice_dir / "plan.md").write_text("# plan\n\n" + body)
    r = ScriptedLoop(slice_dir, script or [], repo_root=repo, resume=resume)
    return slice_dir, repo, r


def test_a_target_calling_a_missing_tool_bails_before_any_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = tools_run(tmp)
        assert run_to_exit(r) == 4
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_tools" and bail["question"] is True
        details = bail["details"]
        assert "- aac-tools — called by Deploy/.kubecoder/project.yaml" \
            in details
        assert "add `- use: aac-tools` under `tools:` in " \
            f"{repo / '.kubecoder' / 'config.yaml'}" in details
        assert "python" not in details.split("\n")[1]
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = tools_run(tmp, declared=["aac-tools"])
        assert run_to_exit(r) == 4
        details = json.loads((slice_dir / "bailout.json").read_text())[
            "details"]
        assert "declared in" in details and "not running in this pod" \
            in details
        assert "`kc env restart` applies it" in details
        assert "add `- use:" not in details


def test_a_resume_runs_the_tool_check_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = tools_run(tmp)
        assert run_to_exit(r) == 4
        r2 = ScriptedLoop(slice_dir, [], repo_root=repo, resume=True)
        assert run_to_exit(r2) == 4 and not r2.spawned
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "missing_tools"
        # once the pod runs it, the resume proceeds
        r3 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], repo_root=repo, resume=True)
        with patched(kc_environment, running_tools=lambda: {"python",
                                                            "aac-tools"}):
            assert run_to_exit(r3) == 0
        assert not r3.script


def test_a_resume_checks_the_repos_the_run_already_touched():
    """No pending phase targets the repo any more, but the run's `bases`
    hold it — the full test run would run its gates."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = deploy_repo(tmp)
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Done", "../Deploy", done=True)
            + "\n" + phase_section("2", "App change"))
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(sib): "main"}}
        assert sib.resolve() in [Path(p).resolve() for p in r._tool_roots()]
        assert "aac-tools" in (r._missing_tools() or "")


def test_rulings_waiving_every_gate_of_the_repo_let_the_run_proceed():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = tools_run(tmp, rulings=(
            "gate ../Deploy — none — no aac-tools in this environment",
            "accept ../Deploy lint — no aac-tools in this environment",
            "accept ../Deploy build — no aac-tools in this environment"),
            script=[V["exec_done"], V["review_signoff"], *TAIL])
        assert run_to_exit(r) == 0
        assert not r.script
    # one verb left unwaived still holds the repo to its tools
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = tools_run(tmp, rulings=(
            "gate ../Deploy — none — no aac-tools in this environment",
            "accept ../Deploy lint — no aac-tools in this environment"))
        assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "missing_tools"


def test_a_dry_run_lists_the_missing_tools_as_a_plan_problem():
    with tempfile.TemporaryDirectory() as tmp:
        deploy_repo(tmp)
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "Deploy change", "../Deploy"))
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False), root)
        assert code == 2
        assert "plan problems:" in err
        assert "the run needs tool containers this environment does not run"\
            in err
        assert "- aac-tools — called by Deploy/.kubecoder/project.yaml" in err


# -- services: a Target repo's config.yaml `services:` against the pod (AIWF-38)
#
# Ansible slice 036's P14 targeted ElectronicsInventory from the Ansible
# environment, which runs no postgres or s3storage: setup and tests failed on
# localhost:5432 and :9000, and the driver dispatched a fix round that could
# only hand back `blocked`. A red gate in a repo whose services the pod lacks
# is never a red to fix. Before any dispatch only the host's own are asked
# (AIWF-75): KubeCoder slice 244 stopped in planning over a service Ansible's
# config declares for a phase whose gates never touch it, so another Target
# repo's are a warning.

def test_a_describe_that_fails_passes_the_service_check_with_a_warning():
    with tempfile.TemporaryDirectory() as tmp:
        host = Path(tmp) / "host"
        host_services(host, "postgres")

        def broken():
            raise ValueError("`kc env describe --output=json` failed (rc=1)")

        logged = []
        with patched(kc_environment, running_services=broken):
            assert run_needs.services_check([host], [], host,
                                            logged.append) is None
            assert logged and logged[0].startswith(
                "warning: service check skipped")
            # a host whose config declares no service asks kc nothing
            logged.clear()
            plain = make_sibling(tmp, name="Plain")
            assert run_needs.services_check([plain], [], plain,
                                            logged.append) is None
            # nor does a sibling's that declares some
            sib = inventory_repo(tmp)
            assert run_needs.services_check([sib, plain], [], plain,
                                            logged.append) is None
            assert not logged
        # the seam: describe's top-level `services`, by name, state unread
        bad = subprocess.CompletedProcess(
            [], 0, stdout=json.dumps({"sections": []}), stderr="")
        with patched(kc_environment.subprocess, run=lambda *a, **kw: bad):
            try:
                REAL_RUNNING_SERVICES()
            except ValueError as e:
                assert "no `services` list" in str(e)
            else:
                raise AssertionError("no services must be a ValueError")
        good = subprocess.CompletedProcess([], 0, stdout=json.dumps({
            "sections": [{"name": "python", "instructions": "", "ports": []}],
            "services": [{"name": "postgres", "state": "running"},
                         {"name": "s3storage", "state": "pending"}]}),
            stderr="")
        with patched(kc_environment.subprocess, run=lambda *a, **kw: good):
            assert REAL_RUNNING_SERVICES() == {"postgres", "s3storage"}
            assert REAL_RUNNING_TOOLS() == {"python"}
        none = subprocess.CompletedProcess(
            [], 0, stdout=json.dumps({"sections": [], "services": []}),
            stderr="")
        with patched(kc_environment.subprocess, run=lambda *a, **kw: none):
            assert REAL_RUNNING_SERVICES() == set()


def services_run(tmp, *, target="../Inventory", rulings=(), declared=(),
                 resume=False, script=None):
    """A run whose one phase targets `target` — `../Inventory` (whose config
    declares `postgres` and `s3storage`) unless the test names another — from
    a host repo whose config declares `declared`."""
    inventory_repo(tmp)
    slice_dir, repo = make_slice(tmp)
    host_services(repo, *declared)
    body = phase_section("1", "The change", target)
    if rulings:
        ruled_plan(slice_dir, *rulings, body=body)
    else:
        (slice_dir / "plan.md").write_text("# plan\n\n" + body)
    r = ScriptedLoop(slice_dir, script or [], repo_root=repo, resume=resume)
    return slice_dir, repo, r


# A run's whole script: the one phase, then the tail.
SERVICES_SCRIPT = [V["exec_done"], V["review_signoff"], *TAIL]


def counting_services(asked):
    """A `running_services` stand-in that records each time kc is asked."""
    def running():
        asked.append("services")
        return set(RUNNING_SERVICES)
    return running


def test_a_sibling_target_declaring_unrun_services_is_not_read_at_start():
    """KubeCoder slice 244, PilotProjects' pilot-sync: another repo's config
    declares services for its own workspace, and nothing says which its
    gates use — no warning, and kc is not asked."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(tmp, script=SERVICES_SCRIPT)
        asked = []
        with patched(kc_environment, running_services=counting_services(asked)):
            assert run_to_exit(r) == 0
        assert not r.script
        assert asked == []
        assert "services not held" not in (slice_dir / "log.txt").read_text()


def test_a_host_declaring_a_missing_service_bails_before_any_dispatch():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(tmp, target=PROJECT,
                                          declared=["postgres"])
        assert run_to_exit(r) == 4
        assert not r.spawned
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_services" and bail["question"] is True
        details = bail["details"]
        config = repo / ".kubecoder" / "config.yaml"
        assert ("- postgres — declared by repo/.kubecoder/config.yaml; "
                f"declared in {config} but not running in this pod") in details
        assert "`kc env restart` applies it" in details
        assert "add `- " not in details
        # the sibling's are no part of it
        assert "s3storage" not in details


def test_a_resume_runs_the_service_check_too():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(tmp, target=PROJECT,
                                          declared=["postgres"])
        assert run_to_exit(r) == 4
        r2 = ScriptedLoop(slice_dir, [], repo_root=repo, resume=True)
        assert run_to_exit(r2) == 4 and not r2.spawned
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "missing_services"
        # once the pod runs it, the resume proceeds
        r3 = ScriptedLoop(slice_dir, list(SERVICES_SCRIPT), repo_root=repo,
                          resume=True)
        with patched(kc_environment, running_services=lambda: {"postgres"}):
            assert run_to_exit(r3) == 0
        assert not r3.script


def test_a_sibling_the_run_already_touched_is_not_read_at_start():
    """No pending phase targets the repo any more, but the run's `bases`
    hold it — the full test run would run its suites, and its services
    are asked nowhere but a gate fix round's hint."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = inventory_repo(tmp)
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Done", "../Inventory", done=True)
            + "\n" + phase_section("2", "App change"))
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        r.state = {"bases": {str(sib): "main"}}
        logged, asked = [], []
        r.log = logged.append
        with patched(kc_environment, running_services=counting_services(asked)):
            assert r._missing_services() is None
        assert logged == [] and asked == []


HOST_WAIVERS = (
    f"gate {PROJECT} — none — no postgres in this environment",
    f"accept {PROJECT} lint — no postgres in this environment",
    f"accept {PROJECT} build — no postgres in this environment")


def test_rulings_waiving_every_gate_of_the_host_exempt_it_from_its_services():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(
            tmp, target=PROJECT, declared=["postgres"], rulings=HOST_WAIVERS,
            script=SERVICES_SCRIPT)
        assert run_to_exit(r) == 0
        assert not r.script
    # one verb left unwaived still holds the host to its services
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(
            tmp, target=PROJECT, declared=["postgres"],
            rulings=HOST_WAIVERS[:2])
        assert run_to_exit(r) == 4
        assert json.loads((slice_dir / "bailout.json").read_text())[
            "reason"] == "missing_services"


def test_a_sibling_the_rulings_waive_whole_is_not_warned_about():
    """Nothing runs its suites, so there is nothing to warn of."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo, r = services_run(tmp, rulings=(
            "gate ../Inventory — none — no postgres in this environment",
            "accept ../Inventory lint — no postgres in this environment",
            "accept ../Inventory build — no postgres in this environment"),
            script=SERVICES_SCRIPT)
        assert run_to_exit(r) == 0
        assert not r.script
        assert "services not held" not in (slice_dir / "log.txt").read_text()


def test_a_dry_run_passes_a_siblings_unrun_services_without_a_word():
    with tempfile.TemporaryDirectory() as tmp:
        inventory_repo(tmp)
        root = dry_run_repo(tmp)
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Inventory change", "../Inventory"))
        asked = []
        with patched(kc_environment, running_services=counting_services(asked)):
            code, out, err = dry_run_from(RunLoop(slice_dir, resume=False),
                                          root)
        assert code == 0, err
        assert asked == []
        assert "services not held" not in out + err
        assert "plan problems:" not in err


def test_a_dry_run_lists_the_hosts_missing_services_as_a_plan_problem():
    with tempfile.TemporaryDirectory() as tmp:
        root = dry_run_repo(tmp)
        host_services(root, "postgres")
        slice_dir, _ = make_slice(tmp, repo=False)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n" + phase_section("1", "App change"))
        code, out, err = dry_run_from(RunLoop(slice_dir, resume=False), root)
        assert code == 2
        assert "plan problems:" in err
        assert "the run needs services this environment does not run" in err
        assert "- postgres — declared by repo/.kubecoder/config.yaml" in err


# -- the run-start setup -------------------------------------------------------
#
# A gate that fails on install state (a sibling never set up, a venv behind
# its lockfile) sent executors into fix rounds on code that was fine; the
# driver runs `kc project setup` in each repo the run needs before the first
# dispatch, and the gate still decides.

def test_setup_runs_once_per_target_repo_with_a_manifest_before_any_dispatch():
    """Two phases on one repo set it up once; a sibling without a manifest
    has nothing to set up. Bare `kc project setup`, from each repo's root,
    with the output under the slice's setup/."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = make_sibling(tmp)
        make_sibling(tmp, name="Bare", manifest=False)
        slice_dir, repo = make_slice(tmp, phases=[
            ("1", "App change"), ("2", "Sibling change", "../Sibling"),
            ("3", "More app"), ("4", "Bare change", "../Bare")])
        r = ScriptedLoop(slice_dir, [V["exec_done"]] * 4
                         + [V["review_signoff"], *TAIL], repo_root=repo)
        assert run_to_exit(r) == 0
        assert not r.script
        assert r.setup_runs == [(SETUP_ARGV, repo.resolve(), 0),
                                (SETUP_ARGV, sib.resolve(), 0)]
        assert (slice_dir / "setup" / "Sibling.log").read_text() == \
            "kc project setup: exit 0\n"
        log = (slice_dir / "log.txt").read_text()
        assert "[setup] repo → GREEN (" in log
        assert "[setup] Sibling → GREEN (" in log


def test_a_red_hung_or_unstartable_setup_warns_and_the_run_goes_on():
    """The phase gate decides, so no setup outcome bails; exit 3 is a repo
    that defines no setup, and passes without a warning."""
    cases = [(1, "warning: [setup] repo → RED (exit 1, "),
             (2, "warning: [setup] repo → RED (exit 2, "),
             (subprocess.TimeoutExpired("kc", 900),
              "warning: [setup] repo timed out after 900s (output in "),
             (FileNotFoundError("no kc"),
              "warning: [setup] repo: `kc project setup` could not run"),
             (3, "[setup] repo → nothing ran (")]
    for setup, line in cases:
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                         *TAIL],
                             repo_root=repo, setup_rcs=[setup])
            assert run_to_exit(r) == 0, setup
            assert not r.script and len(r.setup_runs) == 1
            log = (slice_dir / "log.txt").read_text()
            assert line in log, (setup, log)
            assert ("warning: [setup]" in log) == (setup != 3)


def test_a_resume_runs_setup_again():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [("code-writer", {"outcome": "blocked",
                                                       "summary": "no creds"})],
                         repo_root=repo)
        assert run_to_exit(r) == 3
        assert r.setup_runs == [(SETUP_ARGV, repo.resolve(), 0)]
        r2 = ScriptedLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                      *TAIL], resume=True, repo_root=repo)
        assert run_to_exit(r2) == 0
        assert r2.setup_runs == [(SETUP_ARGV, repo.resolve(), 0)]


def test_a_repo_is_set_up_once_a_tree():
    """An install is of what was checked out, whatever moved it since: a
    commit, another branch, an edit. A setup that failed counts too, as the
    gate decides, and another driver's counts for nothing."""
    if shutil.which("git") is None:
        return
    with tempfile.TemporaryDirectory() as tmp, plain_git():
        w = fixes_world(tmp)
        r = FixesLoop(w.slice_dir, [], repo_root=w.repo, setup_rcs=[1])

        def ran(loop=r):
            before = len(loop.setup_runs)
            loop._setup_repos([w.repo, w.repo])
            return len(loop.setup_runs) - before

        assert (ran(), ran()) == (1, 0)
        sh(w.repo, "checkout", "-q", "-b", "a-branch")
        assert ran() == 0, "the same tree under another name"
        commit_file(w.repo, "lock", "new\n", "a new lock file")
        assert (ran(), ran()) == (1, 0)
        sh(w.repo, "checkout", "-q", "main")
        assert (ran(), ran()) == (1, 0), "what it was last set up on counts"
        (w.repo / "lock").write_text("an edit\n")
        assert (ran(), ran()) == (1, 0)
        assert ran(FixesLoop(w.slice_dir, [], repo_root=w.repo)) == 1


def test_a_run_that_bails_on_missing_tools_runs_no_setup():
    with tempfile.TemporaryDirectory() as tmp:
        _, _, r = tools_run(tmp)
        assert run_to_exit(r) == 4
        assert r.setup_runs == []


def test_a_run_that_bails_on_missing_services_runs_no_setup():
    with tempfile.TemporaryDirectory() as tmp:
        _, _, r = services_run(tmp, target=PROJECT, declared=["postgres"])
        assert run_to_exit(r) == 4
        assert r.setup_runs == []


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
