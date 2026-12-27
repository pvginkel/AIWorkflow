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
import copy
import dataclasses
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import textwrap
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks_checks  # noqa: E402
import by_hand  # noqa: E402
import debrief  # noqa: E402
import delivery  # noqa: E402
import driver_config  # noqa: E402
import fixes_delivery  # noqa: E402
import gate_output  # noqa: E402
import github_target  # noqa: E402
import held_elsewhere  # noqa: E402
import history_rewrite  # noqa: E402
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
import red_run  # noqa: E402
import refactor_check  # noqa: E402
import run_questions  # noqa: E402
import run_tail  # noqa: E402
import slice_commits  # noqa: E402
import spec_repo_push  # noqa: E402
import step_lists  # noqa: E402
import take_back  # noqa: E402
from close_out import dispatch_line, verb_usage  # noqa: E402
from close_out_document import render_report, stamp_header  # noqa: E402
from close_out_edits import add_note, strike_entry  # noqa: E402
from close_out_fixes import (  # noqa: E402
    fix_carded,
    fixes_card,
    fixes_landed,
    fixes_view,
    fixes_worklist,
    set_left_out,
    unasked,
)
from close_out_labels import tool_labels  # noqa: E402
from close_out_store import (  # noqa: E402
    ReportError,
    append_entry,
    find_by_headline,
    has_live_entries,
    init_report,
    live_entries,
    prerun_actions,
    record_path,
    report_path,
    store_path,
)
from close_out_text import _join  # noqa: E402
from close_out_worklist import (  # noqa: E402
    counts_line,
    entry_counts,
    owed_before_push,
    owed_before_test,
    worklist,
    worklist_view,
)
from close_out_wrap_up import restore_wrap_up_writes, wrap_up_dropped  # noqa: E402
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
    GATE_FIX_CAP,
    GATE_TIMEOUT,
    GENERATION_CAP,
    LOST_WAIT_CAP,
    MODELS,
    NUDGE_TIMEOUT,
    PAST_REVIEW,
    PUSH_NUDGE_CAP,
    REQUIRED_AGENTS,
    TIMEOUTS,
)
from failed_tests import (  # noqa: E402
    BASE_OUTCOME_LABELS,
    FAILED_TESTS_ENV,
    MAYBE_OLDER,
    RERUN_TESTS_CAP,
    TreeRun,
    failed_tests_env,
    failed_tests_path,
    named_tests_problem,
    read_failed_tests,
    red_on_base,
    red_tests,
    rerun_reds,
    tree_run,
)
from gate_commands import (  # noqa: E402
    DOC_GATE,
    GATE_BASES,
    GATE_ENTRY_OUTCOMES,
    GATE_LINT_OUTCOMES,
    GATE_OUTCOME_LABELS,
    KC_NOTHING_RAN,
    MIGRATION_CHECK_NAME,
    NOTHING_RAN_HINT,
    ON_COMMIT,
    REPO_GATE_ARGV,
    REPO_LINT_ARGV,
    ROOT_COMPONENT,
    SELECTION_HINT,
    SPEC_CHECK_HINT,
    SPEC_CHECK_NAME,
    SWEEP_VERBS,
    WITHOUT,
    DocSelecting,
    ResolvedTarget,
    _ticked,
    component_gate_argv,
    component_lint_argv,
    gate_cmd_key,
    gate_entry_cmds,
    is_test_cmd,
    kc_outcome,
    lint_twin,
    migration_check_argv,
    migration_check_why,
    spec_check_argv,
    sweep_row_outcome,
    touched_components,
)
from gate_output import (  # noqa: E402
    MTIME_SLACK_S,
    TEST_RESULTS_DIR,
    TEST_RESULTS_NAME,
    _file_sig,
    _file_size,
    _inline_kc_full_output,
    _last_line,
    _test_counts,
    copy_fresh_tree,
    fresh_file,
    tests_named,
    tests_skipped,
    tree_sigs,
)
from kc_environment import (  # noqa: E402
    ENV_CONFIG_REL,
    MANIFEST_REL,
    RUN_RELAUNCH,
    SETUP_TIMEOUT,
    MissingTool,
    TargetNotCloned,
    config_services,
    declared_tools,
    kill_text,
    killed_containers,
    killed_label,
    manifest_tools,
    missing_services,
    missing_services_details,
    missing_tools,
    missing_tools_details,
    not_cloned_message,
    oom_killed_bailout,
    unavailable_tool,
)
from kc_session import (  # noqa: E402
    SPAWN_ENV,
    _orchestrator_record,
    _transcript_path,
    spawn_flags,
    swallowed_nudge,
)
from loop_basics import (  # noqa: E402
    _clip,
    _now_hms,
    _one_line,
    _read_json,
    _read_text,
    _today,
    _write_state,
)
from loop_errors import Bailout, FixesLeftOut, FixesSetupFailed, Halted, WrapUpLeftOut  # noqa: E402  # noqa: E402
from loop_git import (  # noqa: E402
    INDEX_LOCK_WAIT,
    MERGE_ATTEMPTS,
    behaviour_unchanged,
    every_changed_file,
    glob_pathspecs,
    overwritten_paths,
    put_tree,
    scratch_clone_findings,
    spec_root_for,
    text_changes,
)
from loop_halts import (  # noqa: E402
    EXIT_HALTED,
    HALT_POLL,
    SESSION_LIMIT_FALLBACK,
    SESSION_LIMIT_GRACE,
    SESSION_LIMIT_MAX_SLEEP,
    UsageLimitHalt,
    halt_cause,
    halt_facts,
    halt_requested,
    halted_said,
    parse_session_limit_reset,
    session_limit_notice,
    usage_limit_notice,
)
from loop_locks import (  # noqa: E402
    DevLock,
    SliceLock,
    ignore_run_lock,
    note_fields,
    recorded_driver_live,
)
from named_commits import (  # noqa: E402
    OutsideCommit,
    OwnCommit,
    _commit_entry,
    review_set_ambiguous,
    review_set_pairs,
)
from plan_digest import (  # noqa: E402
    build_phase_digest,
    build_slice_digest,
    records_without_summary,
    slice_intent,
)
from plan_phases import (  # noqa: E402
    DONE_STAMP_RE,
    Phase,
    append_phase_sections,
    creation_claim,
    is_repo_path,
    manifest_claimer,
    parse_plan,
    phase_ids_after,
    phase_scope,
    phase_section_text,
    plan_size,
    slice_tree_paths,
    slice_tree_problem,
    stamp_phase,
)
from plan_rulings import Ruling, parse_push_holds, parse_rulings  # noqa: E402
from plugin_install import (  # noqa: E402
    TOOLS_DIR,
    assert_plugin_current,
    plugin_version,
    resolve_skills,
)
from red_measurement import (  # noqa: E402
    FLAKE_LABELS,
    _ticked_some,
    doc_measurement_text,
    measurement_sentences,
    measurement_text,
    placed_command,
    placed_test,
    rerun_list_line,
    rerun_mark,
    sweep_measurement,
    sweep_measurement_line,
)
from redact_secrets import RedactionError, is_examined, redact  # noqa: E402
from refactor_split import LEFT_OVER_LABELS, finding_of, finding_record, split_section  # noqa: E402
from review_funding import (  # noqa: E402
    REVIEW_BAR,
    UNRESOLVED_CONSEQUENCE,
    ReviewCall,
    counts_blocking,
    delta_verify,
    raised_line,
    review_call,
    reviewer_round_line,
    writer_resolves,
    writer_round_line,
)
from role_verdicts import (  # noqa: E402
    VERDICTS,
    WRAP_UP_LISTS,
    _protocol_failure_detail,
    _verdict_valid,
    assert_verification_keys,
    failed_criteria,
    handover_problem,
    handover_text,
    owed_verdicts,
    verdict_counts,
    verdict_gaps,
)
from run_prompts import (  # noqa: E402
    CLOSE_OUT_LINE,
    COMMIT_NUDGE_PROMPT,
    EXECUTOR_GATE_FIX_PROMPT,
    EXECUTOR_PROMPT,
    EXECUTOR_REVIEW_FIX_PROMPT,
    GATE_COPIED_LINE,
    GATE_FIXER_LINE,
    GATE_FIXER_PROMPT,
    GATE_MEASUREMENT_LINE,
    GATE_WAIVED_NOTE,
    HELD_WHOLE_ROW,
    LIMIT_LINE,
    LOST_WAIT_PROMPT,
    NEVER_PRINT_NOTE,
    ORIGIN_AHEAD_LINE,
    ORIGIN_TAKEN_HOW,
    ORIGIN_TAKEN_LINE,
    ORIGIN_TAKEN_MIGRATIONS,
    PHILOSOPHY_LINE,
    PLAN_DOC_NUDGE_PROMPT,
    REATTACH_ASIDE,
    REATTACH_GAINED,
    REATTACH_PROMPT,
    REATTACH_TREE,
    REFUTATION_TAG,
    REVIEW_CONTEXT_LINE,
    REVIEW_DIFF_BLOCK,
    REVIEW_EMPTY_ROW,
    REVIEW_HELD_OUT,
    REVIEW_OWN_COMMITS,
    REVIEW_QUESTION_TAG,
    REVIEW_RED_EMPTY_ROW,
    REVIEW_SECRETS_NOTE,
    REVIEW_TARGET_LINE,
    REVIEW_TARGET_NUDGE,
    REVIEW_UNSWEPT_LINE,
    REVIEWER_DELTA_PROMPT,
    REVIEWER_PROMPT,
    VERDICT_NUDGE_PROMPT,
    set_aside_line,
    skill_line,
    skills_named,
)
from run_questions import (  # noqa: E402
    _prerun_ask,
    check_results,
    prerun_status,
    question_renders,
    review_question_ask,
    run_action_ask,
    writer_question_ask,
)
from run_records import (  # noqa: E402
    RunRecords,
    keep_project_rules,
    keep_slice_facts,
    run_records_dir,
    slice_card_and_title,
)
from spec_repo_push import (  # noqa: E402
    SPEC_PUSH_HELP,
    pushing_after,
    settle_spec_push,
    spec_push_refusal,
)
from step_lists import (  # noqa: E402
    BAIL_TRACKS,
    CLOSE_OUT_STEP,
    CLOSE_OUT_STEPS,
    FIXES_LABEL,
    FIXES_PAUSE,
    FIXES_STEP,
    PROGRESS_START,
    STEP_ASIDE,
    USAGE_HALT,
    fixes_ended,
    fixes_launch_steps,
    fixes_unrun,
    publish_as_it_stood,
    publish_pending_first,
    resume_why,
    review_why,
    take_close_out_steps,
)
from sweep_prompts import (  # noqa: E402
    BEFORE_FIXES,
    BEFORE_KNOWN,
    BEFORE_UNKNOWN,
    FIXER_BUILD_AFTER,
    FIXER_BUILD_AGAIN_GREEN,
    FIXER_BUILD_AGAIN_RED,
    FIXER_BUILD_OPENING,
    FIXER_BUILD_UNLISTED,
    FIXER_BUILD_UNSETTLED,
    FIXER_BUILD_WENT,
    FIXER_FIXES_BUILD_OPENING,
    FIXER_FIXES_BUILD_UNSETTLED,
    FIXER_FIXES_OPENING,
    FIXER_FIXES_UNSETTLED,
    FIXER_GATE_AFTER,
    FIXER_GATE_OPENING,
    FIXER_GATE_UNSETTLED,
    FIXER_MINE_ASKED,
    FIXER_MINE_LEFT_OUT,
    FIXER_MINE_PHASE,
    FIXER_RUN_AFTER,
    FIXER_RUN_OPENING,
    FIXER_RUN_UNSETTLED,
    FIXER_RUN_WENT,
    FIXES_WORK_LINE,
    SWEEP_AGAIN_LISTED,
    SWEEP_AGAIN_ONCE,
    SWEEP_AGAIN_PASSED,
    SWEEP_AGAIN_UNREAD,
    SWEEP_AGAIN_WHOLE,
    SWEEP_BLOCK,
    SWEEP_EVERY_ROW,
    SWEEP_EVERY_UNMARKED_ROW,
    SWEEP_EVERY_UNRULED_ROW,
    SWEEP_FIXER_PROMPT,
    SWEEP_GATES_LINE,
    SWEEP_MEASUREMENT_LINE,
    SWEEP_MOVED_LINE,
    SWEEP_NOTED_NOTE,
    SWEEP_RULINGS_NOTE,
    SWEEP_STANCE_NO_GREEN,
    SWEEP_STANCE_NONE,
    SWEEP_STANCE_REVIEW_GREEN,
    SWEEP_STANCE_TEST_GREEN,
    SWEEP_UNLISTED,
    SWEEP_UNRUNNABLE_NOTE,
)
from tail_prompts import (  # noqa: E402
    DOC_AGAIN_BLOCK,
    DOC_HELD_OUT,
    DOC_OPENING,
    DOC_OPENING_AGAIN,
    DOC_PHASE_PROMPT,
    FAILED_CRITERIA_NUDGE_PROMPT,
    FIXES_MADE_BLOCK,
    FIXES_PROMPT,
    FIXES_SHARED_ROW,
    GENERATION_BARS,
    GENERATION_RIDER,
    GENERATION_RIDER_DELIVERED,
    HOLD_BLOCK,
    MECHANICAL_RESIDUE,
    OWN_COMMITS_HEADER,
    PRD_LINE,
    PRD_RULINGS_LINE,
    PUSH_CHECK_LINE,
    PUSH_NUDGE_PROMPT,
    RULINGS_BLOCK,
    RULINGS_PUSH,
    STARTS_LINE,
    STARTS_ROW,
    TEST_LEASE,
    TEST_OPENING,
    TEST_OPENING_BARE,
    TEST_ORIGIN_LEFT,
    TEST_ORIGIN_SWEPT,
    TEST_ORIGIN_TAKEN,
    TEST_ORIGIN_UNSWEPT,
    TEST_PHASE_PROMPT,
    TEST_STAGE_DELIVERED,
    TEST_STAGE_PUSHES,
    VERDICTS_NUDGE_PROMPT,
    WRAP_UP_DIFF_BLOCK,
    WRAP_UP_HOLD_BLOCK,
    WRAP_UP_LANDING_BODY,
    WRAP_UP_LANDING_CONSEQUENCE,
    WRAP_UP_LANDING_PROPOSAL,
    WRAP_UP_LEFT_OUT_CONSEQUENCE,
    WRAP_UP_LEFT_OUT_HEADLINE,
    WRAP_UP_LEFT_OUT_OWED,
    WRAP_UP_NEVER_PRINT_BLOCK,
    WRAP_UP_NEVER_PRINT_ROW,
    WRAP_UP_PROMPT,
)


def tools_waived(root: Path,
                 rulings: list[tuple[Ruling, ResolvedTarget]]) -> bool:
    """Whether plan.md's `## Driver rulings` waive every sweep verb for all
    of the repo at `root` — a gate ruling (test) and accept rulings for lint
    and for build covering each component kc lists, a repo-level ruling
    counting for every component. Then nothing the run must pass needs the
    repo's tools. The repo is the unit, not the component: the scan reads a
    manifest file, not a component's statements, and the full test run
    runs every component of a repo the run touched anyway. A repo kc cannot
    list is held to its tools."""
    if RunLoop._covering(rulings, root, None) is None:
        return False
    try:
        components = kc_environment.load_project_dirs(Path(root))
    except Bailout:
        return False

    def covered(kind: str, verb: str, component: str) -> bool:
        of_kind = [(r, t) for r, t in rulings
                   if r.kind == kind and r.verb == verb]
        return RunLoop._covering(of_kind, root, component) is not None

    return all(covered("gate", "test", c) and covered("accept", "lint", c)
               and covered("accept", "build", c) for c in components)


def tools_check(roots: Sequence[Path],
                rulings: list[tuple[Ruling, ResolvedTarget]],
                host_root: Path, log, relaunch: str = RUN_RELAUNCH
                ) -> str | None:
    """The missing-tools message for `roots` (a bail's `details`), None
    when the pod runs every tool their manifests call — or when it cannot
    say which it runs (logged as a warning, and the check passes). A repo
    the rulings waive whole (`tools_waived`) is not held to its tools."""
    seen: set[Path] = set()
    held = []
    for root in roots:
        key = Path(root).resolve()
        if key not in seen and (key / MANIFEST_REL).is_file():
            seen.add(key)
            held.append(key)
    if not held:
        return None
    try:
        running = kc_environment.running_tools()
    except ValueError as e:
        log(f"warning: tool check skipped — {e}")
        return None
    held = [root for root in held
            if not (missing_tools([root], host_root, running)
                    and tools_waived(root, rulings))]
    missing = missing_tools(held, host_root, running)
    return (missing_tools_details(missing, host_root, relaunch)
            if missing else None)


def services_check(roots: Sequence[Path],
                   rulings: list[tuple[Ruling, ResolvedTarget]],
                   host_root: Path, log, relaunch: str = RUN_RELAUNCH
                   ) -> str | None:
    """The missing-services message for the host when it is among `roots`
    (a bail's `details`), None when the pod runs every service the host's
    environment config declares — or when it cannot say which it runs
    (logged as a warning, and the check passes). Only the host is held
    (AIWF-75, AIWF-131): its config is the pod's, while another Target
    repo's declares services for that repo's own workspace, and nothing in
    it says which its gates use — KubeCoder slice 244 stopped in planning
    over Ansible's terraform-backend-git for a phase editing one sentence of
    Ansible's docs, whose gates never touch it, and PilotProjects'
    pilot-sync, which its gate never uses, put a warning in every start's
    log. Such a repo's services are not read here: they are named to the
    fix round of a gate gone red there (`RunLoop._unrun_services_hint`).
    kc is asked only when the host's config declares a service and the
    rulings do not waive the host whole (`tools_waived`: no gate it must
    pass runs its suites)."""
    host = Path(host_root).resolve()
    if (host not in {Path(root).resolve() for root in roots}
            or not config_services(_read_text(host / ENV_CONFIG_REL))
            or tools_waived(host, rulings)):
        return None
    try:
        running = kc_environment.running_services()
    except ValueError as e:
        log(f"warning: service check skipped — {e}")
        return None
    missing = missing_services([host], host_root, running)
    return (missing_services_details(missing, host_root, relaunch)
            if missing else None)


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

class RunLoop:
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

    # -- state ---------------------------------------------------------------

    def _save_state(self) -> None:
        """state.json, and its whole copy in the run records."""
        self.state["updated_at"] = loop_basics._now_iso()
        _write_state(self.state_path, self.state)
        self._run_records().write("state.json", self.state)

    def _run_records(self) -> RunRecords:
        """The slice's run records (`run_records_dir`), opened at the run's
        first write, which logs where they are kept or that none are; a
        write that fails is logged once (`RunRecords`)."""
        if self._records is None:
            folder = run_records_dir(self.slice_dir)
            self._records = RunRecords(
                folder, lambda line: self.log(
                    f"[records] {line} — the run goes on, and no later "
                    "failure is logged"))
            self.log(f"[records] run records kept in {folder}" if folder
                     else "[records] no run records kept: the installed "
                          "plugin's data folder cannot be told (no "
                          "installed_plugins.json key for it)")
        return self._records

    def _keep_start_facts(self) -> None:
        """At the run's start, in the run records: the slice's card and
        title in its slice.json, and its plan's size where no plan loop
        wrote it (a plan written before the records kept it); and the
        project's file-class rules (`keep_project_rules`). Bookkeeping: it
        never holds up the run."""
        try:
            records = self._run_records()
            size = plan_size(self.slice_dir,
                             [*(self.state.get("appended_phases") or ()),
                              *self._split_ids()])
            keep_slice_facts(records, self.slice_dir,
                             slice_card_and_title(self.slice_dir),
                             if_absent={"plan": size} if size else None)
            keep_project_rules(records, self.cfg)
        except Exception as e:
            self.log(f"[records] the slice's facts not kept ({type(e).__name__}: {e})")

    def _keep_gate(self, stem: str, row: dict, log_path) -> None:
        """A gate the driver ran, in the run records: its history row — or,
        for the merge base's run, which has none, the measurement's record
        of it — with the log it wrote, as `gates/<stem>_<n>.json`
        (`RunRecords.add`). `stem` says what ran it: `P<id>_gate` for a
        phase's gate, `P<id>_regate` for the measurement's re-gate of a red,
        `P<id>_merge-base` for its run on the merge base, `P<id>_rerun-tree`
        and `P<id>_rerun-base` for its runs of the failing tests alone, else
        the row's role."""
        self._run_records().add("gates", stem, {**row, "log": str(log_path)})

    def _record_exit(self, code: int, extra: dict | None = None) -> None:
        """The run's exit code, on disk — written last, after bailout.json,
        whatever the exit. A detached driver's code reaches nobody else.
        Added to state.json as the run last saved it rather than to memory:
        what the run never saved, a resume must not find either. Nothing is
        written for a fresh run refused before it wrote a
        state.json — that would make the next attempt a --resume — and
        nothing here may mask the exit. `extra` goes in the record beside
        the code: the fixes pass's `pass`, which `wait` reads its end lines
        by."""
        if not self._owns_state:
            return
        state = _read_json(self.state_path)
        if state is None:
            return
        at = loop_basics._now_iso()
        # The time the run then stands stopped — a hand-back's wait on the
        # operator above all — is no time of the step it stopped in: its
        # open stretch is banked here, and a resume's clock runs on from it.
        # A fixes pass banks its own step alone: the close-out's clock is
        # the session's, and runs again from the pass's end.
        fixes = (extra or {}).get("pass") == "fixes"
        for held in (state, self.state):
            with contextlib.suppress(Exception):
                if isinstance(held.get("progress"), list):
                    held["progress"] = pilot_steps.bank(held["progress"],
                                                        at)
            with contextlib.suppress(Exception):
                if fixes and isinstance(held.get(CLOSE_OUT_STEPS), list):
                    held[CLOSE_OUT_STEPS] = fixes_ended(
                        fixes_unrun(held[CLOSE_OUT_STEPS], at), at)
        state["exit"] = self.state["exit"] = {"code": code, "ts": at,
                                              **(extra or {})}
        # One that ended before it had looked knows nothing: what the driver
        # before it took down stands, or that there is none.
        if code and self._looked and "stood" not in state:
            with contextlib.suppress(Exception):
                state["stood"] = self.state["stood"] = over_a_stop.take_down(self)
        for held in (state, self.state) if code == 4 else ():
            asked = self._last_question(held)
            if asked:
                asked.pop("untold", None)   # it is put with this exit
        try:
            _write_state(self.state_path, state)
        except OSError as e:
            print(f"warning: the exit record was not written: {e}",
                  file=sys.stderr)
            return
        self._run_records().write("state.json", state)

    def _phase_state(self, phase_id: str) -> dict:
        defaults = {
            "status": "pending", "stage": None, "branch": None,
            "target": None, "executor_rounds": 0, "gate_fix_rounds": 0,
            "gate_runs": 0,
            "gate_green_commit": None, "gate_green_log": None,
            "gate_cmd": None,
            "gate_projects": None,
            "landed": None, "review_set_start": None,
            "review_set_ambiguous_start": None,
        }
        ps = self.state["phases"].setdefault(phase_id, dict(defaults))
        for key, value in defaults.items():
            ps.setdefault(key, value)
        return ps

    def _record(self, phase: str | None, role: str, round_: int,
                outcome: str, summary: str, session: str | None,
                duration_s: int, transcript: str | None = None,
                extra: dict | None = None, started_at: str | None = None,
                dispatch: dict | None = None) -> dict:
        """A history row, appended and saved, and returned. `ts` is when it
        ended; `started_at` when the round or the driver's own work began —
        a dispatched round's from its `dispatch` (`_round_facts`), which
        also gives the `model` and `effort` it ran on and, where it has
        one, its `kind` or its slice review's `cycle_round`. A row no agent produced
        has a null model and effort. `plugin_version` is this process's."""
        dispatch = dispatch or {}
        row = {
            "ts": loop_basics._now_iso(), "phase": phase, "role": role, "round": round_,
            "outcome": outcome, "summary": summary, "session": session,
            "transcript": transcript, "duration_s": duration_s,
            "started_at": started_at or dispatch.get("started_at"),
            "plugin_version": self._plugin_version,
            "model": dispatch.get("model"), "effort": dispatch.get("effort"),
            **{key: dispatch[key] for key in ("kind", "cycle_round")
               if dispatch.get(key)},
            **(extra or {}),
        }
        self.state["history"].append(row)
        self._save_state()
        return row

    @staticmethod
    def _round_facts(role: str, kind: str | None = None,
                     record: dict | None = None,
                     cycle: int | None = None) -> dict:
        """What a dispatched round's history row and in-flight record say of
        its dispatch: `started_at` (None until its first session starts),
        the `model` and `effort` MODELS gives the role, and its `kind`
        or `cycle_round` where it has one. A reattached round's
        `record` — the in-flight record the interrupted round left — wins
        for every one it holds: the round began, and was dispatched,
        there."""
        model, effort = MODELS[role]
        facts = {"started_at": None, "model": model, "effort": effort}
        facts.update({k: v for k, v in (("kind", kind),
                                        ("cycle_round", cycle)) if v})
        for key in ("started_at", "model", "effort", "kind", "cycle_round"):
            if (record or {}).get(key) is not None:
                facts[key] = record[key]
        return facts

    def _debrief(self, role: str, phase: str | None, round_: int,
                 duration_s: int, verdict=None,
                 passed: bool | None = None) -> None:
        """The dispatch's entry in the run's debrief file (debrief.py), under
        the step it ran under: in `progress`, or the fixes pass's in the
        close-out continuation's list."""
        debrief.record(self.debrief_path, self.state.get(self._steps_key),
                       role, round_, duration_s, phase, verdict=verdict,
                       passed=passed)

    def _emit(self, line: str) -> None:
        """All driver/session output lands in <slice>/log.txt; stdout echoes
        it only under --verbose (the log must never flood a caller's
        context)."""
        if self._log_file is None:
            self._log_file = open(self.log_path, "a", buffering=1)
        self._log_file.write(line + "\n")
        if self.verbose:
            print(line, flush=True)

    def log(self, msg: str) -> None:
        self._emit(f"[{_now_hms()}] {msg}")

    def announce(self, msg: str) -> None:
        """One terse timestamped stdout line per major transition — the
        caller's window into a run that otherwise reports only into
        log.txt. Every line lands in the watching session's context: job
        starts and landings only, never detail."""
        print(f"[{_now_hms()}] {msg}", flush=True)

    # -- git -----------------------------------------------------------------

    def git(self, *args: str, root: Path | None = None,
            check: bool = True) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root or self.repo_root,
            capture_output=True, text=True,
        )
        if check and result.returncode != 0:
            raise Bailout(
                "protocol_failure", details=(
                    f"git {' '.join(args)} failed:\n{result.stderr.strip()}"
                ),
            )
        return result.stdout.strip()

    def git_ok(self, *args: str, root: Path | None = None) -> bool:
        """A git query whose whole answer is its exit status — `merge-base
        --is-ancestor`, which prints nothing and says no by exiting 1 (and
        for an object this repo does not have at all, 128)."""
        return subprocess.run(
            ["git", *args], cwd=root or self.repo_root,
            capture_output=True, text=True,
        ).returncode == 0

    def git_raw(self, *args: str, root: Path | None = None,
                check: bool = True) -> str:
        """`git` with its stdout as git wrote it, for the redactor, which
        reads a blob and a diff line by line: `git`'s strip would shift a
        blob's line numbers by its leading blank lines and cut a diff's
        trailing blank context line, and a text-mode read would split a
        line at a lone `\\r`. Decoded per byte the same way on both sides; a
        failure bails as `git`'s check does."""
        result = subprocess.run(
            ["git", *args], cwd=root or self.repo_root, capture_output=True)
        if check and result.returncode != 0:
            raise Bailout(
                "protocol_failure", details=(
                    f"git {' '.join(args)} failed:\n"
                    f"{result.stderr.decode(errors='replace').strip()}"
                ),
            )
        return result.stdout.decode("utf-8", errors="replace")

    def _redact(self, diff: str, base: str, head: str, root: Path,
                phase_id: str | None = None) -> tuple[str, int]:
        """`diff` — taken over `base..head` in `root` — with its Secret data
        stubbed (`redact_secrets.redact`), and how many lines were; the
        blobs are read at both ends of that range. Fail-closed: a diff the
        redactor cannot redact, or a blob it cannot read, is a `redaction`
        stop, and no agent is handed the diff."""
        def blob(side: str, path: str) -> str:
            rev = base if side == "old" else head
            try:
                return self.git_raw("show", f"{rev}:{path}", root=root)
            except Bailout as e:
                raise RedactionError(
                    f"{path} ({side} side): the blob at {rev} could not be "
                    f"read — {e.details}") from None
        try:
            return redact(diff, blob)
        except RedactionError as e:
            raise Bailout(
                "redaction", phase=phase_id,
                details=f"{e} — in {base}..{head} of {root}; the driver "
                        "hands no agent a diff it could not redact") from None

    def specs_git(self, *args: str) -> str:
        """Git in the specs repo (the slice folder's repo) — used only for
        the driver's own plan.md edits (stamps), staged by name: the specs
        repo is one working tree shared by several parallel sessions."""
        return self.git("-C", str(self.slice_dir), *args)

    def _current_branch(self, root: Path) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD", root=root)

    @property
    def spec_root(self) -> Path:
        """The specs repo's root, asked of git once — the slice folder's own
        repo, whichever way the slice was addressed."""
        if self._spec_root is None:
            self._spec_root = Path(
                self.git("rev-parse", "--show-toplevel",
                         root=self.slice_dir)).resolve()
        return self._spec_root

    def _is_spec_root(self, root: Path) -> bool:
        return Path(root).resolve() == self.spec_root

    def _shared_dirs(self) -> set[Path]:
        """The repos kc marks shared (`shared_repo_dirs`), asked once per
        process and recorded in state.json's `shared_repos` — and a resume
        reads the record rather than asking again, so a phase that began in
        a worktree finishes in one. kc not answering is a stop: without the
        answer a phase could branch a shared tree in place."""
        if self._shared is None:
            recorded = self.state.get("shared_repos")
            if isinstance(recorded, list):
                self._shared = {Path(p) for p in recorded
                                if isinstance(p, str)}
            else:
                try:
                    dirs = kc_environment.shared_repo_dirs()
                except ValueError as e:
                    raise Bailout(
                        "protocol_failure",
                        details="which repos of this environment are shared "
                                f"could not be read: {e}") from None
                self._shared = dirs
                self.state["shared_repos"] = sorted(str(p) for p in dirs)
        return self._shared

    def _is_shared(self, root: Path) -> bool:
        return Path(root).resolve() in self._shared_dirs()

    def _works_in_worktree(self, root: Path) -> bool:
        """Whether a phase targeting `root` works in a linked worktree of its
        own rather than on a branch checked out in `root` itself: a repo kc
        marks shared, and the spec repo whether kc marks it or not — the tree
        holding the slice folder is never branched under the run, which
        writes its record there and asserts it on its base before every
        dispatch (`_assert_spec_on_base`)."""
        return self._is_shared(root) or self._is_spec_root(root)

    def _assert_spec_on_base(self) -> None:
        """The specs repo must be on its base branch before anything commits
        there and before any agent is pointed at it — the stamp, the
        driver's report commits, every dispatch. Whatever branch that tree
        sits on is where this run's stamps, plan edits and close-out entries
        land. The run itself never moves it (a phase on it works in a
        worktree), so a tree off its base is a hand checkout, or a run of a
        plugin before 0.9.93, which still branched it in place."""
        base = self._base_branch(self.spec_root)
        cur = self._current_branch(self.spec_root)
        if cur == base:
            return
        raise Bailout(
            "blocked",
            details=f"the spec repo {self.spec_root} is on {cur}, not {base} "
                    "— a hand checkout, or a run of a plugin before 0.9.93, "
                    f"left it there; check out {base} there and resume")

    def _bookkeeping_pathspec(self, root: Path) -> list[str]:
        """The pathspec holding the workflow's own bookkeeping outside a git
        query of the tree that holds the slice folder — empty for every
        other tree, a phase's worktree included.

        The spec repo's checkout carries the driver's live run record
        (log.txt, state.json, phases/**) and every parallel slice's folder
        beside it. None of that is a slice's deliverable — a slice's product
        is code, docs, or the wire contracts, never the workflow's own
        scratch — so the whole `slices/` tree stays out of these queries.
        Uncommitted work under `slices/` is therefore unchecked here too: an
        agent's plan.md edit rides the next stamp commit."""
        spec_root = spec_root_for(self.slice_dir)
        if spec_root is None:
            return []
        try:
            rel = (spec_root / "slices").relative_to(Path(root).resolve())
        except ValueError:
            return []
        return [".", f":(exclude){rel}"]

    def _worktree_dirty(self, root: Path) -> bool:
        pathspec = self._bookkeeping_pathspec(root)
        args = ("status", "--porcelain", *(["--", *pathspec] if pathspec
                                           else []))
        return bool(self.git(*args, root=root))

    def _set_aside(self, phase_id: str, ps: dict, root: Path) -> None:
        """Save what a dead round left uncommitted in `root` before the
        resume's `_reset_tracked` drops it (AIWF-58): SecretRotator slice
        051's P12 writer hit the session cap with its test edits uncommitted,
        the resume reset them away, and the next writer rebuilt them from
        the dead session's transcript.

        Under the phase's `set-aside/`, named for the phase's last
        code-writer round — the one whose work the tree holds, or the gate's
        test-fixer, `fixer-r<N>` for its gate-fix round, where it was the one
        that died (`_drop_fixer_reattach`) — go its patch and copies of its
        untracked files (put_aside.py, `save`), which stay in the tree:
        `reset --hard` leaves them, and so does this. The record in
        `set_aside` reaches the phase's next code-writer
        (`set_aside_line`)."""
        if not self._worktree_dirty(root):
            return
        fixer = (self._dead_fixer[1] if self._dead_fixer
                 and self._dead_fixer[0] == phase_id else None)
        k = ps["executor_rounds"] if fixer is None else fixer
        kept = put_aside.save(
            self, root, self.slice_dir / "phases" / f"P{phase_id}" / "set-aside",
            f"r{k}" if fixer is None else f"fixer-r{k}", phase_id)
        self.log(f"[P{phase_id}] the dead round's uncommitted work set aside "
                 f"before the reset: {kept['patch']}"
                 + (f"; {kept['files']} untracked file(s) copied to "
                    f"{kept['untracked']} (still in the tree)"
                    if kept["files"] else ""))
        ps.setdefault("set_aside", []).append({
            "round": k, **kept,
            **({"by": "test-fixer"} if fixer is not None else {})})
        self._save_state()

    def _reset_tracked(self, root: Path) -> None:
        """Drop a dead round's uncommitted work before redispatching — a
        plain `reset --hard` in a phase's worktree, where nothing but the
        phase writes; a resume sets the work aside first (`_set_aside`).
        Scoped away from the bookkeeping tree where `root` holds it: `reset
        --hard` would take an agent's uncommitted plan.md edit with it (the
        live log and state are untracked, so neither form touches those)."""
        pathspec = self._bookkeeping_pathspec(root)
        if not pathspec:
            self.git("reset", "--hard", "HEAD", root=root)
            return
        self.git("restore", "--source=HEAD", "--staged", "--worktree", "--",
                 *pathspec, root=root)

    def _fetch_origin(self, root: Path) -> None:
        """Refresh a repo's remote-tracking refs — run before an agent is
        pointed at that repo, and before the driver reads `origin/<base>`
        itself.

        Every fetch of a slice's repo that the run loop makes is this one: at a
        phase's start and an acceptance round's, where the driver takes origin
        (`_take_test_origin`), after each push it makes, at the push check, and
        as the fixes pass cuts its branch and takes up its round. The
        driver branches off the LOCAL base branch and ff-merges back into it,
        so without them a repo cloned days ago keeps whatever `origin/<base>`
        came with the clone, and an agent reading that ref reads the day of the
        clone. One run's executor called a sibling-repo commit that had been on
        `origin/main` for a day "absent from origin" and raised a Blocker over
        it. Refs only: a run moves a
        local branch to its origin at a fresh phase's start — the base,
        fast-forwarded where it has no commits of its own, rebased onto
        origin or merged with it where it has diverged and the run pushes it
        (`_sync_base`, `_take_origin`) — the same way before a full test run
        and before the push, where the driver takes origin there
        (`_take_test_origin`)."""
        self.git("fetch", "origin", root=root)

    def _sync_base(self, phase_id: str, root: Path,
                   base: str) -> dict | None:
        """Bring a fresh phase's local base up to `origin/<base>` before its
        branch is cut, when the base is a plain ancestor of it — no commit
        of its own, so none can be lost. Where the base is checked out in
        `root` (a shared repo's checkout included) it is `merge --ff-only`,
        which refuses rather than overwrite a dirty file the commits touch;
        checked out nowhere, `update-ref` against the sha it was read at;
        checked out in another worktree, it is left. A refusal, or a base
        left, is a log line and the branch is cut from the base as it
        stands — never a bail. A base with commits of its own has diverged
        from origin, and is taken onto it where the run pushes it
        (`_take_origin`, whose record of the move this returns; None for
        any other outcome); where it is left, the phase's writer is told
        (`_origin_ahead_line`). Ansible slice 049's P10 was cut from a
        `main` ten commits behind origin, where slice 052 had edited the
        same anchors, and its push needed a hand merge."""
        origin = f"refs/remotes/origin/{base}"
        tip = self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                       check=False)
        if not tip or self.git_ok("merge-base", "--is-ancestor", origin, base,
                                  root=root):
            return None
        behind = self.git("rev-list", "--count", f"{base}..{origin}",
                          root=root)
        if not self.git_ok("merge-base", "--is-ancestor", base, origin,
                           root=root):
            own = self.git("rev-list", "--count", f"{origin}..{base}",
                           root=root)
            return self._take_origin(phase_id, root, base, tip, own, behind)
        holder = next((Path(entry.get("worktree", ""))
                       for entry in self._worktrees(root)
                       if entry.get("branch") == f"refs/heads/{base}"), None)
        noted = self._note_origin(root)
        was = self.git("rev-parse", f"refs/heads/{base}", root=root)
        if holder is None:
            rc, out = self._git_attempt("update-ref", f"refs/heads/{base}",
                                        tip, was, root=root)
        elif holder.resolve() == Path(root).resolve():
            rc, out = self._git_attempt("merge", "--ff-only", tip, root=root)
        else:
            rc, out = 1, f"checked out in {holder}"
        if rc:
            if noted:
                self._forget_origin(root)
            # `merge` prints its `Updating a..b` before it refuses: the
            # reason is git's complaint, not that.
            lines = [line for line in out.splitlines() if line.strip()]
            reason = next((line for line in lines
                           if line.startswith(("error:", "fatal:"))),
                          lines[0] if lines else f"git exited {rc}")
            self.log(f"[P{phase_id}] {base} left {behind} commit(s) behind "
                     f"origin/{base} in {root.name}: {reason}")
            return None
        self.log(f"[P{phase_id}] {base} fast-forwarded {behind} commit(s) to "
                 f"origin/{base} in {root.name}")
        return None

    def _take_origin(self, phase_id: str, root: Path, base: str, tip: str,
                     own: str, behind: str) -> dict | None:
        """Take a moved `origin/<base>` into a fresh phase's diverged base
        before its branch is cut (AIWF-140), and return the move's record —
        `_onto_origin`'s, which every code-writer dispatch of the phase
        carries (ORIGIN_TAKEN_LINE), and `migrations` where the slice's work
        there added some, whose check the phase's gate then owes — or None
        where the base is left, and the phase is cut from it as it stands.

        The base's own commits are the slice's earlier phases, unpushed
        until the slice is written, and origin moving under them used to wait
        for the test phase's push to be rejected: PilotApp slice 036 diverged at P3,
        its migrations from P1 and P5 reused revision ids origin's had, and
        its test phase rebased for 18 minutes over conflicts in 15 or more
        files; slice 031 diverged at P5, and its test phase's rebase took
        29. Taken here instead, each phase is cut from origin as it stands,
        and what is left to take before the push is less, for the driver
        (`_take_test_origin`) or for the backstop, the acceptance session's
        rebase."""
        record, _ = self._onto_origin(phase_id, root, base, tip, own, behind)
        if record is None:
            return None
        # Origin's migrations meeting the slice's own make a collision no
        # phase's diff adds: slice 036's P1 0023 met origin's 0023 at P3's
        # start, and no gate said so until P5 added another. This phase's
        # gate owes the check instead (`_migration_check`).
        owed = self._slice_migrations(root)
        if owed:
            record["migrations"] = owed
            self.log(f"[P{phase_id}] origin taken over the slice's own "
                     f"migrations in {root.name} ({', '.join(owed)}) — this "
                     "phase's gate owes the migration check")
        return record

    def _onto_origin(self, phase_id: str | None, root: Path, base: str,
                     tip: str, own: str, behind: str
                     ) -> tuple[dict | None, str]:
        """Take `origin/<base>`, at `tip`, into the diverged `base` of
        `root` — `own` commits of its own, `behind` of origin's it lacks —
        at the start of phase `phase_id`, or before a full test run or the
        push, with none. Returns the move's record, {how, base, own, behind}, or None
        and why the base is left.

        What is moved is the branch that goes out to `origin/<base>`, which
        in the fixes pass is its own (`_line`).

        A repo of this environment's own is rebased onto origin in place,
        the base checked out and its tree clean — a rewrite of commits
        nothing outside the run has read; the landed ranges of the phases
        merged before keep their shas, which the rewrite leaves readable. A
        shared repo's base is merged with origin in the shared checkout,
        never rebased (the settled rule for a shared tree), and git's
        refusal over another writer's uncommitted file is left as the
        fast-forward's is, never swept. Left with a log line, never a bail:
        the spec repo, which the run pushes after each commit and never
        rebases or merges; a project that never pushes, and a repo the plan
        holds — the slice's commits stay local by ruling there, so there is
        no push for origin to reject; a base checked out anywhere but
        `root`, a dirty tree, a rebase or merge already under way there, and
        the driver's own rebase or merge where git does not finish it, which
        is aborted: conflicts are the acceptance session's to resolve. With no
        phase, an abort that does not put the tree back bails
        `blocked`, since nothing may be swept on a base half taken; a
        phase's start goes on."""
        def left(why: str) -> tuple[None, str]:
            return self._origin_left(phase_id, root, base, own, behind, why)

        if self._is_spec_root(root):
            return left(
                "the run never rebases or merges the spec repo — it pushes "
                "it after each commit, and a push it could not make is "
                "state.json's spec_unpushed")
        if not self.cfg.push:
            return left("the project does not push")
        held = self._held_roots().get(str(root))
        if held is not None:
            return left(f"the plan holds its push ({held})")
        line = self._line(root, base)
        holder = next((Path(entry.get("worktree", ""))
                       for entry in self._worktrees(root)
                       if entry.get("branch") == f"refs/heads/{line}"), None)
        if holder is None or holder.resolve() != Path(root).resolve():
            return left(f"{line} is checked out "
                        + (f"in {holder}" if holder is not None
                           else "nowhere"))
        shared = self._works_in_worktree(root)
        if not shared and self._worktree_dirty(root):
            return left(f"the tree in {root} is dirty")
        # One already under way there is someone else's, and the abort
        # below must only ever be this one's.
        if self._merge_under_way(root):
            return left(f"a rebase or merge is under way in {root}")
        was = self.git("rev-parse", f"refs/heads/{line}", root=root)
        noted = self._note_origin(root)
        if self._pass_repos is None:    # which has a mark of its own
            self.state["taking"] = str(root)
            self._save_state()
        if shared:
            verb, how = "merge", "merged"
            rc, out = self._git_attempt(
                "merge", "-m", f"slice {self.slice_num}: merge origin/{base} "
                + ("before the push" if phase_id is None
                   else f"at P{phase_id}'s start"), tip, root=root)
        else:
            verb, how = "rebase", "rebased"
            rc, out = self._git_attempt("rebase", tip, root=root)
        if rc:
            if self._merge_under_way(root):
                self.git(verb, "--abort", root=root, check=False)
            lines = [line.strip() for line in out.splitlines()
                     if line.strip()]
            conflicts = [line for line in lines if line.startswith("CONFLICT")]
            reason = ("; ".join(conflicts) if conflicts else next(
                (line for line in lines
                 if line.startswith(("error:", "fatal:"))),
                lines[0] if lines else f"git exited {rc}"))
            if phase_id is None and self._merge_under_way(root):
                raise Bailout(
                    "blocked",
                    details=f"the driver's {verb} of {line} with "
                            f"origin/{base} in {root} did not finish "
                            f"({reason}), and `git {verb} --abort` did not "
                            f"put the tree back; put {line} back at "
                            f"{was} there, checked out, and resume")
            self.state.pop("taking", None)
            if noted:
                self._forget_origin(root)
            return left(f"git's {verb} did not finish, and the tree stands "
                        f"as it did ({reason})")
        self.state.pop("taking", None)
        now = self.git("rev-parse", f"refs/heads/{line}", root=root)
        self._move_start(root, was, tip, now, shared)
        slice_commits.leave_base(self, root, base)
        self.log(f"{self._origin_label(phase_id)} {line} and origin/{base} "
                 f"had diverged in {root.name} ({own} commit(s) local, "
                 f"{behind} on origin) — "
                 + (f"origin/{base} merged into {line}" if shared
                    else f"{line} rebased onto origin/{base}")
                 + f", {was[:12]} → {now[:12]}")
        return {"how": how, "base": base, "own": int(own),
                "behind": int(behind)}, ""

    def _end_take(self) -> None:
        """A rebase or a merge of the driver's own that a kill cut short
        (`taking`), taken back as a resume starts: it stood in the way of every
        checkout after it. One that somebody else has under way has no such
        mark, and is left. What is uncommitted there is put aside first, since
        the abort throws it away: the driver rebases a clean tree, so it is
        somebody's edit."""
        root = Path(self.state.pop("taking", None) or "")
        if root.name and root.is_dir() and self._merge_under_way(root):
            verb = "merge" if self._works_in_worktree(root) else "rebase"
            if verb == "rebase":
                put_aside.tree(self, over_a_stop.STEP, root)
            self.git(verb, "--abort", root=root, check=False)
            self.log(f"[origin] the {verb} in {root.name} that the driver was "
                     "killed in is taken back")

    @staticmethod
    def _origin_label(phase_id: str | None) -> str:
        """The log label of a take of origin: its phase's, or `[origin]` where
        it is for a full test run or the push."""
        return "[origin]" if phase_id is None else f"[P{phase_id}]"

    def _origin_left(self, phase_id: str | None, root: Path, base: str,
                     own: str, behind: str, why: str) -> tuple[None, str]:
        """`_onto_origin`'s answer for a base left as it stands, logged."""
        self.log(f"{self._origin_label(phase_id)} {self._line(root, base)} and "
                 f"origin/{base} have diverged in {root.name} ({own} commit(s) "
                 f"local, {behind} on origin) — not moved: {why}")
        return None, why

    def _added_migrations(self, root: Path, between: str) -> list[str]:
        """The files under `.aiworkflowrc`'s `migrations.paths` the commits
        `between` add in `root`."""
        return [name.strip() for name in self.git(
            "diff", "--name-only", "--no-renames", "--diff-filter=A",
            between, "--", *glob_pathspecs(self.cfg.migration_paths),
            root=root, check=False).splitlines() if name.strip()]

    def _slice_migrations(self, root: Path) -> list[str]:
        """The files under `.aiworkflowrc`'s `migrations.paths` the slice's
        merged phases added in `root` (AIWF-140), read from what each made
        there (`slice_commits.made`) — the run's own record of its work, whose
        shas a rebase at a phase start leaves readable. Empty for a repo other
        than the invoking one, and where the project names no check."""
        if Path(root).resolve() != Path(self.repo_root).resolve() \
                or not self.cfg.migration_paths \
                or not self.cfg.migration_check:
            return []
        found: list[str] = []
        for at in slice_commits.made(self):
            if at.root.resolve() != Path(root).resolve():
                continue
            found += [name for name in self._added_migrations(
                root, f"{at.base}..{at.head}") if name not in found]
        return found

    def _merge_under_way(self, root: Path) -> bool:
        """Whether a rebase or a merge stands unfinished in `root`'s tree —
        git's state for it in the tree's own git dir."""
        for name in ("rebase-merge", "rebase-apply", "MERGE_HEAD"):
            path = Path(self.git("rev-parse", "--git-path", name, root=root))
            if (path if path.is_absolute() else Path(root) / path).exists():
                return True
        return False

    @staticmethod
    def _origin_taken_line(ps: dict) -> str:
        """ORIGIN_TAKEN_LINE when the phase's fresh start took origin into
        its base (`_take_origin`), else empty — closed by
        ORIGIN_TAKEN_MIGRATIONS where it took origin over the slice's own
        migrations."""
        taken = ps.get("origin_taken")
        if not isinstance(taken, dict) \
                or taken.get("how") not in ORIGIN_TAKEN_HOW:
            return ""
        base = taken.get("base")
        line = ORIGIN_TAKEN_LINE.format(
            base=base, behind=taken.get("behind"), own=taken.get("own"),
            how=ORIGIN_TAKEN_HOW[taken["how"]].format(base=base))
        owed = RunLoop._owed_migrations(ps)
        if owed:
            line += ORIGIN_TAKEN_MIGRATIONS.format(migrations=_ticked(owed))
        return line

    @staticmethod
    def _owed_migrations(ps: dict) -> list[str]:
        """The slice's own migrations the phase's start took origin over
        (`_take_origin`), whose check the phase's gate owes — empty where it
        took none, or took nothing."""
        taken = ps.get("origin_taken")
        owed = taken.get("migrations") if isinstance(taken, dict) else None
        if not isinstance(owed, list):
            return []
        return [m for m in owed if isinstance(m, str) and m]

    def _origin_ahead_line(self, phase: Phase, root: Path, base: str) -> str:
        """ORIGIN_AHEAD_LINE when `origin/<base>` holds commits the local base
        lacks — diverged, a fast-forward skipped, or a resume after origin
        moved — else empty. Of what origin changed since the merge base, it
        names the paths the phase's own section of the plan names word for
        word."""
        origin = f"refs/remotes/origin/{base}"
        if not self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                        check=False):
            return ""
        ahead = int(self.git("rev-list", "--count", f"{base}..{origin}",
                             root=root) or 0)
        if not ahead:
            return ""
        own = int(self.git("rev-list", "--count", f"{origin}..{base}",
                           root=root) or 0)
        text = "\n".join([phase.title, *phase.body])
        named = [path for path in self.git(
            "diff", "--name-only", f"{base}...{origin}",
            root=root).splitlines() if path and path in text]
        if named:
            shown = ", ".join(f"`{path}`" for path in named[:20])
            if len(named) > 20:
                shown += f" and {len(named) - 20} more"
            touches = f"they touch {shown}, which this phase names"
        else:
            touches = "none of the files they touch is named in this phase"
        return ORIGIN_AHEAD_LINE.format(
            base=base, ahead=ahead, touches=touches,
            own=(f", which has {own} commit(s) of its own origin lacks"
                 if own else ""))

    def _touched_roots(self) -> list[tuple[Path, str]]:
        """Every repo this slice has touched, with the base branch it was
        recorded at. `state["bases"]` is the run's own record of what the
        slice touched — better input than a re-parse of the plan's `Target:`
        lines. The spec repo is left out: its commits are the slice's own
        record, the run pushes them itself (`_push_spec`), and nothing
        deploys from them. It is in `bases` on every run, phase target or
        not — the branch check records it there. While the fixes pass
        delivers, the repos it has commits in alone (`_pass_repos`)."""
        if self._pass_repos is not None:
            return [(Path(key), info["base"])
                    for key, info in sorted(self._pass_repos.items())]
        return [(Path(key), base)
                for key, base in sorted(self.state["bases"].items())
                if not self._is_spec_root(Path(key))]

    def _line(self, root: Path, base: str) -> str:
        """The branch of `root` that holds what goes out to `origin/<base>`:
        the base itself, or, while the fixes pass delivers, the pass's own
        branch there (fixes_delivery.py)."""
        info = (self._pass_repos or {}).get(str(root)) or {}
        return info.get("branch") or base

    def _push_holds(self, text: str) -> tuple[dict[str, str], list[str]]:
        """(repo root → why the plan holds its push, structure errors).
        Roots are keyed as `state["bases"]` keys them, so the push check and
        the doc phase can look a repo up directly."""
        holds, errors = parse_push_holds(text)
        resolved: dict[str, str] = {}
        for target, why in holds:
            try:
                root = self._resolve_target(target, held=True).git_root
            except ValueError as e:
                errors.append(f"push hold `{target}`: {e}")
                continue
            resolved[str(root)] = why
        return resolved, errors

    def _held_roots(self) -> dict[str, str]:
        """The holds as the plan stands right now — re-read per call, so a
        hold the operator adds while the run sits at a bail takes effect on
        resume. Unresolvable entries drop out here and come back as plan
        structure errors from `_load_plan`."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return {}
        return self._push_holds(text)[0]

    def _hold_block(self, template: str = HOLD_BLOCK) -> str:
        """The held repos as Acceptance's dispatch carries them. The
        plan says it too, but the procedure doc that dispatch executes says
        `push`, and a deterministic fact outranks a section the agent has to
        find. The wrap-up's dispatch names the same rows in its own words
        (`WRAP_UP_HOLD_BLOCK`)."""
        try:
            holds, _ = parse_push_holds(self.plan_path.read_text())
        except OSError:
            return ""
        if not holds:
            return ""
        return template.format(
            rows="\n".join(f"  - {t} — {why}" for t, why in holds))

    # -- driver rulings --------------------------------------------------------
    # `## Driver rulings` is the operator overriding one of the loop's fixed
    # rules for one target — a gate the environment cannot run, a red that
    # predates the slice, prd for a repo the slice must roll. Read like the
    # push holds: re-read from the plan at every point of use, so a ruling
    # added while the run sits at a bail takes effect on resume.

    def _rulings(self, text: str
                 ) -> tuple[list[tuple[Ruling, ResolvedTarget]], list[str]]:
        """(each ruling with its resolved target, structure errors) — an
        unresolvable target is an error, as for a push hold. One that names a
        slice review and no target is in neither list (`_review_ruling` reads
        it)."""
        rulings, errors = parse_rulings(text)
        resolved: list[tuple[Ruling, ResolvedTarget]] = []
        for ruling in rulings:
            if ruling.review is not None:
                continue
            try:
                resolved.append((ruling, self._ruled_target(ruling.target)))
            except ValueError as e:
                errors.append(f"driver ruling `{ruling.key}`: {e}")
        return resolved, errors

    def _ruled_target(self, target: str) -> ResolvedTarget:
        """What a ruling's target covers: a phase's `Target:`, or one
        component of a repo, `../Repo:component`, which a `Target:` never
        needs. A component whose name another repo has too can otherwise be
        ruled on only with every suite of its repo (`_row_ruled`)."""
        path, _, component = target.rpartition(":")
        if not path or not is_repo_path(path):
            return self._resolve_target(target, ruled=True)
        root = self._resolve_target(path).git_root
        try:
            listed = kc_environment.load_project_dirs(root)
        except Bailout as e:
            raise ValueError(e.details) from None
        if component not in listed:
            raise ValueError(f"`{component}` is no `kc project list` "
                             f"component of {root}")
        return ResolvedTarget(component, "project", root,
                              component_gate_argv(component), root)

    def _current_rulings(self) -> list[tuple[Ruling, ResolvedTarget]]:
        """The rulings as the plan stands right now. Unresolvable entries
        drop out here and come back as plan structure errors from
        `_load_plan`. An accept ruling has no say in the fixes pass: the
        operator let the slice go on to its push with that red, and a red of
        that suite behind it is another."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return []
        return [(r, t) for r, t in self._rulings(text)[0]
                if self._pass_repos is None or r.kind != "accept"]

    def _review_ruling(self, kind: str, review: int) -> Ruling | None:
        """The ruling of `kind` for slice review `review` as the plan stands
        right now, if any. With a `proceed` the slice goes on, its findings
        recorded, where that review would ask the operator; a `rewrite` says
        which of them were taken out of their commits. Read at every
        point of use, so the answer the run-slice session writes while the
        run sits at the question takes effect on resume — and a `proceed`
        written before the review ran answers it before it is asked."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return None
        return next((r for r in parse_rulings(text)[0]
                     if r.kind == kind and r.review == review), None)

    @staticmethod
    def _covering(rulings: list[tuple[Ruling, ResolvedTarget]], root,
                  component: str | None) -> Ruling | None:
        """The ruling among `rulings` that covers `component` of the repo at
        `root` — one naming that component first, then a repo-level one. A
        None component is the whole repo, which any ruling in it covers: its
        gate runs every component's tests, so a component's waiver cannot be
        isolated from it, and running it anyway would redden on exactly the
        red the operator ruled on."""
        here = Path(root).resolve()
        matches = [(r, t) for r, t in rulings
                   if Path(t.git_root).resolve() == here
                   and (t.kind == "sibling" or component is None
                        or t.name == component)]
        named = [r for r, t in matches if t.kind == "project"]
        return (named or [r for r, _ in matches] or [None])[0]

    def _gate_ruling(self, target: ResolvedTarget) -> Ruling | None:
        """The gate ruling that waives this phase target's gate, if any."""
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        return self._covering(
            gates, target.git_root,
            target.name if target.kind == "project" else None)

    def _gate_waived_note(self, target: ResolvedTarget) -> str:
        """The executor's line when its target's gate is waived — empty
        otherwise."""
        ruling = self._gate_ruling(target)
        if ruling is None:
            return ""
        return GATE_WAIVED_NOTE.format(target=target.name,
                                       substitute=ruling.substitute_text,
                                       why=ruling.why)

    def _rulings_block(self, pushes: bool) -> str:
        """The gate rulings as Acceptance's dispatch carries them: the
        substitute is the evidence it cites, and it is the one to find out
        whether that substitute ran. `pushes` says that a push one needs is
        that session's."""
        gates = [r for r, _ in self._current_rulings() if r.kind == "gate"]
        if not gates:
            return ""
        return RULINGS_BLOCK.format(
            push=RULINGS_PUSH if pushes else "", rows="\n".join(
                f"  - {r.target} — substitute: {r.substitute_text} — {r.why}"
                for r in gates))

    def _prd_line(self) -> tuple[str, list[Ruling]]:
        """Acceptance's prd line, and the prd rulings it states."""
        prd = [r for r, _ in self._current_rulings() if r.kind == "prd"]
        if not prd:
            return PRD_LINE, []
        return PRD_RULINGS_LINE.format(rows="\n".join(
            f"  - {r.target} — {r.why}" for r in prd)), prd

    def _report_ruling(self, ruling: Ruling, where: str) -> None:
        """A ruling the run applied, entered in the close-out report once per
        run — the first time it changed what the driver did. Deduped across
        resumes in state.json, as `_report_hold` dedupes holds — marked once
        the write is over, so a write an operator's edit stopped is the
        resume's to make."""
        reported = self.state.setdefault("rulings_reported", [])
        if ruling.key in reported:
            return
        body = f"`plan.md`'s `## Driver rulings` section: `{ruling.text}`"
        if ruling.kind == "gate":
            headline = (f"Gate waived by ruling: {ruling.target} — "
                        f"{ruling.substitute_text}")
            consequence = (f"the driver never verified {ruling.target}'s "
                           "tests in this run; "
                           + ("the substitute's result is the only evidence."
                              if ruling.substitute else
                              "the ruling names no substitute, so nothing "
                              "did."))
        elif ruling.kind == "accept":
            headline = (f"Red row accepted by ruling: {ruling.target} "
                        f"{ruling.verb}")
            # First met at a phase gate, the lint was not run (AIWF-105):
            # nothing has shown it red, nor clean.
            consequence = (
                f"`kc project {ruling.verb}` for {ruling.target} was not run "
                "at the phase gate, on the ruling; nothing in this run has "
                "shown it clean." if where == "phase gate" else
                f"`kc project {ruling.verb}` is red for {ruling.target} in "
                "the tree this slice leaves; the driver let it through on "
                "the ruling.")
        else:
            headline = f"prd authorized by ruling: {ruling.target}"
            consequence = ("the acceptance session was told that running "
                           f"{ruling.target}'s promotion pipeline is its own; "
                           "what it did there is in its verdict and "
                           "verification.json.")
        self._report("Notable events", headline, body,
                      consequence=consequence,
                      provenance=f"witnessed — the driver's {where}, against "
                                 "`plan.md`'s `## Driver rulings`")
        reported.append(ruling.key)
        self._save_state()

    def _base_branch(self, root: Path) -> str:
        """The base branch of a target repo, recorded the first time the loop
        touches that repo (the invoking repo is recorded at init): the one it
        stood on as the run first saw it (`slice_commits.watch`), since a branch
        that somebody has checked out there meanwhile is their own.

        A `phase/` branch is never a base. It is another run's, left checked
        out where that run bailed, and recording it would have this run cut
        its branches from that work and fast-forward its own into it — the
        two slices silently welded together. Nor is a detached head, or a branch
        with no upstream (`slice_commits.no_base`)."""
        key = str(root)
        if key not in self.state["bases"]:
            base = slice_commits.seen_base(self, root) \
                or self._current_branch(root)
            if base.startswith("phase/"):
                raise self._anothers(root, base, "its base branch")
            why = None if self._is_spec_root(root) \
                else slice_commits.no_base(self, root, base)
            if why:
                raise Bailout(
                    "blocked",
                    details=f"the run has no base to work from in {root}: "
                            f"{why}. Check out there the branch that the "
                            "slice's commits are to go on, one with an "
                            "upstream, then resume")
            self.state["bases"][key] = base
            self._save_state()
        return self.state["bases"][key]

    @staticmethod
    def _anothers(root: Path, branch: str, base: str) -> Bailout:
        """The stop on a checkout that stands on another run's branch, with
        whose turn it is."""
        num, _, step = branch.removeprefix("phase/").partition("-")
        whose = ((f"the fixes pass of slice {num} is at work there, or stopped "
                  "in a test-fixer's round. Take that pass up first "
                  "(`run_loop.py fixes <its slice>`)")
                 if step.startswith("fixes") else
                 f"the run of slice {num} left it there as it stopped. Take that "
                 f"run up first, or check {base} out there where it is over")
        return Bailout(
            "blocked",
            details=f"{root} is on {branch}, another run's branch, so what this "
                    f"run did there would be done on that one's work: {whose}, "
                    "then resume")

    def _assert_own_checkouts(self, roots: Iterable[Path] | None = None
                              ) -> None:
        """Every repo of the run's, or each of `roots`, on its base or on a
        branch of this run's own. A stop can stand for days, and a slice's fixes
        pass takes its branch in the same checkouts meanwhile: a gate, a session
        or a commit of this run's would go by that one's commits and edits as
        its own base."""
        for root, base in self._touched_roots() if roots is None else [
                (root, self._base_branch(root)) for root in roots]:
            if self._is_shared(root) or not (root / ".git").exists():
                continue
            cur = self._current_branch(root)
            if cur.startswith("phase/") \
                    and not cur.startswith(f"phase/{self.slice_num}-"):
                raise self._anothers(root, cur, base)

    def _touch(self, phase_id: str, root: Path, sha: str) -> str | None:
        """A repo the phase committed `sha` in beside its Target, one of the
        run's from here on: it has its place in the full test run, the gates and
        the pushes as any other. None, or why it cannot be: its base, by the rule
        of `_base_branch`, is none, has not got the commit or has no origin to go
        out to; or, where no phase targets the repo, it holds what somebody made
        before the phase and has not pushed, which the push would take along. A
        repo that a phase targets may be ahead, as preflight lets it."""
        here = Path(root).resolve()
        if self._is_spec_root(root) or here in {
                Path(key).resolve() for key in self.state["bases"]}:
            return None
        base = slice_commits.seen_base(self, root) \
            or self._current_branch(root)
        if "origin" not in self.git("remote", root=root).split():
            return "that repo has no `origin`"
        why = slice_commits.no_base(self, root, base)
        if why is None and not self._work_is_in(base, sha, root):
            why = f"it is not on {base}, that repo's base"
        if why is None and here not in {
                Path(key).resolve()
                for key in self.state.get("target_roots") or ()}:
            why = self._waits_there(phase_id, root, base)
        if why is None:
            self.state["bases"][str(root)] = base
            self._save_state()
        return why

    def _waits_there(self, phase_id: str, root: Path, base: str) -> str | None:
        """Why a push of `base` would take out what is not the phase's: the
        commits it has over origin that were made before the phase began. Any
        branch of origin's counts, since `base` may have none there yet."""
        try:
            self._fetch_origin(root)
        except Bailout as e:
            self.log(f"[P{phase_id}] origin not fetched in {root.name}, so what "
                     "waits there is told by the refs it has — "
                     + " ".join(e.details.split())[:300])
        older = [f"`{c.sha[:12]}` {c.subject}" for c in slice_commits.log(
                     self, root, base, "--not", "--remotes=origin")
                 if self._older_than_phase(phase_id, root, c.sha)]
        if not older:
            return None
        return (f"{base} there has {len(older)} commit(s) that origin lacks and "
                "that were made before the phase, which would go out with it: "
                + "; ".join(older[:5])
                + (f"; {len(older) - 5} more" if len(older) > 5 else ""))

    def _restore_bases(self) -> None:
        """Put every repo the run touched back on its base branch — run at a
        bail, before the bail record is written.

        A bail is decided after the session that caused it has ended, and
        every resume path checks the branch it needs out again itself, so the
        tree is simply left the way the run found it. A shared repo needs
        nothing here: its phase works in a worktree of its own, which the
        bail leaves for the resume, and the shared checkout never left its
        base. A repo with uncommitted work is left alone: a checkout would
        carry or drop it, and the resume sets it aside before it resets the
        branch (`_set_aside`, put_aside.py). So is a branch this run did not
        create — the only branches it checks out are its own `phase/<slice>-…`, and
        anything else under it is a parallel session's business, not a tree
        state to undo. Nothing here may mask the bail, so a git failure is
        logged and swallowed — naming the branch the tree stays on, since
        that is then not its base."""
        mine = f"phase/{self.slice_num}-"
        for key, base in sorted(self.state.get("bases", {}).items()):
            root = Path(key)
            cur = None
            try:
                cur = self._current_branch(root)
                if cur == base:
                    continue
                if not cur.startswith(mine):
                    self.log(f"[bail] {root.name}: left on {cur}, which this "
                             "run did not check out — not touched")
                    continue
                if self._worktree_dirty(root):
                    self.log(f"[bail] {root.name}: left on {cur} with "
                             "uncommitted work — not touched")
                    continue
                self.git("checkout", base, root=root)
                self.log(f"[bail] {root.name}: left on {cur}, checked {base} "
                         "back out")
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[bail] {root.name}: could not check {base} back "
                         f"out ({why})"
                         + (f" — the tree stays on {cur}; check {base} out "
                            "there by hand" if cur else ""))

    # -- plan ----------------------------------------------------------------

    def _load_plan(self) -> list[Phase]:
        """Parse the plan; on structure errors, nudge the session that
        produced them, then re-parse. A plan still broken after the nudge —
        or broken with no session to nudge (the operator's own edit) — is an
        operator question, not a crash. A pending phase's Target that the
        environment declares and has not cloned is neither: it bails
        `target_not_cloned` at once, an error the launching session can fix
        (clone, `kc project setup`, `--resume`) without touching the plan.

        The component set is re-read first, every load. A phase may register
        a NEW component in the manifest, and the run's opening snapshot would
        call that name invalid for the rest of the run — every re-parse
        re-resolves every `Target:` against it. Slice 181 stood up a second
        Node project and had to fake its phases onto an existing component
        with hand-run gates (#746). This method runs at every `_run_phases`
        iteration, i.e. after every phase merge, so resolution sees the
        manifest as it stands. A failing load bails exactly as run()'s
        opening one does. The sibling repos' sets are dropped with it and
        re-read on the first Target that needs them — a phase may register
        a component in a sibling just the same."""
        self.project_dirs = kc_environment.load_project_dirs(self.repo_root)
        self._sibling_owners = None
        for attempt in (1, 2):
            try:
                text = self.plan_path.read_text()
            except OSError as e:
                raise Bailout("plan_unreadable", details=str(e)) from None
            phases, errors = parse_plan(text)
            errors.extend(self._vanished_phases(phases))
            roots, target_errors, not_cloned = self._plan_targets(phases)
            if not_cloned:
                # Before the nudge, whatever else is wrong: no session can
                # clone the repo, and asked to fix the plan it would edit a
                # Target that was right.
                raise Bailout(
                    "target_not_cloned",
                    details="the plan is fine, but a Target names a repo "
                            "this environment declares and has not cloned:\n"
                            + "\n".join(f"- {e}" for e in not_cloned))
            errors.extend(target_errors)
            errors.extend(self._push_holds(text)[1])
            errors.extend(delivery.read_order(self, text).errors)
            errors.extend(self._rulings(text)[1])
            if not errors:
                self._track_phases(phases)
                self._sync_progress(phases)
                self._track_target_roots(roots)
                return phases
            session, role = self._last_session()
            if attempt == 1 and session:
                self.log("plan doc unparseable — nudging the session that "
                         f"last edited it ({session}): " + "; ".join(errors))
                self._nudge(
                    PLAN_DOC_NUDGE_PROMPT.format(
                        plan_path=self.plan_path,
                        problems="\n".join(f"- {e}" for e in errors)),
                    self.repo_root, session, "[plan-doc]", role)
                continue
            raise Bailout(
                "plan_doc", question=True,
                details="the plan doc needs a fix only you can make:\n"
                        + "\n".join(f"- {e}" for e in errors))
        raise AssertionError("unreachable")

    def _vanished_phases(self, phases: list[Phase]) -> list[str]:
        present = {p.id for p in phases}
        return [f"phase P{pid} vanished from the plan (it is tracked in "
                "state.json; restore it or its heading)"
                for pid in self.state.get("known_phases", [])
                if pid not in present]

    def _plan_targets(self, phases: list[Phase]
                      ) -> tuple[list[str], list[str], list[str]]:
        """(the repo roots the pending phases' Targets resolve to, sorted and
        unique, errors, not cloned). An error is a pending phase whose Target
        does not resolve — unless the plan says a phase creates it and that
        phase has not run yet, which is no error and no root — or would land
        in the wrong repo (`_pending_root`). A Target the environment declares
        and has not cloned (TargetNotCloned) is no plan error either: it goes
        in the third list, in the same `phase P<id>:` form, for `_load_plan`
        to stop on."""
        roots: set[str] = set()
        errors = []
        not_cloned = []
        for index, phase in enumerate(phases):
            if phase.done or not phase.target:
                continue
            try:
                root = self._pending_root(phases, index)
            except ValueError as e:
                (not_cloned if isinstance(e, TargetNotCloned)
                 else errors).append(f"phase P{phase.id}: {e}")
                continue
            if root is not None:
                roots.add(str(root))
        return sorted(roots), errors, not_cloned

    def _pending_root(self, phases: list[Phase], index: int) -> Path | None:
        """The repo root pending phase `index`'s Target resolves to as the
        plan stands, None for a component a phase has still to create.
        Raises ValueError, a fix-it message, for one that does not resolve.

        A name the plan declares and another repo already has
        (`_creates_clash`) fails every dry run. The run goes on where the
        name is the invoking repo's by the time the phase runs, since that
        repo's component shadows any sibling's: it has the name already, as
        the Target of a fix phase the driver appends may, or a phase that
        runs first, this one or an earlier, creates it there. Anywhere else
        the phase would land in a sibling, and the run stops: a phase stamped
        done whose component never appeared here is one such (AIWF-332)."""
        clash = self._creates_clash(phases, index)
        if clash is not None:
            claimer, home, having = clash
            here = self.repo_root.resolve()
            if having == [here] or (home == here and not claimer.done
                                    and claimer in phases[:index + 1]):
                return self.repo_root
            raise ValueError(self._clash_problem(phases[index], *clash))
        phase = phases[index]
        try:
            return self._resolve_target(
                phase.target or "", creates=phase.creates).git_root
        except held_elsewhere.FilesElsewhere:
            raise
        except ValueError:
            creator, false_claim = creation_claim(phases, index)
            if creator is not None:
                return None
            if false_claim:
                raise ValueError(false_claim) from None
            raise

    def _tool_roots(self) -> list[Path]:
        """The repos whose tools the run needs: each pending phase's Target
        repo, resolved as `_plan_targets` resolves it (a target a phase
        still has to create, or one that does not resolve — a plan problem
        `_load_plan` reports — is skipped), plus the code repos of the run's
        `bases`, which the full test run covers (a resume's are on disk).
        A dry run holds no state of its own and reads the run's."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            phases = []
        roots: list[Path] = []
        for index, phase in enumerate(phases):
            if phase.done or not phase.target:
                continue
            try:
                root = self._pending_root(phases, index)
            except ValueError:
                continue
            if root is not None:
                roots.append(root)
        state = self.state or _read_json(self.state_path)
        bases = state.get("bases") if isinstance(state, dict) else None
        roots.extend(Path(key) for key in sorted(bases or {})
                     if not self._is_spec_root(Path(key)))
        return roots

    def _assert_prerun(self) -> None:
        """The actions the run needs before it starts (AIWF-88,
        `prerun_status`), before any dispatch, fresh and resumed alike: one
        whose checks all hold is struck by the driver, which says so; any
        still open bails `prerun_action`, an operator question whose
        document is an `action` per open one. Once every one is met, their
        ids are kept in `prerun_held` and never evaluated again — the checks
        gate the start, and the run that started owns what it found."""
        held = self.state.setdefault("prerun_held", [])
        status = prerun_status(self.slice_dir, self.repo_root, self.spec_root,
                               skip=held)
        for action in status:
            if not (action["met"] and action["results"] and not action["struck"]):
                continue
            checked = "; ".join(check for check, _, _ in action["results"])
            try:
                strike_entry(self.slice_dir, action["id"],
                             f"its checks hold: {checked}", by="the run loop")
                self.log(f"pre-run {action['id']} struck: its checks hold "
                         f"({checked})")
            except ReportError as e:
                self.log(f"pre-run {action['id']} met but not struck ({e})")
        open_ = [a for a in status if not a["met"]]
        if open_:
            lines = []
            for a in open_:
                why = "; ".join(f"`{c}` — {w}" for c, ok, w in a["results"] if not ok) \
                    or "no check shows it done, and nobody struck it"
                lines.append(f"- {a['id']} — {a['headline']}: {why}")
            raise Bailout(
                "prerun_action", question=True,
                details=f"{len(open_)} action(s) owed before this run are not "
                        "done:\n" + "\n".join(lines),
                asks=[_prerun_ask(a) for a in open_])
        held.extend(a["id"] for a in status)
        self._save_state()

    def _missing_tools(self) -> str | None:
        """The missing-tools message for this run's repos (`tools_check`),
        None when the pod runs every tool they call."""
        return tools_check(self._tool_roots(), self._current_rulings(),
                           self.repo_root, self.log)

    def _assert_tools(self) -> None:
        """Bail `missing_tools` (an operator question) while a repo the run
        needs calls a tool container this pod does not run. Asked here, not
        met at the gate: a code-writer handed a gate that cannot run spends
        its session finding that out, and the fix restarts the
        environment."""
        details = self._missing_tools()
        if details:
            raise Bailout("missing_tools", question=True, details=details)

    def _missing_services(self) -> str | None:
        """The missing-services message for this run's repos
        (`services_check`, over `_tool_roots`: the host alone is held), None
        when the pod runs every service the host's environment config
        declares."""
        return services_check(self._tool_roots(), self._current_rulings(),
                              self.repo_root, self.log)

    def _assert_services(self) -> None:
        """Bail `missing_services` (an operator question) while the host
        repo the run needs declares a service this pod does not run —
        `_assert_tools`' reason, for a suite that reaches postgres on
        localhost instead of a sidecar through cexec. Another repo's are
        named to the fix round of a gate gone red there
        (`_unrun_services_hint`)."""
        details = self._missing_services()
        if details:
            raise Bailout("missing_services", question=True, details=details)

    def _setup_targets(self) -> None:
        """`kc project setup` once in each repo the run needs
        (`_tool_roots`) that carries a kc manifest, before the first
        dispatch — fresh and resumed alike. A gate that fails on install
        state rather than the change sends an executor into fix rounds on
        code that is fine: Architecture slice 034 P11 met `No module named
        'click'` (a sibling Target never set up), KubeCoder slice 238 P1 `No
        module named 'croniter'` (a venv behind its lockfile), and `kc
        project setup` fixed both in about a minute. A red or timed-out
        setup warns and the run goes on — the phase gate decides; exit 3 is
        a repo that defines no setup. SETUP_TIMEOUT bounds a hung setup to
        15 minutes per repo."""
        self._setup_repos(self._tool_roots())

    def _setup_repos(self, roots: Iterable[Path]) -> None:
        """`kc project setup` in each of `roots` with a kc manifest, once
        (`_setup_targets`), and once a tree: a repo this driver last set up on
        the tree that is checked out there now is passed over, whatever that
        setup came to. So whoever is about to have a session or a gate work in
        a repo can ask, with no word on what moved there."""
        seen: set[Path] = set()
        argv = ["kc", "project", "setup"]
        for root in [Path(r).resolve() for r in roots]:
            if root in seen or not (root / MANIFEST_REL).is_file():
                continue
            seen.add(root)
            tree = self._tree_now(root)
            if tree is not None and self._set_up.get(root) == tree:
                continue
            self._set_up[root] = tree
            log_path = self.slice_dir / "setup" / f"{root.name}.log"
            goes_on = "the run goes on; the gate decides"
            t0 = time.monotonic()
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(log_path, "w") as log_file:
                    returncode = self._setup_exec(argv, root, log_file)
            except subprocess.TimeoutExpired:
                self.log(f"warning: [setup] {root.name} timed out after "
                         f"{SETUP_TIMEOUT}s (output in {log_path}) — "
                         f"{goes_on}")
                continue
            except OSError as e:
                self.log(f"warning: [setup] {root.name}: `{' '.join(argv)}` "
                         f"could not run ({e}) — {goes_on}")
                continue
            duration_s = int(time.monotonic() - t0)
            outcome = kc_outcome(returncode)
            if outcome == "red":
                self.log(f"warning: [setup] {root.name} → RED (exit "
                         f"{returncode}, {duration_s}s, output in "
                         f"{log_path}) — {goes_on}")
                continue
            self.log(f"[setup] {root.name} → {GATE_OUTCOME_LABELS[outcome]} "
                     f"({duration_s}s)"
                     + (" — the repo defines no setup"
                        if outcome == "nothing_ran" else ""))

    def _setup_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """One `kc project setup`'s exit code, its output into `log_file` —
        the subprocess seam of `_setup_targets`, isolated for tests."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=SETUP_TIMEOUT).returncode

    def _track_phases(self, phases: list[Phase]) -> None:
        known = [p.id for p in phases]
        if known != self.state.get("known_phases"):
            split = self._split_ids()
            fresh = [pid for pid in known
                     if pid not in self.state.get("known_phases", [])
                     and pid not in split]
            if fresh and self.state.get("known_phases"):
                # Phases the plan gained after the run started — appended
                # by the driver, Acceptance, or the operator; the
                # close-out header reads planned vs appended off this. A
                # split phase is Refactoring's record instead
                # (`refactor`): a phase here is rework to the labeller.
                self.log(f"new phase(s) in the plan: {', '.join(fresh)}")
                self.state.setdefault("appended_phases", []).extend(fresh)
            self.state["known_phases"] = known
            self._save_state()

    def _track_target_roots(self, roots: list[str]) -> None:
        """The repos the plan's pending phases target, as this load resolved
        them — replaced every load, never accumulated: a phase done since
        stands in `landed`, and one the plan dropped is no repo of the
        slice's. The close-out routes read them with the landed roots
        (`close_out_slices.touched_repos`), so an entry naming the repo a phase
        still in its rounds targets is not elsewhere. Where each stands as the
        run first sees it is what a commit nobody reported is told by
        (`slice_commits.watch`)."""
        slice_commits.watch(self, [
            *map(Path, self.state.get("bases", ())), *map(Path, roots)])
        if roots != self.state.get("target_roots"):
            self.state["target_roots"] = roots
            self._save_state()

    # -- the steps Pilot shows (`progress`, pilot_steps) -----------------------

    def _progress(self, edit) -> None:
        """`edit` applied to state.json's `progress` — the steps `wait`
        publishes to Pilot — or, in the fixes pass, to the close-out
        continuation's (`_steps_key`), and saved when it changed it. A state
        with no list is left as it is: only the seed makes one."""
        steps = self.state.get(self._steps_key)
        if not isinstance(steps, list):
            return
        edited = edit(steps)
        if edited != steps:
            self.state[self._steps_key] = edited
            self._save_state()

    def _progress_start(self, kind: str, round_: int, label: str,
                        phase_id: str | None = None, track: str | None = None,
                        why: str | None = None) -> None:
        """The step of `kind` and round `round_` (of phase `phase_id`)
        active, and the one before it done. It stays active until the next
        start, its phase's merge or its stage's end: a bail, an interrupt or
        a halt leaves it as it stood, so a stopped run's active step says
        where it stopped. It carries the time it started, which `wait`'s
        `running` line counts from; a resume restarts that clock.

        A step started for the first time takes the why waiting for its
        `track` (`_why_next`), else `why`, the caller's own words, and
        carries it from round 2 on. A step started again — a round dispatched
        again under its number — takes none and keeps the why it has."""
        code = pilot_steps.step_code(kind, round_, phase_id)
        started = loop_basics._now_iso()
        steps = self.state.get(self._steps_key)
        steps = steps if isinstance(steps, list) else []
        if pilot_steps.taken(steps, code):
            why = None
        elif track is not None:
            why = self._take_why(track) or why
        if round_ < 2:
            why = None
        self._progress(
            lambda steps: pilot_steps.start(steps, code, label, started,
                                            why))

    def _why_next(self, track: str, why: str) -> None:
        """`why` as the line the next round of `track` opens with — a
        phase's (`P<id>`), the slice review's (`review`), the full test run's
        (`check`) or Acceptance's (`acceptance`) — kept in state.json's
        `why_next` until a step of that track first starts (`_progress_start`).
        Set where a round ends unsettled and the loop goes on to another, or
        stops before it; the last one set stands."""
        line = pilot_steps.clip_why(why)
        if line is None:
            return
        self.state.setdefault("why_next", {})[track] = line
        self._save_state()

    def _take_why(self, track: str) -> str | None:
        """The why waiting for `track`, taken off the state; None where
        none waits."""
        why = (self.state.get("why_next") or {}).pop(track, None)
        if why is not None:
            self._save_state()
        return why

    def _unfinished_ids(self) -> str:
        """The plan's unfinished phases, as a why names them: `P9, P10`."""
        return ", ".join(f"P{p.id}" for p in self._load_plan() if not p.done)

    def _progress_done(self, code: str | None = None) -> None:
        """The active step done, or step `code` alone, where another stands
        paused meanwhile (`_step_aside`)."""
        at = loop_basics._now_iso()
        self._progress(lambda steps: (
            pilot_steps.finish_active(steps, at) if code is None
            else pilot_steps.finish_step(steps, code, at)))

    @contextlib.contextmanager
    def _step_aside(self):
        """The active step's clock stopped while a step of its own runs inside
        it, and running again after: the full test run that Delivery makes for
        origin's commits. A stop in between leaves it paused, for the start of
        its next round to take up (`pilot_steps.start`)."""
        step = pilot_steps.active_step(self.state.get(self._steps_key))
        code = step.get("code") if step else None
        if code is not None:
            at = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.pause(
                steps, at, code, STEP_ASIDE))
        yield
        if code is not None:
            back = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.resume(
                steps, back, code, STEP_ASIDE))

    def _add_conversation(self, sid: str) -> bool:
        """Session `sid` among the active step's conversations — the
        round's, from the moment its session is noted (AIWF-188): the
        writer's, the reviewer's, the test-fixer's inside its gate's code
        step, Acceptance's, the doc phase's, the wrap-up's.
        Whether the list changed; the caller saves the state, so the next
        `wait` publishes it. The fixes pass's session is its step's, in the
        close-out continuation's list (`_steps_key`)."""
        steps = self.state.get(self._steps_key)
        if not isinstance(steps, list):
            return False
        edited = pilot_steps.add_conversation(steps, None, sid)
        if edited == steps:
            return False
        self.state[self._steps_key] = edited
        return True

    def _gate_mark_minutes(self) -> int:
        """The repo's `[progress] gate_mark_minutes`: the config the run
        forced, or, before it has (a resume's first write), the file read
        without the refusal a broken one would be."""
        if self._cfg is not None:
            return self._cfg.gate_mark_minutes
        return step_lists.gate_mark_minutes(self.repo_root)

    @contextlib.contextmanager
    def _gate_clock(self, phase_id: str):
        """A gate run of the driver's own inside phase `phase_id`'s code
        round — its gate, the re-gate after a fix, the measurement's re-gate
        and its runs on the merge base and of failing tests alone — timed on
        the round's step (D3): its start on disk before it runs, so a `wait`
        publishing meanwhile counts it as it runs, and its seconds added to
        the round's at its end, the mark kept on the step once they pass the
        repo's `gate_mark_minutes`. A gate run under any other step (the
        merge's re-gate, in the review's) is no code round's and is not
        timed."""
        step = pilot_steps.active_step(self.state.get(self._steps_key))
        code = step.get("code") if step else None
        if not isinstance(code, str) or not code \
                or pilot_steps.split_code(code)[:2] != (phase_id, "code"):
            yield
            return
        began = loop_basics._now_iso()
        self._progress(lambda steps: pilot_steps.edit_step(
            steps, code, lambda s: pilot_steps.gate_started(s, began)))
        try:
            yield
        finally:
            ended, minutes = loop_basics._now_iso(), self._gate_mark_minutes()
            self._progress(lambda steps: pilot_steps.edit_step(
                steps, code,
                lambda s: pilot_steps.gate_ended(s, ended, minutes)))

    def _finish_unrun(self, *names: str) -> None:
        """Every step of no phase named one of `names` still pending, done
        unrun, with no duration — a seeded sweep or review the run went
        past without taking (a sweep on record that stands, a resume into
        Acceptance), as an unrun wrap-up is."""
        at = loop_basics._now_iso()

        def unrun(step: dict) -> bool:
            code = step.get("code")
            return step.get("state") == pilot_steps.PENDING \
                and isinstance(code, str) and bool(code) \
                and pilot_steps.split_code(code)[0] is None \
                and pilot_steps.split_code(code)[1] in names

        def finish(steps: list[dict]) -> list[dict]:
            for code in [s["code"] for s in steps if unrun(s)]:
                steps = pilot_steps.finish_step(steps, code, at)
            return steps

        self._progress(finish)

    def _log_last_written(self) -> str | None:
        """When log.txt was last written, as ISO text — None with no log."""
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return None
        return datetime.fromtimestamp(mtime).astimezone().isoformat()

    def _restart_clock(self, steps: list[dict],
                       last_seen: str | None) -> list[dict]:
        """A resumed run's list, its clocks running from now: the active
        step's clock restarted, the stretch a killed driver left banked up to
        `last_seen`, where given (`pilot_steps.restart_clock`); a gate
        run it left open ended there too, or dropped with no `last_seen`;
        and a step paused for a session-limit sleep the kill cut short
        running again — the round it paused is dispatched afresh."""
        now = loop_basics._now_iso()
        minutes = self._gate_mark_minutes()
        steps = pilot_steps.restart_clock(steps, now, last_seen)

        def close_gate(step: dict) -> dict:
            if step.get("gate_started") is None \
                    or step.get("state") == pilot_steps.DONE:
                return step
            if last_seen is not None:
                return pilot_steps.gate_ended(step, last_seen, minutes)
            step.pop("gate_started")
            return step

        steps = [close_gate(dict(s)) if isinstance(s, dict) else s
                 for s in steps]
        return pilot_steps.resume(steps, now, reason=USAGE_HALT)

    @staticmethod
    def _plain_title(phase: Phase) -> str:
        """The phase's title without the driver's `✅ DONE <date>` stamp."""
        stamp = DONE_STAMP_RE.search(phase.title)
        return (phase.title[:stamp.start()] if stamp else phase.title).strip()

    def _seed_progress(self, phases: list[Phase]) -> None:
        """The whole list as far as it is known, where the state has none:
        each phase's code step in document order, done where the phase is
        stamped, then the steps after them, which every run takes
        (`run_tail.closing_steps`). A list the state holds is kept as it is,
        but for those steps in a run still in its coding phases, which are the
        ones this driver takes, whatever listed them (`run_tail.ahead`)."""
        if "progress" in self.state:
            return
        steps = []
        for phase in phases:
            steps += pilot_steps.phase_steps(
                phase.id, self._plain_title(phase), phase.done)
        self.state["progress"] = steps + run_tail.closing_steps(
            self.cfg.doc_phase)
        self._save_state()

    def _seed_progress_from_plan(self) -> None:
        """The seed at the run's start, so the first `wait` after a detached
        start finds the list. A plan that cannot be read or parsed here
        seeds nothing: the first load that parses it (`_sync_progress`)
        does."""
        if "progress" in self.state:
            steps = run_tail.ahead(self.state, self.cfg.doc_phase)
            if steps not in (None, self.state["progress"]):
                self.state["progress"] = steps
                self._save_state()
            return
        try:
            phases, errors = parse_plan(self.plan_path.read_text())
        except OSError:
            return
        if not errors:
            self._seed_progress(phases)

    def _sync_progress(self, phases: list[Phase]) -> None:
        """The list against the plan as a load parsed it: seeded if it is
        still absent, the steps of a phase it lacks — one the driver,
        Acceptance or the operator appended — put where the run will take
        them, and every step of a phase stamped done done, which covers the
        merge, the reconcile that stamps a merge already landed, and a
        resume."""
        self._seed_progress(phases)
        order = [p.id for p in phases]
        at = loop_basics._now_iso()

        def sync(steps: list[dict]) -> list[dict]:
            for phase in phases:
                if not pilot_steps.has_phase(steps, phase.id):
                    steps = pilot_steps.insert_phase(
                        steps, phase.id, self._plain_title(phase), order,
                        phase.done)
                if phase.done:
                    steps = pilot_steps.finish_phase(steps, phase.id, at)
            return steps

        self._progress(sync)

    def _last_session(self) -> tuple[str | None, str | None]:
        """The last recorded session and its role — the one that last
        edited the plan, for the plan-doc nudge."""
        for entry in reversed(self.state.get("history", [])):
            if entry.get("session"):
                return entry["session"], entry.get("role")
        return None, None

    def _sibling_repos(self) -> list[Path]:
        """The environment's other repos with a kc manifest: every git
        checkout beside the invoking repo (a `.git` file is a worktree, still
        a checkout) that carries `.kubecoder/project.yaml`. In a KubeCoder
        pod every repo of the environment is checked out side by side under
        /work — the layout preflight's sync walks and `../Repo` Targets
        already assume."""
        primary = self.repo_root.resolve()
        try:
            beside = sorted(self.repo_root.parent.iterdir())
        except OSError:
            return []
        return [d.resolve() for d in beside
                if d.is_dir() and d.resolve() != primary
                and (d / ".git").exists()
                and (d / ".kubecoder" / "project.yaml").is_file()]

    def _sibling_component_owners(self) -> dict[str, list[Path]]:
        """Component name → the sibling repos whose `kc project list` has it.

        Read only once a Target misses the invoking repo's own set, and kept
        until `_load_plan` re-reads the manifests. kc reads each manifest,
        from that repo's root, as it does the invoking one. A sibling kc
        cannot list is skipped with a log line and named in the not-found
        error, never a bail: the name the plan wants may live in another
        sibling, and one that does not stays a plan problem the plan's
        author can fix."""
        if self._sibling_owners is None:
            owners: dict[str, list[Path]] = {}
            self._siblings_listed, self._siblings_unlisted = [], []
            for sibling in self._sibling_repos():
                try:
                    components = kc_environment.load_project_dirs(sibling)
                except Bailout as e:
                    self._siblings_unlisted.append(sibling.name)
                    self.log(f"sibling components: {sibling.name} skipped — "
                             f"{e.details}")
                    continue
                self._siblings_listed.append(sibling.name)
                for name, cwd in components.items():
                    owners.setdefault(name, []).append(sibling)
                    self._sibling_dirs[str(sibling), name] = cwd
            self._sibling_owners = owners
        return self._sibling_owners

    def _creating_repo(self, phases: list[Phase], index: int) -> Path | None:
        """The repo phase `index` registers its `Creates:` components in: the
        one its Target will resolve to when it runs, resolved here with
        nothing cloned or checked, so a done phase's is told as well. None
        for a Target that names no one repo."""
        phase = phases[index]
        target = phase.target or ""
        if github_target.is_github(target):
            try:
                return github_target.clone_path(target).resolve()
            except ValueError:
                return None
        if is_repo_path(target):
            return (self.repo_root / target).resolve()
        if target in self.project_dirs or target in phase.creates:
            return self.repo_root.resolve()
        for earlier in reversed(range(index)):
            if target in phases[earlier].creates:
                return self._creating_repo(phases, earlier)
        owners = self._sibling_component_owners().get(target, [])
        return owners[0] if len(owners) == 1 else None

    def _creates_clash(self, phases: list[Phase], index: int
                       ) -> tuple[Phase, Path, list[Path]] | None:
        """For a phase whose Target is a component the plan declares with
        `Creates:`, where another repo already has one of that name
        (AIWF-332): (the declaring phase, the repo it creates it in, the
        repos that have the name now). None where that repo alone has it, or
        none does yet. 3DHouse slice 001's P1 was to generate the app and
        its `root`, and the deploy repo beside it already had a `root`: the
        dry run resolved three phases of app work there and passed.

        Several siblings with the name are a clash like one. The invoking
        repo's own component is one too where a phase before this creates
        its namesake in a sibling, since this phase may mean either. Its
        `root` never is: a phase that gives a sibling its first manifest
        declares one (plan-template.md), and `Target: root` is this repo's.

        The declaring phase is, of those up to this one, the last that
        creates the name in the invoking repo, which shadows the rest, else
        the last. With none up to this one, it is the first after it, unless
        the invoking repo has the name itself: it keeps meaning that one."""
        target = phases[index].target or ""
        own = target in self.project_dirs
        if is_repo_path(target) or (own and target == ROOT_COMPONENT):
            return None
        claims = [i for i, p in enumerate(phases) if target in p.creates]
        claims = ([i for i in claims if i <= index]
                  or ([] if own else claims[:1]))
        if not claims:
            return None
        here = self.repo_root.resolve()
        homes = [(phases[i], self._creating_repo(phases, i)) for i in claims]
        claimer, home = next((c for c in reversed(homes) if c[1] == here),
                             homes[-1])
        having = ([here] if own
                  else self._sibling_component_owners().get(target, []))
        if home is None or all(repo == home for repo in having):
            return None
        return claimer, home, having

    def _clash_problem(self, phase: Phase, claimer: Phase, home: Path,
                       having: list[Path]) -> str:
        """The plan problem for `phase`'s Target in a `_creates_clash`: both
        paths, and the Target to write for each repo it could mean. Nearly
        every repo has a `root`, so a new repo beside one meets this at
        once."""
        def spelled(repo: Path) -> str:
            if repo.parent == self.repo_root.resolve().parent:
                return f"`Target: ../{repo.name}`"
            named = claimer.target or ""
            return f"`Target: {named if is_repo_path(named) else repo}`"

        who = "it" if claimer is phase else f"phase P{claimer.id}"
        problem = (
            f"Target `{phase.target}` is already a component of "
            f"{' and '.join(str(repo) for repo in having)}, and {who} "
            f"declares `Creates: {phase.target}` in {home}. The name alone "
            "does not say which repo this phase works in, so write the "
            "repo's path as its Target: "
            + " or ".join(dict.fromkeys(map(spelled, [home, *having])))
            + ". A `Creates:` line stays as it is")
        if claimer.done and home not in having:
            problem += (f". P{claimer.id} is stamped ✅ DONE and `kc project "
                        f"list` in {home} does not know that component: "
                        "register it in that manifest if a phase needs it")
        return problem

    def _component_target(self, name: str, root: Path, cwd: Path | None,
                          ruled: bool) -> ResolvedTarget:
        """Component `name` of the repo at `root` as a Target. One whose `cwd`
        lies outside that repo is none (AIWF-337): the phase would be branched,
        reviewed and pushed in the repo that lists it. Its suite is still a row
        of the full test run there, so a ruling may name it (`ruled`)."""
        away = (held_elsewhere.outside({name: cwd}, root)
                if cwd is not None and not ruled else {})
        if away:
            raise held_elsewhere.FilesElsewhere(held_elsewhere.refusal(
                name, Path(root), away[name], self.repo_root))
        return ResolvedTarget(name, "project", root,
                              component_gate_argv(name), root)

    def _resolve_target(self, target: str, creates: Sequence[str] = (),
                        held: bool = False, ruled: bool = False
                        ) -> ResolvedTarget:
        """A `kc project list` component, a sibling repo path, or a GitHub
        repo (`github:<owner>/<repo>`, cloned into the scratch root by
        `github_target.ensure_clone` and a sibling path from then on).
        Raises ValueError with a fix-it message for anything else.

        The invoking repo's components come first and shadow any sibling's
        (every repo has a `root`, and `Target: root` means this one's). A
        bare name that misses them is looked up in the sibling repos'
        components: found in exactly one, it is that repo's component —
        branched, merged and pushed there like a sibling path, gated per
        component from that repo's root; found in several, the plan has to
        say which repo.

        A component whose files another repo holds is refused, wherever it is
        listed, but for a ruling's target (`ruled`, `_component_target`).

        `creates` is the caller's phase's own `Creates:` declarations: a phase
        that registers its own target resolves optimistically, because the
        executor registers the component mid-phase and the gate runs after —
        by then the argv below is right. `_run_phase` and the run's plan
        check (`_pending_root`) pass it; every other caller (push holds, the
        dry run) stays strict. The optimism is the invoking repo's: a
        component a phase registers in a sibling is declared on that phase
        (`Target: ../Repo`, `Creates:`), and the later phases that target it
        resolve here once it is listed.

        `held` is a `## Push holds` entry's resolution (`_push_holds`, the
        dry run). A run commits to a held repo whether or not a phase
        targets it — a ledger phase's `/work/scratch` clones are targeted by
        none — so a held GitHub clone that exists is the run's own: checked,
        never synced, as `_owns_clone` makes a Target's. Synced, it is
        refused for the commits origin lacks once the run has committed
        there, and the hold becomes a plan structure error. A held clone
        that does not exist yet is cloned, as for a Target."""
        self_created = target in creates and not is_repo_path(target)
        if target in self.project_dirs or self_created:
            return self._component_target(
                target, self.repo_root, self.project_dirs.get(target), ruled)
        if github_target.is_github(target):
            # Cloned (or synced) once; from here it is a sibling path.
            owned = self._owns_clone(target) or (
                held and github_target.clone_path(target).exists())
            path = github_target.ensure_clone(target, owned=owned)
            return self._repo_path_target(target, path.resolve())
        if target.startswith(("../", "/")):
            path = (self.repo_root / target).resolve() \
                if not target.startswith("/") else Path(target)
            return self._repo_path_target(target, path)
        owners = self._sibling_component_owners().get(target, [])
        if len(owners) == 1:
            return self._component_target(
                target, owners[0],
                self._sibling_dirs.get((str(owners[0]), target)), ruled)
        if owners:
            # one that lists it over another repo's files is not the one to name
            own = [r for r in owners if not held_elsewhere.outside(
                {target: self._sibling_dirs[str(r), target]}, r)]
            raise ValueError(
                f"Target `{target}` is a component of several sibling repos "
                f"({', '.join(r.name for r in owners)}) — write the repo "
                f"path instead (`../{(own or owners)[0].name}`)")
        searched = ", ".join(self._siblings_listed) or "none"
        if self._siblings_unlisted:
            searched += ("; `kc project list` failed in "
                         + ", ".join(self._siblings_unlisted))
        raise ValueError(
            f"Target `{target}` is neither a `kc project list` component "
            f"({', '.join(sorted(self.project_dirs)) or 'none found'}) nor "
            "a sibling repo path (`../Repo`), and no sibling repo's "
            f"components have it (siblings searched: {searched})")

    @staticmethod
    def _repo_path_target(target: str, path: Path) -> ResolvedTarget:
        """A whole repo at `path` as a Target — a sibling path, or a GitHub
        target's clone. One that is missing because config.yaml declares it
        and the pod has not cloned it raises TargetNotCloned; kc is asked
        only then, and when it cannot answer the plain messages stand."""
        if not path.is_dir() or not (path / ".git").exists():
            message = not_cloned_message(target, path)
            if message:
                raise TargetNotCloned(message)
        if not path.is_dir():
            raise ValueError(f"Target `{target}` is not an existing "
                             "directory")
        if not (path / ".git").exists():
            raise ValueError(f"Target `{target}` is not a git repo")
        # A sibling with its own manifest gates through kc from its own
        # root; one without has no deterministic gate — the reviewer is
        # told the state is unverified. The manifest is looked for at gate
        # time, in the phase's tree (`ResolvedTarget.gate_argv`).
        return ResolvedTarget(target, "sibling", path, None, path,
                              manifest_gate=True)

    def _owns_clone(self, target: str) -> bool:
        """Is this GitHub target's clone one of this slice's run's repos
        (`state["bases"]`)? Then its base may carry the run's merged,
        unpushed phases, and resolution checks the clone without syncing
        it. A dry run holds no state of its own and reads the run's from
        disk, so one started mid-run leaves the live run's clone alone."""
        try:
            key = str(github_target.clone_path(target).resolve())
        except ValueError:
            return False
        state = self.state or _read_json(self.state_path)
        bases = state.get("bases") if isinstance(state, dict) else None
        return isinstance(bases, dict) and key in bases

    def _stamp_done(self, phase_id: str) -> None:
        """The driver's mechanical `✅ DONE` stamp, committed in the specs
        repo by name, on its base. Agents never stamp. Called after the phase
        merged — into that very base, when the specs repo is the target."""
        if not stamp_phase(self.plan_path, phase_id, _today()):
            raise Bailout(
                "plan_doc", question=True,
                details=f"phase P{phase_id} merged but its heading is gone "
                        "from the plan — restore it so the stamp can land")
        self._assert_spec_on_base()
        self.specs_git("add", str(self.plan_path))
        self.specs_git("commit", "-m",
                       f"slice {self.slice_num}: stamp P{phase_id} done")
        self.log(f"[P{phase_id}] stamped ✅ DONE")
        self._push_spec()

    # -- session spawning ----------------------------------------------------

    def _assert_current(self) -> None:
        """Before the run and before every dispatch: the installed plugin —
        the one the agent about to run loads — is this loop's, and
        verification.json holds no key this loop would ignore. Each can change
        under a running loop (a marketplace update, a newer agent)."""
        said = assert_plugin_current(Path(__file__).name,
                                     " plus --resume (a run loop resumes "
                                     "from state.json)")
        if said and not self._checkout_logged:
            self._checkout_logged = True
            self.log(f"[plugin] {said}")
        assert_verification_keys(self.slice_dir)

    def _commit_own_entries(self, before: str) -> None:
        """Before a dispatch, commit the store when it changed. The driver's
        own entries (`_report`, the hold notes, a resume's stops) are written
        mid-run, and the role about to run commits the store staged by name
        — a JSON store is not staged in part, so its commit would carry them
        too. Committed here, the role's commit holds only its own entries;
        whatever else the store held uncommitted (an earlier session's
        append) goes in with the driver's. close-out.md changed alone is an
        agent's render, left uncommitted by design: no commit. Never fatal —
        a commit that fails is logged, and the entries ride the role's
        commit instead."""
        store = store_path(self.slice_dir)
        try:
            if not store.exists() or not self.specs_git(
                    "status", "--porcelain", "--", str(store)):
                return
            self._commit_report(
                f"slice {self.slice_num}: close-out report before {before}",
                label="[close-out]")
        except Exception as e:
            why = (e.details if isinstance(e, Bailout)
                   else f"{type(e).__name__}: {e}")
            self.log(f"[close-out] report not committed before {before} "
                     f"({why}) — the driver's entries ride its commit")

    def _nudge(self, prompt: str, cwd: Path, session_id: str,
               label: str, role: str | None, retry: bool = True,
               timeout: int = NUDGE_TIMEOUT) -> bool:
        """One resume-shot at a session that missed part of its protocol;
        returns whether the FIRST send was swallowed. Failures fall through
        to the caller's re-check; a nudge never raises, save the
        `_assert_current` bail every dispatch takes and the halt at a usage
        limit (`UsageLimitHalt`), which no re-check could tell from a session
        that did not do as asked. `role` is the
        resumed session's, so the resume carries the same spawn flags (a
        differing prefix would miss the cache). Each send runs under
        `timeout`, NUDGE_TIMEOUT unless the caller's nudge is real work:
        Acceptance's nudge over a failed criterion runs under the test
        agent's own.

        A send the harness swallows for its stopped-task recovery
        (`swallowed_nudge`) never reached the model. Under `retry` the same
        prompt goes in once more — exactly one retry, whatever that one
        comes back with — which is what the commit and push nudges
        want: their session's work was done, it just has to hear the ask.
        The verdict nudge's caller reads the swallowed signal itself instead:
        a session cut mid-wait is resumed with `LOST_WAIT_PROMPT` rather than
        asked the same question twice.

        The nudge over, the spec repo is pushed (`_push_spec`): a resumed
        session commits there as a fresh one does — the store, the plan,
        verification.json."""
        self.log(f"{label} nudging the session (resume)")

        def send():
            try:
                self._assert_current()
                self._commit_own_entries(f"the {role} nudge" if role
                                         else "the nudge")
                _, result = kc_session.run_kc_session(
                    prompt=prompt, cwd=str(cwd), timeout=timeout,
                    resume_session=session_id, extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                )
            except subprocess.TimeoutExpired:
                self.log(f"{label} nudge timed out")
                return None
            limit = usage_limit_notice(result)
            if limit is not None:
                raise UsageLimitHalt(f"in a nudge of the {label} session",
                                     limit)
            return result

        with pushing_after(self._push_spec):
            result = send()
            if result is None or not swallowed_nudge(result):
                return False
            if not retry:
                return True
            self.log(f"{label} nudge swallowed by the harness's stopped-task "
                     "recovery — sending it once more")
            send()
            return True

    def _ensure_committed(self, phase_id: str | None, role: str,
                          session_id: str | None, root: Path,
                          verdict: dict | None = None,
                          verdict_path: Path | None = None
                          ) -> dict | None:
        """An agent must leave the worktree clean. Dirty → one resume-nudge
        asking it to commit; still dirty → bail (the driver never commits an
        agent's leftovers itself).

        The commit nudge is also the round's last word on its verdict: a
        session that ended without one routinely writes it while committing.
        Given the round's `verdict` and `verdict_path`, the (possibly
        salvaged) verdict is returned — see `_salvage_nudged_verdict`. A
        caller with no verdict to repair passes neither and ignores the
        return."""
        if not self._worktree_dirty(root):
            return verdict
        label = f"[P{phase_id}] [{role}]" if phase_id else f"[{role}]"
        if session_id:
            self._nudge(COMMIT_NUDGE_PROMPT.format(root=root), root,
                        session_id, label, role)
            if not self._worktree_dirty(root):
                self.log(f"{label} committed its leftovers on the nudge")
                return self._salvage_nudged_verdict(
                    phase_id, role, label, verdict, verdict_path)
        raise Bailout(
            "protocol_failure", phase=phase_id,
            details=f"{role} left uncommitted changes in {root}"
                    + (" after a commit nudge" if session_id
                       else "; no session to nudge"),
        )

    def _salvage_nudged_verdict(self, phase_id: str | None, role: str,
                                label: str, verdict: dict | None,
                                verdict_path: Path | None) -> dict | None:
        """A verdict written during the commit nudge counts. `_spawn` rules
        a round with no valid verdict a protocol failure and calls it
        `blocked`; when the commit nudge then leaves a verdict on disk that
        is valid for the role, that verdict is the round's — here, in the
        history row `_spawn` already wrote, its debrief in the round's
        entry, and in what the caller acts on. A nudge that leaves no valid
        verdict changes nothing: `blocked` stands. This is the only place
        the ruling is revised."""
        if not (verdict_path and verdict
                and verdict.get("_protocol_failure")):
            return verdict
        fresh = _read_json(verdict_path)
        if not _verdict_valid(role, fresh):
            return verdict
        outcome, summary = fresh.get("outcome"), fresh.get("summary", "")
        self.log(f"{label} wrote its verdict on the commit nudge — salvaged")
        self.log(f"{label} → {outcome}: {summary[:160]}")
        row = (self.state.get("history") or [{}])[-1]
        if (row.get("role"), row.get("phase"), row.get("outcome")) \
                == (role, phase_id, "blocked"):
            row["outcome"] = outcome
            row["summary"] = summary
            row.update({k: fresh[k] for k in ("findings", "refuted")
                        if isinstance(fresh.get(k), list) and fresh[k]})
            self._save_state()
            debrief.revise_words(self.debrief_path, fresh)
        return fresh

    def _spawn(self, role: str, prompt: str, cwd: Path, verdict_path: Path,
               phase_id: str | None, round_: int,
               agent: str | None = None,
               display: str | None = None, kind: str | None = None,
               cycle: int | None = None) -> tuple[dict, str | None]:
        """Run one round; return (verdict, session_id). `_dispatch_rounds`
        does the running — this is the ruling on what came back, and the
        round's one history row. `kind` is a code-writer round's kind
        (`spawn_executor`), `cycle` a slice review's round over the work
        it reads (`_slice_review`); each rides the row
        (`_round_facts`).

        A round interrupted after it wrote its verdict is never re-run: the
        file on disk is that round's (every dispatch unlinks it first), so
        `_salvage_reattach` takes it and no session is dispatched at all.

        Every dispatch enters the stops a resume has not reported yet
        (`_report_bailouts`) before anything else: this is the first moment
        the report exists and the stop is known to be over. So does what was
        put aside and nothing told the operator of (put_aside.py): what
        reports the round before this one has done so by now.

        The round over, ruled or bailing, the spec repo is pushed
        (`_push_spec`): what the session committed there goes out with it."""
        with pushing_after(self._push_spec):
            self._report_bailouts()
            put_aside.report(self)
            shown = display or role
            label = f"[P{phase_id}] [{shown}]" if phase_id else f"[{shown}]"
            record = self._pending_reattach(role, phase_id)
            salvaged = self._salvage_reattach(role, phase_id, verdict_path,
                                              label)
            if salvaged is not None:
                verdict, session_id = salvaged
                returncode, duration_s, nudged, recoveries = 0, 0, False, 0
                facts = self._round_facts(role, kind, record, cycle)
                if session_id and self._add_conversation(session_id):
                    self._save_state()
            else:
                (returncode, verdict, session_id, duration_s, nudged,
                 recoveries, facts) = self._dispatch_rounds(
                    role, prompt, cwd, verdict_path, phase_id, round_, agent,
                    shown, label, kind=kind, cycle=cycle)
            return self._rule_on_round(
                role, verdict, verdict_path, cwd, phase_id, round_, label,
                returncode, session_id, duration_s, nudged, recoveries,
                facts)

    def _dispatch_rounds(self, role: str, prompt: str, cwd: Path,
                         verdict_path: Path, phase_id: str | None,
                         round_: int, agent: str | None, shown: str,
                         label: str, kind: str | None = None,
                         cycle: int | None = None) -> tuple:
        """Drive one round to something to rule on; return (returncode,
        verdict, session_id, duration_s, nudged, recoveries, facts) — facts
        being what its history row says of the dispatch (`_round_facts`),
        kept on the in-flight record: when the round began — its first
        session's start, through a recovery resume, and the interrupted
        round's for a reattach — and what it ran on.

        Every spawn is a fresh session — the only resumed sessions are crash
        reattaches and protocol nudges. Model and effort come from the MODELS
        config, passed explicitly on every dispatch. Each dispatch asserts
        the spec tree on its base first: an agent dispatched while it sits on
        another branch commits its plan edits and close-out entries there.
        Then it commits the store when the driver's entries, or anything
        else, left it changed (`_commit_own_entries`), so the role's own
        commit of the store holds only its entries."""
        record = self._pending_reattach(role, phase_id)
        prompt, resume_session = self._resolve_reattach(
            role, phase_id, prompt, verdict_path, label)
        facts = self._round_facts(role, kind,
                                  record if resume_session else None, cycle)
        model, effort = MODELS[role]

        def _valid(v: dict | None) -> bool:
            return _verdict_valid(role, v)

        def _note_session(sid: str) -> None:
            self.log(f"{label} session {sid} — transcript "
                     f"{_transcript_path(cwd, sid)}")
            changed = self._add_conversation(sid)
            in_flight = self.state.get("in_flight")
            if in_flight and in_flight.get("session") != sid:
                in_flight["session"] = sid
                changed = True
            if changed:
                self._save_state()

        nudged = False
        recoveries = 0
        carried_s = 0        # the round's seconds before a recovery resume
        while True:
            verdict_path.unlink(missing_ok=True)
            facts["started_at"] = facts["started_at"] or loop_basics._now_iso()
            self.state["in_flight"] = {
                "phase": phase_id, "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": resume_session,
                "plan": [p.id for p in self._plan_phases()], **facts,
                **({"behind": self._reattach} if self._reattach else {}),
            }
            self._save_state()
            # Pilot's halt stops the round before its session, with the
            # in-flight record already on disk: the resume dispatches the
            # round under the number it banked, as after an interrupt here.
            self._halt_point(f"before the {label} session")

            self.log(f"{label} session starting"
                     + (" (resume)" if resume_session else ""))
            self.announce((f"P{phase_id} " if phase_id else "") + shown
                          + (f" r{round_}" if round_ else "")
                          + (" (resume)" if resume_session else ""))

            t0 = time.monotonic()
            try:
                self._assert_spec_on_base()
                self._assert_current()
                self._commit_own_entries(
                    (f"P{phase_id} " if phase_id else "") + shown)
                returncode, result = kc_session.run_kc_session(
                    prompt=prompt,
                    cwd=str(cwd),
                    timeout=TIMEOUTS[role],
                    agent=agent,
                    model=model,
                    effort=effort,
                    resume_session=resume_session,
                    extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                    on_session=_note_session,
                )
            except subprocess.TimeoutExpired:
                # A timed-out session is stuck, not crashed — never reattach.
                # Its id was learned during the turn, so the salvaged round
                # still names the conversation its transcript is under.
                stuck = (self.state.get("in_flight") or {}).get("session")
                self.state["in_flight"] = self._reattach
                self._save_state()
                # The verdict file is unlinked at every dispatch, so one
                # present now was written by this round — the agent finished
                # its work and the turn wedged after. Salvage it; the round
                # is only lost when the verdict is missing or unparseable.
                verdict = _read_json(verdict_path)
                if not _valid(verdict):
                    self._debrief(role, phase_id, round_,
                                  TIMEOUTS[role] + carried_s, verdict)
                    raise Bailout(
                        "timeout", phase=phase_id,
                        details=f"{role} exceeded {TIMEOUTS[role]}s",
                    ) from None
                self.log(f"{label} timed out after {TIMEOUTS[role]}s, but had "
                         f"already written {verdict_path.name} — salvaged")
                duration_s = TIMEOUTS[role]
                session_id = stuck or resume_session
                returncode = 0
                break
            duration_s = int(time.monotonic() - t0)

            session_id = result.session_id
            verdict = _read_json(verdict_path)
            notice = None if _valid(verdict) else session_limit_notice(result)
            if notice is not None:
                # The account's window, not this agent's failure: record it,
                # wait it out, and dispatch the same round again.
                self.state["in_flight"] = self._reattach
                self._record(phase_id, role, round_, "session_limit",
                             notice.replace("\n", " ")[:200], session_id,
                             duration_s,
                             transcript=_transcript_path(cwd, session_id),
                             dispatch=facts)
                # the redispatch is a row of its own, begun when it starts
                facts = dict(facts, started_at=None)
                self._wait_out_session_limit(notice, label)
                continue
            limit = None if _valid(verdict) else usage_limit_notice(result)
            if limit is not None:
                # Any other limit can hold for days: the run halts, and the
                # in-flight record stays as an interrupt leaves it, so the
                # resume takes the same round up under the number it banked,
                # in the session it was in where its role reattaches.
                raise UsageLimitHalt(f"in the {label} session", limit)
            if _valid(verdict) or not session_id:
                break

            # The session ended without a verdict. One nudge — but a nudge
            # the harness swallows for its stopped-task bookkeeping is a
            # session cut mid-wait (a sub-agent's or a backgrounded
            # command's report died with the process), not one that forgot
            # its verdict, and the verdict nudge's "do not start new work"
            # leaves it no legal move. Such a session is resumed with the
            # recovery prompt under the role's own timeout, so it can
            # recover the lost report and finish; past LOST_WAIT_CAP the
            # nudge falls back to its same-prompt retry.
            outcomes = (f"; outcome must be one of {sorted(VERDICTS[role])}"
                        if role in VERDICTS else "")
            swallowed = self._nudge(
                VERDICT_NUDGE_PROMPT.format(verdict_path=verdict_path,
                                            outcomes=outcomes),
                cwd, session_id, label, role,
                retry=recoveries >= LOST_WAIT_CAP)
            if swallowed and recoveries < LOST_WAIT_CAP:
                recoveries += 1
                carried_s += duration_s
                self.log(f"{label} nudge swallowed by the harness's "
                         f"stopped-task recovery — the session was cut "
                         f"mid-wait; resuming it to recover the lost report "
                         f"and finish ({recoveries}/{LOST_WAIT_CAP})")
                prompt = LOST_WAIT_PROMPT.format(verdict_path=verdict_path,
                                                 outcomes=outcomes)
                resume_session = session_id
                continue
            nudged = True
            verdict = _read_json(verdict_path)
            if _valid(verdict):
                returncode = 0  # the nudge completed the protocol
            break

        # The round's duration covers its recovery resumes too.
        return (returncode, verdict, session_id, duration_s + carried_s,
                nudged, recoveries, facts)

    def _rule_on_round(self, role: str, verdict: dict | None,
                       verdict_path: Path, cwd: Path, phase_id: str | None,
                       round_: int, label: str, returncode: int,
                       session_id: str | None, duration_s: int,
                       nudged: bool, recoveries: int,
                       facts: dict | None = None) -> tuple[dict, str | None]:
        """The round's outcome and its one history row, which carries
        `facts`, what it was dispatched with (`_round_facts`).

        Only an invalid verdict is a protocol failure. A session killed after
        it wrote a valid one (rc != 0 — a SIGTERM'd worker, a send the
        harness lost after the turn) counts for exactly the reason the
        timeout salvage counts: the file was unlinked at dispatch, so a valid
        one on disk is this round's, and writing it is the last step of every
        role's protocol.

        Its entry in the debrief file follows the row, its words those of the
        verdict as it was read, whatever its outcome."""
        given = verdict
        if not _verdict_valid(role, verdict):
            detail = _protocol_failure_detail(
                role, returncode, verdict, verdict_path.name,
                False, nudged, recoveries=recoveries)
            verdict = {"outcome": "blocked", "summary": detail,
                       "_protocol_failure": True}
        elif returncode != 0:
            self.log(f"{label} session ended rc={returncode} but had written "
                     f"{verdict_path.name} — salvaged")
        outcome = verdict.get("outcome", "blocked")
        self.state["in_flight"] = self._reattach
        self.log(f"{label} → {outcome}: {verdict.get('summary', '')[:160]}")
        # Per-finding telemetry rides the history row: the reviewer's
        # `findings` (severity/impact/category/anchor per finding) and a fix
        # round's `refuted` list persist as the agent reported them.
        telemetry = {k: verdict[k] for k in ("findings", "refuted")
                     if isinstance(verdict.get(k), list) and verdict[k]}
        self._record(phase_id, role, round_, outcome,
                     verdict.get("summary", ""), session_id, duration_s,
                     transcript=_transcript_path(cwd, session_id),
                     extra=telemetry, dispatch=facts)
        self._debrief(role, phase_id, round_, duration_s, given)
        if verdict.get("cards"):
            # A pre-0.5.0 register still on an installed clone: not a
            # protocol failure — the findings belong in close-out.md.
            self.log(f"{label} verdict carried a `cards` list — ignored; "
                     f"out-of-scope findings go in {self.report_path.name}")
        return verdict, session_id

    def _take_reattach(self) -> None:
        """The interrupted round is taken up: the next dispatch puts its own
        record on disk over it, or the ruling on its verdict clears it. One it
        was dispatched ahead of (`behind`) is pending again."""
        self._reattach = (self._reattach or {}).get("behind")

    def _drop_reattach(self) -> None:
        """The interrupted round let go on purpose: nothing takes it up."""
        self._take_reattach()
        self.state["in_flight"] = self._reattach

    def _pending_reattach(self, role: str, phase_id: str | None) -> dict | None:
        """The in-flight record a crashed run left for this role and phase,
        or None."""
        r = self._reattach
        if r and role in VERDICTS and r.get("role") == role \
                and r.get("phase") == phase_id:
            return r
        return None

    def _reattach_round(self, role: str, phase_id: str | None) -> int | None:
        """The round number the interrupted round already banked, or None
        when this dispatch is a fresh round. A resume must not advance a
        counter the crashed round advanced: a second number means the round's
        verdict file is looked for under a name nothing wrote, so finished
        work is re-run (#957)."""
        r = self._pending_reattach(role, phase_id)
        return r.get("round") if r else None

    def _to_finish(self, role: str) -> bool:
        """Whether the run stopped in a round of `role`, one of no phase, that
        a resume can finish: it has a session to go back to, or had written
        its verdict. With neither the round is dispatched afresh when the loop
        gets to it."""
        r = self._pending_reattach(role, None)
        return r is not None and bool(
            r.get("session") or _verdict_valid(
                role, _read_json(Path(r["verdict_path"]))))

    def _finish_interrupted(self) -> bool:
        """A resume's first work on the slice review, the doc phase or
        Acceptance a stop interrupted, before the plan's queue is read: the
        round's session is reattached, or the verdict it had written taken
        (`_to_finish`), and the round ruled on as if nothing had stopped it.
        What the plan gained, over the stop or by that verdict, runs after it,
        and the steps behind it again. Finished over such a phase, the round
        would count as the review, the docs or the test of work its session
        never saw.

        Docs whose writer was over are landed. A doc-writer's round with
        nothing to finish leaves nothing to a phase that runs first
        (`_leave_doc_branch`).

        The answer to a slice review's question is carried out first of all:
        behind a phase that the operator added with it, the driver's own rebase
        would pass for the history they had rewritten, and the cycle that the
        answer closes would take that phase for reviewed.

        True where an acceptance round ended the loop: clean, and no phase left
        to run. It takes the devlock as any round does, and no origin before
        it, since its session's work, a rebase of its own among it, is in those
        trees."""
        rv = self._review_state()
        if isinstance(rv.get("question"), dict):
            self.state["run_phase"] = "review"
            self._save_state()
            self._answer_review_question(rv)
            return False
        docs = (self.state.get("doc_phase") or {}).get("stage")
        if self._to_finish("code-reviewer"):
            self._slice_review()
        elif self._to_finish("doc-writer") or docs == "landing" or (
                docs == "writer" and self._ruled_docs(self.state["doc_phase"])):
            self._doc_phase()
        elif docs == "writer":
            self._leave_doc_branch()
        elif self._to_finish("test-agent"):
            return not self._acceptance() and self._all_out()
        return False

    def _salvage_reattach(self, role: str, phase_id: str | None,
                          verdict_path: Path,
                          label: str) -> tuple[dict, str | None] | None:
        """The verdict the interrupted round had already written, with the
        session that wrote it — or None, leaving the reattach to
        `_resolve_reattach`.

        A send that hangs after the turn is over leaves a finished round
        behind: the work is committed and the verdict is on disk. Dispatching
        anything there is paying twice for one round. The file is only this
        round's when the record names the same path — an interrupted round
        whose dispatch now computes a different name proves nothing about
        what is lying there."""
        r = self._pending_reattach(role, phase_id)
        if r is None:
            return None
        recorded = r.get("verdict_path")
        if not recorded \
                or Path(recorded).resolve() != Path(verdict_path).resolve():
            if recorded:
                self.log(f"{label} the interrupted round wrote {recorded}, "
                         f"not {verdict_path} — nothing to salvage")
            return None
        verdict = _read_json(verdict_path)
        if not _verdict_valid(role, verdict):
            return None
        self._take_reattach()
        self.log(f"{label} the interrupted round had already written "
                 f"{verdict_path.name} — salvaged, no session dispatched")
        return verdict, r.get("session")

    def _resolve_reattach(self, role: str, phase_id: str | None, prompt: str,
                          verdict_path: Path,
                          label: str) -> tuple[str, str | None]:
        """If this spawn matches the session a crashed run left in flight,
        resume that session with a recovery prompt instead of dispatching
        fresh. The record is spent either way — a crash that
        never heard a session id leaves nothing to resume, and this round is
        the one it belonged to."""
        r = self._pending_reattach(role, phase_id)
        if r is None:
            return prompt, None
        self._take_reattach()
        if not r.get("session"):
            return prompt, None
        self.log(f"{label} reattaching to the interrupted session "
                 f"{r['session']}")
        knew = r.get("plan") or self.state.get("known_phases") or ()
        gained = [f"P{p.id} — {p.title}" for p in self._plan_phases()
                  if p.id not in knew]
        aside = over_a_stop.told(r)
        return (REATTACH_PROMPT.format(
                    verdict_path=verdict_path,
                    tree=REATTACH_ASIDE.format(rows=aside) if aside
                    else REATTACH_TREE)
                + (REATTACH_GAINED.format(phases="; ".join(gained))
                   if gained else "")), r["session"]

    def _plan_phases(self) -> list[Phase]:
        """The plan's phases as the file has them now, none where it cannot be
        read: `_load_plan` is what rules on it."""
        try:
            return parse_plan(self.plan_path.read_text())[0]
        except OSError:
            return []

    def _wait_out_session_limit(self, notice: str, label: str) -> None:
        reset = parse_session_limit_reset(notice)
        if reset is None:
            seconds = float(SESSION_LIMIT_FALLBACK)
            when = "no parseable reset time"
        else:
            seconds = (reset - datetime.now(reset.tzinfo)).total_seconds() \
                + SESSION_LIMIT_GRACE
            when = f"resets {reset.astimezone().isoformat(timespec='minutes')}"
        seconds = max(0.0, min(seconds, float(SESSION_LIMIT_MAX_SLEEP)))
        self.log(f"{label} account session limit — {when}; sleeping "
                 f"{int(seconds)}s, then redispatching the same round "
                 "(no round spent, no nudge)")
        # The fallback for a wall Pilot's halt did not prevent, and halt-aware
        # itself: the file is looked for every HALT_POLL seconds, and once it
        # is there the sleep ends and the redispatch's halt point stops the run.
        # The sleep is no time of the step it falls in (AIWF-198): its clock
        # stands paused through it, and runs again however the sleep ends.
        paused_at = loop_basics._now_iso()
        self._progress(lambda steps: pilot_steps.pause(
            steps, paused_at, reason=USAGE_HALT))
        try:
            remaining = seconds
            while remaining > 0:
                if halt_requested():
                    self.log(f"{label} halt requested — the session-limit "
                             "sleep ends early")
                    return
                step = min(float(HALT_POLL), remaining)
                self._sleep(step)
                remaining -= step
        finally:
            resumed_at = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.resume(
                steps, resumed_at, reason=USAGE_HALT))

    def _sleep(self, seconds: float) -> None:
        """The driver's only wall-clock wait, isolated so tests can take it
        out."""
        time.sleep(seconds)

    def _halt_point(self, where: str) -> None:
        """A safe point: nothing is in flight here, so Pilot's halt file,
        if present, stops the run (`Halted`, caught in `_run`). Every
        dispatch, every iteration of the phase loop, every push, every check
        before one and every take of origin passes one, and so does each look
        at a command that follows a build; the
        devlock wait and the session-limit sleep look for the file as they
        poll."""
        if halt_requested():
            raise Halted(where)

    def _base_dispatch(self, role: str, round_: int, **facts) -> dict:
        """The record of a round of this run's own that works on the base
        branches — a test-agent round, the test-fixer's on a red of the full
        test run, which adds `facts` of its own (`_fix_sweep_red`) — in
        `state["base_dispatches"]` as {role, round, commits}, for the section
        of the slice's own commits after its phases
        that closes the doc phase's diff files and a slice review's
        (`_own_commits`). PilotApp slice 066: a reword such a round made
        on main was in no section, and the doc-writer found it by `git log`.

        On disk before the session, so the records keep dispatch order and
        a test-agent round the resume reattaches finds its own by role and
        round; it has no `commits` until the round's verdict is read
        (`_record_commits`), and a reattached round's is taken again from
        the verdict it now hands back. A round that hands back none, a
        timeout, keeps no `commits`, and the doc diff says so.

        `commits` is what the round's session reported, never a range over
        the base: PilotApp slice 072's ranges in the shared spec tree took
        in some 3,200 lines other Pilot sessions committed meanwhile and
        credited them to the run's own rounds, and slice 069's
        test round rebased main under its own range, so its commits were
        left out (AIWF-285)."""
        records = self.state.setdefault("base_dispatches", [])
        rec = next((r for r in records if r.get("role") == role
                    and r.get("round") == round_), None)
        if rec is None:
            rec = {"role": role, "round": round_, **facts}
            records.append(rec)
        else:
            rec.pop("commits", None)
        self._save_state()
        return rec

    def _read_test_rounds(self) -> None:
        """The commits of an acceptance round whose verdict a stop kept from
        being read, off that verdict (`_record_commits`): the next round of
        Delivery tells by them whose commit it takes out."""
        for rec in self.state.get("base_dispatches") or ():
            if isinstance(rec, dict) and rec.get("role") == "test-agent" \
                    and "commits" not in rec:
                self._record_commits(rec, _read_json(
                    self.slice_dir
                    / f"test_phase_result_r{rec.get('round')}.json"))

    def _record_commits(self, rec: dict, verdict: dict | None) -> None:
        """`rec`'s `commits`: the verdict's, as it stands — None where it
        carries none. An input of the diff files, never a field the run turns
        on, so no verdict is refused for it, and what `_own_commits` cannot
        read becomes a row. A round that handed back no verdict
        (`_protocol_failure`) records nothing."""
        if not isinstance(verdict, dict) or verdict.get("_protocol_failure"):
            return
        rec["commits"] = verdict.get("commits")
        self._save_state()

    # -- the deterministic test gate -----------------------------------------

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
        then every other component's, only when that ran nothing. Root's own
        statement is what the manifest's author made root's gate (KubeCoder's
        is the uv workspace's one pytest run; every component's there would
        also run the disjoint suites for a Python-only phase); where root
        declares none (FieldnotesApp, on purpose: its CI runner runs both
        component suites itself), the whole repo is the gate instead of an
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
        entry's `lint`. `Target: root` lints in two steps too, root's own and
        then the bare `kc project lint`, on the lint's own outcome: a lint
        takes minutes, so one command holds them all. A red lint reds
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
        selection = (rerun.get("selection") if rerun else
                     self._write_selection(ps, target, merge_base, log_path))
        if selection:
            ps["gate_selection"] = selection
        else:
            ps.pop("gate_selection", None)
        self._save_state()
        started = loop_basics._now_iso()
        touched = (self._touched_components(phase_id, target, merge_base)
                   if self._gates_touched(target) else None)
        gates = ([(r, t) for r, t in self._current_rulings()
                  if r.kind == "gate"] if touched is not None else [])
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
        also = (f", and for the components the phase's diff touches: "
                f"{', '.join(touched)}" if touched else "")
        if migration is not None:
            also += (f", then the migration check for the {len(migration[1])} "
                     f"migration(s) the phase adds: `{self.cfg.migration_check}`"
                     if migration[1] else
                     ", then the migration check, owed for the slice's own "
                     "migrations origin came in over at the phase's start: "
                     f"`{self.cfg.migration_check}`")
        running = ", then ".join(
            " ".join(a) for a in (check, argv, argv and lint_twin(argv)) if a)
        self.log(f"[P{phase_id}] gate #{n} running ({running})" + also
                 + (f" — the re-gate of {rerun['run']}'s red" if rerun
                    else "")
                 + (f" — its tests a selection, by {selection['changed']} "
                    f"and {selection['named']}" if selection else "")
                 + (", the paths that differ from origin's "
                    f"{selection['origin'][:12]}, which the phase merged"
                    if selection and selection.get("origin") else ""))
        t0 = time.monotonic()
        projects: list[dict] = []
        runs: list[tuple[str, str]] = []   # (outcome, tail), command by command
        first = 0   # the run whose tail the history row has where none is red
        self._gate_counts = {}
        self._gate_named = {}
        self._gate_kept = {}
        self._gate_dirs = None
        with open(log_path, "w") as log_file:
            if check is not None:
                log_file.write(f"=== the spec check: `{' '.join(check)}` "
                               "===\n")
                runs.append(self._gate_cmd_outcome(
                    phase_id, check, target, log_file, log_path, runner,
                    kc=False))
                projects.append({"project": SPEC_CHECK_NAME,
                                 "cmd": " ".join(check),
                                 "outcome": runs[-1][0]})
            if argv is not None:
                if check is not None:
                    log_file.write(f"\n=== `{' '.join(argv)}` from "
                                   f"{target.gate_cwd} ===\n")
                lint = lint_twin(argv)
                argv, outcome = self._gate_target_verb(
                    phase_id, argv, target, log_file, log_path, runner, runs,
                    selection=selection)
                lint, lint_outcome = self._gate_target_verb(
                    phase_id, lint, target, log_file, log_path, runner, runs,
                    accepts=accepts)
                projects.append({"project": target.name,
                                 "cmd": " ".join(argv), "outcome": outcome,
                                 "lint": {"cmd": " ".join(lint),
                                          "outcome": lint_outcome}})
                # root's lint fell back to the bare command, and it ran:
                # every component's, a touched one's too (AIWF-154)
                bare_lint = (self._is_root(target) and lint == REPO_LINT_ARGV
                             and lint_outcome != "accepted")
                # root declares no tests: every component's are its gate
                whole = (self._other_components(phase_id, target)
                         if outcome == "nothing_ran" and self._is_root(target)
                         else [])
                if whole:   # a suite's tail is the row's, not that
                    first = len(runs)
                for component in whole or touched or ():
                    projects.append(self._gate_component(
                        phase_id, component, target, gates, accepts,
                        log_file, log_path, runner, runs, bare_lint,
                        selection, component in (touched or ()), bool(whole)))
            if migration is not None:
                projects.append(self._gate_migration_check(
                    phase_id, migration, target, log_file, log_path, runner,
                    runs))
        duration_s = int(time.monotonic() - t0)
        for p in projects:
            if p["project"] in (SPEC_CHECK_NAME, MIGRATION_CHECK_NAME):
                continue
            if counts := self._gate_counts.get(p["cmd"]):
                p["test_counts"] = counts
            if kept := self._gate_kept.get(p["cmd"]):
                p["artifacts"] = kept
        gate_cmd = " ".join(argv or check)
        ps["gate_cmd"] = gate_cmd
        ps["gate_projects"] = projects
        # A lint reds the gate and does nothing else: its green never makes
        # a gate green whose tests ran nothing, and its nothing-ran is a
        # project with no lint to run. The migration check is the same.
        tests = [p["outcome"] for p in projects
                 if p["project"] != MIGRATION_CHECK_NAME]
        everything = [o for p in projects for _, o in gate_entry_cmds(p)]
        outcome = ("red" if "red" in everything
                   else "green" if "green" in tests else "nothing_ran")
        # the first red command's tail, else the first command's, or the first
        # component's where root declares no tests
        tail = next((t for o, t in runs if o == "red"),
                    (runs[first:] or runs)[0][1])
        # every test that was run, and every lint that ran green or red
        ran = [f"{cmd} {GATE_OUTCOME_LABELS[o]}"
               for p in projects for i, (cmd, o) in enumerate(gate_entry_cmds(p))
               if o in ("green", "red") or (i == 0 and o == "nothing_ran")]
        ran_text = "; ".join(ran) if len(ran) > 1 else gate_cmd
        if outcome == "green":
            ps["gate_green_commit"] = self.git("rev-parse", "HEAD",
                                               root=target.work_root)
            ps["gate_green_log"] = str(log_path)
        ended = self._tree_now(target.work_root) if tree else None
        ps["gate_tree"] = tree if tree and ended == tree else None
        self._note_greens(
            target.git_root, tree,
            [(cmd.split(), o, str(log_path)) for p in projects
             for cmd, o in gate_entry_cmds(p) if cmd not in reused
             and not (selection and is_test_cmd(cmd.split()))],
            f"P{phase_id} gate r{n}", work_root=target.work_root,
            ended=ended)
        extra = {"projects": projects}
        selected = [p["cmd"] for p in projects
                    if selection and is_test_cmd(p["cmd"].split())
                    and p["cmd"] not in reused
                    and p["outcome"] in ("green", "red")]
        if selected:
            extra["selection"] = {
                "repo": str(Path(target.git_root).resolve()),
                "cmds": selected, **selection}
        if reused:
            extra["reused"] = reused
        row = self._record(phase_id, "gate", n, outcome, tail, None,
                           duration_s, extra=extra, started_at=started)
        self._keep_gate(f"P{phase_id}_{'regate' if rerun else 'gate'}", row,
                        log_path)
        self.log(f"[P{phase_id}] gate #{n} → "
                 f"{GATE_OUTCOME_LABELS[outcome]} ({duration_s}s, "
                 f"{ran_text}) {tail[:120]}")
        if outcome == "nothing_ran":
            what = ("the repo" if self._is_root(target) else
                    ", ".join(p["project"] for p in projects
                              if p["outcome"] == "nothing_ran"))
            self.log(f"[P{phase_id}] {what} defines no tests — "
                     "proceeding unverified, as with no gate")
        return outcome != "red", log_path

    def _gate_target_verb(self, phase_id: str, argv: list[str],
                          target: ResolvedTarget, log_file, log_path: Path,
                          replay: Callable | None, runs: list,
                          accepts: list | None = None,
                          selection: dict | None = None
                          ) -> tuple[list[str], str]:
        """The Target's test, or — given `accepts`, the accept rulings on
        lint — the lint beside it (AIWF-105), run into the gate's log, its
        (outcome, tail) appended to `runs`: (the command whose outcome
        stands, that outcome). `Target: root`'s lint takes two steps — root's
        own statement, then the bare `kc project lint`, every component once,
        only when that ran nothing; the second step's run takes the first's
        place in `runs`. Its test takes the first alone: every component's,
        where root declares none, is the caller's (`_run_gate`). A lint an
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
        if not lint or runs[-1][0] != "nothing_ran" \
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

    def _other_components(self, phase_id: str,
                          target: ResolvedTarget) -> list[str]:
        """The components whose tests are the gate of a `Target: root` that
        declares none: every other one kc lists in the phase's tree, in
        manifest order. Empty where root is the only one: the repo defines
        no tests."""
        others = [name for name in kc_environment.load_project_dirs(target.gate_cwd)
                  if name != target.name]
        if others:
            self.log(f"[P{phase_id}] root declares no tests, so the gate runs "
                     "every component's, each a command of its own: "
                     + ", ".join(others))
        return others

    def _lint_accepts(self) -> list[tuple[Ruling, ResolvedTarget]]:
        """The accept rulings on `lint` as plan.md stands now: the phase
        gate's lint they cover is not run (AIWF-105)."""
        return [(r, t) for r, t in self._current_rulings()
                if r.kind == "accept" and r.verb == "lint"]

    def _target_lint_ruling(self, accepts: list,
                            target: ResolvedTarget) -> Ruling | None:
        """The accept ruling that keeps the Target's own lint from running,
        if any — a whole repo's by any ruling in it."""
        return self._covering(accepts, target.git_root,
                              target.name if target.kind == "project" else None)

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

    @staticmethod
    def _rc_switch(work: Path, name: str) -> bool:
        """The switch `name` of the `.aiworkflowrc` in the tree at `work`: off
        where there is none, or none that loads."""
        work = Path(work)
        if not project_config.config_path(work).is_file():
            return False
        try:
            return getattr(project_config.load(work), name)
        except project_config.ConfigError:
            return False

    @classmethod
    def _gate_selects(cls, work: Path) -> bool:
        """Whether the repo whose tree is at `work` has its phase gates run a
        selection of its tests (`[phase_gate] selection`, AIWF-318): read
        from that tree's own `.aiworkflowrc`, since the statement that
        selects is that tree's too, a sibling repo's or a clone's by its own
        file. Off where there is none, or none that loads: the gate then runs
        the suites whole, which a selection only shortens."""
        return cls._rc_switch(work, "gate_selection")

    @classmethod
    def _doc_gate_selects(cls, work: Path) -> bool:
        """Whether a gate after the full test run, in the repo whose tree is
        at `work`, runs a selection of its tests (`[doc_gate] selection`,
        AIWF-345), read as `_gate_selects` reads the phase gates' switch and
        apart from it."""
        return cls._rc_switch(work, "doc_gate_selection")

    @staticmethod
    def _selection_files(log_path: Path, changed: Iterable[str],
                         named: Iterable[str],
                         component: str | None = None) -> dict[str, str]:
        """The two files a gate run logged in `log_path` selects by, written
        beside that log: `changed`, the paths, `component`'s own where they
        are one command's, and `named`, the tests. Absolute paths."""
        log_path = Path(log_path).absolute()
        own = f"_{component}" if component else ""
        files = {}
        for key, stem, lines in (("changed", f"{own}_changed-files", changed),
                                 ("named", "_named-tests", named)):
            path = log_path.with_name(f"{log_path.stem}{stem}.txt")
            path.write_text("".join(f"{line}\n" for line in lines),
                            errors="surrogateescape")
            files[key] = str(path)
        return files

    def _write_selection(self, ps: dict, target: ResolvedTarget,
                         merge_base: str, log_path: Path
                         ) -> dict[str, str] | None:
        """What a phase gate logged in `log_path` gives its `kc project test`
        commands to select by, written beside that log for this run alone:
        `changed`, the file CHANGED_FILES_ENV names, the paths of the diff its
        components are taken from — `<merge_base>..HEAD` in the phase's tree,
        relative to the repo's root, both ends of a rename among them
        (`_touched_components`) — and `named`, the file NAMED_TESTS_ENV
        names, every test the phase's code-writers named so far
        (`_keep_named_tests`). Absolute paths. None where the repo's gates do
        not select, or the gate runs no kc command.

        A phase whose branch merged origin's commits (`_origin_merged`) has
        the paths that differ between the origin commit it took in and its
        head instead, and that commit as `origin`: the slice's own changes,
        those of its earlier phases among them, which now stand on origin's.
        What origin's commits changed was tested where they were made, and
        the full test run has the suites whole on the two together."""
        if target.gate_argv is None \
                or not self._gate_selects(target.work_root):
            return None
        origin = self._origin_merged(
            target.work_root, self._base_branch(target.git_root), merge_base)
        # -z, so that git quotes no name
        changed = [name for name in self.git_raw(
            "diff", "--name-only", "--no-renames", "-z",
            f"{origin or merge_base}..HEAD",
            root=target.work_root).split("\0") if name]
        files = self._selection_files(log_path, changed,
                                      ps.get("named_tests") or [])
        return {**files, "origin": origin} if origin else files

    def _spec_check_argv(self, target: ResolvedTarget,
                         merge_base: str) -> list[str] | None:
        """The spec check a phase on `target` opens its gate with — over
        the phase's tree, against `merge_base`, the base the review reads
        as the caller just re-took it — or None for a phase on any repo
        other than the spec repo (AIWF-68)."""
        if not self._is_spec_root(target.git_root):
            return None
        return spec_check_argv(merge_base, target.work_root)

    def _migration_paths(self, target: ResolvedTarget) -> tuple[str, ...]:
        """`.aiworkflowrc`'s `migrations.paths` for a phase on `target`
        (AIWF-140): the file describes the repo it sits in, so they hold for
        a Target in the invoking repo, and none for any other."""
        if Path(target.git_root).resolve() != Path(self.repo_root).resolve():
            return ()
        return self.cfg.migration_paths

    def _migration_check(self, target: ResolvedTarget, merge_base: str,
                         owed: list[str] | None = None
                         ) -> tuple[list[str], list[str], list[str]] | None:
        """(the migration check's command, the migrations the phase adds,
        the slice's own it is owed for) when the phase's diff —
        `<merge_base>..HEAD` in its tree, the range its reviewer reads —
        adds a file under
        `migrations.paths`, or its start took origin over the slice's own
        migrations (`owed`, `_owed_migrations`), else None (AIWF-140).
        Added alone, never edited or deleted: a new migration is what makes
        a new head. `--no-renames`, so a migration the phase renumbered by
        a rename is added under its new name."""
        globs = self._migration_paths(target)
        if not globs or not self.cfg.migration_check:
            return None
        added = [name.strip() for name in self.git(
            "diff", "--name-only", "--no-renames", "--diff-filter=A",
            f"{merge_base}..HEAD", "--", *glob_pathspecs(globs),
            root=target.work_root).splitlines() if name.strip()]
        if not added and not owed:
            return None
        return (migration_check_argv(self.cfg.migration_check), added,
                list(owed or []))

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

    def _has_gate(self, target: ResolvedTarget) -> bool:
        """Whether a phase on `target` has a deterministic gate: a command
        of its own, or the spec check, which a spec-repo phase has with a
        manifest or without one."""
        return (target.gate_argv is not None
                or self._is_spec_root(target.git_root))

    @staticmethod
    def _gates_touched(target: ResolvedTarget) -> bool:
        """Whether this Target's gate also runs the components its diff
        touches (AIWF-91): every component, `root` included — in the
        invoking repo or a sibling's, worked in place or in a shared repo's
        worktree. Root's own gate is the manifest's statement for root, not
        the repo whole (AIWF-154 — a root phase made a Go change under
        KubeCoder's worker/ and gated green without the worker's suite);
        only a repo path or a GitHub clone gates the repo whole. Where the
        manifest lists root alone, `touched_components` yields nothing."""
        return target.kind == "project"

    def _touched_components(self, phase_id: str, target: ResolvedTarget,
                            merge_base: str) -> list[str]:
        """The components other than the Target that the phase's diff
        touches, in manifest order (`touched_components`). The diff is
        `<merge_base>..HEAD` in the phase's tree — the range its reviewer
        reads, from the merge base the caller just re-took (AIWF-104) — and
        the components are kc's list there, so one the
        phase registered is seen, and the `[[component_paths]]` of the
        `.aiworkflowrc` there (`_component_paths_owned`). Where a file goes
        to no component — none holds it, kc lists no root and no component
        at the repo root takes it — no gate covers it, and the log says so.
        `--no-renames` names both ends of a rename, so a file moved out of a
        component touches it."""
        components = kc_environment.load_project_dirs(target.gate_cwd)
        changed = self.git("diff", "--name-only", "--no-renames",
                           f"{merge_base}..HEAD", root=target.work_root)
        owned = self._component_paths_owned(
            f"[P{phase_id}]", Path(target.work_root), components,
            f"{merge_base}..HEAD")
        touched, uncovered = touched_components(
            components, target.work_root, changed, target.name, owned=owned)
        if uncovered:
            self.log(f"[P{phase_id}] the phase's diff touches files no "
                     "component takes and kc lists no root — no gate "
                     "covers them")
        return touched

    def _component_paths_owned(self, label: str, work: Path,
                               components: dict[str, Path], *between: str
                               ) -> dict[str, set[str]]:
        """Each component that names its paths in the `.aiworkflowrc` of the
        tree at `work` → the files of a diff there, `between` as git takes
        it (a phase's `<merge_base>..HEAD`, two trees), those paths match
        (AIWF-243): read from the tree the gate runs on, as kc's list is. An
        entry counts only for a component `components` lists at the repo
        root; preflight refuses any other. Where the tree has no
        `.aiworkflowrc`, no component names its paths; where its file does
        not load, none does either, and one log line, headed `label`, says
        why — the gate goes on without them, never bails."""
        if not project_config.config_path(work).is_file():
            return {}
        try:
            entries = project_config.load(work).component_paths
        except project_config.ConfigError as e:
            first = next((line.strip() for line in str(e).splitlines()
                          if line.strip()), type(e).__name__)
            self.log(f"{label} the .aiworkflowrc in the gate's tree does not "
                     "load, so the gate takes no `[[component_paths]]`: "
                     f"{first}")
            return {}
        owned: dict[str, set[str]] = {}
        for component, globs in entries:
            cwd = components.get(component)
            if cwd is None or Path(cwd).resolve() != work.resolve():
                continue
            owned[component] = {
                name.strip() for name in self.git(
                    "diff", "--name-only", "--no-renames", *between, "--",
                    *glob_pathspecs(globs), root=work).splitlines()
                if name.strip()}
        return owned

    def _gate_component(self, phase_id: str, component: str,
                        target: ResolvedTarget, gates: list, accepts: list,
                        log_file, log_path: Path, replay: Callable | None,
                        runs: list, bare_lint: bool = False,
                        selection: dict | None = None, touched: bool = True,
                        whole: bool = False) -> dict:
        """One component gated beside the Target, as the Target is — `kc
        project test --project <c>`, then the lint beside it (AIWF-105),
        from the Target's tree, into the same log, each under a header, each
        run's (outcome, tail) appended to `runs` — or, where a gate ruling
        covers it, both waived unrun as `_phase_gate` waives a Target; a
        lint an accept ruling covers alone is not run (`_lint_accepted`).
        The phase's diff touches it (`touched`), or `Target: root` declares
        no tests and every component's are its gate (`whole`): one the diff
        does not touch is there for its test, and has no `lint` where root's
        own lint ran. With `bare_lint`, root's lint fell back to the bare
        command, which ran every component's: not run again, said under its
        header, and recorded `covered` (AIWF-154). Its `gate_projects` entry
        either way. `replay` and `selection` are `_gate_cmd_outcome`'s."""
        argv, lint = component_gate_argv(component), component_lint_argv(component)
        cmd, lint_cmd = " ".join(argv), " ".join(lint)
        touches = f"the phase's diff touches {component}: "
        where = "root declares no tests: " if whole else touches
        ruling = self._covering(gates, target.git_root, component)
        if ruling is not None:
            why = ("root declares none of its own" if whole
                   else "the phase's diff touches it")
            self.log(f"[P{phase_id}] test gate for {component} ({why}) waived "
                     "by plan.md's `## Driver rulings` (substitute: "
                     f"{ruling.substitute_text}) — not run")
            self._report_ruling(ruling, "phase gate")
            log_file.write(f"\n=== {where}"
                           f"`{cmd}` and `{lint_cmd}` waived by plan.md's `## "
                           f"Driver rulings` (substitute: "
                           f"{ruling.substitute_text}) — not run ===\n")
            log_file.flush()
            return {"project": component, "cmd": cmd, "outcome": "waived",
                    "lint": {"cmd": lint_cmd, "outcome": "waived"}}

        def run(verb_argv: list[str], why: str) -> str:
            log_file.write(f"\n=== {why}`{' '.join(verb_argv)}` ===\n")
            log_file.flush()
            runs.append(self._gate_cmd_outcome(phase_id, verb_argv, target,
                                               log_file, log_path, replay,
                                               selection=selection))
            return runs[-1][0]

        entry = {"project": component, "cmd": cmd, "outcome": run(argv, where)}
        ruling = self._covering(accepts, target.git_root, component)
        if ruling is not None and touched:
            self._lint_accepted(phase_id, lint, ruling, log_file, touches)
            outcome = "accepted"
        elif bare_lint:
            bare = " ".join(REPO_LINT_ARGV)
            log_file.write(f"\n=== `{lint_cmd}` not run — the bare `{bare}` "
                           "above ran every component ===\n")
            log_file.flush()
            self.log(f"[P{phase_id}] `{lint_cmd}` not run — root's gate fell "
                     f"back to the bare `{bare}`, which ran every component")
            outcome = "covered"
        elif touched:
            outcome = run(lint, touches)
        else:
            return entry
        return {**entry, "lint": {"cmd": lint_cmd, "outcome": outcome}}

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

    @staticmethod
    def _is_root(target: ResolvedTarget) -> bool:
        """`Target: root` — the component the plan's authors mean as the
        repo as a whole, its own gate taken in two steps, the components its
        diff touches beside it (`_run_gate`, AIWF-154)."""
        return target.kind == "project" and target.name == ROOT_COMPONENT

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

    # -- a green taken from an earlier run (AIWF-142) --------------------------
    #
    # Slice 034's doc gate ran lint, build and test for 575 s over a diff of
    # docs alone, minutes after the sweep had run them green; slice 033's
    # sweep ran again for 6.6 minutes after a one-line comment edit. Every
    # gate the driver runs records each command that went green or ran
    # nothing, with the content hash of the tree it ran on (`content_tree`,
    # AIWF-93's), in `state["gate_greens"]`; a later gate takes it in place
    # of running the command (`_earlier_green`). A phase gate's test over a
    # selection is no green of the suite, and is never recorded (AIWF-318),
    # nor is one of a gate after the full test run (AIWF-345).

    def _tree_now(self, root: Path) -> str | None:
        """`content_tree` of `root`, None where git cannot say: the gate then
        takes nothing from an earlier run and leaves nothing for a later
        one."""
        try:
            return loop_git.content_tree(root)
        except ValueError:
            return None

    def _put_tree(self, root: Path, now: str, left: str) -> None:
        """`put_tree`, whose failure stops the run: what is not to stay in the
        tree is kept by then, and nothing may run over the two together."""
        try:
            put_tree(root, now, left)
        except ValueError as e:
            raise Bailout("protocol_failure", details=(
                f"{e}. What came into {root} over the stop is kept in the slice "
                "folder's set-aside/, and is in the tree still, beside what the "
                "stopped session had left there: take it out, then resume")
            ) from None

    def _green_of(self, root: Path, component: str | None, verb: str,
                  tree: str, work_root: Path | None = None,
                  tail: bool = False) -> dict | None:
        """The latest record of `kc project <verb>` for `component` (None:
        the whole repo's command) at `root` that stands on `tree`, with
        `why` it stands; else None. It stands:

        - on the tree it ran on;
        - for a `test`, across a change of Markdown, or of Python comments
          and formatting, alone (`behaviour_unchanged`);
        - for a `test`, across a change of those and of docstrings, where no
          file whose docstring changed is `component`'s: what a suite reads
          of a docstring, it reads of its own component's (AIWF-313: slice
          088's second sweep ran every suite for 34 minutes over two
          re-wrapped docstrings of the backend's);
        - at the tail (`tail`: the wrap-up's gate, Delivery's and the fixes
          pass's), across any change that touches none of
          `component`'s files, for every verb (AIWF-313).

        The tail's rule is a phase gate's, which runs the components its
        diff touches: a component's green says nothing of what another
        component's change does to it. What says that is the sweep, which
        runs them all on one tree, so a green counts here from the last
        sweep on alone: one that sweep took or ran, or one a gate after it
        ran (`_since_sweep`)."""
        repo = str(Path(root).resolve())
        rows = self._green_rows(repo, component, verb)
        for g in rows:
            if g.get("tree") == tree:
                return {**g, "why": "on the same tree"}
        if verb == "test":
            for g in rows:
                if behaviour_unchanged(repo, g.get("tree") or "", tree):
                    return {**g, "why": "only Markdown, or Python comments "
                                        "and formatting, changed since"}
        if component is None:
            return None
        if verb == "test":
            for g in rows:
                old = g.get("tree") or ""
                docstrings = text_changes(repo, old, tree)
                if docstrings and self._not_in(component, repo, docstrings,
                                               old, tree, work_root):
                    return {**g, "why": "only Markdown, Python comments and "
                                        "formatting, and docstrings outside "
                                        f"{component}, changed since"}
        if tail:
            for old, g in self._since_sweep(repo, component, verb, rows):
                if self._component_same(component, verb, repo, old, tree,
                                        work_root):
                    return {**g, "why": f"nothing of {component} changed "
                                        "since"}
        return None

    def _green_rows(self, repo: str, component: str | None,
                    verb: str) -> list[dict]:
        """The records of `kc project <verb>` for `component` in `repo`, the
        latest first."""
        return [g for g in reversed(self.state.get("gate_greens") or [])
                if (g.get("repo"), g.get("component"), g.get("verb"))
                == (repo, component, verb)]

    def _since_sweep(self, repo: str, component: str, verb: str,
                     rows: list[dict]) -> Iterator[tuple[str, dict]]:
        """The greens among `rows` — `component`'s `verb`, the latest first
        — that count from the run's last sweep on, each with the tree it
        stands on: those that sweep or a later gate ran, on their own, then
        the one the sweep took from an earlier gate, on the sweep's. Nothing
        where no sweep of this run took the repo in, nor for a command it
        left red, which no gate has run green since."""
        sweep = self.state.get("gate_sweep") or {}
        swept = (sweep.get("trees") or {}).get(repo)
        if not swept:
            return
        # the run that took this repo in, where a later one was made for
        # origin's commits in others (`_full_run_for_push`)
        since = (sweep.get("since") or {}).get(repo, sweep.get("run"))
        for g in rows:
            if (g.get("sweep") or 0) >= since:
                yield g["tree"], g
        taken = self._green_of(Path(repo), component, verb, swept)
        if taken is not None:
            yield swept, taken

    def _component_same(self, component: str, verb: str, repo: str, old: str,
                        new: str, work_root: Path | None = None) -> bool:
        """Whether none of `component`'s files changed between the trees
        `old` and `new` of `repo` — for a `test`, none but for text
        (`changed_files`), which it takes a green across in any
        component. Under a `root` that declares no tests, a file that is
        root's alone is every component's for a `test`, as a phase gate there
        has every component's for its own: nothing else would test it."""
        try:
            files = [name for name, kind
                     in every_changed_file(Path(repo), old, new)
                     if verb != "test" or kind != "text"]
        except ValueError:
            return False
        return self._not_in(component, repo, files, old, new, work_root,
                            roots=verb == "test"
                            and self._root_ran_no_test(repo))

    def _root_ran_no_test(self, repo: str) -> bool:
        """Whether `kc project test --project root` of `repo` found nothing to
        run when it last came to an end in this run, which is how a gate knows
        a root that declares no tests."""
        last = next(iter(self._green_rows(repo, ROOT_COMPONENT, "test")), {})
        return last.get("outcome") == "nothing_ran"

    def _not_in(self, component: str, repo: str, files: Sequence[str],
                old: str, new: str, work_root: Path | None = None,
                roots: bool = False) -> bool:
        """Whether none of `files`, among those that differ between the trees
        `old` and `new` of `repo`, is `component`'s, as the phase gate maps
        a diff (`touched_components`, `[[component_paths]]` included). False
        wherever the driver cannot tell whose a file is, so that a gate runs
        what it cannot attribute: the repo's manifest, which holds every
        component's commands; a file no component takes; a component whose
        directory is not in the repo; a list kc cannot give. Given `roots`,
        what is `root`'s is `component`'s too. `work_root` is where the tree
        `new` is, when that is not the repo's own checkout."""
        work = Path(work_root or repo)
        if not files:
            return True
        if str(MANIFEST_REL) in files:
            return False
        try:
            components = kc_environment.load_project_dirs(work)
        except Exception:   # kc cannot list them
            return False
        cwd = components.get(component)
        if cwd is None or not Path(cwd).resolve().is_relative_to(
                work.resolve()):
            return False
        touched, uncovered = touched_components(
            components, work, "\n".join(files), "",
            owned=self._component_paths_owned("[gate]", work, components,
                                              old, new))
        return not uncovered and component not in touched and not (
            roots and ROOT_COMPONENT in touched)

    def _earlier_green(self, root: Path, argv: list[str], tree: str | None,
                       work_root: Path | None = None,
                       tail: bool = False) -> dict | None:
        """What stands for the gate command `argv` at `root` on `tree`: a
        green — or a "nothing ran" — of the same command recorded earlier in
        this run, where `_green_of` says it stands, by the tail's rule too
        where the gate is one of the tail's (`tail`). A `lint` or `build`
        reads Markdown, comments and formatting (a docs build, a Markdown
        lint, a formatter's check), so but for the tail's rule it is taken
        on the same tree alone. The whole repo's command (`kc project
        <verb>`, bare) is every component's: it is taken from a run of it,
        or else from each component's own, where every one stands. A red is
        never recorded, so never taken. None where nothing stands, and
        without a tree. The record: `outcome`, the `run` it came from, its
        `log` (None for each component's own) and `why` it stands. `root` is
        the repo's own checkout, which names it whatever tree the gate runs
        in; `work_root`, where that tree is when it is elsewhere (a shared
        repo's worktree), lists its components. A component whose files
        another repo holds goes by that repo's tree and not by `tree`
        (`_green_elsewhere`)."""
        key = gate_cmd_key(argv)
        if key is None or not tree:
            return None
        component, verb = key
        away = self._held_elsewhere(work_root or root)

        def own(component: str | None) -> dict | None:
            if component in away:
                return self._green_elsewhere(root, component, verb,
                                             away[component], work_root)
            return self._green_of(root, component, verb, tree, work_root,
                                  tail)
        # the bare command ran the suites of another repo's files too
        found = own(component) if component is not None or not away else None
        if found is not None or component is not None:
            return found
        try:
            components = list(kc_environment.load_project_dirs(Path(work_root or root)))
        except Exception:   # kc cannot list them: nothing stands
            return None
        parts = [own(c) for c in components]
        if not parts or None in parts:
            return None
        whys = list(dict.fromkeys(p["why"] for p in parts))
        if len(whys) > 1 and "on the same tree" in whys:
            whys.remove("on the same tree")
        return {"outcome": ("green" if any(p["outcome"] == "green"
                                           for p in parts) else "nothing_ran"),
                "run": ", ".join(dict.fromkeys(p["run"] for p in parts)),
                "log": None,
                "why": "each component's own, " + "; ".join(whys)}

    def _held_elsewhere(self, root: Path) -> dict[str, str | None]:
        """The components of the repo at `root` whose files another repo holds
        (held_elsewhere.py): each → that repo as the run's record names it,
        None where no checkout holds them. kc is asked once for a manifest as
        it stands: empty without one, or where kc cannot list it."""
        root = Path(root)
        try:
            manifest = (root / MANIFEST_REL).read_bytes()
        except OSError:
            return {}
        known = self._elsewhere.get(str(root))
        if known is None or known[0] != manifest:
            try:
                known = (manifest, held_elsewhere.outside(
                    kc_environment.load_project_dirs(root), root))
            except Bailout:
                return {}
            self._elsewhere[str(root)] = known
        if not known[1]:
            return {}
        keys = {Path(key).resolve(): key
                for key in self.state.get("bases") or ()}
        return {name: (keys.get(repo, str(repo)) if (
                           repo := held_elsewhere.repo_of(cwd)) else None)
                for name, cwd in known[1].items()}

    def _stands_elsewhere(self, root: Path, repo: str | None,
                          work_root: Path | None = None
                          ) -> tuple[str, str] | None:
        """What a green of a component of `root` that `repo` holds the files of
        stands on: that repo's tree, and the manifest of `root`, which has the
        command. None where either cannot be read."""
        tree = self._tree_now(Path(repo)) if repo is not None else None
        try:
            manifest = (Path(work_root or root) / MANIFEST_REL).read_bytes()
        except OSError:
            return None
        return ((tree, hashlib.sha256(manifest).hexdigest()[:16]) if tree
                else None)

    def _green_elsewhere(self, root: Path, component: str, verb: str,
                         repo: str | None, work_root: Path | None = None
                         ) -> dict | None:
        """`_green_of` for a component whose files `repo` holds (AIWF-337): its
        green stands on that repo's tree, whatever moved in `root`, which only
        lists it. RecipeImportServer's `client` stood on a green of its own
        while RecipeImportClient had moved a whole phase. It stands across a
        change of Markdown, or of Python comments and formatting, alone too,
        and across nothing else: which files are the component's is that repo's
        to say. What it was held against is kept for `_note_greens`, which
        records the run that comes of this where that still stands."""
        here = str(Path(root).resolve())
        at = self._stands_elsewhere(root, repo, work_root)
        self._looked_on[here, component, verb] = at
        if at is None:
            return None
        tree, manifest = at
        rows = [g for g in self._green_rows(here, component, verb)
                if g.get("manifest") == manifest]
        name = Path(repo).name
        for g in rows:
            if g["tree"] == tree:
                return {**g, "why": f"on the same tree of {name}, which holds "
                                    "its files"}
        for g in rows if verb == "test" else ():
            if behaviour_unchanged(repo, g["tree"], tree):
                return {**g, "why": "only Markdown, or Python comments and "
                                    f"formatting, changed in {name}, which "
                                    "holds its files, since"}
        return None

    @staticmethod
    def _earlier_said(found: dict) -> str:
        """An earlier green as a gate's log and the narration say it."""
        return (f"{GATE_OUTCOME_LABELS[found['outcome']]} in {found['run']}, "
                f"{found['why']}"
                + (f" (its output: {found['log']})" if found.get("log") else ""))

    def _note_greens(self, root: Path, tree: str | None,
                     ran: list[tuple[list[str], str, str]], run: str,
                     work_root: Path | None = None,
                     ended: str | None | bool = False) -> None:
        """Record each gate command in `ran` — (argv, outcome, log) — that
        went green or ran nothing on `tree`, the tree of the repo at `root`
        (in `work_root`, where it is elsewhere) when the run began, as
        `run`'s (the history row's role and round, as the narration names
        it), for a later gate to take (`_earlier_green`), with the number of
        the run's last sweep as `sweep`: that sweep's own, or run since it
        (`_since_sweep`). Only where the
        tree is still `tree` — `ended`, where the caller has just hashed
        it: a suite that changed it ran on a tree that is not there any
        more. A command an earlier run stood for is not in `ran`; a red is
        never recorded.

        One of a component whose files another repo holds is recorded on that
        repo's tree, with the `manifest` its command is from
        (`_green_elsewhere`), and a bare command that ran one beside others is
        not recorded at all."""
        kept = [(gate_cmd_key(argv), outcome, log) for argv, outcome, log in ran
                if gate_cmd_key(argv) is not None
                and outcome in ("green", "nothing_ran")]
        if not tree or not kept:
            return
        if ended is False:
            ended = self._tree_now(work_root or root)
        if ended != tree:
            return
        repo = str(Path(root).resolve())
        greens = self.state.setdefault("gate_greens", [])
        away = self._held_elsewhere(work_root or root)
        for (component, verb), outcome, log in kept:
            on, by = tree, {}
            if component in away:
                at = self._stands_elsewhere(root, away[component], work_root)
                if at is None or at != self._looked_on.get(
                        (repo, component, verb)):
                    continue
                on, by = at[0], {"manifest": at[1]}
            elif component is None and away:
                continue
            greens[:] = [g for g in greens
                         if (g.get("repo"), g.get("component"), g.get("verb"),
                             g.get("tree")) != (repo, component, verb, on)]
            greens.append({"repo": repo, "component": component, "verb": verb,
                           "tree": on, **by, "outcome": outcome, "run": run,
                           "log": str(log),
                           "sweep": self.state.get("sweep_runs", 0)})
        self._save_state()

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

    def _review_set_now(self, phase: Phase) -> tuple[
            list[tuple[str, str]], list[tuple[str, tuple[str, ...]]]] | None:
        """The pairs `phase`'s `Review:` file lists now and its lines naming
        more than one commit — None when the phase declares none or the
        file cannot be read (missing, mostly: the phase writes it)."""
        if phase.review is None:
            return None
        try:
            text = (self.slice_dir / phase.review).read_text()
        except (OSError, ValueError):
            return None
        return review_set_pairs(text), review_set_ambiguous(text)

    @staticmethod
    def _review_set_start(ps: dict) -> set[tuple[str, str]]:
        """The pairs the phase's `Review:` file held when the phase began.
        Read leniently: no snapshot (a phase begun on a plugin that took
        none) or an entry off-shape is an empty baseline — every pair then
        counts as the phase's, which over-reports rather than hides work."""
        start = ps.get("review_set_start")
        if not isinstance(start, list):
            return set()
        return {(p[0], p[1]) for p in start
                if isinstance(p, list) and len(p) == 2
                and all(isinstance(x, str) for x in p)}

    @staticmethod
    def _review_set_ambiguous_start(
            ps: dict) -> set[tuple[str, tuple[str, ...]]]:
        """The lines naming more than one commit the phase's `Review:` file
        held when the phase began, read as leniently as `_review_set_start`:
        no snapshot or an off-shape entry is skipped, and every such line
        then counts as the phase's."""
        start = ps.get("review_set_ambiguous_start")
        if not isinstance(start, list):
            return set()
        return {(e[0], tuple(e[1])) for e in start
                if isinstance(e, list) and len(e) == 2
                and isinstance(e[0], str) and isinstance(e[1], list)
                and all(isinstance(sha, str) for sha in e[1])}

    def _review_secrets(self, never: list[str], outputs: Path, r: int,
                        root: Path, ranges: list[tuple[str, str]],
                        phase_id: str | None = None,
                        stem: str = "gate_fixer",
                        who: str = "test-fixer") -> str:
        """The Secret and never-print paragraphs of a test-fixer's dispatch
        that reads `ranges` (AIWF-51) — each ending in its blank line — or
        empty: the gate's, over phase `phase_id`'s range, or a sweep red's,
        over every phase's in that repo. `never` is those phases' never-print
        paths.

        A range that changes Secret data is written out redacted to
        `<stem>_r<N>.diff` beside the round's files, and the fixer reads
        that instead of running `git diff` — which would print the values
        before it knew what the diff held. Telling costs a `--name-only`:
        only a range touching a file the redactor examines is diffed and
        redacted, so a range of code alone costs nothing more.
        `--no-renames` names both ends of a rename, so a manifest renamed
        to a suffix the redactor skips is still seen. The
        never-print paths are held out of every diff the driver takes — not
        of the stats, whose names are fine to show — and the fixer is given
        the commands that print none of their content. A range the redactor
        cannot redact stops the run here, before the fixer is spawned."""
        excludes = [f":(exclude){p}" for p in never]
        spec = ["--", ".", *excludes] if excludes else []
        redacted: dict[tuple[str, str], str] = {}
        stubbed = 0
        for base, head in ranges:
            names = self.git("diff", "--name-only", "--no-renames",
                             f"{base}..{head}", *spec, root=root)
            # a name git C-quoted (core.quotePath) ends in its quote
            if any(is_examined(name.strip().strip('"'))
                   for name in names.splitlines()):
                redacted[(base, head)], count = self._redact(
                    self.git_raw("diff", f"{base}..{head}", *spec, root=root),
                    base, head, root, phase_id)
                stubbed += count
        named = " and ".join(f"`{base}..{head}`" for base, head in ranges)
        tool = TOOLS_DIR / "redact_secrets.py"
        notes = ""
        if stubbed:
            sections = []
            for base, head in ranges:
                if (base, head) not in redacted:
                    redacted[(base, head)], _ = self._redact(
                        self.git_raw("diff", f"{base}..{head}", *spec,
                                     root=root),
                        base, head, root, phase_id)
                stat = self.git("diff", "--stat=100", f"{base}..{head}",
                                root=root)
                diff = redacted[(base, head)].rstrip("\n")
                sections.append(
                    f"{root} — git diff {base[:12]}..{head[:12]}"
                    f"\n\n{stat}\n\n{diff}\n")
            path = outputs / f"{stem}_r{r}.diff"
            path.write_text("\n".join(sections))
            self.log((f"[P{phase_id}] {who}" if phase_id else f"[{who}]")
                     + f" handed {path}: {stubbed} Secret data line(s) stubbed")
            notes += REVIEW_SECRETS_NOTE.format(
                path=path, ranges=named, root=root, tool=tool,
                held_out=(", the never-print paths below held out"
                          if never else ""))
        if never:
            notes += NEVER_PRINT_NOTE.format(
                paths=", ".join(f"`{p}`" for p in never), root=root,
                excludes=" ".join(shlex.quote(e) for e in excludes),
                tool=tool, ranges=named)
        return notes

    # -- the phase loop ------------------------------------------------------

    def _run_phases(self) -> None:
        """Work the plan front to back until no unfinished phase remains.
        The plan is re-parsed every iteration — phases appended mid-run are
        picked up in document order."""
        self.state["run_phase"] = "phases"
        self._save_state()
        while True:
            phases = self._load_plan()
            pending = next((p for p in phases if not p.done), None)
            if pending is None:
                return
            self._halt_point(f"before P{pending.id}")
            self._run_phase(pending)

    def _executor_where(self, target: ResolvedTarget) -> str:
        """The clause locating the phase's working tree when it is not the
        invoking repo's: a sibling path or a sibling repo's component, or a
        shared repo's worktree — the session itself spawns in the invoking
        repo, so the prompt must carry the pointer. The invoking repo named
        by its own path is no sibling. The worktree's clause names the shared
        checkout too: the plan lives there, on its base, and the worktree's
        own copy of the slice tree is not the plan."""
        work, root = target.work_root, target.git_root
        if work != root:
            base = self._base_branch(root)
            return (f" in the worktree {work} — a linked checkout of {root}; "
                    f"{root}'s own tree stays on {base}, and the plan is "
                    f"edited there, never under {work}/slices")
        if Path(root).resolve() == self.repo_root.resolve():
            return ""
        return f" in the sibling repo {root}"

    def _pointers(self, target: ResolvedTarget, phase_id: str) -> str:
        """What every executor dispatch carries at its tail: the close-out
        report's path and tool, the project's change-discipline doc, plus the
        gate waiver, the project's line limit and the skills the phase names
        where they apply."""
        return (self._gate_waived_note(target) + self._philosophy_line()
                + self._limit_line() + self._skill_line(phase_id)
                + self._close_out_line())

    def _close_out_line(self, *, relabel: bool = False) -> str:
        """CLOSE_OUT_LINE, for the roles of a phase, saying so where the
        wrap-up is over; `relabel` offers that verb too — the reviewer's
        (AIWF-106: PilotApp slice 008's P15 reviewer could only note that a
        closed entry's labels were wrong, and the note left it closed)."""
        return CLOSE_OUT_LINE.format(dispatch_line=dispatch_line(
            self.report_path, relabel=relabel,
            wrapped=bool((self.state.get("wrap_up") or {}).get("outcome"))))

    def _skill_line(self, phase_id: str) -> str:
        """The skills the phase's executor, fix rounds and reviewer are
        pointed at (SKILL_LINE): those named in the phase's own section of
        the plan and in the plan's text outside every phase (phase_scope),
        read from the plan as it stands at this dispatch — a round may have
        edited it. Logged per dispatch that carries it."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            return ""
        skills = resolve_skills(phase_scope(plan_text, phase_id))
        if skills:
            self.log(f"[P{phase_id}] {skills_named(skills)}")
        return skill_line(skills, "this phase")

    def _phase_digest(self, phase_id: str) -> str:
        """The writer's orientation for this round (build_phase_digest): the
        plan and verification.json as they stand, slice.md's intent
        paragraph, and what earlier phases changed — one `--stat` per merged
        phase over that phase's own landed range in its own repo, never the
        base branch since the slice began (in parallel lanes that range
        carries the other lanes' merges). The spec repo's `slices/` tree is
        held out, so the driver's own run record and every other slice's
        folder stay out of it. A merged phase with no range on record
        contributes nothing here — those are reported in the doc phase's
        rows, not the digest. An earlier record the digest could not
        summarise gets a log line, so a run whose writers wrote records
        off-shape says so (`records_without_summary`). A commit outside its
        Target has a `--stat` too, and so has each one that stands for a range
        a rewrite put off the record (`slice_commits.made`)."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        for pid in records_without_summary(plan_text, phase_id):
            self.log(f"[P{phase_id}] digest: P{pid}'s done-record has no "
                     "'Later phases:' block — carried whole")
        try:
            intent = slice_intent((self.slice_dir / "slice.md").read_text())
        except OSError:
            intent = ""
        try:
            criteria = json.loads(
                self.verification_path.read_text()).get("items", [])
        except (OSError, ValueError, AttributeError):
            criteria = []
        touched: list[tuple[str, str]] = []
        for at in slice_commits.made(self):
            pathspec = self._bookkeeping_pathspec(at.root)
            stat = self.git("diff", "--stat=100", f"{at.base}..{at.head}",
                            *(["--", *pathspec] if pathspec else []),
                            root=at.root, check=False)
            if stat:
                touched.append((f"P{at.phase} in {at.root}", stat))
        return build_phase_digest(plan_text, phase_id, intent, criteria,
                                  touched)

    def _philosophy_line(self) -> str:
        """The run profile requires the doc, so the empty case is only a loop
        driven past a preflight that never checked for it."""
        if not self.cfg.design_philosophy:
            return ""
        return PHILOSOPHY_LINE.format(philosophy=self.cfg.design_philosophy)

    def _limit_line(self) -> str:
        """LIMIT_LINE with the stage repo's `[refactor]` limit, read from its
        `.aiworkflowrc` at this dispatch — empty where it sets no table, or
        where the file does not load: guidance is never a stop, and Refactoring
        bails on a file it cannot read."""
        try:
            table = project_config.load(self.repo_root).refactor
        except project_config.ConfigError:
            return ""
        return LIMIT_LINE.format(max_lines=table.max_lines) if table else ""

    def _gate_hint(self, target: ResolvedTarget, merge_base: str) -> str:
        """`_gate_commands_hint`, and where the repo's phase gates run a
        selection of its tests, what that asks of the writer
        (SELECTION_HINT)."""
        hint = self._gate_commands_hint(target, merge_base)
        if target.gate_argv is not None \
                and self._gate_selects(target.work_root):
            hint += f". {SELECTION_HINT}"
        return hint

    def _gate_commands_hint(self, target: ResolvedTarget,
                            merge_base: str) -> str:
        """What the driver's gate will run once the code-writer's round hands
        back, as its dispatch names it — so the writer knows which tests to
        run, while the gate itself is the driver's. kc's verbs are
        cwd-bound: the commands run from the phase's working tree, a shared
        repo's worktree where it has one. A component Target's gate, `root`
        included, takes in every other component the phase's diff touches
        (AIWF-91, AIWF-154), each linted beside its test (AIWF-105). A
        spec-repo phase's gate opens with the spec check against
        `merge_base`, the review's base as the dispatch re-took it
        (AIWF-104), and is that check alone where the phase's tree has no
        manifest (AIWF-68); a sibling repo with none has no gate the driver
        runs. A phase on the invoking repo of a project that names a
        migration check is told the gate closes with it where the phase
        adds a migration (AIWF-140)."""
        work = target.work_root
        check = self._spec_check_argv(target, merge_base)
        spec = (SPEC_CHECK_HINT.format(argv=" ".join(check))
                if check is not None else "")
        first = f"{spec}, then " if spec else ""
        globs = self._migration_paths(target)
        last = (f"; and last, where the phase's diff adds a file under "
                f"{_ticked(globs)}, the project's migration check "
                f"`{self.cfg.migration_check}` from {work}, red on any exit "
                "but 0" if globs and self.cfg.migration_check else "")
        where = "" if work == self.repo_root else f" from {work}"
        if self._is_root(target):
            return (f": {first}`kc project test --project root`{where}, and "
                    "every other component's own, `--project <c>`, when that "
                    "runs nothing (exit 3); `kc project lint --project root`, "
                    "and bare `kc project lint`, every component once, when "
                    "that runs nothing; and both, `--project <c>`, for every "
                    "other component the phase's diff touches, but nothing "
                    f"twice{last}. {NOTHING_RAN_HINT}")
        if target.kind == "project":
            return (f": {first}`kc project test --project {target.name}` and "
                    f"`kc project lint --project {target.name}`{where}, and "
                    "both for every other component the phase's diff "
                    f"touches{last}. {NOTHING_RAN_HINT}")
        if target.gate_argv:
            return (f": {first}`kc project test` and `kc project lint` from "
                    f"{work}{last}")
        if spec:
            return (f": {spec}; and `kc project test` and `kc project lint` "
                    f"from {work} after it, once this phase adds "
                    "`.kubecoder/project.yaml`")
        return (f" — but {work} has no kc manifest, so the driver runs no "
                "gate there: test per that repo's own conventions; if this "
                "phase adds `.kubecoder/project.yaml`, the driver's gate is "
                f"`kc project test` and `kc project lint` from {work}")

    @staticmethod
    def _recorded_commits(ps: dict) -> list[str]:
        """Every commit the driver itself vouched for on this phase's branch:
        the gate's last green. A target with no deterministic gate records
        none."""
        sha = ps.get("gate_green_commit")
        return [sha] if sha else []

    def _landed(self) -> tuple[list[tuple[str, dict]], list[str]]:
        """Every merged phase's landed range — (id, {root, base, head}) in
        the order the phases merged (state order is first-run order) — and,
        apart, the ids of merged phases with no range on record: merged under
        a plugin before 0.9.16, or landed in the crash window between the
        ff-merge and the record (the reconcile path)."""
        ranged: list[tuple[str, dict]] = []
        unranged: list[str] = []
        for pid, ps in self.state["phases"].items():
            if ps.get("status") != "merged":
                continue
            landed = ps.get("landed")
            if isinstance(landed, dict) and landed.get("root") \
                    and landed.get("base") and landed.get("head"):
                ranged.append((pid, landed))
            else:
                unranged.append(pid)
        return ranged, unranged

    def _slice_starts(self) -> dict[str, str]:
        """Where each repo a merged phase made something in stood before the
        slice: {its root, as the first record there has it: the commit under
        that} — the first landed range or commit outside a Target per repo, in
        merge order (`slice_commits.made`), roots compared resolved; or, where
        origin was taken in since, the commit the slice's work follows now
        (`_move_start`). A test-fixer measures a red against it (BEFORE_KNOWN,
        STARTS_LINE). A repo whose phases all merged with no range on record
        has no row, nor has the spec repo for a commit outside a Target, where
        every session commits. While the fixes pass delivers, the commit its
        own work stands on."""
        if self._pass_repos is not None:
            return {key: info["without"]
                    for key, info in self._pass_repos.items()}
        moved = {Path(root).resolve(): sha for root, sha in
                 (self.state.get("slice_starts") or {}).items()}
        starts: dict[str, str] = {}
        seen: set[Path] = set()
        landed = {pid: at["root"] for pid, at in self._landed()[0]}
        for at in slice_commits.made(self):
            root = at.root.resolve()
            if root not in seen and (str(at.root) == landed.get(at.phase)
                                     or not self._is_spec_root(at.root)):
                seen.add(root)
                starts[str(at.root)] = moved.get(root, at.base)
        return starts

    def _move_start(self, root: Path, was: str, tip: str, now: str,
                    merged: bool) -> None:
        """Origin's `tip` taken into the base of `root`, which stood at `was`
        and stands at `now`: the commit before the slice is on origin's side
        of it from here on (state.json's `slice_starts`). Held against the one
        its first phase was cut from, a red that origin's commits brought
        would be the slice's. It is `tip`, or the last of the commits the base
        had before the slice and had not pushed, where the rebase put it, each
        known again whatever sha it has (`slice_commits.same`), since the rebase
        drops one that origin has and every merge;
        `merged` in, those are behind the merge, and it is `tip`. A fix that
        somebody put on origin out of another clone is the slice's, and it is
        the commit under that. Left where
        it was for a repo no phase landed in, and once origin has commits of
        the slice's own, since then no commit of origin's is without them. The
        fixes pass keeps its own (`fixes_delivery._read`)."""
        if self._pass_repos is not None:
            return
        start = self._slice_start(root) if self.state.get("phases") else None
        if start is None:
            return
        fork = self.git("merge-base", tip, was, root=root)
        if fork != start and not self.git_ok("merge-base", "--is-ancestor",
                                             fork, start, root=root):
            return
        older = self.git("rev-list", f"{fork}..{start}", root=root).split()
        came = self.git("rev-list", f"{start}..{tip}", root=root).split()
        stood = self.git("rev-list", f"{tip}..{now}", root=root).split()
        put = slice_commits.same(self, root, older, stood) if older \
            and not merged else set()
        ours = slice_commits.mine(self, root, came)
        if ours:
            first = [sha for sha in came if sha in ours][-1]
            tip = self.git("rev-parse", f"{first}^", root=root)
        elif put:
            tip = next(sha for sha in stood if sha in put)
        self.state.setdefault("slice_starts", {})[str(root)] = tip
        self._save_state()

    def _slice_start(self, root: Path) -> str | None:
        """`_slice_starts`' commit for `root`, compared resolved."""
        here = Path(root).resolve()
        return next((sha for where, sha in self._slice_starts().items()
                     if Path(where).resolve() == here), None)

    def _starts_line(self) -> str:
        """The test and doc phases' STARTS_LINE, or "" with no landing on
        record."""
        starts = self._slice_starts()
        if not starts:
            return ""
        return STARTS_LINE.format(rows="\n".join(
            STARTS_ROW.format(root=root, sha=sha)
            for root, sha in starts.items()))

    def _work_is_in(self, ref: str, sha: str, root: Path) -> bool:
        return self.git_ok("merge-base", "--is-ancestor", sha, ref, root=root)

    def _lost_work(self, phase_id: str, sha: str, branch: str,
                   root: Path) -> Bailout:
        return Bailout(
            "lost_work", phase=phase_id,
            details=f"commit {sha[:12]} is on P{phase_id}'s record as work "
                    f"the driver saw on the branch, and {branch} in {root} "
                    "does not carry it. Something rebuilt the branch or "
                    "replaced the checkout under the run; the loop will not "
                    "carry on over the top of a commit it cannot account "
                    "for: the branch neither carries it nor is a rewrite "
                    "of the phase's work onto its base, with commits of "
                    "its own over that base's tip. "
                    "Check that no second driver is on this slice (each "
                    "holds run.lock), then either restore the branch, "
                    "rebase it onto its base, or clear the phase's record "
                    "in state.json (status, stage, gate_green_commit) to "
                    "run it again from the executor.")

    def _assert_record_still_on(self, phase_id: str, ps: dict, root: Path,
                                branch: str) -> None:
        """Every round hands back onto the branch its predecessors built,
        or onto that branch rewritten (`_take_rewritten_branch`): a writer
        or a test-fixer may rebase it onto its moved base, or reshape its
        commits, and the record follows. A branch the record's commit is
        gone from that is no such rewrite — one a reset dropped back to the
        base, or that no longer carries it — is lost work."""
        missing = [sha for sha in self._recorded_commits(ps)
                   if not self._work_is_in(branch, sha, root)]
        if missing and not self._take_rewritten_branch(
                phase_id, ps, root, self._base_branch(root), branch):
            raise self._lost_work(phase_id, missing[0], branch, root)

    def _take_rewritten_branch(self, phase_id: str, ps: dict, root: Path,
                               base: str, branch: str) -> bool:
        """The record's commits are gone from the branch: was the branch
        rewritten onto its base? True when it was, and the record now
        follows the branch; False when it was not, which is lost work.

        A rewrite drops the gate's green, the move a clean rebase makes in
        `_rebase_onto_moved_base`, so the gate re-runs before the merge.
        Which commits it kept is not checked. The proof is that gate and the
        slice review, which reads the phase's whole landed range at the tail
        as it reads every phase's, the bar the driver's own rebase meets.
        Two shapes are taken:

        - The rebase the driver asked for. `_rebase_onto_moved_base` bails
          asking the operator to rebase the branch onto its moved base, and
          marks the phase `rebase_requested`. A branch that now carries the
          base's tip is that rebase; one still short of it is the same
          request, again.
        - A writer's or a test-fixer's own rewrite, or a hand one: a branch
          that carries the base's tip and has commits of its own over it,
          while the base carries none of the record's commits (that is a
          merge that landed, the reconcile's to finish). A writer rebasing
          onto a moved base on a ruling was lost work until 0.10.150, and
          both remedies the bail offered were lossy: restoring the branch
          undid the rebase, and clearing the record threw away the phase's
          finished work. A branch reset back to its base has no commit of
          its own and stays lost work."""
        req = ps.get("rebase_requested")
        carries = self.git_ok("merge-base", "--is-ancestor", base, branch,
                              root=root)
        if not req:
            recorded = self._recorded_commits(ps)
            if not carries or any(self._work_is_in(base, sha, root)
                                  for sha in recorded):
                return False
            ahead = self.git("rev-list", "--count", f"{base}..{branch}",
                             root=root, check=False)
            if ahead in ("", "0"):
                return False
            new_head = self.git("rev-parse", branch, root=root)
            ps["gate_green_commit"] = None
            self._save_state()
            self.log(f"[P{phase_id}] {branch} was rewritten onto {base} "
                     f"under its record ({recorded[0][:12]} is not on it, "
                     f"now {new_head[:12]}): the gate re-runs, and the slice "
                     "review reads the phase's whole range")
            return True
        if not carries:
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"P{phase_id} waits on the rebase the driver asked "
                        f"for: {base} in {root} moved under {branch}, and "
                        f"the branch still does not carry {base}'s tip. "
                        f"Rebase {branch} onto {base} (or merge {base} into "
                        "it), then resume — the gate re-runs.")
        new_head = self.git("rev-parse", branch, root=root)
        ps["gate_green_commit"] = None
        ps.pop("rebase_requested", None)
        self._save_state()
        old = str(req.get("from") or "?") if isinstance(req, dict) else "?"
        self.log(f"[P{phase_id}] branch rebased by hand as the driver asked "
                 f"({old[:12]} → {new_head[:12]}); the gate re-runs")
        return True

    def _reconcile_branch(self, phase_id: str, ps: dict, root: Path,
                          base: str, branch: str, existing: str) -> bool:
        """Reality-check the phase's record against the repository before the
        branch below is reset or recreated. Returns True when the phase turns
        out to be finished already and the caller has nothing left to run.

        Two ways a branch and its record can disagree, and one of them has a
        benign explanation:

        - The record vouches for a commit the branch does not carry (or there
          is no branch left). If the base branch carries it the merge landed
          and the run died before the record caught up — a resume finishes
          the bookkeeping. If the branch was rewritten onto its base — the
          rebase the driver asked for, or a writer's own — the record
          follows it (`_take_rewritten_branch`). If nothing carries it, the
          work is gone: bail rather than silently rebuild the branch from
          base and spend a round redoing it.
        - The phase is `pending` — the loop knows of no work — but a branch
          of its name exists with commits the base has not got. `git branch
          -D` below would drop them without a word.

        A branch that carries the record and that the base already carries
        whole, at the merge stage, is a merge that landed: the driver's, in
        the window before its cleanup, or the operator's by hand after a
        conflict bail (`_merge_shared`). Its worktree and the branch go, and
        the phase is stamped.
        """
        recorded = self._recorded_commits(ps)
        if ps["status"] == "pending":
            ahead = self.git("rev-list", "--count", f"{base}..{branch}",
                             root=root) if existing else "0"
            if ahead not in ("", "0"):
                raise Bailout(
                    "lost_work", phase=phase_id,
                    details=f"{branch} exists in {root} with {ahead} "
                            f"commit(s) {base} has not got, and P{phase_id} "
                            "is `pending` — the run has no record of that "
                            "work, so deleting the branch for a fresh one "
                            "would drop it unseen. Inspect it, then delete "
                            "the branch yourself or resume the run that "
                            "made it.")
            return False
        if not recorded:
            # Rounds spent before the first gate or review leave no commit on
            # the record — nothing to check them against, and a writer that
            # bailed may well have committed nothing at all.
            return False
        on_branch = bool(existing) and all(
            self._work_is_in(branch, sha, root) for sha in recorded)
        landed = (on_branch and ps.get("stage") == "merging"
                  and self._work_is_in(base, branch, root))
        if on_branch and not landed:
            return False
        if not landed:
            if existing and self._take_rewritten_branch(phase_id, ps, root,
                                                        base, branch):
                return False
            for sha in recorded:
                if not self._work_is_in(base, sha, root):
                    raise self._lost_work(phase_id, sha, branch, root)
        # The merge landed and the record did not: finish the bookkeeping,
        # with the range the merge was about to land. Where that is not on
        # record, or something else was merged by hand, the base's pre-merge
        # sha is not the driver's to reconstruct, and the phase reads as
        # merged with no range (_landed's second list).
        if ps["status"] != "merged":
            landing = ps.pop("landing", None)
            if landing and self._work_is_in(base, landing["head"], root):
                ps["landed"] = landing
            ps.update(status="merged", stage=None)
            slice_commits.find(self, phase_id, ps)
            delivery.note(self)
        put_aside.unseen(self, root, ps)
        self._clear_merged_branch(phase_id, ps, root, base, branch)
        self.log(f"[P{phase_id}] already merged into {base} "
                 f"({recorded[0][:12]}) — stamping")
        self._stamp_done(phase_id)
        return True

    def _clear_merged_branch(self, phase_id: str, ps: dict, root: Path,
                             base: str, branch: str) -> None:
        """What a merged phase leaves behind once the reconcile finds it
        merged: the worktree its record names, and the branch — deleted
        only when the base carries it whole, so a same-named branch with
        work of its own is never dropped unseen."""
        path = ps.pop("worktree", None)
        if path:
            self._remove_worktree(root, Path(path))
            self._save_state()
        if not self.git("branch", "--list", branch, root=root):
            return
        if not self._work_is_in(base, branch, root):
            self.log(f"[P{phase_id}] {branch} left in {root.name}: it "
                     f"carries commits {base} has not got")
            return
        if self._current_branch(root) == branch:
            self.git("checkout", base, root=root)
        self.git("branch", "-D", branch, root=root)

    def _merge_base(self, phase_id: str, root: Path, base: str, branch: str,
                    quiet: bool = False) -> str:
        """The phase's merge base as it stands now: `git merge-base <base>
        <branch>`, taken again at every read of it — every code-writer
        dispatch, every pass of the gate loop and of the review loop, the
        merge's landed record — never once for the phase (AIWF-104).

        A writer may rebase its branch onto a moved base, or merge the base
        into it, inside its round: on an operator ruling, or on its own. A
        base taken once at the phase's start then made `<stale>..HEAD` carry
        the base's own commits, and everything downstream read them as the
        phase's: the gate ran components the phase never touched (PilotApp
        slice 020 P3: the frontend suite, red, made the writer hand back
        blocked), the review read the base's commits, and the landed record
        later phases' digests and the doc phase read was wrong.

        A value other than the one this returned last for the phase is
        logged once, as the move it is — unless `quiet`: the driver's own
        rebase, which narrates itself. The last value is held for this run
        of the phase alone, never in state.json (`_run_phase` drops it as
        it enters), so the first read when a phase starts or resumes logs
        nothing."""
        merge_base = self.git("merge-base", base, branch, root=root)
        last = self._merge_bases.get(phase_id)
        if not quiet and last is not None and last != merge_base:
            self.log(f"[P{phase_id}] merge base moved {last[:12]} → "
                     f"{merge_base[:12]} — {branch} was rebased onto or "
                     f"merged {base}; the phase's range is re-taken")
        self._merge_bases[phase_id] = merge_base
        return merge_base

    def _origin_merged(self, root: Path, base: str, merge_base: str,
                       head: str = "HEAD") -> str | None:
        """The commit of `origin/<base>` that a phase's branch, at `head` in
        `root`, merged and its merge base does not have, None where it merged
        none (AIWF-358).

        A phase that merges a moved origin has every commit origin gained in
        `<merge_base>..HEAD`, beside its own work. PilotApp slice 091's P7
        merged 60: its gate selected tests by the 231 paths the other slices
        had changed, and ran past the hour. A base that took origin itself
        (`_sync_base`, `_take_origin`) has those commits in the merge base,
        and is not this."""
        taken = self.git("merge-base", f"refs/remotes/origin/{base}", head,
                         root=root, check=False)
        if not taken or taken == merge_base or self.git_ok(
                "merge-base", "--is-ancestor", taken, merge_base, root=root):
            return None
        return taken

    def _run_phase(self, phase: Phase) -> None:
        phase_id = phase.id
        ps = self._phase_state(phase_id)
        if ps.get("stage") == "review":
            self._merge_at_gate(phase_id, ps)
        target = self._resolve_target(phase.target, creates=phase.creates)
        self._report_scratch_clone(target)
        self._refuse_ungated_github(phase_id, target,
                                    claimed=bool(phase.creates))
        root = target.git_root
        outputs = self.slice_dir / "phases" / f"P{phase_id}"
        outputs.mkdir(parents=True, exist_ok=True)
        branch = f"phase/{self.slice_num}-P{phase_id}"
        base = self._base_branch(root)
        if ps["status"] != "in_progress" \
                or self._current_branch(root) != branch:
            over_a_stop.clear(self, [root])

        self.log(f"[P{phase_id}] start (target={target.name}, "
                 f"branch={branch}, root={root})")
        try:
            self._fetch_origin(root)
        except Bailout as e:
            # No network is no reason to stop a phase: it goes on from the
            # refs the last fetch left, which only take less of origin.
            self.log(f"[P{phase_id}] origin not fetched in {root.name}, the "
                     "phase goes on from the refs it has — "
                     + " ".join(e.details.split())[:300])
        self._merge_bases.pop(phase_id, None)
        self._drop_fixer_reattach(phase_id)

        # Branch setup (fresh or resume) — over a branch reconciled against
        # what the record says is committed on it.
        existing = self.git("branch", "--list", branch, root=root)
        if self._reconcile_branch(phase_id, ps, root, base, branch, existing):
            return
        fresh = ps["status"] == "pending" or not existing
        taken = None
        if fresh:
            taken = self._sync_base(phase_id, root, base)
        origin_line = self._origin_ahead_line(phase, root, base)
        if self._works_in_worktree(root):
            # A shared checkout never leaves its base: the phase works in a
            # linked worktree of its own, on its branch, and every working-
            # tree read and write below goes there.
            target = target.in_worktree(self._ensure_worktree(
                phase_id, ps, root, base, branch, existing))
        elif fresh:
            if existing:
                self.git("checkout", base, root=root)
                self.git("branch", "-D", branch, root=root)
            self.git("checkout", "-b", branch, base, root=root)
        else:
            self.git("checkout", branch, root=root)
            if self._reattaching(phase_id):
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} "
                         "(worktree preserved for reattach)")
            else:
                self._set_aside(phase_id, ps, root)
                self._reset_tracked(root)
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']}")
        if fresh:
            ps.update(status="in_progress", stage="executor", branch=branch,
                      target=phase.target)
            # origin taken into the base at this start rides every writer
            # round of the phase, a resume's too
            if taken:
                ps["origin_taken"] = taken
            else:
                ps.pop("origin_taken", None)
            # What the phase's review set held before the phase did anything:
            # the slice review reads the pairs, and the lines naming more
            # than one commit, the phase adds or changes.
            if phase.review is None:
                ps["review_set_start"] = None
                ps["review_set_ambiguous_start"] = None
            else:
                pairs, ambiguous = self._review_set_now(phase) or ([], [])
                ps["review_set_start"] = [list(pair) for pair in pairs]
                ps["review_set_ambiguous_start"] = [
                    [clone, list(shas)] for clone, shas in ambiguous]
        self._save_state()
        origin_line = self._origin_taken_line(ps) + origin_line
        work = target.work_root
        where = self._executor_where(target)

        def executor_verdict_path(r: int) -> Path:
            return outputs / f"executor_result_r{r}.json"

        def spawn_executor(build_prompt, kind: str) -> dict:
            """build_prompt(verdict_path) → prompt, to which the phase digest
            is appended; `kind` is the round's on its history row — `first`
            (a phase's opening prompt), `review-fix` (the opening prompt of
            a fix phase the slice review appended), `red-fix` (of a red
            phase, red_run.py) or `gate-fix`. Every
            round is a fresh session — fix rounds read their inputs from the
            digest, the plan and the durable outputs dir, never from the
            prior round's context. A round a crash interrupted keeps its
            number: the in-flight record banked it. What a resume set aside
            rides the first round after it, and is dropped from the state
            only once that round's session returns: a run that dies
            mid-dispatch hands it to the next one. A `done` round's handover
            is kept on the phase for the test-fixer (`_keep_handover`), and
            the tests it names for a gate that selects
            (`_keep_named_tests`)."""
            pending = self._reattach_round("code-writer", phase_id)
            if pending is None:
                ps["executor_rounds"] += 1
            r = ps["executor_rounds"] if pending is None else pending
            self._save_state()
            # The driver's gate after the round is the round's step too.
            self._progress_start(
                "code", r, f"P{phase_id} · "
                + (self._plain_title(phase) if r == 1 else f"code {r}"),
                phase_id, track=f"P{phase_id}")
            prompt = (build_prompt(executor_verdict_path(r)) + "\n"
                      + self._phase_digest(phase_id))
            if ps.get("set_aside"):
                prompt += set_aside_line(ps["set_aside"])
            prompt += origin_line
            verdict, session = self._spawn(
                "code-writer", prompt,
                self.repo_root, executor_verdict_path(r),
                phase_id, r, agent="code-writer", kind=kind,
            )
            if ps.pop("set_aside", None) is not None:
                self._save_state()
            verdict = self._ensure_committed(
                phase_id, "code-writer", session, work,
                verdict, executor_verdict_path(r))
            self._assert_record_still_on(phase_id, ps, root, branch)
            self._keep_outside(phase_id, ps, outputs, target, branch, verdict)
            self._handle_executor_terminals(verdict, phase_id)
            self._keep_handover(phase_id, ps, r, verdict)
            self._keep_named_tests(phase_id, ps, r, verdict, work)
            return verdict

        # ---- executor stage ----
        # Every code-writer dispatch, the gate loop's every pass and the
        # merge each re-take the merge base (`_merge_base`): a writer may
        # have moved it since the last read. A fix phase the slice review
        # appended opens on the review-fix contract (`_fix_phase`), a red
        # phase on its own (red_run.py).
        if ps["stage"] == "executor":
            gate_hint = self._gate_hint(
                target, self._merge_base(phase_id, root, base, branch))
            fix = self._fix_phase(phase_id)
            red = red_run.phase(self.state, phase_id)
            if red is not None:
                spawn_executor(lambda vp: red_run.writer_prompt(
                    self, phase_id, red, target, branch, where, gate_hint,
                    vp), "red-fix")
                self._after_session_plan_check()
            elif fix is None:
                spawn_executor(lambda vp: EXECUTOR_PROMPT.format(
                    phase_id=phase_id, plan_path=self.plan_path,
                    slice_name=self.slice_name, target=phase.target,
                    branch=branch, where=where, gate_hint=gate_hint,
                    verdict_path=vp,
                    pointers=self._pointers(target, phase_id)), "first")
                self._after_session_plan_check()
            else:
                verdict = spawn_executor(
                    lambda vp: self._review_fix_prompt(
                        phase_id, fix, target, branch, where, gate_hint, vp),
                    "review-fix")
                self._after_session_plan_check()
                self._handle_refutations(phase_id, fix, verdict)
            ps["stage"] = "gate"
            self._save_state()

        if not fresh:           # a stop fell between a round and its record
            self._keep_outside(phase_id, ps, outputs, target, branch)

        # ---- gate + executor-fix loop ----
        if ps["stage"] == "gate":
            self._gate_until_green(phase, ps, outputs, target, base, branch,
                                   where, spawn_executor)
            ps["stage"] = "merging"
            self._save_state()

        # ---- merge + stamp ----
        if ps["stage"] == "merging":
            # The landed record's base is taken before anything merges into
            # the base: once the branch is in it, `merge-base <base>
            # <branch>` is the branch's own head, and the range is empty.
            merge_base = self._merge_base(phase_id, root, base, branch)
            # Before a rebase onto a moved base, which flattens the merge
            # origin's commits came in by.
            origin = self._origin_merged(root, base, merge_base, branch)
            if work != root:
                self._merge_shared(phase_id, ps, outputs, target, base,
                                   branch, merge_base, origin)
            else:
                if self._worktree_dirty(root):
                    raise Bailout(
                        "protocol_failure", phase=phase_id,
                        details="worktree dirty at merge — an agent left "
                                "changes outside its commit boundary",
                    )
                behind = self.git("rev-list", "--count", f"{branch}..{base}",
                                  root=root)
                if behind not in ("", "0"):
                    merge_base = self._rebase_onto_moved_base(
                        phase_id, ps, root, base, branch, behind)
                head = self.git("rev-parse", "HEAD", root=root)
                self._regate_for_merge(phase_id, ps, outputs, target, head,
                                       merge_base)
                self._about_to_land(ps, root, merge_base, head, origin)
                self.git("checkout", base, root=root)
                self.git("merge", "--ff-only", branch, root=root)
                self.git("branch", "-D", branch, root=root)
            ps.pop("rebase_requested", None)
            ps.update(status="merged", stage=None, landed=ps.pop("landing"))
            slice_commits.find(self, phase_id, ps)
            put_aside.unseen(self, root, ps)
            delivery.note(self)
            merged_at = loop_basics._now_iso()
            self._progress(lambda steps: pilot_steps.finish_phase(
                steps, phase_id, merged_at))
            self._take_why(f"P{phase_id}")
            self.log(f"[P{phase_id}] merged into {base}")
            self.announce(f"P{phase_id} merged")
            self._stamp_done(phase_id)

    def _about_to_land(self, ps: dict, root: Path, base: str, head: str,
                       origin: str | None) -> None:
        """The range a merge is about to land, on record as `landing`: once it
        is in, the base no longer says where it stood, and a kill before the
        merge's own record would leave the review and the docs without the
        phase's diff (`_reconcile_branch`)."""
        ps["landing"] = {"root": str(root), "base": base, "head": head,
                         **({"origin": origin} if origin else {})}
        if origin:
            self._note_origin(root)
        self._save_state()
        if not self._is_spec_root(root):
            self._stand(root, ps["landing"])

    def _drop_fixer_reattach(self, phase_id: str) -> None:
        """A test-fixer of this phase's gate a crash interrupted is never
        reattached: the resume is one at stage `gate` (`_gate_until_green`),
        which sets the tree's uncommitted work aside and resets it, gates
        again first, and dispatches the round's fixer afresh where the red
        stands."""
        r = self._reattach
        if r and r.get("role") == "test-fixer" and r.get("phase") == phase_id:
            self.log(f"[P{phase_id}] the interrupted test-fixer (gate-fix "
                     f"round {r.get('round')}) is not reattached — the gate "
                     "runs again first")
            self._drop_reattach()
            if isinstance(r.get("round"), int):
                self._dead_fixer = (phase_id, r["round"])

    def _reattaching(self, phase_id: str) -> bool:
        """Whether this resume reattaches to a session of this phase that a
        crash interrupted — which needs the tree as it left it, so nothing
        resets it."""
        r = self._reattach
        return bool(r and r.get("session") and r.get("phase") == phase_id)

    def _regate_for_merge(self, phase_id: str, ps: dict, outputs: Path,
                          target: ResolvedTarget, head: str,
                          merge_base: str) -> None:
        """The gate again, before the merge, when its recorded green no
        longer speaks for the head about to merge; red bails. `merge_base`
        is the one the merge stage took before anything merged, as a rebase
        onto a moved base re-took it (AIWF-104)."""
        if not self._has_gate(target) or self._green_covers(ps, head):
            return
        green, gate_log = self._phase_gate(phase_id, ps, outputs, target,
                                           merge_base)
        if not green:
            raise Bailout(
                "gate_red", phase=phase_id,
                details=f"cannot merge a red test gate ({gate_log})",
            )

    @staticmethod
    def _green_covers(ps: dict, head: str) -> bool:
        """Whether the gate's recorded green still speaks for `head` at the
        merge — only when it is that very commit. A rebase onto a moved base
        drops the green, and the slice tree taken back out of a shared
        repo's branch moves the head, so either re-gates."""
        green = ps.get("gate_green_commit")
        return bool(green) and green == head

    # -- a shared repo's phase: the worktree and the merge ----------------------

    def _worktree_path(self, root: Path, phase_id: str) -> Path:
        return loop_git.WORKTREE_ROOT / Path(root).name / f"{self.slice_num}-P{phase_id}"

    def _base_worktree_path(self, root: Path, phase_id: str | None) -> Path:
        """Where a red is measured on the commit before the work it is red on
        (`_base_run`): `WORKTREE_ROOT/<repo>/<NNN>-P<id>-merge-base` for a
        phase gate's, beside a shared repo's phase worktree, never it,
        `…/<NNN>-sweep-base` for the full test run's (`phase_id` None) and
        `…/<NNN>-doc-gate-base` for Delivery's gate's (GATE_BASES)."""
        return (loop_git.WORKTREE_ROOT / Path(root).name
                / (f"{self.slice_num}-doc-gate-base"
                   if phase_id in GATE_BASES
                   else f"{self.slice_num}-P{phase_id}-merge-base" if phase_id
                   else f"{self.slice_num}-sweep-base"))

    def _lock_reason(self, phase_id: str | None, what: str = "") -> str:
        """The lock reason of a worktree the driver adds (`_ensure_worktree`
        says why it is locked): the slice and phase, or the full test run
        where that is None, or the gate after it (GATE_BASES), `what` the
        worktree is where it is not the phase's own, and the environment, host
        and pid that added it."""
        whose = ("gate after the full test run" if phase_id in GATE_BASES
                 else f"P{phase_id}" if phase_id else "full test run")
        return (f"slice {self.slice_num} {whose}{what}: "
                f"{os.environ.get('KUBECODER_ENVIRONMENT_ID') or '?'} "
                f"{socket.gethostname()} pid {os.getpid()}")

    def _ensure_worktree(self, phase_id: str, ps: dict, root: Path, base: str,
                         branch: str, existing: str) -> Path:
        """The linked worktree a shared repo's phase works in, on its branch
        — `WORKTREE_ROOT/<repo>/<NNN>-P<id>`, recorded in the phase's
        `worktree`.

        A resume reuses the one standing there on the branch — reset to its
        last commit, as a code repo's tree is, unless this resume reattaches
        to the session that left it. Anything else at the path goes, and so
        does every other registration holding the branch (`_free_branch`),
        before the worktree is added: from the base on a fresh phase (a
        branch of its name, which the reconcile found holding nothing the
        base lacks, deleted first), from the branch on a resume — whose
        committed work is all in the shared git dir, while what a lost tree
        held uncommitted is lost, as it is in a code repo.

        The worktree is added locked, and the lock is load-bearing. Its
        registration lives in the shared git dir, where every other
        environment sees it pointing at a path that does not exist there,
        and `git worktree prune` — which any environment's `git gc` runs —
        deletes such a registration unless it is locked. The reason names
        the environment, host and pid that made it."""
        path = self._worktree_path(root, phase_id)
        fresh = ps["status"] == "pending" or not existing
        if not fresh and self._worktree_on(path, branch):
            if self._reattaching(phase_id):
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                         f"{path} (worktree preserved for reattach)")
            else:
                self._set_aside(phase_id, ps, path)
                self._reset_tracked(path)
                self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                         f"{path}")
            ps["worktree"] = str(path)
            return path
        if path.exists() or path.is_symlink():
            self._remove_worktree(root, path)
        self._free_branch(root, base, branch)
        reason = self._lock_reason(phase_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        if fresh:
            if existing:
                self.git("branch", "-D", branch, root=root)
            self.git("worktree", "add", "--lock", "--reason", reason,
                     str(path), "-b", branch, base, root=root)
            self.log(f"[P{phase_id}] worktree {path} added on {branch}, cut "
                     f"from {base} in {root.name}")
        else:
            self.git("worktree", "add", "--lock", "--reason", reason,
                     str(path), branch, root=root)
            self.log(f"[P{phase_id}] resuming at stage {ps['stage']} in "
                     f"{path} — re-added from {branch}; the tree it replaces "
                     "was gone, and whatever it held uncommitted with it")
        ps["worktree"] = str(path)
        return path

    def _worktree_on(self, path: Path, branch: str) -> bool:
        """Whether a working worktree stands at `path` on `branch`. A `.git`
        that points at a pruned registration answers nothing, and is not
        one."""
        if not (path / ".git").exists():
            return False
        return self.git("rev-parse", "--abbrev-ref", "HEAD", root=path,
                        check=False) == branch

    def _worktrees(self, root: Path) -> list[dict[str, str]]:
        """`git worktree list --porcelain` in `root`, one dict per worktree
        (`worktree`, `HEAD`, `branch`, `locked`, …) — the main one first."""
        entries: list[dict[str, str]] = []
        entry: dict[str, str] = {}
        for line in self.git("worktree", "list", "--porcelain",
                             root=root).splitlines():
            if not line.strip():
                if entry:
                    entries.append(entry)
                entry = {}
                continue
            key, _, value = line.partition(" ")
            entry[key] = value
        if entry:
            entries.append(entry)
        return entries

    def _free_branch(self, root: Path, base: str, branch: str) -> None:
        """Clear every registration holding `branch` so a worktree can be
        added on it. One whose path does not exist here — another
        environment's, or one a Reset wiped — is unlocked and pruned; one
        that stands here is this run's own leftover, and is removed. The
        shared checkout itself on the branch is a hand checkout, or a run
        of a plugin before 0.9.93 that branched it in place: never touched,
        and a stop."""
        ref = f"refs/heads/{branch}"
        main = Path(root).resolve()
        prune = False
        for index, entry in enumerate(self._worktrees(root)):
            if entry.get("branch") != ref:
                continue
            where = Path(entry.get("worktree", ""))
            if index == 0 or where.resolve() == main:
                raise Bailout(
                    "blocked",
                    details=f"{root} has {branch} checked out in place — a "
                            "hand checkout, or a run of a plugin before "
                            f"0.9.93; check out {base} there and resume (the "
                            "branch's commits are kept, and the phase goes "
                            "on in a worktree of its own)")
            if where.exists():
                self._remove_worktree(root, where)
            else:
                self.git("worktree", "unlock", str(where), root=root,
                         check=False)
                prune = True
        if prune:
            self.git("worktree", "prune", root=root)

    def _remove_worktree(self, root: Path, path: Path) -> None:
        """A phase's worktree gone, its registration with it. It is locked,
        so it is unlocked first; `git worktree remove` then refuses a tree
        with changes, `--force` takes it anyway, and a tree git no longer
        knows is deleted from disk — only ever under WORKTREE_ROOT."""
        path = Path(path)
        self.git("worktree", "unlock", str(path), root=root, check=False)
        if self.git_ok("worktree", "remove", str(path), root=root) or \
                self.git_ok("worktree", "remove", "--force", str(path),
                            root=root):
            return
        try:
            path.resolve().relative_to(loop_git.WORKTREE_ROOT.resolve())
        except ValueError:
            self.log(f"{path} not removed: not a worktree git knows, and not "
                     f"under {loop_git.WORKTREE_ROOT}")
            return
        shutil.rmtree(path, ignore_errors=True)
        self.git("worktree", "prune", root=root, check=False)

    def _git_attempt(self, *args: str, root: Path) -> tuple[int, str]:
        """A git command whose failure the caller reads rather than bails on
        — its exit code, and stdout and stderr together: `git merge` says
        CONFLICT on one and what stood in its way on the other."""
        result = subprocess.run(["git", *args], cwd=root, capture_output=True,
                                text=True)
        return result.returncode, (result.stdout + result.stderr).strip()

    def _merge_shared(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, base: str, branch: str,
                      merge_base: str, origin: str | None = None) -> None:
        """Merge a shared repo's phase branch into its base, in the shared
        checkout, and clear its worktree.

        The worktree clean, as at any merge. Then, where the shared repo
        holds the slice folder, the slice tree taken back out of the branch
        (`_revert_slice_tree`), and the gate run again where its green no
        longer covers the head. Then `git merge` on the base — a fast-forward
        when the base stood still, a merge commit when it moved, as it does
        with every session's commit there; never a rebase, which would
        rewrite what the review read. Bounded at MERGE_ATTEMPTS:

        - another writer's uncommitted edit in a file the merge would touch
          (staged, modified or untracked): swept — committed on the base by
          name — and the merge tried again;
        - another git's index.lock: waited out briefly, and tried again;
        - a conflict: the merge aborted, the shared tree as it was, and a
          `blocked` stop asking for the merge by hand — the resume then
          finds the branch in the base and stamps (`_reconcile_branch`);
        - anything else is git's own error, a protocol failure.

        `merge_base` is the branch's, taken before the merge (AIWF-104): the
        re-gate's range, and the landed record's base."""
        root, work = target.git_root, target.work_root
        if self._worktree_dirty(work):
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details="worktree dirty at merge — an agent left changes "
                        f"outside its commit boundary in {work}",
            )
        if self._is_spec_root(root):
            self._revert_slice_tree(phase_id, work, base, branch)
        head = self.git("rev-parse", "HEAD", root=work)
        self._regate_for_merge(phase_id, ps, outputs, target, head,
                               merge_base)
        self._about_to_land(ps, root, merge_base, head, origin)
        message = f"slice {self.slice_num}: merge {branch} (P{phase_id})"
        last = ""
        for _ in range(MERGE_ATTEMPTS):
            code, out = self._git_attempt("merge", "-m", message, branch,
                                          root=root)
            if code == 0:
                how = ("fast-forward" if "Fast-forward" in out else
                       f"a merge commit — {base} had moved")
                self.log(f"[P{phase_id}] {branch} merged into {base} in "
                         f"{root.name} ({how})")
                break
            last = out
            in_the_way = overwritten_paths(out)
            if in_the_way:
                self._sweep_into_base(phase_id, root, base, in_the_way)
                continue
            if "index.lock" in out:
                self.log(f"[P{phase_id}] another git holds {root.name}'s "
                         f"index.lock — the merge waits {INDEX_LOCK_WAIT}s")
                self._sleep(INDEX_LOCK_WAIT)
                continue
            if "CONFLICT" in out or "Automatic merge failed" in out:
                self.git("merge", "--abort", root=root, check=False)
                conflicts = [ln.strip() for ln in out.splitlines()
                             if ln.startswith("CONFLICT")]
                raise Bailout(
                    "blocked", phase=phase_id,
                    details=f"{branch} does not merge cleanly into {base} in "
                            f"{root}: {base} moved under it with changes "
                            "that conflict with the phase's"
                            + (" (" + "; ".join(conflicts) + ")"
                               if conflicts else "")
                            + ". The merge was aborted, so the tree stands "
                              f"as it did. Merge {branch} into {base} in "
                              f"{root} by hand — resolve, commit — then "
                              "resume: the resume finds the branch in "
                              f"{base}, clears its worktree and stamps the "
                              "phase.")
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details=f"git merge {branch} into {base} failed in "
                        f"{root}:\n{out}")
        else:
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details=f"{branch} did not merge into {base} in {root} in "
                        f"{MERGE_ATTEMPTS} attempts; the last failed:\n"
                        f"{last}")
        self._remove_worktree(root, work)
        self.git("branch", "-D", branch, root=root)
        ps.pop("worktree", None)
        self._save_state()

    def _revert_slice_tree(self, phase_id: str, work: Path, base: str,
                           branch: str) -> None:
        """Take the slice tree back out of a phase branch of the repo that
        holds it. The worktree carries `slices/**` as it stood at the fork,
        and a writer that greps for `plan.md` may edit that copy; the plan is
        the shared checkout's, and the slice tree is never a phase's
        deliverable. So whatever the branch changed there goes back to its
        state at the branch's merge base, in one commit on the branch, the
        files logged — back to the fork rather than to the base's tip, so
        the branch then changes nothing there and the merge cannot conflict
        with a parallel session's edit in the tree."""
        changed = self.git("diff", "--name-only", f"{base}...{branch}", "--",
                           "slices/", root=work)
        if not changed:
            return
        fork = self.git("merge-base", base, branch, root=work)
        self.git("restore", f"--source={fork}", "--staged", "--worktree",
                 "--", "slices/", root=work)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: slices/** taken back out of "
                 f"{branch} — the slice tree is never a phase's deliverable",
                 root=work)
        self.log(f"[P{phase_id}] {branch} changed the slice tree — taken back "
                 "out, the slice tree is never a phase's deliverable: "
                 + ", ".join(changed.splitlines()))

    def _sweep_into_base(self, phase_id: str, root: Path, base: str,
                         paths: list[str]) -> None:
        """Another writer's uncommitted edits standing in a merge's way,
        committed on the shared repo's base by name, so the merge can go
        on: one commit, logged. Whoever left them finds them committed — a
        sweep, not a loss."""
        self.git("add", "-A", "--", *paths, root=root)
        self.git("commit", "-m",
                 f"slice {self.slice_num}: edits left uncommitted in "
                 f"{root.name}, swept at P{phase_id}'s merge", "--", *paths,
                 root=root)
        self.log(f"[P{phase_id}] uncommitted edits in {root.name} stood in "
                 f"the merge's way — swept into {base}: " + ", ".join(paths))

    def _rebase_onto_moved_base(self, phase_id: str, ps: dict, root: Path,
                                base: str, branch: str,
                                behind: str) -> str:
        """Rebase a gated phase branch onto a base that moved under it, and
        return the branch's new merge base.

        A repo of this environment's own merges by `checkout <base>` +
        `merge --ff-only` (a shared repo's phase merges instead —
        `_merge_shared`), so a parallel session landing on the base between
        the gate and the merge makes the fast-forward impossible. Rebasing
        by hand afterwards is worse: `gate_green_commit` then sits on
        neither branch nor base, which the
        resume reads as lost work and the operator resolves by editing
        state.json. Done here, the driver repoints its own record — after
        proving the deliverable survived, by diffing the phase's range before
        and after (the bookkeeping tree excluded, as everywhere else). The
        gate's green is dropped rather than moved: these commits were never
        gated in this order, so the merge stage below re-runs it.

        Either bail below hands the rebase to the operator, and records that
        it did (`rebase_requested`): the resume then takes the rewritten
        branch as the one it asked for (`_take_rewritten_branch`) instead of
        reading its own request as lost work."""
        pathspec = self._bookkeeping_pathspec(root)

        def deliverable(frm: str, to: str) -> str:
            return self.git("diff", frm, to,
                            *(["--", *pathspec] if pathspec else []),
                            root=root)

        def request_rebase() -> None:
            ps["rebase_requested"] = {"base": base, "from": old_head,
                                      "ts": loop_basics._now_iso()}
            self._save_state()

        old_head = self.git("rev-parse", branch, root=root)
        before = deliverable(
            self.git("merge-base", base, old_head, root=root), old_head)
        self.git("checkout", branch, root=root)
        try:
            self.git("rebase", base, root=root)
        except Bailout:
            self.git("rebase", "--abort", root=root, check=False)
            request_rebase()
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"{base} in {root} moved by {behind} commit(s) under "
                        f"{branch}, and the branch does not rebase onto it "
                        "cleanly — rebase or merge it yourself, then "
                        "resume; the resume takes the rewritten branch as "
                        "the phase's and re-runs the gate") from None
        new_head = self.git("rev-parse", "HEAD", root=root)
        if deliverable(base, new_head) != before:
            request_rebase()
            raise Bailout(
                "blocked", phase=phase_id,
                details=f"rebasing {branch} onto the moved {base} changed "
                        "the phase's diff — the branch is left rebased on "
                        f"{new_head[:12]}; check it, then resume — the "
                        "resume takes the branch as it then stands as the "
                        "phase's and re-runs the gate")
        # the driver's own move of the merge base, which its line below
        # narrates
        merge_base = self._merge_base(phase_id, root, base, branch,
                                      quiet=True)
        ps["gate_green_commit"] = None
        self._save_state()
        self.log(f"[P{phase_id}] {base} moved by {behind} commit(s) under "
                 f"{branch}; rebased {old_head[:12]} → {new_head[:12]}, "
                 "diff unchanged")
        return merge_base

    def _handle_executor_terminals(self, verdict: dict,
                                   phase_id: str) -> None:
        """`question` and a code-writer's `action` are the operator's
        (exit 4); `blocked` is an error the orchestrator diagnoses (exit 3).
        Anything else proceeds. The doc-writer has no `action` (VERDICTS)."""
        outcome = verdict["outcome"]
        if outcome in ("question", "action"):
            # The resume re-dispatches a writer at the phase's stage, the
            # ruling or the paste-back in the plan's requirements/rulings.
            # The renders it lists go with its document (AIWF-167); the doc
            # phase's writer, with no phase, attaches none.
            renders: list[str] = []
            if phase_id:
                renders, dropped = question_renders(
                    self.slice_dir, phase_id, verdict.get("renders"))
                for why in dropped:
                    self.log(f"[P{phase_id}] a render the {outcome} lists "
                             f"is not attached — {why}")
                if renders:
                    self.log(f"[P{phase_id}] the {outcome} attaches "
                             f"{len(renders)} render(s): {', '.join(renders)}")
            if outcome == "action":
                raise Bailout("run_action", phase=phase_id, question=True,
                              details=verdict.get("summary", ""),
                              asks=[run_action_ask(verdict, "code-writer",
                                                   phase_id, renders)],
                              attach=renders)
            raise Bailout("operator_question", phase=phase_id, question=True,
                          details=verdict.get("summary", ""),
                          asks=[writer_question_ask(verdict, phase_id,
                                                    renders)],
                          attach=renders)
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", phase=phase_id,
                          details=verdict.get("summary", ""))

    def _after_session_plan_check(self) -> None:
        """Re-parse the plan right after a session that may have edited it,
        so a malformed edit is nudged back to its author while that session
        is still resumable."""
        self._load_plan()

    def _gate_until_green(self, phase: Phase, ps: dict, outputs: Path,
                          target: ResolvedTarget, base: str, branch: str,
                          where: str, spawn_executor) -> None:
        """The phase gate until it is green. A red banks a gate-fix round,
        capped (GATE_FIX_CAP); still red at the cap bails `gate_red`. A gate
        that ran nothing passes (`_run_gate`): no round can make a target
        without tests go green.

        The round measures the red first (`_measure_red`): its failing tests
        alone, or the red commands whole, on the tree and on the merge base.
        A red the re-gate passes that is red on the base as well is older
        than the phase: the round ends there, the re-gate's green the phase's
        gate, and the close-out report asks for its card
        (`_report_older_red`). Any other red goes to the test-fixer
        (`_gate_fixer`), told what was measured and what the code-writer
        changed on purpose. Its `clean` is gated again; its `issues` is the
        round's executor fix round, which reads what it handed back; its
        `blocked` bails, but on a red its gate passes on the same tree
        (`_passes_again`), which the phase goes on over with an event
        (`red_run.report_blocked`). The fixer is no step of Pilot's of its own — it
        belongs to the gate, in the code step before it — so only the
        executor round, its own code step, gets a why.

        Every pass re-takes the merge base first (`_merge_base`, AIWF-104),
        and the gate, the measurement and the fix round all read that one:
        the round before may have rebased the branch onto a moved base.

        A resume at stage `gate` re-runs the gate before anything else, so a
        round a crash interrupted arrives here again, its number banked
        before the crash: re-banking it would spend the cap twice. An
        executor round is reattached (`_reattach_round`); a round that died
        in its measurement or its fixer — `gate_fix_open` still names it —
        is measured again and its fixer dispatched afresh, a fixer's
        session never reattached (`_drop_fixer_reattach`). What came into
        the tree while the gate ran is put aside before either session
        (`over_a_stop.in_a_gate`)."""
        while True:
            merge_base = self._merge_base(phase.id, target.git_root, base,
                                          branch)
            with over_a_stop.gate(self, target.work_root) as stood:
                passed, gate_log = self._phase_gate(phase.id, ps, outputs,
                                                    target, merge_base)
                if passed:
                    if ps.pop("gate_fix_open", None) is not None:
                        self._save_state()
                    return
                writer = self._reattach_round("code-writer", phase.id) is not None
                reopened = (not writer and ps["gate_fix_rounds"] > 0
                            and ps.get("gate_fix_open") == ps["gate_fix_rounds"])
                if ps["gate_fix_rounds"] >= GATE_FIX_CAP \
                        and not (writer or reopened):
                    raise Bailout(
                        "gate_red", phase=phase.id,
                        details=f"gate still red after {GATE_FIX_CAP} gate-fix "
                                f"rounds (latest output: {gate_log})",
                    )
                if not (writer or reopened):
                    ps["gate_fix_rounds"] += 1
                    ps["gate_fix_open"] = ps["gate_fix_rounds"]
                r = ps["gate_fix_rounds"]
                self._save_state()
                if writer:
                    m = self._measurement_of(ps, r)
                else:
                    if reopened:
                        self.log(f"[P{phase.id}] gate-fix round {r} died before "
                                 "its fix — measured again, its test-fixer "
                                 "dispatched afresh")
                    m = self._measure_red(
                        phase.id, ps, outputs, target,
                        self._red_base(phase.id, target, merge_base), r, gate_log)
                    if m["older"]:
                        ps.pop("gate_fix_open", None)
                        self._save_state()
                        self._report_older_red(phase.id, target, m)
                        return
                over_a_stop.in_a_gate(self, target.work_root, stood)
            if not writer:
                fixer = self._gate_fixer(phase, ps, outputs, target,
                                         merge_base, branch, where, r, m)
                passes = (fixer["as"] == "blocked" and self._passes_again(
                    phase.id, ps, outputs, target, merge_base, m))
                if passes:
                    self._report_blocked_gate(phase.id, target, m)
                ps.pop("gate_fix_open", None)
                self._save_state()
                if passes:
                    return
                if fixer["as"] == "clean":
                    continue
                if fixer["as"] == "blocked":
                    again = m["logs"].get("passes")
                    raise Bailout(
                        "blocked", phase=phase.id,
                        details=fixer["summary"] + (
                            "\n\nThe gate ran once more on the same tree and "
                            f"is red again (output: {again})." if again
                            else ""))
                self._why_next(f"P{phase.id}", "The gate went red: "
                               + ", ".join(m["red"]))
            red_cmds = (_ticked(m["red"]) if m
                        else self._red_cmds(ps, target))
            red_log = (m["logs"].get("gate") if m else None) or gate_log
            measurement = (GATE_MEASUREMENT_LINE.format(text=m["text"])
                           if m and m.get("text") else "")
            fixer_line = self._fixer_line(m)
            copied = self._copied_line(m)
            copied_line = copied + "\n" if copied else ""
            hint = (self._gate_hint(target, merge_base)
                    + self._unrun_services_hint(target))
            spawn_executor(lambda vp, _r=r, _log=red_log, _red=red_cmds,
                           _mb=merge_base, _hint=hint, _m=measurement,
                           _f=fixer_line, _c=copied_line:
                           EXECUTOR_GATE_FIX_PROMPT.format(
                               phase_id=phase.id, slice_name=self.slice_name,
                               branch=branch, round=_r, cap=GATE_FIX_CAP,
                               plan_path=self.plan_path, red_cmds=_red,
                               gate_log=_log, merge_base=_mb,
                               where=where, measurement=_m, fixer=_f,
                               copied=_c, gate_hint=_hint, verdict_path=vp,
                               pointers=self._pointers(target, phase.id)),
                           "gate-fix")
            self._after_session_plan_check()

    def _passes_again(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, merge_base: str,
                      m: dict) -> bool:
        """Whether the red gate that `m` measured is green on the same tree,
        asked where its test-fixer answered `blocked` (AIWF-335): what blocked
        it then lies outside what the slice may change, a port of the test
        harness's or a defect with a card, and the suite runs here all the
        same. PilotApp slice 080's P10 stopped for an hour on one.

        The measurement's re-gate is the answer where the whole gate was in
        it. Failing tests that passed alone are no green of the gate, so it
        runs once more, its red commands alone; one of them red again alone,
        or in the re-gate, reproduced, and nothing runs. The log of that run
        is the measurement's `passes`."""
        if "red" in m["regate"].values() or any(
                test["tree"] == "red" for run in m["reruns"].values()
                for test in run["tests"]):
            return False
        if m["passed"]:
            return True
        self.log(f"[P{phase_id}] the test-fixer is blocked and none of the "
                 "gate's failing tests is red again alone: the gate runs once "
                 "more on the same tree")
        passed, log = self._phase_gate(
            phase_id, ps, outputs, target, merge_base,
            rerun=self._rerun_of(phase_id, ps))
        m["logs"]["passes"] = str(log) if log else None
        self._save_state()
        return passed

    def _rerun_of(self, phase_id: str, ps: dict,
                  log: Path | None = None) -> dict:
        """The phase's last gate as one that runs its red commands again on the
        same tree takes it (`_run_gate`'s `rerun`)."""
        return {"tree": ps.get("gate_tree"),
                "projects": copy.deepcopy(self._gate_projects(ps)),
                "selection": ps.get("gate_selection"),
                "run": f"P{phase_id} gate r{ps['gate_runs']}",
                "log": str(log) if log else None}

    def _report_blocked_gate(self, phase_id: str, target: ResolvedTarget,
                             m: dict) -> None:
        """The event of a phase gate's test-fixer that was blocked on a red
        the gate then passed. The wrap-up looks at it: whoever reads it last
        can tell whether what blocked it has its card."""
        logs, repo = m["logs"], Path(target.git_root).name
        suites = dict.fromkeys(
            f"{repo}/{component}" if (component := (
                gate_cmd_key(cmd.split()) or (None, ""))[0]) else repo
            for cmd in m["red"])
        tests = list(dict.fromkeys(
            t["test"] for run in m["reruns"].values() for t in run["tests"]))
        red_run.report_blocked(
            self, _join(list(suites)), f"P{phase_id}'s gate", [
                f"P{phase_id}'s gate went red on {_ticked(m['red'])} in "
                f"{repo}, in gate-fix round {m['round']}"
                + (f", on {_ticked(tests)}" if tests else "")
                + ", and the same gate went green on the same tree.",
                f"The test-fixer answered `blocked`: {m['fixer']['summary']}",
                f"- the gate's run: {logs.get('gate') or '(no log)'}\n"
                "- its green run: "
                f"{logs.get('passes') or logs.get('regate') or '(no log)'}"],
            consequence="the same red can come back at any gate, the full "
                        "test run's or CI's, until what blocked the "
                        "test-fixer is put right. The phase went on past it, "
                        "its gate green.",
            provenance=f"witnessed — P{phase_id}'s gate, gate-fix round "
                       f"{m['round']}")

    # -- a red phase gate: the measurement, then the test-fixer ---------------
    #
    # The writer used to gate itself and fix its own red, and a red that
    # passes once more was taken as fixed. A red is now measured by the
    # driver before anyone edits — the tests that failed alone, on the tree
    # and on the merge base, or the red commands whole where the project
    # lists no failing tests — and goes to the test-fixer with that
    # measurement and the code-writer's handover; only what the fixer hands
    # back goes to an executor fix round.

    @staticmethod
    def _measurement_of(ps: dict, r: int) -> dict | None:
        """The measurement of gate-fix round `r` on record, None where the
        round has none — a round begun on an older plugin."""
        found = [m for m in ps.get("measurements") or ()
                 if isinstance(m, dict) and m.get("round") == r]
        return found[-1] if found else None

    def _cmd_outcomes(self, ps: dict, cmds: list[str],
                      passed: bool) -> dict[str, str]:
        """Each of `cmds` as the gate just run recorded it — the whole gate's
        outcome for one it has no entry of, as a gate with no projects on
        record has none."""
        ran = {cmd: o for p in self._gate_projects(ps)
               for cmd, o in gate_entry_cmds(p)}
        return {c: ran.get(c) or ("green" if passed else "red") for c in cmds}

    def _red_base(self, phase_id: str, target: ResolvedTarget,
                  merge_base: str) -> str:
        """The commit a red gate of this phase is measured against: its merge
        base, but for a red phase the commit before the slice. A red phase is
        cut from the very tree its red was found on, so the merge base has
        that red too, and a race the slice caused, red once at this gate,
        would pass it as older than the phase."""
        if red_run.phase(self.state, phase_id) is None:
            return merge_base
        return self._slice_start(target.git_root) or merge_base

    def _measure_red(self, phase_id: str, ps: dict, outputs: Path,
                     target: ResolvedTarget, merge_base: str, r: int,
                     gate_log: Path | None) -> dict:
        """Gate-fix round `r`'s measurement of the red gate just run, before
        any fixer. Each red test command that listed its failing tests is
        measured on those alone, on the tree and on the merge base
        (`_measure_failing`, AIWF-314). Every other red command is measured
        by full runs: the gate again on the same tree, which takes every
        command that did not go red from that gate and so runs the red ones
        alone (`_run_gate`'s `rerun`), then each red `kc project` command
        once on the merge base, in a worktree of its own that leaves the
        phase's tree as it was (`_base_run`). A full run of a gate that ran a
        selection is that selection again, by the red gate's own two files.

        A full run on the base that went red is `red` there only where it is
        the gate's red as well, by the tests both runs list or name, and never
        where it ran no test (`red_on_base`, AIWF-340).

        Older than the phase is every red command red on the base too, on
        tests that nothing says are others (MAYBE_OLDER), and the whole gate
        green on the tree again. Full runs give that green as they
        measure. The failing tests alone never do, on two counts: the rest of
        the suite did not run with them, and a fail-fast command's red kept
        what stands behind it from running at all. So where they place every
        red before the phase, the gate runs again whole on the tree for it,
        and only then; red there, the red goes to the test-fixer with its
        placement. A re-gate green where the base was green is still the
        phase's red: a red that passes once more is no measurement.

        Recorded in the phase's `measurements` — `round`, `red`, `reruns`
        (each command measured on its failing tests, `_measure_failing`),
        `lists` (the list of each command whose run on it alone on the tree
        measured, the ones the base then failed among them; absent where
        there is none), `full_runs` (why each command not in `reruns` was
        not), `regate` and `base` (the outcomes of the commands that ran
        whole again there), `passed`, whether that re-gate was green whole,
        `base_sha`, `logs`, `copied` (the folders the red
        gate's red tests, then those of its re-runs on the tree, had their
        `test-results/` copied into, `_keep_gate_results`; a run on the base
        copies none), whether the red is `older` than the phase, and its
        `text`, the sentences the fixer and the executor round read
        (`measurement_text`) — a round measured again replacing its record.
        Every run but the re-gate, which is a gate's, is kept in the run
        records with its log, its outcomes and when it ran
        (`_keep_measured`)."""
        red = self._red_cmd_list(ps, target)
        named = self._gate_named
        rerun = self._rerun_of(phase_id, ps, gate_log)
        _, base_name = self._base_names(phase_id)
        self.log(f"[P{phase_id}] gate-fix round {r}: the red measured first "
                 f"— {_ticked(red)} again on the tree, then on {base_name} "
                 f"{merge_base[:12]}")
        reruns, full, rerun_logs, copies, lists = self._measure_failing(
            phase_id, outputs, target, merge_base, red, r, gate_log)
        older = not full and all(m["placed"] == "older"
                                 for m in reruns.values())
        whole = red if older else list(full)
        passed, regate, regate_log = False, {}, None
        if whole:
            rerun["measured"] = [c for c in red if c not in whole]
            passed, regate_log = self._phase_gate(
                phase_id, ps, outputs, target, merge_base, rerun=rerun)
            regate = self._cmd_outcomes(ps, whole, passed)
        copied = list(dict.fromkeys(
            [path for p in rerun["projects"]
             for path in p.get("artifacts") or ()] + copies
            + [path for p in self._gate_projects(ps)
               for path in p.get("artifacts") or ()]))
        base: dict[str, str] = {}
        base_log = outputs / f"measure_r{r}_base.log"
        if full:
            started, t0 = loop_basics._now_iso(), time.monotonic()
            ran = (rerun["projects"], self._gate_projects(ps))
            tree = {cmd: tree_run(
                        cmd, (gate_log, regate_log),
                        [[c for p in projects if p.get("cmd") == cmd
                          for c in p.get("test_counts") or ()]
                         for projects in ran], named.get(cmd, ()))
                    for cmd in full if is_test_cmd(cmd.split())}
            with self._gate_clock(phase_id):
                base = self._base_run(phase_id, target, merge_base,
                                      list(full), base_log,
                                      selection=rerun["selection"], tree=tree)
        if base:
            self._keep_measured(phase_id, "merge-base", r, started, t0, base,
                                base_log, base_sha=merge_base)
        logs = {"gate": str(gate_log) if gate_log else None,
                "regate": str(regate_log) if regate_log else None,
                "base": str(base_log) if base else None, **rerun_logs}
        m = {"round": r, "red": red, "reruns": reruns,
             **({"lists": lists} if lists else {}), "full_runs": full,
             "regate": regate, "base": base, "passed": passed,
             "base_sha": merge_base, "logs": logs, "copied": copied,
             "older": passed and (older or all(base.get(c) in MAYBE_OLDER
                                               for c in red)),
             "text": measurement_text(
                 red, regate, base, merge_base, logs, reruns,
                 rerun["selection"]).replace("the merge base", base_name)}
        kept = ps.setdefault("measurements", [])
        kept[:] = [x for x in kept
                   if not (isinstance(x, dict) and x.get("round") == r)]
        kept.append(m)
        self._save_state()
        for said in (measurement_sentences(red, regate, base, merge_base,
                                           reruns)
                     if reruns else [m["text"]]):
            self.log(f"[P{phase_id}] measured: "
                     + said.replace("the merge base", base_name))
        return m

    def _measure_failing(self, phase_id: str, outputs: Path,
                         target: ResolvedTarget, merge_base: str,
                         red: list[str], r: int, gate_log: Path | None
                         ) -> tuple[dict[str, dict], dict[str, str],
                                    dict[str, str], list[str],
                                    dict[str, str]]:
        """The red commands in `red` that gate-fix round `r` can measure on
        their failing tests alone, measured (AIWF-314): (each one's record,
        why each other one takes full runs, in `red`'s order, the logs of the
        runs, the `test-results/` copies they left, the list of each command
        whose run on the tree measured, whatever the base's came to: the
        project takes RERUN_TESTS_ENV there, as its fixer is told).

        Whole, a red cost two more runs of the suite, 16 to 25 minutes in
        PilotApp, and in 5 of 36 the re-run went red on another test than the
        gate's, which the comparison of two outcomes cannot tell. Here each
        command that listed its failing tests (`red_tests`) runs on that list
        alone, on the tree and then on the merge base, and each test is
        placed by whether it went red in either (`placed_test`). A run that
        measured nothing (`rerun_reds`) gives its command back to full runs,
        both of them, so that what is compared is always two runs of one
        kind. A record is `placed`, where the command's red belongs
        (`placed_command`), and `tests`, each one's `test`, its outcome on
        `tree` and on `base`, and its own `placed`.

        No run here is a green of the command: nothing goes into
        `gate_greens`, and no history row or green commit is recorded."""
        listed: dict[str, tuple[Path, list[str]]] = {}
        full: dict[str, str] = {}
        for cmd in red:
            path, names, why = red_tests(cmd, gate_log)
            if why:
                full[cmd] = why
            else:
                listed[cmd] = (path, names)
        reds: dict[tuple[str, str], set[str]] = {}
        logs: dict[str, str] = {}
        copies: list[str] = []
        lists: dict[str, str] = {}
        for where, place in (("tree", "the tree"),
                             ("base", self._base_names(phase_id)[1])):
            if not listed:
                break
            log_path = outputs / f"measure_r{r}_rerun_{where}.log"
            outcomes, kept = self._rerun_listed(
                phase_id, target, merge_base, where, r,
                {cmd: path for cmd, (path, _) in listed.items()}, log_path)
            logs[f"rerun_{where}"] = str(log_path)
            copies += kept
            for cmd, (path, names) in list(listed.items()):
                found, why = rerun_reds(cmd, outcomes.get(cmd), log_path,
                                        names)
                if found is None:
                    del listed[cmd]
                    full[cmd] = f"its failing tests alone on {place} {why}"
                else:
                    reds[cmd, where] = found
                    lists[cmd] = str(path)
        reruns = {}
        for cmd, (_, names) in listed.items():
            on = {w: reds[cmd, w] for w in ("tree", "base")}
            tests = [{"test": name,
                      **{w: "red" if name in on[w] else "green" for w in on},
                      "placed": placed_test(name in on["tree"],
                                            name in on["base"])}
                     for name in names]
            reruns[cmd] = {"placed": placed_command(tests), "tests": tests}
        full = {cmd: full[cmd] for cmd in red if cmd in full}
        for cmd, why in full.items():
            self.log(f"[P{phase_id}] `{cmd}` measured by full runs: {why}")
        return reruns, full, logs, copies, lists

    def _rerun_listed(self, phase_id: str, target: ResolvedTarget,
                      merge_base: str, where: str, r: int,
                      lists: dict[str, Path], log_path: Path
                      ) -> tuple[dict[str, str], list[str]]:
        """Each command in `lists` run on the tests its file lists alone, on
        the phase's tree (`where` "tree") or on the merge base ("base"), into
        `log_path`: (its outcome, the `test-results/` copies of the red ones
        on the tree). On the tree a command is read as a gate's is
        (`_gate_cmd_outcome`), so a missing tool or a service killed for
        memory bails as it does there; a timeout is the outcome `timeout`,
        since full runs can still measure the red."""
        copies: list[str] = []
        started, t0 = loop_basics._now_iso(), time.monotonic()
        with self._gate_clock(phase_id):
            if where == "base":
                outcomes = self._base_run(phase_id, target, merge_base,
                                          list(lists), log_path, lists)
            else:
                outcomes = {}
                self._gate_kept = {}
                with open(log_path, "w") as log_file:
                    for cmd, path in lists.items():
                        log_file.write(f"=== `{cmd}` from {target.gate_cwd}, "
                                       f"the tests in {path} alone ===\n")
                        try:
                            outcomes[cmd], _ = self._gate_cmd_outcome(
                                phase_id, cmd.split(), target, log_file,
                                log_path, tests=path)
                        except Bailout as e:
                            if e.reason != "timeout":
                                raise
                            outcomes[cmd] = "timeout"
                copies = [p for kept in self._gate_kept.values()
                          for p in kept]
                self.log(f"[P{phase_id}] the failing tests alone on the tree: "
                         + "; ".join(f"`{c}` {BASE_OUTCOME_LABELS.get(o, o)}"
                                     for c, o in outcomes.items())
                         + f" ({log_path})")
        self._keep_measured(phase_id, f"rerun-{where}", r, started, t0,
                            outcomes, log_path,
                            **({"base_sha": merge_base} if where == "base"
                               else {}))
        return outcomes, copies

    def _keep_measured(self, phase_id: str, what: str, r: int, started: str,
                       t0: float, outcomes: dict[str, str], log_path: Path,
                       **extra) -> None:
        """A run of gate-fix round `r`'s measurement that is no gate, in the
        run records as `P<id>_<what>` (`_keep_gate`): begun at `started`, `t0`
        by the clock, each command's outcome and the log."""
        self._keep_gate(f"P{phase_id}_{what}", {
            "ts": loop_basics._now_iso(), "phase": phase_id, "round": r,
            "started_at": started, "duration_s": int(time.monotonic() - t0),
            "plugin_version": self._plugin_version, **extra,
            "outcomes": outcomes}, log_path)

    def _base_names(self, phase_id: str | None) -> tuple[str, str]:
        """How a run on the commit before the work a red is on names whose
        red that is and the commit: a phase gate's on the merge base, a red
        phase's (`_red_base`) and, with no phase, the sweep's on the commit
        before the slice (`_place_sweep_red`), or Delivery's gate's on the tree
        its suite last went green whole on (DOC_GATE, `_measure_doc_red`) or
        on the commit alone (ON_COMMIT, `_green_on_commit`), or the fixes
        pass's on the commit the fixes stand on (WITHOUT, `_red_without`)."""
        if phase_id == DOC_GATE:
            return "[delivery]", "the tree of the suite's last full green"
        if phase_id == ON_COMMIT:
            return "[delivery]", "the commit alone"
        if phase_id == WITHOUT:
            return "[fixes]", "the commit the fixes stand on"
        return (f"[P{phase_id}]" if phase_id else "[full test run]",
                "the merge base" if phase_id
                and red_run.phase(self.state, phase_id) is None
                else "the commit before the slice")

    def _base_run(self, phase_id: str | None, target: ResolvedTarget,
                  merge_base: str, red: list[str], log_path: Path,
                  lists: dict[str, Path] | None = None,
                  selection: dict | None = None,
                  tree: dict[str, TreeRun] | None = None) -> dict[str, str]:
        """Each red `kc project` command in `red` — test or lint, the argv
        the gate ran — run once on `merge_base`, which for a sweep's red
        (`phase_id` None) is the commit before the slice (`_place_sweep_red`),
        and for a gate's after the full test run the tree or the commit that
        `_base_names` names for it:
        {command: outcome}, the output in `log_path`; a command in `lists`
        runs on the tests its file there lists alone (`_rerun_listed`), and
        any other test over the gate's `selection`, where it ran one: a path
        or a named test the base has not got is the project's to skip. A
        whole run's red is held against what the tree's runs of the command
        show of its tests, in `tree` (`red_on_base`): it is `red` only where
        it is the tree's red too, `unread` where nothing says, `other_red`
        where it is on other tests, and `no_test_ran`, which is no
        measurement, where it ran none. The
        spec check and the migration check are never run there: what they
        check is the phase's diff, so their red is the phase's. Nothing here
        is recorded in `gate_greens` — no later gate runs on the base.

        The base runs in a linked worktree of its own, added detached at
        `merge_base` (`_add_base_worktree`), set up (`_base_setup`) and
        removed after, whatever happened; the commands run from its
        counterpart of the gate's directory. The phase's tree is never
        touched. Until AIWF-283 the base was checked out in the phase's tree
        and the branch checked back out after, and the base's gitignored
        build output stayed there: PilotApp's frontend test builds `dist/`,
        and in its slice 072 P4 the test-fixer's next preview-mode
        Playwright run, which serves `dist/` and builds nothing, measured
        the base's build. The worktree also runs the base with its own
        install. A worktree that cannot be added or set up is logged, and
        every command's result is then `not_run`."""
        cmds = [c for c in red if gate_cmd_key(c.split()) is not None]
        if not cmds:
            return {}
        root = Path(target.git_root)
        path = self._base_worktree_path(root, phase_id)
        label, base = self._base_names(phase_id)
        try:
            gate_rel = Path(target.gate_cwd).resolve().relative_to(
                Path(target.work_root).resolve())
        except ValueError:
            gate_rel = Path()
        with open(log_path, "w") as log_file:
            try:
                if not (self._add_base_worktree(phase_id, target, merge_base,
                                                path, cmds, log_file)
                        and self._base_setup(phase_id, path, merge_base, cmds,
                                             log_file, log_path)):
                    return dict.fromkeys(cmds, "not_run")
                results = {cmd: self._base_cmd(cmd, path / gate_rel,
                                               merge_base, log_file, log_path,
                                               (lists or {}).get(cmd),
                                               selection, base,
                                               (tree or {}).get(cmd))
                           for cmd in cmds}
            finally:
                self._remove_worktree(root, path)
        self.log(f"{label} "
                 + ("the failing tests alone " if lists else "")
                 + f"on {base} {merge_base[:12]}: "
                 + "; ".join(f"`{c}` {BASE_OUTCOME_LABELS.get(o, o)}"
                             for c, o in results.items())
                 + f" ({log_path})")
        return results

    def _add_base_worktree(self, phase_id: str | None, target: ResolvedTarget,
                           merge_base: str, path: Path, cmds: list[str],
                           log_file) -> bool:
        """The merge base's worktree added at `path`, detached and locked —
        locked for `_ensure_worktree`'s reason — from the phase's own tree
        (a shared repo's phase is in a linked worktree too, of the same git
        dir). A leftover there, a killed driver's, is removed first, its
        registration with it. False where git refuses the add: logged, and
        said in the base's log."""
        root = Path(target.git_root)
        label, base = self._base_names(phase_id)
        if path.exists() or path.is_symlink() or any(
                Path(w.get("worktree", "")).resolve() == path.resolve()
                for w in self._worktrees(root)):
            self._remove_worktree(root, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        reason = self._lock_reason(phase_id, (
            ", its merge base's measurement"
            if phase_id and phase_id not in GATE_BASES else
            f", its red measured on {base}"))
        try:
            self.git("worktree", "add", "--detach", "--lock", "--reason",
                     reason, str(path), merge_base, root=target.work_root)
        except Bailout as e:
            why = " ".join(e.details.split())[:300]
            self.log(f"{label} {base} {merge_base[:12]} not "
                     f"checked out in a worktree at {path} — {why}; "
                     f"{_ticked(cmds)} not run on it")
            log_file.write(f"=== {base} {merge_base} could not be "
                           f"checked out in a worktree at {path}: {why} ===\n")
            return False
        return True

    def _base_setup(self, phase_id: str | None, path: Path, merge_base: str,
                    cmds: list[str], log_file, log_path: Path) -> bool:
        """`kc project setup` in the merge base's worktree at `path`, its
        output into the base's log: whether the commands go on. Bare, the
        whole repo, as `_setup_targets` runs it at the run's start — a
        component's suite can need another's install (a frontend's
        Playwright tests start the backend) — and a fresh checkout set up is
        what KubeCoder's onboarding contract makes testable. Green goes on,
        and so does exit 3, a repo that defines no setup; a red, a timeout
        (SETUP_TIMEOUT) or a setup that cannot start is logged and runs no
        command."""
        argv = ["kc", "project", "setup"]
        label, base = self._base_names(phase_id)
        log_file.write(f"=== `{' '.join(argv)}` in {path}, {base} "
                       f"{merge_base}'s worktree ===\n")
        log_file.flush()
        try:
            rc_ = self._base_setup_exec(argv, path, log_file)
        except subprocess.TimeoutExpired:
            why = f"timed out after {SETUP_TIMEOUT}s"
        except OSError as e:
            log_file.write(f"{e}\n")
            why = f"could not run ({e})"
        else:
            outcome = kc_outcome(rc_)
            if outcome != "red":
                log_file.write(f"\n=== setup: "
                               f"{BASE_OUTCOME_LABELS[outcome]} ===\n\n")
                log_file.flush()
                return True
            why = f"RED (exit {rc_})"
        log_file.write(f"\n=== setup {why}: no command run on {base} "
                       "===\n\n")
        log_file.flush()
        self.log(f"{label} `{' '.join(argv)}` {why} in {base} "
                 f"{merge_base[:12]}'s worktree {path} (output in {log_path}); "
                 f"{_ticked(cmds)} not run on it")
        return False

    def _base_setup_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """The merge base's `kc project setup` (`_base_setup`): its exit
        code, its output into `log_file` — a subprocess seam of its own,
        isolated for tests, apart from the run start's (`_setup_exec`)."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=SETUP_TIMEOUT).returncode

    def _base_cmd(self, cmd: str, cwd: Path, merge_base: str, log_file,
                  log_path: Path, tests: Path | None = None,
                  selection: dict | None = None,
                  base: str = "the merge base",
                  tree: TreeRun | None = None) -> str:
        """One red command's run on `merge_base`, which its log names as
        `base` does (`_base_names`), from `cwd` in its worktree, into the
        base's log: its outcome. Given `tests`, it runs on the tests that
        file lists alone, and given `selection`, over the gate's; a `kc
        project test` lists its reds beside that log either way
        (`failed_tests_env`). kc's usage error, a command that cannot start
        (a component the base has not got) and a red that is a missing tool,
        a service killed for memory or a tool container lost
        (`killed_containers`, AIWF-259) are no measurement of the suite
        (`not_run`, `unrunnable`, `oom_killed`); a timeout is `timeout`. Given
        `tree`, what the tree's runs of the command show of its tests, any
        other red is the tree's too, one on other tests, or a run of none
        (`red_on_base`, AIWF-340)."""
        log_file.write(f"=== `{cmd}` from {cwd}, on {base} "
                       f"{merge_base}"
                       + (f", the tests in {tests} alone" if tests else "")
                       + " ===\n")
        log_file.flush()
        start = _file_size(log_path)
        env = failed_tests_env(cmd.split(), log_path, tests, selection)
        began = datetime.now(UTC)
        try:
            rc_ = self._base_exec(cmd.split(), cwd, log_file, env)
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        except OSError as e:
            log_file.write(f"{e}\n")
            outcome = "not_run"
        else:
            log_file.flush()
            outcome = "not_run" if rc_ == 2 else kc_outcome(rc_)
            if outcome == "red" and unavailable_tool(log_path, start):
                outcome = "unrunnable"
            elif outcome == "red" and killed_containers(began, log_path,
                                                        start):
                outcome = "oom_killed"
            printed = _file_size(log_path)
            _inline_kc_full_output(log_file, log_path, start)
            if outcome == "red" and tree is not None:
                component = gate_cmd_key(cmd.split())[0]
                outcome = red_on_base(
                    tree, read_failed_tests(failed_tests_path(log_path,
                                                              component)),
                    tests_named(log_path, start),
                    [c["component"] for c in _test_counts(
                        log_path, start, printed, component) or ()
                     if c["tests"]])
        log_file.write(f"\n=== on {base}: "
                       f"{BASE_OUTCOME_LABELS.get(outcome, outcome)} ===\n\n")
        log_file.flush()
        return outcome

    def _base_exec(self, argv: list[str], cwd: Path, log_file,
                   env: dict[str, str] | None = None) -> int:
        """A red command's run on the merge base — the gate's own subprocess
        seam (`_gate_exec`), isolated for tests."""
        return self._gate_exec(argv, cwd, log_file, env)

    def _report_older_red(self, phase_id: str, target: ResolvedTarget,
                          m: dict) -> None:
        """The close-out entry of a red older than the phase (`_measure_red`),
        one per suite, in `red_run.report_noted`'s shape: a defect of the suite,
        labelled FLAKE_LABELS so the fix table closes it, its `card:`
        proposal making it a card request instead. It names the failing tests
        where the measurement ran them alone. Entered once: a phase that
        meets the same red again says so in the log alone."""
        repo = Path(target.git_root).name
        suites: dict[str, list[str]] = {}
        for cmd in m["red"]:
            component = (gate_cmd_key(cmd.split()) or (None, ""))[0]
            suites.setdefault(f"{repo}/{component}" if component else repo,
                              []).append(cmd)
        r, sha = m["round"], m["base_sha"]
        logs, reruns = m.get("logs") or {}, m.get("reruns") or {}
        _, base = self._base_names(phase_id)
        named = (f"{base} {sha}, the commit before the phase's work,"
                 if base == "the merge base" else f"{base}, {sha},")
        for suite, cmds in suites.items():
            one = len(cmds) == 1
            headline = (f"{suite}'s tests went red on P{phase_id}'s gate and "
                        f"on {base} alike, and green on its re-gate")
            if find_by_headline(self.slice_dir, "defect", headline):
                self.log(f"[P{phase_id}] the close-out report already says "
                         f"{suite}'s red is older than the phase — no second "
                         "entry")
                continue
            tests = [t["test"] for c in cmds
                     for t in (reruns.get(c) or {}).get("tests") or ()]
            if tests:
                lone = len(tests) == 1
                ran = (f"{'Its' if one else 'Their'} failing "
                       f"{'test was' if lone else 'tests were'} "
                       f"{_ticked(tests)}. The driver ran "
                       f"{'it' if lone else 'them'} alone on {named} where "
                       f"{'it' if lone else 'each'} went red too: the red is "
                       "older than the phase. The whole gate then went green "
                       "again on the phase's tree.")
            else:
                ran = (f"The driver ran {'it' if one else 'them'} again on "
                       f"the same tree, where {'it' if one else 'they'} went "
                       f"green, and once on {named} where "
                       f"{'it' if one else 'they'} went red too: the red is "
                       "older than the phase.")
            base_log = logs.get("base") or logs.get("rerun_base")
            body = (f"P{phase_id}'s gate went red on {_ticked(cmds)} in "
                    f"{repo}, in gate-fix round {r}. {ran} No test-fixer ran, "
                    "and the phase went on, its re-gate green.\n\n"
                    f"- the gate's run: {logs.get('gate') or '(no log)'}\n"
                    f"- its re-gate: {logs.get('regate') or '(no log)'}\n"
                    f"- {base}'s run: {base_log or '(no log)'}")
            self._report(
                "defect", headline, body,
                consequence="the suite can go red at random — in a phase "
                            "gate, a full test run or CI — until those tests are "
                            "deterministic; this phase went on past it, its "
                            "re-gate green.",
                provenance=f"witnessed — P{phase_id}'s gate, gate-fix round "
                           f"{r}",
                proposal=f"card: make the tests of {suite} deterministic — "
                         f"red on {base} {sha[:12]} as on "
                         f"P{phase_id}'s tree, from the three runs above",
                labels={**FLAKE_LABELS, "repo": repo})

    def _gate_fixer(self, phase: Phase, ps: dict, outputs: Path,
                    target: ResolvedTarget, merge_base: str, branch: str,
                    where: str, r: int, m: dict) -> dict:
        """The test-fixer on gate-fix round `r`'s red, in the phase's tree on
        its branch (GATE_FIXER_PROMPT): what it handed back, checked against
        what it committed (`_check_fixer`), on the round's measurement as
        its `fixer` — `outcome` as answered, `as` as the driver takes it,
        `summary`, `verdict`, `head_before`, `taken_back`. Its history row is
        role `test-fixer`, the phase and the round, which the run records and
        the labeller read, and carries `head_before`, and `as` and `taken_back` where
        they apply. Its commits are checked onto the branch's record as an
        executor round's are (`_assert_record_still_on`)."""
        phase_id = phase.id
        work = target.work_root
        verdict_path = outputs / f"gate_fixer_result_r{r}.json"
        head_before = self.git("rev-parse", "HEAD", root=work)
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        section = (phase_section_text(plan_text, phase_id)
                   or f"### P{phase_id} — {phase.title}")
        secrets = self._review_secrets(
            phase.never_print or [], outputs, r, work,
            [(merge_base, head_before)], phase_id).strip("\n")
        services = self._unrun_services_hint(target)
        services = ("\n- " + services.removeprefix(". ") + "."
                    if services else "")
        copied = self._copied_line(m)
        prompt = GATE_FIXER_PROMPT.format(
            phase_id=phase_id, slice_name=self.slice_name, branch=branch,
            round=r, cap=GATE_FIX_CAP,
            services=services, copied="\n- " + copied if copied else "",
            where=where, plan_path=self.plan_path,
            red_cmds=_ticked(m["red"]),
            gate_log=m["logs"].get("gate") or "(no log)",
            measurement=m["text"],
            listing=rerun_list_line(m.get("lists") or {}, target.gate_cwd),
            phase_text=textwrap.indent(section, "  "),
            handover=textwrap.indent(handover_text(ps.get("handovers")),
                                     "  "),
            merge_base=merge_base,
            measured_base=self._red_base(phase_id, target, merge_base),
            before=("the phase's work" if red_run.phase(self.state, phase_id)
                    is None else "the slice"),
            secrets=("\n" + textwrap.indent(secrets, "  ") if secrets
                     else ""),
            philosophy_line=self._philosophy_line(), root=work,
            verdict_path=verdict_path)
        self.log(f"[P{phase_id}] gate-fix round {r}: the test-fixer takes the "
                 "red first")
        verdict, session = self._spawn(
            "test-fixer", prompt, work, verdict_path, phase_id, r,
            agent="test-fixer", display="test-fixer")
        fixer = self._check_fixer(phase_id, work, branch, head_before,
                                  verdict, session, verdict_path)
        m["fixer"] = fixer
        if fixer["as"] == "clean":      # what ends no clearing note (owed.py)
            ps.setdefault("mended", []).extend(self.git(
                "rev-list", "--reverse", f"{head_before}..HEAD",
                root=work).split())
        self._mark_fixer_row(phase_id, r, fixer)
        self._save_state()
        self._assert_record_still_on(phase_id, ps, target.git_root, branch)
        self.log(f"[P{phase_id}] the test-fixer → `{fixer['as']}`"
                 + (f" (it answered `{fixer['outcome']}`)"
                    if fixer["as"] != fixer["outcome"] else "")
                 + (": the gate runs again on its commit"
                    if fixer["as"] == "clean" else
                    ": the red goes to the executor's fix round"
                    if fixer["as"] == "issues" else ""))
        return fixer

    def _fixer_row(self, phase_id: str | None, r: int) -> dict | None:
        """The test-fixer's last history row of round `r`, of phase
        `phase_id`'s gate, or of the sweep where that is None."""
        return next((h for h in reversed(self.state.get("history") or [])
                     if (h.get("role"), h.get("phase"), h.get("round"))
                     == ("test-fixer", phase_id, r)), None)

    def _mark_fixer_row(self, phase_id: str | None, r: int,
                        fixer: dict) -> None:
        """What `_check_fixer` made of round `r` on its history row:
        `head_before`, and `as` and `taken_back` where they apply. The
        caller saves; a round that timed out has no row."""
        row = self._fixer_row(phase_id, r)
        if row is None:
            return
        row["head_before"] = fixer["head_before"]
        if fixer["as"] != fixer["outcome"]:
            row["as"] = fixer["as"]
        if fixer["taken_back"]:
            row["taken_back"] = fixer["taken_back"]

    def _check_fixer(self, phase_id: str | None, work: Path, branch: str,
                     head_before: str, verdict: dict, session: str | None,
                     verdict_path: Path) -> dict:
        """What the test-fixer handed back, held against what it committed
        since `head_before` — two of the trial's fixers handed back
        unsettled and kept their commits. `branch` is the phase's, or, on a
        sweep's red (`phase_id` None), the base the sweep ran on. A tree left
        off it is checked back out, and a
        `clean` there is `issues`. A `clean` with a dirty tree takes the
        commit nudge (`_ensure_committed`), and so does a round with no
        valid verdict, whose verdict the nudge may salvage; a tree still
        dirty after it, or no verdict still, is `issues` and never a bail, so
        the executor round, or the red phase, still gets its turn. A `clean` that
        committed nothing is `issues`: a re-run to green is no fix. Whatever
        is not `clean` leaves no commit and no edit: the branch goes back to
        `head_before`, through put_aside.py. Somebody can have worked there
        beside it, so what was uncommitted has a copy, and a commit its
        verdict does not list a branch; the `summary` opens with where they
        are, for whatever reports the round."""
        label = (f"[P{phase_id}] [test-fixer]" if phase_id
                 else "[test-fixer]")
        whose = ("the phase's branch" if phase_id
                 else "the branch the full test run was on")
        answered = verdict.get("outcome") or "blocked"
        outcome, why = answered, None
        aside: list[dict | None] = []
        on = self.git("rev-parse", "--abbrev-ref", "HEAD", root=work,
                      check=False)
        if on != branch:
            aside += [put_aside.tree(self, "test-fixer", work),
                      put_aside.head(self, "test-fixer", work)]
            self.git("checkout", branch, root=work)
            self.log(f"{label} it left {work} on {on or '?'}, not {branch} — "
                     f"{branch} checked back out")
            if outcome == "clean":
                outcome, why = "issues", (f"it answered clean and left {work} "
                                          f"on {on or '?'}, not {branch} — a "
                                          f"fix off {whose} is none")
        if outcome == "clean" or verdict.get("_protocol_failure"):
            try:
                salvaged = self._ensure_committed(
                    phase_id, "test-fixer", session, work, verdict,
                    verdict_path) or verdict
            except Bailout:
                outcome, why = "issues", (f"it left uncommitted changes in "
                                          f"{work} after a commit nudge")
            else:
                if verdict.get("_protocol_failure") \
                        and not salvaged.get("_protocol_failure"):
                    verdict = salvaged
                    answered = outcome = verdict.get("outcome") or "blocked"
        summary = verdict.get("summary") or ""
        if verdict.get("_protocol_failure"):
            outcome, why = "issues", f"it handed back no valid verdict: {summary}"
        head = self.git("rev-parse", "HEAD", root=work)
        if outcome == "clean" and head == head_before:
            outcome, why = "issues", ("it answered clean and committed nothing "
                                      "— a re-run to green is no fix")
        if why:
            summary = why
            self.log(f"{label} its `{answered}` is taken as `issues`: {why}")
        taken = 0
        if outcome != "clean":
            if head != head_before:
                count = self.git("rev-list", "--count", f"{head_before}..HEAD",
                                 root=work, check=False)
                taken = int(count) if count.isdigit() else 0
            aside += put_aside.back(self, "test-fixer", work, head_before,
                                    self._listed(verdict))
            if taken:
                self.log(f"{label} the test-fixer answered `{answered}` and "
                         f"left {taken} commit(s) — taken back: a hand-back "
                         "that is not clean leaves no commit"
                         # off the base itself, so the log keeps the way back
                         + ("" if phase_id else f" (their tip was {head})"))
            summary = " ".join(filter(None, (
                put_aside.said(filter(None, aside)), summary)))
        return {"verdict": str(verdict_path), "outcome": answered,
                "as": outcome, "summary": summary, "head_before": head_before,
                "taken_back": taken}

    def _listed(self, verdict: dict | None) -> set[str]:
        """The shas of the commits that a round's `verdict` lists as its
        own."""
        listed = verdict.get("commits") if isinstance(verdict, dict) else None
        return {found[2] for entry in (listed if isinstance(listed, list)
                                       else ())
                if not isinstance(found := self._reported_commit(entry), str)}

    @staticmethod
    def _fixer_line(m: dict | None) -> str:
        """GATE_FIXER_LINE over a measurement's fixer, empty where none ran."""
        fixer = (m or {}).get("fixer")
        if not isinstance(fixer, dict):
            return ""
        summary = _clip(fixer.get("summary") or "", 600).rstrip(". ") \
            or "(no summary)"
        return GATE_FIXER_LINE.format(summary=summary,
                                      verdict=fixer.get("verdict") or "?")

    @staticmethod
    def _copied_line(m: dict | None) -> str:
        """GATE_COPIED_LINE over a measurement's `copied`, empty where it
        copied nothing — or records none, measured by an older plugin."""
        copied = (m or {}).get("copied")
        if not isinstance(copied, list) or not copied:
            return ""
        return GATE_COPIED_LINE.format(paths=", ".join(map(str, copied)))

    def _keep_handover(self, phase_id: str, ps: dict, r: int,
                       verdict: dict) -> None:
        """Code-writer round `r`'s handover, kept on the phase for the
        test-fixer as `handovers[<r>]` (`handover_text`): None where its
        verdict carries none, or one off-shape (`handover_problem`), which
        is logged — a verdict is never refused for it."""
        given = verdict.get("handover")
        problem = ("its verdict carries none" if given is None
                   else handover_problem(given))
        kept = ps.setdefault("handovers", {})
        if problem:
            self.log(f"[P{phase_id}] code-writer round {r} gave no handover the "
                     f"test-fixer can read — {problem}")
            kept[str(r)] = None
        else:
            kept[str(r)] = {
                "changed": [{"behaviour": c["behaviour"],
                             "plan_line": c["plan_line"]}
                            for c in given.get("changed") or ()],
                "breaks": [{"test": b["test"], "behaviour": b["behaviour"]}
                           for b in given.get("breaks") or ()]}
        self._save_state()

    def _keep_outside(self, phase_id: str, ps: dict, outputs: Path,
                      target: ResolvedTarget, branch: str,
                      last: dict | None = None) -> None:
        """The commits that the phase's code-writer rounds say they made anywhere
        but on its branch (`commits`, AIWF-342), added to the phase's
        `outside_commits`, each once: `{repo, sha}`, the repo by its own
        checkout and the sha in full. No range of the driver's holds one: slice
        004 of RecipeImportServer's P3 targeted the backend and moved a golden
        card in the spec repo too, and the reviewer had it from the done-record
        alone. They are the `last` round's, whose verdict that is, and those of
        each round before it that a stop kept from being read (`outside_read`),
        off its verdict on disk.

        One that is on the branch after all is in the phase's range. One the
        driver cannot diff is kept as the verdict has it, for a row that says
        why (`_outside_commits`). One made before the phase began is another
        session's, named by mistake: in a shared repo it would send out all
        that stands there."""
        for r in range(ps.get("outside_read", 0) + 1,
                       ps["executor_rounds"] + 1):
            verdict = last if last and r == ps["executor_rounds"] else \
                _read_json(outputs / f"executor_result_r{r}.json")
            given = verdict.get("commits") if isinstance(verdict, dict) \
                else None
            for entry in given if isinstance(given, list) else \
                    [] if given is None else [given]:
                self._keep_one_outside(phase_id, ps, r, entry, target, branch)
        ps["outside_read"] = ps["executor_rounds"]
        self._save_state()

    def _keep_one_outside(self, phase_id: str, ps: dict, r: int, entry: object,
                          target: ResolvedTarget, branch: str) -> None:
        """`_keep_outside` for one `entry` of round `r`'s verdict. Its repo is
        one of the run's from here on (`_touch`), and where it cannot be the
        operator is told, since nothing of the run pushes it."""
        who = f"[P{phase_id}] code-writer round {r}"
        resolved = self._reported_commit(entry)
        left = None
        if not isinstance(resolved, str):
            top, _, sha = resolved
            root = Path(top)
            if root.resolve() in (Path(target.work_root).resolve(),
                                  Path(target.git_root).resolve()):
                if self._work_is_in(branch, sha, target.work_root):
                    return
                root = target.git_root
            entry = {"repo": str(root), "sha": sha}
            if self._older_than_phase(phase_id, root, sha):
                self.log(f"{who} names {root} {sha[:12]} as its own, which was "
                         "made before the phase began: another session's, and "
                         "left out")
                return
            left = self._touch(phase_id, root, sha)
        kept = ps.setdefault("outside_commits", [])
        if entry in kept:
            return
        kept.append(entry)
        self.log(f"{who} made a commit outside the phase's Target: " + (
                     f"{entry['repo']} {entry['sha']}"
                     if _commit_entry(entry) else json.dumps(entry)[:120])
                 + (f" — {resolved}" if isinstance(resolved, str) else "")
                 + (f" — nothing pushes it: {left}" if left else ""))
        if left:
            self._report(
                "Outstanding actions",
                f"Take P{phase_id}'s commit {entry['sha'][:12]} in "
                f"{Path(entry['repo']).name} out by hand",
                f"The code-writer of P{phase_id} committed "
                f"`{entry['sha'][:12]}` in {entry['repo']}, outside the "
                "phase's Target, and the run does not push it: "
                f"{left}.\n\n{by_hand.in_run(self, Path(entry['repo']))}",
                consequence="what the slice needs of it is on no origin, and "
                            "on no stage.",
                provenance=f"witnessed — P{phase_id}, code-writer round {r}")

    def _older_than_phase(self, phase_id: str, root: Path, sha: str) -> bool:
        """Whether the commit was made before the phase's first round began."""
        began = next((row["started_at"] for row in self.state["history"]
                      if row.get("phase") == phase_id
                      and row.get("started_at")), None)
        made = self.git("log", "-1", "--format=%ct", sha, root=root,
                        check=False)
        return bool(began and made.isdigit()) and int(made) < int(
            datetime.fromisoformat(began).timestamp())

    def _keep_named_tests(self, phase_id: str, ps: dict, r: int,
                          verdict: dict, work: Path) -> None:
        """The tests code-writer round `r`'s verdict names (`tests`), added to
        the phase's `named_tests`, each once and in the order first named, for
        the gates of a repo that has them select (`_write_selection`). A
        `tests` off-shape (`named_tests_problem`) is logged and adds none — a
        verdict is never refused for it. Read in no other repo."""
        given = verdict.get("tests")
        if given is None or not self._gate_selects(work):
            return
        problem = named_tests_problem(given)
        if problem:
            self.log(f"[P{phase_id}] code-writer round {r} named no tests the "
                     f"gate can take — its verdict's `tests`: {problem}")
            return
        if given:
            ps["named_tests"] = list(dict.fromkeys(
                [*(ps.get("named_tests") or ()),
                 *(name.rstrip() for name in given)]))
            self._save_state()

    # -- Refactoring -----------------------------------------------------------
    #
    # Once per run, once the plan's last phase has merged and before the
    # full test run, the refactor check (refactor_check.py) counts every
    # file the stage repo's `[refactor]` table holds, and each Target holding
    # a finding gets a split phase, run like any phase and read by the slice
    # review with the rest. Once the split phases have merged the check counts
    # again, and each file it still finds is a decision in the close-out
    # report. The driver acts on findings and the check's own text alone:
    # what is measured, and how a finding is fixed or waived, is the check's.

    def _split_ids(self) -> set[str]:
        """The ids of the split phases the run appended (state.json's
        `refactor`)."""
        rf = self.state.get("refactor")
        phases = rf.get("phases") if isinstance(rf, dict) else None
        return set(phases) if isinstance(phases, dict) else set()

    def _split_step(self) -> bool:
        """Refactoring, at the loop's turn after `_run_phases`: True →
        loop again, split phases appended and not run yet.

        The first time — the plan's last phase merged, no sweep run — the
        check counts (`_refactor_count`), and each Target holding a finding
        gets one phase (`_plan_split`), on state.json's `refactor` first and
        then appended and committed (`_append_split_sections`), so a run
        killed in between appends it on resume. It spends no generation and
        is no `appended_phases` entry. Once every split phase has merged the
        check counts again, once, and every file it finds is entered in the
        close-out report (`_report_left_over`) — never a second split phase.
        With no `[refactor]` table the count finds nothing, and the record
        says it ran, so the run never counts at its tail."""
        rf = self.state.get("refactor")
        if not isinstance(rf, dict):
            rf = {"phases": {}, "left": None}
            self._plan_split(rf, self._refactor_count(
                "after the plan's last phase"))
            self.state["refactor"] = rf
            self._save_state()
        if any(not ph.get("appended") for ph in rf["phases"].values()):
            self._append_split_sections(rf)
            return True
        if rf["phases"] and rf.get("left") is None:
            left = self._refactor_count("after the split phases")
            rf["left"] = [{**finding_record(f), "reported": False}
                          for f in left]
            self._save_state()
            self.log("[refactor] counted again after the split phases: "
                     + (f"{len(left)} finding(s) left, each a decision in "
                        "the close-out report — "
                        + ", ".join(refactor_check.short(f) for f in left)
                        if left else "nothing left"))
        self._report_left_over(rf)
        return False

    def _refactor_bail(self, when: str, e: Exception) -> Bailout:
        """A check that cannot count is a stop, never a pass:
        `protocol_failure`, resumable once the file, the glob, the spec
        repo or the image's qlty is fixed, the resume counting again. Its
        details carry the check's fix where it has one, then what git or
        qlty said."""
        output = getattr(e, "output", "")
        fix = getattr(e, "fix", "")
        return Bailout(
            "protocol_failure",
            details=f"the refactor check could not count {when}: {e} — fix "
                    "it, then resume" + (f"\n{fix}" if fix else "")
                    + (f"\n{output}" if output else ""))

    def _refactor_count(self, when: str) -> list[refactor_check.Finding]:
        """The refactor check over the stage repo and its spec pages, by its
        `.aiworkflowrc` as it reads now — the spec repo the slice folder's,
        which the driver commits in."""
        try:
            return refactor_check.check(self.repo_root,
                                        spec_root=self.spec_root)
        except (project_config.ConfigError, refactor_check.CheckError) as e:
            raise self._refactor_bail(when, e) from None

    def _start_count(self) -> tuple[list[refactor_check.Finding], str | None]:
        """The refactor check's count before a run of a plan with no phases,
        which Refactoring plans from a count of its own — at the run's
        preflight and in its dry run: (the findings, None), or ([], what
        stopped it) where the check cannot count, its message, its fix where
        it has one, and then what git or qlty said. Refactoring's
        call (`_refactor_count`)."""
        try:
            return refactor_check.check(self.repo_root,
                                        spec_root=self.spec_root), None
        except (project_config.ConfigError, refactor_check.CheckError) as e:
            output = getattr(e, "output", "")
            fix = getattr(e, "fix", "")
            return [], (str(e) + (f"\n{fix}" if fix else "")
                        + (f"\n{output}" if output else ""))

    def _plan_split(self, rf: dict,
                    findings: list[refactor_check.Finding]) -> None:
        """One split phase per Target holding a finding, put on the record:
        its id the number after the plan's highest, its Target, its
        findings."""
        if not findings:
            return
        groups = self._split_targets(findings)
        fresh = self._fresh_phase_ids(len(groups))
        for pid, (target, mine) in zip(fresh, groups.items(), strict=True):
            rf["phases"][pid] = {"target": target,
                                 "findings": [finding_record(f) for f in mine],
                                 "appended": False}
            self.log(f"[refactor] P{pid}: "
                     f"{refactor_check.phase_title(target, mine)} — "
                     + ", ".join(refactor_check.short(f) for f in mine))

    def _split_targets(self, findings: list[refactor_check.Finding]
                       ) -> dict[str, list[refactor_check.Finding]]:
        """The findings by the Target that fixes them, in the order of each
        Target's first. A spec page's is the spec repo as a plan names it
        (`_spec_target`). A repo file's is the component that holds it, as
        the phase gate maps a diff (`touched_components`, with the
        `[[component_paths]]` of the stage repo's `.aiworkflowrc` as it
        reads now): the first in kc's order where several do, `root` where
        none does."""
        paths = [f.path for f in findings if f.repo == refactor_check.REPO]
        owned = self._component_paths_listed(paths) if paths else {}
        groups: dict[str, list[refactor_check.Finding]] = {}
        for f in findings:
            if f.repo == refactor_check.SPEC:
                target = self._spec_target()
            else:
                holders, _ = touched_components(
                    self.project_dirs, self.repo_root, f.path, "",
                    owned=owned)
                target = holders[0] if holders else ROOT_COMPONENT
            groups.setdefault(target, []).append(f)
        return groups

    def _component_paths_listed(self, paths: list[str]
                                ) -> dict[str, set[str]]:
        """Each component at the repo root that names its paths in the stage
        repo's `.aiworkflowrc` → which of `paths` those match, as git lists
        the tree's files (`touched_components`' `owned`)."""
        try:
            entries = project_config.load(self.repo_root).component_paths
        except project_config.ConfigError as e:
            raise self._refactor_bail("after the plan's last phase",
                                      e) from None
        root = self.repo_root.resolve()
        owned: dict[str, set[str]] = {}
        for component, globs in entries:
            cwd = self.project_dirs.get(component)
            if cwd is None or Path(cwd).resolve() != root:
                continue
            listed = self.git("ls-files", "-z", "--", *glob_pathspecs(globs),
                              root=self.repo_root)
            owned[component] = set(paths) & set(listed.split("\0"))
        return owned

    def _spec_target(self) -> str:
        """The spec repo as a plan's `Target:` names it."""
        return self._path_target(self.spec_root)

    def _path_target(self, root: Path) -> str:
        """The repo at `root` as a plan's `Target:` names it: its path from
        the stage repo, `../<Repo>`."""
        rel = os.path.relpath(root, self.repo_root.resolve())
        return rel if rel.startswith("../") else str(root)

    def _append_split_sections(self, rf: dict) -> None:
        """Every split phase on record and not yet in the plan, appended to it
        (`_append_phases`)."""
        self._append_phases(
            "split", "the refactor check's findings", rf["phases"],
            lambda pid, ph, *_: split_section(
                pid, ph["target"], [finding_of(d) for d in ph["findings"]]))

    @staticmethod
    def _split_phase_of(rf: dict, finding: refactor_check.Finding
                        ) -> str | None:
        """The split phase whose findings held `finding`'s file; None where
        none did — a file a split made."""
        return next((pid for pid, ph in rf["phases"].items()
                     if any(d.get("repo") == finding.repo
                            and d.get("path") == finding.path
                            for d in ph.get("findings") or ())), None)

    def _report_left_over(self, rf: dict) -> None:
        """Each file the count after the split phases found, entered in the
        close-out report as the check's decision for the operator
        (`refactor_check.left_over`) — each option a `fix now` the fixes
        pass makes. Marked on the record once written, and looked for
        by its headline first, so neither a resume nor a crash between the
        two enters a file twice."""
        for item in rf.get("left") or ():
            if item.get("reported"):
                continue
            finding = finding_of(item)
            decision = refactor_check.left_over(finding)
            headline = decision.headline
            try:
                found = find_by_headline(self.slice_dir, "decision", headline)
            except ReportError as e:
                self.log(f"close-out not searched for {headline!r} ({e})")
                found = None
            if found is None:
                pid = self._split_phase_of(rf, finding)
                phase, record = (
                    (f"the split phase P{pid}", f"P{pid}'s done-record")
                    if pid else
                    ("the split phases " + _join([f"P{p}" for p in
                                                  rf["phases"]]),
                     "their done-records"))
                self._report(
                    "decision", headline,
                    f"After {phase} the count still finds it: "
                    f"{refactor_check.describe(finding)}. The driver counted "
                    "again once the split phases had merged, and appends no "
                    f"second split phase.\n\n{decision.why} Its reason, where "
                    f"it gave one, is in {record} in `plan.md`.",
                    consequence=decision.consequence,
                    provenance="witnessed — the driver's count after the "
                               "split phases, by `.aiworkflowrc`'s "
                               "`[refactor]` table",
                    labels={**LEFT_OVER_LABELS, "repo": self.repo_root.name},
                    options=decision.options,
                    recommend=decision.recommend)
            item["reported"] = True
            self._save_state()

    # -- the slice review (AIWF-290) -------------------------------------------
    #
    # One review of the whole slice at the loop's tail, in place of one per
    # phase: the reviewer reads every phase no review has read yet, against
    # the plan, verification.json and the repos' conventions, with the full
    # test run's report as the gate's fact. The funding rule is the driver's
    # (`review_call`); a funded finding becomes a fix phase the driver
    # appends, one per Target, gated and merged like any phase, and the next
    # review reads what those phases shipped.

    @property
    def review_dir(self) -> Path:
        return self.slice_dir / "review"

    def _review_state(self) -> dict:
        """state.json's `review`: the slice review's record. Made where the
        state has none — a fresh run, or a resume of a run begun on a plugin
        that reviewed per phase, whose merged phases with a review round on
        record were reviewed already and are taken as read."""
        rv = self.state.get("review")
        if not isinstance(rv, dict):
            rv = self.state["review"] = {
                "runs": 0, "cycle": 0, "round": 0,
                "reviewed": [pid for pid, ps in self.state["phases"].items()
                             if ps.get("status") == "merged"
                             and (ps.get("review_rounds") or 0) >= 1],
                "fix_phases": {}, "unfunded": [], "question": None}
            self._save_state()
        return rv

    def _unreviewed(self) -> list[str]:
        """The merged phases no slice review has read, in the order the
        phases first ran."""
        reviewed = set(self._review_state()["reviewed"])
        return [pid for pid, ps in self.state["phases"].items()
                if ps.get("status") == "merged" and pid not in reviewed]

    def _fix_phase(self, phase_id: str) -> dict | None:
        """The record of a fix phase the slice review appended, None for any
        other phase."""
        rv = self.state.get("review")
        fixes = rv.get("fix_phases") if isinstance(rv, dict) else None
        fix = fixes.get(phase_id) if isinstance(fixes, dict) else None
        return fix if isinstance(fix, dict) else None

    def _merge_at_gate(self, phase_id: str, ps: dict) -> None:
        """A phase a plugin before 0.10.145 left in its per-phase review: its
        gate was green, so it goes on to its merge — which re-gates a head
        the green does not cover — and the slice review reads it at the
        tail. The round's leftovers are dropped, and so is a session of its
        that a crash interrupted: the stage it ran in is gone."""
        for key in ("reviewed_head", "reviewed_base", "review_question",
                    "operator_question", "run_action", "funded", "unfunded"):
            ps.pop(key, None)
        ps["stage"] = "merging"
        r = self._reattach
        if r and r.get("phase") == phase_id:
            self._drop_reattach()
        self._save_state()
        self.log(f"[P{phase_id}] left in its per-phase review by an older "
                 "plugin — it merges at its gate, and the slice review reads "
                 "it at the tail")

    def _slice_review(self) -> bool:
        """The slice review, where a merged phase is still unread. True →
        loop again: fix phases were appended.

        A question the run stopped on has had its answer by then
        (`_finish_interrupted`). A cycle the fix phases settled by
        refutation alone closes with no review (`_refutation_settles`).
        It starts on the full test run, which the loop makes before it
        (`_full_test_run`) and which holds no red by then; one in which
        nothing ran is unverified, and the review is told so. No round makes it
        again: a fix phase has its own gate.

        Round 1 of a cycle reads every unread phase; a later round reads the
        fix phases its cycle appended, which the round before funded. A
        cycle runs to a pass, a `proceed` ruling or a question: the round's
        call is `review_call`'s, on the round's number within its cycle.
        Work that lands after a cycle closed opens a cycle of its own.

        A review also reads what the run's own rounds committed on the base
        branches since the one before (`_review_own_commits`). Such commits
        alone start none: with no unread phase nothing runs here, and those
        left unread are logged once Acceptance is over
        (`_log_unread_commits`)."""
        rv = self._review_state()
        if self._append_fix_sections(rv):
            return True         # a stop between a phase's record and its section
        subject = self._unreviewed()
        if not subject:
            return False
        self.state["run_phase"] = "review"
        self._save_state()
        if self._refutation_settles(rv, subject):
            return False
        sweep = self._ensure_gate_sweep()
        continuing = rv["round"] > 0 and all(
            (self._fix_phase(pid) or {}).get("cycle") == rv["cycle"]
            for pid in subject)
        if rv["round"] > 0 and not continuing:
            self.log(f"review cycle {rv['cycle']} closes — work it did not "
                     "fund landed, and a cycle of its own reads it all")
            self._close_cycle(rv)
        k = rv["round"] + 1 if continuing else 1
        pending = self._reattach_round("code-reviewer", None)
        n = rv["runs"] + 1 if pending is None else pending
        verdict, session = self._dispatch_review(rv, n, k, subject, sweep)
        verdict = self._settle_targets(rv, n, k, subject, verdict, session)
        if k == 1:
            rv["cycle"] += 1
        rv.update(runs=n, round=k)
        rv["reviewed"] = list(dict.fromkeys([*rv["reviewed"], *subject]))
        # Saved with what the round's call comes to, below: a kill between the
        # two would have the phases reviewed and their findings nobody's.
        call = review_call(k, verdict)
        self._record_raised(n, call.raised)
        routes, unroutable = self._route(verdict, call, subject)
        if call.course == "fix" and unroutable:
            # every finding the round funded is asked, so the answer funds
            # the routed ones with the rest: they go where they were routed
            call = ReviewCall("ask", asked=tuple(
                self._funded_findings(verdict, call)),
                unfunded=call.unfunded, raised=call.raised, why=(
                    f"Slice review {n} funded {_join(list(unroutable))}, "
                    "and its verdict names no Target of the reviewed phases "
                    "the driver can append a fix phase on for "
                    + ("it" if len(unroutable) == 1 else "them")
                    + ". One further fix round puts "
                    + ("it" if len(unroutable) == 1 else "them")
                    + " in a fix phase on every one of them."
                    + raised_line(call.raised)))
        if call.course == "ask":
            if self._proceed_ruled(rv, n, k, verdict, call):
                return False
            self._ask_review(rv, n, k, verdict, call, subject)
        if call.course == "pass":
            if call.unfunded:
                self._report_unresolved(n, verdict.get("outcome"),
                                        call.unfunded, call.why,
                                        self._rule_provenance(n, k))
            if call.why:
                self.log(f"slice review {n} funds no fix phase — {call.why}")
            self._close_cycle(rv)
            return False
        self._fund(rv, n, verdict.get("outcome"), call.funded, call.unfunded,
                   call.why)
        if call.funded:
            self.log(f"slice review {n} funds fix phases for "
                     f"{_join(list(call.funded))} alone")
        self._append_fix_phases(rv, n, k, routes)
        self._why_next("review", review_why(verdict, call.funded))
        return True

    def _dispatch_review(self, rv: dict, n: int, k: int, subject: list[str],
                         sweep: dict) -> tuple[dict, str | None]:
        """Slice review `n`, round `k` of its cycle, over `subject`: the diff
        files written (`_write_review_diffs`), the prompt built, the
        reviewer spawned. A blocked round, or one that handed back no
        verdict the driver can rule on, stops the run."""
        self.review_dir.mkdir(exist_ok=True)
        review_path = self.review_dir / f"code_review_r{n}.md"
        verdict_path = self.review_dir / f"review_result_r{n}.json"
        rows, held_out, own_commits, clones = self._write_review_diffs(
            n, subject)
        tool = TOOLS_DIR / "redact_secrets.py"
        diff_block = REVIEW_DIFF_BLOCK.format(
            rows="\n".join(rows) or "- (no diff: every phase below changed "
                                    "nothing the driver could diff)",
            held_out=held_out, own_commits=own_commits, tool=tool)
        sweep_block = self._sweep_block(sweep, SWEEP_STANCE_REVIEW_GREEN)
        if clones:
            sweep_block += "\n" + REVIEW_UNSWEPT_LINE.format(
                clones=", ".join(clones))
        targets = self._subject_targets(subject)
        common = {
            "slice_name": self.slice_name, "round_line": reviewer_round_line(k),
            "plan_path": self.plan_path,
            "verification_path": self.verification_path,
            "diff_block": diff_block, "sweep_block": sweep_block,
            "target_line": REVIEW_TARGET_LINE.format(
                targets=", ".join(f"`{t}`" for t in targets)),
            "philosophy_line": self._philosophy_line(),
            "skill_line": self._review_skill_line(subject),
            "close_out_line": self._close_out_line(relabel=True),
            "review_path": review_path, "verdict_path": verdict_path,
            "subject": self._subject_words(subject)}
        if k > 1:
            prev = rv["runs"]
            verify, unfunded_line = delta_verify(
                prev, self._funded_ids(rv, prev), self._raised_ids(prev))
            prompt = REVIEWER_DELTA_PROMPT.format(
                prev=prev, verify=verify, unfunded_line=unfunded_line,
                prev_review=self.review_dir / f"code_review_r{prev}.md",
                **common)
        else:
            read = [pid for pid in rv["reviewed"] if pid not in subject]
            earlier = [self.review_dir / f"code_review_r{i}.md"
                       for i in range(1, rv["runs"] + 1)]
            context = (REVIEW_CONTEXT_LINE.format(reviewed=", ".join(
                f"P{pid}" for pid in read)) if read else "")
            if earlier:
                context += (" The reviews before this one: "
                            + ", ".join(str(e) for e in earlier) + ".")
            prompt = REVIEWER_PROMPT.format(context=context, **common)
        self._progress_start("review", n, run_tail.label("review", n),
                             track="review")
        self.log(f"slice review {n} (round {k} of cycle "
                 f"{rv['cycle'] + (k == 1)}) reads "
                 + ", ".join(f"P{pid}" for pid in subject))
        verdict, session = self._spawn(
            "code-reviewer", prompt, self.repo_root, verdict_path, None, n,
            agent="code-reviewer", display="slice review", cycle=k)
        if verdict["outcome"] == "blocked" or verdict.get("_protocol_failure"):
            raise Bailout("blocked", details=verdict.get("summary", ""))
        return verdict, session

    def _subject_targets(self, subject: list[str]) -> list[str]:
        """The Targets of `subject`'s phases, as the plan wrote them, each
        once, in phase order."""
        return list(dict.fromkeys(
            str(self.state["phases"][pid].get("target") or "?")
            for pid in subject))

    def _subject_words(self, subject: list[str]) -> str:
        """`subject` as a prompt names it: the phases per Target — `P1 and
        P2 in `backend`, P3 in `frontend``."""
        by_target: dict[str, list[str]] = {}
        for pid in subject:
            target = str(self.state["phases"][pid].get("target") or "?")
            by_target.setdefault(target, []).append(f"P{pid}")
        return ", ".join(f"{_join(ids)} in `{target}`"
                         for target, ids in by_target.items())

    def _review_skill_line(self, subject: list[str]) -> str:
        """The skills the reviewed phases name, and the plan's text outside
        every phase (SKILL_LINE) — as `_skill_line`, over every phase of
        the review."""
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            return ""
        skills = resolve_skills("\n".join(phase_scope(plan_text, pid)
                                          for pid in subject))
        if skills:
            self.log(f"[slice review] {skills_named(skills)}")
        return skill_line(skills, "these phases")

    def _write_review_diffs(self, n: int,
                            subject: list[str]) -> tuple[list[str], str, str,
                                                         list[str]]:
        """The diff slice review `n` reads, one file per repo under
        `<slice>/review/diff_r<n>/`, a section per phase of `subject`:
        `git diff --stat`, then the phase's own diff over the range it
        landed — never the base branch since the slice began, which in
        parallel lanes carries the other lanes' merges, and of a phase that
        merged origin what it did itself (`_own_side`) — and the commits it
        made outside its Target (`_outside_commits`).
        Every section is redacted (`_redact`, AIWF-51), a phase's `Never
        print:` paths held out of its sections, and out of one over a commit
        outside its Target those of the phases that landed in that repo too,
        and the spec repo's
        `slices/` tree held out (`_bookkeeping_pathspec`); a section the
        redactor cannot redact stops the run before the reviewer is
        spawned. The folder ignores itself, so no `git add -A` commits it.

        A repo's file closes, as the doc phase's does, with the commits the
        run's own rounds made on its base branch and no earlier review was
        handed (`_review_own_commits`, `_own_commits_section`), and a repo
        with those alone gets a file for them. What the review is handed of
        them goes on its record once the files are written (`_note_handed`).

        Returns the prompt's rows — a file per repo with each section's
        stat line; a phase that changed nothing the driver could diff, a
        merged phase with no range on record, a ledger line or a reported
        commit it cannot diff, or whose every change is held out — the
        never-print clause, the line on the
        closing sections, empty where the review is handed no such commit,
        and the repos of the commits outside a Target that the sweep did not
        run in."""
        out_dir = self.review_dir / f"diff_r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / ".gitignore").write_text("*\n")
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            phases = {}
        merged, unranged = self._landed()
        ranged = [(pid, landed) for pid, landed in merged if pid in subject]
        never: dict[str, list[str]] = {
            pid: list(phases[pid].never_print or [])
            for pid in subject if pid in phases}
        by_repo: dict[str, list[tuple[str, str, str, str, Sequence[str]]]]
        by_repo = {}
        named: dict[Path, str] = {}
        notes: dict[str, str] = {}
        for pid, landed in ranged:
            label, base, note = self._own_side(f"slice review {n}", pid,
                                               landed)
            if note:
                notes[label] = note
            by_repo.setdefault(landed["root"], []).append(
                (label, pid, base, landed["head"], never.get(pid, [])))
            named.setdefault(Path(landed["root"]).resolve(), landed["root"])
        outside, outside_rows = self._outside_commits(
            ranged, only=set(subject), who="slice review")
        held_there = self._doc_never_print(merged)
        held_paths = [p for pid in subject for p in never.get(pid, [])]
        for made in outside:
            held = [*made.held, *held_there.get(made.key, [])]
            by_repo.setdefault(named.setdefault(made.key, made.repo),
                               []).append(
                (made.label, made.phase, made.parent, made.sha, held))
            held_paths += held
        targets = self._sweep_targets()
        swept = {Path(root).resolve() for root in targets} | {
            Path(repo).resolve() for root in targets
            for repo in self._held_elsewhere(root).values() if repo}
        clones = list(dict.fromkeys(made.repo for made in outside
                                    if made.key not in swept))
        # after the phases': a commit both name stays in the phase's section
        reported, handed, own_rows = self._review_own_commits(
            n, merged, outside)
        own = self._under_repos(reported, named)
        for repo in own:
            by_repo.setdefault(repo, [])
        rows: list[str] = []
        held_rows: list[str] = []
        shown: set[str] = set()
        used: set[str] = set()
        closed = False
        for repo, items in by_repo.items():
            sections: list[str] = []
            summaries: list[str] = []
            for label, pid, base, head, held in items:
                stat, diff, stubbed = self._section_diff(repo, base, head,
                                                         held, pid)
                note = notes.get(label, "")
                if note:
                    stat = stat or "The phase made no edit of its own."
                if not stat:
                    if held and self._section_stat(repo, base, head):
                        shown.add(pid)
                        held_rows.append(HELD_WHOLE_ROW.format(
                            what=label, repo=repo, base=base[:12],
                            head=head[:12]))
                    continue
                shown.add(pid)
                if stubbed:
                    self.log(f"slice review {n}: {label} in {repo} — "
                             f"{stubbed} Secret data line(s) stubbed")
                sections.append(
                    f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                    f"\n\n{note}{stat}\n\n{diff}\n")
                summaries.append(f"{label}: {stat.splitlines()[-1].strip()}")
            held = held_there.get(Path(repo).resolve(), [])
            closing, blocks, stubbed = self._own_commits_section(
                repo, own.get(repo, []), held)
            if closing:
                if stubbed:
                    self.log(f"slice review {n}: the slice's own commits in "
                             f"{repo} — {stubbed} Secret data line(s) stubbed")
                closed = True
                sections.append(closing)
                summaries += blocks.values()
                handed += list(blocks)
                held_paths += held
            if not sections:
                continue
            name = Path(repo).name or "repo"
            i = 1
            while name in used:
                i += 1
                name = f"{Path(repo).name or 'repo'}-{i}"
            used.add(name)
            path = out_dir / f"{name}.diff"
            path.write_text("\n".join(sections))
            rows.append(f"- {repo}: {path} ({'; '.join(summaries)})")
        rows += held_rows + outside_rows + own_rows
        for pid in subject:
            if pid in unranged:
                rows.append(self._unranged_row(pid))
            elif pid not in shown:
                fix = self._fix_phase(pid) or {}
                if fix.get("refuted"):
                    rows.append(
                        f"- P{pid}: changed nothing — the fix phase refuted "
                        f"{_join(list(fix['refuted']))} (the refutation is "
                        f"appended to review {fix.get('review')})")
                elif red_run.phase(self.state, pid):
                    rows.append(REVIEW_RED_EMPTY_ROW.format(phase_id=pid))
                else:
                    rows.append(REVIEW_EMPTY_ROW.format(
                        phase_id=pid,
                        target=self.state["phases"][pid].get("target")))
        held_paths = list(dict.fromkeys(held_paths))
        held_out = (REVIEW_HELD_OUT.format(
            paths=", ".join(f"`{p}`" for p in held_paths),
            excludes=" ".join(shlex.quote(f":(exclude){p}")
                              for p in held_paths))
            if held_paths else "")
        self._note_handed(n, handed)
        self.log(f"slice review {n}: diff written to {out_dir} "
                 f"({len(used)} repo file(s))")
        return (rows, held_out,
                REVIEW_OWN_COMMITS if closed or own_rows else "", clones)

    def _own_side(self, who: str, pid: str,
                  landed: dict) -> tuple[str, str, str]:
        """How a diff file's section over phase `pid`'s `landed` range is
        labelled, what the phase's head is diffed against there, and what
        the section says before its stat: the range's base and nothing, but
        for a phase whose branch merged origin's commits (`origin`, AIWF-358).

        That range is all of origin's commits and the phase's work among
        them: 172 files in PilotApp slice 052's P19, 22 of them the phase's.
        Its head is diffed against git's own merge of the range's base and
        origin's commit instead, a tree `git merge-tree` writes: what is left
        is the conflict resolutions and the phase's own edits, whatever
        commits hold them. A conflict stands in that tree with its markers,
        so the diff shows a side the resolution dropped, which a diff against
        either side alone does not. The conflicts git named are listed, since
        one resolved as git left it (a file one side deleted) shows no diff.
        Where git writes no such tree the section is over the whole range,
        and the narration, as `who`, says so."""
        origin, base = landed.get("origin"), landed["base"]
        if not origin:
            return f"P{pid}", base, ""
        root = Path(landed["root"])
        rc, out = self._git_attempt("merge-tree", "--write-tree", base, origin,
                                    root=root)
        tree = out.partition("\n")[0].strip()
        if rc not in (0, 1) or not re.fullmatch(r"[0-9a-f]{40,64}", tree):
            self.log(f"warning: {who}: P{pid} merged origin's {origin[:12]}, "
                     "and git could not redo that merge, so its section holds "
                     "origin's commits too — " + " ".join(out.split())[:300])
            return f"P{pid}", base, ""
        count = self.git("rev-list", "--count", f"{base}..{origin}", root=root)
        conflicts = [line for line in out.splitlines()
                     if line.startswith("CONFLICT")]
        note = (f"P{pid} merged origin's {origin[:12]} into its branch. This "
                "section leaves origin's commits out: it is the phase's head "
                f"against git's own merge of {base[:12]} and {origin[:12]}, "
                "which is what the phase did itself, its conflict resolutions "
                "and its own edits. Origin's commits are context, not review "
                "scope.")
        if conflicts:
            note += (" A conflict is on the removed lines as git marks it, "
                     "the slice's side first, then origin's; a line of either "
                     "that is not removed is one the phase kept. The "
                     "conflicts git found:\n\n" + "\n".join(conflicts))
        else:
            note += " Git found no conflict."
        return (f"P{pid}, what it did itself beside the {count} commit(s) of "
                "origin's it merged", tree, note + "\n\n")

    def _review_own_commits(
            self, n: int, merged: list[tuple[str, dict]],
            outside: list[OutsideCommit],
    ) -> tuple[list[OwnCommit], list[OwnCommit], list[str]]:
        """The run's own commits (`_own_commits`) slice review `n` is handed:
        those on record as it is dispatched that no other review was
        (`_handed_commits`), so a review dispatched again under its number
        gets the same ones again. (Those for its files' closing sections;
        those it is handed otherwise, by the section of one `outside` a Target
        or a row; the rows, one per commit the driver cannot diff, logged.)

        A round that reported no list of commits is no row here, as it is
        for the doc phase: it names no commit the review could be handed
        once. The wrap-up's commits are none of them: what it fixes has no
        reviewer (wrap-up.md)."""
        before = self._handed_commits(but=n)
        listed = {(made.key, made.sha) for made in outside}
        commits: list[OwnCommit] = []
        otherwise: list[OwnCommit] = []
        rows: list[str] = []
        for _, rec, made in self._own_commits(merged):
            if rec.get("role") == "wrap-up":
                continue
            for commit in made:
                if (commit.repo, commit.sha) in before:
                    continue
                if commit.lost:
                    rows.append(self._lost_commit(commit, f"slice review {n}"))
                    otherwise.append(commit)
                elif (Path(commit.repo).resolve(), commit.sha) in listed:
                    otherwise.append(commit)
                else:
                    commits.append(commit)
        return commits, otherwise, rows

    def _handed_commits(self, but: int | None = None) -> set[tuple[str, str]]:
        """The run's own commits the slice reviews were handed, each (repo,
        sha) as `_own_commits` names it — left out those review `but` was."""
        rv = self.state.get("review")
        handed = rv.get("own_commits") if isinstance(rv, dict) else None
        return {(rec.get("repo"), rec.get("sha")) for rec in handed or []
                if isinstance(rec, dict) and rec.get("review") != but}

    def _note_handed(self, n: int, commits: Sequence[OwnCommit]) -> None:
        """What slice review `n` is handed of the run's own commits, on its
        record (`own_commits`: {repo, sha, review}) before its session, in
        place of what an earlier dispatch under its number was. An entry that
        names no commit is on none, and a run with no such commit has no
        key."""
        rv = self._review_state()
        noted = [rec for rec in rv.get("own_commits") or []
                 if isinstance(rec, dict) and rec.get("review") != n]
        noted += [{"repo": commit.repo, "sha": commit.sha, "review": n}
                  for commit in commits if commit.sha]
        if noted or "own_commits" in rv:
            rv["own_commits"] = noted
            self._save_state()

    def _log_unread_commits(self) -> None:
        """One log line, once Acceptance is over, naming the run's own
        commits no slice review was handed. Nothing more is done for them: a
        review runs for a merged phase no review has read, so what an
        acceptance round commits after the last one goes unread. A
        commit that touched the spec repo's `slices/` tree alone is not
        named: no review reads that tree. Nor is one of the wrap-up's, which
        no review is meant to read (wrap-up.md)."""
        handed = self._handed_commits()
        unread = [f"{commit.tag}: {commit.name}"
                  for _, rec, made in self._own_commits(self._landed()[0])
                  if rec.get("role") != "wrap-up"
                  for commit in made
                  if commit.sha and (commit.repo, commit.sha) not in handed
                  and (commit.lost or self._section_stat(
                      commit.repo, commit.parent, commit.sha))]
        if unread:
            self.log("no slice review read these commits the run made after "
                     "the phases it reviewed: " + "; ".join(unread))

    def _settle_targets(self, rv: dict, n: int, k: int, subject: list[str],
                        verdict: dict, session: str | None) -> dict:
        """The verdict, its funded findings each routed to a Target of the
        reviewed phases where the driver can: where one is not, the
        reviewer's session is nudged once to name it, and the verdict read
        again. A verdict the nudge did not change, or one that cannot be
        read, is the verdict as it stood."""
        call = review_call(k, verdict)
        if call.course != "fix" or not session:
            return verdict
        _, unroutable = self._route(verdict, call, subject)
        if not unroutable:
            return verdict
        verdict_path = self.review_dir / f"review_result_r{n}.json"
        targets = self._subject_targets(subject)
        self.log(f"slice review {n}: findings {', '.join(unroutable)} name "
                 "no Target the driver can route — nudging the reviewer")
        self._nudge(
            REVIEW_TARGET_NUDGE.format(
                ids=_join(list(unroutable)), verdict_path=verdict_path,
                targets=", ".join(f"`{t}`" for t in targets)),
            self.repo_root, session, "[slice review]", "code-reviewer")
        again = _read_json(verdict_path)
        if not isinstance(again, dict) or not _verdict_valid("code-reviewer",
                                                             again):
            return verdict
        row = self._review_row(n)
        if row is not None and "findings" in again:
            row["findings"] = again["findings"]
        self._save_state()
        return again

    def _review_row(self, n) -> dict | None:
        """Slice review `n`'s history row; None where the state has none."""
        return next((row for row in reversed(self.state.get("history", []))
                     if row.get("role") == "code-reviewer"
                     and row.get("phase") is None
                     and row.get("round") == n), None)

    def _record_raised(self, n: int, raised: Sequence[str]) -> None:
        """The findings of slice review `n` the driver counts as tagged
        blocking, on the review's history row (`raised`) beside its
        `findings`, which stay as the reviewer tagged them, and in the
        log."""
        if not raised:
            return
        row = self._review_row(n)
        if row is not None:
            row["raised"] = list(raised)
        self.log(f"slice review {n}:{raised_line(raised)}")

    def _raised_ids(self, n) -> tuple[str, ...]:
        """The ids of slice review `n`'s findings the driver counted as
        tagged blocking, from its history row."""
        raised = (self._review_row(n) or {}).get("raised")
        return tuple(str(i) for i in raised) if isinstance(raised, list) \
            else ()

    @staticmethod
    def _funded_findings(verdict: dict, call: ReviewCall) -> list[dict]:
        """The verdict's findings a fix call funds: those `funded` names, or
        every finding tagged blocking where it names none."""
        listed = verdict.get("findings")
        listed = [f for f in listed if isinstance(f, dict)] \
            if isinstance(listed, list) else []
        if call.funded:
            return [f for f in listed
                    if str(f.get("id") or "").strip() in call.funded]
        return [f for f in listed if counts_blocking(f)]

    def _route(self, verdict: dict, call: ReviewCall,
               subject: list[str]) -> tuple[dict[str, list[str]], list[str]]:
        """Where a fix call's findings go: ({Target: the ids funded there},
        the ids the driver cannot route). A finding goes to the Target it
        names, matched to a reviewed phase's as the plan writes it or as the
        two resolve; where the reviewed phases share one Target, every
        finding goes there, and the ids are left empty where a finding has
        none — the fix phase then resolves every finding tagged blocking.
        A finding with no id has no route among several Targets."""
        if call.course != "fix":
            return {}, []
        targets = self._subject_targets(subject)
        findings = self._funded_findings(verdict, call)
        ids = [str(f.get("id") or "").strip() for f in findings]
        if len(targets) == 1:
            return {targets[0]: ids if all(ids) and ids else []}, []
        routes: dict[str, list[str]] = {}
        unroutable: list[str] = []
        for finding, fid in zip(findings, ids, strict=True):
            target = self._match_target(finding.get("target"), targets)
            if target is None or not fid:
                unroutable.append(fid or "(a finding with no id)")
            else:
                routes.setdefault(target, []).append(fid)
        if not findings:
            unroutable.append("(no finding listed)")
        return routes, unroutable

    def _match_target(self, named, targets: list[str]) -> str | None:
        """The Target of `targets` a finding's `target` names: the same
        text, or the same component in the same repo once both resolve;
        None where it names none of them."""
        if not isinstance(named, str) or not named.strip():
            return None
        text = named.strip().strip("`").strip()
        if text in targets:
            return text
        try:
            mine = self._resolve_target(text)
        except (ValueError, Bailout):
            return None
        for target in targets:
            try:
                theirs = self._resolve_target(target)
            except (ValueError, Bailout):
                continue
            if theirs.name == mine.name and Path(theirs.git_root).resolve() \
                    == Path(mine.git_root).resolve():
                return target
        return None

    def _append_fix_phases(self, rv: dict, n: int, k: int,
                           routes: dict[str, list[str]],
                           broadcast: Sequence[str] = ()) -> None:
        """One fix phase per Target in `routes`, for the ids routed there:
        its record put in state.json first (`fix_phases`), then its section
        appended to the plan (`_append_fix_sections`), so a run killed in
        between appends it on resume. Its id is the number after the
        plan's highest. `broadcast` are ids no Target could be named for,
        funded in every one of them."""
        fresh = self._fresh_phase_ids(len(routes))
        for pid, (target, ids) in zip(fresh, routes.items(), strict=True):
            rv["fix_phases"][pid] = {
                "review": n, "cycle": rv["cycle"], "round": k,
                "target": target, "ids": list(ids),
                "broadcast": list(broadcast), "appended": False}
        self._save_state()
        self._append_fix_sections(rv)

    def _append_fix_sections(self, rv: dict) -> bool:
        """Every fix phase on record and not yet in the plan, appended to it
        (`_append_phases`): True where there was one."""
        fixes = rv.get("fix_phases", {})
        review = next((fix.get("review") for fix in fixes.values()
                       if isinstance(fix, dict) and not fix.get("appended")),
                      None)
        return self._append_phases("fix", f"slice review {review}", fixes,
                                   self._fix_section)

    def _fresh_phase_ids(self, n: int) -> list[str]:
        """`n` ids for phases the driver appends: the numbers after the
        plan's highest, none of them one it put on record already."""
        try:
            phases = parse_plan(self.plan_path.read_text())[0]
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        fixes = (self.state.get("review") or {}).get("fix_phases") or {}
        return phase_ids_after(phases, {*fixes, *self._split_ids(),
                                        *red_run.phases(self.state)}, n)

    def _append_phases(self, kind: str, why: str, records: dict,
                       section: Callable[[str, dict, str, list[Phase]], str]
                       ) -> bool:
        """Every phase of the driver's own in `records` ({its id: its record})
        not yet `appended`, put after the plan's last phase section and before
        whatever section follows it, then committed in the spec repo on its
        base: True where there was one. `section` writes one from its id, its
        record, the plan's text and its phases; `kind` and `why` are the
        commit's words, `append <kind> phases P9 for <why>`. The record comes
        first, so a run killed in between appends the section on resume."""
        pending = [(pid, rec) for pid, rec in records.items()
                   if isinstance(rec, dict) and not rec.get("appended")]
        if not pending:
            return False
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        phases = parse_plan(text)[0]
        present = {p.id for p in phases}
        sections = [section(pid, rec, text, phases)
                    for pid, rec in pending if pid not in present]
        if sections:
            self.plan_path.write_text(append_phase_sections(text, sections))
            self._assert_spec_on_base()
            self.specs_git("add", str(self.plan_path))
            ids = ", ".join(f"P{pid}" for pid, _ in pending)
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: append {kind} phases "
                           f"{ids} for {why}")
            self.log(f"appended {kind} phase(s) {ids} to the plan")
            self._push_spec()
        for _, rec in pending:
            rec["appended"] = True
        self._save_state()
        return True

    def _phase_head(self, pid: str, title: str, target: str, plan_text: str,
                    phases: list[Phase]) -> tuple[list[str], list[str]]:
        """The head of a phase the driver appends on a Target the slice may
        have worked in already: its heading, its Target, and the `Never
        print:` and `Review:` lines of the slice's phases there; and the
        skills those phases name."""
        mine = [p for p in phases
                if (self.state["phases"].get(p.id) or {}).get("target")
                == target]
        never = list(dict.fromkeys(path for p in mine
                                   for path in p.never_print or []))
        ledger = next((p.review for p in mine if p.review), None)
        lines = [f"### P{pid} — {title}", "", f"Target: {target}"]
        if ledger:
            lines.append(f"Review: {ledger}")
        if never:
            lines.append("Never print: " + ", ".join(never))
        return lines, [name for name, _ in resolve_skills("\n".join(
            phase_section_text(plan_text, p.id) for p in mine))]

    def _fix_section(self, pid: str, fix: dict, plan_text: str,
                     phases: list[Phase]) -> str:
        """A fix phase's section: its head (`_phase_head`), what it
        resolves, and the skills of the reviewed phases on its Target."""
        target = fix["target"]
        review = f"review/code_review_r{fix['review']}.md"
        named = [*fix["ids"], *(fix.get("broadcast") or [])]
        what = (f"its findings {_join(named)}" if named
                else "its findings tagged blocking")
        lines, skills = self._phase_head(
            pid, f"Resolve slice review {fix['review']}'s findings in {target}",
            target, plan_text, phases)
        lines += ["", f"The driver appended this phase for slice review "
                      f"{fix['review']} (`{review}`): resolve {what} in "
                      f"`{target}`, under the review-fix contract. The next "
                      "slice review verifies them."
                      + raised_line(self._raised_in(fix))]
        if fix.get("broadcast"):
            lines.append(f"{_join(list(fix['broadcast']))} named no Target "
                         "the driver could route, and every fix phase of "
                         "this review carries them: resolve each where its "
                         "work is in this Target, and refute it where none "
                         "of it is.")
        if skills:
            lines.append("The phases it fixes name "
                         + ", ".join(f"`{s}`" for s in skills) + ".")
        return "\n".join(lines) + "\n"

    def _raised_in(self, fix: dict) -> list[str]:
        """The findings a fix phase resolves that the driver counted as
        tagged blocking: those of its ids, or every one of its review's
        where it names none."""
        ids = [*(fix.get("ids") or []), *(fix.get("broadcast") or [])]
        return [i for i in self._raised_ids(fix.get("review"))
                if not ids or i in ids]

    def _review_fix_prompt(self, phase_id: str, fix: dict,
                           target: ResolvedTarget, branch: str, where: str,
                           gate_hint: str, verdict_path: Path) -> str:
        """A fix phase's writer prompt: what it resolves (`writer_resolves`)
        and the cap it runs under (`writer_round_line`)."""
        ids = list(fix.get("ids") or []) + list(fix.get("broadcast") or [])
        return EXECUTOR_REVIEW_FIX_PROMPT.format(
            phase_id=phase_id, slice_name=self.slice_name,
            review=fix.get("review"), target=fix.get("target"),
            round_line=writer_round_line(int(fix.get("round") or 1)),
            resolves=writer_resolves(ids),
            raised_line=raised_line(self._raised_in(fix)),
            plan_path=self.plan_path,
            branch=branch, where=where,
            review_path=self.review_dir / f"code_review_r{fix.get('review')}.md",
            gate_hint=gate_hint, verdict_path=verdict_path,
            pointers=self._pointers(target, phase_id))

    def _handle_refutations(self, phase_id: str, fix: dict,
                            verdict: dict) -> None:
        """The refuted-verdict path: a finding the fix phase could not make
        fail is put on its record (`refuted`), appended to the review file,
        where the next review reads it, and entered in the close-out report
        with its refutation evidence."""
        entries = verdict.get("refuted")
        if not isinstance(entries, list) or not entries:
            return
        n = fix.get("review")
        review_path = self.review_dir / f"code_review_r{n}.md"
        ids: list[str] = []
        lines = []
        for e in entries:
            fid = str(e.get("id", "?")) if isinstance(e, dict) else str(e)
            evidence = str(e.get("evidence", "")) if isinstance(e, dict) \
                else ""
            ids.append(fid)
            lines.append(f"- {fid}: {evidence}" if evidence else f"- {fid}")
            claim = self._finding_summary(n, fid)
            self._report(
                "Notable events",
                f"Fix phase P{phase_id} refuted {fid} of slice review {n}",
                ("The fix phase witnessed the claimed failure of the "
                 f"reviewer's finding {fid}"
                 + (f' — "{claim}" —' if claim else "")
                 + " and could not make it fail: no code changed for it, "
                 "and the finding funds no further work. The writer's "
                 "evidence: " + (evidence or "(none given)")
                 + f"\n\nThe full finding and the refutation record are in "
                 f"{review_path}."),
                consequence="none the loop acts on — the finding funds no "
                            "further work and no code changed for it; "
                            "recorded so the reviewer's claim is not "
                            "re-filed as open.",
                provenance=f"witnessed — code-writer P{phase_id}, the fix "
                           f"phase after slice review {n}; the review "
                           "verdict's findings list in state.json")
        fix["refuted"] = list(dict.fromkeys(ids))
        self._save_state()
        if review_path.exists():
            review_path.write_text(
                review_path.read_text() + REFUTATION_TAG.format(
                    phase_id=phase_id, review=n, entries="\n".join(lines)))
        self.log(f"[P{phase_id}] the fix phase refuted {len(ids)} "
                 f"finding(s): {', '.join(ids)}")

    def _refutation_settles(self, rv: dict, subject: list[str]) -> bool:
        """True, the cycle closed, where every unread phase is a fix phase
        of the open cycle that changed nothing in its Target and refuted
        every finding it was funded for: a review of an unchanged tree would
        be relitigation by construction. A fix phase funded for every
        finding tagged blocking — no ids — settles only with the review's
        findings on record to compare."""
        if rv["round"] < 1:
            return False
        for pid in subject:
            fix = self._fix_phase(pid)
            if fix is None or fix.get("cycle") != rv["cycle"]:
                return False
            refuted = set(fix.get("refuted") or [])
            funded = set(fix.get("ids") or []) | set(fix.get("broadcast")
                                                     or [])
            if not funded:
                funded = self._blocking_ids(fix.get("review"))
            if not refuted or not funded or not funded <= refuted:
                return False
            if not self._landed_empty(pid):
                return False
        self.log("every finding the fix phases " + ", ".join(
            f"P{pid}" for pid in subject) + " were funded for was refuted "
            "with no code change — the review cycle is settled")
        rv["reviewed"] = list(dict.fromkeys([*rv["reviewed"], *subject]))
        self._close_cycle(rv)
        return True

    def _blocking_ids(self, n) -> set[str]:
        """The ids of slice review `n`'s findings tagged blocking, and of
        those the driver counted as it, from its history row; empty where
        one has none or the row is missing."""
        ids = {str(f.get("id") or "").strip()
               for f in (self._review_row(n) or {}).get("findings") or []
               if isinstance(f, dict)
               and str(f.get("impact") or "").lower() == "blocking"}
        return set() if "" in ids else ids | set(self._raised_ids(n))

    def _landed_empty(self, pid: str) -> bool:
        """Whether phase `pid` changed nothing: a range on record whose
        trees are the same, the bookkeeping held out, and no commit outside
        its Target that changed anything but that. No range on record
        is not empty — the flag is raised only on evidence."""
        landed = self.state["phases"].get(pid, {}).get("landed")
        return bool(isinstance(landed, dict) and landed.get("head")) and all(
            not self.git("diff", "--stat", f"{at.base}..{at.head}",
                         *(["--", *spec] if (
                             spec := self._bookkeeping_pathspec(at.root))
                           else []), root=at.root, check=False)
            for at in slice_commits.made(self, [pid]))

    def _finding_summary(self, n, fid: str) -> str | None:
        """The one-line summary slice review `n` reported for finding `fid`,
        from the history row that persisted its `findings` list."""
        for row in reversed(self.state.get("history", [])):
            if (row.get("phase") is None and row.get("round") == n
                    and row.get("role") == "code-reviewer"):
                for f in row.get("findings") or []:
                    if isinstance(f, dict) and str(f.get("id")) == fid:
                        return str(f.get("summary") or "") or None
                return None
        return None

    def _report(self, section: str, headline: str, body: str,
                consequence: str, provenance: str | None = None,
                proposal: str | None = None,
                labels: dict | None = None, options=None,
                recommend: str | None = None) -> str | None:
        """The driver's own close-out entries — deterministic events the
        operator should see without reading the log, each with the stock
        consequence line its event carries; `labels` where the kind is one
        the tool does not label itself, or where the driver knows better;
        a decision's `options` and the one it `recommend`s. A report an
        agent removed is logged, never a bail: the run's outcome does not
        hang on its narrative. Returns the entry's id, None when it was not
        written."""
        try:
            eid = append_entry(self.slice_dir, section, headline, body,
                               consequence=consequence, provenance=provenance,
                               proposal=proposal, labels=labels,
                               options=options, recommend=recommend)
        except ReportError as e:
            self.log(f"close-out entry not written ({e}): {headline}")
            return None
        self.log(f"close-out {eid}: {headline}")
        return eid

    @staticmethod
    def _funded_ids(rv: dict, n: int) -> tuple[str, ...]:
        """The ids the fix phases after slice review `n` were funded for, as
        the review's `funded` record holds them; empty where they were
        funded for every finding tagged blocking, or where the record is
        another review's."""
        funded = rv.get("funded")
        if not isinstance(funded, dict) or funded.get("review") != n:
            return ()
        ids = funded.get("ids")
        return tuple(str(i) for i in ids) if isinstance(ids, list) else ()

    def _fund(self, rv: dict, n: int, outcome, funded: Sequence[str],
              unfunded: Sequence[dict], why: str) -> None:
        """Fix phases funded after slice review `n`, on the review's record
        before they are appended: the ids they are funded for (`funded`,
        for the delta review that follows), and the review's findings they
        were not, which the close-out report receives when the cycle closes
        (`_close_cycle`). Saved with the phases (`_append_fix_phases`): a kill
        between the two would have the review over and nothing funded."""
        rv["funded"] = {"review": n, "ids": list(funded)}
        if unfunded:
            rv["unfunded"] = [u for u in rv.get("unfunded") or []
                              if isinstance(u, dict) and u.get("review") != n]
            rv["unfunded"].append({"review": n, "outcome": outcome,
                                   "findings": list(unfunded), "why": why})

    def _close_cycle(self, rv: dict) -> None:
        """The review cycle over: the findings its reviews left unfunded
        while funding others recorded in the close-out report, and the next
        review opens a cycle of its own."""
        for rec in rv.get("unfunded") or []:
            if isinstance(rec, dict) and isinstance(rec.get("review"), int):
                self._report_unresolved(
                    rec["review"], rec.get("outcome"),
                    rec.get("findings") or [], str(rec.get("why") or ""),
                    self._rule_provenance(rec["review"], None))
        rv.update(unfunded=[], round=0, question=None)
        rv.pop("funded", None)
        self._save_state()

    @staticmethod
    def _rule_provenance(n: int, k: int | None) -> str:
        return (f"witnessed — the driver's review rule, slice review {n}"
                + (f" (round {k} of its cycle)" if k else "")
                + "; the review verdict's findings list in state.json")

    def _report_unresolved(self, n: int, outcome, findings: Sequence[dict],
                           why: str, provenance: str) -> None:
        """The close-out report's record of slice review `n`'s findings the
        slice goes on with unresolved: the rule's sentence (`why`), the
        findings as the reviewer tagged them, the review file."""
        review_path = self.review_dir / f"code_review_r{n}.md"
        listing = "\n".join(
            f"- {f.get('id', '?')} [{f.get('severity', '?')}/"
            f"{f.get('impact', '?')}]"
            + (f" in {f['target']}" if isinstance(f.get("target"), str)
               and f["target"] else "")
            + f": {f.get('summary', '')}"
            for f in findings if isinstance(f, dict))
        self._report(
            "Notable events",
            f"The slice goes on with slice review {n}'s findings unresolved",
            (f"Slice review {n} reported `{outcome}`. {why}"
             + (f"\n\nThe unresolved findings, as the reviewer tagged "
                f"them:\n{listing}" if listing else "")
             + f"\n\nThe full review is {review_path}."),
            consequence=UNRESOLVED_CONSEQUENCE, provenance=provenance)

    def _proceed_ruled(self, rv: dict, n: int, k: int, verdict: dict,
                       call: ReviewCall) -> bool:
        """Where slice review `n` would ask the operator: True, the cycle
        closed with its findings recorded, when a `proceed` ruling for it
        stands in the plan (`_review_ruling`) — the answer the run-slice
        session writes, or one written before the review ran — and False
        otherwise."""
        ruling = self._review_ruling("proceed", n)
        if ruling is None:
            return False
        listed = verdict.get("findings")
        self._report_unresolved(
            n, verdict.get("outcome"),
            listed if isinstance(listed, list) else [],
            f"{call.why} The operator ruled that the slice goes on with the "
            f"findings: `{ruling.text}` under plan.md's `## Driver rulings`.",
            f"witnessed — plan.md's `## Driver rulings`: `{ruling.text}`, "
            f"slice review {n} (round {k} of its cycle)")
        self._close_cycle(rv)
        self.log(f"slice review {n} goes on with its findings, as "
                 f"`{ruling.text}` rules")
        return True

    def _ask_review(self, rv: dict, n: int, k: int, verdict: dict,
                    call: ReviewCall, subject: list[str]) -> None:
        """Stop the run with the operator question slice review `n` calls
        for (exit 4): the rule's sentence and the findings it names, the
        review attached, and the courses — fix once more, go on, stop the
        slice, and after a `critical` take it out of the history. The review
        and its call stay on record (`question`), so the resume acts on the
        answer without reviewing again (`_answer_review_question`). They are
        saved with the bail's own record (`_bail`): a run killed before that
        asked nobody."""
        listed = verdict.get("findings")
        rv["question"] = {
            "review": n, "round": k, "outcome": verdict.get("outcome"),
            "findings": listed if isinstance(listed, list) else [],
            "asked": [str(f.get("id") or "").strip() for f in call.asked],
            "unfunded": list(call.unfunded), "why": call.why,
            "subject": list(subject), "heads": history_rewrite.heads(self)}
        review = self.review_dir / f"code_review_r{n}.md"
        rel = review.relative_to(self.slice_dir).as_posix()
        attached = review.exists()
        named = "".join(f"\n- {f.get('id', '?')}: {f.get('summary', '')}"
                        for f in call.asked)
        self.log(f"slice review {n} goes to the operator: {call.why}")
        raise Bailout(
            "review_question", question=True, details=call.why + named,
            asks=[review_question_ask(
                n, k, call, rel, attached,
                critical=verdict.get("outcome") == "critical")],
            attach=[rel] if attached else [])

    def _rewrite_ruled(self, n: int, asked: dict) -> tuple[str, ...]:
        """The findings of slice review `n` that the operator had taken out of
        the commits that carried them, by the `rewrite` ruling the run-slice
        session wrote; empty with none. The driver's record of the slice's
        commits follows the rewrite first (`history_rewrite.follow`), and the
        close-out report says what was done. A ruling over a history nobody
        rewrote stops the run: what the finding names would go out."""
        ruling = self._review_ruling("rewrite", n)
        if ruling is None:
            return ()
        known = {str(f.get("id") or "").strip(): f
                 for f in asked.get("findings") or () if isinstance(f, dict)}
        was = asked.get("heads") or {}
        done = {root.resolve() for root in history_rewrite.happened(self, was)}
        for fid in ruling.findings:
            if fid not in known:
                raise Bailout("blocked", details=(
                    f"plan.md's `{ruling.text}` names {fid}, which slice review "
                    f"{n} did not find ({_join(sorted(filter(None, known)))}). "
                    "Put the ids right, then resume."))
            where = self._finding_repos(known[fid], asked, was)
            if done.isdisjoint(root.resolve() for root in where):
                raise Bailout("blocked", details=(
                    f"plan.md's `{ruling.text}` says that {fid} of slice review "
                    f"{n} was taken out of the history, and the base of "
                    f"{_join([root.name for root in where])} still holds what "
                    "that review read: a rebase alone changes no commit. Take "
                    "it out of the commit that has it, or take the ruling out "
                    "of the plan, then resume."))
        history_rewrite.follow(self, was)
        ids = _join(list(ruling.findings))
        if not asked.get("told"):       # a kill can fall before the answer ends
            self._report(
                "Notable events",
                f"Slice review {n}'s {ids} was taken out of the history",
                f"The operator ruled it, as `{ruling.text}` under plan.md's "
                "`## Driver rulings` says, and the commits that had it were "
                "rewritten by hand before anything of them was pushed.\n\n"
                f"The review is {self.review_dir / f'code_review_r{n}.md'}.",
                consequence="none — the commits that go out are the rewritten "
                            "ones, gated and checked before the push as any.",
                provenance="witnessed — a base of the slice's no longer holds the "
                           f"commit it stood at when review {n} asked")
            asked["told"] = True
            self._save_state()
        self.log(f"slice review {n}: {ids} taken out of the history, as "
                 f"`{ruling.text}` rules")
        return ruling.findings

    def _finding_repos(self, finding: dict, asked: dict, was: dict
                       ) -> list[Path]:
        """The repos whose history can hold what a review's `finding` names:
        its Target's, and any that the phases under review committed in outside
        their Targets, which no finding can name. Every one where it has no
        Target that resolves."""
        every = [Path(key) for key in was]
        try:
            root = Path(self._resolve_target(str(finding["target"])).git_root)
        except (KeyError, ValueError, Bailout):
            return every
        subject = asked.get("subject") or ()
        outside = {at.root.resolve() for at in slice_commits.made(
            self, subject)}
        ranged, unranged = self._landed()
        homes = [at["root"] for pid, at in ranged if pid in subject]
        for pid in unranged:
            # its range is off the record after a rewrite: its Target's
            if pid in subject:
                with contextlib.suppress(ValueError, Bailout):
                    homes.append(self._resolve_target(str(
                        self.state["phases"][pid].get("target"))).git_root)
        landed = {Path(home).resolve() for home in homes}
        return [at for at in every if at.resolve() == root.resolve()
                or at.resolve() in outside - landed] or every

    def _answer_review_question(self, rv: dict) -> bool:
        """The operator's answer to the review question the run stopped on
        (`_ask_review`), acted on without reviewing again. A `rewrite` ruling
        is looked at first (`_rewrite_ruled`), whatever stands beside it: what
        it names is out of the history, and one that names every finding asked
        about closes the cycle. A `proceed` one closes it with the other
        findings recorded (`_proceed_ruled`): False, the slice goes on. Else the
        answer is one further fix round for the rest: the review file tagged
        with the question, fix phases appended for the findings the question
        named — every finding tagged blocking where it named none — and True:
        the loop runs them, and the cycle's next round reviews them."""
        asked = rv["question"]
        n, k = asked.get("review"), asked.get("round")
        if not isinstance(n, int) or not isinstance(k, int):
            raise Bailout("blocked", details="state.json's review question "
                          "names no review — clear `review.question` and "
                          "resume to review again")
        verdict = {"outcome": asked.get("outcome"),
                   "findings": asked.get("findings")}
        call = ReviewCall("ask", unfunded=tuple(asked.get("unfunded") or ()),
                          why=str(asked.get("why") or ""))
        funded = tuple(i for i in asked.get("asked") or () if i)
        taken = self._rewrite_ruled(n, asked)
        if taken:
            funded = tuple(i for i in funded if i not in taken)
            verdict["findings"] = [
                f for f in verdict["findings"] or () if not isinstance(f, dict)
                or str(f.get("id") or "").strip() not in taken]
        if verdict["findings"] and self._proceed_ruled(rv, n, k, verdict, call):
            return False
        if taken and not funded:
            self._close_cycle(rv)
            return False
        fix_call = ReviewCall("fix", funded=funded)
        subject = [pid for pid in asked.get("subject") or ()
                   if pid in self.state["phases"]]
        routes, unroutable = self._route(verdict, fix_call, subject)
        broadcast: list[str] = []
        if unroutable:
            broadcast = [i for i in unroutable if not i.startswith("(")]
            for target in self._subject_targets(subject):
                routes.setdefault(target, [])
        self._fund(rv, n, verdict["outcome"], funded, call.unfunded, (
            f"The operator funded one further fix round after slice review "
            f"{n} for {_join(list(funded))} alone, and these findings do not "
            f"clear the bar: {REVIEW_BAR}.") if funded else "")
        review_path = self.review_dir / f"code_review_r{n}.md"
        if review_path.exists():
            review_path.write_text(review_path.read_text()
                                   + REVIEW_QUESTION_TAG.format(
                                       review=n, why=call.why))
        rv["question"] = None
        self.log(f"the operator funded one further fix round after slice "
                 f"review {n}; appending its fix phases")
        # the review after them opens with the resume's own why — it
        # follows the operator's answer — not the findings'
        self._append_fix_phases(rv, n, k, routes, broadcast)
        return True

    # -- the full test run ----------------------------------------------------
    # Slice 152 reached the end of its phases with a manual known-red ("owed to
    # the doc phase"), the test phase pushed to confirm, and CI failed a build
    # the tree could never pass. The run makes the tree's whole gate state a
    # driver-run fact BEFORE the slice review and the push, so a red is routed
    # (red_run.py) where it costs nothing, never at push time. Once it is green
    # it stands for the run: what is written after it has the gate of its own
    # phase, and only origin's commits, taken in since, have it run again
    # before the push.

    def _sweep_targets(self) -> list[Path]:
        """The repos the full test run covers: every repo in the run's
        `bases` record (spec repo excluded — nothing deploys from it) that
        carries a kc manifest. A repo without one has no deterministic
        gates to run."""
        return [root for root, _ in self._touched_roots()
                if (root / ".kubecoder" / "project.yaml").is_file()]

    def _ensure_gate_sweep(self) -> dict:
        """The full test run on record, made where one is owed
        (`_full_run_owed`). Interrupted in the middle of one there is simply
        no record yet; the next call makes it."""
        if not self._full_run_owed():
            return self.state["gate_sweep"]
        targets = self._sweep_targets()
        return self._run_gate_sweep(targets, self._sweep_heads(targets),
                                    only=self._owed_again_in())

    def _owed_again_in(self) -> set[str] | None:
        """The repos a full test run that holds a red is made again in, None
        for every one. One made for origin's commits ran in the repos they
        came into alone (`_full_run_for_push`), and so does the run after its
        red is seen to: there, in a repo origin has come into since, and in
        any whose own rows are red. One made for a red the wrap-up's gate met
        (`_owe_full_run`) runs in that red's repo and in each that moved since
        the run before it, the only ones it could tell anything new of. The
        others' rows stand as they did."""
        sweep = self.state.get("gate_sweep") or {}
        if self._unruled_waivers(sweep):
            return None
        if reds := sweep.get("red_since"):
            again = {red["repo"] for red in reds} | set(
                self._moved_since_sweep(
                    self._sweep_heads(self._sweep_targets())))
        elif "since" in sweep:
            again = {repo for repo in sweep["commits"]
                     if str(Path(repo).resolve()) not in sweep["since"]}
        else:
            return None
        return (again | set(sweep.get("origin_since") or ())
                | {red_run.home(row) for row in self._sweep_reds(sweep)})

    def _moved_since_sweep(self, heads: dict[str, str]) -> list[str]:
        """The repos of `heads` that stood elsewhere as the full test run on
        record was made, one it never swept among them."""
        sweep = self.state.get("gate_sweep") or {}
        was = sweep.get("heads") or sweep.get("commits") or {}
        return [repo for repo, sha in heads.items() if was.get(repo) != sha]

    def _full_run_owed(self) -> bool:
        """Whether the full test run has to be made: none is on record, or a
        waiver it took was withdrawn, or it holds a red (`_sweep_reds`) and
        something was done about it — a swept repo's HEAD moved since it was
        made (`heads`: a repo it kept the rows of had moved before), but for
        another session's commit in a shared repo that has no red of it, or a red
        phase it had appended merged, which may have changed nothing. A run
        that holds no red stands, whatever moved since (tail redesign §2.2):
        re-running it for every commit had the suites run whole some five
        times a slice. One in which nothing ran is no green run and stands for
        nothing: it is made again once a HEAD moved, in case something runs
        now. And one is made again for a red the wrap-up's gate met once a
        base had moved since it (`_owe_full_run`)."""
        sweep = self.state.get("gate_sweep")
        if not sweep or self._unruled_waivers(sweep) \
                or sweep.get("red_since"):
            return True
        reds = {repo for row in self._sweep_reds(sweep)
                for repo in (row["repo"], red_run.home(row))}
        if not reds and sweep.get("outcome") != "nothing_ran":
            return False
        moved = self._moved_since_sweep(self._sweep_heads(
            self._sweep_targets()))
        return red_run.spent(self.state, sweep["run"]) or any(
            repo in reds or not reds or not self._is_shared(Path(repo))
            for repo in moved)

    def _sweep_reds(self, sweep: dict) -> list[dict]:
        """The rows of a full test run still red as the plan's rulings and the
        noted reds leave them now (`_ruled_rows`)."""
        rows = sweep.get("results") or []
        return [row for row, (outcome, _) in zip(
                    rows, self._ruled_rows(rows, sweep.get("commits")),
                    strict=True) if outcome == "red"]

    def _note_origin(self, root: Path) -> bool:
        """Origin's commits about to be taken into the base of `root`, on the
        full test run's record (`origin_since`): that run did not have them,
        so it is made again before the push (`_full_run_for_push`). So it is
        for a repo the run never swept, which a later phase was the first to
        touch. On disk before the base moves, since a stop between the two
        would lose it and send origin's commits out untested; a base git then
        did not move is taken off (`_forget_origin`). True where this put it
        there."""
        sweep = self.state.get("gate_sweep")
        if not sweep:
            return False
        here = Path(root).resolve()
        repo = next((str(touched) for touched, _ in self._touched_roots()
                     if Path(touched).resolve() == here), None)
        if repo is None or repo in sweep.get("origin_since", ()):
            return False
        sweep.setdefault("origin_since", []).append(repo)
        self._save_state()
        return True

    def _note_origin_come(self, root: Path, base: str) -> None:
        """Origin's commits that the base of `root` holds, that the full test
        run did not have and that nobody of this run put there, on that run's
        record (`_note_origin`): somebody brought the base onto a moved origin
        by hand, an operator over a stop or a session that delivers. What
        origin has of the base is the slice's own by the driver's pushes, by
        what the driver saw unpushed there (`delivery.note`), by what was pushed
        out of this checkout and by what its phases and sessions reported
        (slice_commits.py), and anything else is origin's.

        Not in a repo that sessions share, where other sessions' commits come
        and go the whole time: the gate takes what changed there."""
        ran_on = ((self.state.get("gate_sweep") or {}).get("commits")
                  or {}).get(str(root))
        if not ran_on or self._is_shared(root):
            return
        fork = self.git("merge-base", f"refs/remotes/origin/{base}", base,
                        root=root, check=False)
        if not fork or self.git_ok("merge-base", "--is-ancestor", fork, ran_on,
                                   root=root):
            return
        seen = [sha for sha in (ran_on, *delivery.seen(self, root))
                if self.git_ok("cat-file", "-e", f"{sha}^{{commit}}",
                               root=root)]
        came = set(self.git("rev-list", "--no-merges", fork, "--not", *seen,
                            root=root).split()) \
            - slice_commits.sent(self, root, base)
        came -= slice_commits.mine(self, root, came)
        if came and self._note_origin(root):
            self.log(f"[origin] {base} in {root.name} holds {len(came)} "
                     f"commit(s) of origin/{base}'s that the full test run did "
                     "not have and the driver did not take in: it is made "
                     "again there before the push")

    def _forget_origin(self, root: Path) -> None:
        """`root` off the record `_note_origin` just put it on."""
        sweep = self.state["gate_sweep"]
        since = [repo for repo in sweep.pop("origin_since")
                 if Path(repo).resolve() != Path(root).resolve()]
        if since:
            sweep["origin_since"] = since
        self._save_state()

    def _resweep_why(self, heads: dict) -> str | None:
        """The loop's own words for a sweep run again that no red says why of:
        what the wrap-up's gate met red since the recorded sweep, the repos
        origin was taken in, those that moved, or the waiver withdrawn since
        it. None with no sweep on record."""
        prev = self.state.get("gate_sweep")
        if not prev:
            return None
        if reds := prev.get("red_since"):
            names = [f"{name} {verb}" for name, verb in
                     map(self._base_red_name, reds)]
            return (f"The wrap-up's gate met {_join(names)} red without the "
                    "wrap-up's commits, on bases full test run "
                    f"{prev.get('run')} never ran on")
        if took := prev.get("origin_since"):
            return ("Origin was taken in "
                    f"{', '.join(Path(repo).name for repo in took)} since "
                    f"full test run {prev.get('run')}")
        moved = [Path(repo).name for repo in self._moved_since_sweep(heads)]
        if moved:
            return (f"The tree moved in {', '.join(moved)} since full test run "
                    f"{prev.get('run')}")
        return f"A gate ruling full test run {prev.get('run')} waived was withdrawn"

    @staticmethod
    def _sweep_label(n: int) -> str:
        """Sweep `n`'s step as Pilot shows it."""
        return run_tail.label("sweep", n)

    def _sweep_heads(self, targets: list[Path]) -> dict[str, str]:
        """Each sweep target's HEAD, keyed as a sweep record's `commits`
        keys it, and that of each repo that holds the files of a component one
        of them lists (`_held_elsewhere`): its commits move that component's
        suites, manifest of its own or not."""
        repos = [str(root) for root in targets]
        repos += [repo for root in targets
                  for repo in self._held_elsewhere(root).values() if repo]
        return {repo: self.git("rev-parse", "HEAD", root=Path(repo))
                for repo in dict.fromkeys(repos)}

    def _run_in(self, targets: Sequence[Path], only: Collection[str] | None
                ) -> list[tuple[Path, set[str] | None]]:
        """What a full test run, or a gate, runs of `targets` where it is made
        for the repos in `only` alone (None: for every one): each repo with
        those of its components that run, None for all of them. A component
        runs with the repo that holds its files (`_held_elsewhere`), so one of
        a repo that is not in `only` may run by itself."""
        out: list[tuple[Path, set[str] | None]] = []
        for root in targets:
            if only is None or str(root) in only:
                out.append((root, None))
            else:
                out.append((root, {
                    name for name, repo in self._held_elsewhere(root).items()
                    if repo in only}))
        return out

    def _unruled_waivers(self, sweep: dict) -> bool:
        """Whether the record holds a WAIVED row no gate ruling covers any
        more — the operator withdrew it, so that suite is owed a run."""
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        return any(sweep_row_outcome(row) == "waived"
                   and self._covering(gates, row["repo"],
                                      row["component"]) is None
                   for row in sweep.get("results", []))

    def _run_gate_sweep(self, targets: list[Path], heads: dict,
                        only: set[str] | None = None) -> dict:
        """The sweep, run: its record set as `gate_sweep`, and kept whole in
        the run records as `sweeps/r<run>.json`.

        Given `only`, it runs in those repos alone, and every other repo keeps
        what the record before it says: its rows, the commit they were run on,
        and the run they are of (`since`), `heads` then saying where every
        repo stood as it was made. That is a run made again for
        origin's commits, which came into those repos, or for a red of the
        wrap-up's gate (`_owed_again_in`). A component whose files one of those
        repos holds runs too, whichever repo lists it, and by itself where that
        one is not among them (`_run_in`). Its rows say so as `held`, the repo
        that holds them, which `commits` has as well. What another repo's
        commits do to a suite is not told apart by any green here: one on the
        same tree stands whatever its siblings hold (`_earlier_green`)."""
        n = self.state["sweep_runs"] = self.state.get("sweep_runs", 0) + 1
        self._save_state()
        started = loop_basics._now_iso()
        self._progress_start("sweep", n, self._sweep_label(n),
                             track="check", why=self._resweep_why(heads))
        out_dir = self.slice_dir / "sweeps" / f"r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.announce(f"full test run r{n} (lint+build+test, "
                      f"{len(targets)} repo(s))")
        t0 = time.monotonic()
        results = []
        trees: dict[str, str] = {}
        fresh: set[str | None] = set()
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        prev = self.state.get("gate_sweep") or {}
        since: dict[str, int] = {}
        commits: dict[str, str] = {}

        def stands(key: str) -> None:
            """The repo `key` as the record before this one has it."""
            commits[key] = prev["commits"][key]
            resolved = str(Path(key).resolve())
            if tree := (prev.get("trees") or {}).get(resolved):
                trees[resolved] = tree
            since[resolved] = (prev.get("since") or {}).get(
                resolved, prev["run"])

        for root, within in self._run_in(targets, only):
            key = str(root)
            away = self._held_elsewhere(root)
            if within is None:
                commits[key] = heads[key]
            else:
                if key not in (prev.get("commits") or {}):
                    continue    # its first gate is Delivery's
                results += [row for row in prev["results"]
                            if row["repo"] == key
                            and row["component"] not in within]
                stands(key)
                if not within:
                    continue
            # Read every root's manifest here, the invoking repo included:
            # a phase may have registered a component since the run started,
            # and a sweep that skipped it would leave it untested (#746).
            components = kc_environment.load_project_dirs(root)
            # A command a green of this run stands for is not run again
            # (AIWF-142): in the sweep after a red's fix, above all.
            tree = self._tree_now(root)
            if tree and within is None:
                trees[str(Path(root).resolve())] = tree
            ran: list[tuple[list[str], str, str]] = []
            for component, component_dir in components.items():
                if within is not None and component not in within:
                    continue
                for verb in SWEEP_VERBS:
                    ruling = (self._covering(gates, root, component)
                              if verb == "test" else None)
                    argv = ["kc", "project", verb, "--project", component]
                    found = (self._earlier_green(root, argv, tree)
                             if ruling is None else None)
                    if ruling is not None:
                        row = self._waived_row(root, component, ruling)
                    elif found is not None:
                        row = self._reused_sweep_row(root, component, verb,
                                                     found)
                    else:
                        row = self._run_sweep_cmd(root, component, verb,
                                                  out_dir, component_dir)
                        ran.append((argv, sweep_row_outcome(row),
                                    row.get("log")))
                    if component in away:
                        row["held"] = away[component]
                        fresh.add(away[component])
                    results.append(row)
            self._note_greens(root, tree, ran, f"sweep r{n}")
        # A repo that is swept through another's component alone has the
        # commit those rows ran on, now or in the run they are kept from.
        for repo in dict.fromkeys(row["held"] for row in results
                                  if row.get("held")):
            if repo in fresh:
                commits.setdefault(repo, heads[repo])
            elif repo not in commits and repo in (prev.get("commits") or {}):
                stands(repo)
        duration_s = int(time.monotonic() - t0)
        # Red only on a red row: a row that ran nothing is not a failure,
        # and a sweep in which nothing ran at all proved nothing — it is not
        # green either.
        outcomes = [sweep_row_outcome(r) for r in results]
        outcome = ("red" if "red" in outcomes
                   else "green" if "green" in outcomes else "nothing_ran")
        # Green here, what the wrap-up's gate met red had no work of the
        # slice's behind it; red here, the row's own road says whose it is.
        for red in (self.state.get("gate_sweep") or {}).get("red_since") or ():
            key = (red["repo"], *gate_cmd_key(red["cmd"].split()))
            for row, o in zip(results, outcomes, strict=True):
                if (row["repo"], row["component"], row["verb"]) == key \
                        and o == "green":
                    self._report_base_red(red, after=(n, row.get("reused")))
        self.state["gate_sweep"] = {
            "run": n, "commits": commits, "outcome": outcome,
            "green": outcome == "green", "ran_at": loop_basics._now_iso(),
            "trees": trees, "results": results,
            **({"since": since, "heads": heads} if only is not None else {}),
        }
        for row in results:
            if str(Path(row["repo"]).resolve()) not in since:
                self._note_selection_red(n, row)
        for row in self.state.get("test_origin") or ():
            if row.get("sweep", 0) is None \
                    and heads.get(row["repo"]) == row["head"]:
                row["sweep"] = n
        self._run_records().write(f"sweeps/r{n}.json",
                                  self.state["gate_sweep"])
        reds = [self._red_name(r)
                for r, o in zip(results, outcomes, strict=True) if o == "red"]
        empty = outcomes.count("nothing_ran")
        waived = outcomes.count("waived")
        unrunnable = outcomes.count("unrunnable")
        summary = "; ".join(reds) or (
            f"{len(results)} command(s)"
            + (f", {empty} of them ran nothing" if empty else ""))
        if waived:
            summary += f" ({waived} waived by ruling)"
        if unrunnable:
            summary += f" ({unrunnable} unrunnable — tool missing)"
        reused = {f"{Path(r['repo']).name}/{r['component']} {r['verb']}":
                  r["reused"] for r in results if r.get("reused")}
        if reused:
            summary += f" ({len(reused)} reused from an earlier run)"
        self._record(None, "sweep", n, outcome, summary, None, duration_s,
                     extra={"reused": reused} if reused else None,
                     started_at=started)
        self._debrief("sweep", None, n, duration_s,
                      passed={"green": True, "red": False}.get(outcome))
        self._progress_done(pilot_steps.step_code("sweep", n))
        self.announce(f"full test run r{n} → "
                      + ("RED (" + ", ".join(reds) + ")" if reds
                         else GATE_OUTCOME_LABELS[outcome].lower())
                      + f" ({duration_s}s)")
        return self.state["gate_sweep"]

    def _note_selection_red(self, n: int, row: dict) -> None:
        """A red `test` row of sweep `n`, in a repo whose phase gates select
        (AIWF-318), logged and kept in the state's `selection_reds`, which
        no later sweep replaces: `sweep`, `repo`, `cmd`, the `tests` it listed
        (null where it left no list), the `gates` of this run that ran that
        suite over a selection, empty where none did, and its `rerun`'s
        outcome, which tells a flake; `fixer` joins them where a test-fixer
        took it (`_fix_sweep_red`). It is what the choice to select is
        judged by: how often a red the phase gates did not run shows first
        here. A row a container's kill cut short is no such red."""
        root = Path(row["repo"])
        if row["verb"] != "test" or sweep_row_outcome(row) != "red" \
                or row.get("killed") or not self._gate_selects(root):
            return
        argv = component_gate_argv(row["component"])
        cmds = {" ".join(argv), " ".join(REPO_GATE_ARGV)}
        repo = str(root.resolve())
        gates = [f"P{h.get('phase')} gate r{h.get('round')}"
                 for h in self.state.get("history") or ()
                 if h.get("role") == "gate"
                 and (over := h.get("selection") or {}).get("repo") == repo
                 and cmds & set(over.get("cmds") or ())]
        tests = read_failed_tests(
            failed_tests_path(Path(row["log"]), row["component"]))
        self.state.setdefault("selection_reds", []).append({
            "sweep": n, "repo": row["repo"], "cmd": " ".join(argv),
            "tests": tests, "gates": gates,
            "rerun": (row.get("rerun") or {}).get("outcome")})
        self.log(f"[full test run] {root.name}/{row['component']} test went red "
                 + ("after phase gates over a selection of it "
                    f"({', '.join(gates)})" if gates
                    else "and no phase gate ran a selection of it")
                 + ": " + (_ticked(tests) if tests else "it listed no tests"))

    def _reused_sweep_row(self, root: Path, component: str, verb: str,
                          found: dict) -> dict:
        """A sweep row an earlier green of this run stands for
        (`_earlier_green`, AIWF-142): not run — its outcome and log those of
        the run it names in `reused`."""
        self.log(f"[full test run] {Path(root).name}/{component} {verb} → not run: "
                 f"{self._earlier_said(found)}")
        return {"repo": str(root), "component": component, "verb": verb,
                "outcome": found["outcome"],
                "green": found["outcome"] == "green", "log": found["log"],
                "duration_s": 0, "reused": found["run"]}

    def _waived_row(self, root: Path, component: str,
                    ruling: Ruling) -> dict:
        """A sweep `test` row a gate ruling covers: not run, recorded with
        the substitute the ruling names — neither green nor red."""
        self.log(f"[full test run] {root.name}/{component} test → WAIVED by plan.md's "
                 f"`## Driver rulings` (substitute: {ruling.substitute_text})")
        self._report_ruling(ruling, "sweep")
        return {"repo": str(root), "component": component, "verb": "test",
                "outcome": "waived", "green": False,
                "substitute": ruling.substitute, "why": ruling.why,
                "log": None, "duration_s": 0}

    def _run_sweep_cmd(self, root: Path, component: str, verb: str,
                       out_dir: Path, component_dir: Path | None = None
                       ) -> dict:
        """One sweep command, per component so a red in one suite never
        hides a red in the next (the kc verbs are fail-fast across their
        selection). A component with no statement for the verb makes a
        `nothing_ran` row — neither green nor red. So does a red that is
        only cexec's missing-tool line: an `unrunnable` row, the tool on it,
        proving nothing and asking no session to fix it (the tool check at
        startup names it to the operator; this is a repo that slipped past
        it, or a call a script makes). `green` stays on the row beside
        `outcome`, true for a green row only.

        A `test` row also keeps what its suite left, as `artifacts`
        (`_keep_test_artifacts`, AIWF-94), and a red one re-runs once, as
        `rerun` (`_rerun_sweep_test`); lint and build are deterministic and
        do neither. A `test` row's `test_counts` is what its log counted
        (`_test_counts`, D7), where it counted any. It runs with
        FAILED_TESTS_ENV and nothing else of a phase gate's: the whole suite,
        listing its reds, which are what its re-run runs (AIWF-314) and, in a
        repo whose phase gates select, what goes on record
        (`_note_selection_red`, AIWF-318).
        `component_dir` is the component's directory as kc lists it — where
        the suite's own files are looked for first.

        A red row whose command a container's kill cut short — a service kc
        says was OOM-killed since the command began, a tool container its
        output says cexec lost (`killed_containers`, AIWF-259) — stays red
        and names the kills as `killed`, and re-runs nothing: the same tree
        meets the same memory limit. Its files are kept as any red row's."""
        argv = ["kc", "project", verb, "--project", component]
        log_path = out_dir / f"{root.name}_{component}_{verb}.log"
        snapshot = (self._results_snapshot(root, component_dir)
                    if verb == "test" else None)
        t0 = time.monotonic()
        began = datetime.now(UTC)
        try:
            outcome, tool = self._sweep_exec(argv, root, log_path,
                                             failed_tests_env(argv, log_path))
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout",
                details=f"`{' '.join(argv)}` in {root} exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        duration_s = int(time.monotonic() - t0)
        name = f"{root.name}/{component} {verb}"
        killed = (self._sweep_killed(name, began, log_path)
                  if outcome == "red" else [])
        self.log(f"[full test run] {name} → "
                 + (f"{killed_label(killed)} ({duration_s}s) — no re-run: the "
                    "same tree meets the same memory limit" if killed else
                    f"{GATE_OUTCOME_LABELS[outcome]} ({duration_s}s)")
                 + (f" — cexec tool `{tool}` is not in this environment"
                    if tool else ""))
        row = {"repo": str(root), "component": component, "verb": verb,
               "outcome": outcome, "green": outcome == "green",
               "log": str(log_path), "duration_s": duration_s}
        if tool is not None:
            row["tool"] = tool
        if killed:
            row["killed"] = killed
        if verb == "test" and (counts := _test_counts(
                log_path, component=component, repo=root.name)):
            row["test_counts"] = counts
        if snapshot is None:
            return row
        row["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir,
            red=outcome == "red")
        if outcome == "red" and not killed:
            listed = self._rerun_sweep_listed(
                argv, root, component, component_dir, out_dir, log_path)
            row["rerun"] = (
                listed if listed and listed["outcome"] == "red" else
                self._rerun_sweep_test(argv, root, component, component_dir,
                                       out_dir, log_path, listed))
        return row

    def _sweep_killed(self, name: str, since: datetime,
                      log_path: Path) -> list[dict]:
        """The containers whose kill cut short the red sweep command `name`,
        begun at `since`, its output in `log_path` (`killed_containers`,
        AIWF-259): `{name, kind, memoryLimit}` each, as its row keeps them.
        kc not answering is a warning, and only the log is read."""
        kills = killed_containers(
            since, log_path,
            warn=lambda why: self.log(
                f"warning: [full test run] {name}'s red not checked for a service "
                f"killed for memory — {why}"))
        return [{"name": k["name"], "kind": k["kind"],
                 "memoryLimit": k.get("memoryLimit")} for k in kills]

    def _sweep_exec(self, argv: list[str], root: Path, log_path: Path,
                    env: dict[str, str] | None = None
                    ) -> tuple[str, str | None]:
        """One sweep command's outcome and, for an `unrunnable` one, the
        missing tool — its output into `log_path`, `env` over the driver's
        own. A timeout propagates: the first run bails on it, a re-run
        records it."""
        with open(log_path, "w") as log_file:
            returncode = self._gate_exec(argv, root, log_file, env)
        # rc 2 is kc's usage error — the component name came from kc's own
        # project list, so that is a driver bug, not a red suite.
        if returncode == 2:
            raise Bailout(
                "protocol_failure",
                details=f"`{' '.join(argv)}` in {root} rejected its "
                        f"arguments (output in {log_path})")
        outcome = kc_outcome(returncode)
        tool = unavailable_tool(log_path) if outcome == "red" else None
        return ("unrunnable" if tool is not None else outcome), tool

    def _rerun_sweep_test(self, argv: list[str], root: Path, component: str,
                          component_dir: Path | None, out_dir: Path,
                          red_log: Path, listed: dict | None = None) -> dict:
        """A red sweep `test` row's re-run of the whole component (AIWF-94),
        where its failing tests alone reproduced nothing
        (`_rerun_sweep_listed`): the same command again, as it first ran.
        Its outcome marks the row (`rerun_mark`); the row stays red whatever
        it is, since a flake can be a real bug. The tests it listed as red
        are its `reds`, null where a run that came to no green or red or a
        project that lists none left no list. A suite can go red again on
        another test, so they are held against the first run's
        (`suite_runs`): those in `tests`, or, where no list ran alone, the
        ones the run logged in `red_log` left, as `first`.

        `listed` is the run of those tests in which none went red again,
        which the record keeps beside its own: the `list`, the `tests`, and
        as `alone` that run's `log` and `duration_s`. Such a run is never the
        row's re-run: the red may show only with the other tests beside it,
        and a flake settled on it could leave a tree on which the suite never
        went green.

        A re-run that times out records that as its outcome and bails
        nothing — the first run's red already stands; its rc 2 is the
        driver bug it always is."""
        log_path = out_dir / f"{root.name}_{component}_test_rerun.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0 = time.monotonic()
        tool = None
        try:
            outcome, tool = self._sweep_exec(argv, root, log_path,
                                             failed_tests_env(argv, log_path))
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        duration_s = int(time.monotonic() - t0)
        first, reds = (read_failed_tests(failed_tests_path(log, component))
                       for log in (red_log, log_path))
        if outcome not in ("green", "red"):
            reds = None
        rerun = {"outcome": outcome, "log": str(log_path),
                 "duration_s": duration_s, "reds": reds}
        if tool is not None:
            rerun["tool"] = tool
        if listed:
            rerun.update(list=listed["list"], tests=listed["tests"],
                         alone={"log": listed["log"],
                                "duration_s": listed["duration_s"]})
        elif first is not None and reds is not None:
            rerun["first"] = first
        self.log(f"[full test run] {root.name}/{component} test → RED "
                 f"({rerun_mark({'rerun': rerun})}) after its re-run "
                 f"({duration_s}s)"
                 + (f" — cexec tool `{tool}` is not in this environment"
                    if tool else ""))
        rerun["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir,
            red=outcome == "red", suffix="_rerun")
        return rerun

    def _rerun_sweep_listed(self, argv: list[str], root: Path, component: str,
                            component_dir: Path | None, out_dir: Path,
                            red_log: Path) -> dict | None:
        """A red sweep `test` row's failing tests run alone (AIWF-314), where
        the run logged in `red_log` listed them: the same command on the same
        tree, given that list (`red_tests`), read as the red gate's is
        (`rerun_reds`). None where that says nothing: no list, an empty one,
        one over RERUN_TESTS_CAP, or a run of it that measured nothing, a
        container's kill among the reasons. Each is logged but the missing
        list, which is a project that reads no variable of the driver's.

        Its `outcome` is `red` where one of the tests at least went red
        again, whatever the command came to. That is the row's re-run, and
        the whole suite does not run again: 14 whole re-runs took PilotApp
        121 minutes. It is `green` where none did, and then, as where it is
        None, the whole suite's re-run is the row's (`_rerun_sweep_test`).
        Beside that one's keys it has the `list` it ran, and in `tests` each
        `test` of it with its outcome on the `tree`; then, where a test went
        red again, what the commit before the slice says of them
        (`_place_sweep_red`), and where none did, each `placed` `suite_only`,
        with no run there. It is no green of the command, whose row is
        red."""
        cmd = " ".join(argv)
        name = f"{root.name}/{component} test"
        path, names, why = red_tests(cmd, red_log, "the full test run")
        if why:
            if path is not None and path.is_file():
                self.log(f"[full test run] {name}: its whole suite runs again: {why}")
            return None
        log_path = out_dir / f"{root.name}_{component}_test_rerun_tree.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0, began = time.monotonic(), datetime.now(UTC)
        try:
            outcome, _ = self._sweep_exec(
                argv, root, log_path, failed_tests_env(argv, log_path, path))
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        duration_s = int(time.monotonic() - t0)
        if outcome == "red" and self._sweep_killed(name, began, log_path):
            outcome = "oom_killed"
        reds, why = rerun_reds(cmd, outcome, log_path, names)
        if reds is None:
            self.log(f"[full test run] {name}: its whole suite runs again: its "
                     f"failing tests alone {why} ({duration_s}s, {log_path})")
            return None
        rerun = {"outcome": "red" if reds else "green", "log": str(log_path),
                 "duration_s": duration_s, "list": str(path),
                 "tests": [{"test": test,
                            "tree": "red" if test in reds else "green"}
                           for test in names]}
        if not reds:
            for test in rerun["tests"]:
                test["placed"] = placed_test(False, False)
            self.log(f"[full test run] {name}: its whole suite runs again: none of "
                     f"its {len(names)} failing tests red again alone "
                     f"({duration_s}s, {log_path})")
            return rerun
        rerun["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir, red=True,
            suffix="_rerun_tree")
        self._place_sweep_red(argv, root, component, out_dir, rerun)
        self.log(f"[full test run] {name} → RED ({rerun_mark({'rerun': rerun})}) "
                 f"after its re-run ({duration_s}s)")
        return rerun

    def _place_sweep_red(self, argv: list[str], root: Path, component: str,
                         out_dir: Path, rerun: dict) -> None:
        """Where the failing tests of a red sweep row belong, `rerun` its
        re-run on them alone in which one at least went red again: the same
        list run on the commit before the slice (`_slice_start`), in a
        worktree of its own, as a red gate's is on the merge base
        (`_base_run`). Each of its `tests` gets its outcome there as `base`
        and, by the two, its `placed` (`placed_test`; `phase` is the slice's
        work), and `rerun` a `base`: that commit's `sha`, the run's `log` and
        its `duration_s`, the worktree's setup in it. None of them where no
        landing in the repo is on record, or that run measured nothing: what
        the tree said stands. Nor for a component whose files another repo
        holds: a worktree of this one has none of them."""
        start = self._slice_start(root)
        if start is None or component in self._held_elsewhere(root):
            return
        cmd = " ".join(argv)
        log_path = out_dir / f"{root.name}_{component}_test_rerun_base.log"
        t0 = time.monotonic()
        outcomes = self._base_run(
            None, ResolvedTarget(component, "project", root, argv, root),
            start, [cmd], log_path, {cmd: Path(rerun["list"])})
        reds, why = rerun_reds(cmd, outcomes.get(cmd), log_path,
                               [t["test"] for t in rerun["tests"]])
        if reds is None:
            self.log(f"[full test run] {root.name}/{component} test: its red not "
                     "placed: its failing tests alone on the commit before "
                     f"the slice {why} ({log_path})")
            return
        for test in rerun["tests"]:
            on_base = test["test"] in reds
            test["base"] = "red" if on_base else "green"
            test["placed"] = placed_test(test["tree"] == "red", on_base)
        rerun["base"] = {"sha": start, "log": str(log_path),
                         "duration_s": int(time.monotonic() - t0)}

    def _place_red_whole(self, n: int | str, row: dict) -> None:
        """A red `test` row of sweep `n` that reproduced and that neither the
        test-fixer nor the run of its failing tests alone placed
        (`red_run.course`), as in a project whose tests list no names: its
        suite run whole, once, on the commit before the slice, and held
        against the tree's two runs as a red gate's is (`red_on_base`). Its
        `rerun` gets a `whole_base`: that commit's `sha`, the run's `outcome`,
        `log` and `duration_s`, kept where the run measured nothing too, so
        that a resume does not make it again. Nothing where no landing in the
        repo is on record, or for a row whose files another repo holds."""
        root, component = Path(row["repo"]), row["component"]
        start = self._slice_start(root)
        if start is None or "held" in row:
            return
        argv = component_gate_argv(component)
        cmd = " ".join(argv)
        logs = [Path(row["log"]), Path(row["rerun"]["log"])]
        tree = tree_run(cmd, logs, [
            _test_counts(log, component=component, repo=root.name) or []
            for log in logs], tests_named(logs[0]))
        log_path = logs[0].with_name(f"{root.name}_{component}_test_base.log")
        full = isinstance(n, int)
        if full:
            self._progress_start("sweep", n, self._sweep_label(n))
        self.log(f"[full test run] {root.name}/{component} test: nobody placed its "
                 "red, so the whole suite runs on the commit before the slice")
        t0 = time.monotonic()
        outcomes = self._base_run(
            None, ResolvedTarget(component, "project", root, argv, root),
            start, [cmd], log_path, tree={cmd: tree})
        row["rerun"]["whole_base"] = {
            "sha": start, "outcome": outcomes[cmd], "log": str(log_path),
            "duration_s": int(time.monotonic() - t0)}
        self._save_state()
        if full:
            self._run_records().write(f"sweeps/r{n}.json",
                                      self.state["gate_sweep"])
            self._progress_done()

    def _build_rows(self, root: Path, commit: str, follow: dict,
                    of: str) -> list[dict]:
        """A red build of `root`, which stands at `commit`, as the rows its
        red is routed by (red_run.py), `follow` the project's command that
        followed it and `of` their `delivery`. The tests that command listed
        run alone here, by each component's `kc project test` in turn, since a
        suite skips a test it does not have; each component with one red again
        is a row, those tests placed on the commit before the slice as a
        sweep's are (`_place_sweep_red`). One a gate ruling waives is not run.

        Where none goes red here there is one row, of no component: its
        `rerun` is green where the runs counted as many passes as the build
        listed tests, so that each ran and passed, and `build` says `why` it
        says nothing where they did not: no list, one over RERUN_TESTS_CAP, no
        component that has the tests, a run that skipped one or measured
        nothing, or more passes than tests, as where a suite repeats one, by
        which nobody can say that each had its turn. A
        component that is green and left no list ran its suite whole, as one
        that reads neither variable does, which is no reason either way."""
        log, out_dir = Path(follow["log"]), Path(follow["dir"])
        path = failed_tests_path(log, None)
        names = read_failed_tests(path) or []
        why = (f"it left no list of them in {FAILED_TESTS_ENV}" if not names
               else f"it listed {len(names)}, over the {RERUN_TESTS_CAP} the "
                    "driver runs alone" if len(names) > RERUN_TESTS_CAP
               else "the repo has no kc manifest, so no `kc project test`"
               if not (root / ".kubecoder" / "project.yaml").is_file()
               else None)

        def made(component: str | None, why: str | None = None,
                 rerun: dict | None = None) -> dict:
            return {"repo": str(root), "component": component, "verb": "test",
                    "outcome": "red", "green": False, "log": str(log),
                    "duration_s": 0, "delivery": of,
                    "build": {"commit": commit[:12], "dir": str(out_dir),
                              "tests": names, "why": why},
                    **({"held": away[component]} if component in away else {}),
                    **({"rerun": rerun} if rerun else {})}

        away = self._held_elsewhere(root)
        if why:
            return [made(None, why)]
        rows, passed, ran, whys = [], None, 0, []
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        for component, component_dir in kc_environment.load_project_dirs(root).items():
            name = f"{root.name}/{component} test"
            if self._covering(gates, root, component) is not None:
                self.log(f"[delivery] {name}: waived by plan.md's `## Driver "
                         "rulings`, so the build's failing tests do not run "
                         "there")
                whys.append(f"{component}'s tests are waived by the plan")
                continue
            argv = component_gate_argv(component)
            run_log = out_dir / f"{root.name}_{component}_test.log"
            snapshot = self._results_snapshot(root, component_dir)
            t0, began = time.monotonic(), datetime.now(UTC)
            try:
                outcome, _ = self._sweep_exec(
                    argv, root, run_log, failed_tests_env(argv, run_log, path))
            except subprocess.TimeoutExpired:
                outcome = "timeout"
            if outcome == "nothing_ran":
                continue
            if outcome == "red" and self._sweep_killed(name, began, run_log):
                outcome = "oom_killed"
            duration_s = int(time.monotonic() - t0)
            reds, unread = rerun_reds(" ".join(argv), outcome, run_log, names)
            whole = outcome == "green" and reds is None
            self.log(f"[delivery] {name}: the build's {len(names)} failing "
                     "test(s) alone here → "
                     + ("green, its suite whole by the look of it: it left no "
                        "list" if whole else unread if reds is None else
                        f"{len(reds)} red again" if reds else "none red")
                     + f" ({duration_s}s, {run_log})")
            if whole:
                continue
            if reds is None:
                whys.append(f"{component}'s run {unread}")
                continue
            if not reds:
                ran += max(0, sum(count["tests"] for count in _test_counts(
                    run_log, component=component, repo=root.name) or ())
                    - tests_skipped(run_log))
                passed = passed or {"outcome": "green", "log": str(run_log),
                                    "duration_s": duration_s}
                continue
            mine = [test for test in names if test in reds]
            listed = failed_tests_path(log, component)
            listed.write_text("".join(f"{test}\n" for test in mine))
            rerun = {"outcome": "red", "log": str(run_log),
                     "duration_s": duration_s, "list": str(listed),
                     "tests": [{"test": t, "tree": "red"} for t in mine],
                     "artifacts": self._keep_test_artifacts(
                         snapshot, root, component, component_dir, out_dir,
                         red=True)}
            self._place_sweep_red(argv, root, component, out_dir, rerun)
            rows.append(made(component, rerun=rerun))
        if rows:
            return rows
        if passed and ran == len(set(names)):
            return [made(None, rerun=passed)]
        return [made(None, "; ".join(
            ([f"the runs here counted {ran} passes for the {len(names)} it "
              "listed, which does not say that each ran"]
             if ran > len(set(names)) else
             [f"{ran} of the {len(names)} it listed ran here, and passed"]
             if ran else []) + whys)
            or "no run here shows that a component has them")]

    def _green_on_commit(self, root: Path, cmd: str, log: Path) -> bool:
        """Whether a red of Delivery's gate in a shared repo is of another
        session's edit: its tree holds one uncommitted, and `cmd` is green on
        the commit alone, in a worktree of it (`_base_run`). What goes out is
        the commit. False in any other repo, whose tree is the run's own."""
        if not self._is_shared(root) or not self._worktree_dirty(root):
            return False
        head = self.git("rev-parse", "HEAD", root=root)
        argv = cmd.split()
        run_log = log.with_name(f"{log.stem}_commit.log")
        self.log(f"[delivery] `{cmd}` is red in {root.name}, whose tree holds "
                 "uncommitted edits: run again on its commit alone")
        return self._base_run(
            ON_COMMIT, ResolvedTarget(gate_cmd_key(argv)[0], "project", root,
                                      argv, root),
            head, [cmd], run_log).get(cmd) == "green"

    def _red_without(self, root: Path, cmd: str, log: Path,
                     start: int) -> tuple[str | None, Path]:
        """What the red command `cmd` of the fixes pass's gate, its output in
        `log` from byte `start` on, comes to on the commit the fixes stand on,
        and that run's log: `red` where it is the same red there, or where
        nothing tells the two apart (`red_on_base`), as the wrap-up's gate
        takes one; else the run's own outcome. A `test` over a selection runs
        over the same one there."""
        argv, run_log = cmd.split(), log.with_name(f"{log.stem}_without.log")
        component = gate_cmd_key(argv)[0]
        n = 1
        while run_log.exists():
            n += 1
            run_log = log.with_name(f"{log.stem}_without_{n}.log")
        record = self.state["delivery"]["gates"].get(str(root)) or {}
        tree = ({cmd: tree_run(cmd, [log], [_test_counts(
                    log, start, None, component, root.name) or []],
                    tests_named(log, start))} if is_test_cmd(argv) else None)
        self.log(f"[fixes] `{cmd}` in {root.name} is red with the fixes on two "
                 "runs — once without them")
        outcome = self._base_run(
            WITHOUT, ResolvedTarget(component, "project", root, argv, root),
            self._slice_start(root), [cmd], run_log,
            selection=(record.get("gate_selection") or {}).get(cmd),
            tree=tree).get(cmd)
        return "red" if outcome in MAYBE_OLDER else outcome, run_log

    def _noted_again(self, root: Path, component: str, log: Path,
                     start: int) -> bool:
        """Whether a red `test` of Delivery's gate, its output in `log` from
        byte `start` on, is the red the full test run noted for that suite
        (`_noted_red`), on another commit: no test red now that was not red
        then, or nothing that tells the two apart (`red_on_base`): asking
        about that one each time would stop every such run. In the fixes pass
        the first alone counts (`_red_without`)."""
        noted = self._noted_red(root, component)
        cmd = " ".join(component_gate_argv(component))
        same = noted and red_on_base(tree_run(cmd, [log], [
            _test_counts(log, start, None, component, Path(root).name) or []],
            tests_named(log, start)), *noted)
        # the pass has a live run without the fixes to go by, and asks nobody
        return same == "red" if self._pass_repos is not None \
            else same in MAYBE_OLDER

    def _noted_red(self, root: Path, component: str
                   ) -> tuple[list[str] | None, set[str], set[str]] | None:
        """What the runs of the red the full test run noted for a suite
        (`red_run.note`) show of its tests, for another red of it to be held
        against (`red_on_base`): the tests they listed, None where none left a
        list, those their runner's summaries name and the components they
        counted tests of. It has its close-out entry, and a red the run went
        on over once is no news on the next commit. None where that run noted
        none; a build's red is not one of these (`red_run.full_run_notes`)."""
        rec = next((rec for rec in red_run.full_run_notes(self.state)
                    if Path(rec["repo"]).resolve() == Path(root).resolve()
                    and rec["component"] == component), None)
        logs = [self._moved_with_the_slice(at)
                for at in (rec or {}).get("logs") or ()]
        if not logs:
            return None
        lists = [read_failed_tests(failed_tests_path(at, component))
                 for at in logs]
        return (None if all(names is None for names in lists) else
                [name for names in lists for name in names or ()],
                set().union(*(tests_named(at) for at in logs)),
                {count["component"] for at in logs
                 for count in _test_counts(at, component=component,
                                           repo=Path(root).name) or ()
                 if count["tests"]})

    def _moved_with_the_slice(self, at: str) -> Path:
        """A file of the slice's folder that the record names where the folder
        stood: a slice that is closed moves to `slices/completed/`, and the
        fixes pass reads what the run recorded before that."""
        path, name = Path(at), self.slice_dir.name
        if path.exists() or name not in path.parts:
            return path
        n = len(path.parts) - 1 - path.parts[::-1].index(name)
        return self.slice_dir.joinpath(*path.parts[n + 1:])

    @staticmethod
    def _results_snapshot(root: Path, component_dir: Path | None) -> dict:
        """Taken just before a sweep `test` command, so that only what it
        writes is its own: where its suite may write `test_results.md` — the
        component's directory first, then the repo root — with each one's
        `_file_sig`; the component directory's `test-results/` files'
        `tree_sigs`; and the command's start as the earliest mtime a file it
        wrote may carry (MTIME_SLACK_S)."""
        files = ([Path(component_dir) / TEST_RESULTS_NAME]
                 if component_dir is not None else [])
        root_file = Path(root) / TEST_RESULTS_NAME
        if root_file not in files:
            files.append(root_file)
        return {
            "files": files, "before": {p: _file_sig(p) for p in files},
            "tree_before": (tree_sigs(Path(component_dir) / TEST_RESULTS_DIR)
                            if component_dir is not None else {}),
            "since_ns": time.time_ns() - int(MTIME_SLACK_S * 1_000_000_000),
        }

    def _keep_test_artifacts(self, snapshot: dict, root: Path,
                             component: str, component_dir: Path | None,
                             out_dir: Path, red: bool,
                             suffix: str = "") -> list[str]:
        """Copy what a sweep `test` command left into `out_dir`, before
        anything else runs in the checkout, and return the copies' paths
        (AIWF-94). Every run: the `test_results.md` it wrote, named
        `<Repo>_<component>_test_results<suffix>.md` — so the next
        component's suite, writing the same file at the repo root, cannot
        overwrite its cause. A red run: the component directory's
        `test-results/` too, as `<Repo>_<component>_test-results<suffix>/`,
        the files the run wrote within TEST_RESULTS_DIR_CAP, a failed
        test's first, in a folder that ignores itself (`copy_fresh_tree`)
        — the `test_results.md`
        copy, small text, stays committable with the logs. Only a file
        the command wrote is its own (`snapshot`); nothing to copy is not an
        error, and a copy that fails is logged — the row stands on its
        log."""
        since_ns = snapshot["since_ns"]
        name = f"{root.name}/{component} test"
        base = f"{root.name}_{component}"
        kept: list[str] = []
        src = fresh_file(snapshot["files"], snapshot["before"], since_ns)
        if src is not None:
            results = Path(TEST_RESULTS_NAME)
            dest = out_dir / f"{base}_{results.stem}{suffix}{results.suffix}"
            try:
                shutil.copy2(src, dest)
                kept.append(str(dest))
            except OSError as e:
                self.log(f"[full test run] {name}: {src} not copied ({e})")
        if red and component_dir is not None:
            dest = out_dir / f"{base}_{TEST_RESULTS_DIR}{suffix}"
            if self._copy_test_results(
                    f"[full test run] {name}", Path(component_dir) / TEST_RESULTS_DIR,
                    dest, snapshot["tree_before"], since_ns):
                kept.append(str(dest))
        if kept:
            self.log(f"[full test run] {name}: copied "
                     + ", ".join(Path(p).name for p in kept))
        return kept

    def _copy_test_results(self, label: str, src: Path, dest: Path,
                           before: dict, since_ns: int) -> bool:
        """A `test-results/` folder's fresh files copied into `dest` within
        TEST_RESULTS_DIR_CAP (`copy_fresh_tree`) — a sweep `test` row's and
        a red phase-gate test's alike — with what the cap left out and what
        could not be copied logged under `label`: whether it copied any."""
        copied, over, over_bytes, failed = copy_fresh_tree(
            src, dest, before, since_ns, gate_output.TEST_RESULTS_DIR_CAP)
        if over:
            self.log(f"{label}: {src} is over the "
                     f"{gate_output.TEST_RESULTS_DIR_CAP / 2**20:g} MB cap — "
                     f"{copied} file(s) copied, a failed test's first, "
                     f"smallest first; {over} "
                     f"({over_bytes / 2**20:.1f} MB) left out")
        if failed:
            self.log(f"{label}: {failed} file(s) under {src} could not be "
                     "copied")
        return copied > 0

    def _ruled_rows(self, results: list[dict],
                    commits: dict | None = None
                    ) -> list[tuple[str, Ruling | None]]:
        """Each sweep row's effective outcome against the rulings as plan.md
        stands NOW, with the ruling behind it: a red `test` row a gate ruling
        covers is `waived`, any other red row an accept ruling covers is
        `accepted`. Judged at render time because the record outlives the
        rulings — it is reused while no head moves, and the operator may
        rule on a red after the sweep that found it. Given the sweep's
        `commits`, a red `test` row no ruling covers is `noted` where the
        driver noted its suite's red on that commit (`red_run.noted`)."""
        rulings = self._current_rulings()
        gates = [(r, t) for r, t in rulings if r.kind == "gate"]
        out: list[tuple[str, Ruling | None]] = []
        for row in results:
            raw = sweep_row_outcome(row)
            if raw in ("red", "waived") and row["verb"] == "test":
                ruling = self._covering(gates, row["repo"], row["component"])
                if ruling is not None or raw == "waived":
                    out.append(("waived", ruling))
                    continue
            if raw == "red":
                accepts = [(r, t) for r, t in rulings
                           if r.kind == "accept" and r.verb == row["verb"]]
                ruling = self._covering(accepts, row["repo"],
                                        row["component"])
                if ruling is not None:
                    out.append(("accepted", ruling))
                    continue
                if row["verb"] == "test" and red_run.noted(
                        self.state, row, commits) is not None:
                    out.append(("noted", None))
                    continue
            out.append((raw, None))
        return out

    @staticmethod
    def _row_label(row: dict, outcome: str, ruling: Ruling | None,
                   note: dict | None = None) -> str:
        """A row's label in the sweep block. A red row carries its re-run's
        mark — `RED (reproduced)`, `RED (flaky: passed on re-run)` — where
        it has one, under a ruling too; a row recorded before red rows
        re-ran reads plain `RED`. A red row a container's kill cut short
        reads the kill in place of a mark — `RED: postgres OOMKilled at
        512Mi`, `RED: modern-app tool container lost mid-run` (`killed_label`,
        AIWF-259). A `noted` row names the close-out entry its record
        (`note`) asks for the card in."""
        mark = rerun_mark(row)
        killed = row.get("killed")
        red = (killed_label(killed) if killed else
               GATE_OUTCOME_LABELS["red"] + (f" ({mark})" if mark else ""))
        if outcome == "accepted":
            return f"{red}, accepted by ruling ({ruling.why})"
        if outcome == "noted":
            entry = (note or {}).get("entry")
            return f"{red}, noted" + (f" (close-out {entry})" if entry else "")
        if outcome == "red":
            return red
        if outcome == "unrunnable":
            return (f"{GATE_OUTCOME_LABELS[outcome]} — cexec tool "
                    f"`{row.get('tool')}` is not in this environment")
        if outcome != "waived":
            return GATE_OUTCOME_LABELS[outcome] + (
                f" (reused from {row['reused']})" if row.get("reused") else "")
        substitute = (ruling.substitute_text if ruling is not None
                      else row.get("substitute") or "no substitute")
        why = ruling.why if ruling is not None else row.get("why", "")
        ran = ((f" (ran {red})" if killed
                else f" (ran RED, {mark})" if mark else " (ran RED)")
               if sweep_row_outcome(row) == "red" else "")
        return (f"WAIVED by ruling{ran} — substitute: {substitute}"
                + (f" ({why})" if why else ""))

    @staticmethod
    def _red_name(row: dict) -> str:
        """A red sweep row as the sweep's history summary and announce line
        name it, its re-run's short mark beside it: `PilotApp/frontend test
        (flaky)` — or, for a row a container's kill cut short, the kill:
        `PilotApp/frontend test (modern-app tool container lost mid-run)`."""
        killed = row.get("killed")
        mark = ("; ".join(kill_text(k) for k in killed) if killed
                else rerun_mark(row, short=True))
        return (f"{Path(row['repo']).name}/{row['component']} {row['verb']}"
                + (f" ({mark})" if mark else ""))

    def _sweep_block(self, sweep: dict, green_stance: str) -> str:
        """The report as a dispatch carries it — every row with its log
        path, the repos whose base moved since (SWEEP_MOVED_LINE), then the
        stance the caller's dispatch takes on it. A sweep with no green row
        takes the unverified stance, rows or none. No dispatch is handed a
        red row that no ruling covers and nobody noted: the review and
        Acceptance both wait until the full test run holds none
        (red_run.py)."""
        moved = ""
        if not sweep["results"]:
            rows, stance = "- (nothing ran)", SWEEP_STANCE_NONE
        else:
            commits = sweep["commits"]
            ruled = self._ruled_rows(sweep["results"], commits)
            lines = []
            through = {r["held"] for r in sweep["results"] if r.get("held")} \
                - {r["repo"] for r in sweep["results"]}
            for repo, sha in commits.items():
                if repo in through:     # by another repo's rows, which say so
                    continue
                lines.append(f"- {Path(repo).name} @ {sha[:12]}:")
                for r, (outcome, ruling) in zip(sweep["results"], ruled,
                                                strict=True):
                    if r["repo"] != repo:
                        continue
                    note = (red_run.noted(self.state, r, commits)
                            if outcome == "noted" else None)
                    lines.append(f"  - {r['component']} {r['verb']} → "
                                 f"{self._row_label(r, outcome, ruling, note)}"
                                 + (f", its files in {Path(r['held']).name} @ "
                                    f"{commits.get(r['held'], '?')[:12]}"
                                    if r.get("held") else "")
                                 + (f" — {r['log']}" if r.get("log") else ""))
            rows = "\n".join(lines)
            outcomes = [outcome for outcome, _ in ruled]
            ruled_any = any(o in ("waived", "accepted") for o in outcomes)
            every_row = (SWEEP_EVERY_UNMARKED_ROW if "noted" in outcomes
                         else SWEEP_EVERY_UNRULED_ROW if ruled_any
                         else SWEEP_EVERY_ROW)
            stance = (green_stance.format(every_row=every_row)
                      if "green" in outcomes and "red" not in outcomes
                      else SWEEP_STANCE_NO_GREEN
                      if ruled_any or "noted" in outcomes
                      else SWEEP_STANCE_NONE)
            if ruled_any:
                stance += "\n\n" + SWEEP_RULINGS_NOTE
            if "noted" in outcomes:
                stance += "\n\n" + SWEEP_NOTED_NOTE
            if "unrunnable" in outcomes:
                stance += "\n\n" + SWEEP_UNRUNNABLE_NOTE
            for o, ruling in ruled:
                if ruling is not None and o in ("waived", "accepted"):
                    self._report_ruling(ruling, "sweep")
            now = self._sweep_heads([Path(repo) for repo in commits])
            gone_on = [Path(repo).name for repo, sha in commits.items()
                       if now[repo] != sha]
            if gone_on:
                moved = SWEEP_MOVED_LINE.format(repos=_join(gone_on))
        return SWEEP_BLOCK.format(rows=rows, moved=moved, stance=stance)

    # -- follow-up generations ----------------------------------------------

    def _generation_bar(self, pushes: bool) -> str:
        """The bar for the NEXT append generation; exhausting it is the
        caller's bail. `pushes` says that the acceptance session makes the
        slice's push, which then carries the residue it fixes."""
        bar = GENERATION_BARS[min(self.state["generation"], GENERATION_CAP)
                              + 1].format(cap=GENERATION_CAP)
        rider = GENERATION_RIDER if pushes else GENERATION_RIDER_DELIVERED
        return f"{bar}\n\n{rider}"

    def _spend_generation(self, source: str) -> None:
        """An acceptance round appended phases for what it found: spend a
        generation, or bail to the operator when a third one is pending."""
        self.state["generation"] += 1
        self._save_state()
        if self.state["generation"] > GENERATION_CAP:
            raise Bailout(
                "generation_exhausted", question=True,
                details=f"{source} appended more work after "
                        f"{GENERATION_CAP} follow-up generations — decide "
                        "what of it still runs in this slice (edit the plan, "
                        "then resume) and what goes in the close-out report.")
        self.log(f"follow-up generation {self.state['generation']} "
                 f"({source} appended phases)")

    def _has_unfinished_phase(self) -> bool:
        phases = self._load_plan()
        return any(not p.done for p in phases)

    # -- the road of a red, and the test-fixer's round on one -----------------
    # What becomes of a red is red_run.py's: which rows a test-fixer takes, and
    # what its hand-back makes of them. Here is the round itself, which is
    # held against what the fixer committed as a phase gate's is.

    def _full_test_run(self) -> bool:
        return red_run.full_test_run(self)

    def _owed_hold(self) -> None:
        owed.hold(self)

    def _check_results(self, check: str | None) -> list[tuple[str, bool, str]]:
        return check_results(check, self.repo_root, self.spec_root)

    def _finish_sweep_fixer(self) -> None:
        red_run.finish_open_round(self)

    def _finish_delivery_fixer(self) -> None:
        delivery.finish_open_round(self)

    def _deliver(self) -> bool:
        return delivery.deliver(self)

    def _delivery_exec(self, cmd: str, cwd: Path, env: dict[str, str],
                       log_path: Path, halt_where: str | None) -> int | None:
        """One of the project's delivery commands: the seam its tests
        replace."""
        return delivery.execute(self, cmd, cwd, env, log_path, halt_where)

    @staticmethod
    def _delivery_tests(log_path: Path) -> dict[str, str]:
        """The variable that names the file a red build's failing tests go
        into, that file removed first (`failed_tests_env`)."""
        return failed_tests_env(REPO_GATE_ARGV, log_path) or {}

    @staticmethod
    def _now() -> str:
        return loop_basics._now_iso()

    def _suite_fixer(self, row: dict) -> dict | None:
        """The record of the test-fixer's round on this row's suite
        (`_fix_sweep_red`), or None: one per suite per run, and one more for
        the gate and for the build of each round of Delivery, which the row's
        `delivery` names. The last one, where a red that was noted had another
        (`red_run.course`). It has no `as`
        until its round is over. A round that stopped the run `blocked` is not
        the suite's one: what blocked it was outside the tree, and the red the
        resume's sweep finds still gets its round."""
        return next((rec for rec in reversed(
                         self.state.get("base_dispatches") or [])
                     if isinstance(rec, dict)
                     and rec.get("role") == "test-fixer"
                     and (rec.get("repo"), rec.get("component"))
                     == (row["repo"], row["component"])
                     and rec.get("delivery") == row.get("delivery")
                     and rec.get("as") != "blocked"), None)

    def _fix_sweep_red(self, n: int | str, row: dict, rec: dict | None,
                       passes: Callable[[], bool] | None = None) -> dict:
        """The test-fixer's round on one red `test` row of sweep `n`, or of
        the gate or the build of Delivery's that `n` names, in the
        row's repo on the base branch the sweep ran on: its record, whose `as`
        is its outcome as the driver takes it (`_check_fixer`). `clean` leaves
        its commit there; `issues` nothing. `blocked` bails, the sweep's
        record dropped with it: that names something outside the tree, whose
        repair moves no head, so the resume sweeps again as it gates a phase
        again, and a suite still red there has its round then
        (`_suite_fixer`). On a red that passed again a `blocked` is no
        stop but an `issues`: the suite ran green in this environment, and the
        red is routed as any the fixer could not settle. A full run's row, and
        a build's, says so by its re-run. `passes` says it of any other,
        Delivery's gate, which it may run once more for that, and is asked for
        no other answer (AIWF-335).

        The record is one of `base_dispatches`, on disk before the round:
        `sweep`, `repo`, `component`, the `tests` the sweep's run listed,
        `head_before`, and for a red of Delivery's its row's `delivery`; for a
        `blocked` one, `settled`, what `_check_fixer` made of it, before the
        gate runs once more; then what `_check_fixer` returns; `placed` and
        `target`, where the verdict put the red and its fix, each null where
        it names none (`red_run.placement`); and as `commits` those its verdict
        reported, for the diff files (`_record_commits`), none where the
        driver took them back. The red's entry in `selection_reds` gets the
        outcome as `fixer`. It runs inside the sweep's own step.

        `rec` is that record where a stop left the round open. The round
        keeps its number, so its session is reattached or its verdict taken
        (`_spawn`), and one already ruled on is not run again
        (`_ruled_fixer`). A round that timed out is over: its leftovers are
        taken back before the bail, and the resume routes the red."""
        root = Path(row["repo"])
        name = f"{red_run.suite(row)} test"
        full = isinstance(n, int)
        red = self._selection_red(n, row) if full else None
        tests = read_failed_tests(
            failed_tests_path(Path(row["log"]), row["component"]))
        ruled = None
        if rec is None:
            if self._reattach_round("test-fixer", None) is not None:
                # another red's: its session knows nothing of this one
                self._drop_reattach()
            r = self.state["test_fixer_rounds"] = \
                self.state.get("test_fixer_rounds", 0) + 1
            rec = self._base_dispatch(
                "test-fixer", r, sweep=n, repo=row["repo"],
                component=row["component"], tests=tests,
                head_before=self.git("rev-parse", "HEAD", root=root),
                **({} if full else {"delivery": row["delivery"]}))
        else:
            r = rec["round"]
            ruled = self._ruled_fixer(r)
            if ruled is None and not self._to_finish("test-fixer"):
                # No session of the round got to work: a commit that stands
                # there by now is no part of what an `issues` takes back.
                rec["head_before"] = self.git("rev-parse", "HEAD", root=root)
        verdict_path = self._sweep_fixer_verdict(r)
        base = (self.state.get("bases") or {}).get(row["repo"])
        base = self._line(root, base) if base else self._current_branch(root)
        if full:
            self._progress_start("sweep", n, self._sweep_label(n))
        stopped = None
        if ruled is not None:
            self.log(f"[test-fixer] {name}: round r{r} was over when the run "
                     "stopped — not dispatched again")
            verdict, session = ruled
        else:
            self.log(f"[test-fixer] {name}: {rerun_mark(row) or 'red'} — the "
                     f"test-fixer takes it (r{r})")
            try:
                verdict, session = self._spawn(
                    "test-fixer",
                    self._sweep_fixer_prompt(row, base, red, tests,
                                             r, verdict_path),
                    root, verdict_path, None, r, agent="test-fixer",
                    display="test-fixer")
            except Bailout as bail:
                if bail.reason != "timeout":
                    raise
                stopped = bail
                verdict, session = {"outcome": "issues",
                                    "summary": f"no verdict: {bail.details}"
                                    }, None
        # Its part of the tree is over with this, on record before anything
        # else runs: a stop behind it takes back nothing that came there since.
        settled, moved = rec.get("settled"), False
        if settled is None:
            fixer = self._check_fixer(None, root, base, rec["head_before"],
                                      verdict, session, verdict_path)
            if fixer["as"] == "blocked":
                rec["settled"] = {**fixer, "tree": self._tree_now(root)}
                self._save_state()
        else:
            fixer = {key: settled[key] for key in settled if key != "tree"}
            moved = self._tree_now(root) != settled["tree"]
        if fixer["as"] == "blocked" and (row.get("passed") or (not moved and (
                red_run.passed_again(row) or (passes and passes())))):
            fixer["as"], moved = "issues", False    # asked, or answered by then
        # the file has the last word: the commit nudge may have added to it
        given = _read_json(verdict_path)
        if not _verdict_valid("test-fixer", given):
            given = verdict
        if stopped is not None or given.get("_protocol_failure"):
            given = {}
        rec.update(fixer, target=given.get("target"),
                   placed=red_run.placement(given.get("placed")))
        if fixer["as"] == "clean":
            # before the round is on record as over: a kill in between has it
            # taken up here again
            owed.fixed(self, given.get("commits"), root, rec["head_before"])
            self._record_commits(rec, given)
        else:
            rec["commits"] = []
        if red:
            red["fixer"] = fixer["as"]
        self._mark_fixer_row(None, r, fixer)
        if fixer["as"] == "blocked" and full:
            self.state["gate_sweep"] = None
        self._save_state()
        self.log(f"[test-fixer] {name} → `{fixer['as']}`"
                 + (f" (it answered `{fixer['outcome']}`)"
                    if fixer["as"] != fixer["outcome"] else "")
                 + {"clean": f": the {'full test run' if full else 'gate'} "
                             "starts again on its commit",
                    "issues": f": it placed the red {rec['placed']}"
                              if rec["placed"] else ": it placed nothing",
                    }.get(fixer["as"], ""))
        if stopped is not None:
            raise stopped
        if moved:
            self.log(f"[test-fixer] {name}: the tree is another since the round "
                     "was over, so what runs on it next decides")
        elif fixer["as"] == "blocked":
            raise Bailout("blocked", details=f"the test-fixer on {name}, red "
                                             f"in {red_run.run_said(n)}: "
                                             f"{fixer['summary']}")
        if full:
            self._progress_done()
        return rec

    def _sweep_fixer_verdict(self, r: int) -> Path:
        """Where the test-fixer's round `r` on a sweep row writes its
        verdict."""
        return self.slice_dir / f"test_fixer_result_r{r}.json"

    def _ruled_fixer(self, r: int) -> tuple[dict, str | None] | None:
        """Round `r`'s verdict and session where its history row says the
        round was over, the run stopped between that row and what the driver
        makes of it; None where the round is still to finish. A verdict not
        on disk by then is the protocol failure `_spawn` ruled it."""
        done = self._fixer_row(None, r)
        if done is None or done.get("outcome") == "session_limit":
            return None
        verdict = _read_json(self._sweep_fixer_verdict(r))
        if not _verdict_valid("test-fixer", verdict):
            verdict = {"outcome": "blocked", "_protocol_failure": True,
                       "summary": done.get("summary") or ""}
        return verdict, done.get("session")

    def _selection_red(self, n: int, row: dict) -> dict | None:
        """Row `row` of sweep `n`'s entry in `selection_reds`
        (`_note_selection_red`), None in a repo whose phase gates do not
        select, and for a sweep taken before they did."""
        cmd = " ".join(component_gate_argv(row["component"]))
        return next((red for red in self.state.get("selection_reds") or []
                     if (red.get("sweep"), red.get("repo"), red.get("cmd"))
                     == (n, row["repo"], cmd)), None)

    def _sweep_fixer_prompt(self, row: dict, base: str, red: dict | None,
                            tests: list[str] | None, r: int,
                            verdict_path: Path) -> str:
        """SWEEP_FIXER_PROMPT for round `r` on the sweep row `row`, whose run
        listed `tests` as red, `red` its entry in `selection_reds`. A row of
        Delivery's gate or build is told as that (`_fixer_words`)."""
        root = Path(row["repo"])
        start = self._slice_start(root)
        handovers = []
        for pid, ps in self.state["phases"].items():
            if ps.get("status") == "merged":
                handovers += [f"P{pid}, on `{ps.get('target') or '?'}`:",
                              textwrap.indent(
                                  handover_text(ps.get("handovers")), "  ")]
        ranges, work = self._landed_here(root)
        secrets = self._review_secrets(
            self._never_print_here(root), Path(row["log"]).parent, r, root,
            ranges, stem="test_fixer").strip("\n") if ranges else ""
        tests = tests or []
        listed = _ticked(tests[:RERUN_TESTS_CAP]) or SWEEP_UNLISTED
        if len(tests) > RERUN_TESTS_CAP:
            whole = failed_tests_path(Path(row["log"]), row["component"])
            listed += f" and {len(tests) - RERUN_TESTS_CAP} more, all in {whole}"
        gates = ""
        if red is not None:
            ran = red.get("gates")
            gates = SWEEP_GATES_LINE.format(
                ran=(f"{_join(ran)} ran part of this one" if ran
                     else "none of them ran this one"))
        command = red_run.command(row)
        rerun = row.get("rerun") or {}
        listing = rerun.get("list")
        return SWEEP_FIXER_PROMPT.format(
            **self._fixer_words(row, command, base),
            plan_path=self.plan_path, root=root, base_branch=base,
            evidence=textwrap.indent("\n".join(self._red_facts(row)[0]),
                                     "  "),
            measurement=self._whose(
                SWEEP_MEASUREMENT_LINE.format(text=row["measured"])
                if row.get("measured")
                else sweep_measurement_line(command, row)),
            listing=rerun_list_line({command: listing} if listing else {},
                                    root),
            tests=listed, gates=gates,
            handovers=textwrap.indent("\n".join(handovers), "  "),
            work=textwrap.indent("\n".join(work), "  "),
            secrets=("\n" + textwrap.indent(secrets, "  ") if secrets
                     else ""),
            before=((BEFORE_FIXES if self._pass_repos is not None
                     else BEFORE_KNOWN).format(sha=start, base_branch=base)
                    if start else BEFORE_UNKNOWN.format(base_branch=base)),
            target=self._row_target(row),
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _fixer_words(self, row: dict, command: str, base: str
                     ) -> dict[str, str]:
        """SWEEP_FIXER_PROMPT's words for the run its red is of: the full test
        run, Delivery's gate, or the build its push started. What was run,
        what came of a second look at it, what becomes of a red the round
        leaves, and what runs on its commit."""
        rerun, build = row.get("rerun") or {}, row.get("build")
        fixes = self._pass_repos is not None
        if build:
            opening, went = FIXER_BUILD_OPENING, FIXER_BUILD_WENT
            unsettled, after = FIXER_BUILD_UNSETTLED, FIXER_BUILD_AFTER
            mine = FIXER_MINE_PHASE
            again = (FIXER_BUILD_AGAIN_GREEN if red_run.passed_again(row) else
                     FIXER_BUILD_AGAIN_RED if rerun else
                     FIXER_BUILD_UNLISTED)
        elif row.get("delivery"):
            opening, went = FIXER_GATE_OPENING, FIXER_RUN_WENT
            unsettled, after = FIXER_GATE_UNSETTLED, FIXER_GATE_AFTER
            mine = FIXER_MINE_ASKED
            again = SWEEP_AGAIN_ONCE
            if fixes:
                opening, unsettled = FIXER_FIXES_OPENING, FIXER_FIXES_UNSETTLED
                mine, again = FIXER_MINE_LEFT_OUT, SWEEP_AGAIN_WHOLE
        else:
            opening, went = FIXER_RUN_OPENING, FIXER_RUN_WENT
            unsettled, after = FIXER_RUN_UNSETTLED, FIXER_RUN_AFTER
            mine = FIXER_MINE_PHASE
            again = (SWEEP_AGAIN_PASSED if red_run.passed_again(row) else
                     SWEEP_AGAIN_UNREAD if rerun.get("outcome") != "red" else
                     SWEEP_AGAIN_LISTED if rerun.get("tests")
                     and not rerun.get("alone") else SWEEP_AGAIN_WHOLE)
        if build and fixes:
            opening, unsettled = (FIXER_FIXES_BUILD_OPENING,
                                  FIXER_FIXES_BUILD_UNSETTLED)
            mine = FIXER_MINE_ASKED
        facts = {"slice_name": self.slice_name, "command": command,
                 "root": row["repo"], "base_branch": base,
                 "repo": Path(row["repo"]).name,
                 "commit": (build or {}).get("commit"),
                 "why": (build or {}).get("why"),
                 "mark": rerun_mark(row) or "none"}
        return {"opening": opening.format(**facts),
                "went": went.format(again=again.format(**facts), **facts),
                "unsettled": unsettled, "after": after.format(**facts),
                "mine": mine,
                "per": ("round of the delivery" if row.get("delivery")
                        else "run")}

    @staticmethod
    def _red_evidence(row: dict) -> list[str]:
        """A red sweep row's logs and kept files, as the test-fixer's
        dispatch, a red phase and the close-out entry list them, with the
        lists of failing tests its runs left; where those tests ran alone,
        those runs' logs too. Of a red of Delivery's: the gate's run, or what
        the project's command wrote of the build."""
        rerun = row.get("rerun") or {}

        def listed(log: str) -> Path:
            return failed_tests_path(Path(log), row["component"])

        build = row.get("build")
        ran = "gate's run" if row.get("delivery") else "full test run"
        lines = [f"- the {ran}: {row.get('log')}"]
        if build:
            lines = [f"- the build of `{build['commit']}`, as the project's "
                     f"command followed it: {row.get('log')}, and what it "
                     f"wrote in {build['dir']}"]
            if build["tests"]:
                lines.append("- the tests it listed as red: "
                             f"{_ticked_some(build['tests'])}, in "
                             f"{failed_tests_path(Path(row['log']), None)}")
        elif row.get("delivery") and listed(row["log"]).is_file():
            lines.append(f"- the tests it listed as red: {listed(row['log'])}")
        alone = rerun.get("alone")

        if not build and (rerun.get("tests") or rerun.get("first")):
            lines.append("- the tests it listed as red: "
                         f"{rerun.get('list') or listed(row['log'])}")
        if alone:
            lines.append("- those tests alone, none red again: "
                         f"{alone['log']}")
        if rerun.get("log"):
            what = "those tests alone here" if build else "its re-run"
            lines.append(f"- {what} ({rerun_mark(row)}): {rerun['log']}"
                         + (f", its reds in {listed(rerun['log'])}"
                            if rerun.get("reds")
                            or (rerun.get("tests") and not alone) else ""))
        if base := rerun.get("base"):
            lines.append("- the same tests on the commit before the slice, "
                         f"{base['sha']}: {base['log']}, its reds in "
                         f"{listed(base['log'])}")
        if whole := rerun.get("whole_base"):
            reds = listed(whole["log"])
            lines.append("- the whole suite on the commit before the slice, "
                         f"{whole['sha']}: {whole['log']}"
                         + (f", its reds in {reds}" if reds.is_file() else ""))
        kept = [*(row.get("artifacts") or []), *(rerun.get("artifacts") or [])]
        if kept:
            lines.append(f"- copied: {', '.join(kept)}")
        return lines

    def _red_facts(self, row: dict) -> tuple[list[str], str]:
        """A red sweep row as red_run.py writes of it: `_red_evidence`, and
        what the driver's own runs measured (`sweep_measurement`, or what
        Delivery's gate has of its red already), empty where they say
        nothing."""
        return ([self._whose(line) for line in self._red_evidence(row)],
                self._whose(row.get("measured") or (
                    sweep_measurement(red_run.command(row), row)
                    if row["verb"] == "test" else "")))

    def _whose(self, text: str) -> str:
        """What the driver's runs say of a red, in the fixes pass's words
        while it delivers: a red is measured there against the commit its own
        work stands on (`_slice_starts`), and not the one before the slice."""
        if self._pass_repos is None:
            return text
        for said, of_the_pass in (("before the slice", "before the fixes"),
                                  ("the slice's", "the fixes'"),
                                  ("the slice added", "the fixes added")):
            text = text.replace(said, of_the_pass)
        return text

    @staticmethod
    def _noted_labels(row: dict) -> dict:
        return {**FLAKE_LABELS, "repo": Path(row["repo"]).name}

    def _sweep_killed_bail(self, row: dict) -> None:
        """Bail `service_oom_killed` on a sweep row a container's kill cut
        short, the sweep's record dropped with it: the memory the operator
        gives moves no head, and the resume runs the suites again."""
        self.state["gate_sweep"] = None
        self._save_state()
        raise oom_killed_bailout(
            None, row["killed"],
            f"`{red_run.command(row)}` in {row['repo']}", Path(row["log"]),
            self.repo_root)

    def _row_target(self, row: dict) -> str:
        """A sweep row's component as a plan's `Target:` names it: by its name
        where that resolves to it, else the path of its repo, whose own gate
        holds it. A build's red that no component showed is the whole
        repo's, and one of a component whose files another repo holds is that
        repo's."""
        if row.get("held"):
            return self._path_target(Path(row["held"]).resolve())
        return self._row_name(row)

    def _row_name(self, row: dict, ruled: bool = False) -> str:
        """A sweep row's component by its name, or its repo by its path."""
        root = Path(row["repo"]).resolve()
        named = self._known_target(row["component"] or ROOT_COMPONENT, ruled)
        if named and Path(self._resolve_target(
                named, ruled=ruled).git_root).resolve() == root:
            return named
        return self._path_target(root)

    def _row_ruled(self, row: dict) -> str:
        """A sweep row's component as a ruling names it, that component alone
        (`_ruled_target`)."""
        target = self._row_name(row, ruled=True)
        return (f"{target}:{row['component']}"
                if is_repo_path(target) and row["component"] else target)

    def _build_accepted(self, row: dict) -> bool:
        """Whether an accept ruling in the plan covers this red of a build
        (`_row_ruled`): one no component showed takes a ruling on the repo
        whole."""
        accepts = [(r, t) for r, t in self._current_rulings()
                   if r.kind == "accept" and r.verb == row["verb"]
                   and (row["component"] or t.kind == "sibling"
                        or t.name == ROOT_COMPONENT)]
        return self._covering(accepts, row["repo"],
                              row["component"]) is not None

    def _fault_target(self, row: dict, named) -> str | None:
        """The Target a test-fixer's verdict on `row` names as the fault's
        (`_known_target`). A component's bare name is that of the repo the
        fixer worked in, where it has one: the primary's of the same name is
        another."""
        text = self._target_text(named)
        if text and text in kc_environment.load_project_dirs(Path(row["repo"])):
            return self._row_target({**row, "component": text})
        return self._known_target(text)

    @staticmethod
    def _target_text(named) -> str:
        """A Target as an agent wrote it, bare; "" for anything but text."""
        return (named.strip().strip("`").strip() if isinstance(named, str)
                else "")

    def _known_target(self, named, ruled: bool = False) -> str | None:
        """`named` as a plan's `Target:` line would carry it, or a ruling
        (`ruled`), where it is one the driver resolves; None where it is
        not."""
        text = self._target_text(named)
        if not text:
            return None
        try:
            self._resolve_target(text, ruled=ruled)
        except (ValueError, Bailout):
            return None
        return text

    def _landed_here(self, root: Path
                     ) -> tuple[list[tuple[str, str]], list[str]]:
        """The ranges of what the merged phases made in `root`, in merge order,
        each commit outside a Target one of its own, and
        the lines that name them, each phase's own and never the base branch
        since the slice began, which in parallel lanes carries the other
        lanes' merges. A merged phase with no range on record, whichever repo
        it is in, is a line saying so."""
        _, unranged = self._landed()
        here = [(at.phase, at.base, at.head)
                for at in slice_commits.made(self)
                if at.root.resolve() == Path(root).resolve()]
        lines = [f"- P{pid}: git diff {base}..{head}"
                 for pid, base, head in here]
        lines += [f"- P{pid}, on "
                  f"`{self.state['phases'][pid].get('target') or '?'}`: "
                  "merged with no range on record — find its commits in "
                  "`git log`" for pid in unranged]
        for key, info in (self._pass_repos or {}).items():
            if Path(key).resolve() == Path(root).resolve():
                head = self.git("rev-parse", self._line(root, info["base"]),
                                root=root)
                here.append((None, info["without"], head))
                lines.append(FIXES_WORK_LINE.format(
                    base=info["without"], head=head, slice_dir=self.slice_dir,
                    tool=TOOLS_DIR / "close_out.py"))
        return ([(base, head) for _, base, head in here],
                lines or ["- (no phase of the slice landed in it)"])

    def _never_print_here(self, root: Path) -> list[str]:
        """The `Never print:` paths of the phases that landed in `root`
        (`_doc_never_print`)."""
        return self._doc_never_print(self._landed()[0]).get(
            Path(root).resolve(), [])

    def _test_phase(self) -> bool:
        """Acceptance, inside the loop: one session that rules the slice's
        acceptance criteria on what was delivered, by the project's procedure
        doc, or from the code and the suites where the project has
        `test_phase` off and names none. True → loop again: blocking findings
        were appended as phases, which spends a generation, or the plan gained
        a phase beside a clean pass, which spends none, since the bar is on
        what Acceptance finds. A round a crash interrupted keeps its number — a
        second one would look for its verdict under a name the finished round
        never wrote, and re-run the whole verification — and its record for the
        diff files (`_base_dispatch`).

        That record takes the commits the round's verdict reported, whatever
        its outcome, and takes them again from the verdict file once the
        push check is over (`_pushed_and_recorded`): its nudges resume the
        same session, and a commit one makes — a rebase's, a fix's — goes
        into the same file (AIWF-285)."""
        self.state["run_phase"] = "acceptance"
        pending = self._reattach_round("test-agent", None)
        if pending is None:
            self.state["test_rounds"] = self.state.get("test_rounds", 0) + 1
        self._save_state()
        r = self.state["test_rounds"] if pending is None else pending
        if self.cfg.test_phase and not self.cfg.test_strategy:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} has `test_phase` on but names no "
                        "`test_phase.strategy` — it has no procedure doc to "
                        "execute")
        # The session works across every repo the slice touched, so all of them
        # are refreshed, not just the one it spawns in.
        for root, _ in self._touched_roots():
            self._fetch_origin(root)
        verdict_path = self.slice_dir / f"test_phase_result_r{r}.json"
        # Its push check's nudges are the round's step too.
        self._progress_start("acceptance", r, run_tail.label("acceptance", r),
                             track="acceptance")
        # The round's commits, for the diff files: those its verdict reports.
        record = self._base_dispatch("test-agent", r)
        verdict, session = self._spawn(
            "test-agent", self._test_prompt(r, verdict_path),
            self.repo_root, verdict_path, None, r, agent="test-agent",
            display="acceptance",
        )
        self._record_commits(record, verdict)
        self._stop_on_test_verdict(verdict)
        # Of a clean pass too: the push check reads the plan's holds, so a
        # malformed edit is nudged back while the session that made it is
        # still resumable.
        self._after_session_plan_check()
        # findings → blocking phases were appended. A phase the plan gained
        # beside a clean pass, the operator's, is owed the same: it runs, and
        # Acceptance after it.
        found = verdict["outcome"] != "clean"
        if not self._has_unfinished_phase():
            if found:
                self.log("acceptance reported `findings` but appended no "
                         "phase — its findings are in the close-out report; "
                         "treating as clean")
            self._assert_verdicts(session, "test-agent", "[acceptance]",
                                  "acceptance")
            verdict, found = self._settle_failed(session, verdict_path, r,
                                                 record, verdict)
            if not found:
                self._pushed_and_recorded(session, verdict_path, record,
                                          verdict)
                self._progress_done()
                return False
        if found:
            self._why_next(
                "acceptance", pilot_steps.clip_why(verdict.get("why"))
                or f"Acceptance appended {self._unfinished_ids()}")
            self._spend_generation("acceptance")
        else:
            self._why_next(
                "acceptance", f"The plan gained {self._unfinished_ids()} "
                              "while acceptance ran")
        self._progress_done()
        return True

    def _test_prompt(self, r: int, verdict_path: Path) -> str:
        """Acceptance round `r`'s dispatch, one of three. Where the session
        pushes the slice, it is told of its pushes: what of origin is in, what
        the plan holds, the check behind them. Where the driver delivered, or
        the project pushes nothing, it is told so, and that no push and no
        rebase is its own. Where the
        project has `test_phase` off, it has no procedure doc and touches no
        stage either."""
        strategy = self.cfg.test_strategy if self.cfg.test_phase else None
        pushes = (bool(strategy) and not delivery.by_driver(self)
                  and self._push_on())
        base = self._base_branch(self.repo_root)
        stage = ""
        if strategy:
            prd_line, prd_rulings = self._prd_line()
            for ruling in prd_rulings:
                self._report_ruling(ruling, "acceptance dispatch")
            stage = (TEST_STAGE_PUSHES if pushes
                     else TEST_STAGE_DELIVERED).format(
                lease=TEST_LEASE if self.devlock.configured else "",
                prd_line=prd_line)
        return TEST_PHASE_PROMPT.format(
            opening=(TEST_OPENING if strategy else TEST_OPENING_BARE).format(
                slice_name=self.slice_name, base_branch=base,
                test_plan_doc=strategy),
            stage_block=stage, slice_dir=self.slice_dir,
            plan_path=self.plan_path,
            verification_path=self.verification_path,
            close_out_line=dispatch_line(self.report_path),
            starts_line=self._starts_line(),
            met_block=owed.met(self) if r >= 2 else "",
            origin_line=self._test_origin_line(r) if pushes else "",
            hold_block=self._hold_block() if pushes else "",
            push_line=(PUSH_CHECK_LINE.format(cap=PUSH_NUDGE_CAP)
                       if pushes else ""),
            delivered_block=delivery.told(self),
            rulings_block=self._rulings_block(pushes),
            sweep_block=self._sweep_block(
                self.state["gate_sweep"], SWEEP_STANCE_TEST_GREEN if pushes
                else SWEEP_STANCE_REVIEW_GREEN),
            generation_bar=self._generation_bar(pushes),
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    @staticmethod
    def _stop_on_test_verdict(verdict: dict) -> None:
        """The test agent's two answers that stop the run: `blocked`, and
        `action`, an act outside the run, the operator's (exit 4). The
        resume runs Acceptance again after either."""
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", details=verdict.get("summary", ""))
        if verdict["outcome"] == "action":
            raise Bailout("run_action", question=True,
                          details=verdict.get("summary", ""),
                          asks=[run_action_ask(verdict, "test agent")])

    def _settle_failed(self, session: str | None, verdict_path: Path, r: int,
                       record: dict, verdict: dict) -> tuple[dict, bool]:
        """Acceptance round `r`, about to go on as clean, where
        verification.json rules a criterion `fail` (AIWF-315): PilotApp slice
        094's round ruled two so, answered `clean`, and the slice went on. The
        round's session is nudged once to correct the answer or the verdict
        (FAILED_CRITERIA_NUDGE_PROMPT), under the role's own timeout, as in
        `_assert_verdicts`. Returns the verdict as it then stands and
        whether the plan gained a phase, which is the findings route. An
        `action` or a `blocked` stops the run as from a first answer. A
        criterion still `fail` with no phase for it, or no session to nudge,
        bails `unverified`: the run-slice session puts it to the operator,
        and the resume runs Acceptance again.

        The round's history row keeps the criteria the answer was refused
        over (`failed_criteria`) and takes the corrected answer."""
        failed = failed_criteria(self.verification_path)
        if not failed:
            return verdict, False
        self.log("[acceptance] a clean pass over failed criteria is refused: "
                 + ", ".join(vid for vid, _ in failed))
        row = next((h for h in reversed(self.state.get("history", []))
                    if h.get("role") == "test-agent" and h.get("round") == r),
                   {})
        row["failed_criteria"] = [vid for vid, _ in failed]
        self._save_state()
        gaps: list[str] = []
        if session:
            self._nudge(
                FAILED_CRITERIA_NUDGE_PROMPT.format(
                    verification_path=self.verification_path,
                    plan_path=self.plan_path, verdict_path=verdict_path,
                    failed="\n".join(f"- {vid}: {why}"
                                     for vid, why in failed)),
                self.repo_root, session, "[acceptance]", "test-agent",
                timeout=TIMEOUTS["test-agent"])
            fresh = _read_json(verdict_path)
            if _verdict_valid("test-agent", fresh):
                verdict = fresh
                row.update(outcome=verdict["outcome"],
                           summary=verdict.get("summary", ""))
                self.log(f"[acceptance] → {verdict['outcome']}: "
                         f"{str(verdict.get('summary', ''))[:160]}")
                self._record_commits(record, verdict)
            self._save_state()
            self._stop_on_test_verdict(verdict)
            self._after_session_plan_check()
            if self._has_unfinished_phase():
                self.log("[acceptance] the failed criteria come back as "
                         + self._unfinished_ids())
                return verdict, True
            failed = failed_criteria(self.verification_path)
            gaps = self._verdict_gaps()
        if failed or gaps:
            raise Bailout(
                "unverified",
                details="acceptance handed back a clean pass over "
                        "criteria without a passing verdict"
                        + (" after a nudge" if session
                           else "; no session to nudge")
                        + " — " + "; ".join(
                            [f"{vid}: `fail`, {why.rstrip('.')}"
                             for vid, why in failed] + gaps)
                        + ". A failed criterion is a finding, which becomes "
                        "a phase, or its verdict is wrong; a ruling in the "
                        "plan that accepts what it fails on rewords the "
                        "criterion. The resume runs acceptance again.")
        self._keep_owed()
        self.log("[acceptance] no criterion is ruled `fail` after the nudge "
                 f"({verdict_counts(self.verification_path)})")
        return verdict, False

    def _pushed_and_recorded(self, session: str | None, verdict_path: Path,
                             record: dict, verdict: dict) -> None:
        """The acceptance round's push check (`_assert_pushed`), then the
        round's `commits` taken again from its verdict file, `verdict` — what
        the spawn returned — where the file carries none: a push nudge resumes
        the round's session, and a commit it makes there, a rebase's or a
        fix's, is the round's too. PilotApp slice 069's rebase and its
        follow-up commits were the test round's (AIWF-285). Taken however
        the check ends, a bail included."""
        try:
            self._assert_pushed(session, verdict_path)
        finally:
            fresh = _read_json(verdict_path)
            self._record_commits(
                record, fresh if isinstance(fresh, dict) and "commits" in fresh
                else verdict)

    def _verdict_gaps(self) -> list[str]:
        """`verdict_gaps` of the slice's criteria as they stand: while a repo
        still waits for its push, behind a failed rollout, a criterion can be
        `owed` to that push, which has an acceptance round after it. That round
        is held to a verdict on it, one with an `owed_after` too, whose `owed`
        as it stands is the round's before (`_keep_owed`)."""
        gaps = verdict_gaps(self.verification_path,
                            to_come=delivery.waits(self))
        if delivery.waits(self):
            return gaps
        was = self.state.get("owed_to_push") or {}
        return gaps + [
            f"{vid}: `owed` still to a push that is out by now"
            for vid, why in owed_verdicts(self.verification_path).items()
            if was.get(vid) == why
            and not any(gap.startswith(f"{vid}:") for gap in gaps)]

    def _keep_owed(self) -> None:
        """The criteria an acceptance round leaves `owed` to a push still to
        come, by the repo their rationale names, for the round after it to rule
        (`_verdict_gaps`)."""
        waiting = [root.name for root in delivery.left_over(self)] \
            if delivery.waits(self) else []
        kept = {vid: why for vid, why
                in owed_verdicts(self.verification_path).items()
                if any(re.search(rf"\b{re.escape(name)}\b", why)
                       for name in waiting)}
        if kept or "owed_to_push" in self.state:
            self.state["owed_to_push"] = kept
            self._save_state()

    def _assert_verdicts(self, session: str | None, role: str, label: str,
                         who: str) -> None:
        """Before the push check: every criterion in
        verification.json has a verdict the driver accepts (`verdict_gaps`).
        `who` is the round whose answer goes on to them — Acceptance's
        `clean`, or its `findings` with no phase appended — and `session` is
        its session.

        A gap goes back to that session once, under its role's own timeout,
        since recording a verdict can mean verifying the criterion; still
        there, or with no session to nudge, the run bails `unverified`,
        naming each. A `fail` is a verdict and passes this check; Acceptance's
        then meets `_settle_failed`. The bail
        leaves `run_phase` at the stage that stopped, so the resume runs
        that round again and meets the check again."""
        gaps = self._verdict_gaps()
        if gaps:
            self.log(f"{label} criteria without a verdict the driver accepts: "
                     + "; ".join(gaps))
            if session:
                self._nudge(
                    VERDICTS_NUDGE_PROMPT.format(
                        verification_path=self.verification_path,
                        gaps="\n".join(f"- {gap}" for gap in gaps)),
                    self.repo_root, session, label, role,
                    timeout=TIMEOUTS[role])
                gaps = self._verdict_gaps()
        if gaps:
            raise Bailout(
                "unverified",
                details=f"{who} left criteria in verification.json without "
                        "a verdict the driver accepts"
                        + (" after a nudge" if session
                           else "; no session to nudge")
                        + " — " + "; ".join(gaps) + ". A criterion takes "
                        "`pass` or `fail` with a rationale and evidence, or "
                        "`owed` with `owed_after` and a rationale. The resume "
                        f"runs {who} again.")
        self._keep_owed()
        self.log(f"{label} every criterion in verification.json has its "
                 f"verdict ({verdict_counts(self.verification_path)})")

    def _push_check(self) -> tuple[list[str], list[tuple[Path, str]]]:
        """What the push check sees: one description per repo this slice
        touched whose base branch holds commits `origin` does not, and —
        separately, never in that list — the repos the plan holds that are
        ahead of their origin in exactly the same way, with its reason. A held repo's work
        is meant to stay local, so it is reported, never nudged.

        Re-fetched here rather than trusted from Acceptance's dispatch:
        that session has been pushing since. A stale ref would report pushed
        work as missing."""
        held_why = self._held_roots()
        unpushed: list[str] = []
        held: list[tuple[Path, str]] = []
        for root, base in self._touched_roots():
            self._fetch_origin(root)
            if not self.git("rev-parse", "--verify", "--quiet",
                            f"origin/{base}", root=root, check=False):
                note = f"{root}: no origin/{base} at all"
            else:
                count = self.git("rev-list", "--count",
                                 f"origin/{base}..{base}", root=root)
                if count in ("", "0"):
                    continue
                note = (f"{root}: {count} commit(s) on {base} that "
                        f"origin/{base} does not have")
            why = held_why.get(str(root))
            if why is None:
                unpushed.append(note)
            else:
                held.append((root, why))
        return unpushed, held

    def _report_hold(self, root: Path, why: str) -> None:
        """A held repo, entered in the close-out report once per run: the
        slice's commits stay local, so the push is a keystroke only the
        operator can make. Marked in state.json once the write is over, so a
        write an operator's edit stopped is the resume's to make. Which checks
        have not read those commits is brought up to date each time (by_hand.py),
        since a later phase can change the table."""
        key = str(root)
        reported = self.state.setdefault("holds_reported", [])
        headline = f"Push {root.name} by hand when its hold lifts"
        unread = by_hand.in_run(self, root)
        if key not in reported:
            self.log(f"[push-check] {root.name} is held by the plan ({why}) — "
                     "reported, not nudged")
        where = (f"The slice's commits sit on `{self._base_branch(root)}` in "
                 "that repo and nowhere else; every repo the plan does not "
                 "hold was pushed as usual.")
        # The plan loop seeds this entry at planning's exit 0, under this
        # headline: the run confirms it with a note rather than a second one.
        try:
            eid = find_by_headline(self.slice_dir, "Outstanding actions",
                                   headline)
            if eid is not None:
                by_hand.bring(self, eid, unread)
                if key not in reported:
                    add_note(self.slice_dir, eid, "driver, push check",
                             f"held as planned. {where}")
                    self.log(f"close-out {eid} noted: {headline}")
                    reported.append(key)
                    self._save_state()
                return
        except ReportError as e:
            self.log(f"close-out not searched for the seeded hold ({e})")
        if key in reported:
            return
        self._report(
            "Outstanding actions", headline,
            f"`plan.md`'s `## Push holds` section holds `{root}`: {why}\n\n"
            f"{where}\n\n{unread}",
            consequence="none in this run — the driver took the hold as the "
                        "ruling it is; nothing this repo deploys carries the "
                        "slice until you push it.",
            provenance="witnessed — the driver's push check, against "
                       "`plan.md`'s `## Push holds` section",
            proposal="Push it when the hold lifts.")
        reported.append(key)
        self._save_state()

    def _github_gate_problem(self, target: ResolvedTarget,
                             claimed: bool = False) -> str | None:
        """Why a GitHub target cannot run as planned, None when it can. Its
        clone gates through kc when it carries a manifest; one without has
        no gate at all, and a phase nothing verifies runs only on the
        operator's word — a `## Driver rulings` gate line covering it. A
        plan problem: the dry run lists it, and `_run_phase` refuses the
        phase with it.

        `claimed` is a phase's `Creates:` saying the manifest is still to
        come — the phase's own (`_run_phase`), or a pending one's at or
        before it (the dry run, `manifest_claimer`). The phase will be gated
        by what it writes, so it runs; the gate itself holds it to that
        (`_phase_gate`), where the clone still lacking one is this problem
        again."""
        if claimed or not github_target.is_github(target.name) \
                or target.gate_argv is not None \
                or self._gate_ruling(target) is not None:
            return None
        return (f"Target `{target.name}` is cloned at {target.git_root}, "
                "which has no `.kubecoder/project.yaml` — no deterministic "
                "gate, and no driver ruling waives one. Add a gate ruling for "
                "it under plan.md's `## Driver rulings`: "
                f"`- gate {target.name} — <substitute or none> — <why>`")

    def _refuse_ungated_github(self, phase_id: str, target: ResolvedTarget,
                               claimed: bool = False) -> None:
        """Stop the run on `_github_gate_problem` as the operator's question
        — before the writer, and again at the gate."""
        problem = self._github_gate_problem(target, claimed=claimed)
        if problem:
            raise Bailout(
                "plan_doc", question=True, phase=phase_id,
                details="the plan doc needs a fix only you can make:\n"
                        f"- phase P{phase_id}: {problem}")

    def _report_scratch_clone(self, target: ResolvedTarget) -> None:
        """A GitHub target's clone, entered in the close-out report once per
        clone per run, as an event that describes no problem — the record:
        the driver made (or adopted) it, and removes it at the run's end
        when nothing in it is the run's alone (`_remove_scratch_clones`).
        Nothing is asked of the operator. Marked in state.json once the write is over, so a write an
        operator's edit stopped is the resume's to make."""
        if not github_target.is_github(target.name):
            return
        clone = target.git_root
        key = str(clone)
        reported = self.state.setdefault("scratch_clones_reported", [])
        if key in reported:
            return
        headline = (f"The driver left a scratch clone at {clone} "
                    f"(`Target: {target.name}`)")
        try:
            if find_by_headline(self.slice_dir, "Notable events",
                                headline) is not None:
                self.log(f"close-out already holds: {headline}")
                reported.append(key)
                self._save_state()
                return
        except ReportError as e:
            self.log(f"close-out not searched for the scratch clone ({e})")
        self._report(
            "Notable events", headline,
            f"The driver cloned (or adopted) `{clone}` for `Target: "
            f"{target.name}`; the slice's phases for that repo are branched, "
            "merged and pushed there.\n\n"
            "The run loop removes it at the run's end when its tree is clean "
            "and every commit on its branches is on origin, and says so under "
            "this entry; otherwise it says what it found and leaves it. "
            "Nothing is asked of the operator. A clone left in place is "
            "synced by every later preflight in this environment and adopted "
            "by the next `github:` target naming that repo.",
            consequence="none — the clone is where the run works; left "
                        "behind, it takes disk space and a sync in every "
                        "later preflight.",
            provenance="witnessed — the driver's target resolution")
        reported.append(key)
        self._save_state()

    def _remove_scratch_clones(self) -> None:
        """At the run's end: each scratch clone the run reported
        (`_report_scratch_clone`) is removed when its tree is clean and every
        commit on its branches is on a remote — nothing in it is the run's
        alone — and the clone's event says so; one that is not stays, and the
        event says what was found. Never a failure: the run is done."""
        for key in self.state.get("scratch_clones_reported") or []:
            clone = Path(key)
            if not clone.is_dir():
                continue
            found = scratch_clone_findings(clone)
            if not found:
                try:
                    shutil.rmtree(clone)
                    said = ("Removed by the run loop at the run's end: its tree "
                            "was clean and every commit on its branches was on "
                            "its origin.")
                except OSError as e:
                    said = f"Left in place at the run's end: removing it failed ({e})."
            else:
                said = ("Left in place at the run's end: "
                        + "; ".join(found) + ".")
            self.log(f"scratch clone {clone}: {said}")
            eid = self._scratch_clone_entry(clone)
            if eid is None:
                continue
            try:
                add_note(self.slice_dir, eid, "the run loop", said)
            except ReportError as e:
                self.log(f"close-out note on {eid} not written ({e})")

    def _scratch_clone_entry(self, clone: Path) -> str | None:
        prefix = f"The driver left a scratch clone at {clone} "
        try:
            for eid, headline in live_entries(self.slice_dir, "Notable events"):
                if headline.startswith(prefix):
                    return eid
        except ReportError as e:
            self.log(f"close-out not searched for the scratch clone ({e})")
        return None

    def _assert_pushed(self, session: str | None,
                       verdict_path: Path) -> None:
        """Acceptance over: every repo the slice touched is on its
        origin. Where the driver delivers (delivery.py), as it always does in a
        project with `test_phase` off, it knows, and what was committed
        since has another round. Where it left the push to the
        acceptance session, per its procedure doc, this is the check that it
        happened. An unpushed repo nudges that session, capped, then bails:
        the driver never pushes another
        repo's work itself, because a multi-repo slice may need an order only
        the agent running the verification knows. A repo the plan holds is
        neither nudged nor bailed on — `_report_hold` puts it in the
        close-out report and the run carries on.

        A hold is per-slice and exceptional; `push.enabled = false` is the
        project saying its runs never reach origin at all. That one is its
        standing mode, not an outstanding keystroke, so it returns here
        without reporting anything.

        A nudge names the round's `verdict_path`: a commit the push makes
        the session take — a rebase's, a fix's — goes into its `commits`
        there, the only record the doc diff credits it from (AIWF-285)."""
        if (delivery.by_driver(self) or not self.cfg.test_phase
                or not self._push_on()):
            return
        nudges = 0
        while True:
            unpushed, held = self._push_check()
            if not unpushed:
                # reported only once the rest is pushed, so the entry's
                # "every repo the plan does not hold was pushed" holds
                for root, why in held:
                    self._report_hold(root, why)
                return
            self.log("[acceptance] unpushed work: " + "; ".join(unpushed))
            if nudges >= PUSH_NUDGE_CAP or not session:
                raise Bailout(
                    "unpushed",
                    details="acceptance left this slice's work unpushed"
                            + (f" after {nudges} nudge(s)" if nudges
                               else "; no session to nudge")
                            + " — " + "; ".join(unpushed)
                            + ". Push it (or resolve why it cannot be "
                              "pushed), then resume.")
            nudges += 1
            self._nudge(
                PUSH_NUDGE_PROMPT.format(
                    repos="\n".join(f"- {u}" for u in unpushed),
                    nudge=nudges, cap=PUSH_NUDGE_CAP,
                    verdict_path=verdict_path),
                self.repo_root, session, "[acceptance]", "test-agent")

    def _doc_phase(self) -> None:
        """The doc phase, after the wrap-up and before the push: one writer,
        diff-based over the whole slice, on a branch of its own
        (`phase/<NNN>-docs`), which the driver then merges into the base,
        locally (`_land_doc_branch`). The docs have no gate and no push of
        their own: what gates and pushes the slice after them carries them. A
        doc edit in another code repo of the slice is on the base checked out
        there, and goes out the same way. A project that runs no doc phase
        passes through.

        It runs again for every phase that merges after its first run, one for
        a finding of Acceptance's or one the operator added: a run of its
        own (`_next_doc_run`), handed those phases' diff and, as context, the
        commits its earlier runs made. A phase that made no commit is owed
        none (`_undocumented`).

        `doc_phase` is the run it is in: `writer`, then `landing`, then
        `done`. A resume enters the stage on record, a writer's session that
        was interrupted reattached to its branch, before a phase the stop
        added runs (`_finish_interrupted`)."""
        if not self.cfg.doc_phase:
            self.log(f"doc phase disabled in {self.cfg.path.name} — skipped")
            self._docs_switched_off()
            return
        ds = self._doc_run()
        if ds["stage"] == "done":
            return
        self.state["run_phase"] = "docs"
        self._save_state()
        doc_plan_doc = self.cfg.doc_plan
        if not doc_plan_doc:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} runs the doc phase but names no "
                        "`doc_phase.plan` — it has no procedure doc to "
                        "execute")
        base = self._base_branch(self.repo_root)
        root = self.repo_root
        branch = self._doc_branch()

        if ds["stage"] == "writer":
            ruled = self._ruled_docs(ds)
            reattach = self._to_finish("doc-writer")
            if (ruled or reattach) and self.git("branch", "--list", branch,
                                                root=root):
                self.git("checkout", branch, root=root)
            else:
                self._leave_doc_branch()
                over_a_stop.clear(self)
                self.git("checkout", "-b", branch, base, root=root)
                ruled = None
            if ruled:
                self.log(f"[doc-phase] r{ds['run']} was over when the run "
                         "stopped — not dispatched again")
            verdict, session = ruled or self._doc_round(
                ds, reattach, doc_plan_doc, branch, base)
            # Before a question stops the run: what it committed on another
            # repo's base stands there, whoever writes the docs after it.
            self._credit_docs(ds, verdict)
            self._handle_executor_terminals(verdict, None)
            del ds["own"]
            ds.update(stage="landing", session=session,
                      ended_on=self._docs_ended_on(root, branch, base))
            self._save_state()

        self._land_docs(ds)

    def _ruled_docs(self, ds: dict) -> tuple[dict, str | None] | None:
        """The verdict and session of the doc-writer's round of the run `ds`
        where its history row says that it was over, and the driver was killed
        before it took down what the round had left (`own`). Its pages are on
        the doc branch and it reported them: nobody need write them again."""
        done = next((row for row in reversed(self.state["history"])
                     if row.get("role") == "doc-writer"), None)
        if ds.get("own", {}) is not None or done is None \
                or done.get("round") != ds["run"] \
                or self._pending_reattach("doc-writer", None):
            return None
        verdict = _read_json(self._doc_verdict_path(ds["run"]))
        return ((verdict, done.get("session")) if (verdict or {}).get(
            "outcome") == "done" else None)     # a question wants its answer

    def _doc_round(self, ds: dict, reattach: bool, doc_plan_doc: str,
                   branch: str, base: str) -> tuple[dict, str | None]:
        """The doc-writer's round on its branch, taken up again where a stop
        interrupted it (`reattach`): its verdict and session."""
        root = self.repo_root
        if not reattach:
            ds["phases"] = self._undocumented(ds)
        diff_rows = self._write_doc_diffs(ds)
        n = ds["run"]
        verdict_path = self._doc_verdict_path(n)
        try:
            plan_text = self.plan_path.read_text()
        except OSError:
            plan_text = ""
        # The code repos the writer has to leave as it found them, clean
        # and on their base (`_settle_doc_siblings`): one that was not
        # both before it started is not its doing, a shared one is every
        # session's, and the primary stands on the doc branch. Looked at
        # as each session starts, since a phase that ran after the last
        # one's may have brought a repo in; one that is taken up again
        # keeps its own.
        if not reattach or "watched" not in ds:
            ds["watched"] = [
                str(repo) for repo, at in self._touched_roots()
                if not self._is_shared(repo)
                and self._current_branch(repo) == at
                and not self._worktree_dirty(repo)]
        # The spec repo's HEAD at the first dispatch: AIWF-249, the writer
        # edits the spec repo on its base branch in the shared tree, so
        # its spec check runs over its own files against the tree as the
        # writer found it.
        if "spec_base" not in ds:
            ds["spec_base"] = self.git("rev-parse", "HEAD",
                                       root=self.spec_root)
        self._save_state()
        # Rendered before the writer starts, so a run that stalls in the
        # doc phase leaves a report that can be read.
        self._render_report()
        self._progress_start(
            "docs", n, run_tail.label("docs", n),
            why="Follows " + ", ".join(f"P{pid}" for pid in ds["phases"]))
        since = self.git("rev-parse", branch, root=root)
        before = (ds.get("own") or {}).get("commits") or []
        try:
            # What the round leaves is known as it ends, at a stop too,
            # and not while it runs (put_aside.py).
            ds["own"] = None
            self._save_state()
            verdict, session = self._spawn(
                "doc-writer",
                DOC_PHASE_PROMPT.format(
                    opening=(DOC_OPENING_AGAIN if ds["earlier"]
                             else DOC_OPENING).format(
                        slice_name=self.slice_name),
                    doc_plan_doc=doc_plan_doc,
                    again=self._doc_again(ds),
                    diff_rows="\n".join(diff_rows) or "  (no merged phase on record)",
                    slice_dir=self.slice_dir, plan_path=self.plan_path,
                    close_out_line=dispatch_line(self.report_path),
                    starts_line=self._starts_line(),
                    branch=branch, root=root, base_branch=base,
                    spec_root=self.spec_root,
                    spec_check=TOOLS_DIR / "spec_check.py",
                    spec_base=ds["spec_base"], verdict_path=verdict_path)
                + build_slice_digest(plan_text),
                self.repo_root, verdict_path, None, n, agent="doc-writer",
                display="doc-phase",
            )
            verdict = self._ensure_committed(None, "doc-writer", session,
                                             root, verdict, verdict_path)
        finally:
            ds["own"] = put_aside.own(self, root, branch, since,
                                      before if reattach else ())
            self._save_state()
        return verdict, session

    def _land_docs(self, ds: dict) -> None:
        """The run of the docs `ds` from its writer's end to its own. A stage
        of its own, so a stop or a crash on either side of the merge resumes
        into it: a branch that is gone was merged."""
        root, branch = self.repo_root, self._doc_branch()
        base = self._base_branch(root)
        self._assert_docs_whole(ds, root, branch, base)
        self._settle_doc_siblings(ds)
        self._land_doc_branch(ds, branch, base)
        ds["stage"] = "done"
        self._save_state()
        self._progress_done()

    def _docs_switched_off(self) -> None:
        """What a run of the docs that a stop cut short leaves, in a project
        that switched the phase off meanwhile. Docs whose writer was over
        land. Of a writer's round nothing is taken up, and since none will
        write its pages again they are put aside with whatever else is on the
        branch; the primary repo goes back to its base, which is what is gated
        and pushed."""
        ds = self.state.get("doc_phase") or {}
        if ds.get("stage") == "landing":
            self._land_docs(ds)
        elif ds.get("stage") == "writer":
            if self._pending_reattach("doc-writer", None):
                self._drop_reattach()
            if (ds.get("own") or {}).get("commits"):
                ds["own"] = None
            self._leave_doc_branch()

    def _doc_branch(self) -> str:
        return f"phase/{self.slice_num}-docs"

    def _leave_doc_branch(self) -> None:
        """The primary repo off the doc branch and on its base, for a
        doc-writer's round that is dispatched afresh: its branch is cut anew
        then, so what the last one committed there goes, and what it left
        uncommitted. A phase that runs first would commit that, and would be
        gated and reviewed on the doc branch where its Target is another repo.

        The pages go that the round's verdict lists, one that asked something
        among them. Whatever else is there is put aside (put_aside.py), or the
        base takes it, and so is what is uncommitted in a sibling, since
        neither that phase's writer nor the next doc-writer is to commit it as
        its own."""
        ds = self.state["doc_phase"]
        root = self.repo_root
        verdict = _read_json(self._doc_verdict_path(ds["run"]))
        put_aside.leave(self, "docs", root, self._doc_branch(),
                        self._base_branch(root), ds.get("own"),
                        self._listed(verdict),
                        cut=not _verdict_valid("doc-writer", verdict))
        for repo in map(Path, ds.get("watched") or ()):
            # a phase's own tree, whose round may be taken up, stays
            if not self._current_branch(repo).startswith(
                    f"phase/{self.slice_num}-P"):
                put_aside.tree(self, "docs", repo)
        put_aside.report(self)

    def _docs_ended_on(self, root: Path, branch: str,
                       base: str) -> str | None:
        """The branch the doc-writer left the primary repo on, None for its
        own and for the base, which both go out. A detached head that holds a
        commit neither has gets a branch: nothing else would name it."""
        on = self._current_branch(root)
        if on != "HEAD":
            return on if on not in (branch, base) else None
        if not self._docs_missing(root, "HEAD", base, branch):
            return None
        on = put_aside.branch_name(self, "docs", root)
        self.git("branch", on, "HEAD", root=root)
        return on

    def _docs_missing(self, root: Path, on: str, base: str,
                      branch: str | None = None) -> list[str]:
        """The commits `on` holds that neither `base` nor `branch`, where it
        is there, does, oldest first. One that was picked onto either is
        there, under another sha."""
        refs = [base, *([branch] if branch and self.git(
            "branch", "--list", branch, root=root) else [])]
        first, *others = [self.git(
            "rev-list", "--reverse", "--cherry-pick", "--right-only",
            f"{ref}...{on}", root=root).split() for ref in refs]
        return [sha for sha in first if all(sha in lacks for lacks in others)]

    def _assert_docs_whole(self, ds: dict, root: Path, branch: str,
                           base: str) -> None:
        """Before the docs land: nothing the doc-writer committed in the
        primary repo is on another branch alone, the one it ended on
        (`ended_on`), since the driver lands the doc branch and no other. The
        resume looks again. A branch that is gone by then was renamed back or
        dropped by hand."""
        on = ds.get("ended_on")
        if not on or not self.git("branch", "--list", on, root=root):
            return
        missing = self._docs_missing(root, on, base, branch)
        if not missing:
            return
        there = self.git("branch", "--list", branch, root=root)
        raise Bailout(
            "protocol_failure",
            details=f"the doc-writer left {root} on "
                    + (f"a detached head, now the branch {on}"
                       if on.startswith("aside/") else on)
                    + f", not {branch}"
                    + ("" if there else ", which is gone")
                    + f", and {len(missing)} commit(s) there are on neither "
                      f"{branch} nor {base}: "
                    + ", ".join(sha[:12] for sha in missing)
                    + (f". Take them into {branch}" if there
                       else f". Name {on} {branch} again")
                    + f", or give {on} another name to land the docs without "
                      "them, then resume")

    def _doc_run(self) -> dict:
        """The run of the doc phase to be in: the one on record, the next one
        where that is over and a phase merged since, or the slice's first."""
        ds = self.state.get("doc_phase")
        if isinstance(ds, dict):
            if ds["stage"] != "done" or not self._undocumented(ds):
                return ds
            ds = self._next_doc_run(ds)
        else:
            ds = {"run": 1, "stage": "writer", "session": None,
                  "phases": [], "rounds": 0, "commits": [], "earlier": []}
        self.state["doc_phase"] = ds
        self._save_state()
        return ds

    @staticmethod
    def _next_doc_run(ds: dict) -> dict:
        """The run after `ds`, which is over and joins `earlier`: its number,
        the phases it was handed, the count of the run's own rounds it was
        handed the commits of (`rounds`) and the commits it made."""
        done = {key: ds[key] for key in ("run", "phases", "rounds", "commits")}
        return {"run": ds["run"] + 1, "stage": "writer", "session": None,
                "phases": [], "rounds": 0, "commits": [],
                "earlier": [*ds["earlier"], done]}

    def _undocumented(self, ds: dict) -> list[str]:
        """The merged phases no earlier run of the doc phase was handed, in
        the order they merged, nor `ds` where it is over. After the first
        run, a phase that made no commit is not one of them: it landed
        nothing, and its `Review:` file gained no line."""
        over = [*ds["earlier"], *([ds] if ds["stage"] == "done" else [])]
        handed = {pid for run in over for pid in run["phases"]}
        return [pid for pid, ps in self.state["phases"].items()
                if ps.get("status") == "merged" and pid not in handed
                and not (over and ps.get("landed")
                         and ps["landed"].get("base")
                         == ps["landed"].get("head")
                         and not self._ledger_gained(pid, ps))]

    def _ledger_gained(self, phase_id: str, ps: dict) -> bool:
        """Whether merged phase `phase_id` made a commit outside its Target:
        one its writer reported, or one its `Review:` file names now and did
        not when the phase began, a line that names more than
        one among them. Read off the record and the file alone, no commit
        looked up (`_outside_commits`): the loop asks at every pass."""
        if ps.get("outside_commits"):
            return True
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            return False
        phase = next((p for p in phases if p.id == phase_id), None)
        listed = self._review_set_now(phase) if phase else None
        pairs, ambiguous = listed or ([], [])
        return bool(set(pairs) - self._review_set_start(ps)
                    or set(ambiguous) - self._review_set_ambiguous_start(ps))

    def _doc_verdict_path(self, run: int) -> Path:
        """Where the doc-writer of run `run` writes its verdict."""
        return self.slice_dir / (
            "doc_phase_result" + (f"_r{run}" if run > 1 else "") + ".json")

    def _credit_docs(self, ds: dict, verdict: dict) -> None:
        """Add to `ds`'s `commits` those its doc-writer's `verdict` reports
        outside the primary repo, whose doc branch says what was made there
        (`_land_doc_branch`). A commit is credited as reported and never by a
        range over a base, as an acceptance round's is (`_own_commits`,
        AIWF-285): other sessions commit to a shared repo's base while the
        writer works. An entry that names no commit the driver can read is
        logged."""
        listed = verdict.get("commits")
        if not isinstance(listed, list):
            self.log("doc phase: the doc-writer's verdict reported no "
                     "`commits` list — any commit it made outside "
                     f"{self.repo_root} is credited to nobody")
            return
        for entry in listed:
            found = self._reported_commit(entry)
            if isinstance(found, str):
                self.log("doc phase: the doc-writer reported "
                         f"{json.dumps(entry)[:120]} — {found}; it is "
                         "credited to nobody")
                continue
            made = {"repo": found[0], "sha": found[2]}
            if not self._is_primary(Path(found[0])) \
                    and made not in ds["commits"]:
                ds["commits"].append(made)

    def _settle_doc_siblings(self, ds: dict) -> None:
        """Before the docs land: each other code repo of the slice the writer
        found clean and on its base (`watched`) is so again, since the doc
        edits it makes there are commits on that base. Uncommitted work gets
        the commit nudge, whose commit joins those the verdict file reports.
        What is still uncommitted after it stops the run, and so does a
        checkout off its base: whatever the writer committed there would go
        out with no push. The resume looks again, and lands the docs."""
        for repo, base in self._touched_roots():
            if str(repo) not in ds.get("watched", ()):
                continue
            if self._worktree_dirty(repo):
                self._ensure_committed(None, "doc-writer", ds["session"], repo)
                given = _read_json(self._doc_verdict_path(ds["run"]))
                if isinstance(given, dict) and "commits" in given:
                    self._credit_docs(ds, given)
            cur = self._current_branch(repo)
            if cur != base and not self._docs_missing(repo, "HEAD", base):
                self.git("checkout", base, root=repo)
            elif cur != base:
                raise Bailout(
                    "protocol_failure",
                    details=f"the doc-writer left {repo} on {cur}, not {base} "
                            f"— take what it committed there into {base}, "
                            f"check {base} out, then resume")
        ds["watched"] = []
        self._save_state()

    def _in_landed(self, ranged: list[tuple[str, dict]], repo: str | Path,
                   sha: str) -> bool:
        """Whether one of the phases' landed ranges in `repo` carries
        `sha`."""
        root = Path(repo)
        return any(Path(landed["root"]).resolve() == root.resolve()
                   and self._work_is_in(landed["head"], sha, root)
                   and not self._work_is_in(landed["base"], sha, root)
                   for _, landed in ranged)

    def _doc_again(self, ds: dict) -> str:
        """DOC_PHASE_PROMPT's `{again}`: empty in the slice's first run of
        the doc phase; in a later one, which phases it is for and the commits
        the runs before it made."""
        if not ds["earlier"]:
            return ""
        rows = []
        for run in ds["earlier"]:
            for made in run["commits"]:
                subject = self.git("log", "-1", "--format=%s", made["sha"],
                                   root=Path(made["repo"]), check=False)
                rows.append(f"  - {made['repo']}: {made['sha'][:12]} {subject}"
                            .rstrip())
        return DOC_AGAIN_BLOCK.format(
            phases=_join([f"P{pid}" for pid in ds["phases"]]),
            rows="\n".join(rows) or "  (no commit on record)")

    def _doc_never_print(
            self, ranged: list[tuple[str, dict]]) -> dict[Path, list[str]]:
        """{a repo, resolved: the `Never print:` paths of every phase that
        landed there, one whose range a rewrite put off the record too}, in the
        order they merged. A path is relative to its phase's
        Target, so it is held out of that repo's sections alone; held out
        of all of them, because a later phase, a fix phase, a red phase or
        an acceptance round may touch the same file without the line."""
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            return {}
        held: dict[Path, list[str]] = {}
        roots = {pid: Path(landed["root"]) for pid, landed in ranged}
        for pid, ps in self.state["phases"].items():
            paths = phases[pid].never_print if pid in phases else None
            if not paths or ps.get("status") != "merged":
                continue
            if pid not in roots:    # its range is off the record: its Target's
                try:
                    roots[pid] = Path(self._resolve_target(
                        ps.get("target") or phases[pid].target).git_root)
                except (ValueError, Bailout):
                    continue
            mine = held.setdefault(roots[pid].resolve(), [])
            mine.extend(p for p in paths if p not in mine)
        return held

    def _write_doc_diffs(self, ds: dict) -> list[str]:
        """What this run of the doc phase, `ds`, writes from, one file per
        repo under `<slice>/doc_phase/`, a later run's under `r<N>/` there: a
        section per merged phase it is handed (`phases`) — `git diff --stat`
        at the top of each, then that phase's own diff. The slice's first run
        is handed all of it; a later one, what merged since.

        The ranges are the phases' own landed ranges, never the base branch
        since the slice began: in parallel lanes that range carries whatever
        the other lanes merged meanwhile. The spec repo's `slices/` tree is
        held out, so the driver's own run record and every other slice's
        folder stay out of the diff — and no range reaches the doc branch, so
        a redispatched writer's own commits never read as shipped work. A
        section per phase rather than one range per repo: once another lane's
        merges sit between this slice's commits, its phases' ranges are not
        contiguous.

        A phase's commits outside its Target are in too — those its writer
        reported and the pairs its
        `Review:` file gained since it began, the reviewer's set
        (`_outside_commits`), each a section after its repo's landings:
        Ansible slice 057's two runbook corrections were on the doc branch
        and in no section (AIWF-67). A repo no phase targets gets a file and
        a row saying nothing pushes a doc edit there, so a doc it needs goes
        in the close-out report.

        So are the slice's own commits after its phases — each commit the
        test-agent rounds and the full test run's test-fixer
        reported making, in its verdict's `commits`, and each the wrap-up
        landed (`_doc_dispatch_commits`), of the rounds no earlier run was
        handed (`rounds`) — in one section closing each repo's file, a block
        per commit headed by the commit and its maker (AIWF-260):
        PilotApp slice 066's tail reworded a schema on main, and the
        doc-writer found it by `git log`. A commit is credited by the sha
        its maker reported and nothing else, never by a range over the base
        (AIWF-285): in slice 072 other Pilot sessions committed to the
        shared spec tree inside the ranges of the run's own rounds,
        and some 3,200 lines of theirs were headed as the slice's, and in
        slice 069 the test round's rebase rewrote main under its own range,
        so its renumbering and its fixes were in no section.

        Returns the dispatch rows — the file and each phase's and commit's
        stat summary line, one row per repo; a repo whose phases all came
        out empty gets a row and no file, and a merged phase with no range
        on record gets a row of its own, as does a ledger line the driver
        cannot diff, a reported commit it cannot, and a round with no
        commits on record. The writer reads hunks by path from the file: in
        the sessions read, a per-file `git diff` past the tool's output
        limit was persisted and read back in two turns, and one 26 k-char
        diff was sliced three times.

        Every section is redacted (`_redact`, AIWF-51): slice 050's file
        carried five removed Secrets' CA keys and passwords to the writer.
        A section the redactor cannot redact stops the run before that
        repo's file is written. Every `Never print:` path a landed phase
        names is held out of each section of its repo's file, the commits'
        outside a Target and the reported ones' too (`_doc_never_print`), and
        out of a commit outside its Target the phase's own: until 0.10.147
        the doc-writer alone got those files in full. The folder ignores
        itself (`.gitignore`), so no `git add -A` in the spec repo commits
        a diff."""
        folder = self.slice_dir / "doc_phase"
        out_dir = folder / f"r{ds['run']}" if ds["run"] > 1 else folder
        out_dir.mkdir(parents=True, exist_ok=True)
        (folder / ".gitignore").write_text("*\n")
        only = set(ds["phases"])
        ranged, unranged = self._landed()
        # Per repo, each section's (header label, row label, base, head, what
        # is held out of it beside what is out of the whole file): the
        # landings in merge order, then the commits outside a Target.
        by_repo: dict[str, list[tuple[str, str, str, str, tuple]]] = {}
        for pid, landed in ranged:
            if pid in only:
                by_repo.setdefault(landed["root"], []).append(
                    (f"P{pid}", f"P{pid}", landed["base"], landed["head"],
                     ()))
        outside, unhandled = self._outside_commits(ranged, only)
        # Such a commit, or a reported one, joins the file of the repo a phase
        # landed in, matched resolved; a repo none landed in gets a file
        # after theirs.
        named: dict[Path, str] = {}
        for repo in by_repo:
            named.setdefault(Path(repo).resolve(), repo)
        for made in outside:
            by_repo.setdefault(named.setdefault(made.key, made.repo),
                               []).append(
                (made.label, made.tag, made.parent, made.sha, made.held))
        # Then the reported commits, whose blocks make the one section that
        # closes the file. One that comes out empty touched `slices/` alone:
        # no block, and no row says so.
        reported, unreported = self._doc_dispatch_commits(ranged, outside, ds)
        own = self._under_repos(reported, named)
        for repo in own:
            by_repo.setdefault(repo, [])
        targets = {Path(key).resolve() for key in self.state.get("bases", {})}
        held = self._doc_never_print(ranged)
        rows: list[str] = []
        held_rows: list[str] = []
        used: set[str] = set()
        for repo, items in by_repo.items():
            held_here = list(held.get(Path(repo).resolve(), []))
            sections: list[str] = []
            summaries: list[str] = []
            stubbed = 0
            for *_, held_too in items:
                held_here += [p for p in held_too if p not in held_here]
            for label, tag, base, head, _ in items:
                stat, diff, count = self._section_diff(repo, base, head,
                                                       held_here)
                if not stat:
                    if held_here and self._section_stat(repo, base, head):
                        held_rows.append(HELD_WHOLE_ROW.format(
                            what=label, repo=repo, base=base[:12],
                            head=head[:12]))
                    continue
                stubbed += count
                sections.append(
                    f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                    f"\n\n{stat}\n\n{diff}\n")
                summaries.append(f"{tag}: {stat.splitlines()[-1].strip()}")
            closing, blocks, count = self._own_commits_section(
                repo, own.get(repo, []), held_here)
            if closing:
                stubbed += count
                sections.append(closing)
                summaries += blocks.values()
            if not sections:
                ids = ", ".join(tag for _, tag, *_ in items)
                if ids:
                    rows.append(f"- {repo}: no changes ({ids})")
                continue
            name = Path(repo).name or "repo"
            n = 1
            while name in used:
                n += 1
                name = f"{Path(repo).name or 'repo'}-{n}"
            used.add(name)
            path = out_dir / f"{name}.diff"
            path.write_text("\n".join(sections))
            if stubbed:
                self.log(f"doc phase: {stubbed} Secret data line(s) stubbed "
                         f"in {path}")
            row = f"- {repo}: {path} ({'; '.join(summaries)})"
            if held_here:
                row += DOC_HELD_OUT.format(paths=", ".join(
                    f"`{p}`" for p in held_here))
            if Path(repo).resolve() not in targets:
                row += (" — no phase's Target: nothing pushes a doc edit "
                        "there, so a doc this needs goes in the close-out "
                        "report")
            rows.append(row)
        for pid in (p for p in unranged if p in only):
            rows.append(self._unranged_row(pid))
            self.log(f"doc phase: {rows[-1].removeprefix('- ')}")
        return rows + held_rows + unhandled + unreported

    # What the doc phase's diff files and a slice review's are made of alike.

    def _unranged_row(self, pid: str) -> str:
        """The dispatch row of merged phase `pid`, which has no landed range on
        record. What a rewrite made of its commits is on record all the same,
        its own or a later phase's (`history_rewrite.follow`)."""
        return (f"- P{pid}: merged with no range on record (an earlier plugin "
                "version, a resume past a crash at its merge, or its commits "
                "rewritten by hand) — "
                + ("what came into the base and no verdict names is in the "
                   "files above, a section per commit, this phase's changes "
                   "among it where they are there"
                   if any(at.found for at in slice_commits.made(self)) else
                   "its changes are not in the files above"))

    def _section_spec(self, repo: str, held: Sequence[str]) -> list[str]:
        """The pathspec a section over `repo` is diffed with: the workflow's
        bookkeeping (`_bookkeeping_pathspec`) and `held`'s paths out of it,
        and none where there is neither."""
        pathspec = self._bookkeeping_pathspec(Path(repo))
        excludes = [f":(exclude){p}" for p in held]
        return (["--", *(pathspec or ["."]), *excludes]
                if pathspec or excludes else [])

    def _section_stat(self, repo: str, base: str, head: str,
                      held: Sequence[str] = ()) -> str:
        """The `git diff --stat` that opens a section over `base..head`;
        empty where the range changed nothing but what is held out."""
        return self.git("diff", "--stat=100", f"{base}..{head}",
                        *self._section_spec(repo, held), root=Path(repo),
                        check=False)

    def _section_diff(self, repo: str, base: str, head: str,
                      held: Sequence[str],
                      phase_id: str | None = None) -> tuple[str, str, int]:
        """A section over `base..head` of `repo`: its stat
        (`_section_stat`), its diff redacted (`_redact`, whose bail
        `phase_id` rides) and how many Secret data lines were stubbed. No
        stat is no section, and nothing is diffed."""
        stat = self._section_stat(repo, base, head, held)
        if not stat:
            return "", "", 0
        diff, stubbed = self._redact(
            self.git_raw("diff", f"{base}..{head}",
                         *self._section_spec(repo, held), root=Path(repo),
                         check=False),
            base, head, Path(repo), phase_id)
        return stat, diff.rstrip("\n"), stubbed

    @staticmethod
    def _under_repos(commits: Sequence[OwnCommit],
                     named: dict[Path, str]) -> dict[str, list[OwnCommit]]:
        """`commits` by the repo whose file closes with them: the one
        `named` has under the commit's root, resolved, and a repo it does
        not have joins it under that root."""
        out: dict[str, list[OwnCommit]] = {}
        for commit in commits:
            out.setdefault(named.setdefault(
                Path(commit.repo).resolve(), commit.repo), []).append(commit)
        return out

    def _own_commits_section(
            self, repo: str, commits: Sequence[OwnCommit],
            held: Sequence[str]) -> tuple[str, dict[OwnCommit, str], int]:
        """The section that closes `repo`'s diff file: the run's own
        `commits` there, a block each, headed by the commit and its maker
        and diffed over its parent, `held`'s paths out of all of them.
        Beside it, each commit with a block and its summary in the repo's
        row, and how many Secret data lines were stubbed. A commit that
        comes out empty has no block, and with no block there is no
        section."""
        blocks: list[str] = []
        summaries: dict[OwnCommit, str] = {}
        stubbed = 0
        for commit in commits:
            base, head = commit.parent, commit.sha
            stat, diff, count = self._section_diff(repo, base, head, held)
            if not stat:
                continue
            stubbed += count
            blocks.append(
                f"commit {head[:12]}, made by {commit.who}: git diff "
                f"{base[:12]}..{head[:12]}\n\n{stat}\n\n{diff}\n")
            summaries[commit] = (f"{commit.tag} {head[:12]}: "
                                 f"{stat.splitlines()[-1].strip()}")
        section = (f"{repo} — {OWN_COMMITS_HEADER}\n\n" + "\n".join(blocks)
                   if blocks else "")
        return section, summaries, stubbed

    def _outside_commits(self, ranged: list[tuple[str, dict]],
                         only: set[str] | None = None,
                         who: str = "doc phase"
                         ) -> tuple[list[OutsideCommit], list[str]]:
        """The commits merged phases made outside their Targets, for the doc
        and slice review diff files: per phase in state order — of `only`,
        where given — the pairs its `Review:` file gained since the phase
        began, in ledger order, then those its writers' verdicts reported
        (`_keep_outside`, AIWF-342). A commit one of `ranged`'s ranges in that
        repo carries is left to that range's section, and one an earlier line
        named is not repeated. Apart, the dispatch rows of what the driver
        cannot diff — no checkout, no such commit, a root commit, a merge
        commit a writer reported, a report that names none, or more than one
        commit on a gained line, of which it found none itself — each logged
        under `who`. A plan that cannot
        be read holds no ledger."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            return [], []
        by_id: dict[str, Phase] = {}
        for phase in phases:
            by_id.setdefault(phase.id, phase)
        commits: list[OutsideCommit] = []
        rows: list[str] = []
        seen: set[tuple[Path, str]] = set()
        every = tuple(dict.fromkeys(
            path for pid, ps in self.state["phases"].items()
            if ps.get("status") == "merged" and pid in by_id
            for path in by_id[pid].never_print or ()))

        def take(phase: Phase, named: str, resolved: tuple[str, str, str],
                 found: bool = False) -> None:
            top, parent, sha = resolved
            key = Path(top).resolve()
            if (key, sha) in seen:
                return
            seen.add((key, sha))
            if not self._in_landed(ranged, top, sha):
                commits.append(OutsideCommit(
                    key, top, phase.id, named, parent, sha,
                    # whose work is in one that nobody named, nobody can say
                    every if found else tuple(phase.never_print or ()),
                    found))
        for pid, ps in self.state["phases"].items():
            phase = by_id.get(pid)
            if ps.get("status") != "merged" or phase is None \
                    or (only is not None and pid not in only):
                continue
            listed, ambiguous = self._review_set_now(phase) or ([], [])
            start = self._review_set_start(ps)
            for clone, sha in listed:
                if (clone, sha) in start:
                    continue
                resolved = self._ledger_commit(clone, sha)
                if isinstance(resolved, str):
                    rows.append(f"- P{pid}: {clone} {sha} in {phase.review} — "
                                f"{resolved}, so its changes are not in the "
                                "files above")
                    self.log(f"{who}: P{pid} ledger {phase.review}: "
                             f"{clone} {sha} — {resolved}; its changes are "
                             "not in the diff files")
                    continue
                take(phase, f"ledger {phase.review}", resolved)
            for entry in ps.get("outside_commits") or ():
                resolved = self._reported_commit(entry)
                if isinstance(resolved, str):
                    what = (f"{entry['repo']} {entry['sha']}"
                            if _commit_entry(entry)
                            else json.dumps(entry)[:120])
                    rows.append(self._lost_commit(OwnCommit(
                        "", f"P{pid}, a commit its writer reported outside "
                            "its Target", "", "", what, lost=resolved), who))
                else:
                    take(phase, "", resolved, bool(entry.get("unreported")))
            start_unclear = self._review_set_ambiguous_start(ps)
            for clone, shas in ambiguous:
                if (clone, shas) in start_unclear or any(
                        made.sha.startswith(sha) for made in commits
                        for sha in shas):
                    continue
                rows.append(
                    f"- P{pid}: {phase.review} names more than one commit "
                    f"for {clone} on one line ({', '.join(shas)}) — the "
                    "driver cannot tell which is the phase's, so none of "
                    "them is in the files above")
                self.log(f"{who}: P{pid} ledger {phase.review} names more "
                         f"than one commit for {clone} on one line "
                         f"({', '.join(shas)}); none of them is in the diff "
                         "files")
        return commits, rows

    def _ledger_commit(self, clone: str,
                       sha: str) -> tuple[str, str, str] | str:
        """A ledger pair as the doc diff reads it — (the clone's git root,
        the commit's parent, the commit's full sha) — or why it cannot be:
        a path that is no checkout (a missing one included: git cannot run
        there at all), a sha the clone does not have, or a root commit."""
        if not Path(clone).is_dir():
            return "not a git checkout"
        top = self.git("rev-parse", "--show-toplevel", root=Path(clone),
                       check=False)
        if not top:
            return "not a git checkout"
        full = self.git("rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}",
                        root=Path(top), check=False)
        if not full:
            return "no such commit there"
        parent = self.git("rev-parse", "--verify", "--quiet", f"{full}^",
                          root=Path(top), check=False)
        if not parent:
            return "a root commit, with no parent to diff against"
        return top, parent, full

    def _doc_dispatch_commits(
            self, ranged: list[tuple[str, dict]],
            outside: list[OutsideCommit], ds: dict,
    ) -> tuple[list[OwnCommit], list[str]]:
        """The slice's own commits after its phases (`_own_commits`) for the
        closing section of the doc diff files of `ds`, one a phase made
        `outside` its Target left to its own section: those of the rounds on record that the run
        of the doc phase before it was not handed, their count kept in its
        `rounds`. Apart, the dispatch rows of what the driver cannot
        credit, each logged: an entry it cannot diff (`_lost_commit`), and a
        round with no `commits` on record — it handed back no verdict, or an
        earlier plugin version recorded it — or whose verdict carried no
        list."""
        listed = {(made.key, made.sha) for made in outside}
        commits: list[OwnCommit] = []
        rows: list[str] = []
        lost = "any commit it made is not in the files above"
        rounds = self._own_commits(ranged)
        since = ds["earlier"][-1]["rounds"] if ds["earlier"] else 0
        ds["rounds"] = len(rounds)
        for tag, rec, made in rounds[since:]:
            if "commits" not in rec:
                rows.append(f"- {tag}: no commits on record (the round handed "
                            "back no verdict, or an earlier plugin version "
                            f"recorded it) — {lost}")
                self.log(f"doc phase: {tag} has no commits on record — any "
                         "commit it made is not in the diff files")
            elif not isinstance(rec["commits"], list):
                rows.append(f"- {tag}: its verdict reported no `commits` list "
                            f"— {lost}")
                self.log(f"doc phase: {tag}'s verdict reported no `commits` "
                         "list — any commit it made is not in the diff files")
            for commit in made:
                if commit.lost:
                    rows.append(self._lost_commit(commit, "doc phase"))
                elif (Path(commit.repo).resolve(), commit.sha) not in listed:
                    commits.append(commit)
        return commits, rows

    def _lost_commit(self, commit: OwnCommit, who: str) -> str:
        """The dispatch row of a reported commit the driver cannot diff,
        logged under `who`."""
        self.log(f"{who}: {commit.tag}: {commit.name} — {commit.lost}; its "
                 "changes are not in the diff files")
        return (f"- {commit.tag}: {commit.name} — {commit.lost}, so its "
                "changes are not in the files above")

    def _own_commits(
            self, ranged: list[tuple[str, dict]],
    ) -> list[tuple[str, dict, list[OwnCommit]]]:
        """The slice's own commits after its phases, per round in dispatch
        order (`_base_dispatch_log`): (its tag, its record, an OwnCommit per
        entry of the `commits` its verdict reported), none where the record
        has no such list. The doc phase's diff files close with them, and a
        slice review's with those no earlier one was handed.

        A commit is credited by the sha the round reported and nothing else
        (AIWF-285). No range over the base, no HEAD compared: in PilotApp
        slice 072 other Pilot sessions committed to the shared spec tree
        inside the ranges of the run's own rounds, and those ranges
        headed some 3,200 lines of theirs as the rounds' own; in slice 069
        the test round rebased main onto origin, its range
        no longer started on its end's history, and its renumbering commit
        and its two fixes were left out — a range that took them in would
        have taken origin's 34 commits by others with them. Nor is a
        reported commit held to be on the base: slice 069's tail reported
        a commit the rebase rewrote after it, and that commit still shows
        the change that shipped.

        An entry is resolved as a ledger pair is (`_ledger_commit`), and
        one the driver cannot diff says why (`lost`): no checkout, no such
        commit, a root commit, a merge commit — whose diff against its first
        parent would carry the branch it brought in — or an entry that names
        no repo and sha. A commit one of `ranged`'s ranges in that repo
        carries, or one an earlier entry named, is not repeated."""
        seen: set[tuple[Path, str]] = set()
        rounds: list[tuple[str, dict, list[OwnCommit]]] = []
        for who, tag, rec in self._base_dispatch_log():
            made: list[OwnCommit] = []
            rounds.append((tag, rec, made))
            reported = rec.get("commits")
            for entry in reported if isinstance(reported, list) else ():
                resolved = self._reported_commit(entry)
                if isinstance(resolved, str):
                    repo, sha = ((entry["repo"], entry["sha"])
                                 if _commit_entry(entry) else ("", ""))
                    made.append(OwnCommit(
                        who, tag, repo, sha, lost=resolved,
                        name=(f"{repo} {sha}" if sha
                              else json.dumps(entry)[:120])))
                    continue
                top, parent, sha = resolved
                key = Path(top).resolve()
                if (key, sha) in seen:
                    continue
                seen.add((key, sha))
                if self._in_landed(ranged, top, sha):
                    continue
                made.append(OwnCommit(who, tag, top, sha, f"{top} {sha}",
                                      parent))
        return rounds

    def _reported_commit(self, entry: object) -> tuple[str, str, str] | str:
        """An entry of a round's reported `commits` as the diff files read it
        — (the repo's git root, the commit's parent, its full sha), as
        `_ledger_commit` resolves a ledger pair — or why it cannot be: that
        function's reasons, an entry that is no {repo, sha} pair, or a
        merge commit."""
        if not _commit_entry(entry):
            return "unreadable: not a repo's path and a commit's sha"
        resolved = self._ledger_commit(entry["repo"], entry["sha"])
        if isinstance(resolved, str):
            return resolved
        top, _, sha = resolved
        if self.git("rev-parse", "--verify", "--quiet", f"{sha}^2",
                    root=Path(top), check=False):
            return ("a merge commit, whose diff would carry the branch it "
                    "brought in")
        return resolved

    def _base_dispatch_log(self) -> list[tuple[str, str, dict]]:
        """This run's own rounds on the base branches, in dispatch order, as
        (who, tag, its record, whose `commits` the diff files credit): the
        test agent's rounds, the test-fixer's on a red of the full test
        run and the wrap-up that landed (`_base_dispatch`)."""
        out: list[tuple[str, str, dict]] = []
        for rec in self.state.get("base_dispatches") or []:
            if not isinstance(rec, dict):
                continue
            n = rec.get("round")
            if rec.get("role") == "test-agent":
                out.append((f"the test agent (acceptance r{n})",
                            f"acceptance r{n}", rec))
            elif rec.get("role") == "test-fixer":
                out.append((f"the test-fixer on a full test run's red (r{n})",
                            f"test-fixer r{n}", rec))
            elif rec.get("role") == "wrap-up":
                out.append(("the wrap-up", "wrap-up", rec))
        return out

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
        `reused` maps the command to it. The row's `test_counts` is what
        each `test` that ran counted in its own output, where any counted
        (D7).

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
        reused: dict[str, str] = {}
        ran: list[tuple[list[str], str, str]] = []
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
        outcomes: dict[str, str] = {}
        counts: list[dict] = []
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
        try:
            with open(log_path, "w") as log_file:
                for verb, component in ((v, c) for v in SWEEP_VERBS
                                        for c in components
                                        if within is None or c in within):
                    argv = ["kc", "project", verb, "--project", component]
                    cmd = " ".join(argv)
                    if cmd in (older or {}):
                        log_file.write(f"$ {cmd} → not run: its red is not "
                                       f"these commits' ({older[cmd]})\n")
                        outcomes[cmd] = "older"
                        continue
                    if at is not None:
                        log_file.flush()
                        at.update(cmd=cmd, start=_file_size(log_path))
                    outcomes[cmd] = self._doc_gate_cmd(
                        argv, verb, component, rulings, log_file, log_path,
                        tree=tree, reused=reused, counts=counts,
                        **({"over": over} if over is not None else {}),
                        **({"listed": True} if at is not None else {}),
                        **({} if self._is_primary(root) else {"root": root}))
                    if cmd not in reused:
                        ran.append((argv, outcomes[cmd], str(log_path)))
                    if outcomes[cmd] == "red":
                        break
        finally:
            # On a stop too, a timeout or a kill: the gate that runs next
            # on this tree takes what went green before it.
            selected = [r for r in ran
                        if over is not None and " ".join(r[0]) in over.cmds]
            self._note_greens(root, tree,
                              [r for r in ran if r not in selected],
                              f"{role} r{n}")
            self._note_selected(ds, root, tree, selected, f"{role} r{n}")
        seen = set(outcomes.values())
        outcome = ("red" if "red" in seen
                   else "green" if "green" in seen else "nothing_ran")
        duration_s = int(time.monotonic() - t0)
        tail = ""
        try:
            lines = [ln for ln in log_path.read_text().splitlines()
                     if ln.strip()]
            tail = lines[-1] if lines else ""
        except OSError:
            pass
        extra = {**({} if self._is_primary(root) else {"repo": str(root)}),
                 **({"reused": reused} if reused else {}),
                 **({"older": older} if older else {}),
                 **({"test_counts": counts} if counts else {})}
        by = {cmd: over.cmds[cmd] for cmd, o in outcomes.items()
              if over is not None and cmd in over.cmds
              and o in ("green", "red")}
        if by:
            extra["selection"] = {"repo": str(root.resolve()),
                                  "cmds": list(by), "by": by}
        red = next((cmd for cmd in by if outcomes[cmd] == "red"), None)
        if red is not None:
            ds["gate_red"] = {"cmd": red, "log": str(log_path),
                              "copied": list(over.copied)}
            self._save_state()
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra=extra or None, started_at=started)
        self._keep_gate(role, row, log_path)
        # Each command by its outcome, then the runs whose greens stood for
        # the others: the line that shows what the gate left out.
        by_outcome: dict[str, list[str]] = {}
        for argv, o, _ in ran:
            by_outcome.setdefault(o, []).append(
                f"{argv[4]} {argv[2]}" + self._selected_said(argv, over))
        by_run: dict[str, list[str]] = {}
        for cmd, run in reused.items():
            _, _, verb, _, component = cmd.split()
            if over is not None and cmd in over.greens \
                    and over.greens[cmd]["run"] == run:
                run += ", a selection"
            by_run.setdefault(run, []).append(f"{component} {verb}")
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s)"
                 + ("" if self._is_primary(root) else f" in {root.name}")
                 + " — "
                 + "; ".join(
                     [f"{', '.join(names)} → {GATE_OUTCOME_LABELS.get(o, o)}"
                      for o, names in by_outcome.items()]
                     + (["not run, an earlier green standing: "
                         + "; ".join(f"{', '.join(names)} ({run})"
                                     for run, names in by_run.items())]
                        if reused else [])))
        return outcome != "red", log_path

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
        run is `since`; `paths` counts them. That green counts from the run's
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
                     every_changed_file(Path(repo), old, tree)}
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
        `reused` maps the command to the run. A `test` that ran adds to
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
                and (own := over.greens.get(cmd)) and own["tree"] == tree:
            found = {**own, "why": "over a selection, on the same tree"}
        if found is not None:
            log_file.write(f"$ {' '.join(argv)} → not run: "
                           f"{self._earlier_said(found)}\n")
            if reused is not None:
                reused[" ".join(argv)] = found["run"]
            return found["outcome"]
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

    # -- a red gate over a selection, measured (AIWF-345) ----------------------

    def _commit_of(self, root: Path, tree: str) -> str | None:
        """A commit of `tree`, the tree of a green in the repo at `root`, for
        a worktree to be added at: the last sweep's own where that is its
        tree, else one on no branch, HEAD its parent. None, logged, where git
        makes none."""
        swept = ((self.state.get("gate_sweep") or {}).get("commits")
                 or {}).get(str(root))
        try:
            if swept and self.git("rev-parse", f"{swept}^{{tree}}",
                                  root=root) == tree:
                return swept
            return self.git("commit-tree", tree, "-p", "HEAD", "-m",
                            f"slice {self.slice_num}: the tree of a full "
                            "green, for a measurement", root=root)
        except Bailout as e:
            self.log("[delivery] the red not measured — no commit of the "
                     f"last green tree {tree[:12]}: "
                     f"{' '.join(e.details.split())[:300]}")
            return None

    def _measure_doc_red(self, ds: dict, gate_log: Path,
                         root: Path | None = None, **gate) -> dict | None:
        """The measurement of the red gate of Delivery's logged in `gate_log`,
        in the repo at `root`, the primary where that is None, before
        its fix round, where what went red is a `test` over a selection; None
        for any other red, which goes to its fix round as it is. `gate` is
        what that gate ran with (`_run_doc_gate`), for its second run.

        It is a red phase gate's (`_measure_red`), with the tree of the
        suite's last full green in the merge base's place, since that is what
        the selection was taken from. The failing tests the gate listed run
        alone, on the tree and on that one, and each is placed by the two
        (`placed_test`). Where they cannot say (`red_tests`, `rerun_reds`), the
        selection runs again on both, over the red gate's paths. On the tree
        that is the gate itself (`_run_doc_gate`), which takes every green it
        had; so it is, too, where every failing test is older than the
        commits, since the gate then still owes its green.

        `older` is a red the last green tree has as well while the gate's
        second run is green: the suite's, not the commits'. Any other is the
        commits', a red that passed once more included.

        Kept in the record's `measurements`: `round`, the `red` command,
        `since`, the run whose full green it is held against, and `base_sha`,
        its tree's commit; `tests`, each with its outcome on `tree` and `base`
        and where it is `placed`, null where they could not be measured
        alone, `full_runs` then saying why; `list`, the file they ran by,
        where the run on the tree measured; `regate` and `base`, the
        command's own outcome on the two trees where it ran again there, and
        `passed`, whether that second gate was green; `logs`, `copied`,
        `older` and the `text` the fix round reads
        (`doc_measurement_text`)."""
        found = ds.get("gate_red") or {}
        cmd = found.get("cmd")
        selection = (ds.get("gate_selection") or {}).get(cmd)
        if not selection or found.get("log") != str(gate_log):
            return None
        sibling = {} if root is None else {"root": root}
        root = Path(root or self.repo_root)
        sha = self._commit_of(root, selection["tree"])
        if sha is None:
            return None
        kept = ds.setdefault("measurements", [])
        r = len(kept) + 1
        argv = cmd.split()
        target = ResolvedTarget(gate_cmd_key(argv)[0], "project", root, argv,
                                root)
        logs = {"gate": str(gate_log)}

        def log_of(what: str) -> Path:
            logs[what] = str(self.slice_dir / (
                f"delivery_measure_{root.name}_r{r}_{what}.log"))
            return Path(logs[what])

        self.log(f"[delivery] the red measured first — `{cmd}` again on the "
                 f"tree and on {sha[:12]}, the tree of its last full green "
                 f"({selection['since']})")
        path, names, why = red_tests(cmd, gate_log)
        on: dict[str, set[str]] = {}
        for where, place in (("tree", "the tree"),
                             ("base", "the last green tree")):
            if why:
                break
            log_path = log_of(f"rerun_{where}")
            if where == "tree":
                with open(log_path, "w") as log_file:
                    outcome = self._base_cmd(cmd, root, "HEAD", log_file,
                                             log_path, path, base="the tree")
            else:
                outcome = self._base_run(DOC_GATE, target, sha, [cmd],
                                         log_path, {cmd: path}).get(cmd)
            reds, why = rerun_reds(cmd, outcome, log_path, names)
            if reds is None:
                why = f"its failing tests alone on {place} {why}"
            else:
                on[where] = reds
        tests = None if why else [
            {"test": name,
             **{w: "red" if name in on[w] else "green" for w in on},
             "placed": placed_test(name in on["tree"], name in on["base"])}
            for name in names]
        placed = placed_command(tests) if tests else None
        if why:
            self.log(f"[delivery] `{cmd}` measured by its selection again: "
                     f"{why}")
        passed, regate, base = False, None, None
        at: dict = {}
        if tests is None or placed == "older":
            passed, regate_log = self._run_doc_gate(
                ds, at=at, **{**gate, **sibling, **self._red_doc_selection(ds)})
            logs["regate"] = str(regate_log)
            regate = "red" if not passed and at["cmd"] == cmd else "green"
        if tests is None:
            base = self._base_run(
                DOC_GATE, target, sha, [cmd], log_of("base"),
                selection=selection,
                tree={cmd: tree_run(cmd, (gate_log, regate_log))}).get(cmd)
        m = {"round": r, "red": cmd, "since": selection["since"],
             "base_sha": sha, "tests": tests,
             **({"full_runs": why} if why else {}),
             "list": str(path) if "tree" in on else None,
             "regate": regate, "base": base, "passed": passed, "logs": logs,
             **({"met": [at["cmd"], str(regate_log), at.get("start", 0)]}
                if regate == "green" and not passed else {}),
             "copied": found.get("copied") or [],
             "older": passed and (placed == "older" or base in MAYBE_OLDER)}
        m["text"] = doc_measurement_text(m, selection)
        kept.append(m)
        self._save_state()
        self.log(f"[delivery] measured: {m['text']}")
        return m

    def _report_older_doc_red(self, m: dict, root: Path | None = None,
                              asked: bool = False) -> None:
        """The close-out entry of a red of Delivery's gate in `root` older
        than the commits it gates (`_measure_doc_red`), as a phase gate's is
        (`_report_older_red`). `asked` where the gate does not go on over it by
        itself: the suite had its red phase, so the operator is asked."""
        repo = Path(root or self.repo_root).name
        suite = f"{repo}/{gate_cmd_key(m['red'].split())[0]}"
        sha, logs = m["base_sha"], m["logs"]
        headline = (f"{suite}'s tests went red before the push and on the tree "
                    "of their last full green alike, and green on the gate's "
                    "second run")
        if find_by_headline(self.slice_dir, "defect", headline):
            self.log(f"[delivery] the close-out report already says {suite}'s "
                     "red is older than the commits — no second entry")
            return
        tests = [t["test"] for t in m["tests"] or ()]
        what = (f"Its failing {'test was' if len(tests) == 1 else 'tests were'}"
                f" {_ticked(tests)}, run alone there" if tests
                else "The same selection of its tests ran there")
        self._report(
            "defect", headline,
            f"The gate before the push went red on `{m['red']}` in {repo}. "
            f"{what}: red on "
            f"{sha}, the tree {m['since']} had the whole suite green on, so "
            "the red is older than the commits the gate was on. The gate then "
            "went green on its second run, on the same tree. "
            + ("The suite had its red phase by then, so whether the slice went "
               "on over it was the operator's to say.\n\n" if asked else
               "No fix round ran, and the slice went on to its push.\n\n")
            +
            f"- the gate's run: {logs['gate']}\n"
            f"- its second run: {logs['regate']}\n"
            "- the run on the last green tree: "
            f"{logs.get('rerun_base') or logs.get('base')}",
            consequence="the suite can go red at random — in a phase gate, a "
                        "full test run or CI — until those tests are deterministic"
                        + ("." if asked else
                           "; this slice went on past it, the gate green on "
                           "its second run."),
            provenance="witnessed — the gate before the push, measurement "
                       f"{m['round']}",
            proposal=f"card: make the tests of {suite} deterministic — red on "
                     f"{sha[:12]}, a tree the whole suite was green on, from "
                     "the runs above",
            labels={**FLAKE_LABELS, "repo": repo})

    def _land_doc_branch(self, ds: dict, branch: str, base: str) -> None:
        """Merge the doc branch into the base, a fast-forward and local:
        nothing is pushed here. A base that a stop let move, a commit made by
        hand meanwhile, has the branch rebased onto it first. No branch is one
        merged before a crash.

        The branch is the writer's own, so what it holds over the base is what
        this run of the doc phase, `ds`, committed in the primary repo,
        whatever its verdict reports there: a rebase gives those commits new
        shas. It goes on record before the merge, which leaves no range to
        read it off."""
        root = self.repo_root
        if self._worktree_dirty(root):
            raise Bailout(
                "protocol_failure",
                details="worktree dirty at doc landing — an agent left "
                        "changes outside its commit boundary")
        if not self.git("branch", "--list", branch, root=root):
            return
        self.git("checkout", branch, root=root)
        try:
            self.git("rebase", base, root=root)
        except Bailout:
            self.git("rebase", "--abort", root=root, check=False)
            raise Bailout(
                "blocked",
                details=f"the doc branch {branch} does not rebase cleanly "
                        f"onto {base} — resolve by hand, then resume",
            ) from None
        made = self.git("rev-list", "--reverse", f"{base}..{branch}",
                        root=root).split()
        if made:
            ds["commits"] = [
                *({"repo": str(root), "sha": sha} for sha in made),
                *(c for c in ds["commits"]
                  if not self._is_primary(Path(c["repo"])))]
            self._save_state()
        self.git("checkout", base, root=root)
        self.git("merge", "--ff-only", branch, root=root)
        self.git("branch", "-D", branch, root=root)
        self.log(f"[doc-phase] merged into {base} — it goes out with the "
                 "slice's push")

    # -- the wrap-up -----------------------------------------------------------

    def _wrap_up_waits(self) -> bool:
        """Whether the close-out report holds anything for the wrap-up: a
        live entry, since what it does first is reconcile the report. A
        report that cannot be read counts as holding one: the stage then
        records that as its soft failure, rather than the run passing it by
        without a word."""
        try:
            return has_live_entries(self.slice_dir)
        except ReportError as e:
            self.log(f"[wrap-up] the close-out report could not be read ({e})")
            return True

    def _wrap_up_branch(self) -> str:
        return f"phase/{self.slice_num}-wrap-up"

    def _wrap_up(self) -> None:
        """The wrap-up, once a run, after the slice review and before the doc
        phase: one `dev:wrap-up` session reconciles the close-out report and
        works through what it holds, its commits on branches of its own
        (`phase/<NNN>-wrap-up`) cut from each base; the driver gates them
        there and fast-forwards the bases, locally, or leaves them out whole.
        run-loop.md § Wrap-up is the contract, and
        `_wrap_up_run` and `_wrap_up_land` its steps.

        **The wrap-up is never a reason to stop a run.** A soft failure — the
        session timed out, wrote no verdict or an invalid one, answered
        `blocked`, left changes uncommitted or committed outside its
        branches, or a gate is red by its commits — and equally any error
        the driver meets on the way (a git call that fails, the spec tree
        off its base, a report that cannot be read, a bug here) ends the stage one
        way (`_wrap_up_leave_out`): no commit of it reaches a base, in any
        repo; the store and the criteria go back to where they stood; one
        event is entered; and the run goes on. What that leaves undecided of
        what is owed before the push, the driver holds (owed.py). No Bailout
        leaves this method but one: a gate's `service_oom_killed` (AIWF-259),
        since a container killed for memory under the wrap-up's gate is the
        operator's to give more, and leaving the commits out over it would
        lose them. An interrupt goes past it, as it does anywhere. Either way
        the state is left as it stood, and the resume starts the stage over
        (`_resume_wrap_up`).

        The record is state.json's `wrap_up`, whose `outcome` says the stage
        is over: `landed`, `left_out`, or `skipped` where the report held no
        live entry."""
        wu = self.state.get("wrap_up")
        wu = wu if isinstance(wu, dict) else {}
        if wu.get("outcome"):
            return
        fresh = {"outcome": None, "reason": None, "session": None,
                 "entries": [], "store": None, "repos": {},
                 "gate_runs": wu.get("gate_runs", 0)}
        if not self._wrap_up_waits():
            self.log("[wrap-up] the close-out report holds no live entry — "
                     "skipped")
            self.state["wrap_up"] = {**fresh, "outcome": "skipped"}
            self._save_state()
            self._finish_unrun("wrap-up")
            return
        self.state["wrap_up"] = fresh
        self.state["run_phase"] = "wrap-up"
        self._save_state()
        self._wrap_up_stage(fresh, {"watch": {}, "guard": {}})

    def _resume_wrap_up(self) -> None:
        """A resume's first work on a wrap-up a stop interrupted, before a
        phase the plan gained can run: one whose gates were green is landed,
        and any other is undone (`_wrap_up_clean_slate`), for the stage to
        start over when the run gets to it. First, so that the phase is cut
        from a base with no wrap-up checked out over it, and its agents read a
        report and criteria with no half of one in them."""
        wu = self.state.get("wrap_up")
        if not isinstance(wu, dict) or wu.get("outcome") or "store" not in wu:
            return
        self._assert_readable()
        if wu.get("green"):
            self.log("[wrap-up] its gates were green when the run stopped — "
                     "it lands")
            ctx: dict = {"watch": {}, "guard": {}}
            for key, info in wu["repos"].items():
                root = Path(key)
                base = self._base_branch(root)
                now = self.git("rev-parse", base, root=root)
                ctx["watch"][key] = {"root": root, "expected": base,
                                     "dirty": self._worktree_dirty(root)}
                # A leave-out undoes the wrap-up's own merge and nothing a
                # hand put on the base while the run stood stopped.
                ctx["guard"][(key, base)] = (
                    info["base"] if now == info["head"] else now)
            self._wrap_up_stage(wu, ctx)
            return
        self._wrap_up_clean_slate(wu)
        self.state["wrap_up"] = {"gate_runs": wu.get("gate_runs", 0)}
        self._save_state()

    def _assert_readable(self) -> None:
        """Stops a resume that would take back what an interrupted wrap-up
        wrote where the report's store or verification.json does not read. A
        hand edit over the stop does that with one comma, and to put the file
        back whole, as a broken one a wrap-up left at its own end is
        (`take_back`), would lose everything written there since."""
        broken = take_back.unreadable(self.slice_dir)
        if broken:
            raise Bailout(
                "protocol_failure",
                details=f"{broken}. An interrupted wrap-up wrote there too, "
                        "and its part cannot be told from what was written "
                        "over the stop until the file reads. Put it right by "
                        "hand, then resume: nothing in it was changed.")

    def _wrap_up_stage(self, wu: dict, ctx: dict) -> None:
        """The stage from where its record `wu` stands to its outcome
        (`_wrap_up` has the rule), then the report rendered and committed.
        `ctx` is what the leave-out needs to undo, filled in as the steps go:
        the branch each tree must stand on after the session (`watch`), and
        every ref no commit of the wrap-up may reach before it lands
        (`guard`)."""
        self._progress_start("wrap-up", 1, run_tail.label("wrap-up"))
        try:
            if not wu.get("green"):
                self._wrap_up_run(wu, ctx)
            self._wrap_up_land(wu)
        except Exception as e:
            if isinstance(e, Bailout) and e.reason == "service_oom_killed":
                self.log("[wrap-up] stopped for the operator, not left out: "
                         "the resume starts the stage over")
                raise
            reason = (e.reason if isinstance(e, WrapUpLeftOut)
                      else e.details if isinstance(e, Bailout)
                      else f"{type(e).__name__}: {e}")
            try:
                self._wrap_up_leave_out(wu, ctx, reason)
            except Exception as e2:
                self.log(f"[wrap-up] the leave-out did not finish "
                         f"({type(e2).__name__}: {e2})")
                if wu.get("outcome") is None:
                    wu["reason"] = wu.get("reason") or reason
                    self._wrap_up_decide(wu, "left_out")
        self._render_report()
        try:
            self._commit_report(f"slice {self.slice_num}: close-out report "
                                "after the wrap-up")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] close-out report not committed ({why})")
        owed.stamp(self)
        self._progress_done()

    def _wrap_up_run(self, wu: dict, ctx: dict) -> None:
        """The stage up to a green gate (`green`), in order; a soft failure
        raises WrapUpLeftOut for `_wrap_up_stage` to end the stage with."""
        label = "[wrap-up]"

        # 1. What it is given to answer for: its work list, and what is owed
        # before the push and Acceptance. The rest of the report it only
        # reconciles.
        try:
            wu["entries"] = list(dict.fromkeys(
                entry["id"] for entry, _ in (
                    *worklist(self.slice_dir),
                    *owed_before_push(self.slice_dir),
                    *owed_before_test(self.slice_dir))))
        except ReportError as e:
            raise WrapUpLeftOut(f"its work list could not be read ({e})") from None
        self._save_state()

        # 2. Where the store and the criteria stood: whatever they hold
        # uncommitted is committed first, so that one commit is what a soft
        # failure takes them back to — with every entry the run's agents
        # appended before the wrap-up in it.
        wu["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the wrap-up",
            also=(self.verification_path,))
        self._save_state()

        # 3. The branches, cut in trees that hold nothing of somebody else's,
        # which the wrap-up would carry into its commits or the driver discard
        # after it. Every base that is this run's alone is guarded
        # (`_unshared_roots`) — held repos too, since the wrap-up may not
        # touch them either — and each tree's post-session branch noted.
        over_a_stop.clear(self)
        branch = self._wrap_up_branch()
        repos = self._wrap_up_repos(self._held_roots())
        for root, base in self._unshared_roots():
            ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                       root=root)
        for root, base in repos:
            ctx["watch"][str(root)] = {"root": root, "expected": base,
                                       "dirty": self._worktree_dirty(root)}
        for root, _ in self._unshared_roots():
            ctx["watch"].setdefault(str(root), {
                "root": root, "expected": self._current_branch(root),
                "dirty": self._worktree_dirty(root)})
        for root, base in repos:
            # one the clean slate could not undo
            put_aside.leave(self, "wrap-up", root, branch, base, None)
            sha = self.git("rev-parse", base, root=root)
            self.git("checkout", "-b", branch, sha, root=root)
            wu["repos"][str(root)] = {"branch": branch, "base": sha,
                                      "head": None}
            self._save_state()
            self.log(f"{label} {branch} cut in {root.name} from {base} "
                     f"({sha[:12]})")

        # 4. The dispatch. The spec tree stands on its base, where the
        # session commits the store, as every agent does.
        verdict_path = self.slice_dir / "wrap_up_result.json"
        try:
            why = self._dispatch_wrap_up(
                self._wrap_up_prompt(repos, branch, verdict_path),
                verdict_path, wu)
        finally:
            # At a stop too: a criterion changed after this is not its own,
            # nor is a commit or an edit in a repo.
            for key, info in wu["repos"].items():
                info["own"] = put_aside.own(self, Path(key), branch,
                                            info["base"])
            self._note_criteria(wu)

        # 5. After the session, whatever its outcome.
        reasons = [r for r in (why, *self._wrap_up_settle(wu, ctx)) if r]
        if reasons:
            raise WrapUpLeftOut("; ".join(reasons))

        # 6. The gate, in every repo it committed to, the primary last.
        # Nothing has moved a base yet, so a red anywhere leaves it all out —
        # the repos already green included.
        carried = self._wrap_up_carried(wu)
        if not carried:
            self.log(f"{label} no commit on any wrap-up branch — nothing to "
                     "gate or land in a code repo")
        for root, base in sorted(repos, key=lambda r: self._is_primary(r[0])):
            if str(root) in carried:
                self._wrap_up_gate(wu, root, branch, base)
        wu["green"] = True
        self._save_state()

    def _unshared_roots(self) -> list[tuple[Path, str]]:
        """The touched repos whose base only this run moves, each with it:
        those a wrap-up's session is held to its branches in. A shared repo is
        every session's. A base there that moved while the session worked, or
        a tree that holds uncommitted work, says nothing of the wrap-up, and
        putting either back would take another session's work."""
        return [(root, base) for root, base in self._touched_roots()
                if not self._works_in_worktree(root)]

    @staticmethod
    def _wrap_up_carried(wu: dict) -> list[str]:
        """The repos whose wrap-up branch holds a commit, by its head as the
        settle read it."""
        return [key for key, info in wu["repos"].items()
                if info["head"] and info["head"] != info["base"]]

    def _wrap_up_land(self, wu: dict) -> None:
        """The gated branches taken into their bases, a fast-forward each,
        locally: the slice's push carries them. Their commits go on record as
        the wrap-up's round (`_base_dispatch`), for the doc phase's diff
        files. A repo that landed before a crash is passed over by the merge
        itself; a failure halfway is put back by the leave-out's guard."""
        made = []
        for key in self._wrap_up_carried(wu):
            root, info = Path(key), wu["repos"][key]
            base = self._base_branch(root)
            shas = self.git("rev-list", "--reverse",
                            f"{info['base']}..{info['head']}",
                            root=root).split()
            self.git("checkout", base, root=root)
            self.git("merge", "--ff-only", info["branch"], root=root)
            made += [{"repo": key, "sha": sha} for sha in shas]
            self.log(f"[wrap-up] {len(shas)} commit(s) of {info['branch']} "
                     f"taken into {base} in {root.name}")
            slice_commits.leave_base(self, root, base)
        if made:
            self._base_dispatch("wrap-up", 1)["commits"] = made
        self._wrap_up_decide(wu, "landed")
        self.announce("wrap-up landed")

    def _is_primary(self, root: Path) -> bool:
        return Path(root).resolve() == self.repo_root.resolve()

    def _wrap_up_gate(self, wu: dict, root: Path, branch: str,
                      base: str) -> None:
        """The gate on the wrap-up's commits in `root`, on their branch
        before anything lands: returns once they may land there, and raises
        WrapUpLeftOut where a red is theirs. It is lint, build and the tests
        over what changed, in the primary repo (`_run_doc_gate`) as in any
        other (`_wrap_up_sibling_gate`).

        A command red, or past GATE_TIMEOUT, is run once more on the same
        tree before anything is concluded (AIWF-143 — slice 031's landing
        went on one timeout in a suite of 497, and the continuation redid its
        five fixes). Red twice, `_wrap_up_red` says whose red it is; one that
        is not the commits' is passed over from there on, and the gate goes on
        to the commands behind it."""
        reds: dict[str, list[dict]] = {}
        older: dict[str, str] = {}
        self.log(f"[wrap-up] the gate in {root.name} on {branch}, with its "
                 "commits")
        while True:
            run = self._wrap_up_gate_run(wu, root, branch, base, older)
            if run is None:
                return
            runs = reds.setdefault(run["cmd"], [])
            runs.append(run)
            if len(runs) < 2:
                self.log(f"[wrap-up] `{run['cmd']}` in {root.name} "
                         + ("timed out" if run["late"] else "is red")
                         + " with its commits — once more on the same tree "
                           "before anything is concluded")
                continue
            older[run["cmd"]] = self._wrap_up_red(wu, root, base, runs)

    def _wrap_up_gate_run(self, wu: dict, root: Path, branch: str, base: str,
                          older: dict[str, str]) -> dict | None:
        """One run of the wrap-up's gate in `root`, the commands in `older`
        passed over: None where it is green, else the command it stopped on
        (`_wrap_up_red_run`). The tree is back on `base` either way."""
        at: dict = {}
        if self._is_primary(root):
            self.git("checkout", branch, root=root)
            try:
                green, log_path, late = self._wrap_up_doc_gate(
                    wu, older=older, at=at)
            finally:
                self.git("checkout", base, root=root)
        else:
            green, where = self._wrap_up_sibling_gate(root, branch, base,
                                                      older=older, at=at)
            log_path, late = Path(where), at.get("late", False)
        if green:
            return None
        return self._wrap_up_red_run(at["cmd"], log_path, at.get("start", 0),
                                     late)

    @staticmethod
    def _wrap_up_red_run(cmd: str, log_path: Path, start: int,
                         late: bool) -> dict:
        """A red run of `cmd`, its output in `log_path` from byte `start` to
        the end, as another is held against it: `cmd`, the `log`, whether it
        ran `late`, past GATE_TIMEOUT, and of a `test` that did not, the
        `tests` it listed as red, None where it left no list, what its output
        `counts` and the tests its runner's summary `named`, read as a phase
        gate's are (`tree_run`)."""
        run = {"cmd": cmd, "log": str(log_path), "late": late, "tests": None,
               "counts": [], "named": set()}
        if late or not is_test_cmd(cmd.split()):
            return run
        component = gate_cmd_key(cmd.split())[0]
        run["tests"] = read_failed_tests(
            failed_tests_path(log_path, component))
        run["counts"] = _test_counts(log_path, start, None, component) or []
        with open(log_path, "a") as log_file:
            _inline_kc_full_output(log_file, log_path, start)
        run["named"] = tests_named(log_path, start)
        return run

    def _wrap_up_red(self, wu: dict, root: Path, base: str,
                     runs: list[dict]) -> str:
        """Whose the red of `runs` is, the two with the wrap-up's commits:
        the same command is run live on `base` without them, and never read
        off a green an earlier run left. PilotApp slice 084's wrap-up went on
        two flakes held against a green from hours earlier, with two verified
        fixes in it (AIWF-335).

        Two runs that listed other tests each time are nobody's red, whatever
        the run without the commits came to: slice 084's two flakes again.
        Any other is the commits' unless that run shows it as the base's, or
        the full test run noted it (`_wrap_up_theirs`). What is not theirs
        does not leave the wrap-up out: with the jobs it has, that would hold
        the push on every entry owed. It goes on record in `base_reds`, to be
        settled with the stage (`_wrap_up_decide`), as `noted` where the full
        run noted every test of it, and with the repos that `moved` since that
        run, any of which can have made it. Returns the log of the run without
        them."""
        cmd, name = runs[-1]["cmd"], root.name
        component, verb = gate_cmd_key(cmd.split())
        noted = self._noted_red(root, component) if verb == "test" else None
        lates = [run["late"] for run in runs]
        went = ("timed out with its commits on two runs" if all(lates) else
                "is red with its commits on two runs" if not any(lates) else
                "went red and timed out with its commits")
        self.log(f"[wrap-up] `{cmd}` in {name} {went} — once on {base} "
                 "without them")
        bare = self._wrap_up_base_run(wu, root, base, cmd)
        lists = [run["tests"] for run in runs]
        flaky = all(lists) and not set(lists[0]) & set(lists[1])
        if not flaky and (theirs := self._wrap_up_theirs(cmd, runs, bare,
                                                         noted)):
            raise WrapUpLeftOut(
                f"`{cmd}` in {name} {went}, and {theirs} (output in "
                f"{runs[-1]['log']}"
                + (f" and {bare['log']}" if bare["red"] else "") + ")")
        self.log(f"[wrap-up] `{cmd}` in {name} "
                 + ("went red on other tests each time with its commits, and "
                    f"on none twice ({bare['log']} is the run without them) — "
                    "nobody's red" if flaky else
                    f"is red without its commits too ({bare['log']}) — the "
                    "base's red" if bare["red"] else
                    "is red with its commits on tests the full test run noted, "
                    f"and green without them ({bare['log']}) — nobody's red")
                 + ", and the wrap-up is not left out over it")
        # What both runs with the commits had is red on the base or noted.
        reds = [*(runs if flaky else ()), *([bare] if bare["red"] else ())]
        known = noted and not any(
            run.get("late") for run in (*runs, bare)) and all(
            red_on_base(self._wrap_up_tree(cmd, run), *noted) in MAYBE_OLDER
            for run in reds)
        head = self.git("rev-parse", base, root=root)
        moved = self._moved_since_sweep({
            **self._sweep_heads(self._sweep_targets()), str(root): head})
        wu.setdefault("base_reds", []).append({
            "repo": str(root), "cmd": cmd, "head": head,
            "tests": bare["tests"] or sorted(bare.get("named", ())) or None,
            **({"flaky": lists} if flaky else {}),
            **({"noted": True} if known else {}),
            **({"moved": moved} if moved else {}),
            "logs": [*(run["log"] for run in runs), bare["log"]]})
        self._save_state()
        return bare["log"]

    @staticmethod
    def _wrap_up_tree(cmd: str, *runs: dict) -> TreeRun:
        """What `runs` of `cmd`, the red one first, show of its tests, for a
        run elsewhere to be held against (`tree_run`)."""
        return tree_run(cmd, [Path(run["log"]) for run in runs],
                        [run["counts"] for run in runs], runs[0]["named"])

    @staticmethod
    def _wrap_up_theirs(cmd: str, runs: list[dict], bare: dict,
                        noted: tuple | None) -> str | None:
        """What `bare`, the run without the wrap-up's commits, says of the red
        of `runs`, the two with them, where that leaves the red theirs, as the
        reason they are left out ends; None where it shows it as the base's,
        or it is on no test but those the full test run `noted`
        (`_noted_red`): a flake that run saw can be red twice with the commits
        and green once without them.

        A test red in both runs is theirs unless it is red there too. A run
        there that left no list, or timed out, measured nothing. Where a run
        with the commits left no list, each is held against the run there by a
        phase gate's rules for the merge base (`red_on_base`): red there on
        other tests, or before a first one, the red is theirs. Where no run
        names a test it stays the base's. A timeout is the base's where all
        three runs timed out, and a `lint` or a `build`, which lists nothing,
        where it is red there."""
        lists = [run["tests"] for run in runs]
        trees = [RunLoop._wrap_up_tree(cmd, *pair)
                 for pair in (runs, runs[::-1])]
        if all(lists):
            theirs = [test for test in lists[1] if test in lists[0]
                      and test not in (bare["tests"] or ())
                      and not (noted and test in (noted[0] or ()))]
            if not theirs:
                return None
        elif noted and not any(run["late"] for run in runs) and all(
                red_on_base(tree, *noted) == "red" for tree in trees):
            return None
        if not bare["red"]:
            return "is green without them"
        lates = [run["late"] for run in (*runs, bare)]
        if all(lates):
            return None
        if any(lates):
            said = "timed out" if bare["late"] else "went red in its time"
        elif all(lists):
            if bare["tests"]:
                return ("without them "
                        f"{_ticked(theirs[:RERUN_TESTS_CAP])} passed")
            said = "listed no failing test"
        elif not is_test_cmd(cmd.split()):
            return None
        else:
            base = {red_on_base(
                        tree, bare["tests"], bare["named"],
                        [c["component"] for c in bare["counts"] if c["tests"]])
                    for tree in trees}
            if base <= set(MAYBE_OLDER):
                return None
            said = ("went red without a sign that it ran a test"
                    if "no_test_ran" in base else "went red on other tests")
        return f"the run without them {said}, so nothing shows it as older"

    def _wrap_up_base_run(self, wu: dict, root: Path, base: str,
                          cmd: str) -> dict:
        """`cmd`, live in `root` on `base`, which is checked out there:
        whether it is `red`, a run past GATE_TIMEOUT among them, its `log`,
        and what a red run shows of its tests (`_wrap_up_red_run`). Where the
        run with the wrap-up's commits went over a selection, this one is
        given the same: by fewer paths it could leave out the very test that
        was red, and its green would lay the red at the wrap-up's door. It is
        a `wrap-up-gate` row whose `without` is the command, and its green
        stands for no other gate."""
        label, role = "[wrap-up]", "wrap-up-gate"
        argv = cmd.split()
        primary = self._is_primary(root)
        selection = ((wu.get("gate_selection") or {}).get(cmd) if primary
                     else None)
        n = 1 + sum(1 for row in self.state["history"]
                    if row.get("role") == role)
        log_path = self.slice_dir / f"wrap_up_gate_r{n}.log"
        env = failed_tests_env(argv, log_path, None, selection)
        started, t0 = loop_basics._now_iso(), time.monotonic()
        late = False
        with open(log_path, "w") as log_file:
            log_file.write(f"$ {cmd} → on {base}, without the wrap-up's "
                           "commits\n")
            log_file.flush()
            start, began = _file_size(log_path), datetime.now(UTC)
            try:
                outcome = kc_outcome(
                    self._doc_gate_exec(argv, log_file, env) if primary else
                    self._wrap_up_gate_exec(
                        argv, self._repo_path_target(str(root), root).gate_cwd,
                        log_file, env))
            except subprocess.TimeoutExpired:
                log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
                outcome, late = "red", True
        if outcome == "red" and not late:
            self._wrap_up_kill_check(root, argv, began, log_path, label, start)
        duration_s = int(time.monotonic() - t0)
        row = self._record(None, role, n, outcome,
                           f"{cmd} on {base}, without the wrap-up's commits",
                           None, duration_s,
                           extra={"repo": str(root), "without": cmd},
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) on {base} in {root.name}, without its "
                 "commits")
        if outcome != "red":
            return {"log": str(log_path), "red": False, "tests": None}
        return {**self._wrap_up_red_run(cmd, log_path, start, late),
                "red": True}

    def _owe_full_run(self, red: dict) -> None:
        """A red of the base's once a base has moved since the full test run,
        the red's own or another's its suite reads: the slice's own later
        phase can have made it, and nothing has run the
        suites whole on those trees. So it goes on that run's record
        (`red_since`), which has the run made again, on the base as the
        wrap-up leaves it, before the docs are written, and what that run
        finds is routed as any red of it is (red_run.py)."""
        since = (self.state.get("gate_sweep") or {}).setdefault(
            "red_since", [])
        if red not in since:
            since.append(red)
            name, verb = self._base_red_name(red)
            self.log(f"[wrap-up] {name}'s {verb} is red on {red['head'][:12]},"
                     " with "
                     + _join([Path(repo).name for repo in red["moved"]])
                     + " not as the full test run had it — the run is made "
                       "again before the docs")

    @staticmethod
    def _base_red_name(red: dict) -> tuple[str, str]:
        """(`<Repo>/<component>`, the verb) of a `base_reds` record."""
        component, verb = gate_cmd_key(red["cmd"].split())
        return f"{Path(red['repo']).name}/{component}", verb

    def _report_base_red(self, red: dict,
                         after: tuple[int, str | None] | None = None) -> None:
        """The close-out entry of a red the wrap-up's gate met that is neither
        its commits' nor another phase's, one per command: a defect of the
        suite, a card request, as the full test run's noted reds are
        (red_run.py). One that run noted has its entry already; one on
        another test of the same suite gets its own, for that test alone.
        `after` is the full run made again for this red, green on it, and the
        earlier run whose green it took, None where it ran the command."""
        root = Path(red["repo"])
        component, verb = gate_cmd_key(red["cmd"].split())
        name = f"{root.name}/{component}"
        if red.get("noted"):
            self.log(f"[wrap-up] {name}'s red is the one the full test run "
                     "noted — no second entry")
            return
        noted = self._noted_red(root, component) if verb == "test" else None
        listed, named, _ = noted or ((), (), ())
        tests = [test for test in red["tests"] or ()
                 if test not in (listed or ()) and test not in named]
        flaky = red.get("flaky")
        headline = (f"{name}'s {verb} was red under the wrap-up's gate, "
                    + ("on other tests each time" if flaky else
                       "and without the wrap-up's commits too"))
        if find_by_headline(self.slice_dir, "defect", headline):
            return
        if flaky:
            first, second = (_ticked(tests[:RERUN_TESTS_CAP])
                             for tests in flaky)
            body = [f"`{red['cmd']}` went red twice on the wrap-up's branch in "
                    f"{root.name}, first on {first}, then on {second}. No test "
                    "was red in both runs, so the red is not the wrap-up's, "
                    "and those tests are flaky."]
        else:
            body = [f"`{red['cmd']}` went red twice on the wrap-up's branch in "
                    f"{root.name}, and once more on the slice's base without "
                    "the wrap-up's commits. "
                    + ("The full test run before it did not leave this red"
                       if after is None else
                       f"Full test run r{after[0]}, made again after it, "
                       + ("was green on it" if after[1] is None else
                          f"took the green {after[1]} had left on the same "
                          "tree"))
                    + ", so it is a flake, or something in the environment "
                      "went wrong since."]
        if tests:
            body.append("Red without the commits: "
                        f"{_ticked(tests[:RERUN_TESTS_CAP])}.")
        if noted:
            body.append("What the full test run noted of this suite has an "
                        "entry of its own.")
        body.append("\n".join(
            f"- {what}: {log}" for what, log in zip(
                ("the first run with the commits", "the second",
                 "the run without them"), red["logs"], strict=True)))
        self._report(
            "defect", headline, "\n\n".join(body),
            consequence=f"this {verb} can go red in any run, a phase's gate, "
                        "a full test run or CI, until what makes it red is "
                        "found. This slice went on past it.",
            provenance="witnessed — the wrap-up's gate",
            proposal=f"card: make {name}'s {verb} pass every time, starting "
                     "from the runs above",
            labels={**FLAKE_LABELS, "repo": root.name})

    def _wrap_up_doc_gate(self, ds: dict, older: dict[str, str] | None = None,
                          at: dict | None = None) -> tuple[bool, Path, bool]:
        """One run of the primary repo's gate (`_run_doc_gate`, whose `older`
        and `at` these are): (green, its output, whether it timed out). A
        command past GATE_TIMEOUT is no stop here (`_doc_gate_cmd`): the run
        is red, and gets the re-run a red gets (AIWF-176 — slice 038's
        landing went on one run of `kc project test` past GATE_TIMEOUT). Any
        other stop passes."""
        label = "[wrap-up]"
        try:
            green, log_path = self._run_doc_gate(ds, label=label, older=older,
                                                 at=at)
        except Bailout as e:
            if e.reason != "timeout":
                raise
            self.log(f"{label} gate #{ds['gate_runs']} timed out — "
                     f"{e.details}")
            return (False, self.slice_dir / f"doc_gate_r{ds['gate_runs']}.log",
                    True)
        return green, log_path, False

    def _wrap_up_decide(self, wu: dict, outcome: str) -> None:
        """The stage's outcome, on disk once the reds its gate met that are
        not its commits' are settled: an entry for one that is nobody's, or
        that is the base's with every base where the full test run was made
        on, which did not leave it red; none for one that run noted; that run
        made again for any other, once a base moved since."""
        for red in wu.get("base_reds") or ():
            if "flaky" in red or red.get("noted") or not red.get("moved"):
                self._report_base_red(red)
            else:
                self._owe_full_run(red)
        wu["outcome"] = outcome
        self._save_state()

    def _phase_roots(self) -> list[Path]:
        """The repos the slice's merged phases landed in, each once, in the
        order the phases merged, and those of the run's that one committed in
        outside its Target. A phase merged with no range on record
        names its repo through its Target."""
        ranged, unranged = self._landed()
        roots = [Path(landed["root"]) for _, landed in ranged]
        roots += [root for root, _ in self._touched_roots()
                  if root.resolve() in {at.root.resolve() for at in
                                        slice_commits.made(self)}]
        for pid in unranged:
            target = (self.state["phases"].get(pid) or {}).get("target")
            if not target:
                continue
            try:
                roots.append(self._resolve_target(target).git_root)
            except ValueError as e:
                self.log(f"[wrap-up] P{pid}'s repo not resolved ({e})")
        out: list[Path] = []
        seen: set[Path] = set()
        for root in roots:
            if root.resolve() not in seen:
                seen.add(root.resolve())
                out.append(root)
        return out

    def _wrap_up_repos(self, held: dict[str, str]) -> list[tuple[Path, str]]:
        """The code repos the wrap-up may change, primary first, each with
        the base branch the run recorded there: the roots of the slice's
        merged phases and the primary repo, less the repos the plan holds
        and less a shared repo — the spec repo among them — which it commits
        into on its base, as every agent does, and never branches: whatever
        branch a shared checkout stands on is every session's."""
        held_roots = {Path(key).resolve() for key in held}
        roots = [self.repo_root]
        roots += [r for r in self._phase_roots() if not self._is_primary(r)]
        out: list[tuple[Path, str]] = []
        for root in roots:
            if root.resolve() in held_roots:
                continue
            if self._works_in_worktree(root):
                continue
            out.append((root, self._base_branch(root)))
        return out

    def _wrap_up_gate_text(self, root: Path, fixes: bool = False) -> str:
        """What the wrap-up checks its fixes with in `root`: the targeted
        tests of what it changed, and the verbs that are cheap by nature,
        written for the component it changed; never the suites, which the
        driver's gate after its hand-back runs, once (AIWF-313: in 13 of 13
        wrap-ups that changed code the session ran a component's whole gate,
        13 to 21 minutes, and the driver ran the suites again behind it; no
        red it met was a fix's). Where the gate behind it runs a selection
        (AIWF-345), as in the fixes pass (`fixes`) any repo's can and else the
        primary's alone, it says that no full run follows. A repo whose gate a
        ruling waives, or with no manifest, has none of the driver's behind it,
        and says so."""
        if not self._is_primary(root):
            target = self._repo_path_target(str(root), root)
            ruling = self._gate_ruling(target)
            if ruling is not None:
                return ("the driver gates nothing there — waived by plan.md's "
                        "`## Driver rulings` (substitute: "
                        f"{ruling.substitute_text})")
            if target.gate_argv is None:
                return (f"the driver gates nothing there — {root} has no kc "
                        "manifest; check a fix per that repo's own "
                        "conventions")
        runs = "the driver runs the suites once, after your hand-back."
        if (fixes or self._is_primary(root)) and self._doc_gate_selects(root):
            runs = ("after your hand-back the driver runs a selection of the "
                    "suites, what the project selects from the paths changed, "
                    "and no full run follows before the push. So every "
                    "existing test your change can break is one of your "
                    "targeted tests.")
        return ("the targeted tests of what you changed, in one process, then "
                f"`kc project lint` and `kc project build` from {root}, each "
                "with `--project <component>` for the component you changed. "
                f"{NOTHING_RAN_HINT}. Not `kc project test`: {runs}")

    def _slice_files(self, root: Path) -> list[str]:
        """The files the slice changed in `root`: those of each range its
        phases landed there and of each commit the run's own rounds made
        (`_own_commits`), never of the base since the slice began, which
        carries another slice's work once origin was taken in. Without the
        paths the plan marks never to print."""
        pairs, _ = self._landed_here(root)
        pairs += [(commit.parent, commit.sha)
                  for *_, made in self._own_commits(self._landed()[0])
                  for commit in made if not commit.lost
                  and Path(commit.repo).resolve() == Path(root).resolve()]
        spec = self._section_spec(str(root), self._never_print_here(root))
        return sorted({name for base, head in pairs
                       for name in self.git(
                           "diff", "--name-only", "-z", f"{base}..{head}",
                           *spec, root=root, check=False).split("\0") if name})

    def _wrap_up_secrets(self) -> str:
        """The dispatch's word on a diff the wrap-up reads itself: through the
        redactor, and with the paths the plan marks never to print held out,
        a row per repo a phase that names some landed in."""
        tool = TOOLS_DIR / "redact_secrets.py"
        held = self._doc_never_print(self._landed()[0])
        rows = "\n".join(WRAP_UP_NEVER_PRINT_ROW.format(
            root=root, paths=", ".join(f"`{p}`" for p in paths),
            excludes=" ".join(shlex.quote(f":(exclude){p}") for p in paths))
            for root, paths in held.items())
        return WRAP_UP_DIFF_BLOCK.format(tool=tool) + (
            WRAP_UP_NEVER_PRINT_BLOCK.format(rows=rows) if rows else "")

    def _wrap_up_prompt(self, repos: list[tuple[Path, str]], branch: str,
                        verdict_path: Path) -> str:
        """WRAP_UP_PROMPT. Each repo's row names the files the slice changed
        there, which is where residue is the wrap-up's to fix; past
        SLICE_FILES_CAP they are in `wrap_up_files.txt`, by their full
        paths."""
        rows, listed = [], []
        for root, _ in repos:
            files = self._slice_files(root)
            named = ", ".join(f"`{name}`" for name in files)
            if len(files) > driver_config.SLICE_FILES_CAP:
                listed += [f"{root / name}\n" for name in files]
                named = (f"{len(files)}, listed in "
                         f"{self.slice_dir / 'wrap_up_files.txt'}")
            rows.append(
                f"  - {root} — branch {branch}"
                + (f" — the files the slice changed there: {named}"
                   if files else "")
                + f" — check: {self._wrap_up_gate_text(root)}")
        if listed:
            (self.slice_dir / "wrap_up_files.txt").write_text("".join(listed))
        spec_prose = (", prose of the spec repo"
                      if any(self._is_spec_root(root)
                             for root in self._phase_roots()) else "")
        return WRAP_UP_PROMPT.format(
            slice_name=self.slice_name,
            close_out_line=dispatch_line(self.report_path),
            close_out_verbs=textwrap.indent(
                verb_usage("worklist", "show", "list", "relabel", "restate", "propose",
                           "fold", "amend"),
                "  "),
            worklist=textwrap.indent(worklist_view(self.slice_dir), "  "),
            repo_rows="\n".join(rows) or "  (none — the plan holds every code "
                                         "repo this slice touched)",
            diff_block=self._wrap_up_secrets(),
            spec_root=self.spec_root, spec_prose=spec_prose,
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
            verification_path=self.verification_path,
            residue=MECHANICAL_RESIDUE,
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _dispatch_wrap_up(self, prompt: str, verdict_path: Path,
                          wu: dict, label: str = "[wrap-up]",
                          round_: int = 1, kind: str = "first") -> str | None:
        """The wrap-up's session, through a path of its own: `_spawn` ends
        in `_rule_on_round`, whose protocol failure bails the run, and the
        wrap-up's may not. Kept from the ordinary dispatch: the session
        mechanics (`run_kc_session`), the log lines, the in-flight record,
        the spec tree's base assertion, the account session-limit wait and
        redispatch, and one history row with
        the session and its transcript whatever the outcome — the row the
        run records and the labeller read the role from. Dropped: the verdict nudge, the
        lost-wait recovery, the commit nudge, every bail, the salvage of a
        verdict a timed-out session had written, and the reattach — a resume
        into the stage starts it over. Returns None for a verdict the
        landing may go on from, else the soft failure's reason. The session
        over, whatever its outcome, the spec repo is pushed (`_push_spec`):
        the wrap-up commits the store there on its base. The fixes pass's
        dispatch is the same session under its own `label` and `round_`, and
        its rows' `kind` is `fixes` where the first wrap-up's is `first`."""
        with pushing_after(self._push_spec):
            return self._dispatch_wrap_up_session(prompt, verdict_path, wu,
                                                  label, round_, kind)

    def _dispatch_wrap_up_session(self, prompt: str, verdict_path: Path,
                                  wu: dict, label: str = "[wrap-up]",
                                  round_: int = 1,
                                  kind: str = "first") -> str | None:
        """`_dispatch_wrap_up`'s session and its ruling."""
        role, cwd = "wrap-up", self.repo_root
        model, effort = MODELS[role]
        facts = self._round_facts(role, kind)

        def _note_session(sid: str) -> None:
            self.log(f"{label} session {sid} — transcript "
                     f"{_transcript_path(cwd, sid)}")
            wu["session"] = sid
            self._add_conversation(sid)
            in_flight = self.state.get("in_flight")
            if in_flight and in_flight.get("session") != sid:
                in_flight["session"] = sid
            self._save_state()

        while True:
            # The wrap-up never reattaches: a halt here leaves the stage for
            # the resume to start over from a clean slate, as an interrupt.
            self._halt_point(f"before the {label} session")
            self.log(f"{label} session starting")
            self.announce(label.strip("[]"))
            verdict_path.unlink(missing_ok=True)
            facts["started_at"] = loop_basics._now_iso()
            self.state["in_flight"] = {
                "phase": None, "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": None,
                **facts,
                **({"behind": self._reattach} if self._reattach else {}),
            }
            self._save_state()
            t0 = time.monotonic()
            try:
                self._assert_spec_on_base()
                self._assert_current()
                returncode, result = kc_session.run_kc_session(
                    prompt=prompt, cwd=str(cwd), timeout=TIMEOUTS[role],
                    agent=role, model=model, effort=effort,
                    extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                    on_session=_note_session,
                )
            except subprocess.TimeoutExpired:
                sid = (self.state.get("in_flight") or {}).get("session")
                self.state["in_flight"] = self._reattach
                why = f"the session timed out after {TIMEOUTS[role]}s"
                self._record(None, role, round_, "timeout", why, sid,
                             TIMEOUTS[role],
                             transcript=_transcript_path(cwd, sid),
                             dispatch=facts)
                self._debrief(role, None, round_, TIMEOUTS[role])
                self.log(f"{label} → timeout: {why}")
                return why
            except Exception:
                # Never a session to reattach to: the resume starts over.
                self.state["in_flight"] = self._reattach
                self._save_state()
                raise
            duration_s = int(time.monotonic() - t0)
            session_id = result.session_id
            verdict = _read_json(verdict_path)
            valid = isinstance(verdict, dict) and _verdict_valid(role, verdict)
            notice = None if valid else session_limit_notice(result)
            limit = None if valid else usage_limit_notice(result)
            if notice is None and limit is not None:
                # Never a session to reattach to: the resume starts over.
                self.state["in_flight"] = self._reattach
                self._save_state()
                raise UsageLimitHalt(f"in the {label} session", limit)
            if notice is None:
                break
            self.state["in_flight"] = self._reattach
            self._record(None, role, round_, "session_limit",
                         notice.replace("\n", " ")[:200], session_id,
                         duration_s, transcript=_transcript_path(cwd, session_id),
                         dispatch=facts)
            self._wait_out_session_limit(notice, label)

        self.state["in_flight"] = self._reattach
        transcript = _transcript_path(cwd, session_id)
        if not valid:
            if verdict is None:
                why = "it wrote no verdict"
            else:
                outcome = verdict.get("outcome") if isinstance(verdict, dict) \
                    else type(verdict).__name__
                why = f"its verdict is invalid (outcome {outcome!r})"
            summary = f"{why}; the session ended rc={returncode}"
            self._record(None, role, round_, "invalid", summary, session_id,
                         duration_s, transcript=transcript, dispatch=facts)
            self._debrief(role, None, round_, duration_s, verdict)
            self.log(f"{label} → invalid: {summary}")
            return why
        if returncode != 0:
            self.log(f"{label} session ended rc={returncode} but had written "
                     f"{verdict_path.name} — taken")
        outcome = verdict["outcome"]
        summary = str(verdict.get("summary") or "")
        lists = {key: [str(x) for x in verdict[key]] for key in WRAP_UP_LISTS
                 if isinstance(verdict.get(key), list)}
        self._record(None, role, round_, outcome, summary, session_id,
                     duration_s, transcript=transcript, extra=lists,
                     dispatch=facts)
        self._debrief(role, None, round_, duration_s, verdict)
        self.log(f"{label} → {outcome}: {summary[:160]}")
        if outcome == "blocked":
            return "it answered blocked" + (f": {_clip(summary, 200)}"
                                            if summary else "")
        return None

    def _wrap_up_settle(self, wu: dict, ctx: dict, branch: str | None = None,
                        label: str = "[wrap-up]") -> list[str]:
        """After the session, whatever its outcome: what is uncommitted, its
        own or somebody's who worked there beside it, put aside, the head of
        each wrap-up branch recorded,
        every tree back on the branch the stage expects, and a base that
        moved put back where it stood, its commits on a branch. Returns what
        it found,
        each a soft failure; where it is now is for the stage's report to say
        (`put_aside.untold`). Idempotent — the leave-out runs it again, over
        whatever a later step left half done, and a second pass over a
        settled tree finds nothing.

        A tree that held uncommitted work before the dispatch (a held repo:
        the wrap-up is not dispatched into a dirty repo it branches) is left
        as it is, but where its base is put back: a reset would drop that work.
        The fixes pass
        settles its own `branch` the same way, under its `label`."""
        problems: list[str] = []
        branch = branch or self._wrap_up_branch()
        step = "wrap-up" if branch == self._wrap_up_branch() else "fixes"
        for key, watch in ctx["watch"].items():
            root = watch["root"]
            if not watch["dirty"] and put_aside.tree(self, step, root):
                problems.append(
                    f"it left uncommitted changes in {root.name}, or somebody "
                    "made them there meanwhile (put aside, on "
                    f"{self._current_branch(root)})")
            info = wu["repos"].get(key)
            if info is not None and self.git("branch", "--list", branch,
                                             root=root):
                info["head"] = self.git("rev-parse", branch, root=root)
            if self._current_branch(root) != watch["expected"]:
                put_aside.head(self, step, root)
                self.git("checkout", watch["expected"], root=root)
        for (key, ref), sha in ctx["guard"].items():
            root = Path(key)
            now = self.git("rev-parse", ref, root=root)
            if now == sha:
                continue
            kept = ""
            # its own merge is on the branch, which stays
            if loose := put_aside.over(
                    self, root, sha, now, [branch] if self.git(
                        "branch", "--list", branch, root=root) else ()):
                kept = ", kept on `" + put_aside.keep(
                    self, step, root, loose, now)["branch"] + "`"
            if self._current_branch(root) == ref:
                # an edit from before the session too, which was to stay
                put_aside.tree(self, step, root)
                self.git("reset", "--hard", sha, root=root)
            else:
                self.git("branch", "-f", ref, sha, root=root)
            self.log(f"{label} {ref} in {root.name} was at {now[:12]} — put "
                     f"back to {sha[:12]}")
            problems.append(f"it committed outside its branches ({ref} in "
                            f"{root.name} moved to {now[:12]}{kept})")
        self._save_state()
        return problems

    def _wrap_up_sibling_gate(self, root: Path, branch: str, base: str,
                              older: dict[str, str] | None = None,
                              at: dict | None = None) -> tuple[bool, str]:
        """The gate of a repo other than the primary, run by the driver on the
        wrap-up branch as the primary's is (`_run_doc_gate`): `kc project
        lint`, `build` and `test`, a command per component: (passed, where its
        output is). A repo with no manifest passes unrun, as a phase there
        does. A gate ruling waives the `test` of the component it names, or
        every `test` where it names the repo, and no lint and no build. A
        command an earlier green of this
        run stands for on the branch's tree (`_earlier_green`, by the tail's
        rule: none of the component's files changed since the last sweep,
        AIWF-313) is not run, the row's `reused` naming the run. A red a driver
        ruling accepts is not red, nor is one of a cexec tool this pod has not
        got. The first red ends the gate, and a command that times out is red.
        The run
        leaves a `wrap-up-gate` history row, and one thing in it bails: a red
        a container's kill cut short — a service kc says was OOM-killed since
        the command began, a tool container its output says cexec lost
        (`killed_containers`, AIWF-259) — bails `service_oom_killed` with no
        phase, as the phase gate's does, and leaves no row: the memory is
        the operator's, and its red says nothing of the commits. The tree is
        back on `base` either way. What each test that ran counted in its
        own output is the row's `test_counts`, where any counted (D7).
        `older` and `at` are `_run_doc_gate`'s, `at` saying too whether the
        command it stopped on ran `late`, past GATE_TIMEOUT."""
        role, label = "wrap-up-gate", "[wrap-up]"
        target = self._repo_path_target(str(root), root)
        if target.gate_argv is None:
            self.log(f"{label} no deterministic gate in {root.name} — its "
                     "commits pass unverified")
            return True, "no gate"
        n = 1 + sum(1 for row in self.state["history"]
                    if row.get("role") == role)
        started = loop_basics._now_iso()
        log_path = self.slice_dir / f"wrap_up_gate_r{n}.log"
        self.log(f"{label} gate #{n} running in {root.name} on {branch} "
                 f"(kc project {' + '.join(SWEEP_VERBS)}, over what changed "
                 "since each component's last green)")
        self.git("checkout", branch, root=root)
        t0 = time.monotonic()
        reused: dict[str, str] = {}
        ran: list[tuple[list[str], str, str]] = []
        outcomes: list[str] = []
        counts: list[dict] = []
        tree = None
        rulings = self._current_rulings()
        waivers = [(r, t) for r, t in rulings if r.kind == "gate"]
        accepts = [(r, t) for r, t in rulings if r.kind == "accept"]
        try:
            tree = self._tree_now(root)
            components = kc_environment.load_project_dirs(target.gate_cwd)
            with open(log_path, "w") as log_file:
                for verb, component in ((v, c) for v in SWEEP_VERBS
                                        for c in components):
                    argv = ["kc", "project", verb, "--project", component]
                    cmd = " ".join(argv)
                    if cmd in (older or {}):
                        log_file.write(f"$ {cmd} → not run: its red is not "
                                       f"these commits' ({older[cmd]})\n")
                        outcomes.append("older")
                        continue
                    waiver = (self._covering(waivers, root, component)
                              if verb == "test" else None)
                    if waiver is not None:
                        log_file.write(f"$ {cmd} → waived by plan.md's `## "
                                       "Driver rulings` (substitute: "
                                       f"{waiver.substitute_text})\n")
                        self.log(f"{label} `{cmd}` in {root.name} is waived by "
                                 "plan.md's `## Driver rulings` (substitute: "
                                 f"{waiver.substitute_text}) — not run")
                        self._report_ruling(waiver, "wrap-up gate")
                        outcomes.append("waived")
                        continue
                    found = self._earlier_green(root, argv, tree, tail=True)
                    if found is not None:
                        log_file.write(f"$ {cmd} → not run: "
                                       f"{self._earlier_said(found)}\n")
                        reused[cmd] = found["run"]
                        outcomes.append(found["outcome"])
                        continue
                    log_file.write(f"$ {cmd}\n")
                    log_file.flush()
                    start, began = _file_size(log_path), datetime.now(UTC)
                    given: tuple = ()
                    if at is not None:
                        at.update(cmd=cmd, late=False, start=start)
                        given = (failed_tests_env(argv, log_path),)
                    try:
                        outcome = kc_outcome(self._wrap_up_gate_exec(
                            argv, target.gate_cwd, log_file, *given))
                    except subprocess.TimeoutExpired:
                        log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
                        outcomes.append("red")
                        if at is not None:
                            at["late"] = True
                        break
                    log_file.flush()
                    accept = (self._covering(
                        [(r, t) for r, t in accepts if r.verb == verb], root,
                        component) if outcome == "red" else None)
                    if accept is not None:
                        outcome = "accepted"
                        log_file.write("→ RED, accepted by plan.md's `## "
                                       f"Driver rulings` ({accept.why})\n")
                        self.log(f"{label} `{cmd}` in {root.name} is red, "
                                 "accepted by plan.md's `## Driver rulings` "
                                 f"({accept.why}) — the gate goes on")
                        self._report_ruling(accept, "wrap-up gate")
                    elif outcome == "red" and (
                            tool := unavailable_tool(log_path, start)):
                        outcome = "unrunnable"
                        self.log(f"{label} `{cmd}` in {root.name} unrunnable "
                                 f"— cexec tool `{tool}` is not in this "
                                 "environment")
                    if outcome == "red":
                        self._wrap_up_kill_check(root, argv, began, log_path,
                                                 label, start)
                    if verb == "test":
                        counts += _test_counts(
                            log_path, start, _file_size(log_path), component,
                            root.name) or []
                    ran.append((argv, outcome, str(log_path)))
                    outcomes.append(outcome)
                    if outcome == "red":
                        break
        finally:
            self._note_greens(root, tree, ran, f"{role} r{n}")
            self.git("checkout", base, root=root)
        duration_s = int(time.monotonic() - t0)
        outcome = ("red" if "red" in outcomes
                   else "green" if "green" in outcomes else "nothing_ran")
        try:
            lines = [ln for ln in log_path.read_text().splitlines()
                     if ln.strip()]
        except OSError:
            lines = []
        tail = lines[-1] if lines else ""
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra={"repo": str(root),
                                  **({"reused": reused} if reused else {}),
                                  **({"older": older} if older else {}),
                                  **({"test_counts": counts} if counts else {})},
                           started_at=started)
        self._keep_gate(role, row, log_path)
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) {tail[:120]}")
        return outcome != "red", str(log_path)

    def _wrap_up_kill_check(self, root: Path, argv: list[str], since: datetime,
                            log_path: Path, label: str, start: int) -> None:
        """Bail `service_oom_killed`, with no phase, where a container's kill
        cut the red wrap-up gate command `argv` in `root` short — begun at
        `since`, its output in the gate's log `log_path` from byte `start`
        on (`killed_containers`, AIWF-259).
        kc not answering is a warning, and only the log is read."""
        cmd = " ".join(argv)
        kills = killed_containers(
            since, log_path, start,
            warn=lambda why: self.log(
                f"warning: {label} the red `{cmd}` in {root.name} not checked "
                f"for a service killed for memory — {why}"))
        if not kills:
            return
        self.log(f"{label} {_join([kill_text(k) for k in kills])} while "
                 f"`{cmd}` ran in {root.name} — the environment's, not the "
                 "commits': the run stops for the operator")
        raise oom_killed_bailout(None, kills, f"`{cmd}` in {root}", log_path,
                                 self.repo_root)

    def _wrap_up_gate_exec(self, argv: list[str], cwd: Path, log_file,
                           env: dict[str, str] | None = None) -> int:
        """One wrap-up gate command, `env` over the driver's own where it
        lists its reds — the seam the wrap-up's tests replace."""
        return self._gate_exec(argv, cwd, log_file, env)

    def _commit_report(self, message: str, label: str = "[wrap-up]",
                       also: Sequence[Path] = ()) -> str:
        """Commit the report — the store and the files rendered from it, and
        with them the slice's files in `also` — where any changed, staged and
        committed by name on the spec tree's
        base, as the driver's own report commit is; return the spec repo's
        commit it now stands at. `label` heads the log line."""
        paths = [str(p) for p in (store_path(self.slice_dir), self.report_path,
                                  record_path(self.slice_dir), *also)
                 # one a render removed is committed as removed
                 if p.exists() or self.specs_git("ls-files", "--", str(p)).strip()]
        self._assert_spec_on_base()
        changed = self.specs_git("status", "--porcelain", "--", *paths) if paths else ""
        if changed:
            self.specs_git("add", "--", *paths)
            self.specs_git("commit", "-m", message, "--", *paths)
            # the files the commit took, by name: a report with no ask has
            # no close-out.md
            took = {Path(line[3:].strip().strip('"')).name
                    for line in changed.splitlines() if line.strip()}
            names = [Path(p).name for p in paths if Path(p).name in took]
            self.log(f"{label} committed {', '.join(names) or 'the close-out report'}: "
                     f"{message}")
            self._push_spec()
        return self.specs_git("rev-parse", "HEAD")

    def _criteria_at(self, sha: str) -> dict | None:
        """verification.json as the spec repo's commit `sha` holds it; None
        where it holds none, or none that reads."""
        name = self.verification_path.name
        if not self.specs_git("ls-tree", "--name-only", sha, "--",
                              name).strip():
            return None
        try:
            doc = json.loads(self.specs_git("show", f"{sha}:./{name}"))
        except ValueError:
            return None
        return doc if isinstance(doc, dict) else None

    def _note_criteria(self, wu: dict) -> None:
        """What the wrap-up's session left of the criteria, on its record as
        the session ends: `reworded`, `added` and `removed`, which one changed
        by hand after it is told from (`take_back.criteria`). Never a failure:
        without the record, as where the file does not read, the driver takes
        back every one worded otherwise."""
        try:
            now = _read_json(self.verification_path)
            if now is not None or not self.verification_path.exists():
                wu.update(take_back.left(self._criteria_at(wu["store"]), now))
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log("[wrap-up] the criteria its session left were not read "
                     f"({why})")
        self._save_state()

    def _wrap_up_restore_store(self, rec: dict, what: str = "the wrap-up",
                               label: str = "[wrap-up]",
                               criteria: bool = True
                               ) -> tuple[str | None, str]:
        """What the wrap-up wrote in the store since `rec["store"]`, the spec
        repo's commit it stood at before the session, taken back, and with
        `criteria` what it made of the acceptance criteria; what anyone else
        wrote there since stays, and what has an entry owed (take_back.py).
        Both files are committed as they stand
        first, so that what goes is in the history, then rendered and
        committed as they are after it. Returns the two commits, the first
        None where it could not be made. The fixes pass takes its session's
        writes back the same way, `what` and `label` naming it."""
        sha = rec["store"]
        also = (self.verification_path,) if criteria else ()
        left_at = None
        try:
            left_at = self._commit_report(
                f"slice {self.slice_num}: close-out report as {what} left it, "
                "before it is taken back", label=label, also=also)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"{label} the store as {what} left it was not committed "
                     f"({why})")
        stay = take_back.take_store(self.slice_dir, json.loads(self.specs_git(
            "show", f"{sha}:./{store_path(self.slice_dir).name}")))
        before = self._criteria_at(sha) if criteria else None
        if before:
            self._take_criteria(rec, before, what, label,
                                left_at[:12] if left_at else "no commit")
        self._render_report()
        back_at = self._commit_report(
            f"slice {self.slice_num}: close-out report back to "
            f"where it stood before {what} ({sha[:12]})", label=label,
            also=also)
        self.log(f"{label} the store is back to {sha[:12]}"
                 + (f", with what others wrote since on {_join(stay)}"
                    if stay else ""))
        return left_at, back_at

    def _take_criteria(self, rec: dict, before: dict, what: str, label: str,
                       held: str) -> None:
        """What `what` made of the criteria since `before` taken back
        (`take_back.take_criteria`), a line of the log each, `held` the spec
        repo's commit with the file as it stood until then. Where the driver
        died with the session, one the operator changed over the stop goes
        back with the session's own, and the slice is ruled on words they had
        replaced: an event of the report says so, entered first, so that no
        kill in between leaves the file changed and nothing said."""
        session = rec if "reworded" in rec else None
        now = _read_json(self.verification_path)
        if session is None and isinstance(now, dict) and isinstance(
                now.get("items"), list):
            self._report_criteria_back(
                take_back.criteria(before, now)[1], what, held)
        taken = take_back.take_criteria(self.slice_dir, before, session)
        for vid in taken.reworded:
            self.log(f"{label} criterion {vid} is worded as it was before "
                     f"{what} again; what that replaced is in {held}")
        for vid in taken.returned:
            self.log(f"{label} criterion {vid} is there again as it was before "
                     f"{what}; the file without it is in {held}")
        for vid in taken.gone:
            self.log(f"{label} criterion {vid}, which {what} added, is taken "
                     f"out; it is in {held}")
        for vid in taken.unknown:
            self.log(f"{label} criterion {vid} came since {what} began, and "
                     "nothing says who added it: it stays")

    def _report_criteria_back(self, taken: take_back.Taken, what: str,
                              held: str) -> None:
        """The event of a report on criteria that went back over a driver's
        death, with each one's two wordings (`_take_criteria`). Of the record,
        as the left-out wrap-up's is: the stage starts over behind it, and
        would settle an entry of its own list."""
        def words(item: dict) -> str:
            return textwrap.indent(str(item.get("description") or "(no words)"),
                                   "> ", lambda line: True)

        rows = {vid: f"**{vid}** read:\n\n{words(now)}\n\nand reads again:\n\n"
                     f"{words(was)}"
                for vid, (now, was) in taken.reworded.items()}
        rows |= {vid: f"**{vid}** was gone, and reads again:\n\n{words(was)}"
                 for vid, was in taken.returned.items()}
        if not rows:
            return
        headline = ("Acceptance criteria went back to what they were before "
                    f"{what}: {_join(list(rows))}")
        said = "\n\n".join(rows.values())
        if any(entry.get("headline") == headline
               and said in "\n".join(entry.get("body") or ())
               for entry in (_read_json(store_path(self.slice_dir)) or {}).get(
                   "entries") or ()):
            return      # a kill fell between this and the file
        self._report(
            "Notable events", headline,
            f"The driver died while {what} worked, so nothing says which of "
            "them its session had changed and which were changed by hand since. "
            "All went back, whoever changed them. The file as it stood until "
            f"then is in the spec repo's `{held}`.\n\n{said}",
            consequence="acceptance rules the slice on them as they read again: "
                        "what you had worded, taken out or put in their place "
                        "over that stop is yours to write once more",
            provenance="witnessed — the driver's wrap-up stage",
            labels=tool_labels("event", "none"))

    def _wrap_up_leave_out(self, wu: dict, ctx: dict, reason: str) -> None:
        """A soft failure, every time the same: the trees put back and every
        guarded ref where it stood — so no commit of the wrap-up reaches a
        base in any repo, the repos whose gate was green
        included; the wrap-up branches stay, unmerged — the store and the
        criteria taken back, each entry it was given or changed noted with
        what it did there and why
        it was left out (`wrap_up_dropped`, AIWF-143: without the note the
        store taken back reads as one no wrap-up reached), one event entered
        through the driver's own `_report`, and the stage decided. The event
        names what is still owed before the slice goes out, since the run
        stops on that (owed.py). Each
        step is best-effort: the leave-out is what stands between the
        wrap-up and a stopped run, so it cannot be a stop itself.

        Where it left commits on its branches, the event asks to land them:
        its proposal a `fix now` the fixes pass makes on the operator's
        Agree, and its `left_out` record what that landing needs
        — each branch with its cut and its head, and the spec repo's
        commits holding the store as the wrap-up left it and as it stands
        taken back (`_wrap_up_landing`)."""
        reason = " ".join(str(reason).split()) or "an unknown failure"
        self.log(f"[wrap-up] left out of the landing: {reason}")
        wu.pop("green", None)
        try:
            self._wrap_up_settle(wu, ctx)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] the trees could not all be put back ({why})")
        left_at = back_at = None
        if wu.get("store"):
            # the store as the wrap-up left it, read before it is taken back
            try:
                left = json.loads(store_path(self.slice_dir).read_text())
            except (OSError, ValueError) as e:
                left = None
                self.log(f"[wrap-up] the store as it left it could not be "
                         f"read ({e}) — its entries are not noted")
            try:
                left_at, back_at = self._wrap_up_restore_store(wu)
            except Exception as e:
                left = None
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")
            if left is None:
                left_at = None      # nothing a landing could bring back
            else:
                branch = self._wrap_up_branch() if wu.get("repos") else None
                try:
                    wrap_up_dropped(self.slice_dir, wu["entries"], left,
                                    reason, branch)
                except Exception as e:
                    self.log(f"[wrap-up] its entries were not noted ({e})")
        wu["reason"] = reason
        try:
            landing = self._wrap_up_landing(wu, left_at, back_at)
            body = self._wrap_up_event_body(wu)
            if landing is not None:
                body += "\n\n" + WRAP_UP_LANDING_BODY
            eid = self._report(
                "Notable events",
                WRAP_UP_LEFT_OUT_HEADLINE.format(reason=_clip(reason, 300)),
                body,
                consequence=self._wrap_up_consequence(landing is not None),
                provenance="witnessed — the driver's wrap-up stage",
                proposal=None if landing is None else landing["proposal"],
                # The record's, whatever it says the run stops on: the stop
                # asks for each of those itself.
                labels=tool_labels("event", "none") if landing is None
                else None)
            if eid is not None and landing is not None:
                set_left_out(self.slice_dir, eid, landing["record"])
                self.log(f"[wrap-up] {eid} asks to land its branches: "
                         + landing["proposal"])
            put_aside.report(self)      # the event told of what is aside
        except Exception as e:
            self.log(f"[wrap-up] the event was not entered ({e})")
        self._wrap_up_decide(wu, "left_out")
        self.announce("wrap-up left out")

    def _wrap_up_consequence(self, landing: bool) -> str:
        """The left-out event's Consequence, read off the store as it is taken
        back: what the run stops on before anything goes out, where an entry
        is still owed before the push or Acceptance, then what becomes of
        the rest."""
        owed_ids = owed.stops_on(self)
        rest = (WRAP_UP_LANDING_CONSEQUENCE if landing
                else WRAP_UP_LEFT_OUT_CONSEQUENCE)
        if not owed_ids:
            return rest
        return (WRAP_UP_LEFT_OUT_OWED.format(ids=_join(owed_ids))
                + rest.removeprefix("none in this run — "))

    def _wrap_up_landing(self, wu: dict, left_at: str | None,
                         back_at: str | None) -> dict | None:
        """What the left-out event asks to land, where the wrap-up left a
        commit on any of its branches and the store as it left it is on
        record (`left_at`): `{proposal, record}`, the record the event's
        `left_out` — `branches`, a row per repo with a commit on its branch
        (`repo`, `branch`, `cut`, `head`); `store`, the spec repo's commit
        holding the store as the wrap-up left it; `before`, the one holding
        it taken back (`back_at`), so that the two differ by what the wrap-up
        wrote alone; `path`, the store's path in the spec repo at
        both, which a slice's move to `slices/completed/` does not follow;
        and `entries`, the ids it was given. None where there is nothing to
        land."""
        rows = [{"repo": key, "branch": info.get("branch"),
                 "cut": info.get("base"), "head": info.get("head")}
                for key, info in (wu.get("repos") or {}).items()
                if info.get("head") and info.get("base")
                and info["head"] != info["base"]]
        if not rows or not left_at or not back_at:
            return None
        prefix = self.specs_git("rev-parse", "--show-prefix")
        names = ", ".join(f"`{row['branch']}` in {Path(row['repo']).name}"
                          for row in rows)
        return {
            "proposal": _clip(WRAP_UP_LANDING_PROPOSAL.format(branches=names),
                              asks_checks.PROPOSAL_MAX),
            "record": {"branches": rows, "store": left_at,
                       "before": back_at,
                       "path": f"{prefix}{store_path(self.slice_dir).name}",
                       "entries": list(wu.get("entries") or [])}}

    def _wrap_up_event_body(self, wu: dict) -> str:
        """The left-out event's body: where the wrap-up's work can be read."""
        paras: list[str] = []
        repos = wu.get("repos") or {}
        if repos:
            rows = []
            for key, info in repos.items():
                head = info.get("head") or info.get("base") or "?"
                rows.append(f"- `{key}`: `{info.get('branch')}` at "
                            f"`{head[:12]}`, cut from "
                            f"`{(info.get('base') or '?')[:12]}`")
            paras.append("What it committed stays on its branches, unmerged:\n"
                         + "\n".join(rows))
        else:
            paras.append("It was left out before any branch was cut.")
        sid = wu.get("session")
        if sid:
            paras.append(f"Its session: `{sid}`, transcript "
                         f"`{_transcript_path(self.repo_root, sid)}`.")
        if wu.get("store"):
            paras.append("What the wrap-up wrote in the store and the criteria "
                         "is taken back to where it stood in the spec repo's "
                         f"`{wu['store'][:12]}`, but for what has an entry "
                         "owed before the slice goes out, and is in the "
                         "history after that commit.")
        if aside := put_aside.lines(self, "wrap-up"):
            paras.append("What it left uncommitted, or on a base, is put "
                         "aside, and so is what somebody made there meanwhile, "
                         "since nothing tells the two apart:\n"
                         + "\n".join(aside))
        return "\n\n".join(paras)

    def _wrap_up_clean_slate(self, wu: dict) -> None:
        """An interrupted wrap-up undone: each tree it left on its branch put
        back on its base, the wrap-up branches deleted, and what it wrote in
        the store and the criteria taken back; what was written there over the
        stop stays (`_wrap_up_restore_store`), and what is in a repo, which no
        verdict says is the session's, is put aside, or its base takes it
        (put_aside.py). Never a failure: what
        cannot be undone is logged, and the stage's own steps meet it
        again."""
        if self._reattach and self._reattach.get("role") == "wrap-up":
            self._drop_reattach()
        branch = self._wrap_up_branch()
        self.log("[wrap-up] the stage starts again from a clean slate")
        for key, info in (wu.get("repos") or {}).items():
            root = Path(key)
            try:
                put_aside.leave(self, "wrap-up", root, branch,
                                self._base_branch(root), info.get("own"),
                                cut=True)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] {root.name} not put back ({why})")
        if wu.get("store"):
            try:
                self._wrap_up_restore_store(wu)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")
        put_aside.report(self)

    # -- the fixes pass --------------------------------------------------------
    #
    # After the close-out is answered: what the continuation marked `fix now`
    # (`close_out.py fix-now`) is made by a second `dev:wrap-up` dispatch on
    # branches of its own, delivered as the slice was (fixes_delivery.py: the
    # gate, the project's checks, the push and the build and rollout behind
    # it), and recorded by the driver — and a left-out wrap-up's branches,
    # where its event was ruled so, are picked onto those branches and go out
    # with them. Its record is state.json's `fixes`. What does not go out is
    # carded, for the continuation to file. It stops for a repo that is gone or
    # that it cannot set up (`fixes_setup`), nothing carded and every `fix now`
    # mark left on, and in its delivery where only the operator can rule
    # or something outside the code is in the way.

    def _fixes_branch(self) -> str:
        """The pass's branch: `phase/<slice>-fixes`, or, from a pass on whose
        earlier one left fixes out, the first `…-2` that is free
        (`_fixes_begin`)."""
        fx = self.state.get("fixes")
        return (fx.get("branch") if isinstance(fx, dict) else None) \
            or f"phase/{self.slice_num}-fixes"

    def _fixes_name(self) -> str:
        """The name of a new pass's branch: one that no repo has fixes under
        that an earlier pass left out, since their cards name it."""
        first = name = f"phase/{self.slice_num}-fixes"
        left, n = self.state.get("fixes_left") or {}, 1
        while any(self.git("rev-parse", "--verify", "--quiet",
                           f"refs/heads/{name}", root=Path(key), check=False)
                  == tip for key, tip in left.items()
                  if (Path(key) / ".git").exists()):
            n += 1
            name = f"{first}-{n}"
        return name

    def fixes(self) -> None:
        """`run_loop.py fixes`: the fixes pass, on a slice folder wherever it
        stands, `slices/completed/` included. It holds `run.lock` for its
        duration, as `run` does, and records its exit in state.json marked
        as the pass's (`pass: fixes`), so that `wait`, `status` and `stop`
        work on it as on a run. Exit 0 whatever became of the fixes — what
        did is in `fixes` and in `wait`'s end lines; 130 an interrupt, 7
        Pilot's halt, 2 or 3 a refusal at the start; 3 a repo it works in
        that is gone (`_fixes_repos_there`), nothing carded and every `fix
        now` mark left on, or an error in its delivery; 4 a question of its
        delivery's, with its document. After a 3 or a 4, whose bailout.json
        names the reason, the same command takes the pass up, `fixes_answer`
        carrying the answer where it is one of the pass's own."""
        holder = self._slice_lock.acquire()
        if holder is not None:
            print(f"Error: {self._slice_lock.lock_path} is held — another "
                  "driver is running this slice:\n"
                  + "\n".join(f"  {line}" for line in holder.splitlines())
                  + "\nWait for it, or stop it, before the fixes pass.",
                  file=sys.stderr)
            sys.exit(2)
        refusal = self._live_driver_refusal("before the fixes pass.")
        if refusal is not None:
            self._slice_lock.release()
            if self.slice_dir.parent.name == "completed":
                self._slice_lock.lock_path.unlink(missing_ok=True)
            print(refusal, file=sys.stderr)
            sys.exit(2)
        self._ignore_run_lock()
        try:
            self._fixes()
        except BaseException as e:
            self._record_exit(_exit_status(e), {"pass": "fixes"})
            raise
        finally:
            self._slice_lock.release()
            # A completed slice has no run left: its lock goes with the pass,
            # as close_slice.py deleted the run's.
            if self.slice_dir.parent.name == "completed":
                self._slice_lock.lock_path.unlink(missing_ok=True)

    def _fixes(self) -> None:
        """The pass's refusals, then the pass under the exits it can take.
        Its steps are the close-out continuation's (CLOSE_OUT_STEPS), its
        work item's, never the run's `progress`: a step a state from before
        them keeps there, a pass still in flight, moves over
        (`take_close_out_steps`), and one a killed pass left running is
        banked up to log.txt's last write, read before this pass writes a
        line, the close-out's clock running again from there
        (`fixes_ended`)."""
        last_seen = self._log_last_written()
        halted = halt_requested()
        if halted and self.fixes_answer is None:
            self._fixes_halted()
        state = _read_json(self.state_path)
        if not isinstance(state, dict):
            print(f"Error: {self.state_path} does not exist or does not read — "
                  "the run loop has not run this slice, and the fixes pass "
                  "follows its close-out.", file=sys.stderr)
            sys.exit(2)
        if state.get("run_phase") != "done":
            print(f"Error: the run of slice {self.slice_name} is not over "
                  f"(run_phase {state.get('run_phase')!r}) — the fixes pass "
                  "follows its close-out; take the run to its end first.",
                  file=sys.stderr)
            sys.exit(2)
        if not store_path(self.slice_dir).is_file():
            print(f"Error: {store_path(self.slice_dir)} does not exist — there "
                  "is no close-out to take fixes from.", file=sys.stderr)
            sys.exit(2)
        why = fixes_delivery.refusal(state, self.fixes_answer)
        if why is not None:
            print(f"Error: the fixes pass does not take that answer — {why}.",
                  file=sys.stderr)
            sys.exit(2)
        self.state = state
        # An answer is kept whatever keeps the pass from starting: the command
        # that comes after this one carries none, and would push what the
        # operator has just left out.
        fixes_delivery.take(self, self.fixes_answer)
        if halted:
            self._fixes_halted()
        try:
            self._assert_spec_on_base()
            self._assert_current()
        except Bailout as e:
            print(f"Error: the fixes pass does not start — {e.details}",
                  file=sys.stderr)
            sys.exit(3)
        # Cleared on disk before anything else, as a resume clears it: a
        # stale exit under a live pass would read as the pass's end.
        self._owns_state = True
        killed = self.state.get("exit") is None
        over = self._fixes_were_over()
        self._note_untold((self.state.get("fixes") or {}).get("stops"))
        self.state.pop("exit", None)
        # An earlier stop's bailout.json goes with its exit: one present
        # after this pass is this pass's.
        (self.slice_dir / "bailout.json").unlink(missing_ok=True)
        self.state["driver"] = {**self._slice_lock.driver, "pass": "fixes"}
        push_ask.launched(self)
        # A test-fixer's round in its delivery is taken up again. The wrap-up's
        # session never is: the pass starts over from a clean slate.
        cut_short = self.state.get("in_flight") or {}
        self._reattach = (cut_short if cut_short.get("role") == "test-fixer"
                          else None)
        self.state["in_flight"] = self._reattach
        steps = take_close_out_steps(self.state)
        if killed:
            steps = fixes_ended(steps, last_seen)
        # The step its launcher listed pending, on record from here on: the
        # pass starts it, or ends without running and finishes it unrun.
        if not any(s.get("code") == FIXES_STEP for s in steps):
            steps.append(pilot_steps.make_step(FIXES_STEP, FIXES_LABEL))
        self.state[CLOSE_OUT_STEPS] = steps
        self._steps_key = CLOSE_OUT_STEPS
        self._save_state()
        if self.on_start is not None:
            self.on_start()
        try:
            try:
                self.project_dirs = kc_environment.load_project_dirs(self.repo_root)
            except Bailout as e:
                print(f"Error: the fixes pass does not start — {e.details}",
                      file=sys.stderr)
                sys.exit(3)
            self._assert_agents()
            if over:
                self.log("[fixes] the pass was over when its driver was "
                         "stopped: nothing is left to do")
            else:
                self._fixes_pass()
        except KeyboardInterrupt:
            self.devlock.release(self.log)
            self.log("[fixes] interrupted — state.json is current; the same "
                     "command takes the pass up again")
            print("Interrupted — run `fixes` again to take the pass up.",
                  file=sys.stderr)
            sys.exit(130)
        except Halted as halt:
            self.devlock.release(self.log)
            self.state.setdefault("halts", []).append(
                {**halt_facts(halt), "run_phase": "fixes", "ts": loop_basics._now_iso()})
            self._save_state()
            cause, lifts = halt_cause(halt)
            self.log(f"[fixes] HALTED {halt.where}: {cause} — the same command "
                     f"takes the pass up {lifts}")
            print(f"Halted {halt.where}: {cause} — run `fixes` again {lifts}.",
                  file=sys.stderr)
            sys.exit(EXIT_HALTED)
        except FixesSetupFailed as failed:
            self.devlock.release(self.log)
            self._fixes_stop(
                Bailout("fixes_setup", details=failed.details),
                "nothing is carded, and the same command takes the pass up "
                "once the repo is back")
        except Bailout as bail:
            self.devlock.release(self.log)
            self._fixes_stop(bail, "the same command takes the pass up")
        self.devlock.release(self.log)
        sys.exit(0)

    def _fixes_halted(self) -> None:
        """The pass's start that Pilot's halt refuses."""
        self._end_left_halted()
        print(f"Halted: {loop_halts.HALT_FILE} is present — Pilot's halt holds, and "
              "the fixes pass does not start"
              + (", with your answer on record" if self.fixes_answer else "")
              + ". Run the same command again once the file is gone.",
              file=sys.stderr)
        sys.exit(EXIT_HALTED)

    def _fixes_were_over(self) -> bool:
        """Whether the pass's driver before this one had brought it to its end
        and was killed or interrupted before it said so: a pass begun again
        would take the entries it carded for ruled `fix now` still, and push
        what was left out. One that ended by itself exits 0."""
        fx, driver = self.state.get("fixes"), self.state.get("driver")
        if (self.state.get("exit") or {}).get("code") == 0 \
                or not isinstance(fx, dict) or fx.get("stage") != "done" \
                or not isinstance(driver, dict) \
                or driver.get("pass") != "fixes":
            return False
        ended, began = fx.get("ended_at"), driver.get("started")
        return bool(ended and began) and datetime.fromisoformat(ended) \
            >= datetime.fromisoformat(began)

    def _fixes_stop(self, bail: Bailout, then: str) -> None:
        """A stop of the pass: bailout.json in `_bail`'s schema, with the
        question's document, and exit 4 for a question, else 3. Not `_bail`:
        the close-out is not rendered over the one Pilot wrote back, and the
        run's `bailouts` are the run's, so this one goes in the pass's `stops`.
        `then` says what takes the pass up."""
        path, document = self.slice_dir / "bailout.json", None
        if bail.question:
            try:
                document = str(run_questions.render_question_document(
                    self.slice_dir, bail, self.state.get("step"), fixes=True))
                self.log(f"[fixes] the question's document: {document}")
            except Exception as e:
                self.log("[fixes] the question's document was not written: "
                         f"{e}")
        payload = {"reason": bail.reason, "phase": None,
                   "details": bail.details, "question": bail.question,
                   "document": document, "attach": bail.attach,
                   "ts": loop_basics._now_iso()}
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        fx = self.state.get("fixes")
        if isinstance(fx, dict) and fx.get("stage") not in (None, "done"):
            fx.setdefault("stops", []).append({
                "reason": bail.reason, "question": bail.question,
                "details": _clip(bail.details, BAIL_DETAILS_CAP),
                "document": document, "ts": payload["ts"],
                **({"about": bail.about} if bail.about else {})})
            self._save_state()
        kind = "OPERATOR QUESTION" if bail.question else "BAIL-OUT"
        self.log(f"[fixes] {kind} ({bail.reason}): {bail.details[:300]}")
        self.log(f"[fixes] wrote {path}; {then}")
        print(f"{kind} ({bail.reason}) — see {path}", file=sys.stderr)
        sys.exit(4 if bail.question else 3)

    def _fixes_pass(self) -> None:
        """The pass from where state.json's `fixes` stands: taken up in its
        delivery or its record where a crash or a stop left it there — a push
        may be out by then — or started again from a clean slate from
        anywhere before (`_fixes_clean_slate`), as the first wrap-up is. A
        soft failure before the delivery lands nothing (`_fixes_leave_out`),
        and the delivery leaves out what it cannot push itself; the record and
        the end follow whatever happened. A repo the pass cannot set up is no
        soft failure, nor is a stop of its delivery: both go through to
        `_fixes`, before the record and the end."""
        delivery.end_left(self)     # before the installs, as at a run's start
        fx = self.state.get("fixes")
        stage = fx.get("stage") if isinstance(fx, dict) else None
        # `landing` is the delivery of a pass an older plugin stopped in
        if stage in ("landing", fixes_delivery.STAGE, "record"):
            fx["stage"] = ("record" if stage == "record"
                           else fixes_delivery.STAGE)
            self.log(f"[fixes] the pass is taken up at its {fx['stage']}")
            fixes_delivery.of_an_older_plugin(self, fx)
            self._fixes_step_start()
            if fx["stage"] == fixes_delivery.STAGE:
                self._fixes_repos_there()
        else:
            # what a stop before the delivery left is told by the session's own
            # record (`_fixes_clean_slate`)
            self.state.pop("stood", None)
            self._looked, before = True, None
            if stage not in (None, "done"):
                broken = take_back.unreadable(self.slice_dir)
                if broken:
                    raise FixesSetupFailed(
                        f"{broken}. The pass was interrupted, and what its "
                        "session wrote there cannot be told from what was "
                        "written since until the file reads: put it right by "
                        "hand, nothing in it was changed")
                self._fixes_clean_slate(fx)
                before = fx
            fx = self._fixes_begin(before)
            if fx is None:
                return
            ctx: dict = {"watch": {}, "guard": {}}
            try:
                self._fixes_run(fx, ctx)
            except FixesSetupFailed:
                raise
            except Exception as e:
                reason = (e.reason if isinstance(e, FixesLeftOut)
                          else e.details if isinstance(e, Bailout)
                          else f"{type(e).__name__}: {e}")
                self._fixes_leave_out(fx, ctx, reason)
        if fx["stage"] == fixes_delivery.STAGE:
            fixes_delivery.deliver(self, fx)
            fx["stage"] = "record"
            self._save_state()
        if fx["stage"] == "record":
            self._fixes_record(fx)
        self._fixes_end(fx)

    def _fixes_begin(self, before: dict | None = None) -> dict | None:
        """The pass's record, fresh, over what `worklist --fixes` names; None,
        and an outcome `nothing` on record, where it names nothing — the
        pass then ends at once, no dispatch, its step done unrun
        (`fixes_unrun`). Of `before`, the record of an attempt a stop ended, it
        keeps where the trees other sessions share stood as the pass first
        began (`since`), since nothing took back what was committed there, the
        entries the report had then (`known`), each with how many notes it had
        (`noted`), and the pass's branch."""
        now = loop_basics._now_iso()
        try:
            items = fixes_worklist(self.slice_dir)
            reason = None
        except ReportError as e:
            items, reason = [], f"its work list could not be read ({e})"
        if not items:
            self.state["fixes"] = {
                "stage": "done", "outcome": "nothing", "reason": reason,
                "started_at": now, "ended_at": now, "entries": {}, "repos": {}}
            self._save_state()
            # Its step, listed pending, done unrun with no duration, so the
            # continuation's list is whole and no estimate waits on it.
            self._progress(lambda steps: fixes_ended(fixes_unrun(steps, now),
                                                     now))
            self.log("[fixes] " + (reason or "nothing is ruled fix now")
                     + " — the pass ends, nothing done")
            return None
        before = before or {}
        had = (_read_json(store_path(self.slice_dir)) or {}).get("entries") or []
        fx = self.state["fixes"] = {
            "stage": "cut", "outcome": None, "reason": None,
            "branch": before.get("branch") or self._fixes_name(),
            "started_at": now, "ended_at": None, "store": None,
            "session": None,
            "entries": {entry["id"]: {
                "state": "pending", "landing": bool(entry.get("left_out")),
                "commit": None, "repo": None, "reason": None, "card": None}
                for entry, _ in items},
            "repos": {}, "spec_commits": [], "unsure": {}, "picked": {},
            # an older plugin's has the spec repo's alone, as its `store`
            "since": dict(before.get("since") or (
                {str(self.spec_root): before["store"]}
                if before.get("store") else {})),
            "known": before.get("known") or [entry["id"] for entry in had],
            "noted": before.get("noted") or {
                entry["id"]: len(entry.get("notes") or ()) for entry in had}}
        self._save_state()
        self._fixes_step_start()
        self.log("[fixes] the pass takes " + ", ".join(fx["entries"]))
        return fx

    def _fixes_step_start(self) -> None:
        """Pilot's tile shows the pass as a step of its own while it runs,
        in the close-out continuation's list (D2): `fixes` active — the one
        its launcher listed pending, or the step an earlier attempt left,
        started again with the time it ran kept — and the close-out's clock
        paused, so that its length is its own work alone."""
        started = loop_basics._now_iso()

        def begin(steps: list[dict]) -> list[dict]:
            steps = pilot_steps.pause(steps, started, CLOSE_OUT_STEP,
                                      reason=FIXES_PAUSE)
            return pilot_steps.start(steps, FIXES_STEP, FIXES_LABEL,
                                     started)

        self._progress(begin)

    def _fixes_run(self, fx: dict, ctx: dict) -> None:
        """The pass up to its delivery: its repos looked for, the store
        committed, the branches cut, a left-out wrap-up's commits picked, the
        repos set up, the dispatch, the trees settled, the session's card
        requests read and each entry's commits found. A soft failure raises; a
        repo that is gone raises FixesSetupFailed, a stop, before anything else
        is done."""
        label, branch = "[fixes]", self._fixes_branch()
        # 1. Each repo the pass works in, on disk.
        self._fixes_repos_there()
        # 2. The store as the pass found it, committed: what a clean slate
        # takes it back to, and what the session's writes are read against.
        fx["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the fixes pass",
            label=label)
        held = self._held_roots()
        shared = [(root, base) for root, base in self._touched_roots()
                  if self._is_shared(root) and str(root) not in held]
        for root, base in ((self.spec_root, self._base_branch(self.spec_root)),
                           *shared):
            # where an earlier attempt of the pass found it, if one did
            fx["since"].setdefault(str(root), self.git("rev-parse", base,
                                                       root=root))
        made = {str(root): fixes_delivery.naming(self, fx, root)
                for root in (self.spec_root, *(root for root, _ in shared))}
        self._save_state()
        before = _read_json(store_path(self.slice_dir)) or {}
        # 3. The branches, cut from each repo's current base, in the repos
        # the slice touched less those the plan holds.
        repos = self._wrap_up_repos(held)
        for root, base in self._unshared_roots():
            ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                       root=root)
        off: list[str] = []
        for root, base in repos:
            cur = self._current_branch(root)
            if cur != base:
                off.append(f"{root.name} is on {cur}, not {base}")
            ctx["watch"][str(root)] = {"root": root,
                                       "expected": base if cur == base else cur,
                                       "dirty": self._worktree_dirty(root)}
        for root, _ in self._unshared_roots():
            ctx["watch"].setdefault(str(root), {
                "root": root, "expected": self._current_branch(root),
                "dirty": self._worktree_dirty(root)})
        dirty = [root.name for root, _ in repos
                 if ctx["watch"][str(root)]["dirty"]]
        if dirty:
            raise FixesLeftOut("uncommitted changes in " + ", ".join(dirty)
                               + " before its dispatch")
        if off:
            raise FixesLeftOut("; ".join(off) + " — another run's branch, "
                               "which the pass does not move")
        pushing = self._push_on()
        for root, base in repos:
            if pushing:
                self._fixes_sync_base(root, base)
                ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                           root=root)
            # one that the clean slate could not undo
            self._fixes_free_branch(root, branch, base)
            sha = self.git("rev-parse", base, root=root)
            fx["repos"][str(root)] = {"branch": branch, "base": base,
                                      "cut": sha, "head": None, "commits": [],
                                      "landed": None, "pushed": False}
            self._save_state()      # first: a repo on it unsaid is nobody's
            self.git("checkout", "-b", branch, sha, root=root)
            self.log(f"{label} {branch} cut in {root.name} from {base} "
                     f"({sha[:12]})")
        # 4. A left-out wrap-up's landing: its commits picked onto the branch.
        for eid, ent in fx["entries"].items():
            if ent["landing"]:
                self._fixes_pick(fx, eid, branch)
        # 5. The dispatch, over every other entry, with the repos set up on
        # what is checked out for it by now.
        ids = [eid for eid, ent in fx["entries"].items() if not ent["landing"]]
        reasons: list[str | None] = []
        if ids:
            self._fixes_setup()
            fx["stage"] = "dispatch"
            self._save_state()
            verdict_path = self.slice_dir / "fixes_result.json"
            round_ = 1 + max((h.get("round") or 1
                              for h in self.state["history"]
                              if h.get("role") == "wrap-up"), default=0)
            try:
                reasons.append(self._dispatch_wrap_up(
                    self._fixes_prompt(repos, shared, made, branch,
                                       verdict_path),
                    verdict_path, fx, label=label, round_=round_, kind="fixes"))
            finally:
                # At a stop too: a commit or an edit after this is not its own.
                for key, info in fx["repos"].items():
                    info["own"] = put_aside.own(self, Path(key), branch,
                                                info["cut"])
                self._save_state()
        # 6. After the session, whatever its outcome: the trees settled, and
        # what it took back read off the store.
        reasons += self._wrap_up_settle(fx, ctx, branch=branch, label=label)
        self._fixes_cards_asked(fx, before, ids)
        found = [r for r in reasons if r]
        if found:
            # the card is what the operator reads of it
            raise FixesLeftOut(". ".join(filter(None, (
                "; ".join(found), put_aside.said(
                    put_aside.untold(self, "fixes")).rstrip(".")))))
        # 7. What each branch carries, what of a shared repo the session
        # reports, and an entry with nothing in either.
        self._fixes_read_commits(fx, branch, _read_json(verdict_path)
                                 if ids else {"commits": []})
        for eid in ids:
            ent = fx["entries"][eid]
            if ent["state"] == "pending" and not self._fixes_entry_commits(fx, eid):
                beside = fixes_delivery.unsure(fx, eid)
                ent.update(state="carded", card="driver", reason=(
                    f"{fixes_delivery.UNSAID}. {beside}" if beside else
                    "the wrap-up left it with no fix and no card request"))
        self._save_state()
        # 8. The rest is the pass's delivery (fixes_delivery.py).
        fx["stage"] = fixes_delivery.STAGE
        self._save_state()

    def _fixes_free_branch(self, root: Path, branch: str, base: str) -> None:
        """No branch of the pass's name in `root`, for it to cut its own. What
        is on one that is there may be a person's work, and is put aside."""
        if not self.git("branch", "--list", branch, root=root):
            return
        put_aside.leave(self, "fixes", root, branch, base, None, take=False)
        put_aside.report(self)

    def _fixes_setup(self) -> None:
        """`kc project setup` in each repo the pass works in, as at a run's
        start (`_setup_targets`), whose red stays a warning: called before a
        session or a gate of the pass works in them, once what it is to work on
        is checked out. A setup made earlier is on another tree, and a gate
        then goes red on the install and leaves good fixes out. One that raises
        is FixesSetupFailed."""
        try:
            self._setup_targets()
        except Exception as e:
            raise FixesSetupFailed(f"`kc project setup` could not be run: "
                                   f"{_one_line(e)} — fix it, then run the "
                                   "pass again") from e

    def _fixes_repos_there(self) -> None:
        """Each repo the pass works in, on disk, before anything else of the
        pass: the primary, every code repo of the run's `bases` and every repo
        a merged phase landed in, each once. The pass runs after the run's end,
        which removes a scratch clone once nothing in it is the run's alone
        (`_remove_scratch_clones`): a clone the plan names — a phase's
        `github:` Target, done or not, or a `## Push holds` entry — that is
        gone is cloned again, unowned, and put on the base the run recorded
        there.

        The roots come from the run's record, never through
        `_resolve_target`: a gone clone the run recorded resolves owned, and
        `ensure_clone` refuses it. A repo that is gone and is no scratch
        clone of the plan's, or a clone or a checkout that fails, is
        FixesSetupFailed, a line per repo."""
        bases = self.state.get("bases") or {}
        roots: list[Path] = []
        seen: set[Path] = set()
        for root in ([self.repo_root]
                     + [Path(key) for key in sorted(bases)
                        if not self._is_spec_root(Path(key))]
                     + [Path(landed["root"])
                        for _, landed in self._landed()[0]]):
            if root.resolve() not in seen:
                seen.add(root.resolve())
                roots.append(root)
        failed: list[str] = []
        clones: dict[Path, str] | None = None
        for root in roots:
            if (root / ".git").exists():
                continue
            gone = "is gone" if not root.exists() else "is no git checkout"
            if clones is None:
                clones = self._plan_clones()
            target = clones.get(root.resolve())
            if target is None:
                failed.append(f"{root} {gone}, and it is no scratch clone "
                              "the pass clones again — restore it, then run "
                              "the pass again")
                continue
            base = next((b for key, b in bases.items()
                         if Path(key).resolve() == root.resolve()), None)
            try:
                path = github_target.ensure_clone(target, owned=False)
            except (ValueError, OSError) as e:
                failed.append(f"{root} {gone}, and cloning `{target}` there "
                              f"again failed: {_one_line(e)} — clone it "
                              "there, then run the pass again")
                continue
            try:
                if base and self._current_branch(path) != base:
                    self.git("checkout", base, root=path)
            except (Bailout, OSError) as e:
                failed.append(f"{root} is cloned again, and {base}, the "
                              "branch the run recorded there, could not be "
                              f"checked out: {_one_line(e)} — check it out "
                              "there, then run the pass again")
                continue
            self.log(f"[fixes] {root.name} cloned again at {path}"
                     + (f", on {base}" if base else "")
                     + " — the run's end removed it")
        if failed:
            raise FixesSetupFailed("\n".join(failed))

    def _plan_clones(self) -> dict[Path, str]:
        """{the clone's path, resolved: its target} for every `github:`
        target the plan names — a phase's Target, done or not, and a `##
        Push holds` entry — computed, nothing touched."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return {}
        phases, _ = parse_plan(text)
        holds, _ = parse_push_holds(text)
        out: dict[Path, str] = {}
        for target in [p.target for p in phases] + [t for t, _ in holds]:
            if not github_target.is_github(target):
                continue
            try:
                out.setdefault(github_target.clone_path(target).resolve(),
                               target)
            except ValueError:
                continue
        return out

    def _fixes_sync_base(self, root: Path, base: str) -> None:
        """Bring a repo's local base up to `origin/<base>` before the fixes
        branch is cut there, where it is a plain ancestor of it — the
        continuation may come days after the run. Best effort: a fetch that
        fails, or a base with commits of its own, is a log line, and the
        branch is cut from the base as it stands; the landing rebases onto
        a moved origin."""
        try:
            self._fetch_origin(root)
        except Bailout as e:
            self.log(f"[fixes] origin not fetched in {root.name} ({e.details})")
            return
        origin = f"refs/remotes/origin/{base}"
        tip = self.git("rev-parse", "--verify", "--quiet", origin, root=root,
                       check=False)
        if not tip or self.git_ok("merge-base", "--is-ancestor", origin, base,
                                  root=root):
            return
        if not self.git_ok("merge-base", "--is-ancestor", base, origin,
                           root=root):
            self.log(f"[fixes] {base} in {root.name} has diverged from "
                     f"origin/{base} — the branch is cut from {base} as it "
                     "stands")
            return
        rc, out = self._git_attempt("merge", "--ff-only", tip, root=root)
        if rc:
            self.log(f"[fixes] {base} in {root.name} not brought up to "
                     f"origin/{base}: {_clip(out, 200)}")
            return
        self.log(f"[fixes] {base} fast-forwarded to origin/{base} in "
                 f"{root.name}")

    def _fixes_pick(self, fx: dict, eid: str, branch: str) -> None:
        """A left-out wrap-up's landing, ruled `fix now`: per
        repo, the wrap-up's commits (`<cut>..<head>` of its branch, as its
        event's `left_out` names them) cherry-picked onto the fixes branch,
        in order, the map from each to its pick kept in `picked`. A repo the
        pass does not branch, a commit gone, or a pick that conflicts —
        aborted — takes this entry's picks back in every repo, and the entry
        is carded with the reason. The store writes come back only once the
        commits landed (`_fixes_record_landing`)."""
        ent = fx["entries"][eid]
        try:
            entry = next(e for e in (_read_json(store_path(self.slice_dir))
                                     or {}).get("entries") or []
                         if e.get("id") == eid)
        except StopIteration:
            entry = {}
        rows = (entry.get("left_out") or {}).get("branches") or []
        starts: dict[str, str] = {}
        picked: dict[str, list[list[str]]] = {}
        why = None if rows else "its event names no branch to land"
        for row in rows:
            if why:
                break
            key, root = row.get("repo"), Path(row.get("repo") or ".")
            if key not in fx["repos"]:
                held = key in self._held_roots()
                why = (f"the plan holds {root.name}, where its branch is" if held
                       else f"{root.name}, where its branch is, is no repo the "
                            "pass branches")
                break
            head, cut = row.get("head"), row.get("cut")
            if not (head and cut and self.git_ok(
                    "merge-base", "--is-ancestor", cut, head, root=root)):
                why = (f"the wrap-up's commits on {row.get('branch')} in "
                       f"{root.name} are gone ({_clip(str(head), 12)})")
                break
            starts.setdefault(key, self.git("rev-parse", "HEAD", root=root))
            for sha in self.git("rev-list", "--reverse", f"{cut}..{head}",
                                root=root).split():
                rc, out = self._git_attempt("cherry-pick",
                                            "--keep-redundant-commits", sha,
                                            root=root)
                if rc:
                    files = self.git("diff", "--name-only", "--diff-filter=U",
                                     root=root, check=False).split()
                    self._git_attempt("cherry-pick", "--abort", root=root)
                    why = (f"the wrap-up's commit {sha[:12]} does not "
                           f"cherry-pick cleanly onto {branch} in {root.name}"
                           + (f" (conflicts in {', '.join(files)})" if files
                              else f": {_clip(out, 160)}"))
                    break
                picked.setdefault(key, []).append(
                    [sha, self.git("rev-parse", "HEAD", root=root)])
        if why:
            for key, sha in starts.items():
                self.git("reset", "--hard", sha, root=Path(key))
            ent.update(state="carded", card="driver", reason=why)
            self.log(f"[fixes] {eid}: the wrap-up's branches are not picked — "
                     f"{why}")
        else:
            fx["picked"][eid] = picked
            self.log(f"[fixes] {eid}: "
                     + ", ".join(f"{len(rows_)} commit(s) of the wrap-up picked "
                                 f"onto {branch} in {Path(key).name}"
                                 for key, rows_ in picked.items()))
        self._save_state()

    def _fixes_prompt(self, repos: list[tuple[Path, str]],
                      shared: list[tuple[Path, str]],
                      made: dict[str, list[list[str]]], branch: str,
                      verdict_path: Path) -> str:
        """FIXES_PROMPT. `made` is, by the root, what in the `shared` repos and
        the spec repo may be of an attempt that a stop ended
        (`fixes_delivery.naming`): the session says which is."""
        rows = [f"  - {root} — branch {branch} — check: "
                f"{self._wrap_up_gate_text(root, fixes=True)}"
                for root, _ in repos]
        rows += [FIXES_SHARED_ROW.format(
                     root=root, base=base,
                     check=self._wrap_up_gate_text(root, fixes=True))
                 for root, base in shared]
        stands = [f"  - `{sha[:12]}` in {root}: {subject}"
                  for root, commits in made.items() for sha, subject in commits]
        return FIXES_PROMPT.format(
            slice_name=self.slice_name,
            close_out_line=dispatch_line(self.report_path),
            close_out_verbs=textwrap.indent(
                verb_usage("worklist", "show", "restate", "propose", "note"),
                "  "),
            worklist=textwrap.indent(fixes_view(self.slice_dir, landing=False),
                                     "  "),
            repo_rows="\n".join(rows) or "  (none — the plan holds every code "
                                         "repo this slice touched)",
            diff_block=self._wrap_up_secrets(),
            spec_root=self.spec_root,
            made_block=(FIXES_MADE_BLOCK.format(rows="\n".join(stands))
                        if stands else ""),
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
            philosophy_line=self._philosophy_line(),
            verdict_path=verdict_path)

    def _fixes_cards_asked(self, fx: dict, before: dict,
                           ids: list[str]) -> None:
        """Each entry the session took back — its mark a card request it
        wrote in this pass — carded as the wrap-up's, its reason the first
        line of the section it restated."""
        now = _read_json(store_path(self.slice_dir)) or {}
        was = {e.get("id"): e for e in before.get("entries") or []
               if isinstance(e, dict)}
        for entry in now.get("entries") or []:
            eid = entry.get("id") if isinstance(entry, dict) else None
            if eid not in ids or fx["entries"][eid]["state"] != "pending":
                continue
            mark = entry.get("wrap_up") or {}
            old = was.get(eid) or {}
            if mark.get("outcome") != "card" or mark == old.get("wrap_up"):
                continue
            told = entry.get("restated") or {}
            said = ((told.get("body") or [""])[0]
                    if told and told != old.get("restated")
                    else (mark.get("text") or [""])[0])
            fx["entries"][eid].update(
                state="carded", card="wrap-up",
                reason=_clip("the wrap-up took the fix back"
                             + (f": {said}" if said.strip() else ""), 240))
        self._save_state()

    def _fixes_read_commits(self, fx: dict, branch: str,
                            verdict: dict | None = None) -> None:
        """What each fixes branch carries over its cut, `[sha, subject]` in
        order, and what the pass made in the repos that other sessions share,
        by the `verdict` of a session that ended well
        (`fixes_delivery.read_shared`)."""
        for key, info in fx["repos"].items():
            root = Path(key)
            if info.get("shared"):
                continue
            if not self.git("branch", "--list", branch, root=root):
                info["commits"] = []
                continue
            info["head"] = self.git("rev-parse", branch, root=root)
            out = self.git("log", "--reverse", "--format=%H%x1f%s",
                           f"{info['cut']}..{branch}", root=root)
            info["commits"] = [line.split("\x1f", 1) for line in out.splitlines()
                               if "\x1f" in line]
        fixes_delivery.read_shared(self, fx, verdict)

    def _fixes_entry_commits(self, fx: dict,
                             eid: str) -> list[tuple[str, str]]:
        """(repo, sha) of each commit the pass made for `eid` — its id in the
        subject, a pick of the left-out wrap-up's not counted — as its repo
        holds it now, the spec repo's last."""
        picked = {old_new[1] for repos in (fx.get("picked") or {}).values()
                  for rows in repos.values() for old_new in rows}
        out = [(key, sha) for key, info in fx["repos"].items()
               for sha, subject in info.get("commits") or []
               if sha not in picked and fixes_delivery.names_entry(subject, eid)]
        out += [(str(self.spec_root), sha)
                for sha, subject in fx.get("spec_commits") or []
                if fixes_delivery.names_entry(subject, eid)]
        return out

    def _fixes_leave_out(self, fx: dict, ctx: dict, reason: str) -> None:
        """A soft failure — every one of the first wrap-up's: nothing of the
        pass lands. The trees put back and every guarded ref where it stood;
        the fixes branches stay, unmerged, for whoever wants to read them;
        each entry the wrap-up did not take back itself is carded with the
        reason (in the record, `_fixes_record`). This is the way out before
        the pass's delivery, which leaves out what it cannot push itself
        (`fixes_delivery.deliver`). The store is not taken back:
        the wrap-up writes no record in the pass, and its card requests
        stand. Best effort: it cannot be a stop itself."""
        reason = " ".join(str(reason).split()) or "an unknown failure"
        self.log(f"[fixes] nothing of the pass lands: {reason}")
        branch = self._fixes_branch()
        try:
            self._wrap_up_settle(fx, ctx, branch=branch, label="[fixes]")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] the trees could not all be put back ({why})")
        try:
            self._fixes_read_commits(fx, branch)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] its commits could not be read ({why})")
        self.state.setdefault("fixes_left", {}).update(
            {key: info["head"] for key, info in fx["repos"].items()
             if info.get("head")})
        fx["reason"] = reason
        fx["stage"] = "record"
        self._save_state()

    def _fixes_record(self, fx: dict) -> None:
        """The record, the driver's, through close_out_fixes's functions: each
        landed fix ruled done with what was fixed, the gate on record, how its
        push ended and the commit as the upstream holds it (`fixes_landed`);
        a left-out
        wrap-up's landing ruled done, and what it wrote to the store brought
        back; each entry that did not land carded — the wrap-up's own card
        request kept, else the driver's (`fixes_card`) — its ruling left
        without a `did` for the continuation to file the card. Then the
        report rendered and committed. Idempotent over a pick-up: an entry
        recorded already is passed over."""
        ruled = {e.get("id"): e for e in (_read_json(store_path(
                     self.slice_dir)) or {}).get("entries") or []
                 if isinstance(e, dict) and (e.get("ruling") or {}).get("did")}
        for eid, ent in fx["entries"].items():
            if ent.get("written"):
                continue
            if ent["state"] == "pending" and eid in ruled:
                # recorded before a stop cut the pass short of saying so
                ent.update(state="landed", commit=(
                    (ruled[eid].get("strike") or {}).get("commit")
                    or ent.get("commit")))
            if ent["state"] == "pending":
                if ent["landing"]:
                    self._fixes_record_landing(fx, eid, ent)
                else:
                    self._fixes_record_fix(fx, eid, ent)
            if ent["state"] == "carded" and ent.get("card") == "driver":
                try:
                    fixes_card(self.slice_dir, eid, ent["reason"] or "")
                except ReportError as e:
                    self.log(f"[fixes] {eid}'s card request not written ({e})")
            if ent["state"] == "carded":
                with contextlib.suppress(ReportError):
                    fix_carded(self.slice_dir, eid)
            ent["written"] = True
            self._save_state()
        put_aside.report(self)      # but for what a card named
        # What the pass entered, and nobody has read: the document is answered.
        try:
            fx["asks"] = unasked(self.slice_dir, fx.get("known"))
        except ReportError as e:
            self.log(f"[fixes] what it entered was not read ({e})")
        self._render_report()
        try:
            self._commit_report(f"slice {self.slice_num}: close-out report "
                                "after the fixes pass", label="[fixes]")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] close-out report not committed ({why})")
        states = [ent["state"] for ent in fx["entries"].values()]
        fx["outcome"] = ("landed" if "carded" not in states
                         else "carded" if "landed" not in states else "partial")
        fx["stage"] = "done"
        fx["ended_at"] = loop_basics._now_iso()
        self._save_state()

    def _fixes_went(self, fx: dict, keys: Iterable[str]) -> str:
        """The gate over the fixes in the repos `keys` and how their pushes
        ended, as the record of a fix says it."""
        repos = list(dict.fromkeys(keys))
        return "; ".join(
            (f"{Path(key).name}: " if len(repos) > 1 else "")
            + f"{fixes_delivery.gated(self, fx, key)}, "
            + fixes_delivery.went(self, fx, key) for key in repos)

    def _fixes_rule(self, eid: str, did: str, key: str, sha: str,
                    pushed: bool) -> None:
        """`fixes_landed` with the commit as the upstream holds it; one the
        upstream does not hold — a project that does not push, a spec push
        not granted — is named in `did` instead, and so said."""
        if pushed:
            try:
                fixes_landed(self.slice_dir, eid, did, commit=sha, repo=key)
                return
            except ReportError as e:
                self.log(f"[fixes] {eid}'s commit not recorded on its upstream "
                         f"({e})")
        fixes_landed(self.slice_dir, eid,
                     f"{did} — `{sha[:12]}` is not on its upstream, so no commit "
                     "is recorded")

    def _fixes_record_fix(self, fx: dict, eid: str, ent: dict) -> None:
        """An entry whose every commit is on origin, or on the base of a
        project that does not push, ruled carried out; any other carded, with
        what became of each (`fixes_delivery.fate`), and one that a commit
        names of which nobody can say whose it is (`fixes_delivery.unsure`)."""
        at, beside = fixes_delivery.fate(fx, eid), fixes_delivery.unsure(fx, eid)
        spec = [(str(self.spec_root), sha)
                for sha, subject in fx.get("spec_commits") or []
                if fixes_delivery.names_entry(subject, eid)]
        back = [(key, sha) for key, sha in spec if slice_commits.stands(
            self, self.spec_root, sha, self._base_branch(self.spec_root))
            is False]
        if at.left or at.gone or at.undone or back or beside:
            ent.update(state="carded", card="driver",
                       reason=fixes_delivery.why_carded(
                           self, fx, at, [row for row in spec if row not in back],
                           back, beside))
            return
        mine = at.landed + at.there + spec
        if not mine:
            ent.update(state="carded", card="driver",
                       reason=fx.get("reason") or "the wrap-up left it with no "
                                                  "fix and no card request")
            return
        named = "; ".join(
            f"`{sha[:12]}` in {Path(key).name}"
            + (", a commit of origin's that had the same change"
               if (key, sha) in at.there else "") for key, sha in mine)
        key, sha = mine[0] if at.landed or at.there else mine[-1]
        pushed = (sha in fx["repos"][key].get("out", ()) if at.landed
                  else bool(at.there) or not self.state.get("spec_unpushed"))
        did = f"fixed in the fixes pass: {named} — " + (
            self._fixes_went(fx, [key for key, _ in at.landed]) if at.landed
            else "nothing of the pass's was left to push there" if at.there
            else "no gate of the fixes pass covers the spec repo")
        ent.update(commit=sha, repo=key)    # for a stop behind the ruling
        self._save_state()
        try:
            self._fixes_rule(eid, did, key, sha, pushed)
        except ReportError as e:
            self.log(f"[fixes] {eid} not recorded ({e})")
            ent.update(state="carded", card="driver",
                       reason=f"its fix landed in {named}, and its record could "
                              f"not be written: {e}")
            return
        ent.update(state="landed", commit=sha, repo=key)
        self.log(f"[fixes] {eid} landed: {named}")

    def _fixes_record_landing(self, fx: dict, eid: str, ent: dict) -> None:
        """A left-out wrap-up's landing, recorded: its picks landed, what it
        wrote to the store comes back over the store as it stands — every
        commit its strikes name remapped to the one that landed, the
        operator's rulings standing (`restore_wrap_up_writes`) — and the
        event is ruled done, naming what landed. A pick that somebody took out
        over a stop is named as that, and what its commit was to have fixed is
        not struck."""
        rows = [(key, old, new) for key, pairs in
                ((fx.get("picked") or {}).get(eid) or {}).items()
                for old, new in pairs]
        at = fixes_delivery.picks(fx, eid)
        there = [*at.landed, *at.there]
        if not there or at.left:
            ent.update(state="carded", card="driver",
                       reason=fixes_delivery.why_carded(self, fx, at)
                       if rows else "its branches were not picked")
            return
        # the picks as their branch holds them now (`fixes_delivery._read`)
        same = {(key, sha): by for key, info in fx["repos"].items()
                for sha, _, by in info.get("there") or ()}
        rows = [(key, old, same.get((key, new), new)) for key, old, new in rows]
        final = {old: new for key, old, new in rows if (key, new) in there}
        dropped = [old for _, old, _ in rows if old not in final]
        picked = {key: [new for of, _, new in rows
                        if of == key and (key, new) in there]
                  for key in dict.fromkeys(key for key, _ in there)}
        named = "; ".join(f"{len(shas)} commit(s) in {Path(key).name}, "
                          f"`{shas[-1][:12]}` the last"
                          for key, shas in picked.items())
        if dropped:
            named += (f"; {len(dropped)} more taken out by hand while the pass "
                      "stood stopped: "
                      + _join([f"`{sha[:12]}`" for sha in dropped]))
        restored: list[str] = []
        try:
            store = _read_json(store_path(self.slice_dir)) or {}
            rec = next(e for e in store.get("entries") or []
                       if e.get("id") == eid).get("left_out") or {}
            before = json.loads(self.specs_git(
                "show", f"{rec['before']}:{rec['path']}"))
            left = json.loads(self.specs_git(
                "show", f"{rec['store']}:{rec['path']}"))
            restored = restore_wrap_up_writes(
                self.slice_dir, before, left, final,
                f"the fixes pass landed its branches ({named})",
                dropped=dropped)
            back = (f"; what the wrap-up wrote to the store is back on "
                    f"{_join(restored)}" if restored else "")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] {eid}: what the wrap-up wrote to the store not "
                     f"brought back ({why})")
            back = "; what the wrap-up wrote to the store could not be brought back"
        key = next(iter(picked))
        sha = picked[key][-1]
        did = (f"landed the wrap-up's branches in the fixes pass: {named} — "
               f"{self._fixes_went(fx, picked)}{back}")
        try:
            self._fixes_rule(eid, did, key, sha, (key, sha) in at.there
                             or sha in fx["repos"][key].get("out", ()))
        except ReportError as e:
            self.log(f"[fixes] {eid} not recorded ({e})")
        ent.update(state="landed", commit=sha, repo=key)
        self.log(f"[fixes] {eid} landed: {named}"
                 + (f"; store writes back on {_join(restored)}" if restored
                    else ""))

    def _fixes_end(self, fx: dict) -> None:
        """The step done, its label saying what came of it, and a log line
        per entry — the lines `wait` prints at the end (`fixes_lines`)."""
        lines = fixes_lines(fx)
        counts = [(n, word) for n, word in (
            (sum(1 for e in fx["entries"].values() if e["state"] == "landed"),
             "landed"),
            (sum(1 for e in fx["entries"].values() if e["state"] == "carded"),
             "carded")) if n]
        label = FIXES_LABEL + (" · " + ", ".join(f"{n} {w}" for n, w in counts)
                               if counts else "")
        at = loop_basics._now_iso()

        def end(steps: list[dict]) -> list[dict]:
            steps = fixes_ended(pilot_steps.finish_step(steps, FIXES_STEP,
                                                        at), at)
            return [dict(s, label=label) if s.get("code") == FIXES_STEP
                    else s for s in steps]

        self._progress(end)
        for line in lines:
            self.log(f"[fixes] {line}")
        self.announce("fixes pass over: "
                      + (", ".join(f"{n} {w}" for n, w in counts) or "nothing"))

    def _fixes_clean_slate(self, fx: dict) -> None:
        """A pass that stopped before its delivery starts again from nothing:
        each tree it left on its branch put back on its base, a pick in
        progress aborted, the fixes branches deleted, and what its session
        wrote in the store taken back, but for what has an entry owed, since
        what it committed in a repo other sessions share stands. What is in a
        repo beside the driver's own picks, which no verdict says is the
        session's, is put aside (put_aside.py). Never a failure: what cannot be undone is
        logged, and the pass's own steps meet it again."""
        branch = self._fixes_branch()
        self.log("[fixes] an earlier pass stopped before its delivery — the "
                 "pass starts again from a clean slate")
        picked = {new for repos in (fx.get("picked") or {}).values()
                  for rows in repos.values() for _, new in rows}
        for key, info in (fx.get("repos") or {}).items():
            root = Path(key)
            if info.get("shared"):
                continue
            try:
                if self._current_branch(root) == branch:
                    self._git_attempt("cherry-pick", "--abort", root=root)
                put_aside.leave(
                    self, "fixes", root, branch,
                    info.get("base") or self._base_branch(root),
                    info.get("own"), picked, cut=True, take=False)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[fixes] {root.name} not put back ({why})")
        if fx.get("store"):
            try:
                self._wrap_up_restore_store(fx, what="the fixes pass",
                                            label="[fixes]", criteria=False)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[fixes] the store could not be taken back ({why})")
        put_aside.report(self)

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

    def _acceptance(self) -> bool:
        """Acceptance, on what Delivery left on the stage; True → loop
        again. It runs in every project: where one has `test_phase` off,
        nothing else would rule the criteria.

        A project's procedure checks the stage, so its round holds the devlock,
        which Delivery took where it pushed. A project with none keeps what
        Delivery took, and takes it itself only behind a rollout that failed,
        whose dispatch sends the session to look at the stage: after a stop
        another slice could have it by then. Where the round leaves a phase
        to run, the lock is let go: the phase, its review and the docs again
        can take an hour and more, and the next round of Delivery takes it
        before it pushes. Kept, where all that is left is a push."""
        if self.cfg.test_phase or (self.devlock.configured
                                   and delivery.broken(self)):
            self._acquire_devlock("acceptance")
        again = self._test_phase()
        delivery.tested(self)
        if self._has_unfinished_phase():
            self.devlock.release(self.log)
        return again

    def _all_out(self) -> bool:
        """The last look before the run ends: the plan holds no phase to run,
        one added in the push check's nudge included, and Delivery left
        nothing to push."""
        return not (self._has_unfinished_phase() or delivery.owes(self))

    # -- origin taken before the push (AIWF-319) -------------------------------
    #
    # The project's procedure had the test agent rebase what the slice
    # committed onto a moved origin and run the whole gate on the result,
    # under the lease, while the next slice waited: PilotApp slice 094 waited
    # 69 minutes for the lease with another slice's push already on origin,
    # and its own 41-minute gate after the rebase would have fitted inside
    # that wait. So where `[devlock] take_origin` is on, the driver takes
    # origin as a fresh phase's start does, and makes the full test run again
    # over the repos it came into, before it takes the lease, while it waits
    # for it, once it has it, and before each repo's push. Where a session
    # pushes, what the procedure orders under the lease stays the backstop,
    # for an origin that moves after that. Off by default: a project that has
    # not named its migrations would have a collision taken that its test
    # agent mends (`_migrations_on_both`).

    def _takes_origin(self) -> bool:
        """`ProjectConfig.takes_origin`, by `push.enabled` as it stands now
        where the pushes are the driver's own (`_push_on`)."""
        cfg = self.cfg
        if not cfg.test_phase:
            cfg = dataclasses.replace(cfg, push=self._push_on())
        return cfg.takes_origin

    def _test_round(self) -> int:
        """The number the next acceptance round runs under, before
        `_test_phase` draws it: the next, or the one an interrupted round
        banked."""
        pending = self._reattach_round("test-agent", None)
        return (self.state.get("test_rounds", 0) + 1 if pending is None
                else pending)

    def _test_origin(self, round_: int) -> list[dict]:
        """state.json's `test_origin` rows for acceptance round `round_`, in
        the order they were made."""
        return [row for row in self.state.get("test_origin") or []
                if row.get("round") == round_]

    def _take_test_origin(self) -> bool:
        """Fetch each code repo the run works in and take a moved origin into
        its base, every phase of the slice merged on it (`_onto_origin`):
        before a full test run is made (`red_run.full_test_run`), and before
        a push (delivery.py). True where a base moved, whose sweep the caller
        owes. A repo that
        took one is set up again, since origin's commits may have changed
        what it installs, and a sweep red on install state would reach the
        test agent as the slice's.

        Passed over: a repo the plan holds; one whose base has no commit
        origin lacks, which nothing here will push; and one left before on
        the same two commits. A fetch that fails is a log line, and the refs
        the last one left stand. Left for the test agent, with the reason, as
        `_onto_origin` leaves it, and where origin's commits and the slice's
        own both add migrations (`_migrations_on_both`).

        Every take, and every base left, is a row of `test_origin`, on disk
        before the next repo: `round`, `repo`, `base`, `origin` (its commit),
        the `own` and `behind` counts, `how` (`rebased`, `merged` or `left`),
        `head` (the base's commit then) and, for one taken, the `sweep` that
        ran on it (`_run_gate_sweep`), for one left, `why`. Pilot's halt
        stops the run before a repo is touched."""
        round_, held = self._test_round(), self._held_roots()
        taken: list[Path] = []
        for root, base in self._touched_roots():
            if str(root) in held:
                continue
            try:
                self._fetch_origin(root)
            except Bailout as e:
                self.log(f"[origin] not fetched in {root.name}, "
                         "the refs it has stand — "
                         + " ".join(e.details.split())[:300])
            tip = self.git("rev-parse", "--verify", "--quiet",
                           f"refs/remotes/origin/{base}", root=root,
                           check=False)
            line = self._line(root, base)
            if not tip or self.git_ok("merge-base", "--is-ancestor", tip,
                                      line, root=root):
                continue
            own = self.git("rev-list", "--count", f"{tip}..{line}", root=root)
            head = self.git("rev-parse", f"refs/heads/{line}", root=root)
            if own in ("", "0") \
                    or self._origin_refused.get(str(root)) == (tip, head):
                continue
            self._halt_point("before taking origin")
            behind = self.git("rev-list", "--count", f"{line}..{tip}",
                              root=root)
            both = self._migrations_on_both(root, line, tip)
            record, why = (
                self._origin_left(None, root, base, own, behind, both)
                if both else
                self._onto_origin(None, root, base, tip, own, behind))
            row = {"round": round_, "repo": str(root), "base": base,
                   "origin": tip, "own": int(own), "behind": int(behind)}
            if record is None:
                row.update(how="left", head=head, why=why)
                self._origin_refused[str(root)] = (tip, head)
            else:
                row.update(how=record["how"], sweep=None, head=self.git(
                    "rev-parse", f"refs/heads/{line}", root=root))
                taken.append(root)
            rows = self.state.setdefault("test_origin", [])
            if row not in rows:     # a resume leaves the same base again
                rows.append(row)
            self._save_state()
        self._setup_repos(taken)
        return bool(taken)

    def _migrations_on_both(self, root: Path, base: str,
                            tip: str) -> str:
        """Why the test agent is left a base where origin's commits and the
        slice's own both add migrations, empty where they do not. Read
        before anything moves, from both sides of the fork. At a phase's
        start the phase's gate owes the project's migration check and its
        writer mends a collision; here the only mend is the project's own
        procedure, which may order the slice's renumbered. Told only by
        `.aiworkflowrc`'s `[migrations]`, which describes the invoking repo:
        a project that names none has its origin taken whatever it brings."""
        if Path(root).resolve() != Path(self.repo_root).resolve() \
                or not self.cfg.migration_paths:
            return ""
        fork = self.git("merge-base", tip, base, root=root)
        theirs, ours = (self._added_migrations(root, f"{fork}..{end}")
                        for end in (tip, base))
        if not theirs or not ours:
            return ""
        return (f"both sides add migrations, origin {', '.join(theirs)} and "
                f"the slice {', '.join(ours)}")

    def _full_run_for_push(self) -> bool:
        """The full test run as the push needs it: made again in each repo
        origin's commits came into since (`_note_origin`), by the driver's
        take or at the start of a phase, and for a repo with no manifest that
        holds another's component, that component's suites. Every other repo's rows stand: what
        the slice wrote there since has the gates it was merged through and
        Delivery's, and PilotDeploy's origin moves with every green build of
        PilotApp's, whose suites have nothing to say of it. True where the run
        stands; False where it holds a red, which the loop's next pass routes
        (`_full_test_run`), a resume's first one included: `run_phase` says
        `sweep` until then."""
        sweep = self._ensure_gate_sweep()
        targets = self._sweep_targets()
        heads = self._sweep_heads(targets) if sweep.get("origin_since") else {}
        came = set(sweep.get("origin_since") or ()) & heads.keys()
        if came:
            at = self.state.get("run_phase")
            self.state["run_phase"] = "sweep"
            with self._step_aside():
                sweep = self._run_gate_sweep(targets, heads, only=came)
            if not self._sweep_reds(sweep):
                self.state["run_phase"] = at
                self._save_state()
        return not self._sweep_reds(sweep)

    def _origin_while_waiting(self) -> bool:
        """The wait for the lease's work (`DevLock.acquire`): a moved origin
        taken, and swept before the polling goes on. True, which ends the
        wait, where that run holds a red: its fixer and its phase need no
        lease, and another slice's hold can last an hour and more."""
        return self._take_test_origin() and not self._full_run_for_push()

    def _test_origin_line(self, round_: int) -> str:
        """Acceptance's `{origin_line}` in round `round_`: the last
        `test_origin` row of each repo, told while it still holds. A base
        taken or put right by hand since, over a stop, is what the agent
        finds."""
        swept = self.state["gate_sweep"]["commits"]
        lines = []
        for root, row in {row["repo"]: row
                          for row in self._test_origin(round_)}.items():
            left = row["how"] == "left"
            if left == self.git_ok("merge-base", "--is-ancestor",
                                   row["origin"], row["base"],
                                   root=Path(root)):
                continue
            facts = {"root": root, "base": row["base"],
                     "behind": row["behind"], "origin": row["origin"][:12]}
            lines.append(
                TEST_ORIGIN_LEFT.format(why=row["why"], **facts) if left else
                TEST_ORIGIN_TAKEN.format(
                    how=ORIGIN_TAKEN_HOW[row["how"]].format(base=row["base"]),
                    swept=(TEST_ORIGIN_SWEPT if root in swept
                           else TEST_ORIGIN_UNSWEPT), **facts))
        return "".join(lines)

    def _acquire_devlock(self, purpose: str,
                         work: Callable[[], bool] | None = None) -> bool:
        """Idempotent — a caller that finds it held keeps it. Delivery takes it
        before the first push and keeps it for Acceptance, and the
        run lets it go once that is over, or where it goes back to write.
        `work` is what the wait for it does meanwhile
        (`DevLock.acquire`), and False says that it ended the wait."""
        if self.devlock.held:
            return True
        self.announce(f"acquiring devlock ({purpose})")
        return self.devlock.acquire(
            f"slice {self.slice_num} {purpose}", self.log, self._sleep,
            halt=halt_requested, work=work)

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
