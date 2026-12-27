#!/usr/bin/env python3
"""Plan loop — the single structural write→review round behind /dev:plan-slice.

The plan-slice stage settles the slice's requirements and its plan-preparer
seeds plan.md's header sections; this script owns the mechanical half: a fresh plan-writer
pass completes the plan (phases with `Target:` lines, attachments only where
the executor genuinely cannot derive the design, verification.json's
outcome-level acceptance criteria), then a fresh plan-reviewer pass judges
it — structurally, in ONE round. The review is not optional: exit 0 is
refused without a reviewer verdict on file, and it is the only place
anything checks the plan against slice.md.

This file is the command and the class it starts, `PlanLoop`, which is made of
the classes it inherits. Each of those stands in a module of its own,
`planning_<subject>.py`, whose docstring says what is in it: planning_course.py
has the passes in their order, planning_passes.py each of them. The loop is
kc-native and shares the run loop's seams rather than carrying twins.

There is no review loop. A `go` verdict completes the plan. Blocking findings
that leave a choice, and questions only the operator can rule, exit 4 with a
document (planning_handback.py). The answers go into plan.md's rulings section;
the rerun resumes the paused pass, or after a review dispatches the one writer
fix pass.

  exit 0 — plan complete: a reviewer verdict is on file and the plan parses
           as run_loop.py's phase queue.
  exit 4 — operator input needed: the writer's questions, or the review's
           findings, as the document named on stdout and in plan_state.json's
           `exit`. Answer it, rerun — the loop continues where it paused.
  exit 3 — bailed (plan_bailout.json): an agent reported blocked, a
           protocol failure, or this environment lacks a tool, a service or
           a secret at GO.

All loop and session output goes to <slice>/plan_log.txt; stdout carries the
log-file line plus one terse timestamped line per pass start and the final
verdict; -v/--verbose echoes the full log there too.

`--spec-push` is the brief's grant, for this launch alone, to push the spec
repo (planning_repo.py).

`run --detach` takes the loop out of the launching shell, as the run loop's
does, and `wait` is what the stage's session waits on inside its turn: a
foreground call under the Bash tool's cap that answers with a
signal, never a report (docs/pilot.md § A turn's end is the run's end).
`wait` publishes the loop's steps to Pilot, and the launch its first list
before it hands back; `progress` is the stage session's
own publish of them before the loop exists — `--ground start` before the
plan-preparer's dispatch lists the grounding pending, then starts it, and
notes the preparer's start in plan_debrief.json (debrief.py's `ground`);
`--ground done` once it returned makes the preparer's entry there, then
sends the grounding done with the seconds from its start (planning_steps.py).
`stop` interrupts a running loop as Ctrl-C does.

Usage:
    plan_loop.py run <slice-dir> [--step ID] [--spec-push] [--detach] [--verbose]
    plan_loop.py wait <slice-dir> [--for SECONDS]
    plan_loop.py progress <slice-dir> --ground start|done|pending|active
    plan_loop.py stop <slice-dir>
    plan_loop.py status <slice-dir>

Exit codes: 0 plan complete · 4 operator input needed · 3 bailed
(plan_bailout.json written) · 7 halted · 2 usage/precondition error ·
130 interrupted · 1 unexpected error. `run --detach` exits 0 once the loop
started, else with its refusal's code. Of wait: 0 the loop ended (its code
in the output) · 5 still running at --for · 6 gone, no exit record · 2
nothing to wait on, or a --for run_loop's `wait` refuses. Of progress: 0,
whatever Pilot answered · 2 no such slice dir. Of stop: 0 stopped · 1 no
loop running, or still running after the wait · 2 the loop is on another
host.
"""

