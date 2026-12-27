#!/usr/bin/env python3
"""Run loop — drives a slice's phased plan through the dev loop.

The Markdown plan is the queue; this driver is its bookkeeper (see
${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md — the canonical contract). The plan
(<slice>/plan.md) holds phases as `### P<id> — <title>` headings, each opening
with a `Target:` line naming a `kc project list` component, a sibling repo, or
a GitHub repo the driver clones into the scratch root (`github:<owner>/<repo>`).
Document order is authoritative; ids are labels. Per unfinished phase, in
order: fetch the target repo (an unfetched clone dates an agent's read of
`origin/<base>` to the day it was cloned) and fast-forward a base with no
commits of its own → branch → executor session (fresh code-writer) →
deterministic gate (a red is measured — its failing tests alone where the
project lists them, else the red commands whole, on the tree and on the merge
base — then goes to the test-fixer and, where it hands the red back, to a
fresh executor fix round, capped) → gate-checked merge → the
driver stamps `✅ DONE <date>` on the phase heading. Only the driver stamps.

After the plan's last phase the driver splits what the run grew, once: the
refactor check (refactor_check.py) counts the files the stage repo's
`[refactor]` table holds, each Target holding one gets a split phase run like
any phase, and a file the count after them still finds is a decision in the
close-out report. Then it makes the full test run — `kc project lint` +
`build` + `test`, per component, across every touched repo with a kc
manifest — under one principle: a branch whose gates are red is not
pushed. A red in it is routed by the driver's own rules (red_run.py): a suite's
goes to the test-fixer, whose measurement says whose it is; what is the
slice's own, a red lint or build, and a red in a shared repo becomes a red
phase the driver appends; what is older than the slice is noted, its card asked
for in the close-out report; and a row red again after its red phase is the
operator's question. The run is made again until it holds no red, and from then
on it stands: what merges after it has its own phase's gate, and only origin's
commits taken in since have it made again, before the push and in the repos they
came into. With `[devlock] take_origin` a moved origin is taken into the
slice's repos before it (AIWF-319). Then the slice review (AIWF-290), which starts on that run: one
code-reviewer over every phase no review has read — the whole slice the
first time — whose funded findings become fix phases the driver appends,
one per Target, run like any phase and read by the cycle's next round
(round 1's findings tagged blocking fund them; from round 2 only a finding
tagged blocking on an anchor does, and at the last round, or on a
`critical`, the run asks the operator; a Major or a Blocker on a failing
test or an uncovered criterion counts as tagged blocking, whatever its tag).
Then everything that is still to be written, before anything goes out: the
wrap-up, one `dev:wrap-up` session that reconciles the close-out report and
works through what it holds, its commits on branches of its own, gated there
and landed in the bases or left out whole, never a reason to stop the run; and
the doc phase ("read the slice-doc-plan doc and execute", diff-based, single
writer, merged locally), again for every phase that merges after it.
Then Delivery, the driver's own (delivery.py): the hold on what the report
still owes before the push or Acceptance, neither fixed nor cleared, which
stops the run for the operator (owed.py); the gate over what was written since
the full test run; the project's checks; origin taken in and the devlock; then
one repo at a time pushed, and its build and rollout followed to their end by
the project's own command, a red build routed as a red full test run is.
Then Acceptance ("read the slice-testing-strategy doc and execute" on what
was delivered, under the devlock, which is let go while a phase it appended is
written; in a project with `test_phase` off, the criteria ruled from the code
and the suites, since nothing else rules them;
a clean pass is checked for a verdict on every acceptance criterion, then
for none of them ruled `fail`, each one nudge then a bail; and where the
project names no command that follows a build, that session makes the pushes,
and one that left any repo the slice touched behind its origin is nudged,
capped, then bails).
Phases appended by Acceptance re-enter the loop
through a generation bar: the first generation appends only work the plan owes
and no phase delivered, the second blocking work only, a third pending
generation bails to the operator.

The driver's part in the slice's close-out report (<slice>/close-out.json,
the store, and the close-out.md and close-out-record.md rendered from it —
${CLAUDE_PLUGIN_ROOT}/docs/close-out.md): create it if the plan loop did
not, name it and close_out.py (the only way to write to it) in every
dispatch, enter refuted findings and the findings a slice review leaves
unresolved through that tool, a red the full test run noted and a rollout that
failed, dispatch the wrap-up, hold the push on what the report owes before it, render it after the
wrap-up, before the doc phase, at every bail
and at completion, stamp the run header at completion, and commit the store
before every dispatch that finds it changed, so a role's commit of it holds
only its own entries. A render or a write the tool refuses is logged, never
a stop.

The plan doc is writable by every agent in the loop — deliberately. The
driver's job is keeping the shared doc parseable: a parse error, a vanished
phase, or a missing/unknown Target is nudged back to the session that
produced it ("fix the plan doc"), never treated as fatal while a session can
fix it. Bails are errors (exit 3) and operator questions (exit 4) only.

Every spawned agent must end by writing the verdict JSON file named in its
dispatch prompt and leave the worktree committed; a session that misses
either gets one resume-nudge, after which a missing verdict counts as
`blocked` and an uncommitted tree bails. A session the account's
session-limit window killed is not an agent outcome at all: the driver waits
out the stated reset and redispatches the same round.

Execution state lives in <slice>/state.json (written atomically; the driver
is its only writer): known phase ids, per-phase rounds, the bail-out and
appended-phase records, the slice review's record, per-session transcript
paths. Session outputs land in <slice>/phases/P<id>/ (gate logs, verdicts)
and the slice review's in <slice>/review/; executor inputs come from
plan.md, never from copies. A phase whose Target is a repo kc
marks `shared` — the specs repo, which holds that whole record, is one —
works in a linked worktree of its own under the scratch root, and the shared
checkout never leaves its base (`_ensure_worktree`, `_merge_shared`).

All driver and session output goes to <slice>/log.txt (tail -f to watch);
stdout carries the log-file line plus one terse timestamped line per major
transition (each job start, each phase merged, the close-out summary) so a
watching caller can follow progress cheaply; -v/--verbose echoes the full
log there too.

`run --detach` takes the driver out of the launching shell — double fork,
new session — because a caller's background task is killed at its own cap
and a slice outlives it. The parent returns once the driver holds run.lock
and is past its refusals (a refusal comes back as the parent's own exit 2,
with the message), printing the driver's pid and the `wait` command that
follows it — a fresh run's launcher first sending Pilot the seeded list with
every step pending (`publish_pending_first`), a resume's the list as it stood
before the driver went on (`publish_as_it_stood`); from then on
the driver's stdout is gone and its stderr goes to log.txt. Its exit code
goes to disk instead: every run that got that far records `exit: {code,
ts}` in state.json as its last write, and a --resume clears it — so a run
with no `exit` and no live driver was killed from outside. `wait` blocks
while the driver runs (liveness is the run.lock flock, or, on this host, the
pid state.json's `driver` records) for at most
--for seconds and prints a signal — running, ended with its exit, or gone —
and meanwhile publishes the steps the driver keeps in state.json's
`progress` — the fixes pass's, the close-out continuation's list — to Pilot
(pilot_progress.py), which the driver never calls itself: each with its
kind, the sessions of the rounds that did its work from each round's start,
a done one's whole duration — a usage halt's sleep and the time the run
stood stopped left out — and a code round's mark once its own gate runs
pass the repo's `[progress] gate_mark_minutes`; `stop`
SIGINTs the driver — its KeyboardInterrupt path, the same as Ctrl-C on an
attached run. run.lock's note names the driver's KubeCoder environment, host
and pid, with a heartbeat rewritten every minute while it holds the lock;
state.json's `driver` records the same, and `status` prints it beside the
lock's liveness — a pod's `ps` cannot see a driver in another environment.
A lock a checkout, stash or pull put back under a live driver is a file that
driver does not hold, so `run`, `--resume` and `fixes` also refuse while the
driver state.json records still runs on this host (`recorded_driver_live`),
and the driver has git ignore every slice's run.lock (`ignore_run_lock`).

The driver pushes the spec repo after each commit of its own there and after
each session it dispatched returns, where `push.enabled` is on and the launch
carries `--spec-push` (the brief's grant, this launch's alone); a push it
could not make, or was not permitted to, is state.json's `spec_unpushed`
until one lands, and `status` prints it.

`fixes` is the run's continuation's: once the close-out is
answered and the continuation has marked the rulings that are a `fix now`
(`close_out.py fix-now`), one more `dev:wrap-up` session makes them on
branches of its own (`phase/<NNN>-fixes`), the driver delivers them as it
delivers a slice (fixes_delivery.py: the gate, the project's checks, the push,
the build and the rollout), and records each — `rule` with the commit as the
upstream holds it, or a card request where it did not go out — and it lands a
left-out wrap-up's branches where its event was ruled so. First it clones
again a scratch clone that the run's end removed, and each repo it works in is
set up on what is checked out there before its session or its gate works in it.
It takes run.lock and records its exit as `run` does,
so `wait`, `status` and `stop` work on it; its record is state.json's
`fixes`. It exits 0 whatever became of the fixes, 130 interrupted, 7 halted,
2 or 3 refused at the start, and 3 or 4 where it stopped, bailout.json the
reason: a repo it cannot set up (`fixes_setup`, nothing carded, every `fix
now` mark left on), an error of its delivery, or a question of its delivery's.
The same command takes it up again, `--go-on` or `--leave-out` carrying the
operator's answer where it is one of those two.

The close-out's continuation is a work item of its own, and its steps are the
close-out's alone, never the run's (D2): `close-out`, which the continuation's
session publishes itself (`progress --close-out start`, which lists it and
starts it, then `done`; `pending` and `active` each still take one of the
two moves `start` makes), and `fixes` where a fixes pass runs, which its
launcher lists pending and its `wait` carries on; the close-out's clock
stands paused while `fixes` runs.
They are state.json's `close_out_progress` (CLOSE_OUT_STEPS), beside the
run's `progress`, which stays the run's record as the run left it.

Usage:
    run_loop.py run <slice-dir> [--resume] [--detach] [--step ID] [--spec-push]
                    [--verbose] [--dry-run]
    run_loop.py fixes <slice-dir> [--detach] [--spec-push] [--verbose]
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
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import debrief  # noqa: E402
import delivery  # noqa: E402
import fixes_delivery  # noqa: E402
import held_elsewhere  # noqa: E402
import kc_environment  # noqa: E402
import kc_session  # noqa: E402
import loop_basics  # noqa: E402
import loop_git  # noqa: E402
import loop_halts  # noqa: E402
import over_a_stop  # noqa: E402
import owed  # noqa: E402
import pilot_steps  # noqa: E402
import project_config  # noqa: E402
import push_ask  # noqa: E402
import put_aside  # noqa: E402
import refactor_check  # noqa: E402
import run_questions  # noqa: E402
import run_tail  # noqa: E402
import spec_repo_push  # noqa: E402
import step_lists  # noqa: E402
from close_out_document import render_report, stamp_header  # noqa: E402
from close_out_store import (  # noqa: E402
    ReportError,
    init_report,
    prerun_actions,
    report_path,
    store_path,
)
from close_out_text import _join  # noqa: E402
from close_out_worklist import (  # noqa: E402
    counts_line,
    entry_counts,
)
from detached_run import (  # noqa: E402
    WAIT_FOR_HELP,
    _ended_lines,
    _exit_status,
    _wait_relaunch,
    cmd_status,
    cmd_stop,
    fixes_lines,
    run_detached,
    wait_on_driver,
)
from driver_config import (  # noqa: E402
    BAIL_DETAILS_CAP,
    BAIL_STAGES,
    PAST_REVIEW,
    REQUIRED_AGENTS,
)
from gate_commands import (  # noqa: E402
    REPO_GATE_ARGV,
    ResolvedTarget,
)
from kc_session import (  # noqa: E402
    _orchestrator_record,
)
from loop_basics import (  # noqa: E402
    _clip,
    _read_json,
)
from loop_errors import Bailout, Halted  # noqa: E402
from loop_git import (  # noqa: E402
    spec_root_for,
)
from loop_halts import (  # noqa: E402
    EXIT_HALTED,
    halt_cause,
    halt_facts,
    halt_requested,
    halted_said,
)
from loop_locks import (  # noqa: E402
    DevLock,
    SliceLock,
    ignore_run_lock,
    note_fields,
    recorded_driver_live,
)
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
from plugin_install import (  # noqa: E402
    TOOLS_DIR,
    plugin_version,
)
from run_acceptance import RunAcceptance  # noqa: E402
from run_appended_phases import RunAppendedPhases  # noqa: E402
from run_branch import RunBranch  # noqa: E402
from run_criteria import RunCriteria  # noqa: E402
from run_delivery import RunDelivery  # noqa: E402
from run_delivery_measurement import RunDeliveryMeasurement  # noqa: E402
from run_delivery_reds import RunDeliveryReds  # noqa: E402
from run_diff_sections import RunDiffSections  # noqa: E402
from run_diffs import RunDiffs  # noqa: E402
from run_dispatch import RunDispatch  # noqa: E402
from run_doc_diffs import RunDocDiffs  # noqa: E402
from run_doc_gate import RunDocGate  # noqa: E402
from run_docs import RunDocs  # noqa: E402
from run_docs_landing import RunDocsLanding  # noqa: E402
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
from run_measurement import RunMeasurement  # noqa: E402
from run_merge import RunMerge  # noqa: E402
from run_needs import RunNeeds  # noqa: E402
from run_on_base import RunOnBase  # noqa: E402
from run_origin import RunOrigin  # noqa: E402
from run_phase import RunPhase  # noqa: E402
from run_plan import RunPlan  # noqa: E402
from run_progress import RunProgress  # noqa: E402
from run_push_check import RunPushCheck  # noqa: E402
from run_push_origin import RunPushOrigin  # noqa: E402
from run_reattach import RunReattach  # noqa: E402
from run_records import (  # noqa: E402
    RunRecords,
)
from run_red_gate import RunRedGate  # noqa: E402
from run_refactoring import RunRefactoring  # noqa: E402
from run_report import RunReport  # noqa: E402
from run_repos import RunRepos  # noqa: E402
from run_review_diffs import RunReviewDiffs  # noqa: E402
from run_review_question import RunReviewQuestion  # noqa: E402
from run_rulings import RunRulings  # noqa: E402
from run_sessions import RunSessions  # noqa: E402
from run_slice_review import RunSliceReview  # noqa: E402
from run_state import RunState  # noqa: E402
from run_sweep import RunSweep  # noqa: E402
from run_sweep_command import RunSweepCommand  # noqa: E402
from run_sweep_fixer import RunSweepFixer  # noqa: E402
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
from spec_repo_push import (  # noqa: E402
    SPEC_PUSH_HELP,
    settle_spec_push,
    spec_push_refusal,
)
from step_lists import (  # noqa: E402
    BAIL_TRACKS,
    PROGRESS_START,
    fixes_launch_steps,
    publish_as_it_stood,
    publish_pending_first,
    resume_why,
)

# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

class RunLoop(RunState, RunRepos, RunOrigin, RunRulings, RunPlan, RunTargets, RunNeeds, RunProgress,
              RunSessions, RunReattach, RunGate, RunGateScope, RunGateCommand, RunGreens, RunDiffs,
              RunPhase, RunDispatch, RunHandover, RunBranch, RunLanded, RunWorktrees, RunMerge,
              RunRedGate, RunMeasurement, RunOnBase, RunGateFixer, RunRefactoring, RunSliceReview,
              RunReviewDiffs, RunFixPhases, RunReviewQuestion, RunAppendedPhases, RunReport,
              RunSweep, RunSweepOwed, RunSweepCommand, RunSweepRerun, RunSweepRows, RunSweepFixer,
              RunDeliveryReds, RunDeliveryMeasurement, RunDelivery, RunPushOrigin, RunAcceptance,
              RunCriteria, RunPushCheck, RunGithub, RunDocs, RunDocsLanding, RunDocDiffs,
              RunDiffSections, RunDocGate, RunWrapUp, RunWrapUpSession, RunWrapUpGate, RunWrapUpRed,
              RunWrapUpLeftOut, RunTakeBack, RunFixes, RunFixesRepos, RunFixesSession,
              RunFixesRecord):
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
        # Called once the run is past its refusals (`_run`) — the detached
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

    def reroot(self, root: Path) -> None:
        """Point the loop at another code repo — the dry run's, started from
        a repo that is not the one the slice's Targets live in. What was
        derived from the old root goes with it and is re-derived on use."""
        self.repo_root = root
        self._cfg = None
        self._devlock = None
        self.project_dirs = {}
        self._sibling_owners = None

    @property
    def cfg(self) -> project_config.ProjectConfig:
        """The project's own contract — which phases it runs, which procedure
        docs they execute, whether it has a dev instance to lease. Read from
        the repo rather than __init__'s argument list, so it resolves against
        whatever `repo_root` ends up being; `run()` forces it before any work.
        Preflight has already validated it for a run, so a config broken
        between then and now is an environment fault (exit 2), not a bail the
        loop could resume from."""
        if self._cfg is None:
            try:
                self._cfg = project_config.load(self.repo_root)
            except project_config.ConfigError as e:
                print(f"Error: {e}", file=sys.stderr)
                sys.exit(2)
        return self._cfg

    def _push_on(self) -> bool:
        """`push.enabled`, read from the repo's `.aiworkflowrc` again at every
        push point — a round of Delivery, and the push check behind an
        acceptance session that pushes — rather than
        taken from the cached `cfg`, as the plan's push holds and driver
        rulings are re-read at their points of use. A phase that switches
        push on (a project's first deploy slice does) takes effect in the
        same run; every other setting stays as `cfg` read it at the start.
        A config that no longer loads here is a resumable bail, not the
        exit 2 `cfg` gives at the run's start: the slice's own phase may be
        what broke it, and fixing the file and resuming is the way out."""
        try:
            return project_config.load(self.repo_root).push
        except project_config.ConfigError as e:
            raise Bailout(
                "protocol_failure",
                details=f"{e} — read again for `push.enabled` at the push "
                        "check or the driver's own push; "
                        "fix it, then resume",
            ) from None

    def _push_spec(self) -> None:
        """Push the spec repo (`push_spec`) — after each commit of the
        driver's there and after each session it dispatched returns — and
        keep state.json's `spec_unpushed` as the answer leaves it, logged
        when its story changes. Permitted only where `push.enabled`, read
        afresh as `_push_on` reads it but never a bail, is on and the
        launch carries `--spec-push`; refused, nothing is pushed and the
        refusal is the record's error. What is pushed is the spec repo's
        base as the run recorded it, never the branch the tree stands on (a
        hand checkout's, where a dispatch bailed on it). Never raises, and a
        dry run pushes nothing."""
        if self.dry_run:
            return
        try:
            refused = spec_push_refusal(self.repo_root, self.spec_push)
            root = self.spec_root
            bases = self.state.get("bases")
            base = (bases.get(str(root)) if isinstance(bases, dict)
                    else None) or None
            previous = self.state.get("spec_unpushed")
            record = spec_repo_push.push_spec(root, refused=refused,
                                              previous=previous if isinstance(previous, dict)
                                              else None, branch=base)
            changed, line = settle_spec_push(self.state, record, root, base)
            if changed:
                self._save_state()
            if line:
                self.log(line)
        except Exception as e:
            why = (e.details if isinstance(e, Bailout)
                   else f"{type(e).__name__}: {e}")
            self.log(f"[spec-push] not attempted: {why}")

    @property
    def devlock(self) -> DevLock:
        if self._devlock is None:
            self._devlock = DevLock(self.cfg.devlock_lease)
        return self._devlock

    # -- top level -----------------------------------------------------------

    def _assert_agents(self) -> None:
        """`kc session create-headless --agent` does not validate names — a
        typo'd role spawns a plain SDK session that answers anyway. Assert
        every required definition resolves before dispatching anything."""
        missing = [role for role in REQUIRED_AGENTS
                   if not (kc_session.AGENTS_DIR / f"{role}.md").is_file()]
        if missing:
            print("Error: agent definition(s) not found: "
                  + ", ".join(missing)
                  + f" (searched {kc_session.AGENTS_DIR}) — reinstall the dev plugin",
                  file=sys.stderr)
            sys.exit(2)

    def preflight(self) -> None:
        if not self.plan_path.is_file():
            print(f"Error: {self.plan_path} does not exist — run /dev:plan-slice "
                  "first.", file=sys.stderr)
            sys.exit(2)
        if not self.verification_path.is_file():
            print(f"Error: {self.verification_path} does not exist — the "
                  "plan loop seeds it at GO.", file=sys.stderr)
            sys.exit(2)
        phases, errors = parse_plan(self.plan_path.read_text())
        if errors:
            print("Error: the plan doc does not parse:\n"
                  + "\n".join(f"  - {e}" for e in errors), file=sys.stderr)
            sys.exit(2)
        if not phases:
            # A plan with no phases is Refactoring's to plan (the
            # /dev:refactor stage's): the run goes on where the check finds
            # something, and the step plans it from its own count.
            findings, failed = self._start_count()
            none = (f"Error: {self.plan_path} has no `### P<id> — <title>` "
                    "phases, and the refactor check")
            if failed is not None:
                print(f"{none}, whose findings the run's refactoring would "
                      "plan, could not count: "
                      + failed.replace("\n", "\n  "), file=sys.stderr)
                sys.exit(2)
            if not findings:
                print(f"{none} finds nothing for the run's refactoring to "
                      "plan.", file=sys.stderr)
                sys.exit(2)
            self.log(f"[refactor] the plan has no phases: the refactor check "
                     f"finds {len(findings)} finding(s), which the refactoring "
                     "plans")
        if self._worktree_dirty(self.repo_root):
            print("Error: the working tree has uncommitted changes; commit "
                  "or stash before running a slice.", file=sys.stderr)
            sys.exit(2)

    def _live_driver_refusal(self, before: str) -> str | None:
        """The refusal to start beside the driver state.json records, where
        that driver still runs though this one took the lock
        (`recorded_driver_live`); None where it does not. Read before
        anything of the run is read in or written. `before` ends the last
        sentence."""
        state = _read_json(self.state_path)
        driver = state.get("driver") if isinstance(state, dict) else None
        found = recorded_driver_live(driver)
        if found is None:
            return None
        lock = self._slice_lock.lock_path
        return (f"Error: state.json records a driver that is still running "
                f"this slice, though {lock} is free:\n"
                f"  env {driver.get('environment') or '(unset)'}  "
                f"host {driver.get('host')}  pid {driver.get('pid')}  "
                f"started {driver.get('started') or '?'}\n"
                f"  {found}\n"
                f"A {lock.name} that a git checkout, stash or pull put back "
                "under a live driver is a new file that driver does not hold, "
                f"so it reads free. Wait for it (`run_loop.py wait "
                f"{self.slice_dir}`), or stop it with `kill -INT "
                f"{driver.get('pid')}`, {before}")

    def _ignore_run_lock(self) -> None:
        """`ignore_run_lock` on the slice's repo; what stops it is a warning
        line, and the run goes on."""
        reason = ignore_run_lock(self.slice_dir)
        if reason is not None:
            print(f"warning: git is not set to ignore "
                  f"{self._slice_lock.lock_path.name}: {reason}",
                  file=sys.stderr)

    def run(self) -> None:
        """The slice's run record takes one driver at a time; everything the
        run does happens inside that hold."""
        holder = self._slice_lock.acquire()
        if holder is not None:
            print(f"Error: {self._slice_lock.lock_path} is held — another "
                  "driver is running this slice:\n"
                  + "\n".join(f"  {line}" for line in holder.splitlines())
                  + "\nThe run record is shared and the code repo is not, so "
                    "a second driver rebuilds phase branches the first one is "
                    "still working on. Stop that run, or wait for it.",
                  file=sys.stderr)
            sys.exit(2)
        refusal = self._live_driver_refusal("before starting another.")
        if refusal is not None:
            self._slice_lock.release()
            print(refusal, file=sys.stderr)
            sys.exit(2)
        self._ignore_run_lock()
        try:
            self._run()
        except BaseException as e:
            self._record_exit(_exit_status(e))
            raise
        finally:
            self._slice_lock.release()

    def _end_left_halted(self) -> None:
        """What a driver killed alone left running, ended by a start that
        Pilot's halt refuses: a wrapper pushes under the halt too, and nobody
        starts again before it is lifted. Said on stderr, since such a start
        writes nothing, its log line included: the next one counts the killed
        driver's last step up to the log's last write."""
        delivery.end_left(self, lambda line: print(line, file=sys.stderr))

    def _run(self) -> None:
        unasked = False
        # Before anything is read or written: a halt at the start is not a
        # run, so nothing records it, and the start after it is the same
        # command again.
        if halt_requested():
            self._end_left_halted()
            print(f"Halted: {loop_halts.HALT_FILE} is present — Pilot's halt holds, and "
                  "the run does not start. Run the same command again once "
                  "the file is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
        if self.state_path.exists():
            if not self.resume:
                print(f"Error: {self.state_path} exists. Pass --resume to "
                      "continue, or delete state.json to restart.",
                      file=sys.stderr)
                sys.exit(2)
            why = fixes_delivery.stands_open(_read_json(self.state_path))
            if why is not None:
                # before anything is written: the pass's stop stays on record
                print(f"Error: {why}", file=sys.stderr)
                sys.exit(2)
            self._owns_state = True
            # The old driver's last sign of life, before this one writes a
            # line: what a killed driver's step ran is counted up to it.
            last_seen = self._log_last_written()
            self.state = _read_json(self.state_path) or {}
            previous = note_fields(self._slice_lock.previous_note)
            if self.state.get("exit") is None and previous:
                self.log(f"the previous driver (pid {previous.get('pid', '?')}"
                         f", started {previous.get('started', '?')}) left no "
                         "exit record: killed from outside")
            # Cleared on disk before anything else: a stale exit under a live
            # run would read as the run's end. The same write
            # puts this driver's record over the previous one's — the run is
            # wherever this driver runs now. The step the run stopped in is
            # timed from here on, the time it ran before kept: banked at the
            # exit on record, or, for a driver killed with none, up to its
            # last sign of life. The time it stood stopped is not its own.
            killed = self.state.get("exit") is None
            unasked = self._unasked()
            self.state.pop("exit", None)
            self.state["driver"] = dict(self._slice_lock.driver)
            if isinstance(self.state.get("progress"), list):
                self.state["progress"] = self._restart_clock(
                    self.state["progress"], last_seen if killed else None)
            self._save_state()
            # It stays on disk until its round is taken up again or dropped
            # on purpose, over any number of stops.
            self._reattach = self.state.get("in_flight") or None
            # A wrapper that outlived a driver killed alone pushes on its own,
            # with nobody holding the lease, for as long as the checks and the
            # installs below take.
            delivery.end_left(self)
            self._end_take()
            self._read_test_rounds()
        self._owns_state = True
        if not self.state:
            self.state = {
                "slice": self.slice_name,
                "created_at": loop_basics._now_iso(),
                "plugin_version": plugin_version(),
                "orchestrator": _orchestrator_record(),
                # The driver as run.lock's note names it, on disk with the
                # state's first save — before the start is reported.
                "driver": dict(self._slice_lock.driver),
                "run_phase": "phases",
                "bases": {},
                "known_phases": [],
                "phases": {},
                "generation": 0,
                "test_rounds": 0,
                "sweep_runs": 0,
                "gate_sweep": None,
                "rulings_reported": [],
                "in_flight": None,
                "bailouts": [],
                "appended_phases": [],
                "history": [],
            }
        if self.step:
            self.state["step"] = self.step
        push_ask.launched(self)
        if not unasked:
            (self.slice_dir / "bailout.json").unlink(missing_ok=True)

        # A resume re-enters the stage the bail left off in rather than
        # replaying the ladder after the phases from the top.
        resume_at = self.state.get("run_phase") if self.resume else None

        try:
            began = run_tail.begun_before(self.state)
            if began:
                # Reported as started first, so that a `wait` tells the
                # session of the stop as of any other.
                if self.on_start is not None:
                    self.on_start()
                run_tail.refuse(self, began)
            # Forced here, inside the try: everything downstream reads it, and
            # a bail handler must never be the first thing to touch it.
            self.log(f"project config: {self.cfg.path}")
            self.project_dirs = kc_environment.load_project_dirs(self.repo_root)
            self._assert_agents()
            # Which repos are shared is asked here, before anything else
            # needs it, and recorded with the state. The primary repo may
            # not be one: its tree is where the gate, the dev services and
            # the doc phase's branch live, and those are this environment's.
            if self._is_shared(self.repo_root):
                raise Bailout(
                    "protocol_failure",
                    details=f"{self.repo_root} is a shared repo (`kc env "
                            "describe`), and a shared primary repo is not "
                            "supported: the gate, the dev services and the "
                            "doc phase's branch work in the primary's own "
                            "tree, which must be this environment's checkout "
                            "— run the slice from an unshared code repo")
            if not self.resume:
                self.preflight()
            # On disk before the start is reported: the `wait` that follows
            # a detached start at once must find the run, and the steps it
            # publishes.
            self._seed_progress_from_plan()
            if not self.state_path.exists():
                self._save_state()
            self._keep_start_facts()
            # The start point: every refusal is behind it. A detached driver
            # reports here, and its parent hands the caller back the run.
            if self.on_start is not None:
                self.on_start()
            if unasked:
                row = self._last_question(self.state)
                self.log(f"a question ({row['reason']}) is on record that nobody "
                         "was asked, since its driver was cut short — "
                         "bailout.json puts it now")
                self._put_again(row)
                sys.exit(4)
            if not self.resume:
                self._base_branch(self.repo_root)
            # After preflight and the base, so the relaunch this bail asks
            # for is an ordinary --resume.
            self._assert_current()
            self._ensure_report()
            # The report exists from here, and nothing is dispatched yet —
            # on a fresh run and on every resume alike. A resume enters the
            # earlier stops at its first dispatch, not here, while the spec
            # tree still stands on its base (`_report_bailouts`).
            self._assert_prerun()
            self._assert_own_checkouts()
            if self.resume:
                over_a_stop.look(self)
            self._looked = True
            self._stand()
            # Before the first dispatch, fresh and resumed alike: a repo
            # whose manifest calls a tool container this pod lacks, or a host
            # whose environment config declares a service it does not run, is
            # a restart only the operator can make.
            self._assert_tools()
            self._assert_services()
            # Then those repos' installs, so a gate fails on the change, not
            # on install state.
            self._setup_targets()

            self._review_state()
            self._finish_sweep_fixer()
            self._resume_wrap_up()
            if self.resume:
                # a wrap-up that landed as the run died cleared what it did on
                # the code as it stands here, before a phase added since runs
                owed.stamp(self)
            over = self._finish_interrupted()
            while not over:
                self._assert_own_checkouts()
                self._run_phases()
                run_tail.mark(self)
                # What the run grew is split before the full test run reads it,
                # once: its split phases loop like any phase.
                if self._split_step():
                    resume_at = None
                    continue
                # The review starts on a full test run that holds no red. A
                # resume past the review has had both, but for a phase that
                # stop added.
                if (resume_at not in PAST_REVIEW or self._unreviewed()) \
                        and self._full_test_run():
                    resume_at = None
                    continue
                resume_at = None
                if self._slice_review():
                    continue
                # The plan is the queue: a phase added to it since the last
                # one ran, by the operator as by an agent, runs now, and again
                # after each step below that a session or a stop can add one
                # in.
                if self._has_unfinished_phase():
                    continue
                # They are behind the run: a seeded sweep or review it never
                # took is done unrun (AIWF-199).
                self._finish_unrun("sweep", "review")
                # Everything that writes is over before anything goes out.
                self._wrap_up()
                delivery.note(self)
                # `red_since`: its gate met a red no full test run has seen
                if (self.state.get("gate_sweep") or {}).get("red_since") \
                        or self._has_unfinished_phase():
                    continue
                self._doc_phase()
                delivery.note(self)
                if self._has_unfinished_phase():
                    continue
                if self._deliver() or self._acceptance():
                    continue
                over = self._all_out()
            # Test-complete: the verification is over and so is the hold.
            self.devlock.release(self.log)
            owed.strike_met(self)
            self._log_unread_commits()
        except Bailout as bail:
            self.devlock.release(self.log)
            self._restore_bases()
            self._bail(bail)
        except KeyboardInterrupt:
            # No branch restoring here: the in-flight session may be
            # reattached on resume, and it needs the worktree it was left on.
            self.devlock.release(self.log)
            self.log("interrupted — state.json is current; resume with "
                     "--resume")
            print("Interrupted — resume with --resume (the in-flight session "
                  "will be reattached).", file=sys.stderr)
            sys.exit(130)
        except Halted as halt:
            # The interrupt's path, at a point where nothing is in flight or
            # after a session a usage limit ended: no branch restored,
            # `run_phase` left where the resume re-enters.
            self.devlock.release(self.log)
            self._halt(halt)

        self.state["run_phase"] = "done"
        self.state["in_flight"] = None      # one no round was left to take up
        self._save_state()
        self._stand_as_left()
        self._progress_done()
        # One the run had no use for, as the docs of a project that switched
        # them off on the way.
        self._finish_unrun(*run_tail.STEPS)
        # A stop whose entry could not be written before is entered here, with
        # the tree on its base and the run over, and so is what was put aside.
        self._report_bailouts()
        put_aside.report(self)
        self._remove_scratch_clones()
        self._stamp_report()
        self._summary()
        sys.exit(0)

    def _ensure_report(self) -> None:
        """The report exists from here on — its store, created and committed
        by the driver when the plan loop left none (a slice planned before
        the report existed). Idempotent, so a resume picks one up mid-run
        rather than running without."""
        # Asserted before the store is written, not before the commit: a
        # report created onto the wrong branch and bailed on would be found
        # by the resume and never committed at all.
        self._assert_spec_on_base()
        store = store_path(self.slice_dir)
        try:
            created = init_report(self.slice_dir)
        except ReportError as e:
            raise Bailout("protocol_failure", details=str(e)) from None
        if created:
            self.specs_git("add", str(store))
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: close-out report")
            self.log(f"created {store.name}")
            self._push_spec()

    def _report_bailouts(self) -> None:
        """Every stop of this run becomes an event entry, written by the
        resume that follows it, at its first dispatch (`_spawn`) — the
        first moment the report exists and the stop is known to be over; it
        is committed before that dispatch (`_commit_own_entries`). A resume
        that dispatches nothing writes it at completion.

        A stop the report did not carry left its Events saying the run
        recorded no bail-out beneath a header counting one. Each `bailouts`
        row is marked `reported` once its entry is in, so a stop is written
        exactly once across any number of resumes and every later call
        costs one list filter; a row whose entry could not be written is
        tried again next time."""
        rows = [row for row in self.state.get("bailouts") or []
                if isinstance(row, dict) and not row.get("reported")]
        for row in rows:
            phase = row.get("phase")
            where = (f"in P{phase}" if phase else
                     BAIL_STAGES.get(row.get("run_phase"), "outside any phase"))
            question = bool(row.get("question"))
            # A run role's action (AIWF-266) is a question-class stop of its
            # own words: the run paused on an act outside it.
            action = question and row.get("reason") == "run_action"
            headline = (f"Run paused for an action outside the run {where}"
                        if action else
                        f"Run paused for an operator question {where}"
                        if question else
                        f"Run stopped ({row.get('reason')}) {where}")
            details = str(row.get("details") or "").strip()
            if details:
                quoted = "\n".join(f"> {line}" if line.strip() else ">"
                                   for line in details.splitlines())
                said = ("The action, as the driver recorded it:"
                        if action else
                        "The question, as the driver recorded it:"
                        if question else
                        f"The driver's bail (`{row.get('reason')}`), as it "
                        "recorded it:") + "\n\n" + quoted
            else:
                said = ("The bail record predates the details it keeps now; "
                        "the stop is in full in log.txt.")
            stopped = str(row.get("ts") or "?")[:16].replace("T", " ")
            resumed = loop_basics._now_iso()[:16].replace("T", " ")
            eid = self._report(
                "Notable events", headline,
                f"{said}\n\nStopped {stopped}; resumed {resumed}.",
                consequence=("none the loop acts on — the action was done "
                             "and what was pasted back was in before the run "
                             "resumed where it paused; recorded so the "
                             "report accounts for every stop the run header "
                             "counts." if action else
                             "none the loop acts on — the answer was in "
                             "before the run resumed where it paused; "
                             "recorded so the report accounts for every stop "
                             "the run header counts." if question else
                             "none the loop acts on — what the stop needed "
                             "was settled outside the run before it resumed "
                             "where it stopped; recorded so the report "
                             "accounts for every stop the run header "
                             "counts."),
                provenance="witnessed — the driver's bail record in "
                           "state.json")
            if eid is not None:
                row["reported"] = True
                self._save_state()

    def _render_report(self) -> None:
        """close-out.md and close-out-record.md rendered from the store —
        before the doc phase, at every bail and at completion. Idempotent, and
        never a failure: a report an agent broke is logged, the run goes on."""
        try:
            self.log("close-out rendered: " + render_report(
                self.slice_dir, step=self.state.get("step")))
        except ReportError as e:
            self.log(f"close-out not rendered: {e}")

    def _stamp_report(self) -> None:
        """Render, then the run header from the completed state;
        /dev:run-slice renders once more after it closes the slice. Never a
        failure — the run is done whatever the report's state."""
        self._render_report()
        try:
            self.log(stamp_header(self.slice_dir))
        except ReportError as e:
            self.log(f"close-out header not stamped: {e}")

    def _all_out(self) -> bool:
        """The last look before the run ends: the plan holds no phase to run,
        one added in the push check's nudge included, and Delivery left
        nothing to push."""
        return not (self._has_unfinished_phase() or delivery.owes(self))

    def _bail(self, bail: Bailout) -> None:
        # `run_phase` is left at the stage the run stopped in — that is what
        # `--resume` re-enters in `_run`, instead of replaying the ladder after
        # the phases from the top. The stop itself is on record
        # in `bailouts` and in bailout.json.
        # bailout.json is unlinked on resume; the count lives here so the
        # close-out header can say how often the run stopped, and the details
        # with the stage so the resume can write the stop into the report
        # (`_report_bailouts`).
        # An operator question's document first, so that the records below
        # name it: rendered into the slice's asks/ for the run-slice session
        # to register. One that cannot be written is logged, and the stop
        # stands without it — nothing here may mask the bail.
        self._stand_as_left()
        document = None
        if bail.question:
            try:
                document = str(run_questions.render_question_document(
                    self.slice_dir, bail, self.state.get("step")))
                self.log(f"the question's document: {document}")
            except Exception as e:
                self.log(f"the question's document was not written: {e}")
        payload = {
            "reason": bail.reason,
            "phase": bail.phase,
            "details": bail.details,
            "question": bail.question,
            "document": document,
            # slice-relative: the files the session attaches to the document
            "attach": bail.attach,
            "ts": loop_basics._now_iso(),
        }
        # Before the state's record: a resume that finds that, and no exit
        # after it, puts the question from this file (`_unasked`).
        with open(self.slice_dir / "bailout.json", "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        self.state.setdefault("bailouts", []).append(
            {"reason": bail.reason, "phase": bail.phase,
             "question": bail.question, "ts": payload["ts"],
             "run_phase": self.state.get("run_phase"),
             "details": _clip(bail.details, BAIL_DETAILS_CAP),
             "document": document, "attach": bail.attach,
             **({"about": bail.about} if bail.about else {})})
        self._save_state()
        # The round the resume starts follows this stop.
        track = (f"P{bail.phase}" if bail.phase
                 else BAIL_TRACKS.get(self.state.get("run_phase")))
        if track is not None:
            self._why_next(track, resume_why(bail))
        # After bailout.json, so the header names the stage the run stopped
        # in. The rendered files are left as they are — a bail commits
        # nothing — and nothing here may mask the bail or change its code.
        try:
            self._render_report()
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"close-out not rendered: {why}")
        kind = "OPERATOR QUESTION" if bail.question else "BAIL-OUT"
        self.log(f"{kind} ({bail.reason}): {bail.details[:300]}")
        self.log(f"wrote {self.slice_dir / 'bailout.json'}; "
                 "resume with --resume after resolving")
        print(f"{kind} ({bail.reason}) — see "
              f"{self.slice_dir / 'bailout.json'}", file=sys.stderr)
        sys.exit(4 if bail.question else 3)

    def _stand(self, *args) -> None:
        delivery.stand(self, *args)

    def _stand_as_left(self) -> None:
        """The run's rows beside its repos as it ends or stops
        (`delivery.stand`): what a session committed behind the last step is in
        them, and a run that is over leaves none but for what still waits. One
        that ended before it had looked at its repos, as a refused one, leaves
        what is there. Never a failure: it may not mask the end."""
        try:
            if self._looked:
                self._stand()
        except Exception as e:
            self.log("what waits for a push was not noted beside the run's "
                     f"repos ({getattr(e, 'details', None) or e})")

    def _note_untold(self, stops: list[dict] | None) -> None:
        """The last of `stops`, a question, marked `untold` where the driver
        that put it was interrupted, or killed, before its exit said so: only an
        exit 4 has the session register it. Read before the exit is cleared."""
        last, started = (stops or [{}])[-1], (
            self.state.get("driver") or {}).get("started")
        if last.get("question") and started and (
                self.state.get("exit") or {}).get("code") != 4 \
                and datetime.fromisoformat(last["ts"]) \
                >= datetime.fromisoformat(started):
            last["untold"] = True

    @staticmethod
    def _last_question(state: dict) -> dict | None:
        """The last question on record, whatever stops came behind it."""
        return next((row for row in reversed(state.get("bailouts") or ())
                     if row.get("question")), None)

    def _unasked(self) -> bool:
        """Whether a question is on record that nobody was asked: its driver was
        killed, or interrupted, before an exit 4 put it, which alone has it
        asked. A resume would take what it finds in the plan for the answer. It
        is `untold` on record from here on, until an exit 4 puts it, over any
        number of starts that end before they do."""
        row = self._last_question(self.state)
        if row is None:
            return False
        if row is self.state["bailouts"][-1]:
            self._note_untold(self.state["bailouts"])
        return bool(row.get("untold"))

    def _put_again(self, row: dict) -> None:
        """bailout.json with the question `row` as it was put, where a later
        stop's is there by now."""
        path = self.slice_dir / "bailout.json"
        if (_read_json(path) or {}).get("ts") == row["ts"]:
            return
        path.write_text(json.dumps({
            key: row.get(key) for key in ("reason", "phase", "details",
                                          "question", "document", "attach",
                                          "ts")}, indent=2) + "\n")

    def _halt(self, halt: Halted) -> None:
        """Pilot's halt, met at a safe point, or the account's usage limit,
        met by a session (`UsageLimitHalt`): the stop on record in `halts`
        — where, the limit where it was one, the stage, when — and exit
        EXIT_HALTED. Not a bail: no bailout.json, no close-out render, nothing
        for the report; the run is not over, and `--resume` carries on from
        the stage it stopped in once the file is gone or the limit has
        reset."""
        self._stand_as_left()
        self.state.setdefault("halts", []).append(
            {**halt_facts(halt), "run_phase": self.state.get("run_phase"),
             "ts": loop_basics._now_iso()})
        self._save_state()
        cause, lifts = halt_cause(halt)
        self.log(f"HALTED {halt.where}: {cause} — state.json is current; "
                 f"resume with --resume {lifts}")
        print(f"Halted {halt.where}: {cause} — resume with --resume {lifts}.",
              file=sys.stderr)
        sys.exit(EXIT_HALTED)

    def _summary(self) -> None:
        phases = self.state["phases"]
        try:
            report = "close-out report: " + counts_line(
                entry_counts(self.slice_dir))
        except ReportError:
            report = "close-out report missing"
        lines = [f"slice {self.slice_name} complete: "
                 f"{len(phases)} phase(s) merged, "
                 f"{self.state.get('test_rounds', 0)} acceptance round(s), "
                 + report]
        for pid, ps in phases.items():
            lines.append(
                f"  P{pid}: executor×{ps['executor_rounds']} "
                f"gate×{ps.get('gate_runs', 0)}")
        reviews = (self.state.get("review") or {}).get("runs") or 0
        lines.append(f"  slice review×{reviews}")
        for line in lines:
            self.log(line)
        self.announce(lines[0])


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
                 f"next: python3 {SCRIPT} fixes {os.path.abspath(slice_dir)} "
                 "--detach"]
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
        gate += " (else every other component's own when it runs nothing)"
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
            target = loop._resolve_target(phase.target or "")
            roots[phase.target or ""] = target.git_root
            claimer = None
            if target.gate_argv is None and is_repo_path(target.name):
                claimer = manifest_claimer(phases, index, roots.get)
            where, on_spec = _dry_run_target(loop, target, claimer)
            print(f"{line}\n{where}")
            problem = loop._github_gate_problem(
                target, claimed=claimer is not None)
            if problem:
                errors.append(f"phase P{phase.id}: {problem}")
            # The dry run's alone: the merge takes such a change back out
            # (`_revert_slice_tree`), so a run need not refuse the phase.
            paths = (slice_tree_paths(phase, loop.spec_root.name) if on_spec
                     else [])
            if paths:
                errors.append(f"phase P{phase.id}: "
                              + slice_tree_problem(paths))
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
    # A plan that does not parse is no plan of Refactoring's: its
    # problems are the dry run's verdict.
    if not phases and not errors:
        _dry_run_split(loop, errors)
    holds, hold_errors = parse_push_holds(loop.plan_path.read_text())
    errors.extend(hold_errors)
    for target, why in holds:
        try:
            root = loop._resolve_target(target, held=True).git_root
            print(f"  hold  {target}  root={root}  not pushed: {why}")
        except ValueError as e:
            errors.append(f"push hold `{target}`: {e}")
            print(f"  hold  {target}  INVALID")
    text = loop.plan_path.read_text()
    order = delivery.read_order(loop, text)
    for n, root in enumerate(order.roots, 1):
        print(f"  push {n}  root={root}")
    if order.by_hand:
        print(f"  delivered by hand, by the acceptance session: "
              f"{order.by_hand}")
    targeted = [root for root in roots.values() if root is not None]
    # Said, and no plan problem: what checks a repo is the project's to name.
    for root, why in delivery.unread(loop, targeted).items():
        print(f"  unchecked  root={root}  {why}: its push goes out with no "
              "check read")
    errors.extend(delivery.order_problems(loop, text, targeted))
    # Reported, not a plan problem: a born-planned slice has no report, and
    # the dry run's verdict is on the plan alone.
    for action in prerun_actions(loop.slice_dir):
        if action["struck"]:
            continue
        check = f" (check: {action['check']})" if action["check"] else ""
        print(f"  pre-run  {action['id']}  open — a real run evaluates it "
              f"before it starts{check}: {action['headline']}")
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
