"""Tests for kc_environment — the checkouts, tools and services `kc env describe` names, the
scans of a manifest and a config, and a container killed or lost while a gate ran.

`kc` is faked. The checks made of these at a run's start are in test_run_needs.py. Stdlib only; runs
standalone and under pytest.

Run: `python3 ${CLAUDE_PLUGIN_ROOT}/tools/test_kc_environment.py` or via pytest.
"""

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import kc_environment  # noqa: E402
import loop_errors  # noqa: E402
import run_questions  # noqa: E402
from testkit_driver import (  # noqa: E402
    REAL_DECLARED_REPO_DIRS,
    REAL_OOM_KILLED_SERVICES,
    REAL_SHARED_REPO_DIRS,
    patched,
)
from testkit_environment import (  # noqa: E402
    HOST_CONFIG,
    INVENTORY_CONFIG,
    KC_DOWN,
    LOST_LINE,
    OOM_KILL,
    deploy_repo,
    describing,
    host_config,
    host_services,
    inventory_repo,
    kc_time,
    oom_entry,
)


def test_declared_repo_dirs_maps_every_declared_checkout_to_its_url():
    answer = subprocess.CompletedProcess([], 0, stdout=json.dumps({
        "repos": [
            {"url": "u1", "dir": "/work/App", "shared": False, "ref": None},
            {"url": "u2", "dir": "/work/AppSpecs", "shared": True},
            {"dir": "/work/NoUrl"},
            {"url": "u4", "dir": ""},
            {"url": "u5"},
            "not a repo"]}), stderr="")
    with patched(kc_environment.subprocess, run=lambda *a, **kw: answer):
        assert REAL_DECLARED_REPO_DIRS() == {
            Path("/work/App").resolve(): "u1",
            Path("/work/AppSpecs").resolve(): "u2",
            Path("/work/NoUrl").resolve(): ""}
    broken = subprocess.CompletedProcess([], 1, stdout="", stderr="no pod")
    with patched(kc_environment.subprocess, run=lambda *a, **kw: broken):
        try:
            REAL_DECLARED_REPO_DIRS()
        except ValueError as e:
            assert "kc env describe --output=json" in str(e)
        else:
            raise AssertionError("kc failing must be a ValueError")


def test_shared_repo_dirs_reads_kcs_repos_and_fails_with_the_cause():
    good = subprocess.CompletedProcess([], 0, stdout=json.dumps({
        "sections": [], "repos": [
            {"url": "u1", "dir": "/work/App", "shared": False, "ref": None},
            {"url": "u2", "dir": "/work/AppSpecs", "shared": True,
             "ref": None},
            {"url": "u3", "dir": "/work/Ref", "shared": True},
            {"url": "u4", "shared": True},
            "not a repo"]}), stderr="")
    with patched(kc_environment.subprocess, run=lambda *a, **kw: good):
        assert REAL_SHARED_REPO_DIRS() == {Path("/work/AppSpecs").resolve(),
                                           Path("/work/Ref").resolve()}
    for answer, why in [
            (subprocess.CompletedProcess([], 1, stdout="", stderr="no pod"),
             "failed (rc=1): no pod"),
            (subprocess.CompletedProcess([], 0, stdout='{"sections": []}',
                                         stderr=""),
             "carries no `repos` list"),
            (subprocess.CompletedProcess([], 0, stdout="{torn", stderr=""),
             "invalid JSON")]:
        with patched(kc_environment.subprocess, run=lambda *a, _r=answer, **kw: _r):
            try:
                REAL_SHARED_REPO_DIRS()
            except ValueError as e:
                assert "kc env describe --output=json" in str(e)
                assert why in str(e), str(e)
            else:
                raise AssertionError(f"{why} must be a ValueError")


