"""Tests for planning_go, the gate before exit 0: a reviewer's verdict on file, a plan that parses,
that cites no scratch clone, and whose repos this environment has the tools, the services and the
secrets for.

Stdlib only; runs standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_planning_go.py` or via pytest.
"""

import contextlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import planning_go  # noqa: E402
import planning_scratch  # noqa: E402
import run_needs  # noqa: E402
from testkit_driver import patched  # noqa: E402
from testkit_plan_loop import (  # noqa: E402
    PHASE_BLOCK,
    PLAN_HEADER,
    R_GO,
    W_DONE,
    ScriptedLoop,
    make_slice,
    run_to_exit,
)


def test_go_without_verdict_on_file_is_refused():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)

        def eat_verdict(loop):
            (slice_dir / "plan_review_result_r1.json").unlink()

        loop = ScriptedLoop(slice_dir, [W_DONE, R_GO + (eat_verdict,)])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "protocol_failure"
        assert "without the review on file" in bail["details"]


def test_go_with_unparseable_plan_bails():
    """A GO whose plan is not a drivable phase queue must not exit 0 — the
    run loop's preflight would reject it later and colder."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        # the writer reports done but leaves the seeded header (no phases)
        w_no_phases = ("plan-writer", {"outcome": "done", "summary": "done"})
        loop = ScriptedLoop(slice_dir, [w_no_phases, R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        assert "phases" in bail["details"]


def test_go_with_a_plan_citing_a_scratch_clone_bails():
    """A plan entering at review (a reset re-plan) has no writer pass to
    nudge: GO bails on a phase not done citing a scratch clone, and passes
    a done phase's done-record citing one."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        (slice_dir / "plan.md").write_text(PLAN_HEADER + PHASE_BLOCK.replace(
            "Target: app", "Target: ../scratch/Widget"))
        loop = ScriptedLoop(slice_dir, [R_GO])
        assert run_to_exit(loop) == 3
        assert loop.nudges == []
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "plan_doc"
        line_no = (PLAN_HEADER + PHASE_BLOCK).splitlines().index(
            "Target: app") + 1
        assert bail["details"] == planning_scratch.scratch_details(
            "the GO'd plan cites a scratch clone",
            [(line_no, "Target: ../scratch/Widget")])
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp, phases=True)
        (slice_dir / "plan.md").write_text(
            PLAN_HEADER + "\n## Phases\n\n### P1 — First phase ✅ DONE\n\n"
            "Target: app\n\n**Done.** Mutated in /work/scratch/099-p1/m.py.\n"
            "\n### P2 — Second phase\n\nTarget: app\n")
        assert run_to_exit(ScriptedLoop(slice_dir, [R_GO])) == 0


# -- the GO check's tool scan (AIWF-24) -----------------------------------------

def tool_plan(tmp, *rulings):
    """A GO'd plan whose one phase targets a repo (by absolute path) whose
    manifest calls `aac-tools`, a tool the stubbed pod does not run."""
    deploy = Path(tmp) / "Deploy"
    (deploy / ".kubecoder").mkdir(parents=True)
    (deploy / ".kubecoder" / "project.yaml").write_text(
        "projects:\n  - name: root\n    test: cexec aac-tools check\n")
    block = PHASE_BLOCK.replace("Target: app", f"Target: {deploy}")
    ruled = ("\n## Driver rulings\n\n" + "".join(f"- {r}\n" for r in rulings)
             if rulings else "")

    def write(loop):
        loop.plan_path.write_text(PLAN_HEADER + ruled + block)
        (loop.slice_dir / "verification.json").write_text('{"items": []}\n')

    return ("plan-writer", {"outcome": "done", "summary": "written"}, write)


def test_go_with_a_target_calling_a_missing_tool_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(tmp), R_GO])
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_tools"
        assert "- aac-tools — called by Deploy/.kubecoder/project.yaml" \
            in bail["details"]
        assert "rerun the plan loop once the environment runs them" \
            in bail["details"]