import argparse
import contextlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import debrief  # noqa: E402
import loop_git  # noqa: E402
import pilot_steps  # noqa: E402
from close_out_store import report_path  # noqa: E402
from detached_run import (  # noqa: E402
    WAIT_FOR_HELP,
    run_detached,
    stop_driver,
    wait_on_driver,
)
from loop_basics import _read_json  # noqa: E402
from loop_halts import EXIT_HALTED  # noqa: E402
from loop_locks import SliceLock, driver_line  # noqa: E402
from planning_course import PlanningCourse  # noqa: E402
from planning_go import PlanningGo  # noqa: E402
from planning_handback import PlanningHandback  # noqa: E402
from planning_incoming import PlanningIncoming, rulings_said  # noqa: E402
from planning_owed import PlanningOwed  # noqa: E402
from planning_passes import PlanningPasses  # noqa: E402
from planning_prompts import PlanningPrompts  # noqa: E402
from planning_repo import PlanningRepo  # noqa: E402
from planning_scratch import PlanningScratch  # noqa: E402
from planning_sessions import PlanningSessions  # noqa: E402
from planning_state import PlanningState  # noqa: E402
from planning_steps import PlanningSteps, publish_grounding, publish_launch  # noqa: E402
from plugin_install import plugin_version  # noqa: E402
from run_records import RunRecords  # noqa: E402
from spec_repo_push import SPEC_PUSH_HELP, spec_unpushed_line  # noqa: E402
from step_lists import PROGRESS_START, _append_wait_line  # noqa: E402

SCRIPT = Path(__file__).resolve()


# ---------------------------------------------------------------------------
# Loop
# ---------------------------------------------------------------------------

class PlanLoop(PlanningState, PlanningSteps, PlanningRepo, PlanningPrompts, PlanningSessions,
               PlanningIncoming, PlanningPasses, PlanningScratch, PlanningOwed, PlanningHandback,
               PlanningGo, PlanningCourse):
    def __init__(self, slice_dir: Path, verbose: bool = False,
                 step: str | None = None, spec_push: bool = False):
        self.slice_dir = slice_dir.resolve()
        # `--spec-push`: the brief's grant of the spec repo's push. This
        # launch's alone, never plan_state.json — a rerun without it has no
        # grant.
        self.spec_push = spec_push
        self.slice_name = self.slice_dir.name
        self.slice_num = self.slice_name.split("_")[0]
        self.plan_path = self.slice_dir / "plan.md"
        self.report_path = report_path(self.slice_dir)
        self.state_path = self.slice_dir / "plan_state.json"
        self.debrief_path = self.slice_dir / debrief.PLAN_FILE
        self.log_path = self.slice_dir / "plan_log.txt"
        self.verbose = verbose
        # Whether the log has said once that the version guard let a
        # --plugin-dir run's checkout pass (assert_plugin_current).
        self._checkout_logged = False
        # The plan task the planning serves, from the brief (`--step`):
        # every document the loop renders carries it; kept in
        # plan_state.json for the reruns that do not give it.
        self.step = (step or "").strip() or None
        # `run --detach`'s handshake: called once the loop is past its
        # refusals, so a refusal reaches the caller as an attached run's does.
        self.on_start = None
        # Whether this run read or wrote plan_state.json — what makes its
        # exit worth recording there (`_record_exit`).
        self._owns_state = False
        # What the exit record says beyond the code: the document an exit 4
        # rendered, a bail's reason, where a halt stopped.
        self._exit_facts: dict = {}
        # The last dispatched session, for a hand-back's nudge.
        self._session: str | None = None
        self.state: dict = {}
        self._log_file = None
        # Sessions spawn in the target repo, not the spec repo: the loop is
        # launched from it, and the agents read the code there.
        self.repo_root = loop_git._git_toplevel()
        self._philosophy: str | None = None
        # One plan loop per slice (`_take_plan_lock`), held for the run.
        self._plan_lock = SliceLock(self.slice_dir / "plan.lock")
        # The slice's run records (run_records.RunRecords), opened at the first
        # write; and the plugin this process runs, which every row names.
        self._records: RunRecords | None = None
        self._plugin_version = plugin_version()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def cmd_run(args) -> None:
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}", file=sys.stderr)
        sys.exit(2)
    loop = PlanLoop(slice_dir, verbose=args.verbose,
                    step=getattr(args, "step", None),
                    spec_push=bool(getattr(args, "spec_push", False)))
    print(f"plan loop log: {loop.log_path}", flush=True)
    if getattr(args, "detach", False):
        # Read before the loop is spawned: a rerun's list as it stood.
        before = _read_json(loop.state_path)
        run_detached(
            loop, slice_dir, script=SCRIPT,
            first=lambda: publish_launch(loop.state_path, loop.log_path,
                                         before))
        return
    loop.run()