def test_the_tool_scan_reads_calls_and_skips_guards_and_comments():
    text = """\
# test: cexec commented-out pytest
projects:
  - name: root
    test: cexec python uv run pytest
    build: ! cexec probe true || echo "no probe, skipped"
    lint: if cexec optional true; then cexec needed lint; fi
    deploy: if false; then :; elif cexec elsewhere true; then :; fi
    setup: true && cexec frontend npm ci; ! cexec probe2 true
    help: cexec --help
    gate: '! cexec go true 2>/dev/null || cexec go go test ./...'
    other: "! cexec probe3 true || cexec other run"
    next: ! cexec probe4 true; cexec probe4 run
    then: ! cexec probe5 true && cexec probe5 run
"""
    assert kc_environment.manifest_tools(text) == {
        "python", "needed", "frontend", "other", "probe4", "probe5"}


def test_the_config_scan_reads_the_tools_list_alone():
    config = HOST_CONFIG.format(extra="  # comment\n  - use: \"aac-tools\"\n")
    assert kc_environment.declared_tools(config) == {"python", "aac-tools"}
    assert kc_environment.declared_tools("tools:\n- use: x\nother:\n- use: y\n") \
        == {"x"}


def test_missing_tools_name_each_tool_its_manifests_and_the_fix():
    with tempfile.TemporaryDirectory() as tmp:
        a = deploy_repo(tmp, name="Deploy")
        b = deploy_repo(tmp, name="KubeCoder", manifest=(
            "lint: cexec frontend npm run lint\n"
            "test: cexec aac-tools check\n"))
        host = Path(tmp) / "host"
        host_config(host, "frontend")
        missing = kc_environment.missing_tools([a, b, Path(tmp) / "nomanifest"],
                                               host, {"python"})
        assert [(m.tool, m.callers, m.declared) for m in missing] == [
            ("aac-tools", ["Deploy/.kubecoder/project.yaml",
                           "KubeCoder/.kubecoder/project.yaml"], False),
            ("frontend", ["KubeCoder/.kubecoder/project.yaml"], True)]
        details = kc_environment.missing_tools_details(missing, host)
        config = host / ".kubecoder" / "config.yaml"
        assert details.startswith("the run needs tool containers this "
                                  "environment does not run:\n")
        assert (f"- aac-tools — called by Deploy/.kubecoder/project.yaml, "
                f"KubeCoder/.kubecoder/project.yaml; add `- use: aac-tools` "
                f"under `tools:` in {config}, then `kc env restart`") \
            in details
        assert (f"- frontend — called by KubeCoder/.kubecoder/project.yaml; "
                f"declared in {config} but not running in this pod (it "
                "predates that commit) — `kc env restart` applies it") \
            in details
        assert "relaunch with --resume" in details


def test_the_config_scan_reads_the_services_list_both_forms():
    assert kc_environment.config_services(INVENTORY_CONFIG) == {"postgres",
                                                                "s3storage"}
    text = """\
services:
  - 'redis'  # quoted, a comment after
  - use: "minio"
    expose: [9000]
  - expose: [8080]
    use: keycloak
other:
  - stray
"""
    assert kc_environment.config_services(text) == {"redis", "minio", "keycloak"}
    # the tools list is no services list, and the other way round
    assert kc_environment.config_services(HOST_CONFIG.format(extra="")) == set()
    assert kc_environment.declared_tools(INVENTORY_CONFIG) == {"python"}


def test_missing_services_name_each_service_its_configs_and_the_fix():
    with tempfile.TemporaryDirectory() as tmp:
        a = inventory_repo(tmp)
        b = inventory_repo(tmp, name="Shop",
                           config="services:\n  - postgres\n  - redis\n")
        host = Path(tmp) / "host"
        host_services(host, "redis")
        # the host is a root too: its own unrun service is a restart owed
        missing = kc_environment.missing_services(
            [a, b, host, Path(tmp) / "noconfig"], host, {"s3storage"})
        assert [(m.service, m.callers, m.declared) for m in missing] == [
            ("postgres", ["Inventory/.kubecoder/config.yaml",
                          "Shop/.kubecoder/config.yaml"], False),
            ("redis", ["Shop/.kubecoder/config.yaml",
                       "host/.kubecoder/config.yaml"], True)]
        details = kc_environment.missing_services_details(missing, host)
        config = host / ".kubecoder" / "config.yaml"
        assert details.startswith("the run needs services this environment "
                                  "does not run:\n")
        assert (f"- postgres — declared by Inventory/.kubecoder/config.yaml, "
                f"Shop/.kubecoder/config.yaml; add `- postgres` under "
                f"`services:` in {config}, then `kc env restart`") in details
        assert (f"- redis — declared by Shop/.kubecoder/config.yaml, "
                f"host/.kubecoder/config.yaml; declared in {config} but not "
                "running in this pod (it predates that commit) — `kc env "
                "restart` applies it") in details
        assert "relaunch with --resume" in details
        assert "waive the repo's gates" in details


