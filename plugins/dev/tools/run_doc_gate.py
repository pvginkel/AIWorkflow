#!/usr/bin/env python3
"""The gate over what is written after the full test run: the docs, the wrap-up's commits and the
fixes pass's. A command a component, over what changed since its last green, its tests a
selection where the project's rc says so.

One of the classes `RunLoop` is made of (run_loop.py), which reaches the loop's state
and its other parts through `self`.
"""

import subprocess
import time
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import kc_environment
import loop_basics
from close_out_text import _join
from driver_config import GATE_TIMEOUT
from failed_tests import failed_tests_env
from gate_commands import (
    GATE_OUTCOME_LABELS,
    SWEEP_VERBS,
    DocSelecting,
    ResolvedTarget,
    is_test_cmd,
    kc_outcome,
)
from gate_output import (
    MTIME_SLACK_S,
    TEST_RESULTS_DIR,
    _file_size,
    _last_line,
    _test_counts,
    tree_sigs,
)
from kc_environment import (
    kill_text,
    killed_containers,
    killed_label,
    oom_killed_bailout,
    unavailable_tool,
)
from loop_errors import Bailout
from loop_git import every_changed_file
from plan_rulings import Ruling
from run_left_out import LeftOut


@dataclass
class DocGateRun:
    """One run of the gate after the full test run (`_run_doc_gate`): what it
    runs on, and what its commands came to, in the order they ran."""
    root: Path
    log_path: Path
    tree: str | None                # the tree it began on
    rulings: list                   # the gate and accept rulings on its repo
    older: dict[str, str]           # a command passed over: the log of its red
    over: DocSelecting | None       # its tests' selections, where they select
    left_out: dict[str, LeftOut]    # `_still_left_out`, of what it would run
    reused: dict[str, str] = field(default_factory=dict)    # a command: its run
    # the same of a command whose result is from before a merge that left its
    # app as it was (`_before_merge`)
    kept: dict[str, str] = field(default_factory=dict)
    # (argv, outcome, log) of each command that ran
    ran: list[tuple[list[str], str, str]] = field(default_factory=list)
    outcomes: dict[str, str] = field(default_factory=dict)  # of every command
    counts: list[dict] = field(default_factory=list)        # `_test_counts`

    @property
    def outcome(self) -> str:
        """What the gate comes to: `left_out` where that is all there was,
        beside what a merge left as it was."""
        seen = set(self.outcomes.values()) - {"kept"}
        return ("red" if "red" in seen
                else "green" if "green" in seen
                else "left_out" if (self.left_out or self.kept) and not seen
                else "nothing_ran")

    @property
    def selected(self) -> dict[str, dict]:
        """Each command that went green or red over a selection: what it
        selected by."""
        return {cmd: self.over.cmds[cmd] for cmd, o in self.outcomes.items()
                if self.over is not None and cmd in self.over.cmds
                and o in ("green", "red")}