def _ended_lines(record: dict, slice_dir: Path) -> list[str]:
    """What an ended loop leaves for the session: the exit, and by it where
    a halt stopped, the document an exit 4 put, or a bail's reason and
    record."""
    code = record.get("code")
    lines = [f"ended: exit {code}"]
    if code == EXIT_HALTED:
        lines.append(f"halted: {record.get('halted') or 'at a safe point'}")
    elif code == 4:
        lines.append(f"reason: {record.get('reason')}")
        if record.get("document"):
            lines.append(f"document: {record['document']}")
    elif code == 3:
        lines.append(f"reason: {record.get('reason')}")
        lines.append("bailout: "
                     f"{os.path.abspath(slice_dir / 'plan_bailout.json')}")
    return lines


def cmd_wait(args) -> None:
    """Block until the loop ends or `--for` seconds pass, then say which:
    `running` and the pass the loop is in, with the wait to re-arm, `ended:
    exit <n>` with what the exit leaves, or `gone` with the relaunch —
    run_loop's `wait`, on plan.lock and plan_state.json, with what it could
    not publish to Pilot in plan_log.txt."""
    wait_on_driver(Path(args.slice_dir), "plan_state.json", "plan.lock",
                   "plan_log.txt", args.for_seconds, SCRIPT, "--detach",
                   _ended_lines)


def cmd_progress(args) -> None:
    """The plan-slice session's publish of the grounding steps, before the
    loop exists, and the plan-preparer's entry in plan_debrief.json, which
    the grounding is the dispatch of.

    `--ground start`, before the dispatch: the grounding published pending,
    then published active (two publications, so that it stands listed
    before it starts: PROGRESS_START), then the preparer's start noted
    (debrief.ground_start). `--ground done`, once the preparer returned:
    its entry made from that start and the words it gave
    (debrief.ground_end), then the grounding published done. A `done` with
    no preparer start noted — its end made already, by `debrief.py ground
    --end` or an earlier `done`, or no start ever noted — makes no entry
    and says nothing, and goes on to the publication. `pending` and
    `active` are one publication each, as before `start` took both, and
    touch no debrief.

    It reads and writes no plan_state.json and takes no lock; what could
    not be published goes to plan_log.txt, nothing to stdout, and it exits
    0 whatever Pilot answered."""
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}", file=sys.stderr)
        sys.exit(2)
    log_path = slice_dir / "plan_log.txt"
    debrief_path = slice_dir / debrief.PLAN_FILE

    def log_line(text: str) -> None:
        _append_wait_line(log_path, text, "progress")

    if args.ground == PROGRESS_START:
        publish_grounding(slice_dir, pilot_steps.PENDING, log_line)
        publish_grounding(slice_dir, pilot_steps.ACTIVE, log_line)
        debrief.ground_start(debrief_path)
        sys.exit(0)
    if args.ground == pilot_steps.DONE:
        # ValueError: no start noted, so no entry to make
        with contextlib.suppress(ValueError):
            debrief.ground_end(debrief_path)
    publish_grounding(slice_dir, args.ground, log_line)
    sys.exit(0)


def cmd_stop(args) -> None:
    """SIGINT the slice's plan loop — its KeyboardInterrupt path:
    plan_state.json current, exit 130; the rerun takes the
    interrupted pass again — and wait for it to let plan.lock go."""
    sys.exit(stop_driver(Path(args.slice_dir) / "plan.lock", None))


