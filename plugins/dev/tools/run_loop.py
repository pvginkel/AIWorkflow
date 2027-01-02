#!/usr/bin/env python3
"""Run loop — drives a slice's phased plan through the dev loop.

The Markdown plan is the queue; this driver is its bookkeeper (see
${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md — the canonical contract). The plan
(<slice>/plan.md) holds phases as `### P<id> — <title>` headings, each opening
with a `Target:` line naming a `kc project list` component, a sibling repo, or
a GitHub repo the driver clones into the scratch root (`github:<owner>/<repo>`).
Document order is authoritative; ids are labels.

This file is the command, with its dry run, and the class it starts, `RunLoop`,
which is made of the classes it inherits. Each of those stands in a module of
its own, `run_<subject>.py`, whose docstring says what is in it: run_course.py
has the steps in their order. No module imports this one (loop_errors.py says
why).

All driver and session output goes to <slice>/log.txt (tail -f to watch);
stdout carries the log-file line plus one terse timestamped line per major
transition (each job start, each phase merged, the close-out summary) so a
watching caller can follow progress cheaply; -v/--verbose echoes the full
log there too.

`run --detach` takes the driver out of the launching shell. The parent returns
once the driver holds run.lock and is past its refusals (a refusal comes back
as the parent's own exit 2, with the message), printing the driver's pid and
the `wait` command that follows it; from then on the driver's stdout is gone
and its stderr goes to log.txt. `wait` blocks while the driver runs, for at
most --for seconds, and prints a signal — running, ended with its exit, or
gone; `stop` SIGINTs the driver, the same as Ctrl-C on an attached run;
`status` prints the state, the driver and whether it runs. detached_run.py has
all three.

`--spec-push` is the brief's grant, for this launch alone, to push the spec
repo (run_spec_push.py); `--ask-push` holds back a push that deploys until the
operator agrees to it (push_ask.py).

`fixes` is the run's continuation's: once the close-out is answered and the
continuation has marked the rulings that are a `fix now` (`close_out.py
fix-now`), it makes, delivers and records them (run_fixes.py). It takes
run.lock and records its exit as `run` does, so `wait`, `status` and `stop`
work on it. It exits 0 whatever became of the fixes, 130 interrupted, 7 halted,
2 or 3 refused at the start, and 3 or 4 where it stopped, bailout.json the
reason. The same command takes it up again, `--go-on` or `--leave-out` carrying
the operator's answer where it is one of those two.

`progress` is the continuation's too: it publishes the close-out's own step to
Pilot, beside the one of a fixes pass (step_lists.py).

Usage:
    run_loop.py run <slice-dir> [--resume] [--detach] [--step ID] [--spec-push]
                    [--ask-push [REPO ...] | --no-ask-push] [--verbose]
                    [--dry-run]
    run_loop.py fixes <slice-dir> [--detach] [--spec-push] [--verbose]
                      [--ask-push [REPO ...] | --no-ask-push]
                      [--go-on WORDS | --leave-out WORDS]
    run_loop.py progress <slice-dir> --close-out start|done|pending|active
    run_loop.py wait <slice-dir> [--for SECONDS]
    run_loop.py stop <slice-dir>
    run_loop.py status <slice-dir>

Exit codes of run: 0 slice complete · 3 bailed on an error (bailout.json
written) · 4 bailed with an operator question (bailout.json written) ·
7 halted: Pilot's halt file (HALT_FILE) was present at a safe point, or a
usage limit other than the session limit ended a session (state.json
current, the stop in `halts`; --resume carries on once the file is gone or
the limit has reset), or the file was present at the start (nothing ran) ·
2 usage/precondition error ·
130 interrupted · 1 unexpected error.
`run --detach` exits 0 once the driver started, else with its refusal's code.

Exit codes of wait, its own and not the run's: 0 the run ended (its code is
in the output) · 5 still running at --for · 6 the driver is gone and left no
exit record · 2 no run to wait on, or a --for under `wait_floor` on a live
one. Of stop: 0 stopped · 1 no driver running, or still running after the
wait · 2 the driver is on another host. Of progress: 0, whatever Pilot
answered · 2 no slice dir or state.json, or a driver holding run.lock.
"""