def test_oom_killed_services_reads_only_the_kills_since_the_gate_began():
    since = datetime(2026, 11, 4, 10, 12, 33, 700000, tzinfo=kc_environment.UTC)
    services = [
        oom_entry("2026-11-04T10:12:40Z"),
        # kc's second: a kill in the second the gate began counts
        oom_entry("2026-11-04T10:12:33Z", name="s3storage", limit=None),
        oom_entry("2026-11-04T11:12:41+01:00", name="offset"),
        oom_entry("2026-11-04T10:12:42", name="naive"),
        # an older kill, the restart after it long done: never this gate's
        oom_entry("2026-11-04T10:12:32Z", name="earlier"),
        oom_entry("2026-11-04T10:12:20", name="naive-earlier"),
        oom_entry(None, name="never-killed"),
        oom_entry("2026-11-04T10:13:00Z", name="crashed", reason="Error"),
        oom_entry("yesterday", name="garbled"),
        oom_entry(1730715153, name="a-number"),
        {"name": "bare"},
        {"name": "no-time", "lastTermination": {"reason": "OOMKilled"}},
        {"lastTermination": {"reason": "OOMKilled",
                             "finishedAt": "2026-11-04T10:13:00Z"}},
        {"name": "", "lastTermination": {"reason": "OOMKilled",
                                         "finishedAt": "2026-11-04T10:13:00Z"}},
        {**oom_entry("2026-11-04T10:13:00Z", name="odd-limit"),
         "memoryLimit": 512},
        "not a service",
    ]
    asked = []
    with describing(services, asked):
        kills = kc_environment.oom_killed_services(since)
    assert asked == ["services"]
    assert kills == [
        {"name": "postgres", "memoryLimit": "1Gi",
         "finishedAt": "2026-11-04T10:12:40Z"},
        {"name": "s3storage", "memoryLimit": None,
         "finishedAt": "2026-11-04T10:12:33Z"},
        {"name": "offset", "memoryLimit": "1Gi",
         "finishedAt": "2026-11-04T11:12:41+01:00"},
        {"name": "naive", "memoryLimit": "1Gi",
         "finishedAt": "2026-11-04T10:12:42"},
        {"name": "odd-limit", "memoryLimit": None,
         "finishedAt": "2026-11-04T10:13:00Z"}]
    # kc not answering is the caller's to read as no kill
    broken = subprocess.CompletedProcess([], 1, stdout="", stderr="no pod")
    with patched(kc_environment, oom_killed_services=REAL_OOM_KILLED_SERVICES), \
            patched(kc_environment.subprocess, run=lambda *a, **kw: broken):
        try:
            kc_environment.oom_killed_services(since)
        except ValueError as e:
            assert "`kc env describe --output=json` failed (rc=1)" in str(e)
        else:
            raise AssertionError("kc failing must be a ValueError")


