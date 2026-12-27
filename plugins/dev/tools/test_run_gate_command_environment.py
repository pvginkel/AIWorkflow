"""Tests for run_gate_command.py — the reds of a phase's gate that the environment made: a tool
the pod lacks, a service it does not run or that was killed for memory, and a tool container
lost under the command.
"""

import json
import sys
import tempfile
import types
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate_commands  # noqa: E402
import kc_environment  # noqa: E402
from testkit_driver import PROJECT, Bailout, patched  # noqa: E402
from testkit_environment import (  # noqa: E402
    KC_DOWN,
    LOST_LINE,
    OOM_KILL,
    describing,
    host_services,
    inventory_repo,
    kc_time,
    oom_entry,
)
from testkit_gate import (  # noqa: E402
    CEXEC_MISSING,
    KcExitLoop,
    KcFullOutputLoop,
    MissingToolLoop,
    fixer_prompt,
    gate_fix_prompts,
    gate_rows,
    kc_full_log,
    outputs_of,
)
from testkit_loop import TAIL, ScriptedLoop, V, run_to_exit  # noqa: E402
from testkit_phase import specs_phase  # noqa: E402
from testkit_script import FIXER_ISSUES  # noqa: E402
from testkit_slice import (  # noqa: E402
    MIGRATIONS_RC,
    component_argv,
    load_state,
    make_slice,
    phase_section,
    rc,
)


def test_a_phase_gate_that_meets_a_missing_tool_bails_without_a_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = MissingToolLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                            gate_rcs=[1])
        assert run_to_exit(r) == 4
        assert not r.script and len(r.spawned) == 1, "no fix round"
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_tools" and bail["question"]
        assert bail["phase"] == "1"
        assert "- aac-tools — called by `kc project test --project app` in " \
            "repo" in bail["details"]
        assert "add `- use: aac-tools`" in bail["details"]
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 0


class MissingToolFullOutputLoop(KcFullOutputLoop, MissingToolLoop):
    """A red kc run printing cexec's missing-tool line, then kc's pointer."""


def test_a_missing_tool_bailout_still_inlines_kcs_full_output():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        full = kc_full_log(tmp, "test-missing.log", "FULL-OF-THE-RED-RUN\n")
        r = MissingToolFullOutputLoop(slice_dir, [V["exec_done"]],
                                      repo_root=repo, gate_rcs=[1],
                                      full_outputs=[full])
        assert run_to_exit(r) == 4
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "missing_tools"
        log = (slice_dir / "phases" / "P1" / "gate_r1.log").read_text()
        assert log.index(CEXEC_MISSING) < log.index(
            f"=== kc's full output ({full}) ===\nFULL-OF-THE-RED-RUN\n")


def declares_services(*services):
    """A code-writer effect: the phase adds `services` to the repo's
    environment config — after the startup check, as a phase that brings a
    database in does."""
    def effect(loop):
        host_services(loop.repo_root, *services)
    return effect


def unrun_services_hint(config, *names):
    """The close of a gate fix round's gate hint that names `names`, the
    services `config` declares and the pod does not run."""
    return (f". {config} declares services this pod does not run: "
            f"{gate_commands._ticked(names)}. When one is why the gate is red")