def cmd_status(args) -> None:
    slice_dir = Path(args.slice_dir).resolve()
    state = _read_json(slice_dir / "plan_state.json")
    if not state:
        print("no plan_state.json — the plan loop has not run on this slice")
        return
    print(f"slice {state['slice']}  phase={state['phase']}  "
          f"reviews={state['review_rounds']}  "
          f"writer_passes={state['writer_rounds']}")
    print(f"  {driver_line(state.get('driver'), slice_dir / 'plan.lock')}")
    if isinstance(state.get("spec_unpushed"), dict):
        print(f"  {spec_unpushed_line(state['spec_unpushed'])}")
    for row in state.get("folded_rulings") or []:
        print(f"  {row.get('ts')}  folded "
              f"{rulings_said(row.get('rulings', 0), row.get('from') or [])} "
              f"before {row.get('before')} — commit "
              f"{str(row.get('commit'))[:12]}")
    if state.get("pending_questions"):
        print(f"  questions pending: {state['pending_questions']}")
    elif state.get("pending_review") and state["phase"] != "done":
        print(f"  review round {state['pending_review']} on file "
              f"({state['phase']})")
    exit_ = state.get("exit") or {}
    if exit_.get("document"):
        print(f"  document: {exit_['document']}")
    for h in state["history"][-8:]:
        print(f"  {h['ts']}  {h['role']} r{h['round']} → {h['outcome']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run (or continue) the plan loop")
    run_p.add_argument("slice_dir", help="path to slices/backlog/NNN_slug/")
    run_p.add_argument("--step", metavar="ID",
                       help="the plan task the planning serves, from Pilot's "
                            "brief: every document the loop renders carries "
                            "it as `step`; kept for the reruns that do not "
                            "give it")
    run_p.add_argument("--spec-push", action="store_true",
                       help=SPEC_PUSH_HELP)
    run_p.add_argument("--detach", action="store_true",
                       help="run the loop in its own session, outliving this "
                            "shell; exits once it started and prints the "
                            "`wait` command to follow it with")
    run_p.add_argument("-v", "--verbose", action="store_true",
                       help="echo the log to stdout as well as plan_log.txt")
    run_p.set_defaults(func=cmd_run)

    wait_p = sub.add_parser(
        "wait", help="wait on a slice's plan loop, in the foreground; exit 0 "
                     "when it ended, 5 still running at --for, 6 gone (no "
                     "exit record)")
    wait_p.add_argument("slice_dir")
    wait_p.add_argument("--for", dest="for_seconds", type=float,
                        default=None, metavar="SECONDS", help=WAIT_FOR_HELP)
    wait_p.set_defaults(func=cmd_wait)

    progress_p = sub.add_parser(
        "progress", help="the plan-slice session's publish of the grounding "
                         "steps to Pilot, before the loop exists, and the "
                         "plan-preparer's entry in plan_debrief.json; exits "
                         "0 whatever Pilot answered")
    progress_p.add_argument("slice_dir")
    progress_p.add_argument("--ground", required=True,
                            choices=(PROGRESS_START, *pilot_steps.STATES),
                            help="start before the plan-preparer's dispatch: "
                                 "the grounding listed, then started, and "
                                 "the preparer's start noted; done once it "
                                 "returned: its entry made, then the "
                                 "grounding done with its seconds; pending "
                                 "or active makes one of start's two "
                                 "publications")
    progress_p.set_defaults(func=cmd_progress)

    stop_p = sub.add_parser("stop", help="interrupt the slice's plan loop "
                                         "(SIGINT, as Ctrl-C) and wait for it")
    stop_p.add_argument("slice_dir")
    stop_p.set_defaults(func=cmd_stop)

    status_p = sub.add_parser("status", help="print a slice's plan-loop state")
    status_p.add_argument("slice_dir")
    status_p.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