def test_go_takes_a_merge_ruling_for_no_repos_waiver():
    """A `merge P<id>` ruling names a phase, not a target: the GO check's
    tool scan passes it by, and the missing tool still bails."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(tmp, "merge P1 — ship it"),
                                        R_GO])
        seen = []
        real = run_needs.tools_check

        def tools_check(roots, rulings, *a, **kw):
            seen.append([r.kind for r, _ in rulings])
            return real(roots, rulings, *a, **kw)

        run_needs.tools_check = tools_check
        try:
            assert run_to_exit(loop) == 3
        finally:
            run_needs.tools_check = real
        assert seen == [[]]
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_tools"


def test_go_proceeds_past_a_repo_the_rulings_waive_whole():
    with tempfile.TemporaryDirectory() as tmp:
        deploy = Path(tmp) / "Deploy"
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [tool_plan(
            tmp, f"gate {deploy} — none — no aac-tools here",
            f"accept {deploy} lint — no aac-tools here",
            f"accept {deploy} build — no aac-tools here"), R_GO])
        saved = kc_environment.load_project_dirs
        kc_environment.load_project_dirs = lambda cwd: {"root": Path(cwd)}
        try:
            assert run_to_exit(loop) == 0
        finally:
            kc_environment.load_project_dirs = saved


def test_go_reads_a_ruling_on_one_component_of_a_repo_as_the_run_does():
    """`<repo path>:<component>` waives that component, and a repo is waived
    whole once each of its components is."""
    names = ("root", "core:backend")
    for ruled, code in ((names, 0), (names[:1], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            deploy = Path(tmp) / "Deploy"
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [tool_plan(tmp, *(
                ruling for name in ruled for ruling in (
                    f"gate {deploy}:{name} — none — no aac-tools here",
                    f"accept {deploy}:{name} lint — no aac-tools here",
                    f"accept {deploy}:{name} build — no aac-tools here"))),
                R_GO])
            with patched(kc_environment, load_project_dirs=lambda cwd:
                         dict.fromkeys(names, Path(cwd))):
                assert run_to_exit(loop) == code, ruled


# -- the GO check's service scan (AIWF-38) --------------------------------------

def service_plan(tmp, *rulings):
    """`tool_plan`'s GO'd plan, its target repo calling no tool but
    declaring `postgres` and `s3storage` in its environment config —
    services the stubbed pod does not run."""
    step = tool_plan(tmp, *rulings)
    kubecoder = Path(tmp) / "Deploy" / ".kubecoder"
    (kubecoder / "project.yaml").write_text("projects: []\n")
    (kubecoder / "config.yaml").write_text(
        "services:\n  - postgres\n  - use: s3storage\n    expose: [9000]\n")
    return step


def test_go_with_a_sibling_declaring_unrun_services_proceeds_without_asking():
    """Another repo's config declares services for its own workspace, and
    nothing says which its gates use: not read at GO — no warning, kc not
    asked — and the run loop names them to the fix round of a red gate
    there (AIWF-75, AIWF-131, AIWF-133)."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        asked = []
        with patched(kc_environment,
                     running_services=lambda: asked.append(1) or set()):
            assert run_to_exit(loop) == 0
        assert not (slice_dir / "plan_bailout.json").exists()
        assert asked == []
        assert "services not held" \
            not in (slice_dir / "plan_log.txt").read_text()


def host_with_services(loop, tmp):
    """Point the loop at a host repo whose environment config declares
    `postgres`, a service the stubbed pod does not run."""
    root = Path(tmp) / "repo"
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "config.yaml").write_text("services:\n  - postgres\n")
    loop.repo_root = root


def host_plan(*rulings):
    """A GO'd plan whose one phase targets the host's `app`, with
    `rulings` under `## Driver rulings`."""
    ruled = ("\n## Driver rulings\n\n" + "".join(f"- {r}\n" for r in rulings)
             if rulings else "")

    def write(loop):
        loop.plan_path.write_text(PLAN_HEADER + ruled + PHASE_BLOCK)
        (loop.slice_dir / "verification.json").write_text('{"items": []}\n')

    return ("plan-writer", {"outcome": "done", "summary": "written"}, write)


def test_go_with_a_host_declaring_a_missing_service_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_services(loop, tmp)
        assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_services"
        assert "- postgres — declared by repo/.kubecoder/config.yaml" \
            in bail["details"]
        assert "`kc env restart` applies it" in bail["details"]
        assert "rerun the plan loop once the environment runs them" \
            in bail["details"]