def test_a_red_gate_in_a_repo_missing_its_services_gets_a_fix_round_naming_them():
    """No bail: a missing service leaves no line in the log to tell its red
    from any other (AIWF-133). The fix round is told, and the first
    dispatch, before any red, is not."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir,
                       [(*V["exec_done"], declares_services("postgres")),
                        FIXER_ISSUES, V["exec_done"], V["review_signoff"],
                        *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        config = repo / ".kubecoder" / "config.yaml"
        [fix] = gate_fix_prompts(r)
        assert unrun_services_hint(config, "postgres") in fix
        assert "hand back `blocked` naming it, rather than skipping or " \
            "faking what needs it. Commit your" in fix
        # the test-fixer, which takes the red first, is told the same
        assert ("\n- " + unrun_services_hint(config, "postgres")
                .removeprefix(". ")) in fixer_prompt(r)
        first = r.prompts[0][1]
        assert first.startswith("Execute phase P1")
        assert "declares services this pod does not run" not in first


def test_a_red_gate_in_a_sibling_missing_its_services_ends_blocked_after_a_fix_round():
    """Ansible slice 036's P14, again: the sibling's suites need services
    the pod lacks. The startup check does not read its config; the fix
    round names both, and the writer's `blocked` ends the run as an error,
    not an operator question."""
    with tempfile.TemporaryDirectory() as tmp:
        sib = inventory_repo(tmp)
        slice_dir, repo = make_slice(tmp)
        (slice_dir / "plan.md").write_text(
            "# plan\n\n"
            + phase_section("1", "Inventory change", "../Inventory"))
        blocked = ("code-writer", {"outcome": "blocked",
                                   "summary": "postgres is not running"})
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES, blocked],
                       repo_root=repo, gate_rcs=[1, 1])
        assert run_to_exit(r) == 3
        assert not r.script and len(r.spawned) == 3
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "blocked" and not bail.get("question")
        assert bail["phase"] == "1"
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        [fix] = gate_fix_prompts(r)
        assert unrun_services_hint(sib / ".kubecoder" / "config.yaml",
                                   "postgres", "s3storage") in fix


def test_a_red_gate_in_a_repo_whose_services_all_run_gets_its_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        host_services(repo, "postgres")
        r = KcExitLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                   V["exec_done"], V["review_signoff"], *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])
        with patched(kc_environment, running_services=lambda: {"postgres"}):
            assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        [fix] = gate_fix_prompts(r)
        assert "declares services this pod does not run" not in fix
    # kc that cannot say which services run: a warning, and a fix round
    # told of none
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = KcExitLoop(slice_dir,
                       [(*V["exec_done"], declares_services("postgres")),
                        FIXER_ISSUES, V["exec_done"], V["review_signoff"],
                        *TAIL],
                       repo_root=repo, gate_rcs=[1, 1, 0])

        def broken():
            raise ValueError("`kc env describe --output=json` failed (rc=1)")

        with patched(kc_environment, running_services=broken):
            assert run_to_exit(r) == 0
        assert not r.script
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        assert "warning: service check for a gate fix round skipped" \
            in (slice_dir / "log.txt").read_text()
        [fix] = gate_fix_prompts(r)
        assert "declares services this pod does not run" not in fix


# -- a service killed for memory: the red the environment caused (AIWF-139) --
#
# PilotApp slice 036's postgres was OOM-killed at its 512Mi limit during 4 of
# P2's 5 gate runs, and the writer spent 46–96 minutes a round treating the
# dropped connection as a code regression; P4's gate died 4 times of 5. kc's
# describe now gives each service's last termination, and a red gate while one
# was OOM-killed bails `service_oom_killed` instead of funding a fix round.

class OomKillLoop(KcExitLoop):
    """KcExitLoop whose pod's services are `services`, the describe's answer
    (`describing(lambda: loop.services)`) — and, where `kill_reds`, postgres
    is OOM-killed while each red phase-gate command runs, its kill stamped at
    the moment it ran, as kc would give it."""

    def __init__(self, slice_dir, script, kill_reds=True, services=(), **kw):
        super().__init__(slice_dir, script, **kw)
        self.kill_reds = kill_reds
        self.services = list(services)

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if rc_ == 1 and self.kill_reds and not self._sweeping:
            self.services = [oom_entry(kc_time(datetime.now(UTC)))]
            log_file.write("psycopg.OperationalError: server closed the "
                           "connection unexpectedly\n")
        return rc_


def test_a_red_phase_gate_while_a_service_was_oom_killed_bails_without_a_fix_round():
    """No fix round is banked or dispatched; the resume at stage `gate`
    runs the gate again before anything else, and a kill from before it —
    `lastTermination` outlives the restart — never trips it."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = OomKillLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                        gate_rcs=[1])
        asked = []
        with describing(lambda: r.services, asked):
            assert run_to_exit(r) == 4
        assert asked == ["services"]
        assert not r.script and len(r.spawned) == 1, "no fix round"
        assert [argv for argv, _, _ in r.phase_gate_order] \
            == [component_argv(PROJECT)], "it stops at the red"
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert (bail["reason"], bail["question"], bail["phase"]) \
            == ("service_oom_killed", True, "1")
        details = bail["details"]
        log = outputs_of(r) / "gate_r1.log"
        assert (f"during `kc project test --project app` (output in {log})"
                in details)
        assert "- postgres — OOMKilled at its 1Gi memory limit, at " in details
        assert f"in {repo / '.kubecoder' / 'config.yaml'} (a bare" in details
        ps = load_state(slice_dir)["phases"]["1"]
        assert (ps["stage"], ps["gate_fix_rounds"], ps["executor_rounds"]) \
            == ("gate", 0, 1)
        assert "## Give postgres more memory\n" \
            in Path(bail["document"]).read_text()
        assert ("[P1] postgres OOMKilled at 1Gi while `kc project test "
                "--project app` ran — the environment's, not the code's: no "
                "fix round") in (slice_dir / "log.txt").read_text()
        assert "server closed the connection unexpectedly" in log.read_text()

        killed = (datetime.now(UTC) - timedelta(minutes=5))
        r2 = OomKillLoop(slice_dir, [V["review_signoff"], *TAIL],
                         resume=True, repo_root=repo, gate_rcs=[0],
                         services=[oom_entry(kc_time(killed))])
        r2.fake_git.branches.add("phase/074-P1")
        asked = []
        with describing(lambda: r2.services, asked):
            assert run_to_exit(r2) == 0
        assert not r2.script and asked == []
        assert [role for role, *_ in r2.spawned][0] == "code-reviewer"
        assert r2.phase_gate_order[0][0] == component_argv(PROJECT)
        ps = load_state(slice_dir)["phases"]["1"]
        assert (ps["gate_fix_rounds"], ps["executor_rounds"]) == (0, 1)