def test_the_oom_bail_names_the_kill_the_command_and_the_fix():
    host = Path("/work/App")
    log = Path("/work/AppSpecs/slices/036_x/phases/P2/gate_r1.log")
    bail = kc_environment.oom_killed_bailout(
        "2", [OOM_KILL], "`kc project test --project backend`", log, host)
    assert (bail.reason, bail.phase, bail.question) \
        == ("service_oom_killed", "2", True)
    assert bail.details == (
        "the gate went red while a service this environment runs was killed "
        "for memory, during `kc project test --project backend` (output in "
        "/work/AppSpecs/slices/036_x/phases/P2/gate_r1.log):\n"
        "- postgres — OOMKilled at its 1Gi memory limit, at "
        "2026-11-04T10:12:33Z\n"
        "A service killed mid-run drops every connection the suite holds, "
        "which reads in the log like a regression, but no change to the code "
        "can fix it, so the run spends no fix round on it. Give postgres more "
        "memory: `resources: {limits: {memory: <more than 1Gi>}}` on its `- "
        "use: postgres` entry under `services:` in "
        "/work/App/.kubecoder/config.yaml (a bare `- postgres` entry becomes "
        "`- use: postgres` with that block; `limits.memory` is required), "
        "then `kc env restart`. The restart ends every session in the "
        "environment, so this is the operator's; relaunch with --resume once "
        "postgres runs with the memory, and the gate runs again.")
    ask, = bail.asks
    assert (ask["kind"], ask["headline"]) \
        == ("action", "Give postgres more memory")
    assert ask["body"] == bail.details
    assert ask["check"] == ("each service or tool container named runs "
                            "under a memory limit above the one it was "
                            "killed at (`kc env describe`)")
    # two services, one with no limit kc names
    two = kc_environment.oom_killed_bailout(
        "2", [OOM_KILL, {"name": "s3storage", "memoryLimit": None,
                         "finishedAt": "2026-11-04T10:12:40Z"}],
        "`kc project test`", log, host)
    assert two.details.startswith(
        "the gate went red while services this environment runs were killed "
        "for memory")
    assert ("- s3storage — OOMKilled at a memory limit kc does not name, at "
            "2026-11-04T10:12:40Z\n") in two.details
    assert ("Give postgres and s3storage more memory: `resources: {limits: "
            "{memory: <more>}}` on each one's `- use: <name>` entry") \
        in two.details
    assert "once postgres and s3storage run with the memory" in two.details
    assert two.asks[0]["headline"] == "Give postgres and s3storage more memory"


def test_the_oom_question_document_renders():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir = Path(tmp) / "slices" / "036_x"
        slice_dir.mkdir(parents=True)
        bail = kc_environment.oom_killed_bailout(
            "2", [OOM_KILL], "`kc project test --project backend`",
            slice_dir / "phases" / "P2" / "gate_r1.log", Path(tmp))
        doc = run_questions.render_question_document(slice_dir, bail, None).read_text()
        assert (slice_dir / "asks" / "1-service-oom-killed.md").exists()
        assert "Slice 036: a container killed for memory" in doc
        assert ("The run of slice 036 stopped in P2 on a container killed "
                "for memory while a gate ran. The run resumes in the "
                "environment once the container has the memory, and the gate "
                "it killed runs again.") in doc
        assert "## Give postgres more memory\n" in doc
        assert ("```action id=A1\ncheck: each service or tool container "
                "named runs under a memory limit above the one it was killed "
                "at") in doc
        # raised with no ask of its own, the reason puts one
        bare = loop_errors.Bailout("service_oom_killed", phase="2",
                                question=True, details="postgres OOMKilled")
        doc = run_questions.render_question_document(slice_dir, bare, None).read_text()
        assert "## Give the services killed for memory more memory\n" in doc
TOOL_KILL = {"name": "modern-app", "kind": "tool", "memoryLimit": None,
             "finishedAt": None}


def test_lost_tool_reads_cexecs_lost_connection_line_only():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "gate.log"
        log.write_text("> vitest run\n 3 failed\n" + LOST_LINE)
        assert kc_environment.lost_tool(log) == "modern-app"
        # read from where this command began: an earlier command's line is
        # not this one's
        start = log.stat().st_size
        with open(log, "a") as f:
            f.write("$ kc project build\nbuild failed\n")
        assert kc_environment.lost_tool(log, start) is None
        # what else a test's output may say is no lost tool container
        for text in ('cexec: tool "modern-app" is not available\n',
                     "psycopg.OperationalError: server closed the connection "
                     "unexpectedly\n",
                     "Error: the connection to the database was lost while "
                     "the command was running\n",
                     "cexec: the connection to the modern-app sidecar was "
                     "lost\n"):
            log.write_text(text)
            assert kc_environment.lost_tool(log) is None, text
        assert kc_environment.lost_tool(Path(tmp) / "absent.log") is None