import argparse
import contextlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import debrief  # noqa: E402
import delivery_checks  # noqa: E402
import delivery_order  # noqa: E402
import fixes_delivery  # noqa: E402
import held_elsewhere  # noqa: E402
import kc_environment  # noqa: E402
import loop_git  # noqa: E402
import pilot_steps  # noqa: E402
import project_config  # noqa: E402
import refactor_check  # noqa: E402
import run_tail  # noqa: E402
import step_lists  # noqa: E402
from close_out_store import prerun_actions, report_path  # noqa: E402
from close_out_text import _join  # noqa: E402
from detached_run import (  # noqa: E402
    WAIT_FOR_HELP,
    _ended_lines,
    _wait_relaunch,
    cmd_status,
    cmd_stop,
    fixes_lines,
    run_detached,
    wait_on_driver,
)
from gate_commands import REPO_GATE_ARGV, ResolvedTarget  # noqa: E402
from loop_basics import _read_json  # noqa: E402
from loop_errors import Bailout  # noqa: E402
from loop_git import spec_root_for  # noqa: E402
from loop_halts import EXIT_HALTED, halted_said  # noqa: E402
from loop_locks import DevLock, SliceLock  # noqa: E402
from plan_phases import (  # noqa: E402
    Phase,
    creation_claim,
    is_repo_path,
    manifest_claimer,
    parse_plan,
    slice_tree_paths,
    slice_tree_problem,
)
from plan_rulings import parse_push_holds, parse_rulings  # noqa: E402
from plugin_install import TOOLS_DIR, newest_copy, plugin_version  # noqa: E402
from run_acceptance import RunAcceptance  # noqa: E402
from run_appended_phases import RunAppendedPhases  # noqa: E402
from run_branch import RunBranch  # noqa: E402
from run_course import RunCourse  # noqa: E402
from run_criteria import RunCriteria  # noqa: E402
from run_delivery import RunDelivery  # noqa: E402
from run_delivery_measurement import RunDeliveryMeasurement  # noqa: E402
from run_delivery_reds import RunDeliveryReds  # noqa: E402
from run_diff_sections import RunDiffSections  # noqa: E402
from run_diffs import RunDiffs  # noqa: E402
from run_dispatch import RunDispatch  # noqa: E402
from run_doc_diffs import RunDocDiffs  # noqa: E402
from run_doc_gate import RunDocGate  # noqa: E402
from run_doc_origin import RunDocOrigin  # noqa: E402
from run_docs import RunDocs  # noqa: E402
from run_docs_landing import RunDocsLanding  # noqa: E402
from run_extra_apps import RunExtraApps  # noqa: E402
from run_fix_phases import RunFixPhases  # noqa: E402
from run_fixes import RunFixes  # noqa: E402
from run_fixes_record import RunFixesRecord  # noqa: E402
from run_fixes_repos import RunFixesRepos  # noqa: E402
from run_fixes_session import RunFixesSession  # noqa: E402
from run_gate import RunGate  # noqa: E402
from run_gate_command import RunGateCommand  # noqa: E402
from run_gate_fixer import RunGateFixer  # noqa: E402
from run_gate_scope import RunGateScope  # noqa: E402
from run_github import RunGithub  # noqa: E402
from run_greens import RunGreens  # noqa: E402
from run_handover import RunHandover  # noqa: E402
from run_landed import RunLanded  # noqa: E402
from run_left_out import RunLeftOut  # noqa: E402
from run_measurement import RunMeasurement  # noqa: E402
from run_merge import RunMerge  # noqa: E402
from run_needs import RunNeeds  # noqa: E402
from run_on_base import RunOnBase  # noqa: E402
from run_origin import RunOrigin  # noqa: E402
from run_phase import RunPhase  # noqa: E402
from run_plan import RunPlan  # noqa: E402
from run_progress import RunProgress  # noqa: E402
from run_project import RunProject  # noqa: E402
from run_push_check import RunPushCheck  # noqa: E402
from run_push_origin import RunPushOrigin  # noqa: E402
from run_reattach import RunReattach  # noqa: E402
from run_rebase_gate import RunRebaseGate  # noqa: E402
from run_records import RunRecords  # noqa: E402
from run_red_gate import RunRedGate  # noqa: E402
from run_refactoring import RunRefactoring  # noqa: E402
from run_report import RunReport  # noqa: E402
from run_repos import RunRepos  # noqa: E402
from run_review_diffs import RunReviewDiffs  # noqa: E402
from run_review_question import RunReviewQuestion  # noqa: E402
from run_rulings import RunRulings  # noqa: E402
from run_sessions import RunSessions  # noqa: E402
from run_slice_review import RunSliceReview  # noqa: E402
from run_spec_push import RunSpecPush  # noqa: E402
from run_start import RunStart  # noqa: E402
from run_state import RunState  # noqa: E402
from run_stops import RunStops  # noqa: E402
from run_sweep import RunSweep  # noqa: E402
from run_sweep_apps import RunSweepApps  # noqa: E402
from run_sweep_command import RunSweepCommand  # noqa: E402
from run_sweep_course import RunSweepCourse  # noqa: E402
from run_sweep_fixer import RunSweepFixer  # noqa: E402
from run_sweep_merge import RunSweepMerge  # noqa: E402
from run_sweep_owed import RunSweepOwed  # noqa: E402
from run_sweep_rerun import RunSweepRerun  # noqa: E402
from run_sweep_rows import RunSweepRows  # noqa: E402
from run_take_back import RunTakeBack  # noqa: E402
from run_targets import RunTargets  # noqa: E402
from run_worktrees import RunWorktrees  # noqa: E402
from run_wrap_up import RunWrapUp  # noqa: E402
from run_wrap_up_gate import RunWrapUpGate  # noqa: E402
from run_wrap_up_left_out import RunWrapUpLeftOut  # noqa: E402
from run_wrap_up_red import RunWrapUpRed  # noqa: E402
from run_wrap_up_session import RunWrapUpSession  # noqa: E402
from spec_repo_push import SPEC_PUSH_HELP  # noqa: E402
from step_lists import (  # noqa: E402
    PROGRESS_START,
    fixes_launch_steps,
    publish_as_it_stood,
    publish_pending_first,
)

# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

class RunLoop(RunState, RunRepos, RunOrigin, RunRulings, RunExtraApps, RunPlan, RunTargets,
              RunNeeds, RunProgress, RunSessions, RunReattach, RunGate, RunGateScope,
              RunGateCommand, RunGreens, RunDiffs, RunPhase, RunDispatch, RunHandover, RunBranch,
              RunLanded, RunWorktrees, RunMerge, RunRedGate, RunMeasurement, RunOnBase,
              RunGateFixer, RunRefactoring, RunSliceReview, RunReviewDiffs, RunFixPhases,
              RunReviewQuestion, RunAppendedPhases, RunReport, RunSweep, RunSweepApps,
              RunLeftOut, RunSweepMerge, RunSweepOwed, RunSweepCourse, RunSweepCommand,
              RunSweepRerun, RunSweepRows, RunSweepFixer, RunDeliveryReds,
              RunDeliveryMeasurement, RunDelivery, RunPushOrigin, RunRebaseGate, RunAcceptance,
              RunCriteria, RunPushCheck, RunGithub, RunDocs, RunDocsLanding, RunDocDiffs,
              RunDocOrigin, RunDiffSections, RunDocGate, RunWrapUp, RunWrapUpSession, RunWrapUpGate,
              RunWrapUpRed, RunWrapUpLeftOut, RunTakeBack, RunFixes, RunFixesRepos, RunFixesSession,
              RunFixesRecord, RunProject, RunSpecPush, RunStart, RunCourse, RunStops):
    def __init__(self, slice_dir: Path, resume: bool, verbose: bool = False,
                 step: str | None = None, spec_push: bool = False,
                 ask_push: list[str] | bool | None = None):
        self.slice_dir = slice_dir.resolve()
        # `--ask-push`: no grant for a push that deploys, but for these repos;
        # False for `--no-ask-push` (push_ask.py).
        self.ask_push = ask_push
        # `--spec-push`: the brief's grant of the spec repo's push. This
        # launch's alone, never state — a resume without it has no grant.
        self.spec_push = spec_push
        # A dry run's loop pushes nothing, whatever else it calls.
        self.dry_run = False
        # Whether the log has said once that the version guard let a
        # --plugin-dir run's checkout pass (assert_plugin_current).
        self._checkout_logged = False
        self.slice_name = self.slice_dir.name
        self.slice_num = self.slice_name.split("_")[0]
        self.plan_path = self.slice_dir / "plan.md"
        self.verification_path = self.slice_dir / "verification.json"
        self.report_path = report_path(self.slice_dir)
        self.state_path = self.slice_dir / "state.json"
        self.debrief_path = self.slice_dir / debrief.RUN_FILE
        self.log_path = self.slice_dir / "log.txt"
        self.resume = resume
        self.verbose = verbose
        # The plan task the run serves, from the brief (`--step`): every
        # document the run renders carries it, the close-out among them.
        self.step = (step or "").strip() or None
        self.state: dict = {}
        self._log_file = None
        self._reattach: dict | None = None
        # (phase, gate-fix round) of a test-fixer a crash interrupted, whose
        # leftovers the resume sets aside under its name (`_set_aside`)
        self._dead_fixer: tuple[str, int] | None = None
        self.repo_root = loop_git._git_toplevel()
        self._spec_root: Path | None = None
        self._cfg: project_config.ProjectConfig | None = None
        self._devlock: DevLock | None = None
        # The repos kc marks shared (`_shared_dirs`): None until first asked.
        self._shared: set[Path] | None = None
        self._slice_lock = SliceLock(self.slice_dir / "run.lock")
        # Called once the run is past its refusals (`_start_run`) — the detached
        # driver's word to the parent that it has started.
        self.on_start = None
        # Set once state.json is this run's: from then on every exit goes on
        # record in it (`_record_exit`).
        self._owns_state = False
        # The list of state.json the driver's steps are kept in: the run's
        # `progress`, or in the fixes pass the close-out continuation's
        # (CLOSE_OUT_STEPS) — what `_progress`, a session's conversation and
        # a debrief entry's step read.
        self._steps_key = "progress"
        # name → effective cwd, from `kc project list --output=json`; loaded
        # in run() (both fresh and resume need it before any dispatch).
        self.project_dirs: dict[str, Path] = {}
        # The sibling repos' components (_sibling_owners): None until a
        # Target misses project_dirs, and again whenever project_dirs is
        # re-read.
        self._sibling_owners: dict[str, list[Path]] | None = None
        self._siblings_listed: list[str] = []
        self._siblings_unlisted: list[str] = []
        # (sibling repo, component) → its cwd, beside `_sibling_owners`.
        self._sibling_dirs: dict[tuple[str, str], Path] = {}
        # repo → its manifest as last read, and the components of it whose
        # files lie outside the repo (`_held_elsewhere`); and (repo,
        # component, verb) → what the repo that holds them stood on when a
        # gate last asked for a green of it (`_green_elsewhere`).
        self._elsewhere: dict[str, tuple[bytes, dict[str, Path]]] = {}
        self._looked_on: dict[tuple[str, str, str],
                              tuple[str, str] | None] = {}
        # (repo, the commit an app last ran on, that of the merge it was left
        # as it was over, a tree of a green of it) → that tree with what origin
        # brought between the two (`_green_with_origin`), which a gate asks for
        # every command.
        self._laid_on: dict[tuple[str, str, str, str], str] = {}
        # phase id → the merge base `_merge_base` last answered for it, so a
        # move between two reads is logged; this run's alone, never state.
        self._merge_bases: dict[str, str] = {}
        # repo → (origin's commit, the base's) that `_take_test_origin` left
        # apart, so that the wait for the lease does
        # not try the same two again; this run's alone, as a resume may
        # follow what the operator put right.
        self._origin_refused: dict[str, tuple[str, str]] = {}
        # repo → the tree this driver last ran `kc project setup` on there
        # (`_setup_repos`). Never state: over a stop another run, or a person,
        # may have set the same checkout up on another tree.
        self._set_up: dict[Path, str | None] = {}
        # The repos the fixes pass delivers, {root: its record in `fixes`},
        # while it does (fixes_delivery.py): what the run touched is then these
        # alone. And the operator's answer its command carries, if any.
        self._pass_repos: dict[str, dict] | None = None
        self.fixes_answer: tuple[str, str] | None = None
        # Whether what came in over the last stop was seen to (over_a_stop.py),
        # so that how this driver leaves the repos is its own to say.
        self._looked = False
        # The slice's run records (`RunRecords`), opened at the first write;
        # and the plugin this process runs, which every history row names.
        self._records: RunRecords | None = None
        self._plugin_version = plugin_version()
        # The phase gate running now: each `kc project test` it ran → what
        # its own output counted (`_gate_cmd_outcome`, D7); each red one →
        # the folders its suites' `test-results/` were copied into
        # (AIWF-238); and the components' directories those are read from,
        # listed at its first `kc project test` (`_gate_test_dirs`).
        self._gate_counts: dict[str, list[dict]] = {}
        # and the tests each red one's summary names, for its measurement
        self._gate_named: dict[str, set[str]] = {}
        self._gate_kept: dict[str, list[str]] = {}
        self._gate_dirs: dict[str, Path] | None = None


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

