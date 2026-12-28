#!/usr/bin/env python3
"""A phase's gate, run into one log and one history row: the Target's test and lint, those
of the components beside it, the spec check and the migration check; and what the last gate
left on record of each. What a gate takes in is in run_gate_scope.py, a command of it in
run_gate_command.py, and the greens that spare it one in run_greens.py.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import loop_basics
from driver_config import GATE_TIMEOUT
from gate_commands import (
    GATE_ENTRY_OUTCOMES,
    GATE_LINT_OUTCOMES,
    GATE_OUTCOME_LABELS,
    MIGRATION_CHECK_NAME,
    REPO_LINT_ARGV,
    SPEC_CHECK_NAME,
    ResolvedTarget,
    _ticked,
    component_gate_argv,
    component_lint_argv,
    gate_entry_cmds,
    is_test_cmd,
    lint_twin,
    migration_check_why,
)
from gate_output import _file_size, _last_line
from kc_environment import unavailable_tool
from loop_errors import Bailout
from plan_rulings import Ruling
from repo_apps import RepoApps


@dataclass
class GateRun:
    """One run of a phase's gate (`_run_gate`): what it takes in, and what its
    commands came to, in the order they ran."""
    phase_id: str
    target: ResolvedTarget
    check: list[str] | None         # the spec check
    argv: list[str] | None          # the Target's own test
    migration: tuple | None         # `_migration_check`'s answer
    apps: RepoApps | None           # the repo's; None for a gate of it whole
    touched: list[str]              # the components the phase's diff touches
    gates: list                     # the gate rulings, for those components
    accepts: list                   # the accept rulings on lint
    selection: dict | None
    log_path: Path
    tree: str | None                # the tree it began on
    runner: Callable | None         # `_earlier_runner`'s
    reused: dict[str, str]          # a command not run: the run it stands on
    projects: list[dict] = field(default_factory=list)   # `gate_projects`
    # (outcome, tail), command by command
    runs: list[tuple[str, str]] = field(default_factory=list)
    first: int = 0   # the run whose tail the history row has where none is red


class RunGate:
    """`RunLoop`'s gate of a phase."""

    def _phase_gate(self, phase_id: str, ps: dict, outputs: Path,
                    target: ResolvedTarget, merge_base: str,
                    rerun: dict | None = None) -> tuple[bool, Path | None]:
        """The phase's gate as every caller takes it — the first gate, a fix
        round's re-gate, the measurement's re-gate of a red (`rerun`,
        `_run_gate`), the merge's re-gate. A target plan.md's `## Driver
        rulings` waives passes unrun, like a target with no deterministic
        gate: no green commit is recorded, the reviewer is told why, and no
        fix round is spent on a red the operator already ruled on — nor are
        the components its diff touches run, which gate beside the Target's
        own and not instead of it.

        `merge_base` is the base of the range the review reads, as the
        caller has just re-taken it (`_merge_base`, AIWF-104): a writer that
        rebased the branch onto a moved base, or merged the base into it,
        moved it, and a base taken once would have the gate run the
        components of the base's own commits. So the components a component
        Target's gate takes in are those of the diff its reviewer is handed
        (`_touched_components`).

        A GitHub clone still without a manifest here is a phase that said
        (`Creates:`) it would add one and did not: nothing would verify it,
        so the run stops on the operator's question, as `_run_phase` does
        before the writer, rather than passing it unverified."""
        ruling = self._gate_ruling(target)
        if ruling is None:
            self._refuse_ungated_github(phase_id, target)
            with self._gate_clock(phase_id):
                return self._run_gate(phase_id, ps, outputs, target,
                                      merge_base, rerun=rerun)
        self.log(f"[P{phase_id}] test gate for {target.name} waived by "
                 f"plan.md's `## Driver rulings` (substitute: "
                 f"{ruling.substitute_text}) — not run, proceeding "
                 "(reviewer told unverified)")
        self._report_ruling(ruling, "phase gate")
        return True, None

    def _run_gate(self, phase_id: str, ps: dict, outputs: Path,
                  target: ResolvedTarget, merge_base: str,
                  rerun: dict | None = None) -> tuple[bool, Path | None]:
        """Run the target's test gate as a subprocess: (passed, its log).
        The exit code decides; full output goes to gate_r<N>.log in the
        phase's outputs dir, kc's full-output file inlined after kc's own
        lines (`_gate_cmd_outcome`) — the log is the review's artifact and
        must stand on its own. A target with no deterministic gate (a sibling
        repo whose phase tree has no manifest now — looked for at gate time,
        so a manifest the phase itself added gates it) passes by definition
        — but records no green commit, so the reviewer is told the state is
        unverified.

        A gate kc says ran nothing (KC_NOTHING_RAN: the target defines no
        tests) passes the same way, and for the same reason: a fix round
        has nothing to fix, and a gate that can never go green would spend
        the fix cap and bail `gate_red` — at the gate stage and at the
        merge's re-gate alike. No green commit is recorded; the head it ran
        nothing on is, so the reviewer's line can say why the state is
        unverified. The history row says `nothing_ran`, never green.

        `Target: root`'s own gate is two steps: root's own `test:` first,
        then those of the root app's other components, only when that ran
        nothing: every other component, in a repo of one app. Root's own
        statement is what the manifest's author made root's gate (KubeCoder's
        is the uv workspace's one pytest run; every component's there would
        also run the disjoint suites for a Python-only phase); where root
        declares none (FieldnotesApp, on purpose: its CI runner runs both
        component suites itself), its app whole is the gate instead of an
        unverified pass. Either way no suite runs twice. Each component's is
        a command of its own, as in the full test run, GATE_TIMEOUT to itself
        and its own entry in `gate_projects`, so a re-gate and the merge base
        run the red ones alone. As one bare `kc project test` they shared an
        hour, and PilotApp slice 091's P7 ran past it (AIWF-358).

        Every component Target, `root` included, gates every component its
        diff touches as well (AIWF-91 — PilotApp's `Target: frontend` phase
        committed backend code and tests, and its reviewer was told GREEN
        about frontend's suite alone; AIWF-154 — a root phase made a Go
        change under KubeCoder's worker/ and gated green without the
        worker's suite): each `kc project test --project <c>` after the
        Target's own, into the same log, every one run so every red is
        known; one a gate ruling covers is waived, not run. Where root's
        lint fell back to the bare command and that ran, it ran every
        component's already, so a component's own is not run again and is
        recorded `covered` — not where an accept ruling kept the bare lint
        from running.
        `gate_projects` records each project's command and outcome, the
        Target first — and its `test_counts`, what that test's own output
        counted, where it counted any (D7), and its `artifacts`, the
        folders a red test's `test-results/` were copied into, where it
        copied any (AIWF-238, `_gate_cmd_outcome`) — and the gate's outcome is
        theirs together: red on any
        red, else green on any green, else nothing ran. A whole-repo Target
        — a repo path, a GitHub clone — records its one entry.

        Every project the gate tests is linted beside it (AIWF-105 — PilotApp
        slices 008 P10 and 020 P9: the gate ran frontend's Playwright suite
        alone, so its `pnpm check` — eslint, `tsc -b`, knip — was never
        gated, while the plans said tsc was green at the phase's gate and
        the reviewer was told not to re-run it): `kc project lint` over the
        test's own scope right after it, into the same log, recorded as the
        entry's `lint`. `Target: root` lints in two steps too, on the lint's
        own outcome: root's own, and then, in a repo of one app, the bare `kc
        project lint`: a lint takes minutes, so one command holds them all.
        In a repo of several apps the bare one would lint the others too, so
        the second step is the root app's other components, each a command of
        its own: beside its test where the gate tests it, else among root's
        `lints`. A red lint reds
        the gate, a fix round like a red test; a lint that ran nothing is a
        project with no lint to run, and neither reds the gate, nor makes it
        nothing ran, nor is named uncovered; a clean one never makes green
        a gate whose tests ran nothing. A waived project's lint is waived
        with its test — a gate ruling waives the whole gate. A lint an
        `accept` ruling covers is not run at all (`_lint_accepted`): an
        environment that cannot run a repo's lint gets past the full test
        run and the tool check on accept rulings for lint (Ansible slice 033),
        and without this the phase gate would red, or bail missing_tools, at
        every phase there. It is recorded `accepted` and, like a lint that
        ran nothing, plays no part in the gate's outcome. An accept ruling
        never covers a test here.

        A command an earlier gate of this run — a phase gate, the full test
        run, a gate after it — ran green, or ran nothing, on this tree is not
        run (`_earlier_runner`, AIWF-142), nor a `test` across a change of
        Markdown, or Python comments and formatting, alone (AIWF-223); the
        history row's `reused` maps each such command to its run. Every
        command that ran green or nothing is recorded for a later gate
        (`_note_greens`). A flaky suite green once on that tree is taken as
        green: an accepted risk. The tree the gate began on is `gate_tree`,
        where it was the same when the gate ended.

        Where the repo has its phase gates select (`_write_selection`,
        AIWF-318), each `kc project test` runs with the selection's two
        files, `gate_selection` until the next gate, and the history row's
        `selection` says which commands ran over it. A selection's green is
        no green of the suite: it lets the phase merge, and is never recorded
        for a later gate. An earlier full green on the tree still stands for
        the command here.

        `rerun` is the measurement's re-gate of a red (`_measure_red`): the
        red gate's `tree`, `projects` and `selection`, and its `run` as the
        narration names it. Its kc commands that did not go red stand from
        `gate_greens`, as above; so do its spec check, its migration check
        and a test over a selection, which `gate_greens` never records,
        where they went green in that gate on this very tree
        (`_rerun_green`). So the re-gate runs the red commands alone. Its
        `measured` are the red commands the measurement placed on their
        failing tests alone (AIWF-314): not run whole again, and red here,
        since those tests passing alone is no green of the suite.

        A phase on the spec repo opens its gate with the plugin's spec check
        (AIWF-68, `spec_check_argv`) over what the phase changed since
        `merge_base`, and goes on to the Target's own gate where the phase's
        tree has a manifest; with none, the check is the whole gate. Either
        way `gate_projects` records each command, the check's under
        SPEC_CHECK_NAME, and the gate's outcome is theirs together, as with
        touched components. The check never answers "nothing ran".

        A phase on the invoking repo whose diff adds a file under
        `.aiworkflowrc`'s `migrations.paths` closes its gate with the
        project's migration check (AIWF-140, `_migration_check`), run from
        the phase's tree — cut from a base that took origin at the phase's
        start (`_take_origin`), so a revision id a migration shares with
        origin's is red at the phase that made it. A phase whose start took
        origin over the slice's own migrations owes the check whatever its
        diff adds: that start is what made the collision. Recorded under
        MIGRATION_CHECK_NAME; any exit but 0 is red, and like a lint it reds
        the gate and never makes one green."""
        argv = target.gate_argv
        check = self._spec_check_argv(target, merge_base)
        if argv is None and check is None:
            self.log(f"[P{phase_id}] no deterministic gate for "
                     f"{target.name} — proceeding unverified")
            return True, None
        ps["gate_runs"] += 1
        n = ps["gate_runs"]
        ps["gate_projects"] = None
        log_path = outputs / f"gate_r{n}.log"
        selection = self._gate_selection(ps, target, merge_base, log_path,
                                         rerun)
        started = loop_basics._now_iso()
        gate = self._gate_takes_in(phase_id, ps, target, merge_base, check,
                                   argv, selection, log_path, rerun)
        self.log(f"[P{phase_id}] gate #{n} running "
                 + self._gate_opening(gate, rerun))
        t0 = time.monotonic()
        self._run_gate_cmds(gate)
        duration_s = int(time.monotonic() - t0)
        self._add_gate_figures(gate.projects)
        gate_cmd = " ".join(argv or check)
        ps["gate_cmd"] = gate_cmd
        ps["gate_projects"] = gate.projects
        outcome = self._gate_outcome(gate.projects)
        # the first red command's tail, else the first command's, or the first
        # component's where root declares no tests
        tail = next((t for o, t in gate.runs if o == "red"),
                    (gate.runs[gate.first:] or gate.runs)[0][1])
        if outcome == "green":
            ps["gate_green_commit"] = self.git("rev-parse", "HEAD",
                                               root=target.work_root)
            ps["gate_green_log"] = str(log_path)
        tree = gate.tree
        ended = self._tree_now(target.work_root) if tree else None
        ps["gate_tree"] = tree if tree and ended == tree else None
        self._note_greens(
            target.git_root, tree,
            [(cmd.split(), o, str(log_path)) for p in gate.projects
             for cmd, o in gate_entry_cmds(p) if cmd not in gate.reused
             and not (selection and is_test_cmd(cmd.split()))],
            f"P{phase_id} gate r{n}", work_root=target.work_root,
            ended=ended)
        row = self._record(phase_id, "gate", n, outcome, tail, None,
                           duration_s, extra=self._gate_row_extra(gate),
                           started_at=started)
        self._keep_gate(f"P{phase_id}_{'regate' if rerun else 'gate'}", row,
                        log_path)
        ran = self._gate_ran(gate.projects)
        ran_text = "; ".join(ran) if len(ran) > 1 else gate_cmd
        self.log(f"[P{phase_id}] gate #{n} → "
                 f"{GATE_OUTCOME_LABELS[outcome]} ({duration_s}s, "
                 f"{ran_text}) {tail[:120]}")
        if outcome == "nothing_ran":
            what = ("the repo" if self._is_root(target)
                    and not gate.apps.several else
                    ", ".join(p["project"] for p in gate.projects
                              if p["outcome"] == "nothing_ran"))
            self.log(f"[P{phase_id}] {what} defines no tests — "
                     "proceeding unverified, as with no gate")
        return outcome != "red", log_path

    def _gate_selection(self, ps: dict, target: ResolvedTarget,
                        merge_base: str, log_path: Path,
                        rerun: dict | None) -> dict | None:
        """The selection the gate's tests run over, kept on the phase: the
        red gate's own for a `rerun`, else one written for this gate
        (`_write_selection`), and none where the repo's gates do not
        select."""
        selection = (rerun.get("selection") if rerun else
                     self._write_selection(ps, target, merge_base, log_path))
        if selection:
            ps["gate_selection"] = selection
        else:
            ps.pop("gate_selection", None)
        self._save_state()
        return selection

    def _gate_takes_in(self, phase_id: str, ps: dict, target: ResolvedTarget,
                       merge_base: str, check: list[str] | None,
                       argv: list[str] | None, selection: dict | None,
                       log_path: Path, rerun: dict | None) -> GateRun:
        """The gate as it is about to run: the components it takes in beside
        the Target and the rulings that hold for them, the migration check,
        the tree it runs on, and what stands there for a command."""
        apps = self._apps_of(target) if self._gates_touched(target) else None
        touched = (self._touched_components(phase_id, target, merge_base,
                                            apps.dirs)
                   if apps is not None else [])
        gates = ([(r, t) for r, t in self._current_rulings()
                  if r.kind == "gate"] if apps is not None else [])
        accepts = self._lint_accepts() if argv is not None else []
        migration = self._migration_check(target, merge_base,
                                          self._owed_migrations(ps))
        # A command an earlier green of this run stands for on the phase's
        # tree is not run (`_earlier_runner`, AIWF-142); `reused` maps each
        # to its run.
        reused: dict[str, str] = {}
        tree = self._tree_now(target.work_root)
        runner = (self._earlier_runner(phase_id, target, tree, reused, rerun)
                  if tree or (rerun and rerun.get("measured")) else None)
        return GateRun(phase_id, target, check, argv, migration, apps,
                       touched, gates, accepts, selection, log_path, tree,
                       runner, reused)

    def _gate_opening(self, gate: GateRun, rerun: dict | None) -> str:
        """What the narration says a gate is about to run."""
        check, argv = gate.check, gate.argv
        migration, selection = gate.migration, gate.selection
        also = (f", and for the components the phase's diff touches: "
                f"{', '.join(gate.touched)}" if gate.touched else "")
        if migration is not None:
            also += (f", then the migration check for the {len(migration[1])} "
                     f"migration(s) the phase adds: `{self.cfg.migration_check}`"
                     if migration[1] else
                     ", then the migration check, owed for the slice's own "
                     "migrations origin came in over at the phase's start: "
                     f"`{self.cfg.migration_check}`")
        running = ", then ".join(
            " ".join(a) for a in (check, argv, argv and lint_twin(argv)) if a)
        return (f"({running})" + also
                + (f" — the re-gate of {rerun['run']}'s red" if rerun
                   else "")
                + (f" — its tests a selection, by {selection['changed']} "
                   f"and {selection['named']}" if selection else "")
                + (", the paths that differ from origin's "
                   f"{selection['origin'][:12]}, which the phase merged"
                   if selection and selection.get("origin") else ""))

    def _run_gate_cmds(self, gate: GateRun) -> None:
        """The gate's commands, each in its turn, into its log: the spec
        check, the Target's own and its components', the migration check."""
        self._gate_counts = {}
        self._gate_named = {}
        self._gate_kept = {}
        self._gate_dirs = None
        with open(gate.log_path, "w") as log_file:
            if gate.check is not None:
                self._gate_spec_check(gate, log_file)
            if gate.argv is not None:
                self._gate_suites(gate, log_file)
            if gate.migration is not None:
                gate.projects.append(self._gate_migration_check(
                    gate.phase_id, gate.migration, gate.target, log_file,
                    gate.log_path, gate.runner, gate.runs))

    def _gate_spec_check(self, gate: GateRun, log_file) -> None:
        """The plugin's spec check, the first command of a gate on the spec
        repo."""
        cmd = " ".join(gate.check)
        log_file.write(f"=== the spec check: `{cmd}` ===\n")
        gate.runs.append(self._gate_cmd_outcome(
            gate.phase_id, gate.check, gate.target, log_file, gate.log_path,
            gate.runner, kc=False))
        gate.projects.append({"project": SPEC_CHECK_NAME, "cmd": cmd,
                              "outcome": gate.runs[-1][0]})

    def _gate_suites(self, gate: GateRun, log_file) -> None:
        """The Target's test and lint, then those of the components beside
        it."""
        phase_id, target, log_path = gate.phase_id, gate.target, gate.log_path
        if gate.check is not None:
            log_file.write(f"\n=== `{' '.join(gate.argv)}` from "
                           f"{target.gate_cwd} ===\n")
        argv, outcome = self._gate_target_verb(
            phase_id, gate.argv, target, log_file, log_path, gate.runner,
            gate.runs, selection=gate.selection)
        lint, lint_outcome = self._gate_target_verb(
            phase_id, lint_twin(gate.argv), target, log_file, log_path,
            gate.runner, gate.runs, accepts=gate.accepts,
            several=gate.apps is not None and gate.apps.several)
        entry = {"project": target.name, "cmd": " ".join(argv),
                 "outcome": outcome,
                 "lint": {"cmd": " ".join(lint), "outcome": lint_outcome}}
        gate.projects.append(entry)
        if gate.apps is None:
            return
        root = self._is_root(target)
        # root's lint fell back to the bare command, and it ran:
        # every component's, a touched one's too (AIWF-154)
        bare_lint = (root and lint == REPO_LINT_ARGV
                     and lint_outcome != "accepted")
        # root declares none: those of its app's other components are its gate
        whole = (self._handed_on(phase_id, target, "tests")
                 if root and outcome == "nothing_ran" else [])
        linted = (self._handed_on(phase_id, target, "lint")
                  if root and lint_outcome == "nothing_ran" and not bare_lint
                  else [])
        beside = [c for c in gate.apps.dirs
                  if c in whole or c in gate.touched]
        if alone := [c for c in linted if c not in beside]:
            entry["lints"] = [self._gate_lint_for_root(gate, c, log_file)
                              for c in alone]
        if root and beside and outcome == "nothing_ran":
            gate.first = len(gate.runs)   # a suite's tail is the row's, not that
        for component in beside:
            gate.projects.append(self._gate_component(
                gate, component, log_file, bare_lint, component in whole,
                component in linted))

    def _add_gate_figures(self, projects: list[dict]) -> None:
        """What each test's own output counted, and the folders a red one's
        results were copied into, on its entry in `projects`."""
        for p in projects:
            if p["project"] in (SPEC_CHECK_NAME, MIGRATION_CHECK_NAME):
                continue
            if counts := self._gate_counts.get(p["cmd"]):
                p["test_counts"] = counts
            if kept := self._gate_kept.get(p["cmd"]):
                p["artifacts"] = kept

    @staticmethod
    def _gate_outcome(projects: list[dict]) -> str:
        """What the gate comes to, from its `projects`."""
        # A lint reds the gate and does nothing else: its green never makes
        # a gate green whose tests ran nothing, and its nothing-ran is a
        # project with no lint to run. The migration check is the same.
        tests = [p["outcome"] for p in projects
                 if p["project"] != MIGRATION_CHECK_NAME]
        everything = [o for p in projects for _, o in gate_entry_cmds(p)]
        return ("red" if "red" in everything
                else "green" if "green" in tests else "nothing_ran")

    @staticmethod
    def _gate_ran(projects: list[dict]) -> list[str]:
        """Every test that was run, and every lint that ran green or red, each
        with its outcome in words."""
        return [f"{cmd} {GATE_OUTCOME_LABELS[o]}"
                for p in projects
                for i, (cmd, o) in enumerate(gate_entry_cmds(p))
                if o in ("green", "red") or (i == 0 and o == "nothing_ran")]

    @staticmethod
    def _gate_row_extra(gate: GateRun) -> dict:
        """What the gate's history row has beside its outcome: its projects,
        the commands that ran over a selection, and those an earlier run stood
        for."""
        extra = {"projects": gate.projects}
        selected = [p["cmd"] for p in gate.projects
                    if gate.selection and is_test_cmd(p["cmd"].split())
                    and p["cmd"] not in gate.reused
                    and p["outcome"] in ("green", "red")]
        if selected:
            extra["selection"] = {
                "repo": str(Path(gate.target.git_root).resolve()),
                "cmds": selected, **gate.selection}
        if gate.reused:
            extra["reused"] = gate.reused
        return extra

    def _gate_target_verb(self, phase_id: str, argv: list[str],
                          target: ResolvedTarget, log_file, log_path: Path,
                          replay: Callable | None, runs: list,
                          accepts: list | None = None,
                          selection: dict | None = None,
                          several: bool = False
                          ) -> tuple[list[str], str]:
        """The Target's test, or — given `accepts`, the accept rulings on
        lint — the lint beside it (AIWF-105), run into the gate's log, its
        (outcome, tail) appended to `runs`: (the command whose outcome
        stands, that outcome). `Target: root`'s lint takes two steps — root's
        own statement, then the bare `kc project lint`, every component once,
        only when that ran nothing; the second step's run takes the first's
        place in `runs`. Its test takes the first alone, and so does its lint
        in a repo of `several` apps: those of the root app's other components,
        where root declares none, are the caller's (`_gate_suites`). A lint an
        accept ruling covers is not run (`_lint_accepted`), and stands
        `accepted`: root's own by a ruling on root or the repo, the bare one
        by any ruling in the repo, as `_covering` reads a whole-repo command.
        The lint is never the gate's first command, so it opens under a
        header of its own. `selection` is `_gate_cmd_outcome`'s."""
        lint = accepts is not None
        if lint:
            ruling = self._target_lint_ruling(accepts, target)
            if ruling is not None:
                self._lint_accepted(phase_id, argv, ruling, log_file)
                return argv, "accepted"
            log_file.write(f"\n=== `{' '.join(argv)}` from {target.gate_cwd} "
                           "===\n")
        runs.append(self._gate_cmd_outcome(phase_id, argv, target, log_file,
                                           log_path, replay,
                                           selection=selection))
        if not lint or several or runs[-1][0] != "nothing_ran" \
                or not self._is_root(target):
            return argv, runs[-1][0]
        whole = REPO_LINT_ARGV
        if (ruling := self._covering(accepts, target.git_root,
                                     None)) is not None:
            self._lint_accepted(phase_id, whole, ruling, log_file)
            return list(whole), "accepted"
        self.log(f"[P{phase_id}] `{' '.join(argv)}` ran nothing — root "
                 "declares no lint, so the gate lints the whole repo: "
                 f"`{' '.join(whole)}`")
        log_file.write(f"\n=== `{' '.join(argv)}` ran nothing (exit 3) — "
                       "the gate lints the whole repo: "
                       f"`{' '.join(whole)}` ===\n")
        log_file.flush()
        runs[-1] = self._gate_cmd_outcome(phase_id, whole, target, log_file,
                                          log_path, replay)
        return list(whole), runs[-1][0]

    def _lint_accepted(self, phase_id: str, argv: list[str], ruling: Ruling,
                       log_file, where: str = "") -> None:
        """A lint an accept ruling covers, not run at the phase gate
        (AIWF-105): said in the gate's log — under `where`'s header, a
        touched component's — and the narration, and the ruling reported
        the first time it takes effect, as a gate ruling is."""
        cmd = " ".join(argv)
        self.log(f"[P{phase_id}] `{cmd}` not run — plan.md's `## Driver "
                 f"rulings` accepts its red ({ruling.why})")
        self._report_ruling(ruling, "phase gate")
        log_file.write(f"\n=== {where}`{cmd}` not run: plan.md's `## Driver "
                       f"rulings` accepts its red ({ruling.why}) ===\n")
        log_file.flush()

    def _gate_migration_check(self, phase_id: str,
                              migration: tuple[list[str], list[str],
                                               list[str]],
                              target: ResolvedTarget, log_file,
                              log_path: Path, replay: Callable | None,
                              runs: list) -> dict:
        """The project's migration check (`_migration_check`), run last into
        the gate's log from the phase's tree, its (outcome, tail) appended to
        `runs`; its `gate_projects` entry. The command is the project's, not
        kc's: 0 is green and any other exit red, never "nothing ran" nor a
        usage error — but a red whose output is cexec's missing-tool line
        bails `missing_tools`, as a kc command's does, since no fix round can
        add a tool container, and a red while a service the pod runs was
        OOM-killed, or with a tool container lost under it, bails
        `service_oom_killed` (`_oom_check`, AIWF-139, AIWF-259): a migration
        check that upgrades a database runs on it. `replay` is
        `_gate_cmd_outcome`'s."""
        argv, added, owed = migration
        cmd = self.cfg.migration_check
        log_file.write(f"\n=== {migration_check_why(added, owed)}: the "
                       f"migration check `{cmd}` from {target.work_root} "
                       "===\n")
        log_file.flush()
        start = _file_size(log_path)
        began = datetime.now(UTC)
        try:
            returncode = (replay(argv, log_file) if replay is not None else
                          self._gate_exec(argv, target.work_root, log_file))
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout", phase=phase_id,
                details=f"the migration check `{cmd}` exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        log_file.flush()
        outcome = "green" if returncode == 0 else "red"
        if outcome == "red":
            tool = unavailable_tool(log_path, start)
            if tool is not None:
                raise Bailout(
                    "missing_tools", phase=phase_id, question=True,
                    details=self._missing_tool_details(
                        tool, target.git_root, argv, log_path))
            self._oom_check(phase_id, began, f"`{cmd}`", log_path, start)
        runs.append((outcome, _last_line(log_path)))
        return {"project": MIGRATION_CHECK_NAME, "cmd": cmd,
                "outcome": outcome}

    def _gate_component(self, gate: GateRun, component: str, log_file,
                        bare_lint: bool, whole: bool, linted: bool) -> dict:
        """One component gated beside the Target, as the Target is — `kc
        project test --project <c>`, then the lint beside it (AIWF-105),
        from the Target's tree, into the same log, each under a header, each
        run's (outcome, tail) appended to the gate's `runs` — or, where a gate
        ruling covers it, both waived unrun as `_phase_gate` waives a Target; a
        lint an accept ruling covers alone is not run (`_lint_accepted`).
        The phase's diff touches it, or `Target: root` declares no tests and
        those of its app's other components are its gate (`whole`): one the
        diff does not touch is there for its test, and has no `lint` where
        root's own lint ran — but has one where root declares none and hands
        it on (`linted`). With `bare_lint`, root's lint fell back to the bare
        command, which ran every component's: not run again, said under its
        header, and recorded `covered` (AIWF-154). Its `gate_projects` entry
        either way."""
        argv, lint = component_gate_argv(component), component_lint_argv(component)
        cmd, lint_cmd = " ".join(argv), " ".join(lint)
        touches = f"the phase's diff touches {component}: "
        where = "root declares no tests: " if whole else touches
        ruling = self._covering(gate.gates, gate.target.git_root, component)
        if ruling is not None:
            why = ("root declares none of its own" if whole
                   else "the phase's diff touches it")
            self._gate_waived(gate, "test", component, why, ruling,
                              f"{where}`{cmd}` and `{lint_cmd}`", log_file)
            return {"project": component, "cmd": cmd, "outcome": "waived",
                    "lint": {"cmd": lint_cmd, "outcome": "waived"}}
        entry = {"project": component, "cmd": cmd,
                 "outcome": self._gate_component_cmd(gate, argv, where,
                                                     log_file)}
        # why the gate lints it, None where it does not
        lint_for = (touches if component in gate.touched else
                    "root declares no lint: " if linted else None)
        ruling = self._covering(gate.accepts, gate.target.git_root, component)
        if ruling is not None and lint_for:
            self._lint_accepted(gate.phase_id, lint, ruling, log_file, lint_for)
            outcome = "accepted"
        elif bare_lint:
            bare = " ".join(REPO_LINT_ARGV)
            log_file.write(f"\n=== `{lint_cmd}` not run — the bare `{bare}` "
                           "above ran every component ===\n")
            log_file.flush()
            self.log(f"[P{gate.phase_id}] `{lint_cmd}` not run — root's gate "
                     f"fell back to the bare `{bare}`, which ran every "
                     "component")
            outcome = "covered"
        elif lint_for:
            outcome = self._gate_component_cmd(gate, lint, lint_for, log_file)
        else:
            return entry
        return {**entry, "lint": {"cmd": lint_cmd, "outcome": outcome}}

    def _gate_lint_for_root(self, gate: GateRun, component: str,
                            log_file) -> dict:
        """The lint of one of the root app's other components, which the gate
        of a `Target: root` that declares none runs in root's place and which
        it does not test: one of the `lints` on root's `gate_projects` entry.
        A gate ruling on the component waives it, and an accept ruling on its
        lint keeps it from running, as beside a test."""
        lint = component_lint_argv(component)
        cmd, where = " ".join(lint), "root declares no lint: "
        root = gate.target.git_root
        if (ruling := self._covering(gate.gates, root, component)) is not None:
            self._gate_waived(gate, "lint", component,
                              "root declares none of its own", ruling,
                              f"{where}`{cmd}`", log_file)
            return {"cmd": cmd, "outcome": "waived"}
        ruling = self._covering(gate.accepts, root, component)
        if ruling is not None:
            self._lint_accepted(gate.phase_id, lint, ruling, log_file, where)
            return {"cmd": cmd, "outcome": "accepted"}
        return {"cmd": cmd, "outcome": self._gate_component_cmd(
            gate, lint, where, log_file)}

    def _gate_component_cmd(self, gate: GateRun, argv: list[str], where: str,
                            log_file) -> str:
        """One command of a component beside the Target, run into the gate's
        log under a header that says why it is there: its outcome."""
        log_file.write(f"\n=== {where}`{' '.join(argv)}` ===\n")
        log_file.flush()
        gate.runs.append(self._gate_cmd_outcome(
            gate.phase_id, argv, gate.target, log_file, gate.log_path,
            gate.runner, selection=gate.selection))
        return gate.runs[-1][0]

    def _gate_waived(self, gate: GateRun, verb: str, component: str, why: str,
                     ruling: Ruling, cmds: str, log_file) -> None:
        """A component's part of the gate that a gate ruling waives, said in
        the narration and in the gate's log, and the ruling reported."""
        self.log(f"[P{gate.phase_id}] {verb} gate for {component} ({why}) "
                 "waived by plan.md's `## Driver rulings` (substitute: "
                 f"{ruling.substitute_text}) — not run")
        self._report_ruling(ruling, "phase gate")
        log_file.write(f"\n=== {cmds} waived by plan.md's `## Driver rulings` "
                       f"(substitute: {ruling.substitute_text}) — not run "
                       "===\n")
        log_file.flush()

    @staticmethod
    def _gate_projects(ps: dict) -> list[dict]:
        """The projects the phase's last gate run took in (`gate_projects`),
        read leniently: none recorded — a phase begun on a plugin before
        AIWF-91, or a whole-repo Target's before AIWF-105 — or a record
        off-shape is none, and every reader falls back to the Target's
        `gate_cmd` alone. An entry without `lint` is one recorded before the
        gate linted (AIWF-105): its test is all it ran."""
        def lint_ok(lint) -> bool:
            return lint is None or (isinstance(lint, dict)
                                    and isinstance(lint.get("cmd"), str)
                                    and lint.get("outcome") in GATE_LINT_OUTCOMES)

        projects = ps.get("gate_projects")
        if not isinstance(projects, list) or not all(
                isinstance(p, dict) and isinstance(p.get("project"), str)
                and isinstance(p.get("cmd"), str)
                and p.get("outcome") in GATE_ENTRY_OUTCOMES
                and lint_ok(p.get("lint"))
                and all(map(lint_ok, p.get("lints") or ()))
                for p in projects):
            return []
        return projects

    def _red_cmds(self, ps: dict, target: ResolvedTarget) -> str:
        """The gate commands that went red, each in backticks, for the fix
        round's prompt (`_red_cmd_list`)."""
        return _ticked(self._red_cmd_list(ps, target))

    def _red_cmd_list(self, ps: dict, target: ResolvedTarget) -> list[str]:
        """The gate commands that went red — a lint among them (AIWF-105) —
        the Target's command when no project is on record
        (`_gate_projects`)."""
        red = [cmd for p in self._gate_projects(ps)
               for cmd, o in gate_entry_cmds(p) if o == "red"]
        return red or [ps.get("gate_cmd") or " ".join(target.gate_argv or [])]
