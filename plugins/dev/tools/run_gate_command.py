#!/usr/bin/env python3
"""One command of a gate: run, or stood for by an earlier green; its outcome, by kc's exit
code; what a red suite left in `test-results/`, copied; and the reds that are the
environment's, a tool the pod lacks or a service killed for memory, told from the code's.
What a command prints and writes is read by gate_output.py and failed_tests.py.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import os
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import kc_environment
from close_out_text import _join
from driver_config import GATE_TIMEOUT
from failed_tests import failed_tests_env
from gate_commands import (
    GATE_OUTCOME_LABELS,
    KC_NOTHING_RAN,
    MIGRATION_CHECK_NAME,
    ResolvedTarget,
    _ticked,
    gate_cmd_key,
    is_test_cmd,
    kc_outcome,
    migration_check_argv,
)
from gate_output import (
    MTIME_SLACK_S,
    TEST_RESULTS_DIR,
    _file_size,
    _inline_kc_full_output,
    _last_line,
    _test_counts,
    tests_named,
    tree_sigs,
)
from kc_environment import (
    ENV_CONFIG_REL,
    MANIFEST_REL,
    MissingTool,
    config_services,
    declared_tools,
    kill_text,
    killed_containers,
    manifest_tools,
    missing_tools_details,
    oom_killed_bailout,
    unavailable_tool,
)
from loop_basics import _read_text
from loop_errors import Bailout


class RunGateCommand:
    """A command of `RunLoop`'s gates."""

    def _earlier_runner(self, phase_id: str, target: ResolvedTarget,
                        tree: str | None, reused: dict[str, str],
                        rerun: dict | None = None) -> Callable:
        """`_gate_cmd_outcome`'s replay: a command an earlier green of this
        run stands for on `tree` (`_earlier_green`, AIWF-142) — or, at the
        measurement's re-gate, one that did not go red in the gate it
        re-runs (`rerun`, `_rerun_green`) — is not run; the log and the
        narration say whose green it takes, `reused` maps the command to
        that run, and its exit code is the one that run's outcome reads as.
        A command `rerun` names as `measured` stands red the same way. Any
        other runs as ever, with `env` over the driver's own."""
        def run(argv: list[str], log_file, env: dict | None = None) -> int:
            cmd = " ".join(argv)
            if rerun and cmd in (rerun.get("measured") or ()):
                reused[cmd] = rerun["run"]
                said = (f"{GATE_OUTCOME_LABELS['red']} in {rerun['run']}, "
                        "measured on its failing tests alone")
                self.log(f"[P{phase_id}] `{cmd}` not run: {said}")
                log_file.write(f"`{cmd}` not run: {said}\n")
                return 1
            found = (self._earlier_green(target.git_root, argv, tree,
                                         work_root=target.work_root)
                     or self._rerun_green(argv, tree, rerun))
            if found is None:
                return self._gate_exec(argv, target.gate_cwd, log_file, env)
            reused[cmd] = found["run"]
            said = self._earlier_said(found)
            self.log(f"[P{phase_id}] `{cmd}` not run: {said}")
            log_file.write(f"`{cmd}` not run: {said}\n")
            return 0 if found["outcome"] == "green" else KC_NOTHING_RAN

        return run

    @staticmethod
    def _rerun_green(argv: list[str], tree: str | None,
                     rerun: dict | None) -> dict | None:
        """What stands for `argv` at the measurement's re-gate of a red gate
        (`rerun`: its `tree`, `projects`, `selection` and `run`) where
        `gate_greens` has nothing: what it never records, green in that gate
        on this very tree — the re-gate runs the red commands alone. That is
        the spec check, the migration check and, where the gate ran a
        selection, a `kc project test`, green or with nothing run over that
        same selection. Any other kc command stands from `gate_greens` or not
        at all. None where nothing stands."""
        if not rerun or not tree or rerun.get("tree") != tree:
            return None
        stands = ("green",)
        if gate_cmd_key(argv) is not None:
            if not (rerun.get("selection") and is_test_cmd(argv)):
                return None
            stands = ("green", "nothing_ran")
        cmd = " ".join(argv)
        for entry in rerun.get("projects") or ():
            if not isinstance(entry, dict):
                continue
            ran = (" ".join(migration_check_argv(entry.get("cmd") or ""))
                   if entry.get("project") == MIGRATION_CHECK_NAME
                   else entry.get("cmd"))
            if ran == cmd and entry.get("outcome") in stands:
                return {"outcome": entry["outcome"], "run": rerun["run"],
                        "log": rerun.get("log"), "why": "on the same tree"}
        return None

    def _gate_cmd_outcome(self, phase_id: str, argv: list[str],
                          target: ResolvedTarget, log_file,
                          log_path: Path,
                          replay: Callable | None = None,
                          kc: bool = True,
                          tests: Path | None = None,
                          selection: dict | None = None) -> tuple[str, str]:
        """One phase-gate command run into `log_file`: its gate outcome, and
        the log's last line as kc left it — the history row's summary. A
        timeout bails; so does rc 2, kc's usage error — an unknown
        --project, and the name came from kc's own project list, so that is
        a driver bug, not a red suite. A red whose output is cexec's
        missing-tool line bails `missing_tools` instead (an operator
        question): no fix round can add a tool container to the pod. A
        missing service has no such line — a refused connection on
        localhost:5432 looks like any other red — so a red in a repo that
        declares a service the pod does not run is an ordinary red, and its
        fix round is told of the service (`_unrun_services_hint`). A service
        the pod does run, OOM-killed while the command ran, leaves no line
        either, but kc keeps its kill: such a red bails `service_oom_killed`
        (`_oom_check`, AIWF-139), an operator question that funds no fix
        round — `_gate_until_green` asks for its round only once this gate
        has come back red. So does a red whose output is cexec's line for a
        tool container lost mid-run (AIWF-259).

        kc prints only each statement's last lines and keeps the whole run
        in the file its closing `full output:` line names, under
        /tmp/kc/project — which holds 20 runs and does not survive a
        restart — so that file is appended to the log once the command is
        classified, on a bailout too, its head and tail when it is long
        (`_inline_kc_full_output`). After, because the scans read kc's
        own lines alone: a failing test's output quoting cexec's line is
        not a missing tool.

        `replay(argv, log_file, env) → rc`, when given, runs the command or
        stands in for it (`_earlier_runner`): an earlier green's stand-in
        writes its line into the log and answers green or nothing ran, and
        everything after classifies it as it would a run. A stand-in is red
        only at the measurement's re-gate, for a command measured on its
        failing tests alone; any other red here is a command just run, and
        only a red asks kc for a kill since `began`, taken just before it
        ran.

        A `kc project test` runs with FAILED_TESTS_ENV naming a file beside
        `log_path` for the tests that go red in it (`failed_tests_env`,
        AIWF-314), and, given `tests`, on the tests that file lists alone
        (`_rerun_listed`), or, given the gate's `selection`
        (`_write_selection`, AIWF-318), with the two variables of it. No
        other command gets any of them.

        A `kc project test`'s counts, read from its own output before the
        inline (`_test_counts`, D7), go into `_gate_counts` by its command,
        and the tests a red one's summary names, read after it
        (`tests_named`), into `_gate_named`.
        A red one's suites leave their evidence — a failed test's
        error-context.md, its screenshot and logs — under each component's
        `test-results/`, which the measurement's runs on the tree and the
        test-fixer's own empty: so what it wrote there is copied into
        the phase's outputs as soon as it is red, before the missing-tool
        and kill checks, so a bail leaves the copies too
        (`_keep_gate_results`, AIWF-238), and the copies go into
        `_gate_kept` by its command.

        `kc` False is a command that is not kc's — the spec check, which
        exits 0 clean, 1 on a problem and 2 on a usage error, read as kc's
        codes are. Its red is never a missing tool, nor a service's kill: it
        calls no tool and uses no service."""
        log_file.flush()
        start = _file_size(log_path)
        key = gate_cmd_key(argv) if kc else None
        snapshot = (self._gate_results_snapshot(phase_id, key[0], target)
                    if key is not None and key[1] == "test" else None)
        env = (failed_tests_env(argv, log_path, tests, selection) if kc
               else None)
        began = datetime.now(UTC)
        try:
            returncode = (replay(argv, log_file, env) if replay is not None
                          else self._gate_exec(argv, target.gate_cwd,
                                               log_file, env))
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout", phase=phase_id,
                details=f"gate `{' '.join(argv)}` exceeded {GATE_TIMEOUT}s "
                        f"(output in {log_path})",
            ) from None
        log_file.flush()
        tail = _last_line(log_path)
        if key is not None and key[1] == "test" and (counts := _test_counts(
                log_path, start, _file_size(log_path), key[0],
                target.git_root.name)):
            self._gate_counts[" ".join(argv)] = counts
        try:
            if returncode == 2:
                raise Bailout(
                    "protocol_failure", phase=phase_id,
                    details=f"`{' '.join(argv)}` rejected its arguments "
                            f"(output in {log_path})",
                )
            outcome = kc_outcome(returncode)
            if outcome == "red" and snapshot:
                self._keep_gate_results(phase_id, argv, snapshot, log_path)
            if outcome == "red" and kc:
                tool = unavailable_tool(log_path, start)
                if tool is not None:
                    raise Bailout(
                        "missing_tools", phase=phase_id, question=True,
                        details=self._missing_tool_details(
                            tool, target.git_root, argv, log_path))
                self._oom_check(phase_id, began, f"`{' '.join(argv)}`",
                                log_path, start)
        finally:
            _inline_kc_full_output(log_file, log_path, start)
        if outcome == "red" and key is not None and key[1] == "test":
            self._gate_named[" ".join(argv)] = tests_named(log_path, start)
        return outcome, tail

    def _gate_test_dirs(self, phase_id: str,
                        target: ResolvedTarget) -> dict[str, Path]:
        """The components' directories a phase gate's `kc project test`
        writes its `test-results/` under (AIWF-238): kc's list from the
        gate's tree, asked at the gate's first test and kept for the rest of
        it. A list kc cannot give is a warning and none: the copies are
        evidence, and never bail a gate nor change its outcome."""
        if self._gate_dirs is None:
            try:
                self._gate_dirs = kc_environment.load_project_dirs(target.gate_cwd)
            except (Bailout, OSError) as e:
                why = " ".join((e.details if isinstance(e, Bailout)
                                else str(e)).split())[:300]
                self.log(f"warning: [P{phase_id}] the components not listed, "
                         "so a red test's test-results/ are not copied — "
                         f"{why}")
                self._gate_dirs = {}
        return self._gate_dirs

    def _gate_results_snapshot(self, phase_id: str, component: str | None,
                               target: ResolvedTarget) -> dict | None:
        """Taken just before a phase-gate `kc project test`, so that only
        what it writes is its own (`_keep_gate_results`): each covered
        component's `test-results/` with its `tree_sigs` — `component`'s
        for `--project <c>`, every component's for the bare command, the
        first in kc's order where two share a directory — and the command's
        start as the earliest mtime a file it wrote may carry
        (MTIME_SLACK_S). None where kc lists no component it covers."""
        trees: dict[str, tuple[Path, dict]] = {}
        seen: set[Path] = set()
        for name, cwd in self._gate_test_dirs(phase_id, target).items():
            src = Path(cwd) / TEST_RESULTS_DIR
            if (component is None or name == component) and src not in seen:
                seen.add(src)
                trees[name] = (src, tree_sigs(src))
        if not trees:
            return None
        return {"trees": trees,
                "since_ns": time.time_ns() - int(MTIME_SLACK_S * 1_000_000_000)}

    def _keep_gate_results(self, phase_id: str, argv: list[str],
                           snapshot: dict, log_path: Path) -> None:
        """Copy what a red phase-gate `kc project test` wrote under each
        component's `test-results/` it covers (`snapshot`) beside the
        gate's log, as `gate_r<N>_<component>_test-results/` — the files
        within TEST_RESULTS_DIR_CAP, a failed test's first, in a folder that
        ignores itself (`_copy_test_results`) — before anything runs the
        suite again (AIWF-238). The folders that got a file go into
        `_gate_kept` by the command. Nothing to copy is not an error, and a
        copy that fails is logged: the gate stands on its log."""
        cmd = " ".join(argv)
        label = f"[P{phase_id}] `{cmd}`"
        kept: list[str] = []
        for component, (src, before) in snapshot["trees"].items():
            dest = log_path.with_name(
                f"{log_path.stem}_{component}_{TEST_RESULTS_DIR}")
            if self._copy_test_results(label, src, dest, before,
                                       snapshot["since_ns"]):
                kept.append(str(dest))
        if kept:
            self._gate_kept[cmd] = kept
            self.log(f"{label}: copied "
                     + ", ".join(Path(p).name for p in kept))

    def _oom_check(self, phase_id: str, since: datetime, ran: str,
                   log_path: Path, start: int = 0) -> None:
        """Bail `service_oom_killed` where a service the pod runs was
        OOM-killed since `since`, the start of `ran`, a red command of the
        phase gate whose output is in `log_path` from byte `start` on
        (AIWF-139), or where that output says cexec lost the tool container
        the command ran in (AIWF-259) — `killed_containers`: no change to the
        code can fix that, so no fix round is spent on it. kc not answering
        is a warning and no service's kill — the red takes its fix round, as
        before this check, unless the output names a lost tool."""
        kills = killed_containers(
            since, log_path, start,
            warn=lambda why: self.log(
                f"warning: [P{phase_id}] the red gate not checked for a "
                f"service killed for memory — {why}"))
        if kills:
            self.log(f"[P{phase_id}] {_join([kill_text(k) for k in kills])} "
                     f"while {ran} ran — the environment's, not the code's: "
                     "no fix round")
            raise oom_killed_bailout(phase_id, kills, ran, log_path,
                                     self.repo_root)

    def _unrun_services(self, root: Path) -> list[str]:
        """The services the tree at `root` declares and the pod does not
        run, sorted, for the fix round of a gate gone red there. kc is asked
        only when the tree's config declares a service; when it cannot
        answer, a warning and none — the fix round is told of nothing."""
        declared = config_services(_read_text(Path(root) / ENV_CONFIG_REL))
        if not declared:
            return []
        try:
            running = kc_environment.running_services()
        except ValueError as e:
            self.log(f"warning: service check for a gate fix round skipped "
                     f"— {e}")
            return []
        return sorted(declared - running)

    def _unrun_services_hint(self, target: ResolvedTarget) -> str:
        """What closes a gate fix round's gate hint where the phase's tree
        declares services the pod does not run (`_unrun_services`) — empty
        where it declares none, or kc cannot say. The driver cannot tell a
        red such a service caused from any other: PilotProjects' gate never
        uses its pilot-sync, and a red there bailed for it with no fix round
        (PilotApp slice 030). So the red takes its fix round, and the
        writer, reading the log, hands back `blocked` naming the service on
        that first round when it is the cause (AIWF-133)."""
        names = self._unrun_services(target.work_root)
        if not names:
            return ""
        return (f". {target.work_root / ENV_CONFIG_REL} declares services "
                f"this pod does not run: {_ticked(names)}. When one is why "
                "the gate is red — a refused connection on its port, say — "
                "no change to the code can fix that, only a change to the "
                "environment, which is the operator's: hand back `blocked` "
                "naming it, rather than skipping or faking what needs it")

    def _missing_tool_details(self, tool: str, root: Path,
                              argv: list[str], log_path: Path) -> str:
        """The missing-tools message for one tool a gate log met mid-run —
        called by the repo's manifest where the scan finds it there, else
        by the command (a script the statement runs may make the call)."""
        manifest = Path(root) / MANIFEST_REL
        caller = (f"{Path(root).name}/{MANIFEST_REL}"
                  if tool in manifest_tools(_read_text(manifest)) else
                  f"`{' '.join(argv)}` in {Path(root).name} "
                  f"(output in {log_path})")
        declared = tool in declared_tools(
            _read_text(self.repo_root / ENV_CONFIG_REL))
        return missing_tools_details([MissingTool(tool, [caller], declared)],
                                     self.repo_root)

    def _gate_exec(self, argv: list[str], cwd: Path, log_file,
                   env: dict[str, str] | None = None) -> int:
        """One gate command's exit code, its output into `log_file` — the
        subprocess seam the phase gate, the full test run and the gates after
        it share, isolated for tests. `env` is this one command's, over the
        driver's own environment, which it never changes."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=GATE_TIMEOUT,
            env={**os.environ, **env} if env else None).returncode