SCRIPT = Path(__file__).resolve()


def cmd_fixes(args) -> None:
    """`fixes`: the fixes pass on a slice folder whose run is over."""
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    loop = RunLoop(slice_dir, resume=True, verbose=args.verbose,
                   spec_push=bool(args.spec_push),
                   ask_push=getattr(args, "ask_push", None))
    # an option given with no words is the answer all the same
    loop.fixes_answer = next(
        ((what, words) for what, words in (
            (fixes_delivery.GO_ON, args.go_on),
            (fixes_delivery.LEAVE_OUT, args.leave_out))
         if words is not None), None)
    print(f"run loop log: {loop.log_path}", flush=True)
    if args.detach:
        # Read before the pass is spawned: the continuation's list as it
        # stood, `fixes` listed pending where it holds none (D2).
        before = _read_json(loop.state_path)
        run_detached(loop, slice_dir, method="fixes",
                     first=lambda: publish_as_it_stood(
                         fixes_launch_steps(before), loop.log_path,
                         loop.repo_root))
        return
    loop.fixes()


def cmd_run(args) -> None:
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    if args.detach and args.dry_run:
        print("Error: --detach and --dry-run do not combine — a dry run "
              "dispatches nothing and is over in seconds.", file=sys.stderr)
        sys.exit(2)
    loop = RunLoop(slice_dir, resume=args.resume, verbose=args.verbose,
                   step=getattr(args, "step", None),
                   spec_push=bool(getattr(args, "spec_push", False)),
                   ask_push=getattr(args, "ask_push", None))
    if args.dry_run:
        cmd_dry_run(loop)
        return
    print(f"run loop log: {loop.log_path}", flush=True)
    if args.detach:
        # A fresh run's steps go to Pilot all pending before any of them is
        # published begun (AIWF-200); a resume's as they stood before the
        # driver went on, read now, before it is spawned.
        before = _read_json(loop.state_path) if args.resume else None
        held = steps_as_they_stood(loop, before)

        def first() -> None:
            if args.resume:
                publish_as_it_stood(held, loop.log_path, loop.repo_root)
            else:
                publish_pending_first(loop.state_path, loop.log_path,
                                      loop.repo_root)

        run_detached(loop, Path(args.slice_dir), first=first)
        return
    loop.run()