def test_go_proceeds_past_a_service_repo_the_rulings_waive_whole():
    # a waived sibling is not warned about: nothing runs its suites
    with tempfile.TemporaryDirectory() as tmp:
        deploy = Path(tmp) / "Deploy"
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(
            tmp, f"gate {deploy} — none — no postgres here",
            f"accept {deploy} lint — no postgres here",
            f"accept {deploy} build — no postgres here"), R_GO])
        saved = kc_environment.load_project_dirs
        kc_environment.load_project_dirs = lambda cwd: {"root": Path(cwd)}
        try:
            assert run_to_exit(loop) == 0
        finally:
            kc_environment.load_project_dirs = saved
        assert "services not held" \
            not in (slice_dir / "plan_log.txt").read_text()
    # a waived host is not held; one verb left unwaived still holds it
    waivers = ("gate app — none — no postgres here",
               "accept app lint — no postgres here",
               "accept app build — no postgres here")
    for rulings, code in ((waivers, 0), (waivers[:2], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [host_plan(*rulings), R_GO])
            host_with_services(loop, tmp)
            saved = kc_environment.load_project_dirs
            kc_environment.load_project_dirs = lambda cwd: {"app": Path(cwd)}
            try:
                assert run_to_exit(loop) == code, rulings
            finally:
                kc_environment.load_project_dirs = saved


# -- the GO check's secret scan (AIWF-331) --------------------------------------

SECRETS_CONFIG = """\
secrets:
  # a comment: not a name
  PLAN_LOOP_TEST_KEY: some-catalog-key  # a comment after

  "PLAN_LOOP_TEST_TOKEN": 'other-key'
secretFiles:
  - vault-password
  - "ssh.key"  # quoted
tools:
  - use: python
env:
  - name: PLAN_LOOP_TEST_PLAIN
    value: x
"""


def test_the_config_scan_reads_the_secrets_by_variable_and_by_file():
    assert planning_go.config_secrets(SECRETS_CONFIG) == (
        {"PLAN_LOOP_TEST_KEY", "PLAN_LOOP_TEST_TOKEN"},
        {"vault-password", "ssh.key"})
    assert planning_go.config_secrets("services:\n  - postgres\n") == (set(), set())
    assert planning_go.config_secrets("") == (set(), set())


@contextlib.contextmanager
def pod_secrets(tmp, *files, **variables):
    """A pod that has `variables` set and `files` under its secrets folder,
    and none of SECRETS_CONFIG's others."""
    folder = Path(tmp) / "run-secrets"
    folder.mkdir()
    for name in files:
        (folder / name).write_text("the value of a file")
    saved = dict(os.environ)
    for name in planning_go.config_secrets(SECRETS_CONFIG)[0]:
        os.environ.pop(name, None)
    os.environ.update(variables)
    try:
        with patched(planning_go, SECRET_FILES_DIR=folder):
            yield folder
    finally:
        os.environ.clear()
        os.environ.update(saved)


def host_with_secrets(loop, tmp):
    root = Path(tmp) / "repo"
    (root / ".kubecoder").mkdir(parents=True)
    (root / ".kubecoder" / "config.yaml").write_text(SECRETS_CONFIG)
    loop.repo_root = root


def test_go_with_a_declared_secret_the_pod_lacks_bails_and_shows_no_value():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_secrets(loop, tmp)
        with pod_secrets(tmp, "vault-password",
                         PLAN_LOOP_TEST_KEY="the value of a variable") as folder:
            assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_secrets"
        assert "- PLAN_LOOP_TEST_TOKEN — declared under `secrets:`" \
            in bail["details"]
        assert f"- {folder}/ssh.key — declared under `secretFiles:`" \
            in bail["details"]
        # what the pod has is not named as missing
        assert "PLAN_LOOP_TEST_KEY" not in bail["details"]
        assert "vault-password" not in bail["details"]
        assert "`kc env restart` applies them" in bail["details"]
        assert "rerun the plan loop once the environment has them" \
            in bail["details"]
        for written in slice_dir.rglob("*"):
            assert not written.is_file() \
                or "the value of a" not in written.read_text()


def test_go_proceeds_with_every_declared_secret_there():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [host_plan(), R_GO])
        host_with_secrets(loop, tmp)
        # an empty value is set: a restart would not fill it
        with pod_secrets(tmp, "vault-password", "ssh.key",
                         PLAN_LOOP_TEST_KEY="v", PLAN_LOOP_TEST_TOKEN=""):
            assert run_to_exit(loop) == 0
        assert not (slice_dir / "plan_bailout.json").exists()


def test_go_holds_the_hosts_secrets_whatever_the_plan_targets():
    """A phase in a deploy repo may need the secret the host declares; the
    secrets a sibling declares are its own workspace's."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        host_with_secrets(loop, tmp)
        with pod_secrets(tmp):
            assert run_to_exit(loop) == 3
        bail = json.loads((slice_dir / "plan_bailout.json").read_text())
        assert bail["reason"] == "missing_secrets"
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = make_slice(tmp)
        loop = ScriptedLoop(slice_dir, [service_plan(tmp), R_GO])
        (Path(tmp) / "Deploy" / ".kubecoder" / "config.yaml").write_text(
            SECRETS_CONFIG)
        with pod_secrets(tmp):
            assert run_to_exit(loop) == 0


def test_go_proceeds_past_the_secrets_of_a_host_the_rulings_waive_whole():
    waivers = ("gate app — none — no keys here",
               "accept app lint — no keys here",
               "accept app build — no keys here")
    for rulings, code in ((waivers, 0), (waivers[:2], 3)):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir = make_slice(tmp)
            loop = ScriptedLoop(slice_dir, [host_plan(*rulings), R_GO])
            host_with_secrets(loop, tmp)
            with pod_secrets(tmp), patched(
                    kc_environment, load_project_dirs=lambda cwd: {"app": Path(cwd)}):
                assert run_to_exit(loop) == code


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