class RunDocGate:
    """The gate `RunLoop` runs after its full test run."""

    def _run_doc_gate(self, ds: dict, stem: str = "doc_gate",
                      role: str = "doc-gate",
                      label: str = "[doc-phase]",
                      also: dict | None = None,
                      older: dict[str, str] | None = None,
                      at: dict | None = None,
                      root: Path | None = None,
                      within: Collection[str] | None = None
                      ) -> tuple[bool, Path]:
        """The gate of the repo at `root`, the primary where that is None, on
        what the run writes after its full test
        run, run by the driver: `kc project lint` + `build` + `test`, a
        command per component, over the components changed since the run last
        had them green, fail-fast.
        Fail-fast rather than every red: this gate exists to go green or hand
        ONE red log to whoever rules on it, not to produce a report. Output
        goes to doc_gate_r<N>.log in the slice folder. A command its component
        defines no statement for ran nothing (KC_NOTHING_RAN): not red, and
        the gate goes on.

        **What it runs is what changed** (AIWF-313). A command an earlier
        green of this run stands for is not run (`_earlier_green`, by the
        tail's rule): a component none of whose files changed since the last
        sweep, or since a gate after it, keeps that green, as a phase gate
        runs the components its diff touches and no other. Until then the
        gate ran the bare verbs, whose green stood on the same tree of the
        whole repo alone, so slice 082's ran the backend in full, 10 minutes
        and a wait for its lock, after three commits to the frontend. What
        the driver cannot attribute runs in full. So does a gate no sweep
        came before, and every command is a record of its own: after a red,
        the re-run takes the commands that were green. Its line in the log
        names the run a command is taken from, and the history row's
        `reused` maps the command to it; `kept`, one whose result is from
        before a merge that left its app as it was. The row's `test_counts` is what
        each `test` that ran counted in its own output, where any counted
        (D7). An app that the full test run left out stays out while nothing
        of it changed (`_still_left_out`): the log and the row's `left_out`
        name it, and it has no outcome.

        plan.md's `## Driver rulings` hold for their component alone: a
        `test` a gate ruling waives is skipped, a red an accept ruling
        covers is not red.

        **Its tests can select** (`[doc_gate] selection`, AIWF-345, by the
        repo's own `.aiworkflowrc`), as a phase gate's do: a `test` it runs is
        then given the paths changed since the suite's last full green, and no
        named test (`_doc_selection`), and lists its reds. What it leaves out
        is what a phase gate leaves to the full test run, except that none
        follows here: the project's CI is the next full run. A selected green
        is no green of the suite, so it goes into `gate_greens` for no gate,
        and stands for this gate alone, on the same tree (`selected_greens`).
        `gate_selection` is what each command of the latest run selected by,
        `gate_red` the selected command it went red on, and the history row's
        `selection` keeps the first. `also` is what a red run selected by, that
        this one is held against or follows (`_red_doc_selection`): a command
        in it runs over the paths of both, since a green over fewer tests would
        not say that the red one's are green here.

        The wrap-up's commits go through it on their branch, and each repo
        of the run, or of the fixes pass, on its base before the push
        (delivery.py): `stem`, `role` and `label` name its log files, its
        history rows and its log lines, and `ds` is the caller's record, with
        its count of runs. The caller says what else it is to do: `within` is
        the components it runs, every one where that is None; `older`
        is the commands whose red is not those commits', each with the log
        that shows it, passed over here; and `at`, filled as the gate goes,
        holds the command it is on (`cmd`), the red one once it is over, and
        the byte of the log its output starts at (`start`). Its failing tests
        are then listed beside the log whether the tests select or not."""
        root = Path(root or self.repo_root)
        ds["gate_runs"] += 1
        n = ds["gate_runs"]
        self._save_state()
        started = loop_basics._now_iso()
        log_path = self.slice_dir / f"{stem}_r{n}.log"
        tree = self._tree_now(root)
        rulings = [(r, t) for r, t in self._current_rulings()
                   if r.kind in ("gate", "accept")
                   and self._covering([(r, t)], root, None)]
        selects = self._doc_gate_selects(root)
        self.log(f"{label} gate #{n} running "
                 + ("" if self._is_primary(root) else f"in {root.name} ")
                 + f"(kc project {' + '.join(SWEEP_VERBS)}, over what changed "
                 "since each component's last green"
                 + (", its tests a selection)" if selects else ")"))
        t0 = time.monotonic()
        # Read at the gate, as the sweep reads it: a phase may have
        # registered a component since the run started.
        components = kc_environment.load_project_dirs(root)
        over = (DocSelecting(ds.setdefault("selected_greens", {}), also or {},
                             components, {}, {}, []) if selects else None)
        ds.pop("gate_red", None)
        ds.pop("gate_selection", None)
        if over is not None:
            # on the record as the commands fill it, for a run that times out
            ds["gate_selection"] = over.cmds
        runs = [c for c in components if within is None or c in within]
        left = {app: out._replace(parts=[c for c in out.parts if c in runs])
                for app, out in
                self._still_left_out(root, components, tree).items()}
        gate = DocGateRun(root, log_path, tree, rulings, older or {}, over,
                          {app: out for app, out in left.items() if out.parts})
        try:
            self._doc_gate_cmds(gate, runs, at)
        finally:
            # On a stop too, a timeout or a kill: the gate that runs next
            # on this tree takes what went green before it.
            selected = [r for r in gate.ran
                        if over is not None and " ".join(r[0]) in over.cmds]
            self._note_greens(root, tree,
                              [r for r in gate.ran if r not in selected],
                              f"{role} r{n}")
            self._note_selected(ds, root, tree, selected, f"{role} r{n}")
        outcome = gate.outcome
        duration_s = int(time.monotonic() - t0)
        tail = _last_line(log_path)
        red = next((cmd for cmd in gate.selected
                    if gate.outcomes[cmd] == "red"), None)
        if red is not None:
            ds["gate_red"] = {"cmd": red, "log": str(log_path),
                              "copied": list(over.copied)}
            self._save_state()
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra=self._doc_gate_extra(gate) or None,
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s)"
                 + ("" if self._is_primary(root) else f" in {root.name}")
                 + " — " + self._doc_gate_ran(gate))
        return outcome != "red", log_path

    def _doc_gate_cmds(self, gate: DocGateRun, components: list[str],
                       at: dict | None) -> None:
        """The gate's commands, verb by verb over those of `components` that
        are not left out, into its log, up to the first red. `at` is
        `_run_doc_gate`'s."""
        root, log_path, over = gate.root, gate.log_path, gate.over
        with open(log_path, "w") as log_file:
            components = self._gate_leaves_out(root, components,
                                               gate.left_out, log_file)
            for verb, component in ((v, c) for v in SWEEP_VERBS
                                    for c in components):
                argv = ["kc", "project", verb, "--project", component]
                cmd = " ".join(argv)
                if cmd in gate.older:
                    log_file.write(f"$ {cmd} → not run: its red is not "
                                   f"these commits' ({gate.older[cmd]})\n")
                    gate.outcomes[cmd] = "older"
                    continue
                if at is not None:
                    log_file.flush()
                    at.update(cmd=cmd, start=_file_size(log_path))
                gate.outcomes[cmd] = self._doc_gate_cmd(
                    argv, verb, component, gate.rulings, log_file, log_path,
                    tree=gate.tree, reused=gate.reused, kept=gate.kept,
                    counts=gate.counts,
                    **({"over": over} if over is not None else {}),
                    **({"listed": True} if at is not None else {}),
                    **({} if self._is_primary(root) else {"root": root}))
                if cmd not in gate.reused and cmd not in gate.kept:
                    gate.ran.append((argv, gate.outcomes[cmd], str(log_path)))
                if gate.outcomes[cmd] == "red":
                    break

    def _doc_gate_extra(self, gate: DocGateRun) -> dict:
        """What the gate's history row has beside its outcome."""
        by = gate.selected
        return {**({} if self._is_primary(gate.root)
                   else {"repo": str(gate.root)}),
                **({"reused": gate.reused} if gate.reused else {}),
                **({"kept": gate.kept} if gate.kept else {}),
                **({"older": gate.older} if gate.older else {}),
                **({"left_out": list(gate.left_out)} if gate.left_out else {}),
                **({"test_counts": gate.counts} if gate.counts else {}),
                **({"selection": {"repo": str(gate.root.resolve()),
                                  "cmds": list(by), "by": by}} if by else {})}

    def _doc_gate_ran(self, gate: DocGateRun) -> str:
        """Each command by its outcome, then the runs whose greens stood for
        the others, then those whose results are from before a merge, then the
        apps left out: the words of the line that shows what the gate did not
        run."""
        by_outcome: dict[str, list[str]] = {}
        for argv, o, _ in gate.ran:
            by_outcome.setdefault(o, []).append(
                f"{argv[4]} {argv[2]}" + self._selected_said(argv, gate.over))
        by_run: dict[str, list[str]] = {}
        for cmd, run in gate.reused.items():
            _, _, verb, _, component = cmd.split()
            if gate.over is not None and cmd in gate.over.greens \
                    and gate.over.greens[cmd]["run"] == run:
                run += ", a selection"
            by_run.setdefault(run, []).append(f"{component} {verb}")
        return "; ".join(
            [f"{', '.join(names)} → {GATE_OUTCOME_LABELS.get(o, o)}"
             for o, names in by_outcome.items()]
            + (["not run, an earlier green standing: "
                + "; ".join(f"{', '.join(names)} ({run})"
                            for run, names in by_run.items())]
               if gate.reused else [])
            + ([self._gate_kept_said(gate.kept)] if gate.kept else [])
            + ([self._apps_left_said(gate.left_out)]
               if gate.left_out else []))

    @staticmethod
    def _selected_said(argv: list[str], over: DocSelecting | None) -> str:
        """What the closing line of a gate after the full test run says after
        the name of a command that ran: of a `test` where the gate selects, the
        paths it selected by, or why the suite ran whole; nothing of any
        other."""
        if over is None or not is_test_cmd(argv):
            return ""
        cmd = " ".join(argv)
        if (why := over.whole.get(cmd)) is not None:
            return f" (whole: {why})"
        if (by := over.cmds.get(cmd)) is None:   # waived: it never ran
            return ""
        return (f" (a selection, by {by['paths']} path(s) changed since "
                f"{by['since']})")

    def _doc_selection(self, component: str, tree: str | None, log_path: Path,
                       also: dict | None = None, root: Path | None = None
                       ) -> tuple[dict | None, str]:
        """What `component`'s `kc project test` selects by in the gate of the
        repo at `root` logged in `log_path`, on `tree`: (it, ""), or (None, why the whole
        suite runs instead). `changed` and `named` are its two files
        (`_selection_files`), the second empty: no writer names a test here.
        The paths are those that differ, in the whole repo, between `tree` and
        the tree of the suite's last full green, `tree` in the record, whose
        run is `since`; `paths` counts them. Of an app that a merge left as it
        was, what that merge brought is none of them (`_green_with_origin`).
        That green counts from the run's
        last sweep on (`_since_sweep`), as the tail takes one: a suite the
        sweep left red, or that no sweep took in, runs whole. `also` is the
        selection a red run made of the same command, whose paths join
        these."""
        repo = str(Path(root or self.repo_root).resolve())
        if component in self._held_elsewhere(Path(repo)):
            return None, "its files lie in another repo"
        if not tree:
            return None, "git could not read the tree"
        old, green = next(
            self._since_sweep(repo, component, "test",
                              self._green_rows(repo, component, "test")),
            (None, {}))
        if old is None or green.get("outcome") != "green":
            return None, "no full green of it since the full test run"
        try:
            paths = {name for name, _ in
                     every_changed_file(Path(repo), self._green_with_origin(
                         repo, component, old, green), tree)}
        except ValueError as e:
            return None, f"git could not compare it with {green['run']}'s: {e}"
        if also:
            try:
                paths |= {line for line in Path(also["changed"]).read_text(
                    errors="surrogateescape").split("\n") if line}
            except OSError as e:
                return None, f"the red run's paths could not be read: {e}"
        return {**self._selection_files(log_path, sorted(paths), (),
                                        component),
                "paths": len(paths), "since": green["run"], "tree": old}, ""

    def _selected_green(self, root: Path, component: str, own: dict,
                        tree: str | None) -> dict | None:
        """This gate's green `own` of a selection of `component`'s suite, where
        it stands on `tree`: the one it ran on. That is also so of an app that
        a merge left as it was, where the tree differs by what the merge
        brought alone."""
        if own["tree"] == tree:
            return {**own, "why": "over a selection, on the same tree"}
        repo = str(Path(root).resolve())
        return self._before_merge(root, component, tree, own) \
            if tree == self._green_with_origin(repo, component, own["tree"],
                                               own) else None

    @staticmethod
    def _red_doc_selection(ds: dict) -> dict:
        """`_run_doc_gate`'s `also` where the gate's latest run went red on a
        `test` over a selection (`gate_red`): that command's, so that the next
        run, the measurement's or the one after a fix, holds the red test
        whatever its own paths are. They can be fewer: a fix that takes a
        change back drops its paths, and the wrap-up's run without its
        commits went over the paths of both. Empty after any other run."""
        cmd = (ds.get("gate_red") or {}).get("cmd")
        selection = (ds.get("gate_selection") or {}).get(cmd)
        return {"also": {cmd: selection}} if selection else {}

    def _note_selected(self, ds: dict, root: Path, tree: str | None,
                       ran: list[tuple[list[str], str, str]],
                       run: str) -> None:
        """Keep each `test` in `ran` that went green, or ran nothing, over a
        selection on `tree` as `run`'s, in the gate's own `selected_greens`:
        a later run of this gate on that very tree takes it, as a phase
        gate's re-gate does (`_rerun_green`), and nothing else ever does. As
        `_note_greens`, only where the tree is still `tree`."""
        kept = [(" ".join(argv), outcome, log) for argv, outcome, log in ran
                if outcome in ("green", "nothing_ran")]
        if not tree or not kept or self._tree_now(root) != tree:
            return
        for cmd, outcome, log in kept:
            ds["selected_greens"][cmd] = {"tree": tree, "outcome": outcome,
                                          "run": run, "log": str(log)}
        self._save_state()

    def _doc_gate_cmd(self, argv: list[str], verb: str, component: str,
                      rulings: list[tuple[Ruling, ResolvedTarget]],
                      log_file, log_path: Path, tree: str | None = None,
                      reused: dict[str, str] | None = None,
                      kept: dict[str, str] | None = None,
                      counts: list[dict] | None = None,
                      over: DocSelecting | None = None,
                      listed: bool = False,
                      root: Path | None = None) -> str:
        """One command of the gate of the repo at `root`, the primary where
        that is None, the rulings applied: `waived`
        (not run) or `accepted` (ran red) where a ruling covers it. A red
        that is cexec's missing-tool line is `unrunnable` — logged, not red,
        so the gate goes on: nothing these commits changed can fix it. A red
        a container's kill cut short — a service kc says was OOM-killed since
        the command began, a tool container its output says cexec lost
        (`killed_containers`, AIWF-259) — and no accept ruling covers bails
        `service_oom_killed`, as the phase gate's does: no commit can fix it,
        and the memory is the operator's. One an
        earlier green of this run stands for on `tree` (`_earlier_green`,
        the tail's rule) is not run either: its outcome is that run's, and
        `reused` maps the command to the run. Where that green is from before a
        merge that left the app as it was, the outcome is `kept`, and `kept`
        maps it. A `test` that ran adds to
        `counts` what its own output counted (`_test_counts`, D7).

        Given `over`, the gate's tests select (AIWF-345): a `test` no green
        stands for, this gate's own over a selection on `tree` among them,
        runs with what `_doc_selection` gives it, or whole where that gives
        nothing, and lists its reds either way (`failed_tests_env`), as every
        `test` does where the caller has it `listed`. A red one
        has its `test-results/` copied beside the gate's log at once, since
        the measurement's runs empty it."""
        sibling = {} if root is None else {"root": root}
        root = Path(root or self.repo_root)
        if verb == "test":
            waiver = self._covering([(r, t) for r, t in rulings
                                     if r.kind == "gate"], root, component)
            if waiver is not None:
                log_file.write(f"$ {' '.join(argv)} → waived by plan.md's "
                               "`## Driver rulings` (substitute: "
                               f"{waiver.substitute_text})\n")
                self._report_ruling(waiver, "gate")
                return "waived"
        cmd = " ".join(argv)
        found = self._earlier_green(root, argv, tree, tail=True)
        if over is not None and verb != "test":
            over = None
        if found is None and over is not None and cmd not in over.also \
                and (own := over.greens.get(cmd)):
            found = self._selected_green(root, component, own, tree)
        if found is not None:
            log_file.write(f"$ {' '.join(argv)} → not run: "
                           f"{self._earlier_said(found)}\n")
            before = found.get("before") and kept is not None
            if before:
                kept[cmd] = found["run"]
            elif reused is not None:
                reused[cmd] = found["run"]
            return "kept" if before else found["outcome"]
        log_file.write(f"$ {' '.join(argv)}\n")
        given: tuple = ()
        if listed and verb == "test":
            given = (failed_tests_env(argv, log_path),)
        if over is not None:
            selection, why = self._doc_selection(component, tree, log_path,
                                                 over.also.get(cmd), root)
            if selection is None:
                over.whole[cmd] = why
                log_file.write(f"→ the whole suite: {why}\n")
            else:
                over.cmds[cmd] = selection
                self._save_state()
                log_file.write(f"→ a selection, by {selection['changed']} and "
                               f"{selection['named']}\n")
            given = (failed_tests_env(argv, log_path, None, selection),)
            results = Path(over.dirs[component]) / TEST_RESULTS_DIR
            before = tree_sigs(results)
            since_ns = time.time_ns() - int(MTIME_SLACK_S * 1_000_000_000)
        log_file.flush()
        start = _file_size(log_path)
        began = datetime.now(UTC)
        try:
            rc = self._doc_gate_exec(argv, log_file, *given, **sibling)
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout",
                details=f"gate `{' '.join(argv)}` exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        if verb == "test" and counts is not None:
            log_file.flush()
            counts.extend(_test_counts(log_path, start, _file_size(log_path),
                                       component, root.name) or ())
        outcome = kc_outcome(rc)
        if outcome == "red" and over is not None:
            dest = log_path.absolute().with_name(
                f"{log_path.stem}_{component}_{TEST_RESULTS_DIR}")
            if self._copy_test_results(f"[gate] `{cmd}`", results, dest,
                                       before, since_ns):
                over.copied.append(str(dest))
        if outcome == "red":
            log_file.flush()
            tool = unavailable_tool(log_path, start)
            if tool is not None:
                log_file.write(f"→ UNRUNNABLE: cexec tool `{tool}` is not in "
                               "this environment — unverified, not red\n")
                self.log(f"[gate] `{' '.join(argv)}` unrunnable — cexec "
                         f"tool `{tool}` is not in this environment")
                return "unrunnable"
        if outcome == "nothing_ran":
            log_file.write(f"→ nothing ran: {component} defines no {verb} "
                           "statement\n")
        if outcome == "red":
            accept = self._covering([(r, t) for r, t in rulings
                                     if r.kind == "accept" and r.verb == verb],
                                    root, component)
            if accept is not None:
                log_file.write("→ RED, accepted by plan.md's `## Driver "
                               f"rulings` ({accept.why})\n")
                self._report_ruling(accept, "gate")
                return "accepted"
        if outcome == "red":
            self._doc_gate_kill_check(argv, began, log_file, log_path, start,
                                      root)
        return outcome

    def _doc_gate_kill_check(self, argv: list[str], since: datetime,
                             log_file, log_path: Path, start: int,
                             root: Path) -> None:
        """Bail `service_oom_killed`, with no phase, where a container's kill
        cut the red gate command `argv` in `root` short — begun at `since`, its
        output in the shared gate log from byte `start` on
        (`killed_containers`, AIWF-259). kc not answering is a warning, and
        only the log is read."""
        cmd = " ".join(argv)
        log_file.flush()
        kills = killed_containers(
            since, log_path, start,
            warn=lambda why: self.log(
                f"warning: the red `{cmd}` not checked for a "
                f"service killed for memory — {why}"))
        if not kills:
            return
        log_file.write(f"→ {killed_label(kills)} — the environment's, not "
                       "the commits': the run stops for the operator\n")
        log_file.flush()
        self.log(f"{_join([kill_text(k) for k in kills])} while "
                 f"`{cmd}` ran — the environment's, not the commits': the run "
                 "stops for the operator")
        raise oom_killed_bailout(
            None, kills, f"`{cmd}`"
            + ("" if self._is_primary(root) else f" in {root}"), log_path,
            self.repo_root)

    def _doc_gate_exec(self, argv: list[str], log_file,
                       env: dict[str, str] | None = None,
                       root: Path | None = None) -> int:
        """One command of that gate, in the repo at `root`, the invoking one
        where it is None, `env` over the driver's own where the gate lists its
        reds — the seam its tests replace."""
        return self._gate_exec(argv, root or self.repo_root, log_file, env)