def steps_as_they_stood(loop: RunLoop, state) -> list | None:
    """A resume's `progress` before its driver is spawned, as the launcher
    publishes it: of a run still in its coding phases with the steps after
    them that the driver is about to list (`run_tail.ahead`), so that those
    stand on the work item's first list too. A configuration that does not
    read is the driver's to refuse."""
    if not isinstance(state, dict):
        return None
    with contextlib.suppress(project_config.ConfigError):
        steps = run_tail.ahead(
            state, project_config.load(loop.repo_root).doc_phase)
        if steps is not None:
            return steps
    return state.get("progress")


def _wait_ended(record: dict, slice_dir: Path) -> list[str]:
    """`wait`'s lines for an exit on record: the run's (`_ended_lines`), or
    the fixes pass's — its exit, then where a halt stopped it, at exit 0 a
    line per entry it took (`fixes_lines`), or at a stop (exit 3 or 4 with a
    bailout.json) the run's lines for one, and the pass's own command as the
    relaunch, the same `_wait_relaunch` names for a gone pass."""
    code = record.get("code")
    if record.get("pass") != "fixes":
        return _ended_lines(code, slice_dir)
    lines = [f"ended: exit {code}"]
    state = _read_json(slice_dir / "state.json") or {}
    bail_path = slice_dir / "bailout.json"
    if code == EXIT_HALTED:
        halts = state.get("halts") or []
        lines.append(f"halted: {halted_said(halts[-1] if halts else {})}")
    elif code == 0:
        lines += fixes_lines(state.get("fixes"))
    elif code in (3, 4) and bail_path.is_file():
        lines = [*_ended_lines(code, slice_dir),
                 f"next: python3 {newest_copy(SCRIPT)} fixes "
                 f"{os.path.abspath(slice_dir)} --detach"]
    return lines


def cmd_wait(args) -> None:
    """Block until the run ends or `--for` seconds pass, then say which, and
    nothing a session must read: `running` and the step the run is in, with
    the wait to re-arm, `ended: exit <n>` with what the exit leaves, or
    `gone` with the relaunch. A fixes pass is waited on the same way."""
    wait_on_driver(Path(args.slice_dir), "state.json", "run.lock", "log.txt",
                   args.for_seconds, SCRIPT, _wait_relaunch, _wait_ended)


def code_repos_for(spec_root: Path) -> list[Path]:
    """The code repos a spec repo serves: the git checkouts beside it that
    carry a kc manifest and whose `.aiworkflowrc` names it as `spec_repo`.
    A repo whose config does not load is not one — preflight would refuse
    to drive it anyway."""
    spec = spec_root.resolve()
    found = []
    for d in sorted(spec.parent.iterdir()):
        if not d.is_dir() or d.resolve() == spec \
                or not (d / ".git").exists() \
                or not (d / ".kubecoder" / "project.yaml").is_file():
            continue
        try:
            cfg = project_config.load(d)
        except project_config.ConfigError:
            continue
        if cfg.spec_repo is not None and cfg.spec_repo.resolve() == spec:
            found.append(d)
    return found


def _dry_run_code_repo(loop: RunLoop) -> None:
    """Re-root a dry run started outside the code repo — typically in the
    spec repo, where /dev:plan-slice leaves its session — on the code repo
    the slice belongs to, so its Targets resolve where the run will resolve
    them. Only the dry run does this: a run is started from the code repo,
    and preflight holds it to that. Where no code repo names the slice's
    spec repo, or several do, the dry run stops with that one instruction
    rather than reporting every component Target of a valid plan as a
    problem."""
    here = loop.repo_root
    if (here / ".kubecoder" / "project.yaml").is_file():
        return
    spec_root = spec_root_for(loop.slice_dir)
    found = code_repos_for(spec_root) if spec_root is not None else []
    if len(found) == 1:
        loop.reroot(found[0])
        print(f"targets resolve in {found[0]}: {here} holds no "
              f".kubecoder/project.yaml, and {found[0].name} is the one code "
              f"repo whose .aiworkflowrc names {spec_root} as spec_repo")
        return
    if found:
        why = (f"{len(found)} code repos name {spec_root} as their spec_repo "
               "(" + ", ".join(str(d) for d in found) + ")")
    elif spec_root is not None:
        why = (f"no code repo beside {spec_root} (a checkout with a kc "
               "manifest) names it as spec_repo in its .aiworkflowrc")
    else:
        why = f"{loop.slice_dir} is not inside a spec repo's slices/ tree"
    print(f"Error: {here} holds no .kubecoder/project.yaml, and {why} — run "
          "from the code repo that holds .kubecoder/project.yaml",
          file=sys.stderr)
    sys.exit(2)