def test_killed_containers_reads_the_services_and_the_lost_tool():
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "gate.log"
        log.write_text("npm test\n" + LOST_LINE)
        since = datetime.now(kc_environment.UTC) - timedelta(seconds=5)
        services = [oom_entry(kc_time(datetime.now(kc_environment.UTC)),
                              limit="512Mi"),
                    oom_entry(kc_time(since - timedelta(hours=1)),
                              name="earlier")]
        with describing(services):
            kills = kc_environment.killed_containers(since, log)
        assert kills == [
            {"name": "postgres", "kind": "service", "memoryLimit": "512Mi",
             "finishedAt": services[0]["lastTermination"]["finishedAt"]},
            TOOL_KILL]
        # kc not answering loses the services alone, and says why
        warned = []
        with describing(KC_DOWN):
            assert kc_environment.killed_containers(since, log,
                                                    warn=warned.append) \
                == [TOOL_KILL]
            assert kc_environment.killed_containers(since, log) == [TOOL_KILL]
        assert warned == [str(KC_DOWN)]
        # neither: no kill
        log.write_text("1 failed\n")
        with describing([]):
            assert kc_environment.killed_containers(since, log) == []


def test_the_oom_bail_for_a_lost_tool_and_for_a_service_beside_it():
    host = Path("/work/App")
    log = Path("/work/AppSpecs/slices/066_x/sweeps/r1/App_frontend_test.log")
    bail = kc_environment.oom_killed_bailout(
        None, [TOOL_KILL], "`kc project test`", log, host)
    assert (bail.reason, bail.phase, bail.question) \
        == ("service_oom_killed", None, True)
    assert bail.details == (
        "the gate went red while a tool container this environment runs was "
        f"lost mid-run, during `kc project test` (output in {log}):\n"
        "- modern-app — the `modern-app` tool container was lost mid-run "
        "(cexec's connection to it dropped); kc reports no termination for a "
        "tool container, so neither its limit nor the time is named here, but "
        "`kc env describe` names a tool container that restarted and why\n"
        "A tool container lost mid-run ends every command running in it, "
        "which reads in the log like a regression, but no change to the code "
        "can fix it, so the run spends no fix round on it. Give modern-app "
        "more memory: `resources: {limits: {memory: <more>}}` on its `- use: "
        "modern-app` entry under `tools:` in /work/App/.kubecoder/config.yaml "
        "(a bare `- modern-app` entry becomes `- use: modern-app` with that "
        "block; `limits.memory` is required), then `kc env restart`. The "
        "restart ends every session in the environment, so this is the "
        "operator's; relaunch with --resume once modern-app runs with the "
        "memory, and the gate runs again.")
    assert "a service" not in bail.details
    ask, = bail.asks
    assert ask["headline"] == "Give modern-app more memory"
    assert ask["check"].startswith("each service or tool container named")
    # a service beside it: containers, each under its own list
    mix = kc_environment.oom_killed_bailout(
        "3", [{**OOM_KILL, "kind": "service"}, TOOL_KILL], "`kc project test`",
        log, host)
    assert mix.phase == "3"
    assert mix.details.startswith(
        "the gate went red while containers this environment runs were killed "
        "for memory or lost mid-run, during `kc project test`")
    assert "- postgres — OOMKilled at its 1Gi memory limit, at " in mix.details
    assert "- modern-app — the `modern-app` tool container was lost" \
        in mix.details
    assert ("A service killed mid-run drops every connection the suite holds "
            "and a tool container lost mid-run ends every command running in "
            "it, which reads") in mix.details
    assert ("Give postgres and modern-app more memory: `resources: {limits: "
            "{memory: <more>}}` on each one's `- use: <name>` entry under "
            "`services:` for a service and `tools:` for a tool container in "
            "/work/App/.kubecoder/config.yaml") in mix.details
    assert "once postgres and modern-app run with the memory" in mix.details
    assert mix.asks[0]["headline"] == "Give postgres and modern-app more memory"
    # two tool containers
    two = kc_environment.oom_killed_details(
        [TOOL_KILL, {**TOOL_KILL, "name": "node"}], "`kc project test`", log,
        host)
    assert two.startswith("the gate went red while tool containers this "
                          "environment runs were lost mid-run")
    assert "entry under `tools:` in" in two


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