def test_a_red_phase_gate_with_only_an_older_oom_kill_takes_its_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        killed = datetime.now(UTC) - timedelta(hours=1)
        r = OomKillLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                    V["exec_done"], V["review_signoff"],
                                    *TAIL],
                        repo_root=repo, gate_rcs=[1, 0], kill_reds=False,
                        services=[oom_entry(kc_time(killed))])
        asked = []
        with describing(lambda: r.services, asked):
            assert run_to_exit(r) == 0
        assert not r.script and asked == ["services"]
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        assert not (slice_dir / "bailout.json").exists()


def test_a_green_phase_gate_never_asks_kc_for_an_oom_kill():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = OomKillLoop(slice_dir, [V["exec_done"], V["review_signoff"],
                                    *TAIL], repo_root=repo,
                        services=[oom_entry(kc_time(datetime.now(UTC)
                                                    + timedelta(hours=1)))])
        asked = []
        with describing(lambda: r.services, asked):
            assert run_to_exit(r) == 0
        assert asked == []


def test_kc_not_answering_the_oom_check_leaves_the_red_its_fix_round():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = OomKillLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                    V["exec_done"], V["review_signoff"],
                                    *TAIL],
                        repo_root=repo, gate_rcs=[1, 0])
        asked = []
        with describing(KC_DOWN, asked):
            assert run_to_exit(r) == 0
        assert not r.script and asked == ["services"]
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 1
        assert ("warning: [P1] the red gate not checked for a service killed "
                "for memory — `kc env describe --output=json` failed (rc=1): "
                "no pod") in (slice_dir / "log.txt").read_text()


def test_a_red_spec_check_never_asks_kc_for_an_oom_kill():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        specs_phase(slice_dir, tmp)
        r = OomKillLoop(slice_dir, [V["exec_done"], FIXER_ISSUES,
                                    V["exec_done"], V["review_signoff"],
                                    *TAIL],
                        repo_root=repo, gate_rcs=[1, 1, 0])
        asked = []
        with describing(lambda: r.services, asked):
            assert run_to_exit(r) == 0
        assert not r.script and asked == []
        assert [h["outcome"] for h in gate_rows(slice_dir)] \
            == ["red", "red", "green"]