def _dry_run_target(loop: RunLoop, target: ResolvedTarget,
                    claimer: Phase | None = None) -> tuple[str, bool]:
    """(the line a dry run prints under a phase the run will dispatch: its
    Target as resolved, its root and the gate it runs; whether that Target
    is the spec repo). The phase is a pending one of the plan, or one the
    Refactoring will append (`_dry_run_split`); `claimer` is the phase whose
    `Creates:` gives a repo with no manifest its gate."""
    if target.gate_argv:
        gate = " ".join(target.gate_argv)
    elif claimer is not None:
        gate = (f"{' '.join(REPO_GATE_ARGV)} (gated once "
                f"P{claimer.id} adds the manifest)")
    else:
        gate = None
    if loop._is_root(target):
        whose = ("the root app's other components'"
                 if loop._apps_of(target).several
                 else "every other component's")
        gate += f" (else {whose} own when it runs nothing)"
    try:
        on_spec = loop._is_spec_root(target.git_root)
    except Bailout:   # a slice folder git cannot place
        on_spec = False
    if on_spec:
        check = (f"python3 {TOOLS_DIR / 'spec_check.py'} --base "
                 "<the phase's base> <its worktree>")
        gate = f"{check}, then {gate}" if gate else check
    gate = gate or "(no deterministic gate)"
    return (f"        target={target.name} [{target.kind}]  "
            f"root={target.git_root}  gate: {gate}"), on_spec


def _dry_run_split(loop: RunLoop, errors: list[str]) -> None:
    """A plan with no phases, as the run's Refactoring will plan it: the
    refactor check's count (`_start_count`, preflight's), and a phase per
    Target holding a finding (`_split_targets`), with the title the step
    gives it and the Target line a pending phase gets. Its id is the run's
    to give, so the line names it `split`. Nothing found, or a count or a
    grouping that cannot be made, goes in `errors`: preflight refuses that
    run."""
    try:
        findings, failed = loop._start_count()
        if failed is not None:
            errors.append("no phases, and the refactor check could not "
                          "count: " + failed.replace("\n", "\n    "))
            return
        if not findings:
            errors.append("no phases, and the refactor check finds nothing "
                          "for the refactoring to plan")
            return
        groups = loop._split_targets(findings)
    except Bailout as bail:
        errors.append("no phases, and the refactoring cannot plan: "
                      + bail.details.replace("\n", "\n    "))
        return
    for name, mine in groups.items():
        line = f"  split  {refactor_check.phase_title(name, mine)}"
        try:
            where, _ = _dry_run_target(loop, loop._resolve_target(name))
        except ValueError as e:
            errors.append(f"split phase in {name}: {e}")
            print(f"{line}\n        target=INVALID")
            continue
        print(f"{line}\n{where}")


def _dry_run_phases(loop: RunLoop, phases: list[Phase],
                    errors: list[str]) -> list[Path]:
    """Each phase of the plan on a line, a pending one with its target as
    resolved under it, and what is wrong with one in `errors`. The repos that
    the pending ones target."""
    # Each pending phase's resolved repo root, filled in document order — so
    # every pending phase at or before the one being printed is in it when
    # `manifest_claimer` looks, and nothing resolves (or clones) twice.
    roots: dict[str, Path | None] = {}
    for index, phase in enumerate(phases):
        line = f"  P{phase.id}  {'DONE ' if phase.done else ''}{phase.title}"
        if phase.done:
            print(line)
            continue
        roots[phase.target or ""] = None
        clash = loop._creates_clash(phases, index)
        if clash is not None:
            errors.append(f"phase P{phase.id}: "
                          + loop._clash_problem(phase, *clash))
            print(f"{line}\n        target=INVALID")
            continue
        try:
            _dry_run_phase(loop, phases, index, line, roots, errors)
        except ValueError as e:
            # A name the plan says a phase still has to create is not a bad
            # Target — the dry run reads the plan before anything has run, so
            # `kc project list` cannot know it yet. Resolution stays strict
            # (no root, no gate to print); the note says who creates it.
            creator, false_claim = (
                (None, None) if isinstance(e, held_elsewhere.FilesElsewhere)
                else creation_claim(phases, index))
            if creator is not None:
                print(f"{line}\n        target={phase.target} [project]  "
                      f"(created by P{creator.id})")
                continue
            errors.append(f"phase P{phase.id}: {false_claim or e}")
            print(f"{line}\n        target=INVALID")
    return [root for root in roots.values() if root is not None]


def _dry_run_phase(loop: RunLoop, phases: list[Phase], index: int, line: str,
                   roots: dict[str, Path | None], errors: list[str]) -> None:
    """The pending phase at `index`, printed as `line` with its target, whose
    repo goes in `roots`. A ValueError where the target resolves to none."""
    phase = phases[index]
    target = loop._resolve_target(phase.target or "")
    roots[phase.target or ""] = target.git_root
    claimer = None
    if target.gate_argv is None and is_repo_path(target.name):
        claimer = manifest_claimer(phases, index, roots.get)
    where, on_spec = _dry_run_target(loop, target, claimer)
    print(f"{line}\n{where}")
    problem = loop._github_gate_problem(target, claimed=claimer is not None)
    if problem:
        errors.append(f"phase P{phase.id}: {problem}")
    # The dry run's alone: the merge takes such a change back out
    # (`_revert_slice_tree`), so a run need not refuse the phase.
    paths = slice_tree_paths(phase, loop.spec_root.name) if on_spec else []
    if paths:
        errors.append(f"phase P{phase.id}: {slice_tree_problem(paths)}")


def _dry_run_holds(loop: RunLoop, errors: list[str]) -> None:
    """The repos the plan holds back from the push."""
    holds, hold_errors = parse_push_holds(loop.plan_path.read_text())
    errors.extend(hold_errors)
    for target, why in holds:
        try:
            root = loop._resolve_target(target, held=True).git_root
            print(f"  hold  {target}  root={root}  not pushed: {why}")
        except ValueError as e:
            errors.append(f"push hold `{target}`: {e}")
            print(f"  hold  {target}  INVALID")


def _dry_run_extra_apps(loop: RunLoop, errors: list[str]) -> None:
    """The apps that the plan has the full test run take in too."""
    extra, app_errors = loop._extra_apps(loop.plan_path.read_text())
    errors.extend(app_errors)
    for each in extra:
        print(f"  app  {each.named}  root={each.root}  runs too: {each.why}")


def _dry_run_pushes(loop: RunLoop, targeted: list[Path],
                    errors: list[str]) -> None:
    """The plan's push order, and which of the repos its phases target go out
    with no check read."""
    text = loop.plan_path.read_text()
    order = delivery_order.read_order(loop, text)
    for n, root in enumerate(order.roots, 1):
        print(f"  push {n}  root={root}")
    if order.by_hand:
        print(f"  delivered by hand, by the acceptance session: "
              f"{order.by_hand}")
    # Said, and no plan problem: what checks a repo is the project's to name.
    for root, why in delivery_checks.unread(loop, targeted).items():
        print(f"  unchecked  root={root}  {why}: its push goes out with no "
              "check read")
    errors.extend(delivery_order.order_problems(loop, text, targeted))


def _dry_run_prerun(loop: RunLoop) -> None:
    """The open actions of the close-out report that are owed before the
    run."""
    # Reported, not a plan problem: a born-planned slice has no report, and
    # the dry run's verdict is on the plan alone.
    for action in prerun_actions(loop.slice_dir):
        if action["struck"]:
            continue
        check = f" (check: {action['check']})" if action["check"] else ""
        print(f"  pre-run  {action['id']}  open — a real run evaluates it "
              f"before it starts{check}: {action['headline']}")


def _dry_run_rulings(loop: RunLoop, errors: list[str]) -> None:
    """The plan's driver rulings, each as a run takes it."""
    rulings, ruling_errors = parse_rulings(loop.plan_path.read_text())
    errors.extend(ruling_errors)
    for ruling in rulings:
        if ruling.kind == "proceed":
            print(f"  ruling  {ruling.key}  the slice goes on with slice "
                  f"review {ruling.review}'s findings where that review "
                  f"would ask: {ruling.why}")
            continue
        if ruling.kind == "rewrite":
            print(f"  ruling  {ruling.key}  {_join(list(ruling.findings))} "
                  f"of slice review {ruling.review} taken out of the "
                  f"history: {ruling.why}")
            continue
        detail = {"gate": f"gate waived, substitute: {ruling.substitute_text}",
                  "accept": f"red {ruling.verb} accepted",
                  "prd": "prd authorized"}[ruling.kind]
        try:
            root = loop._ruled_target(ruling.target).git_root
            print(f"  ruling  {ruling.key}  root={root}  {detail}: "
                  f"{ruling.why}")
        except ValueError as e:
            errors.append(f"driver ruling `{ruling.key}`: {e}")
            print(f"  ruling  {ruling.key}  INVALID: {e}")