def test_a_red_migration_check_while_a_service_was_oom_killed_bails():
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp, config=rc() + MIGRATIONS_RC)
        r = OomKillLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                        gate_rcs=[0, 1])
        r.fake_git.diff_files = "db/versions/0024_two.py\n"
        asked = []
        with describing(lambda: r.services, asked):
            assert run_to_exit(r) == 4
        assert asked == ["services"] and len(r.spawned) == 1
        bail = json.loads((slice_dir / "bailout.json").read_text())
        assert bail["reason"] == "service_oom_killed"
        assert "during `heads-are-one` (output in" in bail["details"]
        assert load_state(slice_dir)["phases"]["1"]["gate_fix_rounds"] == 0


def test_the_drivers_gate_command_asks_for_an_oom_kill_only_on_a_kc_red():
    """`_gate_cmd_outcome` itself: a kc command's red asks for a kill since
    just before it ran; the spec check's (`kc=False`) and any green never
    ask."""
    with tempfile.TemporaryDirectory() as tmp:
        slice_dir, repo = make_slice(tmp)
        r = ScriptedLoop(slice_dir, [], repo_root=repo)
        target = types.SimpleNamespace(gate_cwd=repo, git_root=repo)
        log_path = Path(tmp) / "gate.log"
        asked = []

        def kills(since):
            asked.append(since)
            return [OOM_KILL]

        with patched(kc_environment, oom_killed_services=kills), \
                open(log_path, "w") as log_file:
            for rc_, kc in ((1, False), (0, True), (3, True)):
                outcome, _ = r._gate_cmd_outcome(
                    "1", ["kc", "project", "test"], target, log_file,
                    log_path, replay=lambda argv, f, env, _rc=rc_: _rc,
                    kc=kc)
                assert outcome == gate_commands.kc_outcome(rc_)
            assert asked == []
            before = datetime.now(UTC)
            try:
                r._gate_cmd_outcome("1", ["kc", "project", "test"], target,
                                    log_file, log_path,
                                    replay=lambda argv, f, env: 1)
            except Bailout as e:
                assert e.reason == "service_oom_killed" and e.question
            else:
                raise AssertionError("a kc red with a kill must bail")
        since, = asked
        assert since.tzinfo is not None
        assert before <= since <= datetime.now(UTC)


class LostToolLoop(KcExitLoop):
    """KcExitLoop whose red phase-gate commands end on cexec's line for the
    modern-app tool container, lost while they ran."""

    def _gate_exec(self, argv, cwd, log_file, env=None):
        rc_ = super()._gate_exec(argv, cwd, log_file, env)
        if rc_ == 1 and not self._sweeping:
            log_file.write(LOST_LINE)
        return rc_


def test_a_red_phase_gate_whose_tool_container_was_lost_bails_without_a_fix_round():
    for services in ([], KC_DOWN):
        with tempfile.TemporaryDirectory() as tmp:
            slice_dir, repo = make_slice(tmp)
            r = LostToolLoop(slice_dir, [V["exec_done"]], repo_root=repo,
                             gate_rcs=[1])
            with describing(services):
                assert run_to_exit(r) == 4
            assert not r.script and len(r.spawned) == 1, "no fix round"
            bail = json.loads((slice_dir / "bailout.json").read_text())
            assert (bail["reason"], bail["question"], bail["phase"]) \
                == ("service_oom_killed", True, "1")
            assert ("the gate went red while a tool container this "
                    "environment runs was lost mid-run, during `kc project "
                    "test --project app`") in bail["details"]
            assert "under `tools:` in" in bail["details"]
            ps = load_state(slice_dir)["phases"]["1"]
            assert (ps["stage"], ps["gate_fix_rounds"]) == ("gate", 0)
            narration = (slice_dir / "log.txt").read_text()
            assert ("[P1] modern-app tool container lost mid-run while `kc "
                    "project test --project app` ran — the environment's, not "
                    "the code's: no fix round") in narration
            # kc not answering loses only the services: the log still names
            # the tool
            assert (("warning: [P1] the red gate not checked for a service "
                     "killed for memory") in narration) \
                is isinstance(services, Exception)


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