def cmd_dry_run(loop: RunLoop) -> None:
    """Parse the plan and resolve every target — no sessions, no branches,
    no push. Exit 0 when the plan is drivable, 2 with the problems
    otherwise. A plan with no phases lists the phases Refactoring will
    append instead (`_dry_run_split`)."""
    loop.dry_run = True
    if not loop.plan_path.is_file():
        print(f"Error: {loop.plan_path} does not exist.", file=sys.stderr)
        sys.exit(2)
    # A dry run keeps no log of its own: what resolution logs (a sibling kc
    # could not list) is a warning here, and never lands in log.txt; one
    # worded as a warning already keeps its one prefix.
    loop.log = lambda msg: print(f"warning: {msg.removeprefix('warning: ')}",
                                 file=sys.stderr)
    _dry_run_code_repo(loop)
    phases, errors = parse_plan(loop.plan_path.read_text())
    try:
        loop.project_dirs = kc_environment.load_project_dirs(loop.repo_root)
    except Bailout as e:
        print(f"warning: {e.details} — component targets unvalidated",
              file=sys.stderr)
    print(f"slice {loop.slice_name}: {len(phases)} phase(s)")
    targeted = _dry_run_phases(loop, phases, errors)
    # A plan that does not parse is no plan of Refactoring's: its
    # problems are the dry run's verdict.
    if not phases and not errors:
        _dry_run_split(loop, errors)
    _dry_run_holds(loop, errors)
    _dry_run_extra_apps(loop, errors)
    _dry_run_pushes(loop, targeted, errors)
    _dry_run_prerun(loop)
    _dry_run_rulings(loop, errors)
    for missing in (loop._missing_tools(), loop._missing_services()):
        if missing:
            errors.append(missing.replace("\n", "\n    "))
    if errors:
        print("\nplan problems:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(2)


def _ask_push_options(parser: argparse.ArgumentParser) -> None:
    """What a launch of a run or of its fixes pass says of the grant for a push
    that deploys (push_ask.py)."""
    granted = parser.add_mutually_exclusive_group()
    granted.add_argument("--ask-push", metavar="REPO", nargs="*", default=None,
                         help="the brief's grants hold back a push that deploys: "
                              "the driver pushes these repos, the ones the "
                              "operator agreed to, each named as a phase names "
                              "its Target, and stops before the first push of "
                              "any other; kept for the launches after it that "
                              "do not give it")
    granted.add_argument("--no-ask-push", dest="ask_push",
                         action="store_const", const=False,
                         help="the brief's grants pre-approve a push that "
                              "deploys by now: lifts an earlier --ask-push")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run (or resume) a slice")
    run_p.add_argument("slice_dir", help="path to slices/NNN_slug/")
    run_p.add_argument("--resume", action="store_true",
                       help="continue from state.json")
    run_p.add_argument("-v", "--verbose", action="store_true",
                       help="echo the log to stdout as well as log.txt")
    run_p.add_argument("--dry-run", action="store_true",
                       help="parse the plan, resolve targets, and exit")
    run_p.add_argument("--detach", action="store_true",
                       help="run the driver in its own session, outliving "
                            "this shell; exits once it started and prints "
                            "the `wait` command to follow it with")
    run_p.add_argument("--step", metavar="ID",
                       help="the plan task the run serves, from Pilot's brief: "
                            "every document the run renders carries it as "
                            "`step`; kept for the resumes that do not give it")
    run_p.add_argument("--spec-push", action="store_true",
                       help=SPEC_PUSH_HELP)
    _ask_push_options(run_p)
    run_p.set_defaults(func=cmd_run)

    fixes_p = sub.add_parser(
        "fixes", help="the fixes pass, once the close-out is answered: the "
                      "wrap-up makes what the continuation marked fix now "
                      "(close_out.py fix-now) on branches of its own, gated "
                      "once over the stack, pushed, their builds and rollouts "
                      "followed, and recorded; exit 0 whatever became of the "
                      "fixes (state.json's `fixes`, `wait`'s end lines), 130 "
                      "interrupted, 7 halted, 2 or 3 refused at the start, 3 "
                      "an error and 4 a question it stopped on, each with "
                      "bailout.json: the same command takes it up again")
    fixes_p.add_argument("slice_dir", help="path to the slice folder, "
                                           "slices/completed/ included")
    fixes_p.add_argument("-v", "--verbose", action="store_true",
                         help="echo the log to stdout as well as log.txt")
    fixes_p.add_argument("--detach", action="store_true",
                         help="run the pass in its own session, outliving this "
                              "shell; exits once it started and prints the "
                              "`wait` command to follow it with")
    fixes_p.add_argument("--spec-push", action="store_true",
                         help=SPEC_PUSH_HELP)
    _ask_push_options(fixes_p)
    answer = fixes_p.add_mutually_exclusive_group()
    answer.add_argument(f"--{fixes_delivery.GO_ON}", metavar="WORDS",
                        help="the operator's answer to a red build or a failed "
                             "rollout the pass stopped on, in their words: it "
                             "goes on over it")
    answer.add_argument(f"--{fixes_delivery.LEAVE_OUT}", metavar="WORDS",
                        help="their answer to any stop of the pass's delivery: "
                             "what is not on origin is left out and carded, "
                             "with these words, and the pass ends")
    fixes_p.set_defaults(func=cmd_fixes)

    progress_p = sub.add_parser(
        "progress", help="the close-out continuation's publish of its own "
                         "step to Pilot, beside the fixes pass's; exits 0 "
                         "whatever Pilot answered, 2 under a running driver")
    progress_p.add_argument("slice_dir", help="path to the slice folder, "
                                              "slices/completed/ included")
    progress_p.add_argument("--close-out", dest="close_out", required=True,
                            choices=(PROGRESS_START, *pilot_steps.STATES),
                            help="start before the close-out's first step, "
                                 "which lists it and starts it; done after "
                                 "its last, with its seconds; pending or "
                                 "active makes one of start's two moves")
    progress_p.set_defaults(func=step_lists.cmd_progress)

    wait_p = sub.add_parser(
        "wait", help="wait on a slice's driver, in the foreground; exit 0 "
                     "when the run ended, 5 still running at --for, 6 gone "
                     "(no exit record)")
    wait_p.add_argument("slice_dir")
    wait_p.add_argument("--for", dest="for_seconds", type=float,
                        default=None, metavar="SECONDS", help=WAIT_FOR_HELP)
    wait_p.set_defaults(func=cmd_wait)

    stop_p = sub.add_parser(
        "stop", help="interrupt a slice's driver (SIGINT) and wait for it")
    stop_p.add_argument("slice_dir")
    stop_p.set_defaults(func=cmd_stop)

    status_p = sub.add_parser("status", help="print a slice's run state")
    status_p.add_argument("slice_dir")
    status_p.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
