#!/usr/bin/env python3
"""Run loop — drives a slice's phased plan through the dev loop.

The Markdown plan is the queue; this driver is its bookkeeper (see
${CLAUDE_PLUGIN_ROOT}/docs/run-loop.md — the canonical contract). The plan
(<slice>/plan.md) holds phases as `### P<id> — <title>` headings, each opening
with a `Target:` line naming a `kc project list` component, a sibling repo, or
a GitHub repo the driver clones into the scratch root (`github:<owner>/<repo>`).
Document order is authoritative; ids are labels. Per unfinished phase, in
order: fetch the target repo (nothing else in a run refreshes a
remote-tracking ref, so an unfetched clone dates an agent's read of
`origin/<base>` to the day it was cloned) and fast-forward a base with no
commits of its own → branch → executor session (fresh code-writer) →
deterministic gate (a red is measured — the red commands again on the tree,
and on the merge base — then goes to the test-fixer and, where it hands the
red back, to a fresh executor fix round, capped) → gate-checked merge → the
driver stamps `✅ DONE <date>` on the phase heading. Only the driver stamps.

After the plan's last phase the driver splits what the run grew, once: the
refactor check (refactor_check.py) counts the files the stage repo's
`[refactor]` table holds, each Target holding one gets a split phase run like
any phase, and a file the count after them still finds is a decision in the
close-out report. Then it runs the loop-tail gate sweep — `kc project
lint` + `build` + `test`, per component, across every touched repo with a kc
manifest — and the commit-stamped report rides the loop-tail dispatches as
deterministic fact, under one principle: a branch whose gates are red is not
pushed, so a red tree is decided on at the consult (fixing phase or bail),
never discovered at push time. Then the slice review (AIWF-290): one
code-reviewer over every phase no review has read — the whole slice the
first time — whose funded findings become fix phases the driver appends,
one per Target, run like any phase and read by the cycle's next round
(round 1's findings tagged blocking fund them; from round 2 only a finding
tagged blocking on an anchor does, and at the last round, or on a
`critical`, the run asks the operator); a red sweep goes to the consult
before the review. Then a completion consult (may append phases — the loop
picks them up, and the review reads them before the next consult), then the
test phase ("read the
slice-testing-strategy doc and execute" — the driver holds the devlock;
under that hold pushing and rolling dev for verification is pre-authorized;
a clean pass is checked for a verdict on every acceptance criterion, one
nudge then a bail, and one that left any repo the slice touched behind its
origin is nudged, capped, then bails; with no test phase the completion
consult records the verdicts and its `complete` is checked the same way),
then the doc phase ("read the slice-doc-plan
doc and execute", diff-based, single writer, gated by the driver's own
lint+build+test sweep) — and between its writer and that sweep the wrap-up:
one `dev:wrap-up` session on what the close-out report's table gave it, its
commits on branches of its own, gated and landed with the doc phase or left
out whole, never a reason to stop the run (a project with no doc phase runs
it all the same). Phases appended by the consult or the test phase
re-enter the loop through a generation bar: the first generation appends
only work the plan owes and no phase delivered, the second blocking work
only, a third pending generation bails to the operator.

The driver's part in the slice's close-out report (<slice>/close-out.json,
the store, and the close-out.md and close-out-record.md rendered from it —
${CLAUDE_PLUGIN_ROOT}/docs/close-out.md): create it if the plan loop did
not, name it and close_out.py (the only way to write to it) in every
dispatch, enter refuted findings and the findings a slice review leaves
unresolved through that tool, hand the completion consult the live entries
owed before the push (close_out.owed_before_push) and, where a test phase
runs, those due before it (close_out.owed_before_test), dispatch the
wrap-up, render it before the doc phase, after the wrap-up, at every bail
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
branches of its own (`phase/<NNN>-fixes`), the driver gates them once over
the stack as it gates the first wrap-up's, lands and pushes them under the
run's grants and holds, and records each — `rule` with the commit as the
upstream holds it, or a card request where it did not land — and it lands a
left-out wrap-up's branches where its event was ruled so. First it sets up
each repo it works in as a run's start does, cloning again a scratch clone
the run's end removed. It takes run.lock and records its exit as `run` does,
so `wait`, `status` and `stop` work on it; its record is state.json's
`fixes`. It exits 0 whatever became of the fixes, 130 interrupted, 7 halted,
2 or 3 refused at the start, and 3 where a repo it works in cannot be set up:
bailout.json's `fixes_setup`, nothing carded, every `fix now` mark left on,
and the same command takes the pass up once the repo is back.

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
    run_loop.py progress <slice-dir> --close-out start|done|pending|active
    run_loop.py wait <slice-dir> [--for SECONDS]
    run_loop.py stop <slice-dir>
    run_loop.py status <slice-dir>

Exit codes of run: 0 slice complete · 3 bailed on an error (bailout.json
written) · 4 bailed with an operator question (bailout.json written) ·
7 halted: Pilot's halt file (HALT_FILE) was present at a safe point
(state.json current, the stop in `halts`; --resume carries on once it is
gone) or at the start (nothing ran) · 2 usage/precondition error ·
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
import ast
import contextlib
import copy
import fcntl
import functools
import json
import os
import re
import select
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import traceback
import warnings
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import asks  # noqa: E402
import checks  # noqa: E402
import debrief  # noqa: E402
import github_target  # noqa: E402
import labeller_tools  # noqa: E402
import long_run  # noqa: E402
import pilot_progress  # noqa: E402
import project_config  # noqa: E402
import refactor_check  # noqa: E402
from close_out import (  # noqa: E402
    ReportError,
    _join,
    _prose,
    add_note,
    append_entry,
    counts_line,
    dispatch_line,
    entry_counts,
    find_by_headline,
    fixes_card,
    fixes_landed,
    fixes_view,
    fixes_worklist,
    init_report,
    live_entries,
    owed_before_push,
    owed_before_test,
    prerun_actions,
    record_path,
    render_report,
    report_path,
    restore_wrap_up_writes,
    set_left_out,
    stamp_header,
    store_path,
    strike_entry,
    verb_usage,
    worklist,
    worklist_view,
    wrap_up_dropped,
)
from redact_secrets import RedactionError, is_examined, redact  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration — the one place models and efforts are set. Every outer
# dispatch passes its model/effort explicitly (`kc session create-headless
# --model M --reasoning-effort E`); sub-agents inherit from the dispatching
# session, which is the intended mechanism. The always-Sonnet agents
# (test-agent, test-fixer) additionally pin `model:` in their own
# definitions, so they stay Sonnet even when dispatched as sub-agents.
# ---------------------------------------------------------------------------

MODELS: dict[str, tuple[str, str | None]] = {
    "code-writer": ("opus", "xhigh"),
    "code-reviewer": ("opus", "xhigh"),
    "doc-writer": ("opus", "xhigh"),
    "wrap-up": ("opus", "xhigh"),
    "consult": ("opus", "xhigh"),
    "test-agent": ("sonnet", None),
    # dispatched by the driver itself on a phase gate's red and on a sweep
    # flake, and as a sub-agent by the test and doc phases
    "test-fixer": ("sonnet", None),
}

# The plugin name. Installed agents resolve as `dev:<role>`; the driver
# dispatches by the namespaced name so the lookup cannot land on a
# same-named agent the target repo happens to ship.
AGENT_NAMESPACE = "dev"

# Roles the driver dispatches with --agent, plus the sub-agents the procedure
# docs route to. `kc session create-headless --agent` does not validate the
# name — an unknown agent spawns a plain SDK session that answers anyway — so
# the driver asserts these definitions exist before any dispatch.
REQUIRED_AGENTS = ("code-writer", "code-reviewer", "doc-writer", "wrap-up",
                   "test-agent", "test-fixer")

# Where those definitions live: this script is <plugin>/tools/run_loop.py, so
# the agents ship one level up. Resolved from __file__, not the target repo —
# the workflow is plugin-shipped and a run can target any repo.
AGENTS_DIR = Path(__file__).resolve().parents[1] / "agents"

TIMEOUTS = {
    "code-writer": 7200,
    # one review reads the whole slice's diff, not one phase's (AIWF-290)
    "code-reviewer": 7200,
    "consult": 1800,
    "test-agent": 14400,   # includes a CI build wait and live checks
    "test-fixer": 3600,
    "doc-writer": 7200,
    "wrap-up": 7200,
}

GATE_TIMEOUT = 3600
NUDGE_TIMEOUT = 900

# A run-start `kc project setup`, per repo (`_setup_targets`): an install
# still going after 15 minutes is hung, and the run goes on without it.
SETUP_TIMEOUT = 900

# How often a running send is asked for its session id. The engine reports it
# from the turn's first stream event, so the id is knowable seconds in — and a
# round whose send hangs after the turn is reattachable only if the driver
# heard it (#957).
SESSION_ID_POLL = 5

# The loop-tail sweep and the doc gate run all three verbs; the per-phase
# gate runs test and lint (AIWF-105), and build breakage there surfaces at
# loop tail, where fixing it costs one phase instead of a per-phase tax.
SWEEP_VERBS = ("lint", "build", "test")

# What a sweep `test` row keeps of its run beside kc's lines (AIWF-94). A
# suite's own report is `test_results.md`, in the component's directory or at
# the repo root — where a ModernAppTemplate repo's backend and frontend suites
# both write it, so the second overwrote the first's failure cause; and
# Playwright keeps a failing test's logs and error-context.md under the
# component's `test-results/`, which its next run empties. Template
# conventions, not a project's names.
TEST_RESULTS_NAME = "test_results.md"
TEST_RESULTS_DIR = "test-results"
# A red row's test-results/ copy stops at this many bytes, a backstop. Video
# and traces are off by default in ModernAppTemplate's frontend since v0.21.0;
# what grows is each test's own logs, a test late in its worker carrying that
# worker's whole log so far. PilotApp slice 038's sweep r2 left 405 files
# (505.9 MB) out, the failing test's backend.log among them, while passing
# tests' folders filled the cap (AIWF-170). So a failed test's files — those
# under a folder Playwright wrote TEST_FAILED_MARK into — are copied first,
# smallest first, and the rest fills what is left of the cap.
TEST_RESULTS_DIR_CAP = 50 * 1024 * 1024
TEST_FAILED_MARK = "error-context.md"
# A file's mtime comes off the kernel's coarse clock, which runs up to a tick
# behind time.time(): a file a command wrote at once can read as older than
# the command's start by that much, which "at or after the start" allows.
MTIME_SLACK_S = 1.0

# kc's exit code for "nothing ran in the requested scope" (KC-81): `kc
# project test|build|lint` exits 3 when its selection holds no statement for
# the verb — `--project X` where X has none, or no `--project` and no
# component with any. Beside it, 0 is green, 1 red and 2 a usage error. It is
# neither green nor red: there is nothing to fix, and nothing was proved.
KC_NOTHING_RAN = 3

# Every dispatch that names a `kc project … --project <component>` gate says
# what exit 3 means there, so a session never spends turns fixing a "failure"
# that is a component with no statement for the verb. No closing period: the
# executor templates close the sentence `{gate_hint}` ends.
NOTHING_RAN_HINT = ("Exit 3 is kc's \"nothing ran\" — not red, nothing to "
                    "fix: the component declares no statement for the verb; "
                    "say what you checked instead")

# A spec-repo phase's gate opens with the plugin's spec check (AIWF-68 —
# AnsibleSpecs has no manifest, script or CI, so every phase there wrote a
# throwaway check and the driver's gate had nothing to run), and goes on to
# the repo's own `kc project test` where its tree has a manifest: the rules
# one spec repo alone holds. The check's entry in `gate_projects`, where
# every other entry is a project, carries this name.
SPEC_CHECK_NAME = "spec_check"

# A phase on the invoking repo whose diff adds a file under `.aiworkflowrc`'s
# `migrations.paths` closes its gate with the project's migration check
# (AIWF-140 — PilotApp slice 036's migrations from P1 and P5 reused revision
# ids origin's had, and only a close-out entry of its P5 writer said so before
# the test phase's push was rejected). Like the spec check its entry in
# `gate_projects` is no project; like a lint it reds the gate and never makes
# one green.
MIGRATION_CHECK_NAME = "migration_check"

# What the spec check is, as a gate hint names it.
SPEC_CHECK_HINT = ("the plugin's spec check, `{argv}`, which lists every "
                   "whitespace error, conflict marker, ragged Markdown table, "
                   "unclosed code fence and unparseable JSON file in what "
                   "the phase changed since its base, one `path:line: what` "
                   "each")


# The component `Target: root` names — the repo as a whole to a plan's
# authors — and the gate it falls back to when root declares no tests, or,
# for the lint beside it, no lint.
ROOT_COMPONENT = "root"
REPO_GATE_ARGV = ["kc", "project", "test"]
REPO_LINT_ARGV = ["kc", "project", "lint"]

# Gate-fix rounds against a red gate, per phase: each the driver's
# measurement of the red, the test-fixer, and — where it hands the red back —
# an executor fix round (`_gate_until_green`).
GATE_FIX_CAP = 3
# Nudges at the test session over a repo it committed to but never pushed.
# The driver checks rather than pushes: a slice touching several repos may
# need an order only the agent running the verification knows.
PUSH_NUDGE_CAP = 2
# A verdict nudge the harness swallows says the session was cut mid-wait,
# and is answered by resuming it to recover what it was waiting on.
LOST_WAIT_CAP = 2   # mid-wait recoveries per round: the doc-writer yields twice
# The last round of a slice review's cycle the loop funds fix phases from
# itself. Round 1's fixes are automatic; from round 2 on only a finding that
# clears the bar funds one (`review_call`), and at this round such a finding,
# like a `critical` at any round, goes to the operator. A further round is
# the operator's to fund, one at a time.
REVIEW_ROUND_CAP = 3
# Append-phase generations (completion consult + test phase): the first
# absorbs in-scope touch-ups, the second appends blocking work only, a third
# pending generation bails to the operator.
GENERATION_CAP = 2
# A bail's details as its `bailouts` row keeps them for the close-out report's
# event entry: enough for the git error or the agent's summary,
# short of a whole log. bailout.json keeps them whole.
BAIL_DETAILS_CAP = 600
# Where a stop no phase owns happened, by the `run_phase` it left: the
# entry's headline. `phases` with no phase is between them, or before any.
BAIL_STAGES = {"review": "at the slice review",
               "consult": "at the completion consult",
               "test": "in the test phase", "docs": "in the doc phase"}
# The spawn environment of every dispatched session (plan_loop imports it).
# Ephemeral sessions must not pay the 1-hour cache-write premium; and the
# prefix they carry on every turn is trimmed of what no headless role uses —
# the operator's auto-memory (per-user, per-cwd, never read or written by a
# dispatched role) and Claude Code's bundled skills (code-review, dataviz,
# … — never invoked by one). Measured 2026-08-23 at ctx1 −3.3 k tokens per
# session (≈ 10 % of the 32 k prefix), identical across roles. The plugin's
# own agents and skills still register.
SPAWN_ENV = {
    "FORCE_PROMPT_CACHING_5M": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_BUNDLED_SKILLS": "1",
}

# Set on every session `run_kc_session` creates, whatever the caller's
# extra_env: the operator's session-start hook on the shared home injects
# its delegation prose into every top-level session that lacks it, and a
# dispatched role does its work itself (agent-dispatch.md § Spawning).
LAUNCH_ENV = {"NO_ORCHESTRATION": "1"}

# The claude flags `create-headless` passes through to the spawned claude
# (kc's own pass-through, under claude's flag names), finishing the prefix
# trim SPAWN_ENV starts — agent-dispatch.md § Spawning has the why and the
# numbers. `--disable-slash-commands` for every role (the plugin's agents
# are not skills and still register); `--strict-mcp-config` for every role
# but the test-agent, which keeps the operator's MCP servers because it
# drives CI through Jenkins. Sub-agents inherit the parent's trim.
SPAWN_FLAGS = ("--disable-slash-commands",)

# What a strict role passes beside `--strict-mcp-config`: kc's
# `--disable-fleet-admin`, because strict keeps the fleetAdmin registration
# kc prepends as an `--mcp-config` (KubeCoder D300), and a role's contract
# gives it no reach over other environments. Where the environment holds no
# grant the flag changes nothing.
STRICT_FLAGS = ("--strict-mcp-config", "--disable-fleet-admin")
MCP_ROLES = frozenset({"test-agent"})

# The operator's MCP servers every dispatched role keeps, named one by one and
# copied verbatim out of the user-level `~/.claude.json` (`mcpServers`) into a
# config of the loop's own, which `--mcp-config` names beside
# `--strict-mcp-config`. Everything else in that file stays out of a role's
# session, so the trim above and its reason — no tracker reach, no tool
# schemas a role never calls — still hold. Fieldnotes is where a role posts
# the friction it hit while working, which is why every role needs it.
# Gitblit is the read-only mirror of the operator's GitHub repos, so a role can
# search the code of repos the environment does not check out (a slice ruling
# may point it at gitblit's `find_files`); it needs no token. The KubeCoder
# worker carries `notification`, so a ruling that asks a role to keep the
# operator posted works as written. Naming the servers here is fine:
# AIWorkflow is bespoke to this host.
PROMOTED_MCP_SERVERS = ("fieldnotes", "gitblit", "kubecoder-worker")

# The servers a strict role keeps beyond the promoted ones, copied the same
# way into a config of its own (AIWF-131). Jenkins is the test-agent's to
# drive and the wrap-up's to read: the wrap-up checks an entry whose claim
# turns on a build in the build itself, its log and its tests, and its agent
# file says never to trigger one. No other role gets it.
ROLE_MCP_SERVERS = {"wrap-up": ("jenkins",)}

# The two sides of that copy. A promoted entry may carry a bearer token, so the
# copy lives under the user's home, which no repo contains — never a command
# line, a log line, state.json or a slice folder. The path is stable and the
# content identical from every writer (one home serves the environments
# running loops concurrently) and the write is atomic, so a concurrent reader
# sees one version or the other, never half a file. A role with servers of
# its own has its own file beside it (`promoted_mcp_file`).
USER_CLAUDE_JSON = ".claude.json"
PROMOTED_MCP_FILE = ".claude/aiworkflow-promoted-mcp.json"


def _user_home() -> Path:
    """The home both sides of the promoted-MCP copy live under — one seam, so
    a test never reads or writes the operator's own files."""
    return Path.home()


def promoted_mcp_servers(role: str | None = None) -> tuple[str, ...]:
    """The servers a strict role's session keeps: PROMOTED_MCP_SERVERS, then
    the role's own (ROLE_MCP_SERVERS)."""
    return PROMOTED_MCP_SERVERS + ROLE_MCP_SERVERS.get(role, ())


def promoted_mcp_file(role: str | None = None) -> str:
    """The home-relative config a role's `--mcp-config` names:
    PROMOTED_MCP_FILE, shared by every role without servers of its own, or
    `aiworkflow-promoted-mcp-<role>.json` beside it for one with them — a
    role's file is the same on every call, as a nudge's flags must be."""
    if role not in ROLE_MCP_SERVERS:
        return PROMOTED_MCP_FILE
    return f"{PROMOTED_MCP_FILE.removesuffix('.json')}-{role}.json"


def promoted_mcp_config(source: Path | None = None,
                        role: str | None = None) -> tuple[dict, list[str]]:
    """The role's servers (`promoted_mcp_servers`) as an `--mcp-config`
    payload, copied verbatim out of the user-level `~/.claude.json`, plus
    the names that file did not hold. A missing file, unreadable JSON or a
    missing `mcpServers` promotes nothing and is not an error — the role
    spawns without the server rather than the run failing. Only user-level
    `mcpServers` is read; the per-project sections of that file are not."""
    src = Path(source) if source is not None else _user_home() / USER_CLAUDE_JSON
    try:
        data = json.loads(src.read_text())
    except (OSError, ValueError):
        data = {}
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        servers = {}
    wanted = promoted_mcp_servers(role)
    promoted = {name: servers[name] for name in wanted if name in servers}
    missing = [name for name in wanted if name not in promoted]
    return {"mcpServers": promoted}, missing


def write_promoted_mcp_config(source: Path | None = None,
                              dest: Path | None = None,
                              role: str | None = None
                              ) -> tuple[Path | None, list[str]]:
    """Write the role's promoted config to `dest` (by default its
    `promoted_mcp_file` under the home) — mode 0600, atomically (temp file in
    the same directory, then os.replace) — and return (its path, the lines
    to log). The path is None when nothing was promoted or the write failed;
    neither stops a run."""
    config, missing = promoted_mcp_config(source, role)
    who = (f"the {role} spawns" if role in ROLE_MCP_SERVERS
           else "dispatched roles spawn")
    notes = [f"promoted MCP server {name!r} is not in ~/{USER_CLAUDE_JSON} — "
             f"{who} without it" for name in missing]
    if not config["mcpServers"]:
        return None, notes
    target = (Path(dest) if dest is not None
              else _user_home() / promoted_mcp_file(role))
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(target.parent),
                                   prefix=".promoted-mcp-", suffix=".json")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w") as handle:
                json.dump(config, handle, indent=2)
            os.replace(tmp, target)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    except OSError as exc:
        notes.append(f"could not write the promoted MCP config: {exc}")
        return None, notes
    return target, notes


# The promoted flags, computed once per process for each config
# (`promoted_mcp_file`): a nudge resumes the session a dispatch created and
# must carry the same prefix, so the answer cannot move mid-run. Each is
# rewritten at the first dispatch that names it, which is what picks up a
# changed `~/.claude.json` on the next run.
_PROMOTED_MCP: dict[str, list[str]] = {}


def _silent(_msg: str) -> None:
    """The default log sink — a caller that passes none hears nothing."""


def _promoted_mcp_flags(role: str | None = None, log=None) -> list[str]:
    """`--mcp-config <path>` for the role's promoted servers, or nothing at
    all when none of them was found."""
    key = promoted_mcp_file(role)
    if key not in _PROMOTED_MCP:
        path, notes = write_promoted_mcp_config(role=role)
        for note in notes:
            (log or _silent)(note)
        _PROMOTED_MCP[key] = ["--mcp-config", str(path)] if path else []
    return list(_PROMOTED_MCP[key])


def spawn_flags(role: str | None, log=None) -> list[str]:
    """The pass-through flags for one dispatch — or for the nudge of one,
    which resumes the same session and must carry the same prefix."""
    flags = list(SPAWN_FLAGS)
    if role not in MCP_ROLES:
        flags += STRICT_FLAGS
        flags += _promoted_mcp_flags(role, log)
    return flags

# The devlock wait: poll the flock nonblocking so the wait is loggable and
# bounded (a session crash releases the lease via fd close, so a very long
# hold is a stuck holder, not a working one).
DEVLOCK_POLL = 15
DEVLOCK_MAX_WAIT = 4 * 3600

# The account's session-limit window: a session killed by it surfaces the
# API's notice ("You've hit your session limit · resets 10:10pm
# (Europe/Amsterdam)") as its whole output instead of doing any work. That is
# an account state, not an agent outcome — the driver waits it out and
# redispatches the same round.
SESSION_LIMIT_RE = re.compile(r"you[’']ve hit your session limit", re.IGNORECASE)
SESSION_LIMIT_RESET_RE = re.compile(
    r"resets\s+(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>[ap]\.?m\.?)"
    r"(?:\s*\((?P<zone>[^)]+)\))?", re.IGNORECASE)
SESSION_LIMIT_GRACE = 300         # the stated reset is approximate: wait past it
SESSION_LIMIT_FALLBACK = 1800     # no parseable reset: retry in half an hour
SESSION_LIMIT_MAX_SLEEP = 12 * 3600   # no single wait may exceed this

# Pilot's halt (docs/pilot.md § The nudge and the halt): Pilot writes this file
# into the environment while a usage halt or the project's pause holds, and
# deletes it when neither does. Present, the loop stops at its next safe
# point and exits EXIT_HALTED; present at the start, it does not start. A
# module constant so the suites point it away from the host's own.
HALT_FILE = Path("/work/.quota-limit-halt-requested")
HALT_POLL = 60        # seconds between looks at it during a long sleep
EXIT_HALTED = 7       # the run's, and the plan loop's; never `wait`'s 5 or 6

VERDICTS = {
    "code-writer": {"done", "question", "action", "blocked"},
    "code-reviewer": {"signoff", "issues", "critical"},
    "test-agent": {"clean", "findings", "action", "blocked"},
    "test-fixer": {"clean", "issues", "blocked"},
    "doc-writer": {"done", "question", "blocked"},
    "wrap-up": {"done", "blocked"},
}
# The wrap-up's verdict beside its outcome: lists of entry ids, each optional,
# carried onto its history row as the agent reported them. A key the driver
# does not know is ignored, never a protocol failure — nothing about the
# wrap-up's verdict stops a run.
WRAP_UP_LISTS = ("fixed", "folded", "cards", "words", "left", "relabelled")


class Bailout(Exception):
    """A terminal stop. `question=True` marks an operator question (exit 4);
    everything else is an error (exit 3). A question's `asks` are the asks
    its document puts (`question_asks`), each `{kind, headline, body}` with
    the block's fields; without them the reason's own are put."""

    def __init__(self, reason: str, phase: str | None = None,
                 details: str = "", consult: str | None = None,
                 question: bool = False, asks: list[dict] | None = None,
                 attach: list[str] | None = None):
        super().__init__(reason)
        self.reason = reason
        self.phase = phase
        self.details = details
        self.consult = consult
        self.question = question
        self.asks = asks
        # files the question's document carries, slice-relative
        # (`question_renders`)
        self.attach = list(attach or [])


class Halted(BaseException):
    """Pilot's halt file, seen at a safe point (`halt_requested`). A
    BaseException, as KeyboardInterrupt is: it passes every `except
    Exception` on its way out — the wrap-up's leave-out among them — along
    the path an interrupt takes, and the loop's top level turns it into
    EXIT_HALTED with its state current. `where` says where the loop stood."""

    def __init__(self, where: str):
        super().__init__(where)
        self.where = where


def halt_requested() -> bool:
    """Whether Pilot's halt file is present now. Read at every safe point,
    never cached: Pilot deletes it when the halt lifts."""
    return HALT_FILE.exists()


class WrapUpLeftOut(Exception):
    """A soft failure of the wrap-up (`RunLoop._wrap_up`): never a stop, the
    reason it was left out of the landing. `without` is the doc gate's run
    on the doc branch without its commits, when that run is what decided it
    — the doc phase goes on from it (`gate_last`)."""

    def __init__(self, reason: str, without: dict | None = None):
        super().__init__(reason)
        self.reason = reason
        self.without = without


class FixesLeftOut(Exception):
    """A soft failure of the fixes pass (`RunLoop._fixes_pass`): never a
    stop, the reason nothing of it lands — every entry it took that the
    wrap-up did not take back itself is carded with it."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class FixesSetupFailed(Exception):
    """The fixes pass could not set up a repo it works in
    (`RunLoop._fixes_setup`): a stop, never a soft failure — `_fixes_pass`
    lets it through, and `_fixes` bails `fixes_setup` with nothing carded
    and every `fix now` mark left on. `details` holds a line per repo."""

    def __init__(self, details: str):
        super().__init__(details)
        self.details = details


# Every timestamp the loops write or print is the operator's local wall clock
# (the process's TZ, UTC if unset) — these are read by the human watching the
# run, never compared across hosts. The ISO stamps stay offset-aware, so they
# remain unambiguous for anything that parses them back.
def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _one_line(e: BaseException, limit: int = 400) -> str:
    """An exception's message on one line, clipped: a Bailout's details,
    else its text — a git error's stderr folded into the line."""
    text = e.details if isinstance(e, Bailout) else str(e)
    return _clip(" ".join(text.split()), limit)


def _names_entry(subject: str, eid: str) -> bool:
    """Whether a commit's subject names close-out entry `eid` as a whole
    token — `B3:`, `(B3)`, `B3,` name B3; `B30` and `AB3` do not. The
    wrap-up's commits carry their entry's id in the subject."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(eid)}(?![A-Za-z0-9])",
                     subject or "") is not None


def _match_by_subject(old: list, new: list) -> dict[str, str]:
    """{old sha: new sha} for commits a rebase rewrote, `old` and `new` each
    `[sha, subject]` in order: each old commit to the first new one not yet
    taken with its subject. One the rebase dropped maps to nothing."""
    taken: set[int] = set()
    out: dict[str, str] = {}
    for sha, subject in old:
        for i, (new_sha, new_subject) in enumerate(new):
            if i not in taken and new_subject == subject:
                taken.add(i)
                out[sha] = new_sha
                break
    return out


def fixes_lines(fx) -> list[str]:
    """What the fixes pass came to, a line per entry — `landed: B3 <commit>`,
    `carded: T4 — <reason>`, `pending: D2` while it runs — or one line where
    it took nothing: what `wait` prints at its end and `status` under its
    state line."""
    if not isinstance(fx, dict):
        return []
    entries = fx.get("entries") or {}
    if not entries:
        return [f"fixes: {fx.get('reason') or 'nothing was ruled fix now'}"]
    out = []
    for eid, ent in entries.items():
        state = ent.get("state") if isinstance(ent, dict) else None
        if state == "landed":
            out.append(f"landed: {eid} {ent.get('commit') or '(no commit)'}")
        elif state == "carded":
            out.append(f"carded: {eid} — "
                       + _clip(ent.get("reason") or "its fix did not land", 240))
        else:
            out.append(f"pending: {eid}")
    return out


def _write_state(path: Path, state: dict) -> None:
    """state.json, written atomically: a reader — `wait`, `status`, a
    resume — never sees it half-written."""
    tmp = path.with_suffix(".json.tmp")
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def _write_json_atomic(path: Path, data: dict) -> None:
    """`data` as JSON at `path`, through a temp file of its own in the same
    directory: a reader never sees it half-written, and two writers never
    share a temp file."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _exit_status(exc: BaseException) -> int:
    """The process exit code an exception leaving `run` turns into."""
    if isinstance(exc, SystemExit):
        if exc.code is None:
            return 0
        return exc.code if isinstance(exc.code, int) else 1
    if isinstance(exc, KeyboardInterrupt):
        return 130
    return 1


def _read_json(path: Path) -> dict | None:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


# The plugin manifest beside this tools/ directory — the installed clone has
# the same layout as the repo.
PLUGIN_MANIFEST = Path(__file__).resolve().parent.parent / ".claude-plugin" / "plugin.json"


def plugin_version() -> str | None:
    """The version of the plugin this loop runs from, for the state file —
    so a slice's record says which plugin produced it and runs can be read
    before/after a change. None when the manifest is unreadable (a loop is
    never held up by its own bookkeeping)."""
    manifest = _read_json(PLUGIN_MANIFEST) or {}
    return manifest.get("version") or None


# Claude Code's record of what is installed — the plugin every agent a loop
# dispatches loads. The loop itself runs from wherever it was launched, and
# the plugin cache keeps old versions, so the two can differ. A module
# constant so the suites point it away from the operator's own file.
INSTALLED_PLUGINS = Path.home() / ".claude" / "plugins" / "installed_plugins.json"
TOOLS_DIR = Path(__file__).resolve().parent
# Where Claude Code keeps what it installs: the marketplace clones and the
# per-version cache. A loop that runs from anywhere else runs from a checkout
# a session was given with `--plugin-dir` (runs_from_checkout). Its own
# constant, so the suites can stand their checkout in for an install.
PLUGINS_HOME = Path.home() / ".claude" / "plugins"


def _installed_key(tools_dir: Path | None = None) -> tuple[str, dict] | None:
    """(the key this plugin is installed under in installed_plugins.json,
    the file's `plugins` table), or None when that cannot be told. The key
    is `<name>@<marketplace>`: the marketplace is read off the cache layout
    this file runs from (`.../plugins/cache/<marketplace>/<name>/<version>/
    tools/`), else the file's sole `<name>@*` key is taken; several or none
    is None. A loop run from a checkout gets the installed key all the same
    — the plugin every agent it dispatches loads."""
    manifest = _read_json(PLUGIN_MANIFEST)
    name = manifest.get("name") if isinstance(manifest, dict) else None
    data = _read_json(INSTALLED_PLUGINS)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not name or not isinstance(plugins, dict):
        return None
    parts = (tools_dir or TOOLS_DIR).parts
    if (len(parts) >= 6 and parts[-1] == "tools" and parts[-3] == name
            and parts[-5] == "cache" and parts[-6] == "plugins"):
        return f"{name}@{parts[-4]}", plugins
    keys = [k for k in plugins if k.split("@", 1)[0] == name]
    return (keys[0], plugins) if len(keys) == 1 else None


def installed_plugin(tools_dir: Path | None = None) -> tuple[str, str] | None:
    """(version, installPath) of this plugin as installed_plugins.json has it,
    or None when that cannot be told: the entry under its key
    (`_installed_key`), within which the user-scope install wins, else a
    lone one."""
    found = _installed_key(tools_dir)
    if found is None:
        return None
    key, plugins = found
    entry = _install_entry(plugins.get(key))
    version = entry.get("version") if entry else None
    if not isinstance(version, str) or not version:
        return None
    path = entry.get("installPath")
    return version, path if isinstance(path, str) else ""


# What Claude Code turns an installed plugin's key into for the name of its
# data folder — its `${CLAUDE_PLUGIN_DATA}`, `data/<id>` under its plugin
# home: every character but a letter, a digit, `_` or `-` becomes `-`
# (`dev@aiworkflow` → `dev-aiworkflow`). The folder survives plugin updates
# and goes with the plugin's uninstall.
PLUGIN_DATA_ID_RE = re.compile(r"[^A-Za-z0-9_-]")


def plugin_data_id(key: str) -> str:
    """The data folder's name for installed_plugins.json key `key`."""
    return PLUGIN_DATA_ID_RE.sub("-", key)


def plugin_data_dir(tools_dir: Path | None = None) -> Path | None:
    """The installed plugin's data folder, `PLUGINS_HOME/data/<id>` — or None
    when its key cannot be told (`_installed_key`). Computed, never read
    from `CLAUDE_PLUGIN_DATA`: the variable reaches no Bash command, so
    no loop sees it, and a `--plugin-dir` session's value names another
    folder (`<name>-inline`). The installed
    key's folder is the one place, whichever copy of the plugin runs."""
    found = _installed_key(tools_dir)
    return PLUGINS_HOME / "data" / plugin_data_id(found[0]) if found else None


def repo_name(root: Path) -> str:
    """A repository's name in the run records: the last component of its
    `origin` remote's URL less `.git` (`git@github.com:o/PilotAppSpecs.git`
    → `PilotAppSpecs`), else the root's directory name."""
    try:
        url = _git_in(Path(root), "remote", "get-url", "origin")
    except ValueError:
        url = ""
    name = re.split(r"[/:]", url.rstrip("/"))[-1].removesuffix(".git")
    return name or Path(root).name


def spec_repo_name(spec_root: Path) -> str:
    """A spec repo's name in the run records (`repo_name`)."""
    return repo_name(spec_root)


def run_records_dir(slice_dir: Path,
                    data_dir: Path | None = None) -> Path | None:
    """Where a slice's run records are kept: `<data>/runs/<spec-repo>/
    <slice-folder>/` — the plugin's data folder (`plugin_data_dir`, unless
    `data_dir` is given), the spec repo's name (`spec_repo_name`) and the
    slice folder's own (`NNN_slug`, the same as it moves from `backlog/` to
    `active/` to `completed/`). The home is shared by every environment, so
    every slice of every project keeps its records under the one folder. The
    spec root is the parent of the `slices/` tree the slice sits in, else
    the slice folder's git toplevel. None when the data folder or the spec
    root cannot be told; never raises. Needs no running loop: a seed script
    gets the folder a run would."""
    try:
        data = data_dir or plugin_data_dir()
        if data is None:
            return None
        slice_dir = Path(slice_dir).resolve()
        root = spec_root_for(slice_dir)
        if root is None:
            try:
                root = Path(_git_in(slice_dir, "rev-parse", "--show-toplevel"))
            except ValueError:
                return None
        return Path(data) / "runs" / spec_repo_name(root) / slice_dir.name
    except Exception:
        return None


def add_numbered_json(directory: Path, stem: str, data: dict) -> Path:
    """`data` as `<directory>/<stem>_<n>.json`, `n` the next number after the
    highest there (1 for the first), and the path it went to. Written whole
    to a temp file, then linked into place, which never replaces a file: two
    writers racing for a number each get one of their own. Where the
    filesystem has no hard links, renamed in where the name is free."""
    taken = re.compile(rf"^{re.escape(stem)}_(\d+)\.json$")
    numbers = [int(m.group(1)) for p in directory.iterdir()
               if (m := taken.match(p.name))]
    n = max(numbers, default=0) + 1
    fd, tmp = tempfile.mkstemp(dir=str(directory), prefix=f".{stem}.",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        while True:
            path = directory / f"{stem}_{n}.json"
            try:
                os.link(tmp, path)
                return path
            except FileExistsError:
                n += 1
            except OSError:
                if path.exists():
                    n += 1
                    continue
                os.replace(tmp, path)
                return path
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


class RunRecords:
    """A slice's run records, in the folder `run_records_dir` names: what a
    loop keeps of the run as it goes, for a reader of every slice of the
    home's at once. Bookkeeping never holds up a run:
    no folder is no records at all, and a write that fails is reported once
    through `report` — one line for the whole run, not one per write — and
    the next write tried as if nothing had happened."""

    def __init__(self, folder: Path | None, report, _once: dict | None = None):
        self.folder = folder
        self._report = report
        # whether a write has failed, shared with the records `beside` opens
        self._once = _once if _once is not None else {"failed": False}

    def beside(self, folder: Path | None) -> "RunRecords":
        """Records in another folder of the data folder — a project's,
        beside the slice's — whose failure is the one line this one's
        is: a run reports one failed write, whichever folder it was in."""
        return RunRecords(folder, self._report, self._once)

    def _failure(self, what: str, e: Exception) -> None:
        if self._once["failed"]:
            return
        self._once["failed"] = True
        with contextlib.suppress(Exception):
            self._report(f"{what} not written to the run records in "
                         f"{self.folder} ({type(e).__name__}: {e})")

    def write(self, name: str, data: dict) -> None:
        """`data` whole as `<folder>/<name>`, over what is there."""
        if self.folder is None:
            return
        try:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomic(path, data)
        except Exception as e:
            self._failure(name, e)

    def merge(self, name: str, facts: dict, if_absent: dict | None = None) -> None:
        """`facts` over what `<folder>/<name>` holds, every key another
        writer put there kept, and `if_absent`'s keys only where the file
        has none: read, merged, then written whole as `write` writes."""
        if self.folder is None:
            return
        try:
            old = _read_json(self.folder / name)
            data = dict(old) if isinstance(old, dict) else {}
            data.update({k: v for k, v in (if_absent or {}).items() if k not in data})
            data.update(facts)
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json_atomic(path, data)
        except Exception as e:
            self._failure(name, e)

    def add(self, subdir: str, stem: str, data: dict) -> Path | None:
        """`data` as `<folder>/<subdir>/<stem>_<n>.json`, the next number
        (`add_numbered_json`): never over an earlier record."""
        if self.folder is None:
            return None
        try:
            directory = self.folder / subdir
            directory.mkdir(parents=True, exist_ok=True)
            return add_numbered_json(directory, stem, data)
        except Exception as e:
            self._failure(f"{subdir}/{stem}_<n>.json", e)
            return None


# A slice's facts in its run records (`runner-state.md` § The run records):
# the file, the front-matter key its card is read from, and the slice.md
# heading its title is.
SLICE_FACTS = "slice.json"
CARD_KEY = "issue"
TITLE_RE = re.compile(r"^# +(.+?)\s*$")


def front_matter(text: str) -> dict[str, str]:
    """The `key: value` lines of a Markdown file's front matter, the block
    between a first line `---` and the next; none where it opens otherwise
    or the block never closes. A key given twice keeps its first value."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    found: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            return found
        key, sep, value = line.partition(":")
        if sep and key.strip() and key.strip() not in found:
            found[key.strip()] = value.strip()
    return {}


def slice_card_and_title(slice_dir: Path) -> dict:
    """What `slice.md` says of the slice: its `card`, the front matter's
    `issue:` line as given and unchecked, None where it has none; and its
    `title`, the text of its first `# ` heading below the front matter,
    where it has one. Nothing where there is no slice.md to read."""
    try:
        text = (Path(slice_dir) / "slice.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    facts: dict = {"card": front_matter(text).get(CARD_KEY) or None}
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        start = next((n + 1 for n, line in enumerate(lines[1:], 1)
                      if line.strip() == "---"), 0)
    for line in lines[start:]:
        m = TITLE_RE.match(line)
        if m:
            facts["title"] = m.group(1)
            break
    return facts


def plan_size(slice_dir: Path, appended=()) -> dict | None:
    """The plan's size: its `phases`, as `parse_plan` counts plan.md's, less
    the ones a run appended (`appended`, state.json's `appended_phases`),
    and its `acceptance_criteria`, the items of verification.json. None
    where plan.md does not parse as a phase queue or verification.json
    holds no list of items."""
    try:
        phases, errors = parse_plan((Path(slice_dir) / "plan.md").read_text(
            encoding="utf-8"))
    except (OSError, UnicodeDecodeError):
        return None
    data = _read_json(Path(slice_dir) / "verification.json")
    items = data.get("items") if isinstance(data, dict) else None
    if errors or not phases or not isinstance(items, list):
        return None
    later = {str(a) for a in appended or ()}
    return {"phases": sum(1 for ph in phases if ph.id not in later),
            "acceptance_criteria": sum(1 for i in items if isinstance(i, dict))}


def stamped(facts: dict) -> dict:
    """`facts` with the time and the plugin of the write that makes them."""
    return {**facts, "updated_at": _now_iso(), "plugin_version": plugin_version()}


def keep_slice_facts(records: "RunRecords", slice_dir: Path, facts: dict,
                     if_absent: dict | None = None) -> None:
    """`facts` into the slice's slice.json in its run records, over the keys
    another writer put there, which stay (`RunRecords.merge`)."""
    records.merge(SLICE_FACTS, stamped({"slice": Path(slice_dir).name, **facts}),
                  if_absent=if_absent)


def keep_project_rules(records: "RunRecords", cfg,
                       data_dir: Path | None = None) -> Path | None:
    """The project's file-class rules (`cfg.file_classes`) whole at
    `<data>/projects/<repo>.json`, `[]` where it states none, so a removed
    rule reaches the labeller; `<repo>` the project repository's name
    (`repo_name`). Written through records `beside` the slice's `records`,
    so a failure is their one line. Its path, or None where the data folder
    cannot be told."""
    data = data_dir or plugin_data_dir()
    if data is None:
        return None
    name = repo_name(cfg.root)
    folder = Path(data) / "projects"
    records.beside(folder).write(
        f"{name}.json", stamped({"repo": name,
                                 "file_classes": [dict(r) for r in cfg.file_classes]}))
    return folder / f"{name}.json"


def _install_entry(entries) -> dict | None:
    """The install an installed_plugins.json key stands for: its user-scope
    entry, else a lone one; several and none of them the user's is None."""
    if not isinstance(entries, list):
        return None
    entries = [e for e in entries if isinstance(e, dict)]
    user = [e for e in entries if e.get("scope") == "user"]
    return user[0] if user else entries[0] if len(entries) == 1 else None


# A skill a plan names for its work, as `/dev:plan-slice` writes it: the
# backticked `<plugin>:<skill>`. Every role is spawned without the Skill tool
# (SPAWN_FLAGS), so the driver hands the role the skill's file instead.
SKILL_REF_RE = re.compile(r"`([a-z0-9][a-z0-9-]*):([a-z0-9][a-z0-9-]*)`")


def resolve_skills(text: str) -> list[tuple[str, Path | None]]:
    """The skills `text` names, in order of first mention, each once:
    (`<plugin>:<skill>`, its installed SKILL.md), the path None when the
    installed plugin has no such skill. A name whose plugin is not installed
    is no skill reference (`origin:main` in backticks), and this plugin's own
    are its roles' already. The install is the one an interactive session
    loads: a `<plugin>@*` key's user-scope entry, else its lone one, the
    first such key in file order when several qualify. Nothing installed on
    record is no skills at all."""
    data = _read_json(INSTALLED_PLUGINS)
    plugins = data.get("plugins") if isinstance(data, dict) else None
    if not isinstance(plugins, dict):
        return []
    manifest = _read_json(PLUGIN_MANIFEST)
    own = manifest.get("name") if isinstance(manifest, dict) else None
    found: list[tuple[str, Path | None]] = []
    for match in SKILL_REF_RE.finditer(text):
        plugin, skill = match.groups()
        name = f"{plugin}:{skill}"
        if plugin == own or any(n == name for n, _ in found):
            continue
        keys = [k for k in plugins if k.split("@", 1)[0] == plugin]
        if not keys:
            continue
        installs = [e for e in (_install_entry(plugins[k]) for k in keys) if e]
        entry = next((e for e in installs if e.get("scope") == "user"),
                     next(iter(installs), None))
        root = entry.get("installPath") if entry else None
        path = (Path(root) / "skills" / skill / "SKILL.md"
                if isinstance(root, str) and root else None)
        found.append((name, path if path and path.is_file() else None))
    return found


def stale_plugin(script: str) -> tuple[str, str, str] | None:
    """(this plugin's version, the installed one's, where the installed copy
    of `script` is) when the two versions differ, else None. Fail open — an
    unknown version on either side is no evidence of a mismatch. The loops'
    guard (`assert_plugin_current`) is its one caller."""
    ours = plugin_version()
    installed = installed_plugin()
    if not ours or installed is None or installed[0] == ours:
        return None
    version, path = installed
    loop = (str(Path(path) / "tools" / script) if path
            else f"the installed plugin's tools/{script}")
    return ours, version, loop


def runs_from_checkout(tools_dir: Path | None = None) -> bool:
    """Whether this loop runs from outside Claude Code's plugin home: a
    checkout, such as a branch a session was given with `--plugin-dir`, and
    no installed copy."""
    tools = (tools_dir or TOOLS_DIR).resolve()
    try:
        tools.relative_to(PLUGINS_HOME.resolve())
    except ValueError:
        return True
    return False


def assert_plugin_current(script: str, rerun: str) -> str | None:
    """Bail (`plugin_version`, an error) when this loop runs another plugin
    version than the one its agents load: a newer agent writes what this
    driver ignores, an older one misses what it expects. `script` is the
    launching loop's filename, `rerun` how a relaunch picks the run up.

    Relaxed for a loop run from a checkout (runs_from_checkout): a session
    given a branch with `--plugin-dir` launches the branch's loop, while
    every agent it dispatches loads the installed plugin, since a
    `kc session` takes no plugin directory. That difference is the run's
    premise, not a stale copy, so it does not bail: the line saying so is
    returned for the log. None otherwise."""
    stale = stale_plugin(script)
    if stale is None:
        return None
    ours, version, relaunch = stale
    if runs_from_checkout():
        return (f"this loop runs plugin {ours} from a checkout "
                f"({TOOLS_DIR.parent}), a --plugin-dir run; the agents it "
                f"dispatches load the installed {version}, and the version "
                "guard lets that pass")
    raise Bailout(
        "plugin_version",
        details=f"this loop runs plugin {ours} from {TOOLS_DIR}; the "
                f"installed plugin is {version}, which the agents it "
                "dispatches load, so driver and agents disagree on what they "
                f"hand each other. Relaunch from {relaunch} with the same "
                f"arguments{rerun}.")


# verification.json's item schema (docs/plan-template.md § verification.json).
# A key outside it is one this driver does not act on — the agent that wrote
# it loads a plugin that does.
VERIFICATION_ITEM_KEYS = frozenset({
    "id", "area", "description", "owed_after", "verdict", "rationale",
    "evidence"})

# The verdicts a criterion takes, in the order the check's log counts them.
# `pass` and `fail` each rest on a rationale and evidence; `owed` is a
# criterion marked `owed_after` whose half the run can prove was proven,
# its rationale saying what, and the action it waits on settles it later.
CRITERION_VERDICTS = ("pass", "fail", "owed")


def _has_evidence(evidence: object) -> bool:
    """At least one evidence entry: a string with text, or an object or
    list with something in it — the files hold both strings and objects."""
    return isinstance(evidence, list) and any(
        e.strip() if isinstance(e, str) else e for e in evidence)


def verdict_gaps(path: Path) -> list[str]:
    """Each criterion in the verification.json at `path` without a verdict
    the driver accepts, as `<id>: <what is wrong>`; empty where every one
    has it. A file that does not parse, or holds no `items` list, is one
    gap of its own."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return [f"{path.name}: does not parse as JSON with an `items` list"]
    gaps = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            gaps.append(f"item {i}: not an object")
            continue
        vid = item.get("id") or f"item {i}"
        verdict = item.get("verdict")
        if verdict not in CRITERION_VERDICTS:
            gaps.append(f"{vid}: no verdict" if verdict in (None, "")
                        else f"{vid}: `{verdict}` is not a verdict")
            continue
        missing = []
        if verdict == "owed" and not item.get("owed_after"):
            missing.append("no `owed_after`")
        rationale = item.get("rationale")
        if not (isinstance(rationale, str) and rationale.strip()):
            missing.append("no rationale")
        if verdict != "owed" and not _has_evidence(item.get("evidence")):
            missing.append("no evidence")
        if missing:
            gaps.append(f"{vid}: `{verdict}` with " + " and ".join(missing))
    return gaps


def verdict_counts(path: Path) -> str:
    """The verdicts verification.json at `path` holds, counted for the log
    — `12 pass, 1 fail, 2 owed` — or `no criteria`."""
    data = _read_json(path)
    items = data.get("items") if isinstance(data, dict) else None
    verdicts = [item.get("verdict") for item in items or []
                if isinstance(item, dict)]
    return ", ".join(f"{verdicts.count(v)} {v}" for v in CRITERION_VERDICTS
                     if v in verdicts) or "no criteria"


def scratch_clone_findings(clone: Path) -> list[str]:
    """What keeps a scratch clone from being removed: changes in its tree, a
    stash, a commit on a branch that no remote has, a linked worktree, or a
    git that cannot tell. None, and it holds nothing of its own."""
    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(clone), *args], capture_output=True,
                              text=True, timeout=60, check=False)

    found = []
    try:
        status = git("status", "--porcelain")
        if status.returncode != 0:
            return [f"`git status` failed ({status.stderr.strip() or status.returncode})"]
        if status.stdout.strip():
            found.append("its tree has changes")
        if git("stash", "list").stdout.strip():
            found.append("it holds a stash")
        ahead = git("log", "--branches", "--not", "--remotes", "--oneline")
        if ahead.returncode != 0:
            found.append("git could not tell its branches from its remotes")
        elif ahead.stdout.strip():
            n = len(ahead.stdout.strip().splitlines())
            found.append(f"{n} commit(s) on its branches are on no remote")
        trees = git("worktree", "list", "--porcelain").stdout
        if trees.count("worktree ") > 1:
            found.append("it has linked worktrees")
    except (OSError, subprocess.TimeoutExpired) as e:
        found.append(f"git could not read it ({e})")
    return found


def prerun_status(slice_dir: Path, repo_root: Path, spec_root: Path,
                  skip: Sequence[str] = ()) -> list[dict]:
    """Each action the run needs before it starts, but those in `skip`, with
    what its checks say now (AIWF-88): the action's fields, `results` — one
    `(check, holds, why)` per check the driver can evaluate — and `met`.
    Every check holding meets it, struck or not; one failing leaves it open,
    a strike notwithstanding (a strike does not make the fact true: slice
    007). An action whose check is `manual`, absent or not the vocabulary's
    has nothing to evaluate and is met once a person struck it."""
    out = []
    for action in prerun_actions(slice_dir):
        if action["id"] in skip:
            continue
        try:
            parsed = checks.parse(action["check"]) if action["check"] else []
        except checks.CheckError:
            parsed = []
        if not parsed or checks.is_manual(parsed):
            results, met = [], action["struck"]
        else:
            results = [(c.text, *checks.evaluate(c, repo_root=repo_root,
                                                 spec_root=spec_root))
                       for c in parsed]
            met = all(holds for _, holds, _ in results)
        out.append({**action, "results": results, "met": met})
    return out


def _prerun_ask(action: dict) -> dict:
    """The `action` ask of a pre-run action still open: its body, then what
    stands between it and the run."""
    if action["results"]:
        said = "\n".join(f"- `{check}`: {why}" for check, holds, why
                          in action["results"] if not holds)
        tail = ("**Not met yet.** The run starts once every check holds; it "
                "evaluates them again when it resumes:\n\n" + said)
    else:
        tail = ("**Open.** No check shows this done: once you report it done, "
                "the action is struck and the run starts.")
    body = "\n\n".join(part for part in (_prose(action["body"].splitlines()), tail)
                        if part.strip())
    ask = {"kind": "action", "id": action["id"], "headline": action["headline"],
           "body": body}
    if action.get("check"):
        ask["check"] = action["check"]
    return ask


# What each operator question's document says about itself: its file's
# slug, the title's tail, what happens once it is answered, and — for a
# reason whose raise site gives no asks — the one ask it puts.
QUESTION_DOCS = {
    "operator_question": (
        "run-question", "a question from the run",
        "Your answer goes into plan.md's rulings in your words, and the run "
        "resumes where it stopped: the next writer reads the ruling there."),
    "run_action": (
        "run-action", "an action from the run",
        "Once it is done, what you paste back with Done goes into plan.md's "
        "rulings, and the run resumes where it stopped: the role after it "
        "reads it there."),
    "review_question": (
        "review-question", "a review it does not settle on its own",
        "Your answer goes into plan.md's rulings in your words, and the run "
        "resumes where it stopped without reviewing that round again: into "
        "the further fix round, or on to the completion check. A slice you "
        "stop stays stopped."),
    "prerun_action": (
        "before-the-run", "owed before its run",
        "The run starts once every action here is done: it evaluates the "
        "checks it can run, and an action without one is struck once you "
        "report it done."),
    "generation_exhausted": (
        "follow-up-cap", "follow-up work past its cap",
        "Your answer goes into plan.md's rulings in your words; the run-slice "
        "session edits the plan to it and resumes the run."),
    "plan_doc": (
        "plan-fix", "a fix to its plan",
        "Your answer goes into plan.md's rulings in your words; the run-slice "
        "session corrects the plan to it and resumes the run."),
    "missing_tools": (
        "missing-tools", "tool containers its repos call",
        "The run resumes in the environment once it runs them; it checks "
        "again before it dispatches anything."),
    "missing_services": (
        "missing-services", "services its environment declares",
        "The run resumes in the environment once it runs them; it checks "
        "again before it dispatches anything."),
    "service_oom_killed": (
        "service-oom-killed", "a container killed for memory",
        "The run resumes in the environment once the container has the "
        "memory, and the gate it killed runs again."),
}
_QUESTION_DEFAULT = (
    "run-question", "a question from the run",
    "Your answer goes into plan.md's rulings in your words, and the run "
    "resumes where it stopped.")


def question_asks(bail: Bailout) -> list[dict]:
    """The asks of an operator question's document: the raise site's own, or
    the one its reason puts — a decision with the driver's proposal for a
    plan problem or an exhausted generation, an `action` for an
    environment fact, a question otherwise."""
    if bail.asks:
        return bail.asks
    body = _prose((bail.details or "").splitlines()) or "(no details)"
    where = f" in P{bail.phase}" if bail.phase else ""
    if bail.reason == "generation_exhausted":
        return [{"kind": "decision", "headline": "Stop the follow-up work here",
                 "body": body,
                 "proposal": "Stop here: the work appended last goes to the "
                             "close-out for a later slice, its phases taken "
                             "out of plan.md, and the run resumes to its test "
                             "and doc phases."}]
    if bail.reason == "plan_doc":
        return [{"kind": "decision", "headline": f"Correct plan.md{where}",
                 "body": body,
                 "proposal": "The run-slice session corrects plan.md as each "
                             "problem says, commits it and resumes the run."}]
    if bail.reason == "missing_tools":
        return [{"kind": "action",
                 "headline": "Give this environment the tool containers",
                 "body": body,
                 "check": "the pod runs every tool container the run's repos "
                          "call (`kc env describe`)"}]
    if bail.reason == "missing_services":
        return [{"kind": "action",
                 "headline": "Give this environment the services",
                 "body": body,
                 "check": "the pod runs every service the host's environment "
                          "config declares (`kc env describe`)"}]
    if bail.reason == "service_oom_killed":
        return [oom_killed_ask([], bail.details)]
    return [{"kind": "question", "headline": f"The run's question{where}",
             "body": body}]


RENDER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")


def question_renders(slice_dir: Path, phase_id: str,
                     listed) -> tuple[list[str], list[str]]:
    """The renders a code-writer's `question` or `action` verdict lists, as
    its document attaches them (AIWF-167): (kept, dropped). A path,
    relative to the slice folder, is kept where it resolves — `..` and
    symlinks followed — to a regular file inside the folder's own
    `renders/P<phase_id>/` with an image suffix (RENDER_SUFFIXES, any case): slice-relative, in the
    order given, each once. Every other is dropped, as `<path>: <why>`."""
    root = Path(slice_dir).resolve()
    folder = root / "renders" / f"P{phase_id}"
    kept: list[str] = []
    dropped: list[str] = []
    if listed in (None, []):
        return kept, dropped
    if not isinstance(listed, list):
        return kept, [f"{listed!r}: `renders` is not a list"]
    for item in listed:
        if not isinstance(item, str) or not item.strip():
            dropped.append(f"{item!r}: not a path")
            continue
        try:
            path = (root / item.strip()).resolve()
        except (OSError, RuntimeError) as e:
            dropped.append(f"{item}: not resolved ({e})")
            continue
        if not path.is_relative_to(folder):
            why = f"not inside renders/P{phase_id}/"
        elif path.suffix.lower() not in RENDER_SUFFIXES:
            why = "not an image"
        elif not path.is_file():
            why = "no such file" if not path.exists() else "not a regular file"
        else:
            rel = path.relative_to(root).as_posix()
            if rel not in kept:
                kept.append(rel)
            continue
        dropped.append(f"{item}: {why}")
    return kept, dropped


def renders_sentence(renders: Sequence[str]) -> str:
    """The sentence a question's ask says its attached renders in."""
    names = _join([f"`{r}`" for r in renders])
    return (f"Open the render{'s' if len(renders) > 1 else ''} attached to "
            f"this document before you answer: {names}.")


def writer_question_ask(verdict: dict, phase_id: str | None,
                        renders: Sequence[str] = ()) -> dict:
    """A writer's `question` verdict as its document's ask: a decision where
    it gives `options` (labels, or `{label, line}`) — with its `recommend`
    where it gives one — a question otherwise, its body ending on the
    sentence that names `renders` where it attaches any. The doc phase's
    writer has no phase."""
    role, where = (("code-writer", f" in P{phase_id}") if phase_id
                   else ("doc-writer", " in the doc phase"))
    body = _prose(str(verdict.get("summary") or "").splitlines()) \
        or "(the writer gave no text)"
    if renders:
        body += "\n\n" + renders_sentence(renders)
    ask = {"kind": "question", "headline": f"The {role}'s question{where}",
           "body": body}
    options = verdict.get("options")
    if isinstance(options, list) and options:
        ask.update(kind="decision", options=options)
        if isinstance(verdict.get("recommend"), str) and verdict["recommend"].strip():
            ask["recommend"] = verdict["recommend"].strip()
    return ask


def run_action_ask(verdict: dict, role: str, phase_id: str | None = None,
                   renders: Sequence[str] = ()) -> dict:
    """A run role's `action` verdict as its document's ask (AIWF-266): an
    `action` whose body is its `summary` — what to do and where — then the
    sentence that names `renders` where it attaches any, then, where it
    gives a `paste_back`, the one line of output to paste back with Done.
    `role` is the headline's name for it: the code-writer, in its phase, or
    the test agent, which has none."""
    where = f" in P{phase_id}" if phase_id else ""
    body = _prose(str(verdict.get("summary") or "").splitlines()) \
        or f"(the {role} gave no text)"
    if renders:
        body += "\n\n" + renders_sentence(renders)
    paste_back = " ".join(str(verdict.get("paste_back") or "").split())
    if paste_back:
        body += f"\n\n**What to paste back:** {paste_back}"
    return {"kind": "action", "headline": f"The {role}'s action{where}",
            "body": body}


def review_question_ask(review: int, round_: int, call: "ReviewCall",
                        path: str, attached: bool = True) -> dict:
    """The ask the driver's own review question puts (`review_call`'s
    `ask`): the rule's sentence, the findings it names, the review file
    (`path`, slice-relative) attached where it is on disk, and the three
    courses. `review` is the slice review's number, `round_` its round
    over the work it read."""
    named = "\n".join(
        f"- {f.get('id', '?')} ({f.get('severity', '?')}, "
        f"{f.get('anchor', '?')}): "
        + (" ".join(str(f.get("summary") or "").split()) or "(no summary)")
        for f in call.asked)
    body = call.why + (f"\n\nThe findings:\n\n{named}" if named else "")
    body += (f"\n\nThe review is `{path}`"
             + (", attached to this document. " if attached else
                ", which the run did not find to attach. ")
             + "Each course goes on from this review as it stands: none "
             "reviews it again.")
    after = round_ + 1
    fix_line = ("One further fix round for these findings, then review round "
                f"{after}: a finding that still clears the bar there asks you "
                "again" if after >= REVIEW_ROUND_CAP else
                "One further fix round for these findings, then review round "
                f"{after}, which goes on by the loop's own rule")
    return {"kind": "decision",
            "headline": f"How the slice goes on after review {review}",
            "body": body,
            "options": [
                {"label": "Fix once more", "line": fix_line + "."},
                {"label": "Go on",
                 "line": "The slice goes on to its completion check with the "
                         "findings as they stand, recorded in the close-out "
                         "report."},
                {"label": "Stop the slice",
                 "line": "The run stays stopped here."}]}


def _append_ask(store: dict, ask: dict) -> None:
    """One ask into the store; where its block's fields are refused — a
    writer's options asks.py will not take — the ask goes as a plain
    question with the options said in its body, never dropped."""
    fields = {k: ask[k] for k in asks.BLOCK_KEYS if ask.get(k) not in (None, "", [])}
    try:
        asks.append(store, ask["kind"], ask["headline"], ask["body"],
                    id=ask.get("id"), **fields)
        return
    except asks.AskError:
        if not fields:
            raise
    said = [f"- {o.get('label') if isinstance(o, dict) else o}"
            + (f": {o['line']}" if isinstance(o, dict) and o.get("line") else "")
            for o in fields.get("options") or ()]
    body = ask["body"]
    if said:
        body += "\n\nThe options it gave:\n\n" + "\n".join(said)
        if fields.get("recommend"):
            body += f"\n\nIt recommends {fields['recommend']}."
    asks.append(store, "question", ask["headline"], body)


def render_asks_document(slice_dir: Path, slug: str, title: str,
                         step: str | None, summary: str | None,
                         context: list[str], entries: list[dict]) -> Path:
    """A loop's asks — `{kind, headline, body, options?, recommend?,
    proposal?, check?}` each — as a new document in the slice's `asks/`,
    rendered through asks.py for the stage's session to register: its path.
    AskError or OSError when it cannot be written; a store left without its
    document is removed. Both loops' exit-4 documents come through here."""
    path = asks.create(slice_dir, slug, title, step=step, summary=summary,
                       context=context)
    try:
        with asks.editing(path) as store:
            for ask in entries:
                _append_ask(store, ask)
        return asks.render_file(path)
    except BaseException:
        with contextlib.suppress(OSError):
            path.unlink()
        raise


def render_question_document(slice_dir: Path, bail: Bailout,
                             step: str | None) -> Path:
    """The document an operator question puts (`question_asks`), rendered
    into the slice's `asks/` before the run exits 4, for the run-slice
    session to register: its path."""
    slug, what, after = QUESTION_DOCS.get(bail.reason, _QUESTION_DEFAULT)
    num = Path(slice_dir).name.split("_")[0]
    where = (f" in P{bail.phase}" if bail.phase else "")
    entries = question_asks(bail)
    why = _REASON_WORDS.get(bail.reason, f"`{bail.reason}`")
    return render_asks_document(
        slice_dir, slug, f"Slice {num}: {what}", step,
        f"Slice {num}'s run waits on {len(entries)} asks before it can go on",
        [f"The run of slice {num} stopped{where} on {why}. {after}"], entries)


_REASON_WORDS = {
    "operator_question": "a writer's question only you can answer",
    "run_action": "an action that has to be done outside the run",
    "review_question": "review findings only you can rule on",
    "prerun_action": "actions owed before it starts",
    "generation_exhausted": "follow-up work appended past its cap",
    "plan_doc": "a plan problem only you can fix",
    "missing_tools": "tool containers this environment does not run",
    "missing_services": "services this environment does not run",
    "service_oom_killed": "a container killed for memory while a gate ran",
}


def assert_verification_keys(slice_dir: Path) -> None:
    """Bail (`protocol_failure`) when a verification.json item carries a key
    outside VERIFICATION_ITEM_KEYS, rather than silently ignore what it says.
    A missing or unparseable file is not this check's business."""
    data = _read_json(Path(slice_dir) / "verification.json")
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return
    unknown = [f"{item.get('id') or f'item {i}'} `{key}`"
               for i, item in enumerate(items, 1) if isinstance(item, dict)
               for key in sorted(set(item) - VERIFICATION_ITEM_KEYS)]
    if unknown:
        raise Bailout(
            "protocol_failure",
            details="verification.json carries item key(s) this driver "
                    f"(plugin {plugin_version() or 'unknown'}) does not know: "
                    + ", ".join(unknown) + " — typically written by an agent "
                    "loading a newer plugin. Relaunch from the installed "
                    "plugin, or remove the key.")


def _protocol_failure_detail(role: str, returncode: int, verdict: dict | None,
                             verdict_name: str, valid: bool,
                             nudged: bool, recoveries: int = 0) -> str:
    """Explain why a dispatch is treated as a protocol failure.

    The return code and the verdict's validity are independent axes: a session
    can be killed (rc != 0) *after* it committed and wrote a perfectly good
    verdict — e.g. a SIGTERM'd worker exits 143 — so the two are reported
    separately. `recoveries` is how often the round was resumed to recover a
    report lost mid-wait before it came to this."""
    if verdict is None:
        vstate = "missing/unparseable"
    elif not valid:
        vstate = f"invalid outcome {verdict.get('outcome')!r}"
    else:
        vstate = f"valid outcome {verdict.get('outcome')!r}"
    tail = ""
    if nudged:
        tail = " (after one nudge"
        if recoveries:
            tail += (f" and {recoveries} mid-wait "
                     + ("recovery" if recoveries == 1 else "recoveries"))
        tail += ")"
    return (
        f"{role} session ended rc={returncode}; verdict file "
        f"{verdict_name}: {vstate}" + tail
    )


def _verdict_valid(role: str, verdict: dict | None) -> bool:
    """Whether a verdict file is one this role is allowed to have written.
    A role with no vocabulary in VERDICTS is held to parseable JSON only."""
    return verdict is not None and (
        role not in VERDICTS or verdict.get("outcome") in VERDICTS[role])


def _commit_entry(entry: object) -> bool:
    """Whether an entry of a verdict's `commits` reads as one: a repo's
    path and a commit's sha, in hex — a ref (`HEAD`, a branch) names
    whatever stands there when it is read, not the commit the session
    made."""
    return (isinstance(entry, dict)
            and isinstance(entry.get("repo"), str) and bool(entry["repo"])
            and isinstance(entry.get("sha"), str)
            and re.fullmatch(r"[0-9a-fA-F]{7,64}", entry["sha"]) is not None)


def session_limit_notice(result) -> str | None:
    """The API's session-limit notice in a session's final text, or None."""
    text = getattr(result, "result_text", "") or ""
    return text.strip() if SESSION_LIMIT_RE.search(text) else None


def swallowed_nudge(result) -> bool:
    """Whether a resume send came back as the CLI's stopped-task bookkeeping
    instead of a model turn. A background task or sub-agent whose completion
    landed mid-turn dies with the session's process, and the first send that
    resumes the session is spent clearing it ("Continue from where you left
    off." → "No response requested.", or no assistant turn at all) — so the
    prompt never reached the model and has to be sent again."""
    text = (getattr(result, "result_text", "") or "").strip()
    return text in ("", "No response requested.")


def parse_session_limit_reset(text: str,
                              now: datetime | None = None) -> datetime | None:
    """The moment the limit window reopens, from the notice's stated reset
    ("resets 10:10pm (Europe/Amsterdam)").

    A 12-hour clock with no date, so a reset that already passed today is
    tomorrow's. Returns None when the text states no parseable time, or names
    a zone this host does not know — the caller then falls back to a short
    fixed wait rather than guessing a wall-clock offset."""
    match = SESSION_LIMIT_RESET_RE.search(text)
    if not match:
        return None
    zone = match.group("zone")
    if zone:
        try:
            tz = ZoneInfo(zone.strip())
        except (KeyError, ValueError):
            return None
    else:
        tz = datetime.now().astimezone().tzinfo
    minute = int(match.group("minute") or 0)
    if minute > 59:
        return None
    hour = int(match.group("hour")) % 12
    if match.group("ampm").lower().startswith("p"):
        hour += 12
    now = now.astimezone(tz) if now else datetime.now(tz)
    reset = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if reset <= now:
        reset += timedelta(days=1)
    return reset


def _transcript_path(cwd: Path | str, session_id: str | None) -> str | None:
    """The Claude Code transcript file for a session spawned with this cwd:
    ~/.claude/projects/<munged-cwd>/<session-id>.jsonl. The munge mirrors
    Claude Code's project-dir encoding: every non-alphanumeric path character
    becomes '-'. Recorded in state.json so a later session can research any
    agent's conversation without reverse-engineering this mapping."""
    if not session_id:
        return None
    munged = re.sub(r"[^A-Za-z0-9-]", "-", str(Path(cwd).resolve()))
    return str(Path.home() / ".claude" / "projects" / munged
               / f"{session_id}.jsonl")


def _orchestrator_record() -> dict | None:
    """The interactive session that launched this run (Claude Code exports
    its id to Bash children), so the run records and the labeller can tie
    the orchestrator's session to the stage. None when run by hand."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not sid:
        return None
    return {"session": sid, "transcript": _transcript_path(Path.cwd(), sid)}


def spec_root_for(slice_dir: Path) -> Path | None:
    """The spec repo root: the parent of the `slices/` tree the slice sits in
    (`slices/NNN_slug`, `slices/backlog/NNN_slug`, … all resolve the same)."""
    for parent in slice_dir.parents:
        if parent.name == "slices":
            return parent.parent
    return None


# ---------------------------------------------------------------------------
# Plan parsing — `### P<id> — <title>` headings, ids [A-Za-z0-9]+, document
# order authoritative. Every ### heading in the plan is a phase heading;
# done-records live under the heading without introducing new ###s.
# ---------------------------------------------------------------------------

HEADING_RE = re.compile(r"^###\s+(.*)$")
PHASE_RE = re.compile(r"^###\s+P([A-Za-z0-9]+)\s+—\s+(.+?)\s*$")
DONE_STAMP_RE = re.compile(r"✅\s*DONE\b")
TARGET_RE = re.compile(r"^\s*\**Target\**\s*:\**\s*`?([^`]+?)`?\s*$")
CREATES_RE = re.compile(r"^\s*\**Creates\**\s*:\**\s*`?([^`]+?)`?\s*$")
REVIEW_RE = re.compile(r"^\s*\**Review\**\s*:\**\s*`?([^`]+?)`?\s*$")
# Several paths, each perhaps in backticks or quotes: they are split out of
# the whole value (`Phase.resolve_target`), not captured one by one.
NEVER_PRINT_RE = re.compile(r"^\s*\**Never print\**\s*:\**\s*(.+?)\s*$")
PUSH_HOLDS_RE = re.compile(r"^##\s+Push holds\s*$", re.IGNORECASE)
HOLD_RE = re.compile(r"^\s*[-*]\s+\**`?(\S+?)`?\**\s+—\s+(\S.*?)\s*$")
DRIVER_RULINGS_RE = re.compile(r"^##\s+Driver rulings\s*$", re.IGNORECASE)
RULING_BULLET_RE = re.compile(r"^\s*[-*]\s+(\S+)\s+(.*?)\s*$")
RULING_TARGET_RE = re.compile(r"^\**`?(\S+?)`?\**$")
RULING_ACCEPT_RE = re.compile(r"^\**`?(\S+?)`?\**\s+`?(\S+?)`?$")
RULING_REVIEW_RE = re.compile(r"^\**`?R(\d+)`?\**$")
RULING_SEP_RE = re.compile(r"\s+—\s+")


class Phase:
    def __init__(self, id_: str, title: str, line_no: int):
        self.id = id_
        self.title = title       # includes any ✅ DONE stamp text
        self.line_no = line_no   # 0-based index of the heading line
        self.body: list[str] = []
        self.done = bool(DONE_STAMP_RE.search(title))
        self.target: str | None = None
        self.creates: str | None = None
        self.review: str | None = None
        self.never_print: list[str] | None = None

    def resolve_target(self) -> None:
        """`Target:` and the optional `Creates:`, `Review:` and `Never
        print:` — first line of each kind wins, in the same styles a plan
        writes them. `Creates:` declares that this phase REGISTERS that
        component in the manifest: the name cannot be in `kc project list`
        until the phase has run, so resolution and validation are told to
        expect it rather than calling it a typo. `Review:` names a file in
        the slice folder listing work the phase commits outside its Target —
        clones it commits into and leaves unpushed — whose commits the
        slice review's diff carries (`review_set_pairs`). `Never print:`
        lists paths, relative to the Target's root, whose content must never
        reach a transcript: the driver's review and gate-fixer diffs hold
        them out (`_write_review_diffs`, `_review_secrets`)."""
        for line in self.body:
            if self.target is None:
                match = TARGET_RE.match(line)
                if match:
                    self.target = match.group(1).strip()
                    continue
            if self.creates is None:
                match = CREATES_RE.match(line)
                if match:
                    self.creates = match.group(1).strip()
                    continue
            if self.review is None:
                match = REVIEW_RE.match(line)
                if match:
                    self.review = match.group(1).strip()
                    continue
            if self.never_print is None:
                match = NEVER_PRINT_RE.match(line)
                if match:
                    paths = [p.strip("`'\"")
                             for p in re.split(r"[,\s]+", match.group(1))]
                    self.never_print = [p for p in paths if p] or None


# A review-set file's clone/commit pairs (AIWF-37). Ansible slice 036 did its
# work as unpushed commits in thirteen /work/scratch clones, listed in a
# ledger beside the plan, and the reviewer was handed the Target's empty
# range. The file's shape is its writer's: any line carrying an absolute path
# and a commit sha is a pair, so a table row and a bullet both read, and a
# header, separator or prose line carries at most one of the two. A sha is
# 7–40 lowercase hex with a digit in it — a hex-spelled word is not one. A
# line naming two commits is not guessed at: Ansible slice 055's rows named
# each bump's parent after it, and the last-sha rule handed the reviewer the
# parents (AIWF-62).
REVIEW_SHA_RE = re.compile(r"(?=[a-f]*\d)[0-9a-f]{7,40}")


def _review_set_lines(text: str) -> list[tuple[str, list[str]]]:
    """Each line of a `Review:` file carrying a clone and a commit: its
    first absolute path and its distinct shas, in line order. Two shas are
    one commit when one is a prefix of the other — a short and a full form —
    and the longer is kept."""
    lines: list[tuple[str, list[str]]] = []
    for line in text.splitlines():
        tokens = [token.lstrip("`'\"(<[").rstrip("`'\")>],.;:")
                  for token in re.split(r"[\s|]+", line)]
        clone = next((t for t in tokens
                      if t.startswith("/") and len(t) > 1), None)
        shas: list[str] = []
        for token in tokens:
            if not REVIEW_SHA_RE.fullmatch(token):
                continue
            same = next((i for i, sha in enumerate(shas)
                         if sha.startswith(token) or token.startswith(sha)),
                        None)
            if same is None:
                shas.append(token)
            elif len(token) > len(shas[same]):
                shas[same] = token
        if clone and shas:
            lines.append((clone, shas))
    return lines


def review_set_pairs(text: str) -> list[tuple[str, str]]:
    """The (clone, sha) pairs in a `Review:` file, in order, each once: a
    line's first absolute path with the one commit it names. Several rows
    sharing one clone and commit are one pair; a clone whose commit was
    amended, listed with its new sha, is a new one. A line naming two or
    more distinct commits is no pair (`review_set_ambiguous`)."""
    pairs: list[tuple[str, str]] = []
    for clone, shas in _review_set_lines(text):
        if len(shas) == 1 and (clone, shas[0]) not in pairs:
            pairs.append((clone, shas[0]))
    return pairs


def review_set_ambiguous(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """The lines of a `Review:` file naming two or more distinct commits —
    (clone, the line's shas in line order) — in order, each once."""
    lines: list[tuple[str, tuple[str, ...]]] = []
    for clone, shas in _review_set_lines(text):
        if len(shas) > 1 and (clone, tuple(shas)) not in lines:
            lines.append((clone, tuple(shas)))
    return lines


def parse_plan(text: str) -> tuple[list[Phase], list[str]]:
    """(phases in document order, structure errors). Errors name what a
    fixing session needs: the offending heading or phase and what is wrong.
    A DONE phase is not required to still carry a Target — only work the
    driver may yet dispatch needs one."""
    phases: list[Phase] = []
    errors: list[str] = []
    current: Phase | None = None
    for line_no, line in enumerate(text.splitlines()):
        heading = HEADING_RE.match(line)
        if heading:
            match = PHASE_RE.match(line)
            if not match:
                errors.append(
                    f"line {line_no + 1}: `### {heading.group(1)}` is not a "
                    "phase heading (`### P<id> — <title>`, id [A-Za-z0-9]+)")
                current = None
                continue
            current = Phase(match.group(1), match.group(2), line_no)
            phases.append(current)
        elif current is not None:
            current.body.append(line)
    seen: set[str] = set()
    for phase in phases:
        if phase.id in seen:
            errors.append(f"phase id P{phase.id} appears more than once "
                          "(ids are labels, but they must be unique)")
        seen.add(phase.id)
        phase.resolve_target()
        if not phase.done and not phase.target:
            errors.append(f"phase P{phase.id} has no `Target:` line")
    return phases, errors


# The headings that end a phase's section: any `#`–`###`. A `####` inside a
# phase is its own, as parse_plan reads it.
SECTION_HEADING_RE = re.compile(r"^#{1,3}\s")


def phase_scope(plan_text: str, phase_id: str) -> str:
    """The plan as phase `phase_id`'s own: its section, plus everything no
    phase's section holds — the title, requirements/rulings, `## Driver
    rulings`, a not-in-scope after the phases — with every other phase cut.
    A section runs from its `###` heading to the next heading at `###` or
    above, so a `##` after the last phase is the plan's again (parse_plan
    carries it in that phase's body; it reads phases, not prose)."""
    kept: list[str] = []
    owner: str | None = None
    for line in plan_text.splitlines():
        if SECTION_HEADING_RE.match(line):
            match = PHASE_RE.match(line)
            owner = match.group(1) if match else None
        if owner is None or owner == phase_id:
            kept.append(line)
    return "\n".join(kept)


def phase_section_text(plan_text: str, phase_id: str) -> str:
    """Phase `phase_id`'s own section of the plan, its heading first, as
    phase_scope bounds it — empty where the plan has no such phase."""
    kept: list[str] = []
    owner: str | None = None
    for line in plan_text.splitlines():
        if SECTION_HEADING_RE.match(line):
            match = PHASE_RE.match(line)
            owner = match.group(1) if match else None
        if owner == phase_id:
            kept.append(line)
    return "\n".join(kept).strip("\n")


# What a path under the spec repo's slice tree looks like in a phase's text
# (AIWF-168): `slices/` opening a path, or after the spec repo's own name
# (`../PilotAppSpecs/slices/…`, `/work/PilotAppSpecs/slices/…`) — never after
# another directory, where `src/store/slices/` is a code tree's — with a name
# after it: the tree itself (`the slices/ tree`, `slices/**`) is no file a
# phase delivers. Built per spec repo name; the path is group 1.
SLICE_TREE_PATH = (r"(?:(?<![\w./-])|(?<![\w.-]){spec}/)"
                   r"(slices/[\w.-][^\s`'\"()<>\[\]{{}}|,;]*)")
# A path with a line number after it (`…/slice.md:318`) cites what a phase
# read; it plans no change there.
LINE_CITATION_RE = re.compile(r":\d")


def slice_tree_paths(phase: Phase, spec_name: str) -> list[str]:
    """The paths under the slice tree that `phase`'s own text names — its
    title and its section, up to the next heading at `###` or above, as
    phase_scope bounds it — each once, in the order named (AIWF-168). The
    driver takes every change a spec-repo phase makes under `slices/` back
    out at its merge (`_revert_slice_tree`), so on a phase targeting the
    spec repo each is a change planned where it never lands. PilotApp slice
    037's P17 had the run edit the slice's own slice.md, under a criterion
    no run could earn; only the plan review caught it. A line citation is
    not one (LINE_CITATION_RE); `spec_name` is the spec repo's directory
    name."""
    pattern = re.compile(SLICE_TREE_PATH.format(spec=re.escape(spec_name)))
    lines = [phase.title]
    for line in phase.body:
        if SECTION_HEADING_RE.match(line):
            break
        lines.append(line)
    found: list[str] = []
    for line in lines:
        for match in pattern.finditer(line):
            path = match.group(1).rstrip(".:*")
            if not LINE_CITATION_RE.search(path) and path not in found:
                found.append(path)
    return found


def slice_tree_problem(paths: list[str]) -> str:
    """The dry run's plan problem for a spec-repo phase naming `paths`
    (`slice_tree_paths`)."""
    named = ", ".join(f"`{path}`" for path in paths)
    return (f"its text names {named}, under the spec repo's slice tree — the "
            "driver takes every change a spec-repo phase makes under "
            "`slices/` back out at its merge, so a change planned there "
            "never lands and a criterion resting on it is never earned. Make "
            "a correction to the slice's own files in planning, or leave it "
            "to the wrap-up; a file the phase only reads is cited with its "
            "line (`<path>:<line>`).")


def is_repo_path(target: str) -> bool:
    """A Target naming a whole repo — a sibling path (`../Repo`, absolute)
    or a GitHub repo the driver clones (`github:<owner>/<repo>`) — rather
    than a `kc project list` component."""
    return target.startswith(("../", "/")) or github_target.is_github(target)


def creation_claim(phases: list[Phase],
                   index: int) -> tuple[Phase | None, str | None]:
    """For a phase whose `Target:` did not resolve: (the phase that still
    has to create it, an error). A phase creates its own target, or an
    EARLIER one does — a later phase runs too late to help. While that
    claimer is pending the unknown name is expected, not wrong; once it is
    stamped DONE and `kc project list` still does not know the name, the
    claim was false and both phases are named. (None, None) means nothing in
    the plan claims the name — the caller's own error stands."""
    target = phases[index].target
    if not target or is_repo_path(target):
        # `Creates:` only ever names a component; a repo path either exists
        # (or clones) or it doesn't, and no declaration changes that.
        return None, None
    claimers = [p for p in phases[:index + 1] if p.creates
                and p.creates == target]
    pending = [p for p in claimers if not p.done]
    if pending:
        return pending[0], None
    if claimers:
        return None, (
            f"Target `{target}` is declared `Creates:` by phase "
            f"P{claimers[-1].id}, which is stamped ✅ DONE — but `kc project "
            "list` does not know that component (the component set was just "
            "re-read). Register it in the manifest, or fix the name.")
    return None, None


def manifest_claimer(phases: list[Phase], index: int,
                     root_of: Callable[[str], Path | None]) -> Phase | None:
    """For a phase whose whole-repo Target has no manifest yet: the phase
    that will add it, None when none will. `Creates:` on a phase of a repo
    without a manifest can only mean the phase writes that manifest, and
    the gate is read at gate time, so from then on the repo is gated. The
    claimer is the earliest pending phase at or before this one — a later
    one runs too late, a DONE one would have left the manifest there by now
    — that declares `Creates:` on a Target resolving to the same repo.
    `root_of` is a Target's resolved repo root, None when it does not
    resolve; a claimer that does not resolve is no claimer."""
    root = root_of(phases[index].target or "")
    if root is None:
        return None
    for phase in phases[:index + 1]:
        if phase.done or phase.creates is None or not phase.target:
            continue
        if root_of(phase.target) == root:
            return phase
    return None


def parse_push_holds(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """(held target → why, structure errors) from `## Push holds`, one of
    the two `##` sections the driver parses. A repo listed there is one this slice must
    not push: the push check reports it held instead of nudging the test
    session and bailing. Prose and comments in the section are ignored; a
    bullet that is not a hold is a structure error, because a hold the driver
    silently missed is a repo it would push."""
    holds: list[tuple[str, str]] = []
    errors: list[str] = []
    in_section = in_comment = False
    seen: set[str] = set()
    for line_no, line in enumerate(text.splitlines()):
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.startswith("#"):
            in_section = bool(PUSH_HOLDS_RE.match(line))
            continue
        if not in_section or not line.lstrip().startswith(("-", "*")):
            continue
        match = HOLD_RE.match(line)
        if not match:
            errors.append(
                f"line {line_no + 1}: `{line.strip()}` is not a push hold "
                "(`- <target> — <why>`, em dash, target written as a phase "
                "writes its `Target:`)")
            continue
        target, why = match.group(1).strip(), match.group(2).strip()
        if target in seen:
            errors.append(f"line {line_no + 1}: `{target}` is held twice")
            continue
        seen.add(target)
        holds.append((target, why))
    return holds, errors


class Ruling:
    """One `## Driver rulings` bullet: the operator overriding a fixed rule
    of the loop for one target, or for one slice review. `gate` waives the phase
    gate and the sweep's `test` row (`substitute` names what proves it
    instead, None for none); `accept` lets a red sweep/doc-gate row through
    for one verb; `prd` authorizes the test phase to run the promotion
    pipeline for the target (a push needs no ruling, production included).
    `proceed` names a slice review, not a target (`review`): where that
    review would ask the operator (`review_call`), the slice goes on with
    its findings recorded instead."""

    def __init__(self, kind: str, target: str, why: str,
                 verb: str | None = None, substitute: str | None = None,
                 text: str = ""):
        self.kind = kind
        self.target = target
        self.why = why
        # the verb the ruling governs: a gate ruling is the `test` gate
        self.verb = "test" if kind == "gate" else verb
        self.substitute = substitute
        self.text = text

    @property
    def key(self) -> str:
        """Identity for duplicates and the close-out's once-per-run record."""
        return " ".join(p for p in (self.kind, self.target,
                                    self.verb if self.kind == "accept"
                                    else None) if p)

    @property
    def substitute_text(self) -> str:
        return self.substitute or "no substitute"

    @property
    def review(self) -> int | None:
        """The slice review a `proceed` ruling names; None for every other
        kind."""
        return int(self.target[1:]) if self.kind == "proceed" else None


RULING_GRAMMAR = (
    "`- gate <target> — <substitute or none> — <why>`, "
    f"`- accept <target> <{'|'.join(SWEEP_VERBS)}> — <why>` or "
    "`- prd <target> — <why>` or `- proceed R<n> — <why>`; em dashes, target "
    "written as a phase writes its `Target:`")


def parse_rulings(text: str) -> tuple[list[Ruling], list[str]]:
    """(rulings, structure errors) from `## Driver rulings`. Read like
    `## Push holds`: prose and comments ignored, and every bullet that is not
    a ruling is an error — a ruling the driver silently missed is a gate it
    runs anyway, and the run deadlocks on a red the operator already
    ruled on."""
    rulings: list[Ruling] = []
    errors: list[str] = []
    in_section = in_comment = False
    seen: set[str] = set()
    for line_no, line in enumerate(text.splitlines()):
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if line.startswith("#"):
            in_section = bool(DRIVER_RULINGS_RE.match(line))
            continue
        if not in_section or not line.lstrip().startswith(("-", "*")):
            continue
        ruling = _parse_ruling(line)
        if ruling is None:
            errors.append(f"line {line_no + 1}: `{line.strip()}` is not a "
                          f"driver ruling ({RULING_GRAMMAR})")
            continue
        if ruling.key in seen:
            errors.append(f"line {line_no + 1}: `{ruling.key}` is ruled "
                          "twice")
            continue
        seen.add(ruling.key)
        rulings.append(ruling)
    return rulings, errors


def _parse_ruling(line: str) -> Ruling | None:
    """One bullet as a Ruling, None when it does not parse. The why is the
    last field and may carry em dashes of its own."""
    bullet = RULING_BULLET_RE.match(line)
    if not bullet:
        return None
    kind, rest = bullet.group(1).strip("*`").lower(), bullet.group(2)
    fields = {"gate": 3, "accept": 2, "prd": 2, "proceed": 2}.get(kind)
    if fields is None:
        return None
    parts = [p.strip() for p in RULING_SEP_RE.split(rest, fields - 1)]
    if len(parts) != fields or not all(parts):
        return None
    head, why = parts[0], parts[-1]
    if kind == "accept":
        match = RULING_ACCEPT_RE.match(head)
        if not match or match.group(2) not in SWEEP_VERBS:
            return None
        return Ruling(kind, match.group(1), why, verb=match.group(2),
                      text=line.strip())
    if kind == "proceed":
        match = RULING_REVIEW_RE.match(head)
        return (Ruling(kind, f"R{int(match.group(1))}", why, text=line.strip())
                if match else None)
    match = RULING_TARGET_RE.match(head)
    if not match:
        return None
    substitute = None
    if kind == "gate" and parts[1].strip("`").lower() != "none":
        substitute = parts[1]
    return Ruling(kind, match.group(1), why, substitute=substitute,
                  text=line.strip())


# ---------------------------------------------------------------------------
# The phase digest — the writer's orientation, rendered into its dispatch
# from what the driver already holds: the plan as it stands (rulings land
# mid-run, so it is rebuilt per round), verification.json, the slice's
# intent paragraph, and git. The plan stays the writer's to edit; the digest
# is what it reads instead of the whole file.
# ---------------------------------------------------------------------------

# The done-record's opener — `**Done (P<id>).**` (`**Done (r1).**`, `**Done
# (<date>).**`: the parenthesis is free). Universal before it was written
# down (296 of 296 done phases across both spec repos, 2026-08-23); the digest
# reads a done phase's record from that line to the end of its section. A
# done phase without one contributes its whole section — bounded by the
# ~a-page contract, never skipped.
DONE_RECORD_RE = re.compile(r"^\s*\*\*Done\b")
# The record's second marker: the `Later phases:` line that opens the list a
# following phase's writer needs. Accepted plain or bold, colon optional.
LATER_PHASES_RE = re.compile(r"^\s*\**Later phases\**:?\**\s*$", re.I)
# The plan's prose sections the digest carries verbatim, by `##` heading
# prefix (case-insensitive): the requirements/rulings (authoritative on
# intent), the requirements that go without a criterion with the record that
# lets each (the doc-writer's warrant for doc work routed to it), and what the
# slice leaves out.
DIGEST_SECTIONS = ("requirements", "without a criterion", "not in scope")
# `git diff --stat` rows kept per repo before the digest elides the middle.
DIGEST_STAT_LINES = 40


def plan_sections(text: str) -> tuple[str, dict[str, list[str]]]:
    """(the plan's title line without its `# `, `##` section heading → its
    lines including the heading). A section runs to the next `##` heading
    or to the first phase heading (`###`) — the phases are not prose."""
    title = ""
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        if line.startswith("# ") and not title:
            title = line[2:].strip()
        elif line.startswith("## "):
            current = line[3:].strip()
            sections[current] = [line]
        elif HEADING_RE.match(line):
            current = None
        elif current is not None:
            sections[current].append(line)
    return title, sections


def slice_intent(slice_text: str) -> str:
    """The first paragraph of slice.md after its frontmatter and title — the
    slice's intent in the triage session's words. Empty when the file has
    none."""
    lines = slice_text.splitlines()
    start = 0
    if lines and lines[0] == "---":
        # A frontmatter block (the tracker id triage filed the slice under).
        # An opener with no closer is not frontmatter at all — a document that
        # starts on a horizontal rule — so it is read from the top as before.
        close = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
        if close is not None:
            start = close + 1
            while start < len(lines) and not lines[start].strip():
                start += 1
    if start < len(lines) and lines[start].startswith("# "):
        start += 1
    para: list[str] = []
    for line in lines[start:]:
        if line.strip():
            para.append(line)
        elif para:
            break
    return "\n".join(para)


def done_record(phase: Phase) -> list[str]:
    """A done phase's record: from its `**Done` opener to the end of the
    section, or the whole section when no opener is there."""
    body = phase.body
    for i, line in enumerate(body):
        if DONE_RECORD_RE.match(line):
            body = body[i:]
            break
    return _strip_blank(body)


def done_record_summary(phase: Phase) -> list[str] | None:
    """A done phase's record reduced to its two summary parts: the opener
    paragraph (what landed and the tests run) and the `Later phases:`
    list right after it (what is settled, what a later phase may use or is
    owed). None when the record has no opener, or no `Later phases:` block
    behind the opener — there is nothing to reduce, so the caller carries
    the record whole.

    The record is the phase's own story: rounds, witnessed reds, the gate
    line. A later phase's writer needs none of that, only the outcome and
    what it inherits — so the summary is what its digest receives. The whole
    record stays in the plan for the reviewer and the doc phase."""
    record = done_record(phase)
    if not record or not DONE_RECORD_RE.match(record[0]):
        return None
    i = 0
    opener: list[str] = []
    while i < len(record) and record[i].strip():
        opener.append(record[i])
        i += 1
    while i < len(record) and not record[i].strip():
        i += 1
    if i >= len(record) or not LATER_PHASES_RE.match(record[i]):
        return None
    block: list[str] = []
    while i < len(record) and record[i].strip():
        block.append(record[i])
        i += 1
    return opener + [""] + _strip_blank(block)


def records_without_summary(plan_text: str, phase_id: str) -> list[str]:
    """The ids of the done phases before `phase_id` whose record has no
    summary to carry — the digest gives their writer the whole thing. The
    driver logs one line per id and acts no further: a record off-shape is a
    finding for the readout, never a bail."""
    phases, _ = parse_plan(plan_text)
    idx = next((i for i, p in enumerate(phases) if p.id == phase_id), None)
    if idx is None:
        return []
    return [p.id for p in phases[:idx]
            if p.done and done_record_summary(p) is None]


def _strip_blank(lines: list[str]) -> list[str]:
    start, end = 0, len(lines)
    while start < end and not lines[start].strip():
        start += 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return lines[start:end]


def _trim_stat(stat: str) -> str:
    lines = stat.splitlines()
    if len(lines) <= DIGEST_STAT_LINES:
        return stat
    kept = lines[:DIGEST_STAT_LINES - 1]
    return "\n".join(kept + [f" … {len(lines) - DIGEST_STAT_LINES} more files",
                             lines[-1]])


def build_phase_digest(plan_text: str, phase_id: str, intent: str,
                       criteria: list[dict], touched: list[tuple[str, str]],
                       ) -> str:
    """The digest for phase `phase_id`, rendered as Markdown for the
    dispatch. `intent` is the slice's intent paragraph (`slice_intent`),
    `criteria` verification.json's items, `touched` one (label, `git diff
    --stat` text) pair per merged phase, the label naming the phase and the
    repo it landed in. Empty parts are left out; a phase the plan does not
    carry digests to the slice parts only (the driver has already parsed the
    plan, so that is a race with an edit, not a structure error)."""
    title, sections = plan_sections(plan_text)
    phases, _ = parse_plan(plan_text)
    out: list[str] = ["---", "", f"# Orientation digest — phase P{phase_id}", ""]
    if title:
        out += [f"**Slice.** {title}", ""]
    if intent:
        out += [intent, ""]
    out += _digest_sections(sections)

    idx = next((i for i, p in enumerate(phases) if p.id == phase_id), None)
    if idx is not None:
        phase = phases[idx]
        out += ["## Your phase", "", f"### P{phase.id} — {phase.title}", ""]
        out += _strip_blank(phase.body) + [""]
        earlier, later = phases[:idx], phases[idx + 1:]
        if earlier:
            out += ["## Settled by earlier phases (their done-record "
                    "summaries)", ""]
            out += _done_records(earlier, summary=True)
        if later:
            out += ["## Later phases (edit them in the plan if your work "
                    "changes them)", ""]
            out += [f"- P{p.id} — {p.title} (Target: {p.target})"
                    for p in later] + [""]
    if criteria:
        out += ["## Acceptance criteria (verification.json — the test phase "
                "checks them off, not you)", ""]
        for item in criteria:
            area = item.get("area")
            tag = f" ({area})" if area else ""
            out.append(f"- {item.get('id', '?')}{tag} — "
                       f"{item.get('description', '')}")
        out.append("")
    if touched:
        out += ["## Files earlier phases touched", ""]
        for repo, diffstat in touched:
            out += [f"{repo}:", "", "```", _trim_stat(diffstat), "```", ""]
    return "\n".join(out).rstrip() + "\n"


def _digest_sections(sections: dict[str, list[str]]) -> list[str]:
    """The plan's prose sections a digest carries verbatim (DIGEST_SECTIONS)."""
    out: list[str] = []
    for name, lines in sections.items():
        if name.lower().startswith(DIGEST_SECTIONS):
            out += _strip_blank(lines) + [""]
    return out


def _done_records(phases: list[Phase], summary: bool = False) -> list[str]:
    """Each phase's heading and its done-record — never its phase text,
    the near-miss distractor; a phase not done yet says so. With `summary`,
    a record that carries one gives its summary instead of the whole thing
    (`done_record_summary`) — what the writer's per-phase digest takes; the
    doc phase's whole-plan digest takes the records entire."""
    out: list[str] = []
    for p in phases:
        out += [f"### P{p.id} — {p.title}", ""]
        if not p.done:
            body = [f"Target: {p.target}", "(not done yet)"]
        elif summary:
            body = done_record_summary(p) or done_record(p)
        else:
            body = done_record(p)
        out += body + [""]
    return out


def build_slice_digest(plan_text: str) -> str:
    """The doc phase's digest of the whole plan: its title, the rulings
    sections, and every phase's done-record. That is all the doc steering
    the plan holds — the diff is the work list — so the writer reads this
    instead of the plan whole (8–18 k tokens read once and carried on every
    later turn, never referenced after the diff walk in the sessions
    read). The plan stays the file it opens for what a record points at."""
    title, sections = plan_sections(plan_text)
    phases, _ = parse_plan(plan_text)
    out: list[str] = ["---", "", "# Orientation digest — the whole slice", ""]
    if title:
        out += [f"**Slice.** {title}", ""]
    out += _digest_sections(sections)
    if phases:
        out += ["## What each phase settled (their done-records)", ""]
        out += _done_records(phases)
    return "\n".join(out).rstrip() + "\n"


def stamp_phase(plan_path: Path, phase_id: str, date: str) -> bool:
    """Append `✅ DONE <date>` to the phase's heading line — the driver's
    mechanical stamp, applied after the merge landed.
    Returns False when the heading is not there (the caller re-parses and
    routes that as a vanished phase)."""
    lines = plan_path.read_text().splitlines(keepends=True)
    pattern = re.compile(r"^###\s+P" + re.escape(phase_id) + r"\s+—\s+")
    for i, line in enumerate(lines):
        if pattern.match(line) and not DONE_STAMP_RE.search(line):
            lines[i] = line.rstrip("\n") + f" ✅ DONE {date}\n"
            plan_path.write_text("".join(lines))
            return True
    return False


# ---------------------------------------------------------------------------
# kc integration — project discovery, session drive, repo root
# ---------------------------------------------------------------------------


def _git_toplevel() -> Path:
    """The target repo's root, from `git rev-parse --show-toplevel` in the
    process cwd — not from __file__, which locates the plugin the driver
    ships in, never the repo being run."""
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        print("Error: not inside a git repository (run the slice from the "
              "target repo).", file=sys.stderr)
        sys.exit(2)
    return Path(result.stdout.strip())


def load_project_dirs(cwd: Path) -> dict[str, Path]:
    """The valid component set + each component's *effective* cwd, from the
    target repo's `.kubecoder/project.yaml` via `kc project list
    --output=json`. The JSON is a bare array of {name, cwd, description} in
    manifest order; `cwd` is absolute and already resolved."""
    result = subprocess.run(
        ["kc", "project", "list", "--output=json"],
        cwd=str(cwd), capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise Bailout(
            "protocol_failure",
            details="`kc project list --output=json` failed "
                    f"(rc={result.returncode}): "
                    f"{(result.stderr or result.stdout).strip()}",
        )
    try:
        entries = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError) as e:
        raise Bailout(
            "protocol_failure",
            details=f"`kc project list --output=json` emitted invalid JSON: {e}",
        ) from None
    return {e["name"]: Path(e["cwd"]) for e in entries}


# A gate command's outcome, as the phase gate, the sweep and the doc gate
# record it — and as a sweep row renders it.
GATE_OUTCOME_LABELS = {"green": "GREEN", "red": "RED",
                       "nothing_ran": "nothing ran",
                       # a sweep `test` row a gate ruling covers: not run
                       "waived": "WAIVED",
                       # red only because a `cexec` tool container is not in
                       # this pod (CEXEC_MISSING_RE): no suite ran, nothing
                       # for a session to fix — neither green nor red
                       "unrunnable": "UNRUNNABLE (tool missing)"}


def kc_outcome(returncode: int) -> str:
    """A `kc project <verb>` exit code as a gate outcome. rc 2, kc's usage
    error, reads as red here; the phase gate and the sweep, which name a
    component kc listed, bail on it first as a driver bug."""
    if returncode == 0:
        return "green"
    return "nothing_ran" if returncode == KC_NOTHING_RAN else "red"


def component_gate_argv(name: str) -> list[str]:
    """The test gate of one `kc project list` component."""
    return ["kc", "project", "test", "--project", name]


def component_lint_argv(name: str) -> list[str]:
    """The lint the phase gate runs beside a component's test (AIWF-105)."""
    return ["kc", "project", "lint", "--project", name]


def lint_twin(test_argv: list[str]) -> list[str]:
    """The `kc project lint` over the scope a phase-gate `kc project test`
    covers — one component's, or the whole repo's (AIWF-105). Every test
    command the phase gate runs is one of those two shapes."""
    return [*test_argv[:2], "lint", *test_argv[3:]]


def gate_cmd_key(argv: Sequence[str]) -> tuple[str | None, str] | None:
    """(the component, the verb) of a `kc project <verb> [--project <c>]`
    gate command — the component None for the whole repo's — or None for
    any other command (the spec check), which no gate takes from an earlier
    run (AIWF-142)."""
    argv = list(argv)
    if len(argv) < 3 or argv[:2] != ["kc", "project"] \
            or argv[2] not in SWEEP_VERBS:
        return None
    if len(argv) == 3:
        return None, argv[2]
    if len(argv) == 5 and argv[3] == "--project":
        return argv[4], argv[2]
    return None


# A `gate_projects` entry's outcome; its `lint`'s (AIWF-105) is one of these
# or `accepted`, not run because an accept ruling covers it. `covered` is a
# touched component's verb the bare command `Target: root`'s step fell back to
# already ran, every component once — not run again (AIWF-154): neither green
# nor red, no part of the gate's outcome, and never named uncovered.
GATE_ENTRY_OUTCOMES = ("green", "red", "nothing_ran", "waived", "covered")
GATE_LINT_OUTCOMES = (*GATE_ENTRY_OUTCOMES, "accepted")


def gate_entry_cmds(entry: dict) -> list[tuple[str, str]]:
    """A `gate_projects` entry's commands with their outcomes, in the order
    the gate ran them: the test (or the spec check), then the lint beside
    it — none on the spec check's entry, nor on one recorded before the
    gate linted."""
    lint = entry.get("lint")
    return [(entry["cmd"], entry["outcome"]),
            *([(lint["cmd"], lint["outcome"])] if lint else [])]


def spec_check_argv(base: str, work_root: Path) -> list[str]:
    """The spec check over what a spec-repo phase changed since `base` in
    the tree at `work_root` (AIWF-68): the plugin's own tool, from the tools
    dir this driver runs from. `base` is a sha, never a ref that moves: the
    driver resolves the phase's merge base again at every gate (AIWF-104),
    so a branch rebased onto a moved base is checked against the new one."""
    return ["python3", str(TOOLS_DIR / "spec_check.py"), "--base", base,
            str(work_root)]


def glob_pathspecs(globs) -> list[str]:
    """`.aiworkflowrc`'s glob paths — `migrations.paths` (AIWF-140), a
    `[[component_paths]]` entry's `paths` (AIWF-243) — as the pathspecs git
    matches them by: globs from the top of the tree, where `*` stays within
    a directory and `**/` crosses any number of them. Preflight lists what
    each matches; the phase gate asks which of them a phase's diff adds or
    touches."""
    return [f":(top,glob){g}" for g in globs]


def migration_check_argv(check: str) -> list[str]:
    """The project's migration check as the phase gate runs it, from the
    phase's tree: its `migrations.check`, through `sh -c`."""
    return ["sh", "-c", check]


def migration_check_why(added: list[str], owed: list[str]) -> str:
    """Why a phase's gate runs the migration check, as its log header says:
    the migrations the phase adds, else the slice's own that the phase's
    start took origin over (AIWF-140)."""
    if added:
        return f"the phase adds {', '.join(added)} under `migrations.paths`"
    return ("origin came in at this phase's start over the slice's own "
            f"migrations {', '.join(owed)}")


def _diff_name(line: str) -> str:
    """One name of a `git diff --name-only` listing: a name git C-quoted
    (core.quotePath) keeps its directories."""
    return line.strip().strip('"')


def touched_components(components: dict[str, Path], work_root: Path,
                       changed_names: str, target_name: str, *,
                       owned: dict[str, set[str]] | None = None
                       ) -> tuple[list[str], bool]:
    """The components other than `target_name` that a `git diff
    --name-only` listing (`changed_names`, paths relative to `work_root`,
    the repo root) touches, in manifest order — and whether some file of it
    goes to no component at all. A file a component deeper than the repo
    root holds is the deepest such component's (several, where they share
    that cwd). One none of them holds is root's, where `components` lists
    it, and every component's whose cwd is the repo root — but for one that
    names its paths (`owned`: such a component → the files of the listing
    its `[[component_paths]]` globs match), which has exactly the files
    those match, wherever they sit, beside any deeper component holding
    them (AIWF-243)."""
    work = Path(work_root).resolve()
    owned = {component: {_diff_name(n) for n in names}
             for component, names in (owned or {}).items()
             if component in components}
    dirs = {name: Path(cwd).resolve() for name, cwd in components.items()
            if name != ROOT_COMPONENT}
    deeper = {c: d for c, d in dirs.items()
              if d != work and d.is_relative_to(work)}
    catch_all = [c for c, d in dirs.items() if d == work and c not in owned]
    if ROOT_COMPONENT in components:
        catch_all.append(ROOT_COMPONENT)
    touched: set[str] = set()
    uncovered = False
    for line in changed_names.splitlines():
        name = _diff_name(line)
        if not name:
            continue
        path = work / name
        holders = [(len(d.parts), c) for c, d in deeper.items()
                   if path.is_relative_to(d)]
        if holders:
            deepest = max(depth for depth, _ in holders)
            gone_to = {c for depth, c in holders if depth == deepest}
        else:
            gone_to = set(catch_all)
        gone_to.update(c for c, names in owned.items() if name in names)
        uncovered = uncovered or not gone_to
        touched |= gone_to
    return ([name for name in components
             if name in touched and name != target_name], uncovered)


def _git_in(root: Path, *args: str, env: dict | None = None) -> str:
    """`git <args>` in `root`, its stdout stripped; ValueError carrying git's
    own message when it fails. For callers outside the driver — and one
    inside it that needs an environment of its own — where `RunLoop.git`
    and its Bailout do not fit."""
    try:
        result = subprocess.run(["git", *args], cwd=str(root), env=env,
                                capture_output=True, text=True)
    except OSError as e:   # no such directory, no git
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{e}") from None
    if result.returncode != 0:
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def content_tree(root: Path) -> str:
    """git's tree id of what the working tree at `root` holds now: tracked
    files as they are on disk, and untracked files git does not ignore —
    the tree `git add -A` and a commit would make. So it equals
    `HEAD^{tree}` on a clean tree, committing what is there leaves it as it
    was, and ignored files and timestamps are no part of it: it changes
    exactly when the content a gate would run on does.

    Hashed through a copy of the index, never the index itself — the
    driver hashes a tree an agent may be working in, and staging behind
    its back would change what it commits. A linked worktree's index is its own,
    which `--git-path` names. No index yet is an empty one. ValueError,
    with git's message, when git cannot say."""
    root = Path(root)
    index = Path(_git_in(root, "rev-parse", "--git-path", "index"))
    if not index.is_absolute():
        index = root / index
    try:
        with tempfile.TemporaryDirectory(prefix="content-tree-") as tmp:
            scratch = Path(tmp) / "index"
            if index.is_file():
                shutil.copyfile(index, scratch)
            env = {**os.environ, "GIT_INDEX_FILE": str(scratch)}
            _git_in(root, "add", "-A", env=env)
            return _git_in(root, "write-tree", env=env)
    except OSError as e:
        raise ValueError(f"the index of {root} could not be copied: "
                         f"{e}") from None


def _git_bytes(root: Path, *args: str) -> bytes:
    """`git <args>` in `root`, its stdout as git wrote it: a blob's bytes,
    from which `ast.parse` reads a coding cookie, and paths whatever their
    encoding. ValueError carrying git's own message when it fails, as
    `_git_in`'s."""
    try:
        result = subprocess.run(["git", *args], cwd=str(root),
                                capture_output=True)
    except OSError as e:   # no such directory, no git
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{e}") from None
    if result.returncode != 0:
        said = (result.stderr or result.stdout).decode(errors="replace")
        raise ValueError(f"`git {' '.join(args)}` failed in {root}: "
                         f"{said.strip()}")
    return result.stdout


def _without_docstrings(tree: ast.Module) -> ast.Module:
    """`tree` with every docstring taken out of it, the module's own, a
    class's and a function's."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)) \
                and ast.get_docstring(node, clean=False) is not None:
            del node.body[0]
    return tree


def _python_change(root: Path, old_blob: bytes, new_blob: bytes) -> str:
    """What changed between two Python blobs, by their parsed trees as
    `ast.dump` writes them, with no line numbers and no type comments:
    `text`, the same tree; `docstring`, the same but for what docstrings
    say; else `code`, a blob that does not parse among it. A warning the
    parse raises (an invalid escape) is no concern of a gate's, so none
    reaches the driver's output."""
    old, new = (_git_bytes(root, "cat-file", "blob", blob.decode())
                for blob in (old_blob, new_blob))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            before, after = ast.parse(old), ast.parse(new)
            if ast.dump(before) == ast.dump(after):
                return "text"
            same = (ast.dump(_without_docstrings(before))
                    == ast.dump(_without_docstrings(after)))
            return "docstring" if same else "code"
    except (SyntaxError, ValueError, RecursionError):
        return "code"


def changed_files(root: Path, old: str, new: str
                  ) -> Iterator[tuple[str, str]]:
    """The files that differ between the trees `old` and `new` of the repo
    at `root`, each with what a suite could make of the change: `text` for
    a Markdown file (`.md`) and for a Python file (`.py`) whose parsed tree
    is the same, `docstring` for one that differs in docstrings alone,
    `code` for anything else (a `.py` added, deleted, changed in mode or not
    parsing, a TypeScript comment). Both ends of a rename are named, so a
    file renamed to Markdown is a change. The `code` its modes and its name
    tell come first, before any blob is read, so that a caller who stops at
    the first pays for no parse. ValueError where git cannot say."""
    # raw, NUL-separated: `:<mode> <mode> <blob> <blob> <status>`, the path
    fields = _git_bytes(root, "diff-tree", "-r", "-z", "--no-renames",
                        old, new).split(b"\0")
    text, python = [], []
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        old_mode, new_mode, old_blob, new_blob, _ = meta.lstrip(b":").split()
        name = os.fsdecode(path)
        if path.endswith(b".md"):
            text.append(name)
        elif (path.endswith(b".py") and old_mode == new_mode
                and old_mode.startswith(b"100")):
            python.append((name, old_blob, new_blob))
        else:
            yield name, "code"
    for name, old_blob, new_blob in python:
        yield name, _python_change(root, old_blob, new_blob)
    for name in text:
        yield name, "text"


@functools.cache
def every_changed_file(root: Path, old: str, new: str
                       ) -> tuple[tuple[str, str], ...]:
    """`changed_files`, whole, and read once: a pair of trees never changes,
    and a gate asks it for every component and verb. A ValueError is not
    kept."""
    return tuple(changed_files(root, old, new))


# text_changes' answers: a pair of trees never changes, so neither does it.
_TEXT_CHANGES: dict[tuple[str, str, str], tuple[str, ...] | None] = {}


def text_changes(root: Path | str, old: str, new: str
                 ) -> tuple[str, ...] | None:
    """The change between the trees `old` and `new` of the repo at `root`
    where it is one of text alone (`changed_files`): the Python files whose
    docstrings it changed, none for Markdown and for Python comments and
    formatting. None where it changes anything else, where nothing changed
    at all, and where git cannot say."""
    key = (str(root), old, new)
    if key not in _TEXT_CHANGES:
        docstrings: list[str] = []
        kind = None
        try:
            for name, kind in changed_files(Path(root), old, new):
                if kind == "code":
                    break
                if kind == "docstring":
                    docstrings.append(name)
        except ValueError:
            return None
        _TEXT_CHANGES[key] = (None if kind in (None, "code")
                              else tuple(docstrings))
    return _TEXT_CHANGES[key]


def behaviour_unchanged(root: Path | str, old: str, new: str) -> bool:
    """Whether nothing a suite runs differs between the trees `old` and
    `new` of the repo at `root`: the change across which a gate takes an
    earlier green `test` whatever it touches (AIWF-142, AIWF-223), Markdown,
    and Python comments and formatting. A docstring is a change: it is a
    string in the parsed tree, and it can be behaviour, as an endpoint's is
    its OpenAPI description. So a green stands across one only for the
    components that do not hold it (`RunLoop._green_of`)."""
    return text_changes(root, old, new) == ()


def sweep_row_outcome(row: dict) -> str:
    """A sweep row's outcome — read off its `green` for a row recorded
    before rows carried one (a resume over an older plugin's sweep)."""
    return row.get("outcome") or ("green" if row.get("green") else "red")


# A red sweep `test` row's mark from its one re-run, by the re-run's outcome:
# in the dispatch label as `RED (<mark>)` and — in the short form where one
# exists — in the sweep's history summary and announce line. Whatever the
# mark, the row is red.
RERUN_MARKS = {"red": "reproduced",
               "green": "flaky: passed on re-run",
               "nothing_ran": "re-run ran nothing",
               "unrunnable": "re-run unrunnable: tool missing",
               "timeout": "re-run timed out"}
RERUN_SHORT_MARKS = {"green": "flaky"}

# The labels of the driver's close-out entry for a sweep flake the test-fixer
# could not settle (AIWF-141), `repo` added per entry: a defect of the suite,
# red at random on an ordinary condition and loud when it is, its fix not
# known. The fix table closes that (row 10, loud), and the entry's `card:`
# proposal makes it a card request instead (close_out._card_proposed).
FLAKE_LABELS = {"trigger": "ordinary-condition", "impact": "degraded",
                "signal": "loud", "fix": "unknown", "area": "plain"}


def rerun_mark(row: dict, short: bool = False) -> str | None:
    """A sweep row's re-run mark, None for a row with no `rerun` — lint and
    build, a row that was not red, one recorded before red rows re-ran."""
    rerun = row.get("rerun")
    if not rerun:
        return None
    outcome = rerun.get("outcome")
    if short and outcome in RERUN_SHORT_MARKS:
        return RERUN_SHORT_MARKS[outcome]
    return RERUN_MARKS.get(outcome, f"re-run {outcome}")


# A red command's outcome on the merge base, as the measurement of a red
# phase gate records it (`RunLoop._base_run`) and its log and narration name
# it: kc's three, and four that are no measurement of the suite at all.
BASE_OUTCOME_LABELS = {"green": "GREEN", "red": "RED",
                       "nothing_ran": "nothing ran",
                       "not_run": "not run",
                       "unrunnable": "unrunnable (tool missing)",
                       "timeout": "timed out",
                       "oom_killed": ("cut short by a service killed for "
                                      "memory or a tool container lost")}

# How a measurement sentence says a red command fared on the merge base, by
# its outcome there (`measurement_sentence`); `{sha}` is the base, shortened.
BASE_OUTCOME_PHRASES = {
    "green": "green on the merge base {sha}",
    "red": "red on the merge base {sha} too",
    "nothing_ran": "ran nothing on the merge base {sha}",
    "not_run": "could not be run on the merge base {sha}",
    "unrunnable": "could not run on the merge base {sha}, a tool missing",
    "timeout": "timed out on the merge base {sha}",
    "oom_killed": ("was cut short on the merge base {sha} by a service "
                   "killed for memory or a tool container lost"),
}


def measurement_sentence(cmd: str, regate: str | None, base: str | None,
                         base_sha: str) -> str:
    """One red command of a phase gate as the driver measured it: how many
    of its two runs on the tree — the gate and its re-gate — went red, how
    it fared on the merge base (`base`, None for a check that has no run
    there: the spec check, the migration check), and whose red that makes
    it. Red on the base as well is older than the phase; green there is
    the phase's, a red the re-gate passed included — a red that passes
    once more is no measurement."""
    runs = 2 if regate == "red" else 1
    tree = (f"`{cmd}` went red in {runs} of 2 runs on the tree (the gate and "
            "its re-gate)")
    if base is None:
        return (f"{tree}, and has no run on the merge base: what it checks is "
                "the phase's diff, so its red is the phase's.")
    said = BASE_OUTCOME_PHRASES.get(
        base, f"came to {base} on the merge base {{sha}}").format(
            sha=base_sha[:12])
    if base == "red":
        return (f"{tree} and {said}: older than the phase by this "
                "measurement.")
    if base == "green" and runs == 2:
        return (f"{tree} and {said}: the phase's red. A test the phase added "
                "has no run on the base to compare, and is the phase's by "
                "that alone.")
    if base == "green":
        return (f"{tree} and {said}: the phase's red until a measurement of "
                "the failing tests alone shows otherwise.")
    return f"{tree} and {said}: the phase's red, with no base run to weigh it."


def measurement_text(red: list[str], regate: dict, base: dict,
                     base_sha: str, logs: dict) -> str:
    """A red gate's measurement as the test-fixer and the executor's fix
    round read it: a sentence per red command (`measurement_sentence`),
    then where each run's output is."""
    sentences = [measurement_sentence(cmd, regate.get(cmd), base.get(cmd),
                                      base_sha) for cmd in red]
    where = [f"{whose} in {logs[key]}" for key, whose in (
        ("gate", "the gate's"), ("regate", "the re-gate's"),
        ("base", "the merge base's")) if logs.get(key)]
    if where:
        sentences.append(f"Their output: {', '.join(where)}.")
    return " ".join(sentences)


def handover_problem(handover) -> str | None:
    """What keeps a code-writer verdict's `handover` from being one the
    test-fixer can read — `{"changed": [{"behaviour", "plan_line"}],
    "breaks": [{"test", "behaviour"}]}`, either list absent for none —
    None when nothing does."""
    if not isinstance(handover, dict):
        return "it is not an object"
    if "changed" not in handover and "breaks" not in handover:
        return "it has neither `changed` nor `breaks`"
    for key, fields in (("changed", ("behaviour", "plan_line")),
                        ("breaks", ("test", "behaviour"))):
        items = handover.get(key, [])
        if not isinstance(items, list):
            return f"its `{key}` is not a list"
        for item in items:
            if not (isinstance(item, dict) and all(
                    isinstance(item.get(f), str) and item[f].strip()
                    for f in fields)):
                return (f"a `{key}` item lacks "
                        + " or ".join(f"`{f}`" for f in fields))
    return None


def handover_text(handovers) -> str:
    """The phase's handovers as the test-fixer reads them: each code-writer
    round's, in order — what it changed on purpose with the plan line, the
    existing tests it expected to break — and NO_HANDOVER for a round that
    gave none, or for the phase where none did."""
    rounds = sorted((int(k), h) for k, h in (handovers or {}).items()
                    if str(k).isdigit())
    if not any(h for _, h in rounds):
        return NO_HANDOVER
    lines: list[str] = []
    for k, h in rounds:
        if not isinstance(h, dict):
            lines.append(f"Code-writer round {k}: {NO_HANDOVER}")
            continue
        lines.append(f"Code-writer round {k}:")
        lines += [f"- changed on purpose: {c['behaviour']} — the plan line: "
                  f"{c['plan_line']}" for c in h.get("changed") or ()]
        lines += [f"- expected to break: {b['test']} — {b['behaviour']}"
                  for b in h.get("breaks") or ()]
        if not h.get("changed") and not h.get("breaks"):
            lines.append("- no behaviour changed on purpose, and no existing "
                         "test expected to break")
    return "\n".join(lines)


class SessionResult:
    """The bits of a driven turn the driver consumes downstream: the claude
    sessionId (for --resume across rounds and the transcript locator) and the
    turn's final response text (read ONLY by session_limit_notice — outcomes
    always come from verdict files)."""

    def __init__(self) -> None:
        self.session_id: str | None = None
        self.result_text: str = ""
        self.is_error: bool = False


def _kc_session_id(name: str, cwd: Path) -> str | None:
    """The claude sessionId from the headless status snapshot. `sessionId` is
    empty until the turn's first stream event (the engine captures it from
    `system/init`), so it is polled *during* the send as well as read after
    it — a send that hangs once the turn is over still leaves a resumable
    conversation behind."""
    try:
        result = subprocess.run(
            ["kc", "session", "status", name, "--output=json"],
            cwd=str(cwd), capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    try:
        snapshot = json.loads(result.stdout)
    except (json.JSONDecodeError, ValueError):
        return None
    return snapshot.get("sessionId") or None


def _kc_send(name: str, prompt: str, cwd: Path, timeout: int,
             progress, tick=None) -> tuple[int, str]:
    """POST one turn to a headless session and consume its response to the
    terminal result (`kc session send` owns SSE reconnect). The condensed log
    (send's stderr under -v) streams to `progress`; the response text is
    returned so the caller can recognize the account's session-limit notice.
    `tick` is called once per loop iteration — at most a second apart — for
    whatever the caller wants to do while the turn runs; it never delays the
    deadline, which is re-checked immediately after it.

    Enforces `timeout`: on expiry it SIGINTs `kc session send`, which POSTs a
    worker interrupt so the turn is never stranded, then raises
    subprocess.TimeoutExpired (the caller's policy turns that into a bail)."""
    prompt_fd, prompt_path = tempfile.mkstemp(suffix=".prompt")
    resp_path = prompt_path + ".resp"
    try:
        with os.fdopen(prompt_fd, "w") as f:
            f.write(prompt)
        args = ["kc", "session", "send", name,
                "--prompt-file", prompt_path,
                "--response-file", resp_path, "-v"]
        proc = subprocess.Popen(
            args, cwd=str(cwd), text=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        deadline = time.monotonic() + timeout
        try:
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(args, timeout)
                ready, _, _ = select.select(
                    [proc.stderr], [], [], min(remaining, 1.0))
                if ready:
                    line = proc.stderr.readline()
                    if not line:
                        break  # stderr EOF — the send is finishing
                    if progress:
                        progress(line.rstrip("\n"))
                elif proc.poll() is not None:
                    break
                if tick:
                    tick()
            proc.wait(timeout=30)
            try:
                response_text = Path(resp_path).read_text()
            except OSError:
                response_text = ""
            return proc.returncode, response_text
        except subprocess.TimeoutExpired:
            proc.send_signal(signal.SIGINT)  # send POSTs an interrupt on SIGINT
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise
    finally:
        for p in (prompt_path, resp_path):
            try:
                os.unlink(p)
            except OSError:
                pass


# Opens the first prompt of every session run_kc_session starts (AIWF-102).
# A role is a headless session of its own, yet the managed CLAUDE.md has two
# wait rules — a session ends its turn on backgrounded work, a sub-agent
# waits in the foreground — and a role the driver "dispatches" matches both:
# a PilotApp code-writer that backgrounded a 4-minute gate (2026-10-23) could
# not tell which was its own, and hand-built a waiter. The cap is the one
# the Bash tool's own description gives, BASH_MAX_TIMEOUT_MS where the host
# sets it — an hour on KubeCoder, where the line said ten minutes until
# 0.10.44 and a UI suite waiting its turn behind another environment's run
# could outrun that. A resumed session already carries the line in its
# history, so a nudge or a reattach opens as given.
#
# Every role runs on the 5-minute cache (SPAWN_ENV), and a wait past it
# re-writes the session's whole context at its next call: in PilotApp's week
# of 2026-11-01 to 11-08, 208 misses, 108 of them code-writers waiting
# on their phase gate, which takes 5 to 10 minutes
# there, foreground or backgrounded alike (PilotAppSpecs
# research/cache-misses/findings.md).
# So a long command runs detached (long_run.py) and is waited on in chunks
# under the cache's lifetime, each return a cache read: the run-slice skill's
# `wait --for`, for a command.
LONG_RUN = long_run.LONG_RUN
HEADLESS_WAIT_LINE = f"""\
You run as a headless session of your own, not as a sub-agent. Your prompt
cache lives five minutes between calls, and the call after a longer wait
pays to write your whole context again. So a command that may run past
four minutes, however your instructions write it — a test suite, a wait on
a CI build or its deploy — is started detached and waited on in chunks:
`python3 {LONG_RUN} start --timeout <seconds> -- <command>`, the timeout
sized for it, with `sh -c '…'` around a pipeline or a `cd`. It prints a
`next:` line, a wait that returns within four minutes: run it with the
Bash tool's `timeout: 300000`, since at the tool's two-minute default the
call goes to the background. While that says
`running`, run the same line again at once, reading nothing in between;
`ended` brings the command's output and its exit. That line is the
waiter: never background such a command and end your turn on it,
never sleep, tail its log or build a waiter of your own. A shorter command
runs in the foreground under `timeout(1)`. A `kc project test` its timeout
killed printed nothing: the newest log under /tmp/kc/project says how far
it got, and a run that ran no test, only waited, is run again, never
fixed.\
"""

# Closes every prompt run_kc_session sends: the timeout the
# send runs under, read from the `timeout` the caller passes, so the line
# can never say a number the call does not use. A role cannot plan around a
# stop it is never shown. A fresh session's one turn is the session; a
# resumed session — a nudge, a recovery, a reattach — is timed per turn, so
# its line says the turn, and carries no second sentence: the session read
# the first one when it started. The clock starts at the send, so time the
# session spent before a resume is not taken off the turn's.
TIMEOUT_LINE = ("This session is stopped {limit} after it starts. There is no "
                "hurry inside that limit: use the time the work needs.")
RESUMED_TIMEOUT_LINE = "This turn is stopped {limit} after it starts."


def duration_words(seconds: int) -> str:
    """A whole number of seconds in words — `7200` "2 hours", `1800` "30
    minutes", `5400` "1 hour 30 minutes" — for TIMEOUT_LINE. Seconds are
    said only where the duration has them."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    parts = [f"{n} {unit}{'' if n == 1 else 's'}"
             for n, unit in ((hours, "hour"), (minutes, "minute"),
                             (secs, "second")) if n]
    return " ".join(parts) or "0 seconds"


def timeout_line(timeout: int, resumed: bool) -> str:
    """The line that closes a prompt sent under `timeout` seconds."""
    template = RESUMED_TIMEOUT_LINE if resumed else TIMEOUT_LINE
    return template.format(limit=duration_words(timeout))


def run_kc_session(
    prompt: str,
    cwd: str,
    timeout: int,
    agent: str | None = None,
    model: str | None = None,
    effort: str | None = None,
    resume_session: str | None = None,
    extra_env: dict[str, str] | None = None,
    flags: Sequence[str] | None = None,
    progress=None,
    on_session=None,
) -> tuple[int, SessionResult]:
    """Drive one headless kc session to completion; return (returncode,
    result). Maps each seam onto a kc verb:
      create-headless [--resume ID] [--agent ROLE] [--model M]
                      [--reasoning-effort E] --cwd CWD [-e NAME=VALUE ...]
                      [FLAG ...]                 → the assigned session name
      send NAME --prompt-file P --response-file R -v   (synchronous; SSE)
      status NAME --output=json                  → the claude sessionId
      end NAME                                    (idempotent; always)

    `agent` is the bare role (e.g. "code-writer"); it is dispatched namespaced
    (`dev:code-writer`) and resolves to the plugin's own definition wherever
    `cwd` sits. A falsy `agent` spawns with no agent at all (consults).
    `flags` are claude flags kc passes through verbatim (`spawn_flags`).
    A fresh session's prompt opens with HEADLESS_WAIT_LINE and a blank line;
    a resumed session's opens as given. Every prompt closes with a blank
    line and the line saying `timeout` (`timeout_line`): the session's for a
    fresh one, the turn's for a resumed one.
    Raises subprocess.TimeoutExpired on timeout — the turn is interrupted
    and the session torn down before it propagates."""
    result = SessionResult()
    if not resume_session:
        prompt = f"{HEADLESS_WAIT_LINE}\n\n{prompt}"
    prompt = (f"{prompt.rstrip()}\n\n"
              f"{timeout_line(timeout, bool(resume_session))}\n")

    create_args = ["session", "create-headless", "--cwd", str(cwd)]
    if resume_session:
        create_args += ["--resume", resume_session]
    if agent:
        create_args += ["--agent", f"{AGENT_NAMESPACE}:{agent}"]
    if model:
        create_args += ["--model", model]
    if effort:
        create_args += ["--reasoning-effort", effort]
    for name, value in {**LAUNCH_ENV, **(extra_env or {})}.items():
        create_args += ["-e", f"{name}={value}"]
    create_args += list(flags or ())

    created = subprocess.run(
        ["kc", *create_args], cwd=str(cwd), capture_output=True, text=True)
    if created.returncode != 0:
        result.result_text = (created.stderr or created.stdout).strip()
        result.is_error = True
        return created.returncode or 1, result
    session_name = (created.stdout.strip().splitlines() or [""])[-1].strip()
    if not session_name:
        result.result_text = "kc session create-headless printed no session name"
        result.is_error = True
        return 1, result

    # The session id is learned while the turn runs, not after it: a send
    # that hangs once the model is done still has to leave a resumable
    # conversation on record, and `on_session` is what records it.
    reported: list[str] = []
    next_poll = [0.0]

    def poll_session_id() -> None:
        if reported or time.monotonic() < next_poll[0]:
            return
        next_poll[0] = time.monotonic() + SESSION_ID_POLL
        sid = _kc_session_id(session_name, Path(cwd))
        if not sid:
            return
        reported.append(sid)
        result.session_id = sid
        if on_session:
            on_session(sid)

    try:
        returncode, response_text = _kc_send(
            session_name, prompt, Path(cwd), timeout, progress,
            tick=poll_session_id)
        result.result_text = response_text
        # The post-send read is the final word — an engine that re-minted the
        # conversation mid-turn ends on an id nobody has been told about yet.
        final = _kc_session_id(session_name, Path(cwd))
        if final:
            result.session_id = final
        if on_session and result.session_id \
                and result.session_id not in reported:
            on_session(result.session_id)
        result.is_error = returncode != 0
        return returncode, result
    finally:
        # Best-effort teardown: never let cleanup hang the driver or mask the
        # exception that is propagating (e.g. a timeout).
        try:
            subprocess.run(
                ["kc", "session", "end", session_name],
                cwd=str(cwd), capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass


# ---------------------------------------------------------------------------
# The devlock — the cooperative occupancy lease over the single dev instance,
# a flock on the inode `devlock.lease` names (the spec repo is the shared
# mount every contending code repo can see, and devlock.sh flocks the same
# file). The driver holds it for the test phase — taken before it, released
# once the phase is clean and the push check has passed — and again for the
# doc landing's push; the doc phase's writing and gating, the slow part, run
# without it. Under a hold pushing and rolling dev is pre-authorized — the
# lock IS the coordination. Held in-process so a driver crash releases it via
# fd close.
# ---------------------------------------------------------------------------

class DevLock:
    def __init__(self, lease: Path | None):
        self.lock_path = lease
        # devlock.sh's own convention: a human-readable note beside the lock.
        self.holder_path = lease.parent / "dev-holder" if lease else None
        self._fd = None

    @property
    def configured(self) -> bool:
        """A project that names no lease has nothing to coordinate — one dev
        instance is a fact about a deployed project, not about every repo the
        pipeline drives. The lock degrades to a no-op."""
        return self.lock_path is not None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def holder_note(self) -> str:
        try:
            return self.holder_path.read_text().strip()
        except (OSError, AttributeError):
            return "(no holder note)"

    def acquire(self, purpose: str, log, sleep, halt=None) -> None:
        """Take the lease, polling while another holder has it. `halt`, a
        callable, is asked at every poll: true, the wait ends in `Halted`
        with nothing held."""
        if not self.configured or self._fd is not None:
            return
        self._fd = os.open(self.lock_path, os.O_WRONLY | os.O_CREAT, 0o644)
        deadline = time.monotonic() + DEVLOCK_MAX_WAIT
        logged = False
        while True:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if not logged:
                    log("devlock held — waiting; holder:\n"
                        + self.holder_note())
                    logged = True
                if halt is not None and halt():
                    os.close(self._fd)
                    self._fd = None
                    raise Halted(
                        f"waiting for the devlock ({purpose})") from None
                if time.monotonic() >= deadline:
                    os.close(self._fd)
                    self._fd = None
                    raise Bailout(
                        "devlock_timeout",
                        details="the dev occupancy lease stayed held for "
                                f"{DEVLOCK_MAX_WAIT}s; holder:\n"
                                + self.holder_note(),
                    ) from None
                sleep(DEVLOCK_POLL)
        session = os.environ.get("DEVLOCK_SESSION",
                                 f"run_loop[{os.getpid()}]")
        self.holder_path.write_text(
            f"session: {session}\npurpose: {purpose}\n"
            f"acquired: {_now_iso()}\npid: {os.getpid()}\n")
        log(f"devlock ACQUIRED ({purpose})")

    def release(self, log) -> None:
        if self._fd is None:
            return
        try:
            self.holder_path.unlink(missing_ok=True)
        except OSError:
            pass
        os.close(self._fd)
        self._fd = None
        log("devlock released")


# ---------------------------------------------------------------------------
# The slice lock — one driver per slice folder. A slice's run record lives in
# the spec repo, which is the mount every environment shares; the code repo it
# branches is not. Two drivers on one folder therefore write one log.txt, one
# state.json and one phases/** while branching two different repositories, and
# the second finds no phase branch where the record says work is committed —
# so it rebuilds the branch from base and the first driver's commit is gone
# with no trace in the record. flock, so a driver that dies releases it by
# construction and a --resume walks straight in; taken non-blocking, because a
# second driver is a mistake to report, not a queue to join.
#
# The note names the holder for whoever finds the lock taken: the KubeCoder
# environment, host and pid, and a heartbeat. The environments of one project
# share the spec repo's mount — the flock reaches across them — but not their
# process tables, so `ps` in one pod cannot see a driver in another; the note
# says which environment to look in, and the beat that its driver still runs.
# ---------------------------------------------------------------------------

# How often a held lock's note is rewritten with a fresh `heartbeat:` stamp.
HEARTBEAT_S = 60


def _heartbeat_stamp() -> str:
    """The note's `heartbeat:` value: the local wall clock to the second —
    the same length at every beat, so a reader caught between a rewrite's
    write and its cut still reads one whole note."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_note(fd: int, data: bytes) -> None:
    """The whole note, overwritten in place: written over from byte 0, then
    cut to its length — never truncated to nothing first, so a reader never
    meets an empty note on a held lock."""
    os.pwrite(fd, data, 0)
    os.ftruncate(fd, len(data))


class SliceLock:
    def __init__(self, lock_path: Path, heartbeat_s: float = HEARTBEAT_S):
        self.lock_path = lock_path
        self.heartbeat_s = heartbeat_s
        self._fd = None
        # The note the lock file held when this driver took it. A clean
        # release truncates the note, so one left on a free lock is a driver
        # that died holding it — what the resume logs as a kill.
        self.previous_note = ""
        # The holder this lock's note names, set when it is taken — for the
        # loop's state file to record: environment (None outside KubeCoder;
        # the note says `(unset)`), host, pid, started.
        self.driver: dict | None = None
        self._stop: threading.Event | None = None
        self._beat: threading.Thread | None = None

    def acquire(self) -> str | None:
        """None when the lock is ours, the holder's note when it is not."""
        if self._fd is not None:
            return None
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            note = ""
            try:
                note = os.read(fd, 4096).decode(errors="replace").strip()
            except OSError:
                pass
            os.close(fd)
            return note or "(no holder note)"
        try:
            self.previous_note = os.read(fd, 4096).decode(
                errors="replace").strip()
        except OSError:
            self.previous_note = ""
        self.driver = {
            "environment": os.environ.get("KUBECODER_ENVIRONMENT_ID") or None,
            "host": socket.gethostname(),
            "pid": os.getpid(),
            "started": _now_iso(),
        }
        _write_note(fd, self._note())
        self._fd = fd
        self._stop = threading.Event()
        self._beat = threading.Thread(
            target=self._heartbeat, args=(fd, self._stop),
            name=f"heartbeat {self.lock_path.name}", daemon=True)
        self._beat.start()
        return None

    def _note(self) -> bytes:
        d = self.driver
        return (f"environment: {d['environment'] or '(unset)'}\n"
                f"host: {d['host']}\npid: {d['pid']}\n"
                f"started: {d['started']}\n"
                f"heartbeat: {_heartbeat_stamp()}\n").encode()

    def _heartbeat(self, fd: int, stop: threading.Event) -> None:
        """Rewrite the note with a fresh beat until `release` stops it — the
        note's only writer while the lock is held, through the lock's own
        fd. A write that fails is skipped and the next beat tries again: the
        driver's work never hangs on its note, and a mount that hiccups once
        must not silence the beat for the rest of the run."""
        while not stop.wait(self.heartbeat_s):
            with contextlib.suppress(OSError):
                _write_note(fd, self._note())

    def release(self) -> None:
        if self._fd is None:
            return
        # The beat stops before the note is cut: one it rewrote after that
        # would read, on a free lock, as a driver that died holding it.
        self._stop.set()
        self._beat.join()
        os.ftruncate(self._fd, 0)
        os.close(self._fd)
        self._fd = None


def lock_held(lock_path: Path) -> bool:
    """Whether a driver holds `lock_path` now — taken non-blocking and let go
    at once. The flock is the liveness test, not the note's pid: the kernel
    drops it with the process, and no other process inherits it the way a
    pid is reused."""
    try:
        fd = os.open(lock_path, os.O_RDONLY)
    except FileNotFoundError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return True
    else:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def holder_note(lock_path: Path) -> str:
    try:
        return lock_path.read_text(errors="replace").strip()
    except OSError:
        return ""


def note_fields(note: str) -> dict[str, str]:
    """A holder note's `key: value` lines (environment, host, pid, started,
    heartbeat)."""
    fields = {}
    for line in note.splitlines():
        key, sep, value = line.partition(":")
        if sep:
            fields[key.strip()] = value.strip()
    return fields


# A driver records `started` once its process runs, so its own process always
# started before the record says. One that started this much later is a pid
# reused since the driver died; the slack covers /proc's whole-second boot
# time and a clock stepped since the boot.
DRIVER_START_SLACK_S = 30


def _proc_stat(pid: int) -> tuple[str, float] | None:
    """A process's state letter (`R`, `S`, `Z`, …) and when it started, in
    epoch seconds, from /proc; None where /proc does not say. Its fields are
    read after the last `)`, since the command name before it may hold
    spaces and parentheses of its own."""
    try:
        line = Path(f"/proc/{pid}/stat").read_text(errors="replace")
        boot = next(float(row.split()[1])
                    for row in Path("/proc/stat").read_text().splitlines()
                    if row.startswith("btime "))
        # field 3, the state, comes first; field 22 is the start, in ticks
        # since the boot
        fields = line[line.rindex(")") + 1:].split()
        return fields[0], boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError, StopIteration):
        return None


def recorded_driver_live(record) -> str | None:
    """Whether the driver a loop's state file records (`SliceLock.driver`)
    still runs, whatever its lock says: a lock file a git checkout, stash or
    pull put back under a live driver is a new file that driver does not
    hold, so its flock reads free. One line saying what was found where the
    recorded driver is live, or cannot be shown not to be; None where it is
    not.

    Only on this host: another host's process table is not this one's to
    see, and there the flock alone speaks. Never this process — a resume in
    the process that recorded the first driver, or a pid since reused by
    it. Not a pid with no process, or only a zombie's: a detached driver is
    reparented, and one that died may linger unreaped. Not a process that
    started more than DRIVER_START_SLACK_S after the record's `started`:
    that pid was reused since the driver died. A record with no start that
    reads, or a process whose start /proc does not give, counts as live."""
    if not isinstance(record, dict):
        return None
    try:
        pid = int(record.get("pid"))
    except (TypeError, ValueError):
        return None
    here = socket.gethostname()
    if pid <= 0 or record.get("host") != here or pid == os.getpid():
        return None
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass   # another user's process, which exists all the same
    except (OSError, OverflowError):
        return None
    who = f"pid {pid} on this host ({here}) is still running"
    facts = _proc_stat(pid)
    if facts is not None and facts[0] in ("Z", "X"):
        return None
    try:
        started = datetime.fromisoformat(str(record.get("started"))).timestamp()
    except (TypeError, ValueError, OverflowError):
        return (f"{who}; the record holds no start that reads, so a reused "
                "pid cannot be told from the driver")
    if facts is None:
        return (f"{who}; when it started cannot be read here, so a reused "
                "pid cannot be told from the driver")
    if facts[1] > started + DRIVER_START_SLACK_S:
        return None
    began = datetime.fromtimestamp(facts[1]).astimezone().isoformat(
        timespec="seconds")
    return f"{who}, started {began}"


def driver_line(record: dict | None, lock_path: Path) -> str:
    """A loop's `status` line for its driver: who the state file says runs
    it (`SliceLock.driver`, recorded at the run's start), and whether
    `lock_path` is held now — with the heartbeat the live note carries, the
    one sign of life a reader in another environment gets. A lock held by
    someone the record does not name (a driver that has not recorded itself
    yet, or one of a plugin that never did) is named from its note. A free
    lock under a recorded driver this host still runs (`recorded_driver_live`)
    says so, with what was found."""
    rec = record if isinstance(record, dict) else {}
    named = (f"env {rec.get('environment') or '(unset)'}  "
             f"host {rec.get('host') or '?'}  pid {rec.get('pid') or '?'}  "
             f"started {rec.get('started') or '?'}") if rec else "(not recorded)"
    if not lock_held(lock_path):
        live = recorded_driver_live(rec) if rec else None
        if live is not None:
            return (f"driver: {named} — running, {lock_path.name} not held: "
                    f"{live}")
        return f"driver: {named} — not running"
    note = note_fields(holder_note(lock_path))
    beat = note.get("heartbeat") or "(none)"
    if rec and (note.get("host"), note.get("pid")) == (rec.get("host"),
                                                       str(rec.get("pid"))):
        return f"driver: {named} — running, heartbeat {beat}"
    return (f"driver: {named} — {lock_path.name} is held by env "
            f"{note.get('environment') or '?'}  host {note.get('host') or '?'}"
            f"  pid {note.get('pid') or '?'}, heartbeat {beat}")


# Every slice's run.lock, to git's eye: slices sit at the spec repo's top
# level, in `slices/`, `slices/backlog/` and `slices/completed/`.
RUN_LOCK_IGNORE = "/slices/**/run.lock"
RUN_LOCK_IGNORE_NOTE = (
    "# run_loop.py: a live driver holds the flock on its slice's run.lock; a "
    "sweep commit must not track it, nor a pull put it back under the driver")


def ignore_run_lock(slice_dir: Path) -> str | None:
    """Make the repo that holds `slice_dir` ignore every slice's run.lock:
    RUN_LOCK_IGNORE appended to its `info/exclude`, under a line saying why.
    A lock git tracks is one a sweep commit takes in and a pull or a
    checkout puts back as a new file, which the live driver does not hold,
    so its flock reads free. Local to the checkout, never a commit: every
    session on that checkout shares its .git, and every worktree of it the
    common dir's exclude, which `--git-path` names. A pattern already there
    is left as it is. None when it is done, else why it could not be; never
    raises."""
    slice_dir = Path(slice_dir)
    try:
        exclude = Path(_git_in(slice_dir, "rev-parse", "--git-path",
                               "info/exclude"))
    except ValueError as e:
        return " ".join(str(e).split())   # git's message on one line
    if not exclude.is_absolute():
        exclude = slice_dir / exclude
    try:
        text = (exclude.read_text(errors="replace") if exclude.is_file()
                else "")
        if RUN_LOCK_IGNORE in (line.strip() for line in text.splitlines()):
            return None
        exclude.parent.mkdir(parents=True, exist_ok=True)
        lead = "\n" if text and not text.endswith("\n") else ""
        with open(exclude, "a") as f:
            f.write(f"{lead}{RUN_LOCK_IGNORE_NOTE}\n{RUN_LOCK_IGNORE}\n")
    except OSError as e:
        return f"{exclude}: {e.strerror or e}"
    return None


# ---------------------------------------------------------------------------
# The spec repo's push (AIWF-159). Both loops push the tree that holds the
# slice folder after each commit of theirs and after each session they
# dispatch returns; a push they could not make is their state file's
# `spec_unpushed`, kept, with the `since` of its first failure, until one
# lands.
# ---------------------------------------------------------------------------

SPEC_PUSH_TIMEOUT = 120
SPEC_PUSH_UNGRANTED = ("push not granted: the loop was launched without "
                       "--spec-push")
SPEC_PUSH_HELP = ("the brief's grants pre-approve a push of the spec repo: "
                  "push it after each commit; without it the push is skipped "
                  "and recorded as spec_unpushed")


def spec_push_refusal(repo_root: Path, granted: bool) -> str | None:
    """Why the loop may not push the spec repo now, or None where it may:
    `push.enabled`, read from the code repo's `.aiworkflowrc` afresh at
    every call — a config that no longer loads is a reason, never a bail —
    then the launch's `--spec-push` grant. One line, as the state file and
    `status` carry it."""
    try:
        enabled = project_config.load(repo_root).push
    except project_config.ConfigError as e:
        first = next((line.strip() for line in str(e).splitlines()
                      if line.strip()), type(e).__name__)
        return f"push.enabled could not be read: {first}"
    if not enabled:
        return ("push is disabled: push.enabled = false in "
                f"{repo_root}/.aiworkflowrc")
    if not granted:
        return SPEC_PUSH_UNGRANTED
    return None


def _push_refusal_line(output: str) -> str:
    """The line of a refused `git push` that says why: the first that opens
    with `!`, `error:` or `fatal:`, else the last one, its runs of blanks
    closed up."""
    lines = [" ".join(line.split()) for line in output.splitlines()
             if line.strip()]
    return next((line for line in lines
                 if line.startswith(("!", "error:", "fatal:"))),
                lines[-1] if lines else "")


def push_spec(spec_root: Path, *, refused: str | None,
              previous: dict | None, branch: str | None = None) -> dict | None:
    """Push the spec repo's `branch` — the base the loop recorded for it;
    None, the branch checked out — to its upstream, and return None where
    nothing on it is unpushed afterwards — it was pushed, or there was
    nothing to push — else the record of why it is: {tip, ahead,
    environment, since, error}, `since` carried from `previous`. A named
    branch is read and pushed by its ref whatever HEAD stands on, so a tree
    left on a hand-checked-out branch never has that branch pushed; a named
    branch the repo does not have is a record, `no branch <branch> in the
    spec repo`, since the base the loop commits to is gone.

    Nothing ahead of the upstream's remote-tracking ref is None with no
    push and no record, `refused` or not. Then `refused` (the loop's
    `spec_push_refusal`) is the record's error with no push; so is a branch
    with no upstream. Else a plain `git push <remote>
    refs/heads/<branch>:<merge>` — never forced, no `+` refspec, no prompt,
    SPEC_PUSH_TIMEOUT — whose refusal or timeout is the error. Never raises:
    any other failure is a record too, and a repo that cannot be read
    answers `previous` as it stands, since nothing is known to have
    changed."""
    kept = previous if isinstance(previous, dict) else None

    def git(*args: str, timeout: float | None = None,
            env: dict | None = None) -> tuple[int, str, str]:
        result = subprocess.run(["git", *args], cwd=str(spec_root),
                                capture_output=True, text=True,
                                timeout=timeout, env=env)
        return result.returncode, result.stdout.strip(), result.stderr.strip()

    try:
        code, _, _ = git("rev-parse", "--git-dir")
        if code == 0 and branch is None:
            code, tip, _ = git("rev-parse", "--verify", "--quiet", "HEAD")
        elif code == 0:
            _, tip, _ = git("rev-parse", "--verify", "--quiet",
                            f"refs/heads/{branch}")
    except Exception:   # no such directory, no git
        return kept
    if code != 0:       # not a repo, or nothing committed on HEAD yet
        return kept
    ahead: int | None = None

    def record(error: str) -> dict:
        return {"tip": tip or None, "ahead": ahead,
                "environment": os.environ.get("KUBECODER_ENVIRONMENT_ID")
                or None,
                "since": (kept.get("since") if kept else None) or _now_iso(),
                "error": error}

    try:
        if branch is not None and not tip:
            return record(f"no branch {branch} in the spec repo")
        if branch is None:
            _, branch, _ = git("rev-parse", "--abbrev-ref", "HEAD")
            branch = branch or "HEAD"
        remote = merge = ""
        if branch != "HEAD":
            _, remote, _ = git("config", "--get", f"branch.{branch}.remote")
            _, merge, _ = git("config", "--get", f"branch.{branch}.merge")
        upstream = bool(remote and merge)
        if upstream:
            code, count, _ = git("rev-list", "--count",
                                 f"{branch}@{{u}}..{tip}")
            if code == 0 and count.isdigit():
                ahead = int(count)
        if ahead == 0:
            return None
        if refused is not None:
            return record(refused)
        if not upstream:
            return record(f"no upstream for {branch}")
        try:
            code, out, err = git(
                "push", remote, f"refs/heads/{branch}:{merge}",
                timeout=SPEC_PUSH_TIMEOUT,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        except subprocess.TimeoutExpired:
            return record(f"git push timed out after {SPEC_PUSH_TIMEOUT}s")
        if code == 0:
            return None
        return record("git push refused: "
                      + (_push_refusal_line(f"{err}\n{out}")
                         or f"git exited {code}"))
    except Exception as e:
        return record(f"the push could not be made: {type(e).__name__}: {e}")


def _spec_unpushed_facts(record: dict) -> tuple[str, str, str]:
    ahead = record.get("ahead")
    return (str(record.get("tip") or "?")[:12],
            "?" if ahead is None else str(ahead),
            record.get("environment") or "(unset)")


def spec_unpushed_line(record: dict) -> str:
    """A loop's `status` line for its state file's `spec_unpushed`."""
    tip, ahead, env = _spec_unpushed_facts(record)
    return (f"spec repo unpushed since {record.get('since') or '?'}: {tip}, "
            f"{ahead} ahead, environment {env} — {record.get('error')}")


def settle_spec_push(state: dict, record: dict | None, spec_root: Path,
                     branch: str | None = None) -> tuple[bool, str | None]:
    """`push_spec`'s answer into a loop's state: `spec_unpushed` set to the
    record, or dropped on None. Returns whether the state changed, and the
    log line owed — only on a change of story: a record that is new or
    says another error than the one before, or one cleared, naming the sha
    `branch` (None: HEAD) stands at. A push that lands with no record before
    it is no news."""
    had = "spec_unpushed" in state
    previous = state.get("spec_unpushed")
    if record is None:
        if not had:
            return False, None
        state.pop("spec_unpushed", None)
        try:
            head = _git_in(spec_root, "rev-parse", "--verify",
                           f"refs/heads/{branch}" if branch else "HEAD")[:12]
        except ValueError:
            head = "?"
        return True, f"[spec-push] pushed {head} — spec_unpushed cleared"
    state["spec_unpushed"] = record
    changed = record != previous
    if isinstance(previous, dict) and previous.get("error") == record["error"]:
        return changed, None
    tip, ahead, env = _spec_unpushed_facts(record)
    return changed, (f"[spec-push] not pushed: {record['error']} — tip {tip}, "
                     f"{ahead} ahead, environment {env}")


@contextlib.contextmanager
def pushing_after(push):
    """Run `push()` once the block ends, whether it returned or raised — a
    bail or a halt included, so a round that stops still pushes what its
    session committed — but not on an interrupt: `stop` waits on the
    driver, and the resume's first push takes what this one would have."""
    try:
        yield
    except KeyboardInterrupt:
        raise
    except BaseException:
        push()
        raise
    push()


def phase_ids_after(phases: list["Phase"], taken: set[str], n: int) -> list[str]:
    """`n` ids for phases the driver appends: each the number after the
    plan's highest, skipping one the plan or `taken` already holds."""
    held = {p.id for p in phases} | set(taken)
    top = max((int(m.group(0)) for p in phases
               if (m := re.match(r"\d+", p.id))), default=0)
    ids = []
    for _ in range(n):
        top += 1
        while str(top) in held:
            top += 1
        held.add(str(top))
        ids.append(str(top))
    return ids


def append_phase_sections(text: str, sections: list[str]) -> str:
    """The plan `text` with `sections` after its last phase's section and
    before whatever section follows it."""
    lines = text.splitlines(keepends=True)
    last = max((i for i, line in enumerate(lines)
                if PHASE_RE.match(line)), default=None)
    at = len(lines)
    if last is not None:
        at = next((i for i in range(last + 1, len(lines))
                   if SECTION_HEADING_RE.match(lines[i])), len(lines))
    head = "".join(lines[:at]).rstrip("\n") + "\n\n"
    tail = "".join(lines[at:])
    return head + "\n".join(sections) + ("\n" + tail if tail else "")


# -- the split step: what the run grew, split before the loop tail ------------

def finding_record(finding: refactor_check.Finding) -> dict:
    """A refactor-check finding as state.json's `refactor` keeps it: the
    check's own record, so that no field of it is lost across a resume."""
    return refactor_check.record(finding)


def finding_of(record: dict) -> refactor_check.Finding:
    return refactor_check.of_record(record)


def split_section(pid: str, target: str,
                  findings: list[refactor_check.Finding]) -> str:
    """A split phase's section: the refactor check's title for its
    findings in `target`, its `Target:` line, and the check's text — the
    findings and their brief."""
    return (f"### P{pid} — {refactor_check.phase_title(target, findings)}\n\n"
            f"Target: {target}\n\n{refactor_check.phase_text(findings)}\n")


# The labels of the decision on a file left over the limit: every planning
# meets the refusal, which says so, and the recommended waiver is one edit to
# `.aiworkflowrc` (`repo` is added per entry: the stage repo, whose table
# holds the spec pages too). Its words are the check's (`left_over`).
LEFT_OVER_LABELS = {"trigger": "normal-use", "impact": "broken",
                    "signal": "loud", "fix": "one-edit", "area": "plain"}


# ---------------------------------------------------------------------------
# Dispatch prompts. Role contracts live in the agent definitions; prompts
# carry only instance data. Consults run bare, so their prompt is the
# protocol.
# ---------------------------------------------------------------------------

EXECUTOR_PROMPT = """\
Execute phase P{phase_id} of slice {slice_name}: implement exactly that
phase. Its Target is {target}; work on branch {branch}, which is checked
out{where}. The repo is truth for current state, the plan for intent.

The plan is digested below — your phase whole and everything settled
around it, from the plan as it stands. The plan itself is {plan_path}: edit
it there (your done-record, later phases your work changes) and open it for
what the digest points at — an attachment, a later phase's text — rather
than re-reading it whole.

Run the tests your phase's change touches; the driver gates the phase
after you hand back{gate_hint}.

When done:
- Write the handover into your verdict: each behaviour you changed on
  purpose, with the plan line that asks for it, and each existing test you
  expect that change to break.
- Append the phase's done-record in the plan, under the phase's own heading
  (never a new `###` heading), in the plan template's two-part shape: the
  `**Done (P{phase_id}).**` paragraph and its `Later phases:` list first,
  then the record. Edit later phases your work changes, in place.
- Commit everything: code on the branch; the plan edit in the specs repo,
  staged by name (shared working tree).
- Write your verdict to {verdict_path}.
{pointers}"""

# Carried by every dispatch that writes or reviews code. The project's
# change-discipline doc lives at a path only the config knows, and
# code-writer's "delete, don't tombstone" rule defers to it by name.
PHILOSOPHY_LINE = """
This project's change-discipline doc is {philosophy} — its rules bind this
work.
"""

# Carried by every code-writer dispatch while the stage repo's `.aiworkflowrc`
# sets a `[refactor]` table, read at the dispatch (`_limit_line`). Guidance
# for the files the writer creates: nothing fails a phase over it, and a file
# that lands over the limit anyway is the split step's (`_split_step`).
LIMIT_LINE = """
A file you create stays within {max_lines:,} lines, this project's line limit
(`.aiworkflowrc`'s `[refactor]` table): where one would run longer, write it
as two or more along its seams.
"""

# Carried by every dispatch: where the slice's close-out report is and that
# close_out.py is the only way to write to it (close_out.dispatch_line — one
# sentence, shared with the plan loop). The agent registers hold the rule
# (out-of-scope observations go there, append only), the tool mints the
# shape — the prompt carries the path and the tool, once.
CLOSE_OUT_LINE = """
{dispatch_line}
"""

# Carried by a dispatch whose plan text names a skill (resolve_skills): the
# role has no Skill tool, so it is pointed at the installed file — the
# version an interactive session would load, never a search of the cache.
# The plan loop's dispatches carry it for the slice, the run loop's for the
# phase — its executor and fix rounds — and for the phases a slice review
# reads.
SKILL_LINE = """
Skills {whose} names. This session has no Skill tool: each skill is the
file named here — read it before the work it governs.
{rows}
"""


def skill_line(skills: list[tuple[str, Path | None]], whose: str) -> str:
    """SKILL_LINE over resolve_skills' answer — empty when it named none, so
    a dispatch with no skill is the prompt it always was."""
    if not skills:
        return ""
    rows = [f"- `{name}`: {path}" if path else
            f"- `{name}`: the installed {name.split(':', 1)[0]} plugin has "
            "no such skill — work without it, and do not search for it."
            for name, path in skills]
    return SKILL_LINE.format(whose=whose, rows="\n".join(rows))


def skills_named(skills: list[tuple[str, Path | None]]) -> str:
    """The driver's log line for the skills a dispatch was pointed at."""
    return "skills named — " + ", ".join(
        name if path else f"{name} (not installed)" for name, path in skills)


# Carried by every executor dispatch whose target a gate ruling covers: the
# driver runs no gate there, and the writer's own `kc project test` may be
# red for the reason the operator ruled on.
GATE_WAIVED_NOTE = """
The driver's test gate for {target} is waived by the operator's ruling in
plan.md's `## Driver rulings` (substitute: {substitute} — {why}): a red
`kc project test` there is not this phase's to fix. Cite the substitute's
result in your done-record where you can reach it; where it needs a push,
the test phase owns it.
"""

# Carried by a phase's first code-writer dispatch after a resume set a dead
# round's uncommitted work aside (`_set_aside`, AIWF-58), one sentence per
# record. The round may have written its done-record and died before its
# commit, so the plan can describe work the tree no longer holds.
SET_ASIDE_LINE = """
{records} Take what you can use from what was set aside; none of it is in
the tree's tracked files now. A dead round's done-record in plan.md, if it
wrote one, may describe the patch rather than the tree.
"""


def set_aside_line(records: list[dict]) -> str:
    """SET_ASIDE_LINE over a phase's `set_aside` records."""
    sentences = []
    for rec in records:
        n = rec["files"]
        untracked = (f", and `{rec['untracked']}` holds copies of its {n} "
                     f"untracked file{'' if n == 1 else 's'} — those files "
                     "are still in the tree" if rec["untracked"] else "")
        who = (f"The test-fixer of gate-fix round {rec['round']}"
               if rec.get("by") == "test-fixer"
               else f"Code-writer round {rec['round']}")
        sentences.append(
            f"{who} of this phase died with "
            "uncommitted work, and the resume set it aside before resetting "
            f"the branch to its last commit: `{rec['patch']}` is its `git "
            f"diff HEAD`{untracked}.")
    return SET_ASIDE_LINE.format(records=" ".join(sentences))


# Carried by every code-writer dispatch of a phase whose target's
# `origin/<base>` holds commits the local base lacks once the driver has
# fetched it and, on a fresh phase, taken what it could (`_sync_base`): the
# bases diverged and the driver did not take origin (`_take_origin` says
# why), the fast-forward was skipped, or a resume finds origin moved since
# the cut. The writer is told.
ORIGIN_AHEAD_LINE = """
origin/{base} is {ahead} commit(s) ahead of the local {base} this phase's
branch was cut from{own}; {touches}. The driver has neither merged nor
rebased.
"""

# Carried by every code-writer dispatch of a phase whose fresh start took a
# diverged origin into the base before the branch was cut (`_take_origin`,
# AIWF-140): the gate now runs the slice's earlier phases over origin's
# commits, a tree no gate has seen.
ORIGIN_TAKEN_LINE = """
At this phase's start origin/{base} held {behind} commit(s) the local {base}
lacked, and {base} held {own} of its own that origin lacked: the driver
{how}, and cut this phase's branch from the result. A red in code this phase
did not touch may come from that.
"""

# ORIGIN_TAKEN_LINE's `{how}`, by how `_take_origin` took origin.
ORIGIN_TAKEN_HOW = {"rebased": "rebased {base} onto origin/{base}",
                    "merged": "merged origin/{base} into {base}"}

# Closes ORIGIN_TAKEN_LINE where origin came in over migrations the slice
# added (`_slice_migrations`): the phase's gate owes the project's migration
# check whatever its own diff adds. `{migrations}` is the slice's, ticked.
ORIGIN_TAKEN_MIGRATIONS = """\
Origin's commits came in alongside the slice's own migrations
({migrations}), so this phase's gate closes with the project's migration
check even if this phase adds none, and a red there is this phase's to make
green.
"""

# `{red_cmds}` is every gate command that went red, each in backticks: a
# component Target's gate also runs each component its diff touches (AIWF-91),
# and the red may be one of those rather than the Target's own.
# `{measurement}` is the driver's measurement of the red (GATE_MEASUREMENT_LINE)
# and `{fixer}` the test-fixer's hand-back (GATE_FIXER_LINE), empty where no
# fixer ran: a round reattached over a phase begun on an older plugin.
# `{copied}` is GATE_COPIED_LINE over the measurement's `copied`, empty where
# nothing was copied or the round has no measurement recording it.
EXECUTOR_GATE_FIX_PROMPT = """\
The gate for phase P{phase_id} of slice {slice_name} is red (branch
{branch}). This is gate-fix round {round} of {cap}: a gate still red after
round {cap} stops the run. The plan: {plan_path}, digested below.

The gate went red on {red_cmds}; its output is in {gate_log}. Each command is
fail-fast and terse, so its output ends at its first failing statement — there
may be more behind it. The phase's work so far is git diff
{merge_base}..HEAD{where}.
{measurement}{fixer}{copied}
Make the gate green without weakening what it checks. Run the failing tests
and the tests your fix touches; the driver gates again after you hand
back{gate_hint}. Commit your fixes, update the phase's done-record if what
landed changed, then write your verdict, with its handover, to {verdict_path}.
{pointers}"""

# EXECUTOR_GATE_FIX_PROMPT's `{measurement}`: the measurement's sentences
# (`measurement_text`).
GATE_MEASUREMENT_LINE = "The driver's measurement: {text}\n"

# EXECUTOR_GATE_FIX_PROMPT's `{fixer}`: what the test-fixer handed back, which
# took the red first.
GATE_FIXER_LINE = ("The test-fixer took this red first and handed it back as "
                   "issues: {summary}. Its verdict is {verdict}.\n")

# The gate-fix prompts' line naming what the red gate's suites left in their
# `test-results/` (AIWF-238), copied by the driver before anything ran them
# again: every later run — the measurement's re-gate, the test-fixer's own —
# empties that folder. `{paths}` is the measurement's `copied`, comma-joined.
GATE_COPIED_LINE = ("What the red suites left in their test-results/ folders "
                    "was copied before anything ran them again: {paths}. "
                    "Every later run empties test-results/; the copies stay.")

# The test-fixer's dispatch on a red phase gate, before any executor round:
# it takes the red the driver measured (`_measure_red`), the phase's own
# section and the code-writer's handovers (`handover_text`), so that a test
# the phase's change broke on purpose is told from one it broke by mistake.
# `{measurement}` is the measurement's sentences, `{phase_text}` the phase's
# section and `{handover}` the handovers, both indented under their bullet,
# and `{secrets}` the Secret and never-print paragraphs where the phase's
# diff calls for them (`_review_secrets`), indented the same way.
# `{services}` is the executor round's services hint (`_unrun_services_hint`)
# as a bullet of its own, empty where the tree declares none the pod lacks, and
# `{copied}` GATE_COPIED_LINE over the measurement's `copied` the same way,
# empty where nothing was copied. The rules it cites are the test-fixer's own.
GATE_FIXER_PROMPT = """\
The gate for phase P{phase_id} of slice {slice_name} is red, and you take
it first (branch {branch}{where}). This is gate-fix round {round} of {cap}:
a gate still red after round {cap} stops the run. The plan: {plan_path}.

- The gate went red on {red_cmds}; its output is in {gate_log}. Each command
  is fail-fast and terse, so its output ends at its first failing statement.{services}{copied}
- The driver's measurement: {measurement}
- The phase's section of the plan:
{phase_text}
- The code-writer's handover — each behaviour it changed on purpose, with
  the plan line that asks for it, and the existing tests it expected that to
  break:
{handover}
- The phase's work is git diff {merge_base}..HEAD{where}.{secrets}
- The commit before the phase's work is {merge_base}: the base your rule 4
  measures against.

Commit on {branch}, and nowhere else. The driver gates again after you hand
back, so do not run {red_cmds} whole yourself: the failing tests repeated
green is your fix holding, and a red lint or check run over what it flagged.
An existing test's expectation changes only on a plan line (rule 5); a
behaviour the handover names with its plan line is that line,
which you quote. Write your verdict to {verdict_path}.

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you. The verdict is JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "summary": "<what you measured, what you fixed and committed, or the escalation>",
    "debrief": "<your debrief>"}}
`clean` only with your fix committed on {branch}; `issues` hands the red to
the code-writer, with your summary as its brief.
"""

# Where a phase has no handover on record from a code-writer round, the
# test-fixer reads this in its place (`handover_text`).
NO_HANDOVER = "(the code-writer gave no handover)"

# The writer's dispatch in a fix phase the driver appended for a slice
# review's funded findings, one phase per Target (`_append_fix_phases`): the
# phase's first round, gated and merged like any phase's. `{resolves}` names
# the findings it is funded for (`writer_resolves`) and `{round_line}` the
# cap it runs under (`writer_round_line`).
EXECUTOR_REVIEW_FIX_PROMPT = """\
Execute phase P{phase_id} of slice {slice_name}: the driver appended it for
the findings of slice review {review} that land in {target}. {round_line}
The plan: {plan_path}, digested below. Work on branch {branch}{where}, cut
from the base the slice's phases merged into.

Read {review_path} and resolve {resolves}. The reviewer describes problems;
the fix design is yours. Resolve each finding failure-first. If its anchor
is executable — a failing test, a repro trace, analyzer output — witness the
failure before changing code: write the failing test or run the claimed
repro. Witnessed, fix it; the witnessing test rides your commit as the
regression test. If you cannot make it fail, the finding is refuted: change
no code for it and report it in your verdict's `refuted` list — its id plus
one line of evidence, what you ran or wrote and why it cannot fail. The loop
records the refutation; do not argue it in prose. Findings anchored by
inspection — a requirement contradiction, a coverage gap — have no failure
to witness: check the cited requirement and resolve them directly.
Findings tagged advisory are not yours to fix: they stay in the review file
and the close-out report, and the residue rider mops up the mechanical ones.
An advisory fixed here widens the next review to everything the fix touched
and breeds its own findings — comment fixes especially. Leave them. The
plan's phases carry the slice's intent; earlier reviews sit next to this
one — check them before re-deciding anything. For a finding about prose the
default fix is deleting or narrowing the claim, not rewording it — a fix
that grows the text is suspect. Run the tests your fixes touch; the driver
gates after you hand back{gate_hint}. Commit your fixes, append this phase's
done-record, then write your verdict, with its handover, to {verdict_path}.
{pointers}"""

# Appended by the driver to a review's file when the fix phases after it
# refuted findings, so the next review reads the refutation where it reads
# the findings — one record, never relitigated.
REFUTATION_TAG = """

## Refuted findings (fix phase P{phase_id} after review {review})

The fix phase witnessed each of these findings' claimed failures and could
not make them fail. They are refuted — settled by that evidence and
recorded in the close-out report with the refutation attached; they fund no
further work:

{entries}
"""

# The same, after the driver itself stopped the run on this review
# (`review_call`'s `ask`) and the operator funded one further fix round.
REVIEW_QUESTION_TAG = """

## Operator ruling (post-review-{review} question)

The run stopped after this review to ask the operator: {why}

The operator funded one further fix round. Their ruling is in the plan doc's
requirements/rulings section — living text, authoritative. Read it there and
implement it as part of resolving this review.
"""

# The slice review's dispatch (`_slice_review`): round 1 of a cycle reads
# every phase no review has read yet — the whole slice the first time —
# from the diff files the driver wrote (`_write_review_diffs`). `{context}`
# says what an earlier review already read, empty at the slice's first.
REVIEWER_PROMPT = """\
Review what slice {slice_name}'s phases shipped: {subject}.{context}

{round_line}

The requirements are {plan_path} — each phase's section for its outcome and
constraints, and its requirements/rulings section, authoritative on intent —
plus the slice's acceptance criteria in {verification_path} and each repo's
conventions. Judge outcomes, not approach. The test phase verifies the
slice end to end and the doc phase brings prose docs up to date from the
shipped diff, both after you, so their absence is not a finding; a doc
change that is a phase's outcome is reviewed like any other.

{diff_block}{sweep_block}

{target_line}
{philosophy_line}{skill_line}{close_out_line}
Write your review to {review_path} and your verdict to {verdict_path}.
"""

# A later round of the cycle: the fix phases landed since the review before
# it are its subject, the rest of the slice its context.
REVIEWER_DELTA_PROMPT = """\
Re-review slice {slice_name}: review {prev} found issues ({prev_review}),
and the driver appended fix phases for them. What they shipped — {subject}
— is this round's subject; the rest of the slice was reviewed already and
is context, not re-review scope.

{round_line}

Verify that {verify} actually resolved — re-open the code, do not take the
fix phase's word — and review the fix commits themselves for new problems,
including interactions with the code they touch. Advisory findings left
unfixed are the protocol working, not a gap — they are in the review file
and the close-out report; do not re-report them.{unfunded_line}
A finding a fix phase refuted — witnessed as unable to fail, per the
refutation record appended to the prior review — is settled by that
evidence: do not re-raise it unless a fix commit invalidates the
refutation. Ground the prior review already proved stays proved: re-derive
a premise (live system state, another repo's behavior) only where a fix
commit touches it. The requirements are unchanged: {plan_path} and the
acceptance criteria in {verification_path}.

{diff_block}{sweep_block}

{target_line}
{philosophy_line}{skill_line}{close_out_line}
Write your review to {review_path} and your verdict to {verdict_path}.
"""

# REVIEWER_PROMPT's `{context}` from the slice's second review on: what the
# reviews before this one read.
REVIEW_CONTEXT_LINE = (" The slice's other phases ({reviewed}) were reviewed "
                       "already; they are context, not review scope.")

# The diff a slice review reads, as the driver wrote it (AIWF-51: a range
# handed over as a bare `git diff` printed every removed CA key and password
# into the reviewer's transcript before it knew what the diff held). `{rows}`
# is one line per repo file, then a line per phase or ledger commit the
# driver could not diff, `{held_out}` the never-print clause where a phase
# of the subject has a `Never print:` line.
REVIEW_DIFF_BLOCK = """\
The driver wrote the diff out, one file per repo and a section per phase —
`git diff --stat`, then the phase's own diff over the range it landed, and
the commits its `Review:` file names outside its Target — with every line
inside a `kind: Secret`'s `data:` or `stringData:` replaced by a
`[Secret <name>: N data lines]` stub{held_out}:

{rows}

Read the diff from those files rather than running `git diff` over the
ranges, and do not open a Secret's block in the files themselves (`cat`,
`sed -n`, `git show`): its values never reach a transcript. A hunk's wider
context comes through the redactor:
`git -C <repo> diff -U<n> <range> -- <path> | python3 {tool} --root <repo> <range>`.
A row naming a `Review:` line the driver could not diff is yours to settle:
find the phase's commit (`git -C <clone> log`), review it, and say in your
review which you took.

"""

# REVIEW_DIFF_BLOCK's `{held_out}`: the paths the subject's phases mark never
# to print, held out of the files.
REVIEW_HELD_OUT = """, and these paths, which plan.md marks never to print,
held out of it: {paths}. What the review needs of those comes from commands
that print none of their content — the stat, counts, names — and the context
command below holds them out too, with `-- . {excludes}` in place of
`-- <path>` in their repo"""

# A row of REVIEW_DIFF_BLOCK for a phase that changed nothing, in its Target
# or through a `Review:` file: either its work is elsewhere or it delivered
# nothing (an Ansible phase's work once sat in 13 scratch clones while its
# Target's range was empty). A fix phase that refuted every finding it was
# funded for changes nothing by design and gets no such row.
REVIEW_EMPTY_ROW = ("- P{phase_id}: changed nothing in {target} and has no "
                    "commit in a `Review:` file — report it: either its work "
                    "is somewhere else (find it and name where) or it "
                    "delivered nothing toward its outcome")

# Closes the sweep block where the subject has commits in repos the sweep
# did not run in — a `Review:` file's clones (AIWF-37: slice 036's reviewer
# was told GREEN about a suite its phase never touched, and nothing about
# the thirteen clones it had committed into).
REVIEW_UNSWEPT_LINE = """\
The sweep ran in the slice's Target repos alone: the driver ran no suite in
{clones}, so their test state is unverified by the driver — say so in your
review where it bears on a finding, and probe it with targeted runs.\
"""

# The nudge to a slice reviewer whose funded findings name no Target the
# driver can route (`_settle_targets`).
REVIEW_TARGET_NUDGE = """\
Your verdict's findings {ids} name no Target of the phases you reviewed,
so the driver cannot append the fix phase for them. Set each one's `target`
to the `Target:` of the phase whose work it is about — one of {targets},
as the plan writes it — and write the verdict again to {verdict_path}.
Change nothing else.\
"""

# What a slice review's finding names, for the driver to route it to a fix
# phase (`_route`).
REVIEW_TARGET_LINE = """\
Name each finding's Target in the verdict's `target`: the `Target:` of the
phase whose work it is about, as the plan writes it — here {targets}. The
driver appends one fix phase per Target for the findings it funds.\
"""

# The test-fixer on a red phase gate reads the phase's diff, and is handed
# it redacted, with the phase's never-print paths held out
# (`_review_secrets`, AIWF-51).
REVIEW_SECRETS_NOTE = """\
This range changes `kind: Secret` data, so the driver wrote it out with
that data stubbed: {path} holds `git diff --stat` and then the diff for
{ranges}, every line inside a Secret's `data:` or `stringData:` replaced by
a `[Secret <name>: N data lines]` stub{held_out}. Read the diff from that
file instead of running `git diff`, and do not open those Secrets' blocks
in the files themselves (`cat`, `sed -n`, `git show`): their values never
reach a transcript. A hunk's wider context comes through the redactor:
`git -C {root} diff -U<n> <range> -- <path> | python3 {tool} --root {root} <range>`.

"""

# A phase's `Never print:` line (AIWF-51): paths the plan says never reach a
# transcript, and the diff commands' safe shape over them.
NEVER_PRINT_NOTE = """\
plan.md marks {paths} never to print for this phase. Run
`git -C {root} diff --stat <range>` first; then read the diff only filtered,
those paths held out and the rest piped through the redactor:
`git -C {root} diff <range> -- . {excludes} | python3 {tool} --root {root} <range>`,
where `<range>` is {ranges}. What you need of those paths comes from
commands that print none of their content: the stat, counts, names.

"""

# The review's funding rule, the driver's own: the round and the verdict's
# machine-readable findings decide it (`review_call`), and no session is
# asked. A finding's tags are the reviewer's vocabulary
# (agents/code-reviewer.md), read without regard to case.
REVIEW_SEVERITIES = frozenset({"blocker", "major", "minor"})
REVIEW_IMPACTS = frozenset({"blocking", "advisory"})
REVIEW_ANCHORS = frozenset({"failing-test", "repro-trace", "analyzer",
                            "contradiction", "coverage-gap", "none"})
# The bar a finding clears to fund a fix phase from round 2 on, in the
# words the prompts, the question and the close-out entries use.
REVIEW_BAR = "a finding tagged blocking on an anchor other than `none`"
# The Consequence of every close-out record of findings the slice goes on
# with unresolved, which the tool labels `unknown` for the wrap-up to look
# at.
UNRESOLVED_CONSEQUENCE = ("the findings listed above are in the slice's tree "
                          "as the reviewer left them; nothing later in the "
                          "run acts on them.")


class ReviewCall(NamedTuple):
    """What a slice review's verdict calls for (`review_call`). `course` is
    `pass`, `fix` or `ask`. `funded` holds the ids fix phases are funded
    for, empty where they resolve every finding tagged blocking, as round
    1's do. `asked` holds the findings an ask names. `unfunded` holds the
    findings the slice goes on with unresolved: every finding where it
    passes, the rest beside `funded` or `asked` where fix phases or an ask
    name some. `why` is the rule's own sentence, empty for a signoff and for
    round 1's fix."""
    course: str
    funded: tuple[str, ...] = ()
    asked: tuple[dict, ...] = ()
    unfunded: tuple[dict, ...] = ()
    why: str = ""


def _finding_tags(finding) -> tuple[str, str, str] | None:
    """A finding's severity, impact and anchor, lower-cased; None where it
    is no mapping with an id and all three from the reviewer's
    vocabulary."""
    if not isinstance(finding, dict) or not str(finding.get("id") or "").strip():
        return None
    severity, impact, anchor = (str(finding.get(key) or "").strip().lower()
                                for key in ("severity", "impact", "anchor"))
    if (severity in REVIEW_SEVERITIES and impact in REVIEW_IMPACTS
            and anchor in REVIEW_ANCHORS):
        return severity, impact, anchor
    return None


def review_findings(verdict: dict) -> list[dict] | None:
    """The verdict's findings where the driver can read every one
    (`_finding_tags`); None where the list is missing or empty, or holds one
    it cannot read."""
    findings = verdict.get("findings")
    if not isinstance(findings, list) or not findings:
        return None
    if any(_finding_tags(f) is None for f in findings):
        return None
    return findings


def clears_review_bar(finding) -> bool:
    """Whether a finding funds a fix phase from round 2 on: impact
    blocking and an anchor other than `none`, whatever its severity
    (REVIEW_BAR)."""
    tags = _finding_tags(finding)
    return tags is not None and tags[1] == "blocking" and tags[2] != "none"


def finding_ids(findings: Sequence[dict]) -> tuple[str, ...]:
    """The ids of `findings`, in order; empty where any has none, since a
    fix phase funded for some of them cannot be named."""
    ids = tuple(str(f.get("id") or "").strip() for f in findings
                if isinstance(f, dict))
    return ids if ids and len(ids) == len(findings) and all(ids) else ()


def review_call(round_: int, verdict: dict) -> ReviewCall:
    """What round `round_` of a slice review's cycle calls for, from the
    round and the verdict alone:

    - `signoff` passes;
    - `critical`, at any round, asks the operator, naming the findings
      tagged blocking, or every finding where none is;
    - round 1's `issues` funds fix phases for every finding tagged
      blocking;
    - from round 2 on, findings the driver cannot read (`review_findings`)
      ask the operator; with none that clears the bar
      (`clears_review_bar`) the review passes; those that clear it fund fix
      phases for themselves alone before round REVIEW_ROUND_CAP, and ask
      the operator from it on."""
    outcome = verdict.get("outcome")
    if outcome == "signoff":
        return ReviewCall("pass")
    listed = verdict.get("findings")
    listed = ([f for f in listed if isinstance(f, dict)]
              if isinstance(listed, list) else [])
    if outcome == "critical":
        named = [f for f in listed
                 if str(f.get("impact") or "").strip().lower() == "blocking"]
        return ReviewCall("ask", asked=tuple(named or listed), why=(
            f"Review round {round_} reported `critical`: problems that put "
            "the slice or its premise in question, which a fix phase of the "
            "loop's own does not settle."))
    if round_ <= 1:
        return ReviewCall("fix")
    findings = review_findings(verdict)
    if findings is None:
        return ReviewCall("ask", asked=tuple(listed), why=(
            f"Review round {round_} reported `{outcome}` with findings the "
            "driver cannot read, each needing an id, a severity, an impact "
            "and an anchor from the reviewer's vocabulary, so it cannot tell "
            "which of them fund a fix phase."))
    cleared = tuple(f for f in findings if clears_review_bar(f))
    rest = tuple(f for f in findings if not clears_review_bar(f))
    if not cleared:
        return ReviewCall("pass", unfunded=tuple(findings), why=(
            f"From review round 2 on only {REVIEW_BAR} funds a fix phase, "
            f"and none of round {round_}'s findings is one."))
    names = _join(list(finding_ids(cleared)))
    if round_ < REVIEW_ROUND_CAP:
        return ReviewCall(
            "fix", funded=finding_ids(cleared), unfunded=rest, why=(
                f"Review round {round_} funded fix phases for {names} "
                f"alone: from round 2 on only {REVIEW_BAR} funds one, and "
                "these findings are not."))
    return ReviewCall("ask", asked=cleared, unfunded=rest, why=(
        f"Review round {REVIEW_ROUND_CAP} is the last the loop funds a fix "
        f"phase from on its own, and round {round_}'s {names} "
        f"{'clears' if len(cleared) == 1 else 'clear'} the bar: "
        f"{REVIEW_BAR}."))


def reviewer_round_line(round_: int) -> str:
    """The reviewer's line on the round it runs: the cap, what its verdict
    sets going, and what happens at the cap."""
    if round_ > REVIEW_ROUND_CAP:
        return (f"This is review round {round_} over this work, past the "
                f"loop's {REVIEW_ROUND_CAP}: the operator funded the fix "
                f"round before it. Here too {REVIEW_BAR} goes to the "
                "operator, as a `critical` does; without one the slice goes "
                "on, the rest recorded in the close-out report.")
    return (f"This is review round {round_} of {REVIEW_ROUND_CAP} over this "
            "work. Round 1's findings tagged blocking fund fix phases; from "
            f"round 2 on only {REVIEW_BAR} funds one, and the slice goes on "
            "with the rest recorded in the close-out report. At round "
            f"{REVIEW_ROUND_CAP} such a finding goes to the operator instead "
            "of to a fix phase, and a `critical` goes to the operator at any "
            "round.")


def writer_round_line(round_: int) -> str:
    """The fix phase's line on the review round it answers and what happens
    at the cap."""
    if round_ >= REVIEW_ROUND_CAP:
        past = (f", past round {REVIEW_ROUND_CAP}"
                if round_ > REVIEW_ROUND_CAP else "")
        return (f"The operator funded this fix round after review round "
                f"{round_}{past}, the last the loop funds one from on its "
                f"own: {REVIEW_BAR} that the next review still finds goes to "
                "them again.")
    return (f"Review round {REVIEW_ROUND_CAP} is the last the loop funds a "
            f"fix phase from on its own: {REVIEW_BAR} that it still finds "
            "goes to the operator.")


def writer_resolves(funded: Sequence[str]) -> str:
    """What a fix phase resolves: every finding tagged blocking in its
    Target, or the findings it is funded for and no other."""
    if not funded:
        return "every finding tagged blocking"
    return (f"the findings this phase is funded for, {_join(list(funded))}, "
            "and no other: a finding in another Target has a fix phase of "
            "its own, and one no phase is funded for goes on with the slice "
            "as it stands, recorded by the driver in the close-out report")


def delta_verify(prev: int, funded: Sequence[str]) -> tuple[str, str]:
    """The delta reviewer's subject, and the line on review `prev`'s
    findings its fix phases were not funded for (empty where they were
    funded for every finding tagged blocking)."""
    if not funded:
        return f"every review-{prev} finding tagged blocking is", ""
    return (f"each review-{prev} finding the fix phases were funded for "
            f"({_join(list(funded))}) is",
            f" Review {prev}'s other findings are not yours to verify "
            "either: they go on with the slice, and the driver records them "
            "in the close-out report.")


# The generation bar on appended work (completion consult + test phase).
# `{cap}` is GENERATION_CAP (`_generation_bar`).
GENERATION_BARS = {
    1: """\
This is the loop's first follow-up generation of at most {cap}, and work
appended past the last one stops the run for the operator. Append a phase
only for work the plan owes and no phase delivered — a requirement or
ruling nothing carried out, an acceptance criterion with no implementing
work to point at.
Price it: a phase costs an executor round, a review of its work and the
consult this generation forces; a close-out entry costs the operator one word.
Everything else — out of scope, advisory, in scope but not owed — goes in
the close-out report, never a phase.\
""",
    2: """\
This is the loop's second follow-up generation of at most {cap}: append
blocking work only — work without which the slice's acceptance criteria are
not met or the product is harmed. Everything else goes in the close-out
report. A generation after this one bails to the operator, so append
nothing you would not stop the slice over.\
""",
}

# The rider holds at every generation: run-created mechanical residue is
# fixed on the spot — a fix is not a report.
GENERATION_RIDER = """\
Exception, at every generation: mechanical residue — comment or formatting
fixes with no behaviour change, in files this slice's diff already touched —
is neither reported nor appended. Fix it in this session: make the edit, keep
gofmt honest where the change is Go, and commit to the checked-out branch.
The driver's lint+build+test sweep re-runs on any commit it has not seen, so
the fix is gated before the loop closes — but never before a push your own
procedure doc orders, so keep the tree green as you commit.\
"""

COMPLETION_CONSULT_SITUATION = """\
Every phase of the plan is stamped done. Judge honestly, against both the
plan and the repo: does the plan describe outstanding work? Signals worth
checking: an acceptance criterion in {verification_path} whose implementing
work you cannot point at; a done-record that admits a leftover; a
requirement or ruling in the plan not delivered by any phase; a later phase
edited to depend on something nothing produced.

{sweep_block}

{push_owed_block}{test_owed_block}{generation_bar}

If outstanding work clears that bar, append new phases to {plan_path}
(`### P<id> — <title>` with a `Target:` line; a suffix like P3a inserts
between P3 and P4 — document order is authoritative) and answer `appended`.
An appended phase gets no plan review: where you offer it an approach — a
mechanism, an example of the change — first check the project's design
record for what constrains that mechanism, and cite the passage in the
phase; where you have not checked, state the outcome alone, with no
example.
Record everything that does not clear the bar as entries in the close-out
report — and you are the one pass that reconciles that report, through
close_out.py (its path and its verbs' arguments are in this prompt) and
never by editing the file: strike, `--by "consult <n>"`, what you absorbed
into an appended phase (`--reason "absorbed by P<x> (<commit>)"`),
duplicates you are sure of (`--reason "duplicate of B3"`), and what a phase
resolved (`--reason "resolved by P<x> (<commit>): <what was re-run>"`).
Mechanical residue that is already an entry, as the exception above defines
residue, is fixed in this session like any other, and its entry struck as
resolved by your commit (`--reason "resolved by <commit>: <what changed>"`).
Record any other observation about an entry with `note`. If nothing is
outstanding, answer `complete`.{verdicts_block}\
"""

# The close-out entries close_out.owed_before_push picks, as they ride the
# completion consult: the report is worked after the push, and nothing reads
# it before (DHCPApp slice 001's B3 — production IPs in public tests).
PUSH_OWED_BLOCK = """\
Owed before the push. The push that follows this consult — the test
phase's, or the driver's where the project runs none — publishes what this
slice committed, and nothing reads the close-out report before it. These
live entries may describe something that push must not carry:

{rows}

For each, judge what the push would carry. Where it carries what the entry
describes — a secret, production data, anything a push exposes — that is
outstanding work on this consult's table, as a RED row is: append a phase
that removes it, or answer `bail` with the question; where a phase already
removed it, strike the entry naming the commit. Where it carries none of it
— the content is on origin already, or nothing in it is exposed by a push —
say why in a `note` on the entry and leave it.\
"""

# The close-out entries close_out.owed_before_test picks, as they ride the
# completion consult where the project runs a test phase: that phase checks
# every criterion as worded, and the report is worked after it (AnsibleSpecs
# slice 058's P3 — V15 worded against ruling D2, reworded only because the
# consult happened to read the entry).
TEST_OWED_BLOCK = """\
Fix before the test phase. The test phase that follows this consult checks
every criterion in {verification_path} as it is worded and marks one the
slice has not earned `fail`, and nothing reads the close-out report before
it. These live entries say a criterion of this slice is worded wrong:

{rows}

For each, judge the criterion against the plan and its rulings. Where they
show the wording wrong, reword it to what they require and no further — a
reword never asks less than the plan does — commit it, and strike the entry
naming the commit. Where the wording is right and the slice falls short of
it, that is outstanding work on this consult's table: append a phase, or
answer `bail` with the question. Where neither holds, say why in a `note`
on the entry and leave it.\
"""

# The completion consult's `{verdicts_block}` where the project runs no test
# phase: the consult records the criteria's verdicts, which nothing else
# would, and the driver checks them on the answer that goes on
# (`_assert_verdicts`). Empty where the project runs one: the test agent
# records them, and the consult's prompt is unchanged.
COMPLETION_VERDICTS_BLOCK = """\


This project runs no test phase, so this consult records the acceptance
criteria's verdicts. Before you answer `complete`, or `flake` where it is
offered, give each criterion in {verification_path} its `verdict`,
`rationale` and `evidence`. A criterion you can show met is `pass`, with at
least one evidence entry: a path and the line quoted, or a command and what
it printed. A criterion you cannot show met is `fail`, with the evidence of
what you found, and it is outstanding work under the bar above. A criterion
marked `owed_after` is `owed` once you have shown what the run can prove of
it, its rationale saying what that was. Commit the file, staged by name. On
either answer the driver checks that every criterion has its verdict: one
without comes back to this session once, and still without one, the run
stops.\
"""

# The actions among those entries, as their own block beside TEST_OWED_BLOCK:
# an action due before the test phase is a precondition the operator sets up
# for it, not a criterion worded wrong (SonosController slice 002's A1, "Put
# the Garage at the first or last track of its queue, stopped", sent the
# consult hunting for a reword). The consult reads whether each holds and
# strikes none: the wrap-up strikes one a criterion records met (AIWF-244).
TEST_PRECONDITION_BLOCK = """\
Operator preconditions for the test phase. The test phase that follows
this consult runs on what these live actions ask the operator to set up,
and nothing reads the close-out report before it:

{rows}

For each, read whether it holds now — through its check where the row
names one, otherwise as its body says — reading only: what the action asks
is the operator's to do, never yours. Where it holds, say what you read in
a `note` on the entry and leave it; strike none, since the wrap-up strikes
it once a criterion records it met. Where it does not hold, answer `bail`
with the question: the action is the operator's.\
"""

# The loop-tail sweep's report, as it rides the completion-consult and
# test-phase dispatches. Same contract as _gate_line's green claim: stated
# only about the exact commits it ran on (the driver re-sweeps whenever a
# swept HEAD moves, so the report a dispatch carries always describes the
# tree that dispatch sees).
SWEEP_BLOCK = """\
Deterministic fact from the driver — the loop-tail gate sweep: `kc project
lint` + `build` + `test`, run per component so every red is visible, on
exactly these commits:

{rows}

{stance}\
"""

SWEEP_STANCE_CONSULT_GREEN = """\
{every_row} is GREEN: those commands pass on the merged tree — an
established input to your judgment, not something to re-derive or re-run.
A `nothing ran` row found nothing to run for its verb and proves nothing
about it.\
"""

SWEEP_STANCE_CONSULT_RED = """\
One principle, no special cases: a branch whose gates are red is not
pushed — and the test phase, which runs next, is where this slice is
pushed. A RED row above is therefore outstanding work on this consult's
table: append a phase that fixes it, or answer `bail` with the question.
Either is acceptable; what `complete` asserts is that the tree is pushable
exactly as it stands. A test older than this slice, which no phase names, is
no exception.\
"""

# Appended to the completion consult's sweep block, and `flake` offered, when
# every RED row is a `test` row and none is in a suite the test-fixer placed
# in the slice (AIWF-141, AIWF-294): PilotApp slice 027's consult diagnosed a
# test race and appended P9 for it — two writer and review rounds and a
# second sweep, 72 minutes, for what the test-fixer is for.
SWEEP_FLAKE_ROUTE = """\
A RED test row whose red is a flake or a test race — the tests' own timing,
order or shared state, not the product — owes no phase. Where every RED row
is one, answer `flake`: the driver hands each to the test-fixer, which
measures the red before it edits. A red it places before the slice it makes
deterministic, and the driver sweeps again and goes on as after `complete`;
one it cannot settle there, or cannot place, becomes a card request in the
close-out report. A red it places in this slice's work comes back to a fresh
consult as a red that owes a phase, its measurement under the row. A red the
product causes is no flake, however intermittent: it owes a phase.

A red that begins at a phase of this slice — tests that passed before it
and fail after it, at any rate — is that phase's bug until a measurement
shows otherwise. A re-run that passed, a pass on its own, a done-record or a
close-out entry that met the failure before: none of them is that
measurement, and a record or an entry a phase of this slice wrote dates
where the red began. The measurement is the failing tests' red rate before
the phase against after it — their reds counted in the slice folder's gate
logs phase by phase, or the tests run as often on the tree before the phase
as on this one — or a cause the failed run's own files show, those kept
under the row. A `flake`, and a red you put down to load, names that
evidence in your summary, which is also the fixer's brief: name the failing
tests and the race.\
"""

SWEEP_STANCE_TEST_GREEN = """\
{every_row} is GREEN: those suites pass, as an established input — do
not re-run them to confirm it. A `nothing ran` row found nothing to run and
proves nothing. Targeted runs remain yours where they buy a
finding, and the re-validation your procedure doc orders after a rebase
still applies: a rebase produces a tree nothing has run against. One
principle, no special cases: a branch whose gates are red is not pushed —
a red you find after the rebase routes as a finding, without pushing.\
"""

SWEEP_STANCE_TEST_RED = """\
One principle, no special cases: a branch whose gates are red is not
pushed. A RED row above means this tree does not leave the machine as it
stands: route the red as a finding (append the fixing phase — a red gate
is blocking by definition), and push nothing until every gate is green.
The same holds for any red you find after the rebase.\
"""

# The slice review's stances: the sweep it runs after is the gate paragraph
# it reads as fact (AIWF-290). A red that would block the push goes to the
# completion consult before any review, so a red row here is one the
# consult has already routed.
SWEEP_STANCE_REVIEW_GREEN = """\
{every_row} is GREEN: those commands pass on the slice's merged tree —
an established input, so do not re-run them to confirm it. A `nothing ran`
row found nothing to run and proves nothing. Targeted runs remain yours
where they buy a finding.\
"""

SWEEP_STANCE_REVIEW_RED = """\
A RED row above was the completion consult's to route — a fixing phase, a
flake or the operator's question — and is not a finding of yours. Every
other row stands as fact: a GREEN row passes on the slice's merged tree,
and needs no re-run to confirm it.\
"""

# The green stances' subject — which rows the GREEN claim covers. A row a
# ruling covers is not green (an accepted row ran red), so with any the
# claim narrows.
SWEEP_EVERY_ROW = "Every row that ran"
SWEEP_EVERY_UNRULED_ROW = "Every row that ran and no ruling covers"
SWEEP_EVERY_UNMARKED_ROW = ("Every row that ran, but those a ruling covers or "
                            "marked an unsettled flake,")

# Appended to the stance when a row renders WAIVED or accepted, so the
# consult and the test phase read those rows as rulings, not reds.
SWEEP_RULINGS_NOTE = """\
A WAIVED or accepted row is the operator's ruling in plan.md's `## Driver
rulings`, not a gate this tree failed: it does not block the push. A waived
test gate's substitute is the evidence the test phase cites for it — the
driver never verified those tests.\
"""

# Appended to the stance when a row is UNRUNNABLE, so the consult and the
# test phase neither read it as a red to fix nor try to add the tool.
SWEEP_UNRUNNABLE_NOTE = """\
An UNRUNNABLE row did not run: its statement calls a `cexec` tool container
this environment does not run. That gate is unverified, not red, and adding
the tool (a `.kubecoder/config.yaml` line and `kc env restart`, which ends
every session here) is the operator's — never this session's.\
"""

# Appended to the stance when a RED row names a container killed while it ran
# (AIWF-259), so the consult and the test phase read it as the environment's —
# no test result, so neither a phase's work nor a flake — and leave the memory
# to the operator. PilotApp slice 066's frontend row read `RED (reproduced)`
# when the modern-app tool container had died at its 8Gi limit.
SWEEP_KILLED_NOTE = """\
A RED row that names a container — `<name> OOMKilled at <limit>`, `<tool>
tool container lost mid-run` — is no test failure: a service the suite used
was killed for memory, or the tool container it ran in was lost while it
ran, so that run has no test result. It is neither a phase's work nor a
flake, and the driver did not re-run it: the same tree meets the same
memory limit. More memory for the container (`resources.limits.memory` on
its entry in `.kubecoder/config.yaml`, then `kc env restart`, which ends
every session here) is the operator's — never this session's.\
"""

# Appended to the red stance when a RED row carries its re-run (AIWF-94), so
# the consult and the test phase read the mark as information, never as a
# reason to drop the row, and know where the failure cause was kept.
SWEEP_RERUN_NOTE = """\
The driver re-ran each RED test row once: `reproduced` failed again, `flaky:
passed on re-run` passed. A flaky row is still RED and yours to judge — a
flake can be a real bug. Under a RED row are its re-run log and copies of
what each run left (`{results_name}`, Playwright's `{results_dir}/`), taken
before anything else ran: read the failure there.\
"""

# Appended to the stance when a row is a flake the test-fixer could not
# settle (AIWF-141), so the consult and the test phase read it as the noted
# flake it is — the card request is its route — never as a red owing a phase.
SWEEP_FLAKE_NOTE = """\
A RED row marked an unsettled flake ran red on tests the completion consult
judged flaky — their own timing, order or shared state, not the product —
and the test-fixer's round did not make them deterministic. The close-out
entry named beside it asks for its card. It does not block the push: those
tests failing again are that flake, not a finding and not a phase.\
"""

# Appended to the stance when a RED row is in a suite the test-fixer measured
# as the slice's own after a `flake` (AIWF-294), so the consult routes it as
# the product's red it is. PilotApp slice 039's consult ruled a product
# regression a flake, the fixer traced it to the product and handed back
# `issues`, and the red went to a card request that was never filed while
# the branch went out with the bug.
SWEEP_IN_SLICE_NOTE = """\
A RED row with the test-fixer's measurement under it is one the completion
consult judged a flake and the measurement put in this slice's work: its
tests fail on this tree and pass, or fail far less often, on the commit
before the slice. It is the slice's bug, not a flake, and owes a phase as
any red the product causes does; `flake` is no answer for it. The
measurement is that phase's brief.\
"""

SWEEP_STANCE_NONE = """\
Nothing ran — no swept repo carries a kc manifest, or no swept component
defines a lint, build or test statement — so treat the tree's
lint/build/test state as unverified.\
"""

# The test-fixer's dispatch on a sweep row the completion consult answered
# `flake` on (AIWF-141): the driver's own, one round per suite per run. The
# consult's reasoning is no measurement: slice 039's consult ruled a product
# regression "a flake or a test race", and on that brief the fixer edited
# after 13 seconds, raised one spec's waits from 10 to 30 seconds and left
# the commit on the base branch when it handed back `issues`. Its verdict's
# `placed` routes the red (`_settle_flake`, AIWF-294). `{before}` is
# FLAKE_BEFORE_KNOWN or FLAKE_BEFORE_UNKNOWN.
FLAKE_FIX_PROMPT = """\
The loop-tail gate sweep of slice {slice_name} is red on one test suite, and
the completion consult judged the red a flake or a test race in the tests,
not a fault of the product. Its reasoning follows. It is a diagnosis, not a
measurement, and a consult's has been wrong before:

{diagnosis}

The failing command is `{command}`, run in {root} on {base_branch}. What its
runs left, copied before anything else ran:
{evidence}

Measure before you edit: the failing tests on {base_branch} as it stands,
and as often on {before}, in a worktree of your own. The measurement places
the red, and where it places it decides what happens to it:
- Red as often on {before}: the red is older than the slice, and making
  those tests deterministic is yours. Fix the race, the order dependence or
  the shared state in the tests, their fixtures or their helpers, without
  weakening what they assert. Repeat the failing tests until the fix holds,
  then run `{command}` once. A fix the product's code would need is not
  mechanical: hand it back with `issues`.
- Red only on {base_branch}, or far more often there: the red is this
  slice's bug. Edit nothing, and hand it back with `issues`, naming the
  tests, the two rates and the commits. A fresh completion consult is handed
  your measurement and appends a phase for it.
- A measurement you cannot make (tests that will not run in the worktree)
  places nothing: hand it back with `issues` or `blocked`, saying why.

Commit on {base_branch} in {root}, the branch the sweep ran on, staged by
name, and only once the fix holds; never branch, never push. The driver
sweeps again on your commit. A red you hand back unsettled leaves nothing
committed. One you placed before the slice, or could not place, goes into
the slice's close-out report as a card request, and the run goes on without
it.

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write your verdict to {verdict_path} as JSON, with your debrief as its
`debrief`:
  {{"outcome": "clean" | "issues" | "blocked",
    "placed": "before_slice" | "in_slice" | "unplaced",
    "summary": "<what you measured, and what you fixed and committed, or why not>",
    "commits": [{{"repo": "{root}",
                 "sha": "<the full sha of each commit you made, oldest first>"}}],
    "debrief": "<your debrief>"}}
`clean` only with your fix committed. `placed` is where your measurement put
the red: `before_slice`, `in_slice`, or `unplaced` where you could not
measure. `commits` is `[]` where you committed nothing; the doc phase
credits you with these commits and no other.
"""

# FLAKE_FIX_PROMPT's `placed` values; anything else, or none, reads as
# `unplaced`, today's card (`_settle_flake`).
FLAKE_PLACEMENTS = ("before_slice", "in_slice", "unplaced")

# FLAKE_FIX_PROMPT's `{before}`: the commit the base branch stood at before
# the slice's first phase landed in the row's repo (`_slice_starts`), or,
# with no landing on record there, how to find it.
FLAKE_BEFORE_KNOWN = ("`{sha}`, where {base_branch} stood before this "
                      "slice's first phase merged there")
FLAKE_BEFORE_UNKNOWN = ("the commit {base_branch} stood at before this "
                        "slice's first phase merged there, which no landing "
                        "on record names: find it in `git log`")

TEST_PHASE_PROMPT = """\
The phases of slice {slice_name} are all merged on {base_branch}. Run the
slice's test phase: read {test_plan_doc} and execute it for this slice — the
procedure, the gate semantics, and how findings route all live in that doc,
not in this prompt.

Deterministic facts from the driver:
- The driver holds the devlock. Under that hold, pushing and rolling dev for
  this slice's verification is pre-authorized — do not ask for permission.
{prd_line}
- The slice folder is {slice_dir}; the plan is {plan_path}. Check off
  {verification_path} as you verify (verdict + evidence per item).
- {close_out_line}
{starts_line}{hold_block}{push_line}{rulings_block}
{sweep_block}

Findings route through a generation bar, stated for this pass:

{generation_bar}

A finding that clears the bar becomes a new phase appended to the plan
(`### P<id> — <title>` + `Target:` line); report `findings` so the loop
re-enters. A finding that does not clear it goes in the close-out report. A
clean pass reports `clean`. Commit what you write (specs files staged
by name), then write your verdict to {verdict_path}.
"""

DOC_PHASE_PROMPT = """\
The phases of slice {slice_name} are merged and the test phase is complete.
Run the slice's doc phase: read {doc_plan_doc} and execute it for this slice
— the procedure lives in that doc, not in this prompt.

Deterministic facts from the driver:
- The slice's shipped work is on disk, one file per repo, a section per
  merged phase and one per commit a phase's `Review:` ledger lists outside
  its Target — `git diff --stat` at the top of each, then that phase's or
  that commit's own diff — and, closing the file, a section for the
  slice's own commits after its phases: each commit the completion
  consult, a test-agent round or a sweep flake's test-fixer reported
  making, a rebase's and a fix's among them, headed by the commit and its
  maker. The files carry exactly what this slice merged and committed:
  nothing another slice or session put on the base branch meanwhile,
  nothing under the spec repo's `slices/` tree, and never your own doc
  commits. Write
  docs from that diff with the whole shipped behavior in view; read its
  hunks by path from the file (`grep -n`, `sed -n`) rather than re-running
  `git diff` — a diff past the tool's output limit round-trips through a
  persisted-output file and back, and this file already is that. Every
  line inside a `kind: Secret`'s `data:` or `stringData:` is a
  `[Secret <name>: N data lines]` stub there: a doc needs no more of it,
  so never read it back from git or the files themselves.
{diff_rows}
- The plan is {plan_path}, digested below: the rulings and every phase's
  done-record, which is all the doc steering the plan holds. Open the plan
  only for what the digest points at (an attachment a record names) — never
  read it whole. slice.md is not your input: the diff and the rulings are
  the steering.
- The slice folder is {slice_dir}.
- {close_out_line}
{starts_line}- Work on branch {branch}, which is checked out in {root} — the one repo
  that branch exists in. A doc edit in another code repo this slice touched
  (a diff row above names it, and does not say the driver pushes no doc
  edit there) is committed on the base branch checked out there,
  never on a new branch; the driver pushes it after the landing.
  Never push — any repo, any branch. After your hand-back the driver gates
  the components changed since the last sweep —
  `kc project lint` + `build` + `test` (a red comes back to this session) —
  rebase-merges the branch onto {base_branch} and pushes; the dev roll that
  push triggers is left to land on its own.
- A doc edit in the spec repo, {spec_root}, is checked with the plugin's
  spec check over the files you changed there and no others: other runs'
  files and this run's own record share that tree.
  `python3 {spec_check} --base {spec_base} {spec_root} --paths <each file you changed there>`

Run the doc gates the doc names yourself, commit, then write
your verdict to {verdict_path}.
"""

# The header, after its repo, of the section that closes each doc diff file
# (`_write_doc_diffs`): a block per commit the slice's own rounds reported
# after its phases (AIWF-285).
OWN_COMMITS_HEADER = ("after the phases: the slice's own commits, each "
                      "credited by the sha its maker reported")

# A doc diff row's clause for a repo whose phases name `Never print:` paths
# (`_doc_never_print`): held out of the file, stat and hunks alike.
DOC_HELD_OUT = (" — held out of it, because plan.md marks them never to "
                "print: {paths}. A doc needs nothing of their content, so "
                "never print them from git or the tree")

DOC_GATE_NUDGE_PROMPT = """\
The driver's gate is red after your doc-phase commits:
`kc project lint` + `build` + `test` over the components changed since the
last sweep, output in {gate_log}. The gate is fail-fast, so the log ends at
the first failing command — there may be more behind it. Fix what broke on
branch {branch}
without weakening any gate — mechanical suite breakage may go to the
`dev:test-fixer` sub-agent — commit, and do not push. Do not start other work.
This is doc-gate fix round {round} of {cap}: a gate still red after round
{cap} stops the run.
"""

# The test and doc phases' `{starts_line}`: each repo's commit before the
# slice (`_slice_starts`), which a test-fixer the phase's session dispatches
# measures a red against (test-fixer.md rule 4); empty where no phase
# landed with a range on record. `{rows}` is STARTS_ROW per repo.
STARTS_LINE = """\
- Before this slice, the repos it landed in stood at:
{rows}
  A `dev:test-fixer` you dispatch on a red is given its repo's commit: it
  measures the red against that commit before it edits anything.
"""
STARTS_ROW = "  - {root}: `{sha}`"

HOLD_BLOCK = """\
- The plan holds these repos — pushing them is not part of this phase, and
  the driver's push check reports them held rather than asking you for them:
{rows}
  Everything else this slice committed is yours to push, per your procedure
  doc.
"""

# The test phase's `{push_line}` where the project pushes (`_push_on`): the
# push check its report meets (`_assert_pushed`), which runs when the round
# appended no phase, and its cap (PUSH_NUDGE_CAP). Empty where the project
# never pushes: no check runs there.
PUSH_CHECK_LINE = """\
- When you report and have appended no phase, the driver checks that every
  repo this slice committed to has its base branch on origin. A repo that
  does not is nudged back to this session, at most {cap} times; still
  unpushed after the last nudge, the run stops.
"""

WRAP_UP_PROMPT = """\
Slice {slice_name} is built: its phases are merged and tested, and what
is left of the run is its landing. Work through what the slice's close-out
report gives the wrap-up.

Deterministic facts from the driver:
- {close_out_line}
  The other verbs the wrap-up uses, with their arguments:
{close_out_verbs}
- What waits for you, as `worklist` prints it now:
{worklist}
- The repositories this slice touched, the branch your commits go on in
  each, and what you check a fix with there. A repository that is not in
  this list is not yours to change:
{repo_rows}
- The spec repo is {spec_root}. What you commit there — the report's store,
  a fold into another slice{spec_prose} — goes on the branch that is checked
  out, staged by name: other sessions share that tree.
{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
{verification_line}- Never push — any repo, any branch. After your hand-back the driver gates
  what you committed and lands it with the doc phase, or leaves all of it
  out.

Write your verdict to {verdict_path}.
"""

# Where the project runs a test phase, the wrap-up's dispatch names what it
# recorded: the evidence that strikes an action whose purpose a criterion
# records met (wrap-up.md § Vetting what comes to the operator; AIWF-244).
WRAP_UP_VERIFICATION_LINE = """\
- The test phase recorded a verdict and its evidence for each acceptance
  criterion in {verification_path}.
"""

# The held repos as the wrap-up's dispatch names them — the rows HOLD_BLOCK
# carries, not its words: those tell the test phase that everything else is
# its to push, and the wrap-up pushes nothing.
WRAP_UP_HOLD_BLOCK = """\
- The plan holds these repos (`## Push holds`): they are not yours to
  change, and the driver cut no branch in them:
{rows}
"""

# The event a soft failure of the wrap-up enters. Its Consequence opens with
# "none", so the tool labels it closed and it sits in the record — never on
# the wrap-up's own work list, whose entries the close-out document then
# brings the operator as not reached.
WRAP_UP_LEFT_OUT_HEADLINE = "The wrap-up was left out of the landing: {reason}"
WRAP_UP_LEFT_OUT_CONSEQUENCE = (
    "none in this run — what the table gave the wrap-up comes to the operator "
    "in the close-out, said as not reached")
# The same event where the wrap-up left commits on its branches:
# it asks to land them, and Agree is a `fix now` the fixes pass makes — the
# commits cherry-picked onto its branch, gated once over them, landed, and
# what the wrap-up wrote to the store brought back. Its Consequence does not
# open with "none": the event comes to the operator (close_out's
# LANDING_ROUTE, on its `left_out` record).
WRAP_UP_LANDING_PROPOSAL = (
    "fix now: land the wrap-up's branches — {branches} — gated once over them")
WRAP_UP_LANDING_CONSEQUENCE = (
    "the wrap-up's fixes stay on branches nobody merges, off the slice's bases, "
    "until they land; what the table gave it comes to you said as reached, not "
    "landed")
WRAP_UP_LANDING_BODY = (
    "Agree lands them in the run's fixes pass: each branch's commits picked "
    "onto a branch of the pass's own, gated once over them with whatever else "
    "was ruled `fix now`, landed and pushed, and what the wrap-up wrote to the "
    "close-out store brought back — over no ruling of yours. A commit that "
    "does not pick cleanly makes this a card request instead.")

# The wrap-up's second dispatch, the fixes pass (`run_loop.py fixes`):
# the first dispatch's facts, with an opening of its own. Every
# entry was ruled `fix now`, so nothing is labelled, vetted or left; the
# record is the driver's, written once the fixes landed.
FIXES_PROMPT = """\
Slice {slice_name} is built and its close-out answered. This is the fixes
pass, the wrap-up's second dispatch (§ The fixes pass): every entry below
was ruled `fix now`, and the ruling decided what to change. Make each fix.

Deterministic facts from the driver:
- {close_out_line}
  The verbs the fixes pass uses, with their arguments:
{close_out_verbs}
- What was ruled `fix now`, as `worklist --fixes` prints it now, the ruled
  change with each:
{worklist}
- The repositories this slice touched, the branch your commits go on in
  each, and what you check a fix with there. A repository that is not in
  this list is not yours to change:
{repo_rows}
- The spec repo is {spec_root}. A fix there — a decision record, a page —
  and the report's store go on the branch that is checked out, staged by
  name: other sessions share that tree.
{hold_block}- The plan is {plan_path}; the slice folder is {slice_dir}.
- Strike nothing, and never push — any repo, any branch. After your
  hand-back the driver gates what you committed once over the stack, then
  lands it and records each fix with its commit as the upstream holds it,
  or lands none of it and asks a card for every entry.

Write your verdict to {verdict_path}: `fixed`, the entries you committed a
fix for, and `cards`, those you took back.
"""

# The close-out continuation's steps on its own work item's tile (D2):
# state.json's CLOSE_OUT_STEPS, never the run's `progress` — the close-out's
# own step, which the continuation's session publishes (`progress
# --close-out`), and the fixes pass's, whose clock runs while the close-out's
# stands paused for FIXES_PAUSE.
CLOSE_OUT_STEPS = "close_out_progress"
CLOSE_OUT_STEP = pilot_progress.step_code("close-out")
CLOSE_OUT_LABEL = "Close-out"
FIXES_PAUSE = "fixes"
FIXES_STEP = pilot_progress.step_code("fixes")
# Why a step's clock stands paused through the session-limit sleep
# (`_wait_out_session_limit`), which a resume lifts as well.
USAGE_HALT = "usage halt"
FIXES_LABEL = "Fixes"
# The value of a stage session's `progress` call (this loop's `--close-out`,
# plan_loop's `--ground`) that lists its step and starts it in one call: two
# publications, the step `pending`, then begun. Pilot counts a step as
# listed ahead only where it stood on the list pending when a later call
# began it, so the pending one has to reach Pilot first, as its own send;
# no wait between them is needed.
PROGRESS_START = "start"

# The test-phase dispatch's prd line: fixed, unless plan.md's `## Driver
# rulings` authorize prd for named targets.
PRD_LINE = """\
  Pushing is this phase's, production included, wherever the project's
  deploy path is a push. Running a promotion pipeline is operator-gated —
  assume one wherever the project has more than one stage, unless its
  deploy-operations doc says the stages are separate environments with
  nothing promoted between them; nothing here runs it.\
"""
PRD_RULINGS_LINE = """\
  Pushing is this phase's, production included, wherever the project's
  deploy path is a push. Running a promotion pipeline is operator-gated —
  assume one wherever the project has more than one stage, unless its
  deploy-operations doc says the stages are separate environments with
  nothing promoted between them — except for these targets, which plan.md's
  `## Driver rulings` authorize: running their promotion pipeline is part
  of this test phase:
{rows}\
"""

RULINGS_BLOCK = """\
- plan.md's `## Driver rulings` waive the driver's test gate for these
  targets — the substitute named is the evidence to cite for each, and
  where it needs a push, that push is this phase's:
{rows}
"""

PUSH_NUDGE_PROMPT = """\
The test phase is not done: work this slice committed is not on origin —

{repos}

This is push nudge {nudge} of {cap}: work still unpushed after the last one
stops the run. A reviewed-but-unpushed commit never reaches the deploy it
was meant for.
Push what is owed, in whatever order these repos need,
per your procedure doc's push step — wait for the CI build it names, and redo
any live check the push invalidates. Do not start other work. A commit this
makes — a rebase's, a fix's — goes into `commits` in your verdict file,
{verdict_path}, as well.
"""

# The verdict check's one nudge (`_assert_verdicts`), to the session whose
# answer goes on to the push and the doc phase: the test agent's, or the
# completion consult's where the project runs no test phase.
VERDICTS_NUDGE_PROMPT = """\
These acceptance criteria in {verification_path} have no verdict the driver
accepts:

{gaps}

A criterion's `verdict` is `pass` or `fail`, with a `rationale` and at least
one `evidence` entry, or `owed` for a criterion marked `owed_after`, with a
`rationale`. Record the verdict your work shows for each, and commit the
file, staged by name. Do not start other work. This is the one nudge: a
criterion still without its verdict after it stops the run.
"""

# The completion consult's prompt, the one consult the run dispatches. Its
# session works on the base branches, so the commits it reports in `commits`
# are the only ones the doc diff credits it with.
CONSULT_PROMPT = """\
You are the workflow consult for slice {slice_name}. The run loop hit a
decision point it does not decide itself.

Situation: {situation}
Slice folder: {slice_dir} (state.json holds the run history)
{close_out_line} Out-of-scope findings and sub-bar leftovers go there as
entries; `list` before you write, add if in doubt.

Investigate as needed — read the material below, the plan, git log/diff.
{material}

Choose exactly one action:
{actions}

Before you hand back, add a debrief: a few lines, in your own words, on how
you feel this went for you.

Write {verdict_path} as JSON, with your debrief as its `debrief`:
  {{"outcome": "<action>", "summary": "<your reasoning, 1-5 sentences>",
    "why": "<one line>",
    "commits": [{{"repo": "<the repo's path>", "sha": "<its full sha>"}}],
    "debrief": "<your debrief>"}}
`commits` lists every commit this session made, in any repo, oldest first —
`[]` where you made none. The doc phase credits you with these commits and
no other: other sessions commit to the same trees, and nothing else tells
yours from theirs.
`why` is the line the round your ruling starts opens with on Pilot's
progress list — a fix round, the phases you appended, a sweep run again after
your commit: what of the situation that round must still settle, in at most
120 characters. Leave it out where your ruling starts no round.
Optionally write a longer write-up next to it as {consult_md_name}.
"""

PLAN_DOC_NUDGE_PROMPT = """\
Your session's edit left the plan doc unparseable for the driver. Fix the
plan doc now — {plan_path} — and commit the fix (specs repo, staged by
name). Do not start other work. The problems:

{problems}

The rules: phases are `### P<id> — <title>` headings (id [A-Za-z0-9]+,
unique; every other heading level is fine, but `###` is reserved for
phases); every unfinished phase opens with a `Target:` line naming a
`kc project list` component, a sibling repo path or `github:<owner>/<repo>`;
done-records go under the phase's own heading without new `###`s; only the
driver writes `✅ DONE` stamps.
"""

VERDICT_NUDGE_PROMPT = """\
Your session ended without writing a valid verdict file. Do not start new
work: if any of your work is uncommitted, commit it, then write your verdict
now to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}{outcomes}).
"""

LOST_WAIT_PROMPT = """\
Your session ended while it was waiting on background work — a sub-agent or
a backgrounded command — and that work's report was lost with the process:
the harness reports the task stopped with no completion record. The task ran
to its end or near it, and its transcript is saved. Recover its result rather
than guessing at it: resume the sub-agent with SendMessage and ask for its
report, read a command's output file, check the tree for what already landed;
re-dispatch only what cannot be recovered. None of that is new work. Then
finish from where you were — complete the phase, commit, and write your
verdict to {verdict_path} as JSON ({{"outcome": "...", "summary": "..."}}{outcomes}).
"""

COMMIT_NUDGE_PROMPT = """\
Your session ended leaving uncommitted changes in the working tree. Commit
the work that belongs to this phase now (stage deliberately; drop anything
that should not be kept). Do not start new work.
"""

REATTACH_PROMPT = """\
Your session was interrupted mid-run (the driver process died — host
restart, quota stop, or similar). The interruption came from outside and
is not an outcome of your work: what your transcript and the working tree
already hold stands — carry on from it, and never report `blocked` for
having been stopped. The working tree is exactly as you left it. Reassess
where you were (git status, git log, the plan), finish your work, commit
it, then write your verdict to {verdict_path}.
"""


# ---------------------------------------------------------------------------
# Target resolution — the `Target:` line names where a phase lands, from
# which the driver roots its git operations and picks the gate.
# ---------------------------------------------------------------------------

class ResolvedTarget:
    def __init__(self, name: str, kind: str, git_root: Path,
                 gate_argv: list[str] | None, gate_cwd: Path,
                 manifest_gate: bool = False):
        self.name = name
        # What the Target names, not where it lives: "project" is a `kc
        # project list` component, gated on its own — the invoking repo's, or
        # a sibling repo's (git_root says which); "sibling" is a whole repo,
        # named by its path.
        self.kind = kind            # "project" | "sibling"
        self.git_root = git_root    # the repo: its base, merges, pushes
        self._gate_argv = gate_argv
        # A whole repo's gate is its manifest's, looked for whenever the
        # gate is read (`gate_argv`), not fixed when the Target resolved.
        self.manifest_gate = manifest_gate
        self.gate_cwd = gate_cwd
        # The working tree the phase's branch is checked out in — the repo's
        # own, except for a shared repo's phase, which works in a linked
        # worktree of its own (`RunLoop._ensure_worktree`).
        self.work_root = git_root

    @property
    def gate_argv(self) -> list[str] | None:
        """The gate's command, None for no deterministic gate. A whole repo
        (`manifest_gate`) gates through kc from its root when the phase's
        tree carries a manifest — read now, in `gate_cwd`, so a phase that
        bootstraps the repo's `.kubecoder/project.yaml` is gated by the
        manifest it wrote: the Target resolves at phase start, before the
        writer has written anything (AIWF-77)."""
        if not self.manifest_gate:
            return self._gate_argv
        return (list(REPO_GATE_ARGV)
                if (self.gate_cwd / MANIFEST_REL).is_file() else None)

    def in_worktree(self, path: Path) -> "ResolvedTarget":
        """This target as its phase works it from the linked worktree at
        `path`: everything that reads or changes a working tree, the gate
        among them, runs there; `git_root` stays the shared repo the branch
        merges into."""
        moved = copy.copy(self)
        moved.work_root = moved.gate_cwd = Path(path)
        return moved


# ---------------------------------------------------------------------------
# Tool containers — a manifest's `cexec <tool>` against the pod's sidecars
# (AIWF-24). A Target repo's `kc project` statements run in the sidecars
# *this* environment declares, and a repo planned from another environment
# may call one it lacks: FieldnotesApp slice 001's P6 gated FieldnotesDeploy
# from the AIWorkflow environment, which has no `aac-tools`, and the
# code-writer spent ten minutes before it handed back `blocked` — on a fix
# (a config.yaml line and `kc env restart`) that ends the very session that
# would resume the run. So it is the operator's, asked before any dispatch.
# ---------------------------------------------------------------------------

# A `cexec <tool>` call in a manifest line. The tool name starts with a
# letter or digit, so a flag (`cexec --help`) is never read as one.
CEXEC_CALL_RE = re.compile(r"\bcexec\s+([A-Za-z0-9][A-Za-z0-9_.-]*)")
# The token before a `cexec` that makes it a guarded probe, not a call the
# statement needs: `! cexec <tool> true || …` and `if cexec <tool> …; then`
# are a manifest asking whether the tool is there, and fine without it. A
# YAML-quoted statement leaves the quote on the token (`'!`); it is stripped.
# The `cexec <tool>` after `||` in a statement that opened with
# `! cexec <tool>` runs only when the tool is there, so it is guarded too;
# another tool after the `||` is not.
CEXEC_GUARDS = ("!", "if", "elif")
# Where a statement on a manifest line ends, and a `! cexec` guard's reach.
STATEMENT_END_RE = re.compile(r";|&&")
# A `- use: <tool>` item of the environment config's `tools:` list.
TOOL_USE_RE = re.compile(r"(?:-\s*)?use:\s*[\"']?([A-Za-z0-9][A-Za-z0-9_.-]*)")
# What cexec prints when the sidecar it is asked for does not exist — the
# line a gate log carries when a statement met a missing tool mid-run.
CEXEC_MISSING_RE = re.compile(r'cexec: tool "([^"]+)" is not available')
# What cexec prints when its connection to a tool container drops while the
# command runs in it (KubeCoder's worker/internal/cexec/cexec.go) — the one
# sign a gate log carries of a tool container that died mid-run, since `kc env
# describe` keeps no last termination for a tool container (AIWF-259).
CEXEC_LOST_RE = re.compile(r"cexec: the connection to the (\S+) tool container "
                           r"was lost while the command was running")
# The line `kc project <verb>` ends on: it prints a status line and the last
# few lines per statement, and keeps the whole run in a file it names here.
KC_FULL_OUTPUT_RE = re.compile(r"^full output: (/\S+)\s*$", re.M)
# How much of that file a gate log takes, in bytes: one longer is inlined as
# its head and its tail (`_inline_kc_full_output`).
FULL_OUTPUT_HEAD = 256 * 1024
FULL_OUTPUT_TAIL = 1024 * 1024

MANIFEST_REL = Path(".kubecoder") / "project.yaml"
ENV_CONFIG_REL = Path(".kubecoder") / "config.yaml"
RUN_RELAUNCH = "relaunch with --resume once the environment runs them"


class MissingTool:
    """A tool a manifest calls and the pod does not run: who calls it (the
    manifests, repo-relative), and whether the host environment's config
    already declares it — then only the restart is owed."""

    def __init__(self, tool: str, callers: list[str], declared: bool):
        self.tool = tool
        self.callers = callers
        self.declared = declared


def manifest_tools(text: str) -> set[str]:
    """The tools a `.kubecoder/project.yaml` calls through `cexec`, from its
    text. A line scan, never a YAML parse: the plugin does not read a
    manifest's structure (only kc does), and a `cexec <tool>` token is a
    call wherever it sits in a statement. Comment lines are skipped, and so
    is a guarded call (CEXEC_GUARDS)."""
    tools: set[str] = set()
    for line in text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        for statement in STATEMENT_END_RE.split(line):
            probed: set[str] = set()
            for match in CEXEC_CALL_RE.finditer(statement):
                tool = match.group(1)
                before = statement[:match.start()].split()
                token = before[-1] if before else ""
                prev = token.lstrip(";&|('\"")
                if prev == "!":
                    probed.add(tool)
                elif prev not in CEXEC_GUARDS and not (
                        token.endswith("||") and tool in probed):
                    tools.add(tool)
    return tools


def declared_tools(text: str) -> set[str]:
    """The tools an environment's `.kubecoder/config.yaml` declares — its
    `tools:` list's `- use: <tool>` items, by the same kind of line scan:
    comments skipped, the list ending at the next top-level key."""
    declared: set[str] = set()
    in_tools = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            in_tools = stripped.split("#")[0].strip() == "tools:"
            continue
        match = TOOL_USE_RE.match(stripped) if in_tools else None
        if match:
            declared.add(match.group(1))
    return declared


def _read_text(path: Path) -> str:
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return ""


ENV_DESCRIBE_ARGV = ["kc", "env", "describe", "--output=json"]


def _env_list(key: str) -> list:
    """`kc env describe --output=json`'s top-level `key` list — what the pod
    was composed with. ValueError with the cause when kc does not answer
    that."""
    cmd = " ".join(ENV_DESCRIBE_ARGV)
    try:
        result = subprocess.run(ENV_DESCRIBE_ARGV, capture_output=True,
                                text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"`{cmd}` did not run: {e}") from None
    if result.returncode != 0:
        raise ValueError(f"`{cmd}` failed (rc={result.returncode}): "
                         f"{(result.stderr or result.stdout).strip()[:200]}")
    try:
        data = json.loads(result.stdout)
    except ValueError as e:
        raise ValueError(f"`{cmd}` emitted invalid JSON: {e}") from None
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ValueError(f"`{cmd}` carries no `{key}` list")
    return items


def _env_described(key: str) -> set[str]:
    """The `name`s of `kc env describe`'s top-level `key` list
    (`_env_list`). ValueError with the cause when kc does not answer that —
    the caller passes its check with a warning, since a check never holds a
    loop up on its own bookkeeping."""
    return {i["name"] for i in _env_list(key)
            if isinstance(i, dict) and isinstance(i.get("name"), str)}


def shared_repo_dirs() -> set[Path]:
    """The checkouts kc marks `shared` — `kc env describe`'s `repos`, each
    `{url, dir, shared, ref}`, resolved by `dir`. A shared repo is one clone
    mounted into every environment of the project: whatever branch it is on
    is every session's, in every environment, so a phase never branches it
    in place (`RunLoop._ensure_worktree`). ValueError with the cause when kc
    does not answer that; unlike the tool and service checks the caller
    cannot go on without the answer, and bails."""
    return {Path(r["dir"]).resolve() for r in _env_list("repos")
            if isinstance(r, dict) and r.get("shared") is True
            and isinstance(r.get("dir"), str) and r["dir"]}


def declared_repo_dirs() -> dict[Path, str]:
    """Every checkout `.kubecoder/config.yaml` declares — `kc env
    describe`'s `repos`, resolved `dir` → `url` ("" when kc gives none).
    That list is the file as it stands now, not as the pod was composed: a
    repo added while the environment runs is listed before the pod has
    cloned it, which is how `not_cloned_message` tells such a Target from a
    wrong path. ValueError with the cause when kc does not answer that."""
    return {Path(r["dir"]).resolve():
            (r["url"] if isinstance(r.get("url"), str) else "")
            for r in _env_list("repos")
            if isinstance(r, dict) and isinstance(r.get("dir"), str)
            and r["dir"]}


class TargetNotCloned(ValueError):
    """A repo-path Target `.kubecoder/config.yaml` declares and the pod has
    not cloned (`not_cloned_message`). The plan is fine; the environment is
    a clone short, which the plan's author cannot fix and a nudge cannot
    either — `_load_plan` stops on it at once. A ValueError, so every
    caller that reports an unresolvable Target reports this one too, in its
    own words."""


def not_cloned_message(target: str, path: Path) -> str | None:
    """Why the repo a Target names at `path` is missing, when the reason is
    that the pod has not cloned it yet: a repo added to config.yaml while
    the environment runs is cloned at the next pod start, and until then
    the Target read as a wrong path — preflight passed, and the run loop
    nudged a session to fix a plan that was fine, then asked the operator.

    None when `path` is a checkout, when kc does not answer (the caller's
    own message stands, as before this existed), or when config.yaml does
    not declare it (then the path is the plan's to fix). Asked only for a
    Target that missed, so a Target on disk never waits on kc."""
    if (path / ".git").exists():
        return None
    try:
        declared = declared_repo_dirs()
    except ValueError:
        return None
    where = path.resolve()
    if where not in declared:
        return None
    url = declared[where] or "<its url>"
    return (f"Target `{target}` is declared but not cloned: "
            f"`.kubecoder/config.yaml` lists {url} at {where}, and the "
            "environment has not checked it out (a repo added while the pod "
            "runs is cloned at its next start). Restart the environment "
            f"(`kc env restart`) or clone it (`git clone {url} {where}`), "
            f"then run `kc project setup` in {where}")


def overwritten_paths(output: str) -> list[str]:
    """The paths a refused `git merge` names as standing in its way — local
    changes, staged or not, or untracked files it would overwrite: the
    indented lines under git's "… would be overwritten by merge:" (a tab
    before each, or two spaces from the ort strategy's own refusal)."""
    paths: list[str] = []
    taking = False
    for line in output.splitlines():
        if "would be overwritten by merge" in line:
            taking = True
            continue
        if taking and line[:1] in ("\t", " ") and line.strip():
            paths.append(line.strip())
            continue
        taking = False
    return list(dict.fromkeys(paths))


# Where a shared repo's phase works: `<root>/<repo name>/<NNN>-P<id>`, a
# linked worktree on its phase branch. Per environment, beside the scratch
# clones (whose sync walks them by their mark, so it never takes one of these
# for a clone), and on /work, so the cexec sidecars see it and a restart
# keeps it.
WORKTREE_ROOT = github_target.SCRATCH_ROOT / "worktrees"
# Attempts at a shared repo's merge (`RunLoop._merge_shared`): each sweep of
# another writer's edit in the way, or wait out a concurrent git's
# index.lock, costs one.
MERGE_ATTEMPTS = 5
# The wait before a merge retried over another git process's index.lock.
INDEX_LOCK_WAIT = 2


def running_tools() -> set[str]:
    """The tool containers this pod runs: `kc env describe`'s `sections`,
    one per sidecar, `name` the tool (`_env_described`)."""
    return _env_described("sections")


def missing_tools(roots: Sequence[Path], host_root: Path,
                  running: set[str]) -> list[MissingTool]:
    """Every tool the manifests of `roots` call (`manifest_tools`) that is
    not in `running`, with the manifests that call it and whether the host
    environment's config (`host_root`'s, the invoking repo's) declares it.
    A root without a manifest calls nothing."""
    callers: dict[str, list[str]] = {}
    for root in roots:
        root = Path(root)
        rel = f"{root.name}/{MANIFEST_REL}"
        for tool in sorted(manifest_tools(_read_text(root / MANIFEST_REL))
                           - running):
            if rel not in callers.setdefault(tool, []):
                callers[tool].append(rel)
    declared = declared_tools(_read_text(Path(host_root) / ENV_CONFIG_REL))
    return [MissingTool(tool, callers[tool], tool in declared)
            for tool in sorted(callers)]


def missing_tools_details(missing: list[MissingTool], host_root: Path,
                          relaunch: str = RUN_RELAUNCH) -> str:
    """The bail's `details`: one line per tool with what fixes it, then why
    the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    lines = ["the run needs tool containers this environment does not run:"]
    for m in missing:
        fix = (f"declared in {config} but not running in this pod (it "
               "predates that commit) — `kc env restart` applies it"
               if m.declared else
               f"add `- use: {m.tool}` under `tools:` in {config}, then "
               "`kc env restart`")
        lines.append(f"- {m.tool} — called by {', '.join(m.callers)}; {fix}")
    lines.append("The restart ends every session in the environment, so this "
                 f"is the operator's; {relaunch}. To run without them "
                 "instead, waive the repo's gates in plan.md's `## Driver "
                 "rulings` (`gate`, and `accept` for lint and build).")
    return "\n".join(lines)


def tools_waived(root: Path,
                 rulings: list[tuple[Ruling, ResolvedTarget]]) -> bool:
    """Whether plan.md's `## Driver rulings` waive every sweep verb for all
    of the repo at `root` — a gate ruling (test) and accept rulings for lint
    and for build covering each component kc lists, a repo-level ruling
    counting for every component. Then nothing the run must pass needs the
    repo's tools. The repo is the unit, not the component: the scan reads a
    manifest file, not a component's statements, and the loop-tail sweep
    runs every component of a repo the run touched anyway. A repo kc cannot
    list is held to its tools."""
    if RunLoop._covering(rulings, root, None) is None:
        return False
    try:
        components = load_project_dirs(Path(root))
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
        running = running_tools()
    except ValueError as e:
        log(f"warning: tool check skipped — {e}")
        return None
    held = [root for root in held
            if not (missing_tools([root], host_root, running)
                    and tools_waived(root, rulings))]
    missing = missing_tools(held, host_root, running)
    return (missing_tools_details(missing, host_root, relaunch)
            if missing else None)


def _log_from(log_path: Path, start: int = 0) -> str | None:
    """A gate log's text from byte `start` on, None where it cannot be
    read."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            return f.read().decode(errors="replace")
    except OSError:
        return None


def unavailable_tool(log_path: Path, start: int = 0) -> str | None:
    """The tool a gate log says cexec could not find (CEXEC_MISSING_RE),
    reading from byte `start` on — a log shared by several commands is read
    from where this one began."""
    match = CEXEC_MISSING_RE.search(_log_from(log_path, start) or "")
    return match.group(1) if match else None


def lost_tool(log_path: Path, start: int = 0) -> str | None:
    """The tool container a gate log says cexec lost its connection to while
    the command ran (CEXEC_LOST_RE, AIWF-259), reading from byte `start` on
    as `unavailable_tool` does."""
    match = CEXEC_LOST_RE.search(_log_from(log_path, start) or "")
    return match.group(1) if match else None


def kc_full_output(log_path: Path, start: int = 0) -> str | None:
    """The file kc's last `full output:` line in a gate log names
    (KC_FULL_OUTPUT_RE), reading from byte `start` on — the pointer of the
    command that began there, never one an earlier command printed. The
    last, because kc's pointer closes its output and a statement's own
    lines above it may quote another kc run's."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            text = f.read().decode(errors="replace")
    except OSError:
        return None
    matches = KC_FULL_OUTPUT_RE.findall(text)
    return matches[-1] if matches else None


def _byte_size(n: int) -> str:
    """A byte count as the cut line gives it — `256 KiB`, `1 MiB`, else in
    bytes."""
    for unit, size in (("MiB", 1024 * 1024), ("KiB", 1024)):
        if n >= size and n % size == 0:
            return f"{n // size} {unit}"
    return f"{n} bytes"


def _full_output_text(path: Path) -> str:
    """kc's full output as a gate log takes it: verbatim up to
    FULL_OUTPUT_HEAD + FULL_OUTPUT_TAIL bytes, else its first
    FULL_OUTPUT_HEAD bytes, a line saying how many were cut, and its last
    FULL_OUTPUT_TAIL — which end on the output's own last line, a test
    runner's summary. Cut by bytes and decoded with replacement, so a
    character split at a cut is one replacement character. Raises OSError
    as reading the file does."""
    head, tail = FULL_OUTPUT_HEAD, FULL_OUTPUT_TAIL
    size = path.stat().st_size
    if size <= head + tail:
        return path.read_text(errors="replace")
    with open(path, "rb") as f:
        first = f.read(head).decode(errors="replace")
        f.seek(size - tail)
        last = f.read().decode(errors="replace")
    cut = (f"=== … {size - head - tail} bytes of kc's full output cut here: "
           f"the first {_byte_size(head)} and the last {_byte_size(tail)} "
           "are kept ===\n")
    return first + ("" if first.endswith("\n") else "\n") + cut + last


def _inline_kc_full_output(log_file, log_path: Path, start: int) -> None:
    """Append the file the command that began at byte `start` points at
    (`kc_full_output`) to its gate log: a blank line, a marker naming it,
    its text (`_full_output_text`) — verbatim, or its head and tail when it
    is long (AIWF-131: slice 030's backend gate logs were 35 MB each, nearly
    all of it this file, and a slice folder commits them whole). The cut
    changes no outcome: the inline comes after the command is classified,
    and its last line stays the file's own. No pointer, no block; a file kc
    has rotated out or a restart took is one line saying so, never a
    raise."""
    path = kc_full_output(log_path, start)
    if path is None:
        return
    try:
        text = _full_output_text(Path(path))
    except OSError:
        log_file.write(f"\n=== kc's full output ({path}) is gone — "
                       "not inlined ===\n")
    else:
        log_file.write(f"\n=== kc's full output ({path}) ===\n{text}")
    log_file.flush()


def _last_line(path: Path) -> str:
    """A log's last non-empty line, '' when it has none or cannot be
    read."""
    try:
        lines = [ln for ln in path.read_text().splitlines() if ln.strip()]
    except OSError:
        return ""
    return lines[-1] if lines else ""


def _file_size(path: Path) -> int:
    """Where a gate log ends now — the offset its next command's output
    starts at, for `unavailable_tool` and `kc_full_output`."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _test_counts(log_path: Path, start: int = 0, end: int | None = None,
                 component: str | None = None, repo: str = "?"
                 ) -> list[dict] | None:
    """The tests one `kc project test` counted, read from its own bytes
    `[start, end)` of `log_path` (`labeller_tools.kc_test_counts`, D7):
    `[{"repo", "component", "tests", "passed"}]`, `component` the
    `--project` the command named. None where it counted none — and where
    the reading fails at all: a count never fails the run."""
    try:
        with open(log_path, "rb") as f:
            f.seek(start)
            data = f.read() if end is None else f.read(max(end - start, 0))
        counts = labeller_tools.kc_test_counts(
            data.decode("utf-8", errors="replace"), component)
        return [{"repo": repo, **c} for c in counts] or None
    except Exception:
        return None


def _file_sig(path: Path) -> tuple[int, int, int] | None:
    """A regular file's (mtime_ns, size, inode), None where there is none —
    what the sweep compares across a command to tell a file it wrote from
    one an earlier command left."""
    try:
        st = path.stat()
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def fresh_file(candidates: Sequence[Path],
               before: dict[Path, tuple[int, int, int] | None],
               since_ns: int) -> Path | None:
    """The first of `candidates` the command just run wrote: changed since
    `before` (each one's `_file_sig` taken just before it ran) and modified
    at or after `since_ns`. A file another command left — another
    component's, at a repo root several suites write to — is unchanged, so
    it is never this command's, however recent."""
    for path in candidates:
        sig = _file_sig(path)
        if sig is not None and sig != before.get(path) and sig[0] >= since_ns:
            return path
    return None


def tree_sigs(root: Path) -> dict[str, tuple[int, int, int]]:
    """Every regular file under `root`, by its path relative to it, with
    its `_file_sig`; symlinks are not followed, and a missing directory has
    none."""
    sigs: dict[str, tuple[int, int, int]] = {}
    if not root.is_dir():
        return sigs
    for dirpath, _dirs, names in os.walk(root):
        for name in names:
            path = Path(dirpath) / name
            try:
                st = path.lstat()
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode):
                sigs[str(path.relative_to(root))] = (
                    st.st_mtime_ns, st.st_size, st.st_ino)
    return sigs


def copy_fresh_tree(src: Path, dest: Path,
                    before: dict[str, tuple[int, int, int]], since_ns: int,
                    cap: int) -> tuple[int, int, int, int]:
    """Copy the files under `src` the command just run wrote — changed
    since `before` (its `tree_sigs` taken just before it ran) and modified
    at or after `since_ns`, as `fresh_file` judges one — into `dest`,
    keeping their layout, while the total stays within `cap` bytes: a
    failed test's files first — those under a folder holding a fresh
    TEST_FAILED_MARK — smallest first, then the rest, smallest first, in
    what is left. Returns (copied, over the cap, bytes over the cap,
    failed). A missing or empty `src` copies nothing and creates no
    `dest`.

    `dest` ignores itself (`.gitignore`, `*`), written as it is created:
    the copies are evidence for this run's dispatches, not record, and a
    slice folder's sweep logs are committed with it. A top-level
    `.gitignore` under `src` is never copied over it."""
    fresh = [(sig[1], rel) for rel, sig in tree_sigs(src).items()
             if sig != before.get(rel) and sig[0] >= since_ns
             and rel != ".gitignore"]
    failed_dirs = {Path(rel).parent for _, rel in fresh
                   if Path(rel).name == TEST_FAILED_MARK}
    fresh.sort(key=lambda f: (failed_dirs.isdisjoint(Path(f[1]).parents),
                              f))
    copied = over = over_bytes = failed = total = 0
    for size, rel in fresh:
        if total + size > cap:
            over += 1
            over_bytes += size
            continue
        target = dest / rel
        try:
            if not dest.is_dir():
                dest.mkdir(parents=True)
                (dest / ".gitignore").write_text("*\n")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, target)
        except OSError:
            failed += 1
            continue
        copied += 1
        total += size
    return copied, over, over_bytes, failed


def _ticked(cmds: Sequence[str]) -> str:
    """Gate commands as a dispatch names them: each in backticks, joined
    ", "."""
    return ", ".join(f"`{cmd}`" for cmd in cmds)


# A repeat round's why (pilot_progress): what ended the round before
# unsettled, on the step that opens the round. The words are the role's
# where one ruled — a reviewer's findings, a consult's or the test agent's
# line — and the loop's own where none did.
QUESTION_WHY = "Follows the operator's answer to the question the run stopped on"
ACTION_WHY = "Follows what was pasted back on the action the run stopped on"

# The track a stop with no phase leaves its why for, by the stage it stopped
# in: the slice review, the completion check (its sweeps and consults) or the
# test phase.
BAIL_TRACKS = {"review": "review", "consult": "check", "test": "test"}


def review_why(verdict: dict, funded: Sequence[str] = ()) -> str:
    """The why of the review after the fix phases a review funds: the
    one-line summaries of the findings they are funded for (`funded`), or of
    every finding tagged blocking where it names none, in the review's
    order; else the loop's words for the review's outcome."""
    lines = [str(f.get("summary") or "").strip().rstrip(".")
             for f in verdict.get("findings") or []
             if isinstance(f, dict)
             and (str(f.get("id")) in funded if funded
                  else f.get("impact") == "blocking")]
    lines = [line for line in lines if line]
    if lines:
        return "; ".join(lines)
    return ("The reviewer found critical problems"
            if verdict.get("outcome") == "critical"
            else "The reviewer found blocking issues")


def resume_why(bail: "Bailout") -> str:
    """The why of the round a resume starts after a stop: what was pasted
    back on a run's action, the operator's answer it follows, the time the
    round before ran out of, or the stop's reason."""
    if bail.reason == "run_action":
        return ACTION_WHY
    if bail.question:
        return QUESTION_WHY
    if bail.reason == "timeout":
        return f"The round before ran out of time: {bail.details}"
    return f"Resumed after the run stopped: {bail.reason.replace('_', ' ')}"


# ---------------------------------------------------------------------------
# Services — a Target repo's `.kubecoder/config.yaml` `services:` against the
# pod's (AIWF-38). A repo's suites reach its backing services on localhost,
# and those run only where the environment declares them: Ansible slice
# 036's P14 targeted ElectronicsInventory from the Ansible environment, which
# runs no postgres or s3storage; setup and tests failed on :5432 and :9000,
# and the driver dispatched a fix round that could only hand back `blocked`.
# The fix is the tools' fix — a config.yaml line and `kc env restart`. Before
# any dispatch only the host's own config is held (`services_check` says
# why). A missing service leaves no fixed line in a gate's log, so a red gate
# in another repo is an ordinary red, its fix round told which services the
# repo declares and the pod does not run, to hand back `blocked` when one is
# the cause (`RunLoop._unrun_services_hint`, AIWF-133).
# ---------------------------------------------------------------------------

# An item of the environment config's `services:` list: the bare name
# (`- postgres`, run it and expose nothing). The whole item is the name, so
# a mapping item's key (`- expose: [9000]`) is never read as one; the
# selector form (`- use: s3storage`) is TOOL_USE_RE's.
SERVICE_ITEM_RE = re.compile(
    r"-\s*[\"']?([A-Za-z0-9][A-Za-z0-9_.-]*)[\"']?\s*(?:#.*)?$")


class MissingService:
    """A service a repo's environment config declares and the pod does not
    run: who declares it (the configs, repo-relative), and whether the host
    environment's config already declares it — then only the restart is
    owed."""

    def __init__(self, service: str, callers: list[str], declared: bool):
        self.service = service
        self.callers = callers
        self.declared = declared


def config_services(text: str) -> set[str]:
    """The services an environment's `.kubecoder/config.yaml` declares — its
    `services:` list, a bare `- <name>` item or the selector form's
    `use: <name>` (whose `expose:` is ports, not a service), by the line
    scan `declared_tools` makes: comments skipped, the list ending at the
    next top-level key."""
    services: set[str] = set()
    in_services = False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line[0].isspace() and not stripped.startswith("-"):
            in_services = stripped.split("#")[0].strip() == "services:"
            continue
        if not in_services:
            continue
        match = TOOL_USE_RE.match(stripped) or SERVICE_ITEM_RE.match(stripped)
        if match:
            services.add(match.group(1))
    return services


def running_services() -> set[str]:
    """The services this pod runs: `kc env describe`'s `services`, by
    `name` (`_env_described`). Their `state` is not read — the list is what
    the pod was composed with, and a service that is down is no config fix."""
    return _env_described("services")


def missing_services(roots: Sequence[Path], host_root: Path,
                     running: set[str]) -> list[MissingService]:
    """Every service the environment configs of `roots` declare
    (`config_services`) that is not in `running`, with the configs that
    declare it and whether the host environment's config (`host_root`'s, the
    invoking repo's) does. A root without a config declares nothing; the
    host's own is held like any other, its unrun services a restart owed."""
    callers: dict[str, list[str]] = {}
    for root in roots:
        root = Path(root)
        rel = f"{root.name}/{ENV_CONFIG_REL}"
        for service in sorted(config_services(
                _read_text(root / ENV_CONFIG_REL)) - running):
            if rel not in callers.setdefault(service, []):
                callers[service].append(rel)
    declared = config_services(_read_text(Path(host_root) / ENV_CONFIG_REL))
    return [MissingService(service, callers[service], service in declared)
            for service in sorted(callers)]


def missing_services_details(missing: list[MissingService], host_root: Path,
                             relaunch: str = RUN_RELAUNCH) -> str:
    """The bail's `details`: one line per service with what fixes it, then
    why the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    lines = ["the run needs services this environment does not run:"]
    for m in missing:
        fix = (f"declared in {config} but not running in this pod (it "
               "predates that commit) — `kc env restart` applies it"
               if m.declared else
               f"add `- {m.service}` under `services:` in {config}, then "
               "`kc env restart`")
        lines.append(f"- {m.service} — declared by {', '.join(m.callers)}; "
                     f"{fix}")
    lines.append("The restart ends every session in the environment, so this "
                 f"is the operator's; {relaunch}. To run without them "
                 "instead, waive the repo's gates in plan.md's `## Driver "
                 "rulings` (`gate`, and `accept` for lint and build).")
    return "\n".join(lines)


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
        running = running_services()
    except ValueError as e:
        log(f"warning: service check skipped — {e}")
        return None
    missing = missing_services([host], host_root, running)
    return (missing_services_details(missing, host_root, relaunch)
            if missing else None)


# ---------------------------------------------------------------------------
# A service killed for memory (AIWF-139). A service container the pod runs
# that is OOM-killed mid-suite drops every connection the suite holds, and the
# red it leaves reads in the gate's log like any regression: PilotApp slice
# 036's postgres was OOM-killed at its 512Mi limit during 4 of P2's 5 gate
# runs, and the writer spent 46–96 minutes a round treating the dropped
# connection as a code regression; P4's gate died 4 times of 5 and bailed
# after 77 minutes — seven kills and about 3 hours. No change to the code
# can fix it, only the service's memory limit, which is the operator's. So a
# red gate while one was killed bails at once with the cause named
# (`service_oom_killed`, an operator question) and funds no fix round
# (`RunLoop._oom_check`).
#
# A tool container is killed the same way (AIWF-259): PilotApp slice 066's
# sweep row read `PilotApp/frontend test → RED (reproduced)` when the
# modern-app tool container had died at its 8Gi limit, the test's output
# ending on cexec's lost-connection line. kc keeps no termination for a tool
# container, so that line is its one sign (`lost_tool`), and
# `killed_containers` reads both. The loop-tail sweep's row names the kill and
# skips its re-run; the doc gate and the wrap-up gate bail as the phase gate
# does.
# ---------------------------------------------------------------------------

def oom_killed_services(since: datetime) -> list[dict]:
    """The services `kc env describe`'s `services` say were OOM-killed at or
    after `since`: `{name, memoryLimit, finishedAt}` each, kc's own values,
    `memoryLimit` None where kc names none. A service's `lastTermination`
    outlives the restart that follows the kill, so only a kill whose
    `finishedAt` is not before `since` counts: an older one, an earlier
    gate's, is no cause of this one's red. `since` is taken at the second,
    kc's precision, so a kill in the second the command began counts. An
    entry with no name, no termination, another reason or no time
    `datetime.fromisoformat` reads is skipped; a time without an offset is
    read as UTC, which kc gives it in. ValueError with the cause when kc
    does not answer (`_env_list`): the caller warns and reads it as no kill,
    since a check never holds a loop up on its own bookkeeping."""
    floor = since.astimezone(UTC).replace(microsecond=0)
    kills: list[dict] = []
    for service in _env_list("services"):
        if not isinstance(service, dict):
            continue
        name, term = service.get("name"), service.get("lastTermination")
        if not (isinstance(name, str) and name and isinstance(term, dict)
                and term.get("reason") == "OOMKilled"):
            continue
        finished = term.get("finishedAt")
        try:
            at = datetime.fromisoformat(finished)
        except (TypeError, ValueError):
            continue
        if (at if at.tzinfo else at.replace(tzinfo=UTC)) < floor:
            continue
        limit = service.get("memoryLimit")
        kills.append({"name": name,
                      "memoryLimit": limit if isinstance(limit, str)
                      and limit else None,
                      "finishedAt": finished})
    return kills


def killed_containers(since: datetime, log_path: Path, start: int = 0,
                      warn: Callable[[str], None] | None = None) -> list[dict]:
    """What killed a red command that began at `since`, its output in
    `log_path` from byte `start` on (AIWF-259): the services kc says were
    OOM-killed since (`oom_killed_services`), each `kind: "service"`, then
    the tool container cexec lost its connection to in that output
    (`lost_tool`), `kind: "tool"` — no memory limit nor time, since kc keeps
    no termination for a tool container. kc not answering loses only the
    services: `warn` is given the cause, and the tool is still read from
    the log."""
    try:
        services = oom_killed_services(since)
    except ValueError as e:
        if warn is not None:
            warn(str(e))
        services = []
    kills = [{**k, "kind": "service"} for k in services]
    tool = lost_tool(log_path, start)
    if tool is not None:
        kills.append({"name": tool, "kind": "tool", "memoryLimit": None,
                      "finishedAt": None})
    return kills


def _is_tool(kill: dict) -> bool:
    """Whether a kill is a lost tool container's; one with no `kind` is a
    service's, as every kill was before tool containers were read."""
    return kill.get("kind") == "tool"


def kill_text(kill: dict) -> str:
    """One kill as a sweep row, a history summary and a log line name it:
    `postgres OOMKilled at 512Mi` (`postgres OOMKilled` where kc names no
    limit), `modern-app tool container lost mid-run`."""
    if _is_tool(kill):
        return f"{kill['name']} tool container lost mid-run"
    limit = kill.get("memoryLimit")
    return f"{kill['name']} OOMKilled" + (f" at {limit}" if limit else "")


def killed_label(kills: Sequence[dict]) -> str:
    """A killed sweep row's label: one `RED: `, then each kill's text, `; `
    between them."""
    return "RED: " + "; ".join(kill_text(k) for k in kills)


def _kill_names(kills: Sequence[dict]) -> list[str]:
    """The containers `kills` name, each once, in order."""
    return list(dict.fromkeys(k["name"] for k in kills))


def oom_killed_details(kills: Sequence[dict], ran: str, log_path: Path,
                       host_root: Path) -> str:
    """The `service_oom_killed` bail's details: each kill — a service's
    OOMKill, a tool container lost mid-run — during what — `ran`, a command
    in backticks — with where its output is, then what fixes it, on the
    host's environment config (`host_root`'s: the pod's config is the
    invoking repo's), and why the fix is the operator's."""
    config = Path(host_root) / ENV_CONFIG_REL
    names = _kill_names(kills)
    one = len(names) == 1
    tools = any(_is_tool(k) for k in kills)
    services = any(not _is_tool(k) for k in kills)
    if not tools:
        kind, what = ("a service" if one else "services"), "killed for memory"
    elif not services:
        kind, what = ("a tool container" if one else "tool containers",
                      "lost mid-run")
    else:
        one, kind, what = False, "containers", "killed for memory or lost mid-run"
    lines = [f"the gate went red while {kind} this environment runs "
             f"{'was' if one else 'were'} {what}, during {ran} (output in "
             f"{log_path}):"]
    for k in kills:
        if _is_tool(k):
            lines.append(
                f"- {k['name']} — the `{k['name']}` tool container was lost "
                "mid-run (cexec's connection to it dropped); kc reports no "
                "termination for a tool container, so neither its limit nor "
                "the time is named here, but `kc env describe` names a tool "
                "container that restarted and why")
            continue
        limit = (f"at its {k['memoryLimit']} memory limit"
                 if k.get("memoryLimit") else
                 "at a memory limit kc does not name")
        at = f", at {k['finishedAt']}" if k.get("finishedAt") else ""
        lines.append(f"- {k['name']} — OOMKilled {limit}{at}")
    who = names[0] if one else "<name>"
    limit = next((k["memoryLimit"] for k in reversed(kills)
                  if k.get("memoryLimit")), None) if one else None
    more = f"<more than {limit}>" if limit else "<more>"
    whose, runs = ("its", "runs") if one else ("each one's", "run")
    lead = " and ".join(
        part for part, present in (
            ("A service killed mid-run drops every connection the suite "
             "holds", services),
            (("a" if services else "A") + " tool container lost mid-run "
             "ends every command running in it", tools)) if present)
    under = ("under `services:`" if not tools else
             "under `tools:`" if not services else
             "under `services:` for a service and `tools:` for a tool "
             "container")
    lines.append(
        f"{lead}, which reads in the log like a regression, but no change to "
        "the code can fix it, so the run spends no fix round on it. Give "
        f"{_join(names)} more memory: `resources: {{limits: {{memory: "
        f"{more}}}}}` on {whose} `- use: {who}` entry {under} in "
        f"{config} (a bare `- {who}` entry becomes `- use: {who}` with that "
        "block; `limits.memory` is required), then `kc env restart`. The "
        "restart ends every session in the environment, so this is the "
        f"operator's; relaunch with --resume once {_join(names)} {runs} "
        "with the memory, and the gate runs again.")
    return "\n".join(lines)


def oom_killed_ask(names: Sequence[str], details: str) -> dict:
    """The `action` ask of a `service_oom_killed` bail: give the containers
    `names` — services, tool containers — more memory; the services killed
    for memory, where the bail names none."""
    who = _join(list(names)) if names else "the services killed for memory"
    return {"kind": "action", "headline": f"Give {who} more memory",
            "body": _prose((details or "").splitlines()) or "(no details)",
            "check": "each service or tool container named runs under a "
                     "memory limit above the one it was killed at (`kc env "
                     "describe`)"}


def oom_killed_bailout(phase_id: str | None, kills: Sequence[dict], ran: str,
                       log_path: Path, host_root: Path) -> Bailout:
    """The `service_oom_killed` stop — an operator question, its details
    `oom_killed_details`, its ask naming the containers. The doc gate and
    the wrap-up's gates raise it with no phase (AIWF-259)."""
    details = oom_killed_details(kills, ran, log_path, host_root)
    return Bailout("service_oom_killed", phase=phase_id, question=True,
                   details=details,
                   asks=[oom_killed_ask(_kill_names(kills), details)])


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

class RunLoop:
    def __init__(self, slice_dir: Path, resume: bool, verbose: bool = False,
                 step: str | None = None, spec_push: bool = False):
        self.slice_dir = slice_dir.resolve()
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
        self.repo_root = _git_toplevel()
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
        # phase id → the merge base `_merge_base` last answered for it, so a
        # move between two reads is logged; this run's alone, never state.
        self._merge_bases: dict[str, str] = {}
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
        push point — the push check after the test phase, the driver's own
        push without one, and the doc landing's in each repo — rather than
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
                        "check, the driver's own push or the doc landing; "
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
            record = push_spec(root, refused=refused,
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
        self.state["updated_at"] = _now_iso()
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
        `P<id>_merge-base` for its run on the merge base, else the row's
        role."""
        self._run_records().add("gates", stem, {**row, "log": str(log_path)})

    def _record_exit(self, code: int, extra: dict | None = None) -> None:
        """The run's exit code, on disk — written last, after bailout.json,
        whatever the exit. A detached driver's code reaches nobody else.
        Added to state.json as the run last saved it rather than to memory:
        what the run never saved, a resume must not find either (an
        interrupted resume's cleared `in_flight` is the reattach it still
        owes). Nothing is written for a fresh run refused before it wrote a
        state.json — that would make the next attempt a --resume — and
        nothing here may mask the exit. `extra` goes in the record beside
        the code: the fixes pass's `pass`, which `wait` reads its end lines
        by."""
        if not self._owns_state:
            return
        state = _read_json(self.state_path)
        if state is None:
            return
        at = _now_iso()
        # The time the run then stands stopped — a hand-back's wait on the
        # operator above all — is no time of the step it stopped in: its
        # open stretch is banked here, and a resume's clock runs on from it.
        # A fixes pass banks its own step alone: the close-out's clock is
        # the session's, and runs again from the pass's end.
        fixes = (extra or {}).get("pass") == "fixes"
        for held in (state, self.state):
            with contextlib.suppress(Exception):
                if isinstance(held.get("progress"), list):
                    held["progress"] = pilot_progress.bank(held["progress"],
                                                           at)
            with contextlib.suppress(Exception):
                if fixes and isinstance(held.get(CLOSE_OUT_STEPS), list):
                    held[CLOSE_OUT_STEPS] = fixes_ended(
                        fixes_unrun(held[CLOSE_OUT_STEPS], at), at)
        state["exit"] = self.state["exit"] = {"code": code, "ts": at,
                                              **(extra or {})}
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
        one, its `kind`, its consult's `site` or its slice review's
        `cycle_round`. A row no agent produced
        has a null model and effort. `plugin_version` is this process's."""
        dispatch = dispatch or {}
        row = {
            "ts": _now_iso(), "phase": phase, "role": role, "round": round_,
            "outcome": outcome, "summary": summary, "session": session,
            "transcript": transcript, "duration_s": duration_s,
            "started_at": started_at or dispatch.get("started_at"),
            "plugin_version": self._plugin_version,
            "model": dispatch.get("model"), "effort": dispatch.get("effort"),
            **{key: dispatch[key] for key in ("site", "kind", "cycle_round")
               if dispatch.get(key)},
            **(extra or {}),
        }
        self.state["history"].append(row)
        self._save_state()
        return row

    @staticmethod
    def _round_facts(role: str, kind: str | None = None,
                     site: str | None = None,
                     record: dict | None = None,
                     cycle: int | None = None) -> dict:
        """What a dispatched round's history row and in-flight record say of
        its dispatch: `started_at` (None until its first session starts),
        the `model` and `effort` MODELS gives the role, and its `kind`,
        `site` or `cycle_round` where it has one. A reattached round's
        `record` — the in-flight record the interrupted round left — wins
        for every one it holds: the round began, and was dispatched,
        there."""
        model, effort = MODELS[role]
        facts = {"started_at": None, "model": model, "effort": effort}
        facts.update({k: v for k, v in (("kind", kind), ("site", site),
                                        ("cycle_round", cycle)) if v})
        for key in ("started_at", "model", "effort", "kind", "site",
                    "cycle_round"):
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
                    dirs = shared_repo_dirs()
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
        that died (`_drop_fixer_reattach`) — go its `git diff HEAD` as a
        patch `git apply` takes (an external diff driver, textconv and
        colour held off) and copies of its untracked files, which stay in
        the tree: `reset --hard` leaves them, and so does
        this. The folder ignores itself, as `doc_phase/` does: the patch is
        git's raw answer, Secret data and all. The record in `set_aside`
        reaches the phase's next code-writer (`set_aside_line`). A save
        that fails stops the resume before anything is reset."""
        if not self._worktree_dirty(root):
            return
        fixer = (self._dead_fixer[1] if self._dead_fixer
                 and self._dead_fixer[0] == phase_id else None)
        k = ps["executor_rounds"] if fixer is None else fixer
        out = self.slice_dir / "phases" / f"P{phase_id}" / "set-aside"
        pathspec = self._bookkeeping_pathspec(root)
        spec = ["--", *pathspec] if pathspec else []
        try:
            out.mkdir(parents=True, exist_ok=True)
            (out / ".gitignore").write_text("*\n")
            stem = first = f"r{k}" if fixer is None else f"fixer-r{k}"
            n = 1
            while ((out / f"{stem}.patch").exists()
                   or (out / f"{stem}-untracked").exists()):
                n += 1
                stem = f"{first}-{n}"
            patch = out / f"{stem}.patch"
            self.git("diff", "--binary", "--no-ext-diff", "--no-textconv",
                     "--no-color", f"--output={patch}", "HEAD", *spec,
                     root=root)
            files = [f for f in self.git_raw(
                "ls-files", "--others", "--exclude-standard", "-z", *spec,
                root=root).split("\0") if f]
            untracked = out / f"{stem}-untracked" if files else None
            for rel in files:
                src, dst = Path(root) / rel, untracked / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir() and not src.is_symlink():
                    shutil.copytree(src, dst, symlinks=True)   # a nested repo
                else:
                    shutil.copy2(src, dst, follow_symlinks=False)
        except (Bailout, OSError) as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            raise Bailout(
                "protocol_failure", phase=phase_id,
                details="the resume could not set the dead round's "
                        f"uncommitted work in {root} aside under {out} "
                        f"({why}) — nothing was reset, and the work is still "
                        "in the tree") from None
        self.log(f"[P{phase_id}] the dead round's uncommitted work set aside "
                 f"before the reset: {patch}"
                 + (f"; {len(files)} untracked file(s) copied to {untracked} "
                    "(still in the tree)" if files else ""))
        ps.setdefault("set_aside", []).append({
            "round": k, "patch": str(patch),
            "untracked": str(untracked) if untracked else None,
            "files": len(files),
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

        Nothing else in a run fetches: the driver branches off the LOCAL base
        branch and ff-merges back into it, so a repo cloned days ago keeps
        whatever `origin/<base>` came with the clone, and an agent reading
        that ref reads the day of the clone. One run's executor called a
        sibling-repo commit that had been on `origin/main` for a day "absent
        from origin" and raised a Blocker over it. Refs only: the one local
        branch a run moves to its origin is a fresh phase's base — fast-
        forwarded where it has no commits of its own, rebased onto origin or
        merged with it where it has diverged and the run pushes it
        (`_sync_base`, `_take_origin`) — save where the doc phase's landing
        rebases onto it (`_land_doc_branch`, `_rebase_doc_sibling`)."""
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
        if holder is None:
            was = self.git("rev-parse", f"refs/heads/{base}", root=root)
            rc, out = self._git_attempt("update-ref", f"refs/heads/{base}",
                                        tip, was, root=root)
        elif holder.resolve() == Path(root).resolve():
            rc, out = self._git_attempt("merge", "--ff-only", tip, root=root)
        else:
            rc, out = 1, f"checked out in {holder}"
        if rc:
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
        {how, base, own, behind}, which every code-writer dispatch of the
        phase carries (ORIGIN_TAKEN_LINE), and `migrations` where the
        slice's work there added some, whose check the phase's gate then
        owes — or None where the base is left.

        The base's own commits are the slice's earlier phases, unpushed
        until the test phase, and origin moving under them used to wait for
        that phase's push to be rejected: PilotApp slice 036 diverged at P3,
        its migrations from P1 and P5 reused revision ids origin's had, and
        its test phase rebased for 18 minutes over conflicts in 15 or more
        files; slice 031 diverged at P5, and its test phase's rebase took
        29. Taken here instead, each phase is cut from origin as it stands,
        and the test phase's rebase, the backstop, has less to do.

        A repo of this environment's own is rebased onto origin in place,
        the base checked out and its tree clean — a rewrite of commits
        nothing outside the run has read; the landed ranges of the phases
        merged before keep their shas, which the rewrite leaves readable. A
        shared repo's base is merged with origin in the shared checkout,
        never rebased (the settled rule for a shared tree), and git's
        refusal over another writer's uncommitted file is left as the
        fast-forward's is, never swept. Left with a log line, never a bail,
        and the phase cut from the base as it stands: the spec repo, which
        the run pushes after each commit and never rebases or merges; a
        project that never pushes, and a repo the plan holds — the slice's
        commits stay local by ruling there, so there is no push for origin
        to reject; a base checked out anywhere but `root`, a dirty tree, a
        rebase or merge already under way there, and the driver's own
        rebase or merge where git does not finish it, which is aborted:
        conflicts are the test phase's to resolve."""
        def left(why: str) -> None:
            self.log(f"[P{phase_id}] {base} and origin/{base} have diverged "
                     f"in {root.name} ({own} commit(s) local, {behind} on "
                     f"origin) — not moved: {why}")

        if self._is_spec_root(root):
            left("the run never rebases or merges the spec repo — it pushes "
                 "it after each commit, and a push it could not make is "
                 "state.json's spec_unpushed")
            return None
        if not self.cfg.push:
            left("the project does not push")
            return None
        held = self._held_roots().get(str(root))
        if held is not None:
            left(f"the plan holds its push ({held})")
            return None
        holder = next((Path(entry.get("worktree", ""))
                       for entry in self._worktrees(root)
                       if entry.get("branch") == f"refs/heads/{base}"), None)
        if holder is None or holder.resolve() != Path(root).resolve():
            left(f"{base} is checked out "
                 + (f"in {holder}" if holder is not None else "nowhere"))
            return None
        shared = self._works_in_worktree(root)
        if not shared and self._worktree_dirty(root):
            left(f"the tree in {root} is dirty")
            return None
        # One already under way there is someone else's, and the abort
        # below must only ever be this one's.
        if self._merge_under_way(root):
            left(f"a rebase or merge is under way in {root}")
            return None
        was = self.git("rev-parse", f"refs/heads/{base}", root=root)
        if shared:
            verb, how = "merge", "merged"
            rc, out = self._git_attempt(
                "merge", "-m", f"slice {self.slice_num}: merge origin/{base} "
                f"at P{phase_id}'s start", tip, root=root)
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
            left(f"git's {verb} did not finish, and the tree stands as it "
                 f"did ({reason})")
            return None
        now = self.git("rev-parse", f"refs/heads/{base}", root=root)
        self.log(f"[P{phase_id}] {base} and origin/{base} had diverged in "
                 f"{root.name} ({own} commit(s) local, {behind} on origin) — "
                 + (f"origin/{base} merged into {base}" if shared
                    else f"{base} rebased onto origin/{base}")
                 + f", {was[:12]} → {now[:12]}")
        record = {"how": how, "base": base, "own": int(own),
                  "behind": int(behind)}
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

    def _slice_migrations(self, root: Path) -> list[str]:
        """The files under `.aiworkflowrc`'s `migrations.paths` the slice's
        merged phases added in `root` (AIWF-140), read from their landed
        ranges — the run's own record of its work there, whose shas a
        rebase at a phase start leaves readable. Empty for a repo other
        than the invoking one, and where the project names no check."""
        if Path(root).resolve() != Path(self.repo_root).resolve() \
                or not self.cfg.migration_paths \
                or not self.cfg.migration_check:
            return []
        found: list[str] = []
        for _, landed in self._landed()[0]:
            if Path(landed["root"]).resolve() != Path(root).resolve():
                continue
            for name in self.git(
                    "diff", "--name-only", "--no-renames", "--diff-filter=A",
                    f"{landed['base']}..{landed['head']}", "--",
                    *glob_pathspecs(self.cfg.migration_paths),
                    root=root, check=False).splitlines():
                if name.strip() and name.strip() not in found:
                    found.append(name.strip())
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
        not — the branch check records it there."""
        return [(Path(key), base)
                for key, base in sorted(self.state["bases"].items())
                if not self._is_spec_root(Path(key))]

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
        """The held repos as the test phase's dispatch carries them. The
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
        unresolvable target is an error, as for a push hold. A `proceed`
        ruling names a slice review, not a target, and is in neither list
        (`_proceed_ruling` reads it)."""
        rulings, errors = parse_rulings(text)
        resolved: list[tuple[Ruling, ResolvedTarget]] = []
        for ruling in rulings:
            if ruling.kind == "proceed":
                continue
            try:
                resolved.append((ruling, self._resolve_target(ruling.target)))
            except ValueError as e:
                errors.append(f"driver ruling `{ruling.key}`: {e}")
        return resolved, errors

    def _current_rulings(self) -> list[tuple[Ruling, ResolvedTarget]]:
        """The rulings as the plan stands right now. Unresolvable entries
        drop out here and come back as plan structure errors from
        `_load_plan`."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return []
        return self._rulings(text)[0]

    def _proceed_ruling(self, review: int) -> Ruling | None:
        """The `proceed` ruling for slice review `review` as the plan stands
        right now, if any: where that review would ask the operator, the
        slice goes on with its findings recorded instead. Read at every
        point of use, so the answer the run-slice session writes while the
        run sits at the question takes effect on resume — and a ruling
        written before the review ran answers it before it is asked."""
        try:
            text = self.plan_path.read_text()
        except OSError:
            return None
        return next((r for r in parse_rulings(text)[0]
                     if r.kind == "proceed" and r.review == review), None)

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

    def _rulings_block(self) -> str:
        """The gate rulings as the test phase's dispatch carries them: the
        substitute is the evidence it cites, and it is the one to find out
        whether that substitute ran."""
        gates = [r for r, _ in self._current_rulings() if r.kind == "gate"]
        if not gates:
            return ""
        return RULINGS_BLOCK.format(rows="\n".join(
            f"  - {r.target} — substitute: {r.substitute_text} — {r.why}"
            for r in gates))

    def _prd_line(self) -> tuple[str, list[Ruling]]:
        """The test phase's prd line, and the prd rulings it states."""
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
            consequence = ("the test phase was told pushing and rolling prd "
                           f"for {ruling.target} is its own; what it did "
                           "there is in its verdict and verification.json.")
        self._report("Notable events", headline, body,
                      consequence=consequence,
                      provenance=f"witnessed — the driver's {where}, against "
                                 "`plan.md`'s `## Driver rulings`")
        reported.append(ruling.key)
        self._save_state()

    def _base_branch(self, root: Path) -> str:
        """The base branch of a target repo, recorded the first time the loop
        touches that repo (the invoking repo is recorded at init).

        A `phase/` branch is never a base. It is another run's, left checked
        out where that run bailed, and recording it would have this run cut
        its branches from that work and fast-forward its own into it — the
        two slices silently welded together."""
        key = str(root)
        if key not in self.state["bases"]:
            cur = self._current_branch(root)
            if cur.startswith("phase/"):
                raise Bailout(
                    "blocked",
                    details=f"{root} is on {cur}, a phase branch — another "
                            "run's, left there when it bailed; check out its "
                            "base branch there and resume")
            self.state["bases"][key] = cur
            self._save_state()
        return self.state["bases"][key]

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
        branch (`_set_aside`). So is a branch this run did not create — the
        only branches it checks out are its own `phase/<slice>-…`, and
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
                             "uncommitted work — set aside at resume")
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
        self.project_dirs = load_project_dirs(self.repo_root)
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
        phase has not run yet, which is no error and no root. A Target the
        environment declares and has not cloned (TargetNotCloned) is no plan
        error either: it goes in the third list, in the same `phase P<id>:`
        form, for `_load_plan` to stop on."""
        roots: set[str] = set()
        errors = []
        not_cloned = []
        for index, phase in enumerate(phases):
            if phase.done or not phase.target:
                continue
            try:
                roots.add(str(self._resolve_target(
                    phase.target, creates=phase.creates).git_root))
                continue
            except ValueError as e:
                why, missing = str(e), isinstance(e, TargetNotCloned)
            creator, false_claim = creation_claim(phases, index)
            if creator is not None:
                continue
            (not_cloned if missing else errors).append(
                f"phase P{phase.id}: {false_claim or why}")
        return sorted(roots), errors, not_cloned

    def _tool_roots(self) -> list[Path]:
        """The repos whose tools the run needs: each pending phase's Target
        repo, resolved as `_plan_targets` resolves it (a target a phase
        still has to create, or one that does not resolve — a plan problem
        `_load_plan` reports — is skipped), plus the code repos of the run's
        `bases`, which the loop-tail sweep covers (a resume's are on disk).
        A dry run holds no state of its own and reads the run's."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            phases = []
        roots: list[Path] = []
        for phase in phases:
            if phase.done or not phase.target:
                continue
            try:
                roots.append(self._resolve_target(
                    phase.target, creates=phase.creates).git_root)
            except ValueError:
                continue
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
        seen: set[Path] = set()
        argv = ["kc", "project", "setup"]
        for root in [Path(r).resolve() for r in self._tool_roots()]:
            if root in seen or not (root / MANIFEST_REL).is_file():
                continue
            seen.add(root)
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
                # by a consult, the test phase, or the operator; the
                # close-out header reads planned vs appended off this. A
                # split phase is the split step's record instead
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
        (`close_out.touched_repos`), so an entry naming the repo a phase
        still in its rounds targets is not elsewhere."""
        if roots != self.state.get("target_roots"):
            self.state["target_roots"] = roots
            self._save_state()

    # -- the steps Pilot shows (`progress`, pilot_progress) --------------------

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
                        why: str | None = None,
                        after: str | None = None) -> None:
        """The step of `kind` and round `round_` (of phase `phase_id`)
        active, and the one before it done. It stays active until the next
        start, its phase's merge or its stage's end: a bail, an interrupt or
        a halt leaves it as it stood, so a stopped run's active step says
        where it stopped. It carries the time it started, which `wait`'s
        `running` line counts from; a resume restarts that clock.

        A step that opens a round — started for the first time, and not
        right after a step of kind `after` of its phase, inside whose round
        it runs — takes the why waiting for its `track` (`_why_next`), else
        `why`, the caller's own words, and carries it from round 2 on. A step
        inside a round leaves the why waiting for the round after it. A step
        started again — a round dispatched again under its number — takes
        none and keeps the why it has."""
        code = pilot_progress.step_code(kind, round_, phase_id)
        started = _now_iso()
        steps = self.state.get(self._steps_key)
        steps = steps if isinstance(steps, list) else []
        if pilot_progress.taken(steps, code) or (
                after is not None
                and pilot_progress.follows(steps, after, phase_id)):
            why = None
        elif track is not None:
            why = self._take_why(track) or why
        if round_ < 2:
            why = None
        self._progress(
            lambda steps: pilot_progress.start(steps, code, label, started,
                                               why))

    def _why_next(self, track: str, why: str) -> None:
        """`why` as the line the next round of `track` opens with — a
        phase's (`P<id>`), the completion check's (`check`) or the test
        phase's (`test`) — kept in state.json's `why_next` until a step of
        that track first starts (`_progress_start`). Set where a round ends
        unsettled and the loop goes on to another, or stops before it; the
        last one set stands."""
        line = pilot_progress.clip_why(why)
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

    def _progress_done(self) -> None:
        at = _now_iso()
        self._progress(lambda steps: pilot_progress.finish_active(steps, at))

    def _add_conversation(self, sid: str) -> bool:
        """Session `sid` among the active step's conversations — the
        round's, from the moment its session is noted (AIWF-188): the
        writer's, the reviewer's, the test-fixer's inside its gate's code
        step, a consult's, the test phase's, the doc phase's, the wrap-up's.
        Whether the list changed; the caller saves the state, so the next
        `wait` publishes it. The fixes pass's session is its step's, in the
        close-out continuation's list (`_steps_key`)."""
        steps = self.state.get(self._steps_key)
        if not isinstance(steps, list):
            return False
        edited = pilot_progress.add_conversation(steps, None, sid)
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
        return gate_mark_minutes(self.repo_root)

    @contextlib.contextmanager
    def _gate_clock(self, phase_id: str):
        """A gate run of the driver's own inside phase `phase_id`'s code
        round — its gate, the re-gate after a fix, the measurement's re-gate
        and run on the merge base — timed on the round's step (D3): its start
        on disk before it runs, so a `wait` publishing meanwhile counts it as
        it runs, and its seconds added to the round's at its end, the mark
        kept on the step once they pass the repo's `gate_mark_minutes`. A
        gate run under any other step (the merge's re-gate, in the review's)
        is no code round's and is not timed."""
        step = pilot_progress.active_step(self.state.get(self._steps_key))
        code = step.get("code") if step else None
        if not isinstance(code, str) or not code \
                or pilot_progress.split_code(code)[:2] != (phase_id, "code"):
            yield
            return
        began = _now_iso()
        self._progress(lambda steps: pilot_progress.edit_step(
            steps, code, lambda s: pilot_progress.gate_started(s, began)))
        try:
            yield
        finally:
            ended, minutes = _now_iso(), self._gate_mark_minutes()
            self._progress(lambda steps: pilot_progress.edit_step(
                steps, code,
                lambda s: pilot_progress.gate_ended(s, ended, minutes)))

    def _finish_unrun(self, *names: str) -> None:
        """Every step of no phase named one of `names` still pending, done
        unrun, with no duration — a seeded sweep or consult the run went
        past without taking (a consult already answered on the plan as it
        stands, a sweep whose record still describes the tree, a resume into
        the test phase), as an unrun wrap-up is."""
        at = _now_iso()

        def unrun(step: dict) -> bool:
            code = step.get("code")
            return step.get("state") == pilot_progress.PENDING \
                and isinstance(code, str) and bool(code) \
                and pilot_progress.split_code(code)[0] is None \
                and pilot_progress.split_code(code)[1] in names

        def finish(steps: list[dict]) -> list[dict]:
            for code in [s["code"] for s in steps if unrun(s)]:
                steps = pilot_progress.finish_step(steps, code, at)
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
        `last_seen`, where given (`pilot_progress.restart_clock`); a gate
        run it left open ended there too, or dropped with no `last_seen`;
        and a step paused for a session-limit sleep the kill cut short
        running again — the round it paused is dispatched afresh."""
        now = _now_iso()
        minutes = self._gate_mark_minutes()
        steps = pilot_progress.restart_clock(steps, now, last_seen)

        def close_gate(step: dict) -> dict:
            if step.get("gate_started") is None \
                    or step.get("state") == pilot_progress.DONE:
                return step
            if last_seen is not None:
                return pilot_progress.gate_ended(step, last_seen, minutes)
            step.pop("gate_started")
            return step

        steps = [close_gate(dict(s)) if isinstance(s, dict) else s
                 for s in steps]
        return pilot_progress.resume(steps, now, reason=USAGE_HALT)

    @staticmethod
    def _plain_title(phase: Phase) -> str:
        """The phase's title without the driver's `✅ DONE <date>` stamp."""
        stamp = DONE_STAMP_RE.search(phase.title)
        return (phase.title[:stamp.start()] if stamp else phase.title).strip()

    def _seed_progress(self, phases: list[Phase]) -> None:
        """The whole list as far as it is known, where the state has none —
        a fresh run, or a resume of a run started on an older plugin: each
        phase's code step in document order, done where the phase is
        stamped, then the completion check's first gate sweep, the first
        slice review and the first consult, which every run takes
        (AIWF-199), the test phase and the doc phase where the project runs
        them, and the wrap-up, which every run reaches. A resume's closing
        steps follow the stage it stopped in: the sweep, the review and the
        consult are behind a run that took one already or is past them, the
        test phase behind a run in the doc phase, the doc writer behind its
        ladder's later stages, and the wrap-up is where the run is from the
        doc gate on. A list the state holds is kept as it is."""
        if "progress" in self.state:
            return
        steps = []
        for phase in phases:
            steps += pilot_progress.phase_steps(
                phase.id, self._plain_title(phase), phase.done)
        doc_stage = (self.state.get("doc_phase") or {}).get("stage")
        past_check = self.state.get("run_phase") in ("test", "docs")
        for code, label, done in (
                ("sweep", "Gate sweep",
                 past_check or bool(self.state.get("sweep_runs"))),
                ("review", "Slice review",
                 past_check
                 or bool((self.state.get("review") or {}).get("runs"))
                 or self.state.get("run_phase") == "consult"),
                ("consult", "Completion consult",
                 past_check or bool(self.state.get("consult_complete"))
                 or self._completion_consults() > 0)):
            steps.append(pilot_progress.make_step(
                code, label,
                pilot_progress.DONE if done else pilot_progress.PENDING))
        states = {
            "test": (pilot_progress.DONE
                     if self.state.get("run_phase") == "docs"
                     else pilot_progress.PENDING),
            "docs": (pilot_progress.DONE if doc_stage not in (None, "writer")
                     else pilot_progress.PENDING),
            "wrap-up": (pilot_progress.ACTIVE
                        if doc_stage in ("gate", "landing", "siblings")
                        else pilot_progress.DONE if doc_stage == "done"
                        else pilot_progress.PENDING),
        }
        for code, label, runs in (("test", "Test phase", self.cfg.test_phase),
                                  ("docs", "Doc phase", self.cfg.doc_phase),
                                  ("wrap-up", "Wrap-up", True)):
            if runs:
                steps.append(pilot_progress.make_step(code, label,
                                                      states[code]))
        self.state["progress"] = steps
        self._save_state()

    def _seed_progress_from_plan(self) -> None:
        """The seed at the run's start, so the first `wait` after a detached
        start finds the list. A plan that cannot be read or parsed here
        seeds nothing: the first load that parses it (`_sync_progress`)
        does."""
        if "progress" in self.state:
            return
        try:
            phases, errors = parse_plan(self.plan_path.read_text())
        except OSError:
            return
        if not errors:
            self._seed_progress(phases)

    def _sync_progress(self, phases: list[Phase]) -> None:
        """The list against the plan as a load parsed it: seeded if it is
        still absent, the steps of a phase it lacks — one a consult, the
        test phase or the operator appended — put where the run will take
        them, and every step of a phase stamped done done, which covers the
        merge, the reconcile that stamps a merge already landed, and a
        resume."""
        self._seed_progress(phases)
        order = [p.id for p in phases]
        at = _now_iso()

        def sync(steps: list[dict]) -> list[dict]:
            for phase in phases:
                if not pilot_progress.has_phase(steps, phase.id):
                    steps = pilot_progress.insert_phase(
                        steps, phase.id, self._plain_title(phase), order,
                        phase.done)
                if phase.done:
                    steps = pilot_progress.finish_phase(steps, phase.id, at)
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
                    components = load_project_dirs(sibling)
                except Bailout as e:
                    self._siblings_unlisted.append(sibling.name)
                    self.log(f"sibling components: {sibling.name} skipped — "
                             f"{e.details}")
                    continue
                self._siblings_listed.append(sibling.name)
                for name in components:
                    owners.setdefault(name, []).append(sibling)
            self._sibling_owners = owners
        return self._sibling_owners

    def _resolve_target(self, target: str, creates: str | None = None,
                        held: bool = False) -> ResolvedTarget:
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

        `creates` is the caller's phase's own `Creates:` declaration: a phase
        that registers its own target resolves optimistically, because the
        executor registers the component mid-phase and the gate runs after —
        by then the argv below is right. Only `_run_phase` passes it; every
        other caller (push holds, dry run, the plan check) stays strict. The
        optimism is the invoking repo's: a component a phase registers in a
        sibling is declared on that phase (`Target: ../Repo`, `Creates:`),
        and the later phases that target it resolve here once it is
        listed.

        `held` is a `## Push holds` entry's resolution (`_push_holds`, the
        dry run). A run commits to a held repo whether or not a phase
        targets it — a ledger phase's `/work/scratch` clones are targeted by
        none — so a held GitHub clone that exists is the run's own: checked,
        never synced, as `_owns_clone` makes a Target's. Synced, it is
        refused for the commits origin lacks once the run has committed
        there, and the hold becomes a plan structure error. A held clone
        that does not exist yet is cloned, as for a Target."""
        self_created = (creates is not None and creates == target
                        and not is_repo_path(target))
        if target in self.project_dirs or self_created:
            return ResolvedTarget(
                target, "project", self.repo_root,
                ["kc", "project", "test", "--project", target],
                self.repo_root)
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
            root = owners[0]
            return ResolvedTarget(
                target, "project", root,
                ["kc", "project", "test", "--project", target], root)
        if owners:
            raise ValueError(
                f"Target `{target}` is a component of several sibling repos "
                f"({', '.join(r.name for r in owners)}) — write the repo "
                f"path instead (`../{owners[0].name}`)")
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
        `_assert_current` bail every dispatch takes. `role` is the
        resumed session's, so the resume carries the same spawn flags (a
        differing prefix would miss the cache). Each send runs under
        `timeout`, NUDGE_TIMEOUT unless the caller's nudge is real work: the
        doc gate's fix round runs under the doc-writer's own.

        A send the harness swallows for its stopped-task recovery
        (`swallowed_nudge`) never reached the model. Under `retry` the same
        prompt goes in once more — exactly one retry, whatever that one
        comes back with — which is what the commit, push and doc-gate nudges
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
                _, result = run_kc_session(
                    prompt=prompt, cwd=str(cwd), timeout=timeout,
                    resume_session=session_id, extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                )
            except subprocess.TimeoutExpired:
                self.log(f"{label} nudge timed out")
                return None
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
            self._nudge(COMMIT_NUDGE_PROMPT, root, session_id, label, role)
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
               site: str | None = None,
               cycle: int | None = None) -> tuple[dict, str | None]:
        """Run one round; return (verdict, session_id). `_dispatch_rounds`
        does the running — this is the ruling on what came back, and the
        round's one history row. `kind` is a code-writer round's kind
        (`spawn_executor`), `site` a consult's, `cycle` a slice review's
        round over the work it reads (`_slice_review`); each rides the row
        (`_round_facts`).

        A round interrupted after it wrote its verdict is never re-run: the
        file on disk is that round's (every dispatch unlinks it first), so
        `_salvage_reattach` takes it and no session is dispatched at all.

        Every dispatch enters the stops a resume has not reported yet
        (`_report_bailouts`) before anything else: this is the first moment
        the report exists and the stop is known to be over.

        The round over, ruled or bailing, the spec repo is pushed
        (`_push_spec`): what the session committed there goes out with it."""
        with pushing_after(self._push_spec):
            self._report_bailouts()
            shown = display or role
            label = f"[P{phase_id}] [{shown}]" if phase_id else f"[{shown}]"
            record = self._pending_reattach(role, phase_id)
            salvaged = self._salvage_reattach(role, phase_id, verdict_path,
                                              label)
            if salvaged is not None:
                verdict, session_id = salvaged
                returncode, duration_s, nudged, recoveries = 0, 0, False, 0
                facts = self._round_facts(role, kind, site, record, cycle)
                if session_id and self._add_conversation(session_id):
                    self._save_state()
            else:
                (returncode, verdict, session_id, duration_s, nudged,
                 recoveries, facts) = self._dispatch_rounds(
                    role, prompt, cwd, verdict_path, phase_id, round_, agent,
                    shown, label, kind=kind, site=site, cycle=cycle)
            return self._rule_on_round(
                role, verdict, verdict_path, cwd, phase_id, round_, label,
                returncode, session_id, duration_s, nudged, recoveries,
                facts)

    def _dispatch_rounds(self, role: str, prompt: str, cwd: Path,
                         verdict_path: Path, phase_id: str | None,
                         round_: int, agent: str | None, shown: str,
                         label: str, kind: str | None = None,
                         site: str | None = None,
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
        facts = self._round_facts(role, kind, site,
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
            facts["started_at"] = facts["started_at"] or _now_iso()
            self.state["in_flight"] = {
                "phase": phase_id, "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": resume_session,
                **facts,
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
                returncode, result = run_kc_session(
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
                self.state["in_flight"] = None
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
                self.state["in_flight"] = None
                self._record(phase_id, role, round_, "session_limit",
                             notice.replace("\n", " ")[:200], session_id,
                             duration_s,
                             transcript=_transcript_path(cwd, session_id),
                             dispatch=facts)
                # the redispatch is a row of its own, begun when it starts
                facts = dict(facts, started_at=None)
                self._wait_out_session_limit(notice, label)
                continue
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
        self.state["in_flight"] = None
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
        self._reattach = None
        self.log(f"{label} the interrupted round had already written "
                 f"{verdict_path.name} — salvaged, no session dispatched")
        return verdict, r.get("session")

    def _resolve_reattach(self, role: str, phase_id: str | None, prompt: str,
                          verdict_path: Path,
                          label: str) -> tuple[str, str | None]:
        """If this spawn matches the session a crashed run left in flight,
        resume that session with a recovery prompt instead of dispatching
        fresh. Consults never reattach (cheap, and their action vocabulary
        may have changed). The record is spent either way — a crash that
        never heard a session id leaves nothing to resume, and this round is
        the one it belonged to."""
        r = self._pending_reattach(role, phase_id)
        if r is None:
            return prompt, None
        self._reattach = None
        if not r.get("session"):
            return prompt, None
        self.log(f"{label} reattaching to the interrupted session "
                 f"{r['session']}")
        return REATTACH_PROMPT.format(verdict_path=verdict_path), r["session"]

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
                 "(no round spent, no nudge, no consult)")
        # The fallback for a wall Pilot's halt did not prevent, and halt-aware
        # itself: the file is looked for every HALT_POLL seconds, and once it
        # is there the sleep ends and the redispatch's halt point stops the run.
        # The sleep is no time of the step it falls in (AIWF-198): its clock
        # stands paused through it, and runs again however the sleep ends.
        paused_at = _now_iso()
        self._progress(lambda steps: pilot_progress.pause(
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
            resumed_at = _now_iso()
            self._progress(lambda steps: pilot_progress.resume(
                steps, resumed_at, reason=USAGE_HALT))

    def _sleep(self, seconds: float) -> None:
        """The driver's only wall-clock wait, isolated so tests can take it
        out."""
        time.sleep(seconds)

    def _halt_point(self, where: str) -> None:
        """A safe point: nothing is in flight here, so Pilot's halt file,
        if present, stops the run (`Halted`, caught in `_run`). Every
        dispatch, every consult, every iteration of the phase loop and every
        push passes one; the devlock wait and the session-limit sleep look
        for the file as they poll."""
        if halt_requested():
            raise Halted(where)

    def _consult(self, site: str, situation: str, actions: dict[str, str],
                 material: list[Path]) -> tuple[dict, str | None]:
        """Spawn a fresh bare consult session; return its verdict
        (validated) and its session, which the verdict check nudges
        (`_assert_verdicts`). `site` names the decision point in log lines.
        The one consult is the completion check's: its session works on the base
        branches, so its prompt asks it for the commits it made, and the
        round is recorded with them for the doc diff (`_base_dispatch`,
        `_record_commits`) — whatever it answered, a bail included."""
        # Before its number is drawn: a consult never reattaches, so a halt
        # any later would leave a number nothing answered.
        self._halt_point(f"before the consult ({site})")
        n = self.state["consult_seq"] = self.state.get("consult_seq", 0) + 1
        self._save_state()
        verdict_path = self.slice_dir / f"consult_{n}.json"
        prompt = CONSULT_PROMPT.format(
            slice_name=self.slice_name,
            situation=situation,
            slice_dir=self.slice_dir,
            close_out_line=dispatch_line(self.report_path, relabel=True),
            material="\n".join(f"- {p}" for p in material) or "- (state.json only)",
            actions="\n".join(f"- `{a}` — {why}" for a, why in actions.items()),
            verdict_path=verdict_path,
            consult_md_name=f"consult_{n}.md",
        )
        record = self._base_dispatch("consult", n)
        verdict, session = self._spawn(
            "consult", prompt, self.repo_root, verdict_path, None, n,
            display=f"consult: {site}", site=site,
        )
        self._record_commits(record, verdict)
        if verdict.get("outcome") not in actions:
            raise Bailout(
                "protocol_failure", consult=str(verdict_path),
                details=f"consult chose {verdict.get('outcome')!r}, "
                        f"offered {sorted(actions)}",
            )
        if verdict["outcome"] == "bail":
            raise Bailout(
                "consult_bail", consult=str(verdict_path),
                details=verdict.get("summary", ""),
            )
        return verdict, session

    def _base_dispatch(self, role: str, round_: int) -> dict:
        """The record of a round of this run's own that works on the base
        branches — the completion consult's, a test-agent round — in
        `state["base_dispatches"]` as {role, round, commits}, for the doc
        diff's section of the slice's own commits after its phases
        (`_doc_dispatch_commits`). PilotApp slice 066: the completion
        consult's reword on main was in no section, and the doc-writer
        found it by `git log`.

        On disk before the session, so the records keep dispatch order and
        a test-agent round the resume reattaches finds its own by role and
        round; it has no `commits` until the round's verdict is read
        (`_record_commits`), and a reattached round's is taken again from
        the verdict it now hands back. A round that hands back none — an
        interrupted consult, which never reattaches, a timeout — keeps no
        `commits`, and the doc diff says so.

        `commits` is what the round's session reported, never a range over
        the base: PilotApp slice 072's ranges in the shared spec tree took
        in some 3,200 lines other Pilot sessions committed meanwhile and
        credited them to the consult and the test agent, and slice 069's
        test round rebased main under its own range, so its commits were
        left out (AIWF-285)."""
        records = self.state.setdefault("base_dispatches", [])
        rec = next((r for r in records if r.get("role") == role
                    and r.get("round") == round_), None)
        if rec is None:
            rec = {"role": role, "round": round_}
            records.append(rec)
        else:
            rec.pop("commits", None)
        self._save_state()
        return rec

    def _record_commits(self, rec: dict, verdict: dict | None) -> None:
        """`rec`'s `commits`: the verdict's, as it stands — None where it
        carries none. A doc-diff input, never a field the run turns on, so
        no verdict is refused for it, and `_doc_dispatch_commits` makes a
        row of what it cannot read. A round that handed back no verdict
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
        the bare `kc project test` — every component once — only when that
        ran nothing. Root's own statement is what the manifest's author made
        root's gate (KubeCoder's is the uv workspace's one pytest run; bare
        there would also run every component's disjoint suite for a
        Python-only phase); where root declares none (FieldnotesApp, on
        purpose: its CI runner runs both component suites itself), the
        whole repo is the gate instead of an unverified pass. Either way no
        suite runs twice. The second run appends to the same log, and
        `gate_cmd` records the command whose outcome stands, for the
        reviewer's line and the fix round's.

        Every component Target, `root` included, gates every component its
        diff touches as well (AIWF-91 — PilotApp's `Target: frontend` phase
        committed backend code and tests, and its reviewer was told GREEN
        about frontend's suite alone; AIWF-154 — a root phase made a Go
        change under KubeCoder's worker/ and gated green without the
        worker's suite): each `kc project test --project <c>` after the
        Target's own, into the same log, every one run so every red is
        known; one a gate ruling covers is waived, not run. Where root's
        step on a verb fell back to the bare command and that ran, it ran
        every component's already, so a touched component's own of that
        verb is not run again and is recorded `covered` — each verb apart,
        and not where an accept ruling kept the bare lint from running.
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
        entry's `lint`. `Target: root` lints in the same two steps as it
        tests, each step taken on its own verb's outcome. A red lint reds
        the gate, a fix round like a red test; a lint that ran nothing is a
        project with no lint to run, and neither reds the gate, nor makes it
        nothing ran, nor is named uncovered; a clean one never makes green
        a gate whose tests ran nothing. A waived project's lint is waived
        with its test — a gate ruling waives the whole gate. A lint an
        `accept` ruling covers is not run at all (`_lint_accepted`): an
        environment that cannot run a repo's lint gets past the sweep and
        the tool check on accept rulings for lint (Ansible slice 033), and
        without this the phase gate would red, or bail missing_tools, at
        every phase there. It is recorded `accepted` and, like a lint that
        ran nothing, plays no part in the gate's outcome. An accept ruling
        never covers a test here.

        A command an earlier gate of this run — a phase gate, the sweep, the
        doc gate — ran green, or ran nothing, on this tree is not run
        (`_earlier_runner`, AIWF-142), nor a `test` across a change of
        Markdown, or Python comments and formatting, alone (AIWF-223); the
        history row's `reused` maps each such command to its run. Every
        command that ran green or nothing is recorded for a later gate
        (`_note_greens`). A flaky suite green once on that tree is taken as
        green: an accepted risk. The tree the gate began on is `gate_tree`,
        where it was the same when the gate ended.

        `rerun` is the measurement's re-gate of a red (`_measure_red`): the
        red gate's `tree` and `projects`, and its `run` as the narration
        names it. Its kc commands that did not go red stand from
        `gate_greens`, as above; so do its spec check and its migration
        check, which `gate_greens` never records, where they went green in
        that gate on this very tree (`_rerun_green`). So the re-gate runs
        the red commands alone.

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
        self._save_state()
        started = _now_iso()
        log_path = outputs / f"gate_r{n}.log"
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
                  if tree else None)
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
                    else ""))
        t0 = time.monotonic()
        projects: list[dict] = []
        runs: list[tuple[str, str]] = []   # (outcome, tail), command by command
        self._gate_counts = {}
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
                    phase_id, argv, target, log_file, log_path, runner, runs)
                lint, lint_outcome = self._gate_target_verb(
                    phase_id, lint, target, log_file, log_path, runner, runs,
                    accepts=accepts)
                projects.append({"project": target.name,
                                 "cmd": " ".join(argv), "outcome": outcome,
                                 "lint": {"cmd": " ".join(lint),
                                          "outcome": lint_outcome}})
                # the verbs root's step fell back to the bare command on, and
                # it ran: every component's, a touched one's too (AIWF-154)
                bare = ((argv == REPO_GATE_ARGV,
                         lint == REPO_LINT_ARGV and lint_outcome != "accepted")
                        if self._is_root(target) else (False, False))
                for component in touched or ():
                    projects.append(self._gate_touched_component(
                        phase_id, component, target, gates, accepts,
                        log_file, log_path, runner, runs, bare))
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
        # the first red command's tail, else the first command's
        tail = next((t for o, t in runs if o == "red"), runs[0][1])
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
             for cmd, o in gate_entry_cmds(p) if cmd not in reused],
            f"P{phase_id} gate r{n}", work_root=target.work_root,
            ended=ended)
        extra = {"projects": projects}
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
                          accepts: list | None = None
                          ) -> tuple[list[str], str]:
        """The Target's test, or — given `accepts`, the accept rulings on
        lint — the lint beside it (AIWF-105), run into the gate's log, its
        (outcome, tail) appended to `runs`: (the command whose outcome
        stands, that outcome). `Target: root` takes two steps on each verb,
        each on its own outcome — root's own statement, then the bare `kc
        project <verb>`, every component once, only when that ran nothing;
        the second step's run takes the first's place in `runs`, so the
        history row's summary is the standing command's. A lint an accept
        ruling covers is not run (`_lint_accepted`), and stands `accepted`:
        root's own by a ruling on root or the repo, the bare one by any
        ruling in the repo, as `_covering` reads a whole-repo command. The
        lint is never the gate's first command, so it opens under a header
        of its own."""
        lint = accepts is not None
        if lint:
            ruling = self._target_lint_ruling(accepts, target)
            if ruling is not None:
                self._lint_accepted(phase_id, argv, ruling, log_file)
                return argv, "accepted"
            log_file.write(f"\n=== `{' '.join(argv)}` from {target.gate_cwd} "
                           "===\n")
        runs.append(self._gate_cmd_outcome(phase_id, argv, target, log_file,
                                           log_path, replay))
        if runs[-1][0] != "nothing_ran" or not self._is_root(target):
            return argv, runs[-1][0]
        whole, noun, gate = ((REPO_LINT_ARGV, "lint", "the gate lints") if lint
                             else (REPO_GATE_ARGV, "tests", "the gate is"))
        if lint and (ruling := self._covering(accepts, target.git_root,
                                              None)) is not None:
            self._lint_accepted(phase_id, whole, ruling, log_file)
            return list(whole), "accepted"
        self.log(f"[P{phase_id}] `{' '.join(argv)}` ran nothing — root "
                 f"declares no {noun}, so {gate} the whole repo: "
                 f"`{' '.join(whole)}`")
        log_file.write(f"\n=== `{' '.join(argv)}` ran nothing (exit 3) — "
                       f"{gate} the whole repo: `{' '.join(whole)}` ===\n")
        log_file.flush()
        runs[-1] = self._gate_cmd_outcome(phase_id, whole, target, log_file,
                                          log_path, replay)
        return list(whole), runs[-1][0]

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
                        tree: str, reused: dict[str, str],
                        rerun: dict | None = None) -> Callable:
        """`_gate_cmd_outcome`'s replay: a command an earlier green of this
        run stands for on `tree` (`_earlier_green`, AIWF-142) — or, at the
        measurement's re-gate, one that did not go red in the gate it
        re-runs (`rerun`, `_rerun_green`) — is not run; the log and the
        narration say whose green it takes, `reused` maps the command to
        that run, and its exit code is the one that run's outcome reads as.
        Any other runs as ever."""
        def run(argv: list[str], log_file) -> int:
            found = (self._earlier_green(target.git_root, argv, tree,
                                         work_root=target.work_root)
                     or self._rerun_green(argv, tree, rerun))
            if found is None:
                return self._gate_exec(argv, target.gate_cwd, log_file)
            cmd = " ".join(argv)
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
        (`rerun`: its `tree`, `projects` and `run`) where `gate_greens` has
        nothing: the spec check or the migration check, which it never
        records, green in that gate on this very tree — the re-gate runs the
        red commands alone. A kc command stands from `gate_greens` or not at
        all. None where nothing stands."""
        if not rerun or not tree or rerun.get("tree") != tree \
                or gate_cmd_key(argv) is not None:
            return None
        cmd = " ".join(argv)
        for entry in rerun.get("projects") or ():
            if not isinstance(entry, dict):
                continue
            ran = (" ".join(migration_check_argv(entry.get("cmd") or ""))
                   if entry.get("project") == MIGRATION_CHECK_NAME
                   else entry.get("cmd"))
            if ran == cmd and entry.get("outcome") == "green":
                return {"outcome": "green", "run": rerun["run"],
                        "log": rerun.get("log"), "why": "on the same tree"}
        return None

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
        components = load_project_dirs(target.gate_cwd)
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

    def _gate_touched_component(self, phase_id: str, component: str,
                                target: ResolvedTarget, gates: list,
                                accepts: list, log_file, log_path: Path,
                                replay: Callable | None, runs: list,
                                bare: tuple[bool, bool] = (False, False)
                                ) -> dict:
        """One component the phase's diff touches, gated as the Target is —
        `kc project test --project <c>`, then the lint beside it (AIWF-105),
        from the Target's tree, into the same log, each under a header, each
        run's (outcome, tail) appended to `runs` — or, where a gate ruling
        covers it, both waived unrun as `_phase_gate` waives a Target; a
        lint an accept ruling covers alone is not run (`_lint_accepted`).
        A verb `bare` marks — the test's, the lint's — is one `Target:
        root`'s step fell back to the bare command on, which ran every
        component's: not run again, said under its header, and recorded
        `covered` (AIWF-154). Its `gate_projects` entry either way. `replay`
        is `_gate_cmd_outcome`'s."""
        argv, lint = component_gate_argv(component), component_lint_argv(component)
        cmd, lint_cmd = " ".join(argv), " ".join(lint)
        ruling = self._covering(gates, target.git_root, component)
        if ruling is not None:
            self.log(f"[P{phase_id}] test gate for {component} (the phase's "
                     "diff touches it) waived by plan.md's `## Driver "
                     f"rulings` (substitute: {ruling.substitute_text}) — not "
                     "run")
            self._report_ruling(ruling, "phase gate")
            log_file.write(f"\n=== the phase's diff touches {component}: "
                           f"`{cmd}` and `{lint_cmd}` waived by plan.md's `## "
                           f"Driver rulings` (substitute: "
                           f"{ruling.substitute_text}) — not run ===\n")
            log_file.flush()
            return {"project": component, "cmd": cmd, "outcome": "waived",
                    "lint": {"cmd": lint_cmd, "outcome": "waived"}}
        where = f"the phase's diff touches {component}: "
        outcomes, covered = [], []
        for verb_argv, linting, went_bare in ((argv, False, bare[0]),
                                              (lint, True, bare[1])):
            ruling = (self._covering(accepts, target.git_root, component)
                      if linting else None)
            if ruling is not None:
                self._lint_accepted(phase_id, lint, ruling, log_file, where)
                outcomes.append("accepted")
                continue
            if went_bare:
                whole = " ".join(REPO_LINT_ARGV if linting else REPO_GATE_ARGV)
                covered.append(f"`{' '.join(verb_argv)}`")
                log_file.write(f"\n=== {where}`{' '.join(verb_argv)}` not run "
                               f"— the bare `{whole}` above ran every "
                               "component ===\n")
                log_file.flush()
                outcomes.append("covered")
                continue
            log_file.write(f"\n=== {where}`{' '.join(verb_argv)}` ===\n")
            log_file.flush()
            runs.append(self._gate_cmd_outcome(phase_id, verb_argv, target,
                                               log_file, log_path, replay))
            outcomes.append(runs[-1][0])
        if covered:
            self.log(f"[P{phase_id}] {' and '.join(covered)} not run (the "
                     f"phase's diff touches {component}) — root's gate fell "
                     "back to the bare command, which ran every component")
        return {"project": component, "cmd": cmd, "outcome": outcomes[0],
                "lint": {"cmd": lint_cmd, "outcome": outcomes[1]}}

    def _gate_cmd_outcome(self, phase_id: str, argv: list[str],
                          target: ResolvedTarget, log_file,
                          log_path: Path,
                          replay: Callable | None = None,
                          kc: bool = True) -> tuple[str, str]:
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

        `replay(argv, log_file) → rc`, when given, runs the command or
        stands in for it (`_earlier_runner`): an earlier green's stand-in
        writes its line into the log and answers green or nothing ran, and
        everything after classifies it as it would a run. A stand-in is
        never red, so a red here is a command just run, and only a red asks
        kc for a kill since `began`, taken just before it ran.

        A `kc project test`'s counts, read from its own output before the
        inline (`_test_counts`, D7), go into `_gate_counts` by its command.
        A red one's suites leave their evidence — a failed test's
        error-context.md, its screenshot and logs — under each component's
        `test-results/`, which the measurement's re-gate and the
        test-fixer's own runs empty: so what it wrote there is copied into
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
        began = datetime.now(UTC)
        try:
            returncode = (replay(argv, log_file) if replay is not None else
                          self._gate_exec(argv, target.gate_cwd, log_file))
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
                self._gate_dirs = load_project_dirs(target.gate_cwd)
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
            running = running_services()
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

    def _gate_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """One gate command's exit code, its output into `log_file` — the
        subprocess seam the phase gate, the sweep and the doc gate share,
        isolated for tests."""
        return subprocess.run(
            argv, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
            timeout=GATE_TIMEOUT).returncode

    # -- a green taken from an earlier run (AIWF-142) --------------------------
    #
    # Slice 034's doc gate ran lint, build and test for 575 s over a diff of
    # docs alone, minutes after the sweep had run them green; slice 033's
    # sweep ran again for 6.6 minutes after a consult's comment edit. Every
    # gate the driver runs records each command that went green or ran
    # nothing, with the content hash of the tree it ran on (`content_tree`,
    # AIWF-93's), in `state["gate_greens"]`; a later gate takes it in place
    # of running the command (`_earlier_green`).

    def _tree_now(self, root: Path) -> str | None:
        """`content_tree` of `root`, None where git cannot say: the gate then
        takes nothing from an earlier run and leaves nothing for a later
        one."""
        try:
            return content_tree(root)
        except ValueError:
            return None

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
        - at the tail (`tail`: the doc gate, and a wrap-up's or the fixes
          pass's gate), across any change that touches none of
          `component`'s files, for every verb (AIWF-313).

        The tail's rule is a phase gate's, which runs the components its
        diff touches: a component's green says nothing of what another
        component's change does to it. What says that is the sweep, which
        runs them all on one tree, so a green counts here from the last
        sweep on alone: one that sweep took or ran, or one a gate after it
        ran (`_since_sweep`)."""
        repo = str(Path(root).resolve())
        rows = [g for g in reversed(self.state.get("gate_greens") or [])
                if (g.get("repo"), g.get("component"), g.get("verb"))
                == (repo, component, verb)]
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
        for g in rows:
            if g.get("sweep") == sweep.get("run"):
                yield g["tree"], g
        taken = self._green_of(Path(repo), component, verb, swept)
        if taken is not None:
            yield swept, taken

    def _component_same(self, component: str, verb: str, repo: str, old: str,
                        new: str, work_root: Path | None = None) -> bool:
        """Whether none of `component`'s files changed between the trees
        `old` and `new` of `repo` — for a `test`, none but for text
        (`changed_files`), which it takes a green across in any
        component."""
        try:
            files = [name for name, kind
                     in every_changed_file(Path(repo), old, new)
                     if verb != "test" or kind != "text"]
        except ValueError:
            return False
        return self._not_in(component, repo, files, old, new, work_root)

    def _not_in(self, component: str, repo: str, files: Sequence[str],
                old: str, new: str, work_root: Path | None = None) -> bool:
        """Whether none of `files`, among those that differ between the trees
        `old` and `new` of `repo`, is `component`'s, as the phase gate maps
        a diff (`touched_components`, `[[component_paths]]` included). False
        wherever the driver cannot tell whose a file is, so that a gate runs
        what it cannot attribute: the repo's manifest, which holds every
        component's commands; a file no component takes; a component whose
        directory is not in the repo; a list kc cannot give. `work_root` is
        where the tree `new` is, when that is not the repo's own checkout."""
        work = Path(work_root or repo)
        if not files:
            return True
        if str(MANIFEST_REL) in files:
            return False
        try:
            components = load_project_dirs(work)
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
        return not uncovered and component not in touched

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
        repo's worktree), lists its components."""
        key = gate_cmd_key(argv)
        if key is None or not tree:
            return None
        component, verb = key
        found = self._green_of(root, component, verb, tree, work_root, tail)
        if found is not None or component is not None:
            return found
        try:
            components = list(load_project_dirs(Path(work_root or root)))
        except Exception:   # kc cannot list them: nothing stands
            return None
        parts = [self._green_of(root, c, verb, tree, work_root, tail)
                 for c in components]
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
        never recorded."""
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
        for (component, verb), outcome, log in kept:
            greens[:] = [g for g in greens
                         if (g.get("repo"), g.get("component"), g.get("verb"),
                             g.get("tree")) != (repo, component, verb, tree)]
            greens.append({"repo": repo, "component": component, "verb": verb,
                           "tree": tree, "outcome": outcome, "run": run,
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

    def _review_secrets(self, phase: Phase, outputs: Path, r: int,
                        root: Path, ranges: list[tuple[str, str]],
                        stem: str = "gate_fixer",
                        who: str = "test-fixer") -> str:
        """The Secret and never-print paragraphs of the gate's test-fixer
        dispatch, which reads the phase's diff (AIWF-51) — each ending in
        its blank line — or empty. `ranges` is the phase's range.

        A range that changes Secret data is written out redacted to
        `<stem>_r<N>.diff` beside the round's files, and the fixer reads
        that instead of running `git diff` — which would print the values
        before it knew what the diff held. Telling costs a `--name-only`:
        only a range touching a file the redactor examines is diffed and
        redacted, so a range of code alone costs nothing more.
        `--no-renames` names both ends of a rename, so a manifest renamed
        to a suffix the redactor skips is still seen. The phase's
        never-print paths are held out of every diff the driver takes — not
        of the stats, whose names are fine to show — and the fixer is given
        the commands that print none of their content. A range the redactor
        cannot redact stops the run here, before the fixer is spawned."""
        never = phase.never_print or []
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
                    base, head, root, phase.id)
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
                        base, head, root, phase.id)
                stat = self.git("diff", "--stat=100", f"{base}..{head}",
                                root=root)
                diff = redacted[(base, head)].rstrip("\n")
                sections.append(
                    f"{root} — git diff {base[:12]}..{head[:12]}"
                    f"\n\n{stat}\n\n{diff}\n")
            path = outputs / f"{stem}_r{r}.diff"
            path.write_text("\n".join(sections))
            self.log(f"[P{phase.id}] {who} handed {path}: {stubbed} "
                     "Secret data line(s) stubbed")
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
            # A plan with work in it again — appended by a consult, the test
            # phase or the operator — is no longer the one a recorded
            # `complete` judged.
            if self.state.pop("consult_complete", None) is not None:
                self._save_state()
            self._halt_point(f"before P{pending.id}")
            self._run_phase(pending)

    def _executor_where(self, target: ResolvedTarget) -> str:
        """The clause locating the phase's working tree when it is not the
        invoking repo's: a sibling path or a sibling repo's component, or a
        shared repo's worktree — the session itself spawns in the invoking
        repo, so the prompt must carry the pointer. The worktree's clause
        names the shared checkout too: the plan lives there, on its base, and
        the worktree's own copy of the slice tree is not the plan."""
        work, root = target.work_root, target.git_root
        if work != root:
            base = self._base_branch(root)
            return (f" in the worktree {work} — a linked checkout of {root}; "
                    f"{root}'s own tree stays on {base}, and the plan is "
                    f"edited there, never under {work}/slices")
        if target.kind == "project" and root == self.repo_root:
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
        """CLOSE_OUT_LINE; `relabel` offers that verb too — the reviewer's
        (AIWF-106: PilotApp slice 008's P15 reviewer could only note that a
        closed entry's labels were wrong, and the note left it closed)."""
        return CLOSE_OUT_LINE.format(
            dispatch_line=dispatch_line(self.report_path, relabel=relabel))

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
        off-shape says so (`records_without_summary`)."""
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
        for pid, landed in self._landed()[0]:
            root = Path(landed["root"])
            pathspec = self._bookkeeping_pathspec(root)
            stat = self.git("diff", "--stat=100",
                            f"{landed['base']}..{landed['head']}",
                            *(["--", *pathspec] if pathspec else []),
                            root=root, check=False)
            if stat:
                touched.append((f"P{pid} in {landed['root']}", stat))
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
        where the file does not load: guidance is never a stop, and the
        split step bails on a file it cannot read."""
        try:
            table = project_config.load(self.repo_root).refactor
        except project_config.ConfigError:
            return ""
        return LIMIT_LINE.format(max_lines=table.max_lines) if table else ""

    def _gate_hint(self, target: ResolvedTarget, merge_base: str) -> str:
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
                    "bare `kc project test`, every component once, when that "
                    "runs nothing (exit 3), and the same two steps for `kc "
                    "project lint`; then both, `--project <c>`, for every "
                    "other component the phase's diff touches, but not a verb "
                    "that went bare, which ran every component already"
                    f"{last}. {NOTHING_RAN_HINT}")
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
        """Where each repo a merged phase landed in stood before the slice:
        {its root, as the first landing there recorded it: that landing's
        base} — the first landed range per repo in merge order, roots
        compared resolved, so the commit its base branch stood at before
        the slice's first phase merged there. A test-fixer measures a red
        against it (FLAKE_BEFORE_KNOWN, STARTS_LINE). A repo whose phases
        all merged with no range on record has no row."""
        starts: dict[str, str] = {}
        seen: set[Path] = set()
        for _, landed in self._landed()[0]:
            root = Path(landed["root"]).resolve()
            if root not in seen:
                seen.add(root)
                starts[landed["root"]] = landed["base"]
        return starts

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
        # The merge landed and the record did not: finish the bookkeeping.
        # No landed range is recorded: after the merge the base branch's
        # pre-merge sha is not the driver's to reconstruct, so this phase
        # reads as merged with no range on record (_landed's second list).
        if ps["status"] != "merged":
            ps.update(status="merged", stage=None)
            self._save_state()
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

    def _run_phase(self, phase: Phase) -> None:
        phase_id = phase.id
        ps = self._phase_state(phase_id)
        if ps.get("stage") == "review":
            self._merge_at_gate(phase_id, ps)
        target = self._resolve_target(phase.target, creates=phase.creates)
        self._report_scratch_clone(target)
        self._refuse_ungated_github(phase_id, target,
                                    claimed=phase.creates is not None)
        root = target.git_root
        outputs = self.slice_dir / "phases" / f"P{phase_id}"
        outputs.mkdir(parents=True, exist_ok=True)
        branch = f"phase/{self.slice_num}-P{phase_id}"
        base = self._base_branch(root)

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
            a fix phase the slice review appended) or `gate-fix`. Every
            round is a fresh session — fix rounds read their inputs from the
            digest, the plan and the durable outputs dir, never from the
            prior round's context. A round a crash interrupted keeps its
            number: the in-flight record banked it. What a resume set aside
            rides the first round after it, and is dropped from the state
            only once that round's session returns: a run that dies
            mid-dispatch hands it to the next one. A `done` round's handover
            is kept on the phase for the test-fixer (`_keep_handover`)."""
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
            self._save_state()
            self._handle_executor_terminals(verdict, phase_id)
            self._keep_handover(phase_id, ps, r, verdict)
            return verdict

        # ---- executor stage ----
        # Every code-writer dispatch, the gate loop's every pass and the
        # merge each re-take the merge base (`_merge_base`): a writer may
        # have moved it since the last read. A fix phase the slice review
        # appended opens on the review-fix contract (`_fix_phase`).
        if ps["stage"] == "executor":
            gate_hint = self._gate_hint(
                target, self._merge_base(phase_id, root, base, branch))
            fix = self._fix_phase(phase_id)
            if fix is None:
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
            if work != root:
                head = self._merge_shared(phase_id, ps, outputs, target, base,
                                          branch, merge_base)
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
                self.git("checkout", base, root=root)
                self.git("merge", "--ff-only", branch, root=root)
                self.git("branch", "-D", branch, root=root)
            ps.pop("rebase_requested", None)
            ps.update(status="merged", stage=None,
                      landed={"root": str(root), "base": merge_base,
                              "head": head})
            self._save_state()
            merged_at = _now_iso()
            self._progress(lambda steps: pilot_progress.finish_phase(
                steps, phase_id, merged_at))
            self._take_why(f"P{phase_id}")
            self.log(f"[P{phase_id}] merged into {base}")
            self.announce(f"P{phase_id} merged")
            self._stamp_done(phase_id)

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
            self._reattach = None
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
        return WORKTREE_ROOT / Path(root).name / f"{self.slice_num}-P{phase_id}"

    def _base_worktree_path(self, root: Path, phase_id: str) -> Path:
        """Where a red phase gate's merge base is measured (`_base_run`):
        `WORKTREE_ROOT/<repo>/<NNN>-P<id>-merge-base`, beside a shared
        repo's phase worktree, never it."""
        return (WORKTREE_ROOT / Path(root).name
                / f"{self.slice_num}-P{phase_id}-merge-base")

    def _lock_reason(self, phase_id: str, what: str = "") -> str:
        """The lock reason of a worktree the driver adds (`_ensure_worktree`
        says why it is locked): the slice and phase, `what` the worktree is
        where it is not the phase's own, and the environment, host and pid
        that added it."""
        return (f"slice {self.slice_num} P{phase_id}{what}: "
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
            path.resolve().relative_to(WORKTREE_ROOT.resolve())
        except ValueError:
            self.log(f"{path} not removed: not a worktree git knows, and not "
                     f"under {WORKTREE_ROOT}")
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
                      merge_base: str) -> str:
        """Merge a shared repo's phase branch into its base, in the shared
        checkout, and clear its worktree; return the head that merged.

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
        return head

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
                                      "ts": _now_iso()}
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

        The round measures the red first (`_measure_red`): the red commands
        again on the tree, and once on the merge base. A red the re-gate
        passes that is red on the base as well is older than the phase: the
        round ends there, the re-gate's green the phase's gate, and the
        close-out report asks for its card (`_report_older_red`). Any other
        red goes to the test-fixer (`_gate_fixer`), told what was measured
        and what the code-writer changed on purpose. Its `clean` is gated
        again; its `issues` is the round's executor fix round, which reads
        what it handed back; its `blocked` bails. The fixer is no step of
        Pilot's of its own — it belongs to the gate, in the code step before
        it — so only the executor round, its own code step, gets a why.

        Every pass re-takes the merge base first (`_merge_base`, AIWF-104),
        and the gate, the measurement and the fix round all read that one:
        the round before may have rebased the branch onto a moved base.

        A resume at stage `gate` re-runs the gate before anything else, so a
        round a crash interrupted arrives here again, its number banked
        before the crash: re-banking it would spend the cap twice. An
        executor round is reattached (`_reattach_round`); a round that died
        in its measurement or its fixer — `gate_fix_open` still names it —
        is measured again and its fixer dispatched afresh, a fixer's
        session never reattached (`_drop_fixer_reattach`)."""
        while True:
            merge_base = self._merge_base(phase.id, target.git_root, base,
                                          branch)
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
                m = self._measure_red(phase.id, ps, outputs, target,
                                      merge_base, r, gate_log)
                if m["older"]:
                    ps.pop("gate_fix_open", None)
                    self._save_state()
                    self._report_older_red(phase.id, target, m)
                    return
                fixer = self._gate_fixer(phase, ps, outputs, target,
                                         merge_base, branch, where, r, m)
                ps.pop("gate_fix_open", None)
                self._save_state()
                if fixer["as"] == "clean":
                    continue
                if fixer["as"] == "blocked":
                    raise Bailout("blocked", phase=phase.id,
                                  details=fixer["summary"])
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

    # -- a red phase gate: the measurement, then the test-fixer ---------------
    #
    # The writer used to gate itself and fix its own red, and a red that
    # passes once more was taken as fixed. A red is now measured by the
    # driver before anyone edits — the red commands again on the tree, and
    # once on the merge base — and goes to the test-fixer with that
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

    def _measure_red(self, phase_id: str, ps: dict, outputs: Path,
                     target: ResolvedTarget, merge_base: str, r: int,
                     gate_log: Path | None) -> dict:
        """Gate-fix round `r`'s measurement of the red gate just run, before
        any fixer: the gate again on the same tree, which takes every
        command that did not go red from that gate and so runs the red ones
        alone (`_run_gate`'s `rerun`), then each red `kc project` command
        once on the merge base, in a worktree of its own that leaves the
        phase's tree as it was (`_base_run`). Recorded in the phase's
        `measurements` — `round`, `red`, `regate` and `base` (each red
        command's outcome), `base_sha`, `logs`, `copied` (the folders the
        red gate's red tests, then the re-gate's, had their `test-results/`
        copied into, `_keep_gate_results`; the base run copies none),
        whether the red is `older` than the phase, and its `text`, the
        sentences the fixer and the executor round read
        (`measurement_text`) — a round measured again replacing its record.
        The base run is kept in the run records with its log, its outcomes
        and when it ran (`_keep_gate`).

        Older is the re-gate green and every red command red on the base
        too. A re-gate green where the base was green is still the phase's
        red: a red that passes once more is no measurement."""
        red = self._red_cmd_list(ps, target)
        rerun = {"tree": ps.get("gate_tree"),
                 "projects": copy.deepcopy(self._gate_projects(ps)),
                 "run": f"P{phase_id} gate r{ps['gate_runs']}",
                 "log": str(gate_log) if gate_log else None}
        self.log(f"[P{phase_id}] gate-fix round {r}: the red measured first "
                 f"— {_ticked(red)} again on the tree, then on the merge "
                 f"base {merge_base[:12]}")
        passed, regate_log = self._phase_gate(phase_id, ps, outputs, target,
                                              merge_base, rerun=rerun)
        regate = self._cmd_outcomes(ps, red, passed)
        copied = list(dict.fromkeys(
            path for p in (*rerun["projects"], *self._gate_projects(ps))
            for path in p.get("artifacts") or ()))
        base_log = outputs / f"measure_r{r}_base.log"
        started, t0 = _now_iso(), time.monotonic()
        with self._gate_clock(phase_id):
            base = self._base_run(phase_id, target, merge_base, red, base_log)
        if base:
            self._keep_gate(f"P{phase_id}_merge-base", {
                "ts": _now_iso(), "phase": phase_id, "round": r,
                "started_at": started,
                "duration_s": int(time.monotonic() - t0),
                "plugin_version": self._plugin_version,
                "base_sha": merge_base, "outcomes": base}, base_log)
        logs = {"gate": str(gate_log) if gate_log else None,
                "regate": str(regate_log) if regate_log else None,
                "base": str(base_log) if base else None}
        m = {"round": r, "red": red, "regate": regate, "base": base,
             "base_sha": merge_base, "logs": logs, "copied": copied,
             "older": passed and all(base.get(c) == "red" for c in red),
             "text": measurement_text(red, regate, base, merge_base, logs)}
        kept = ps.setdefault("measurements", [])
        kept[:] = [x for x in kept
                   if not (isinstance(x, dict) and x.get("round") == r)]
        kept.append(m)
        self._save_state()
        self.log(f"[P{phase_id}] measured: {m['text']}")
        return m

    def _base_run(self, phase_id: str, target: ResolvedTarget,
                  merge_base: str, red: list[str],
                  log_path: Path) -> dict[str, str]:
        """Each red `kc project` command in `red` — test or lint, the argv
        the gate ran — run once on `merge_base`: {command: outcome}, the
        output in `log_path`. The spec check and the migration check are
        never run there: what they check is the phase's diff, so their red
        is the phase's. Nothing here is recorded in `gate_greens` — no later
        gate runs on the base.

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
                                               merge_base, log_file, log_path)
                           for cmd in cmds}
            finally:
                self._remove_worktree(root, path)
        self.log(f"[P{phase_id}] on the merge base {merge_base[:12]}: "
                 + "; ".join(f"`{c}` {BASE_OUTCOME_LABELS.get(o, o)}"
                             for c, o in results.items())
                 + f" ({log_path})")
        return results

    def _add_base_worktree(self, phase_id: str, target: ResolvedTarget,
                           merge_base: str, path: Path, cmds: list[str],
                           log_file) -> bool:
        """The merge base's worktree added at `path`, detached and locked —
        locked for `_ensure_worktree`'s reason — from the phase's own tree
        (a shared repo's phase is in a linked worktree too, of the same git
        dir). A leftover there, a killed driver's, is removed first, its
        registration with it. False where git refuses the add: logged, and
        said in the base's log."""
        root = Path(target.git_root)
        if path.exists() or path.is_symlink() or any(
                Path(w.get("worktree", "")).resolve() == path.resolve()
                for w in self._worktrees(root)):
            self._remove_worktree(root, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        reason = self._lock_reason(phase_id, ", its merge base's measurement")
        try:
            self.git("worktree", "add", "--detach", "--lock", "--reason",
                     reason, str(path), merge_base, root=target.work_root)
        except Bailout as e:
            why = " ".join(e.details.split())[:300]
            self.log(f"[P{phase_id}] the merge base {merge_base[:12]} not "
                     f"checked out in a worktree at {path} — {why}; "
                     f"{_ticked(cmds)} not run on it")
            log_file.write(f"=== the merge base {merge_base} could not be "
                           f"checked out in a worktree at {path}: {why} ===\n")
            return False
        return True

    def _base_setup(self, phase_id: str, path: Path, merge_base: str,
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
        log_file.write(f"=== `{' '.join(argv)}` in {path}, the merge base "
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
        log_file.write(f"\n=== setup {why}: no command run on the merge base "
                       "===\n\n")
        log_file.flush()
        self.log(f"[P{phase_id}] `{' '.join(argv)}` {why} in the merge base "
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
                  log_path: Path) -> str:
        """One red command's run on the merge base, from `cwd` in its
        worktree, into the base's log: its outcome. kc's usage error, a
        command that cannot start (a component the base has not got) and a
        red that is a missing tool, a service killed for memory or a tool
        container lost (`killed_containers`, AIWF-259) are no measurement of
        the suite (`not_run`, `unrunnable`, `oom_killed`); a timeout is
        `timeout`."""
        log_file.write(f"=== `{cmd}` from {cwd}, on the merge base "
                       f"{merge_base} ===\n")
        log_file.flush()
        start = _file_size(log_path)
        began = datetime.now(UTC)
        try:
            rc_ = self._base_exec(cmd.split(), cwd, log_file)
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
            _inline_kc_full_output(log_file, log_path, start)
        log_file.write(f"\n=== on the merge base: "
                       f"{BASE_OUTCOME_LABELS.get(outcome, outcome)} ===\n\n")
        log_file.flush()
        return outcome

    def _base_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """A red command's run on the merge base — the gate's own subprocess
        seam (`_gate_exec`), isolated for tests."""
        return self._gate_exec(argv, cwd, log_file)

    def _report_older_red(self, phase_id: str, target: ResolvedTarget,
                          m: dict) -> None:
        """The close-out entry of a red older than the phase (`_measure_red`),
        one per suite, in `_report_flake`'s shape: a defect of the suite,
        labelled FLAKE_LABELS so the fix table closes it, its `card:`
        proposal making it a card request instead. Entered once: a phase
        that meets the same red again says so in the log alone."""
        repo = Path(target.git_root).name
        suites: dict[str, list[str]] = {}
        for cmd in m["red"]:
            component = (gate_cmd_key(cmd.split()) or (None, ""))[0]
            suites.setdefault(f"{repo}/{component}" if component else repo,
                              []).append(cmd)
        r, sha = m["round"], m["base_sha"]
        logs = m.get("logs") or {}
        for suite, cmds in suites.items():
            one = len(cmds) == 1
            headline = (f"{suite}'s tests went red on P{phase_id}'s gate and "
                        "on the merge base alike, and green on its re-gate")
            if find_by_headline(self.slice_dir, "defect", headline):
                self.log(f"[P{phase_id}] the close-out report already says "
                         f"{suite}'s red is older than the phase — no second "
                         "entry")
                continue
            body = (f"P{phase_id}'s gate went red on {_ticked(cmds)} in "
                    f"{repo}, in gate-fix round {r}. The driver ran "
                    f"{'it' if one else 'them'} again on the same tree, where "
                    f"{'it' if one else 'they'} went green, and once on the "
                    f"merge base {sha}, the commit before the phase's work, "
                    f"where {'it' if one else 'they'} went red too: the red "
                    "is older than the phase. No test-fixer ran, and the "
                    "phase went on, its re-gate green.\n\n"
                    f"- the gate's run: {logs.get('gate') or '(no log)'}\n"
                    f"- its re-gate: {logs.get('regate') or '(no log)'}\n"
                    f"- the merge base's run: {logs.get('base') or '(no log)'}")
            self._report(
                "defect", headline, body,
                consequence="the suite can go red at random — in a phase "
                            "gate, a sweep or CI — until those tests are "
                            "deterministic; this phase went on past it, its "
                            "re-gate green.",
                provenance=f"witnessed — P{phase_id}'s gate, gate-fix round "
                           f"{r}",
                proposal=f"card: make the tests of {suite} deterministic — "
                         f"red on the merge base {sha[:12]} as on "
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
            phase, outputs, r, work, [(merge_base, head_before)],
            stem="gate_fixer", who="test-fixer").strip("\n")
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
            phase_text=textwrap.indent(section, "  "),
            handover=textwrap.indent(handover_text(ps.get("handovers")),
                                     "  "),
            merge_base=merge_base,
            secrets=("\n" + textwrap.indent(secrets, "  ") if secrets
                     else ""),
            verdict_path=verdict_path)
        self.log(f"[P{phase_id}] gate-fix round {r}: the test-fixer takes the "
                 "red first")
        verdict, session = self._spawn(
            "test-fixer", prompt, work, verdict_path, phase_id, r,
            agent="test-fixer", display="test-fixer")
        fixer = self._check_fixer(phase_id, work, branch, head_before,
                                  verdict, session, verdict_path)
        m["fixer"] = fixer
        row = next((h for h in reversed(self.state.get("history") or [])
                    if (h.get("role"), h.get("phase"), h.get("round"))
                    == ("test-fixer", phase_id, r)), None)
        if row is not None:
            row["head_before"] = head_before
            if fixer["as"] != fixer["outcome"]:
                row["as"] = fixer["as"]
            if fixer["taken_back"]:
                row["taken_back"] = fixer["taken_back"]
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

    def _check_fixer(self, phase_id: str, work: Path, branch: str,
                     head_before: str, verdict: dict, session: str | None,
                     verdict_path: Path) -> dict:
        """What the test-fixer handed back, held against what it committed
        since `head_before` — two of the trial's fixers handed back
        unsettled and kept their commits. A tree left off the phase's
        branch is checked back out, its uncommitted edits discarded, and a
        `clean` there is `issues`. A `clean` with a dirty tree takes the
        commit nudge (`_ensure_committed`), and so does a round with no
        valid verdict, whose verdict the nudge may salvage, as on the
        sweep's flake route; a tree still dirty after it, or no verdict
        still, is `issues` — never the bail that route would make, so the
        executor round still gets its turn. A `clean` that committed
        nothing is `issues`: a re-run to green is no fix. Whatever is not
        `clean` leaves no commit and no edit: what it committed is taken
        back (`reset --hard` to `head_before`) and what it left uncommitted
        is discarded."""
        label = f"[P{phase_id}] [test-fixer]"
        answered = verdict.get("outcome") or "blocked"
        outcome, why = answered, None
        on = self.git("rev-parse", "--abbrev-ref", "HEAD", root=work,
                      check=False)
        if on != branch:
            self._discard_uncommitted(work)
            self.git("checkout", branch, root=work)
            self.log(f"{label} it left {work} on {on or '?'}, not {branch} — "
                     f"{branch} checked back out")
            if outcome == "clean":
                outcome, why = "issues", (f"it answered clean and left {work} "
                                          f"on {on or '?'}, not {branch} — a "
                                          "fix off the phase's branch is none")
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
            dirty = self._worktree_dirty(work)
            if head != head_before or dirty:
                self.git("reset", "--hard", head_before, root=work)
                self._discard_uncommitted(work)
            if taken:
                self.log(f"{label} the test-fixer answered `{answered}` and "
                         f"left {taken} commit(s) — taken back: a hand-back "
                         "that is not clean leaves no commit")
            if dirty:
                self.log(f"{label} its uncommitted edits in {work} discarded")
        return {"verdict": str(verdict_path), "outcome": answered,
                "as": outcome, "summary": summary, "head_before": head_before,
                "taken_back": taken}

    def _discard_uncommitted(self, root: Path) -> None:
        """Whatever `root` holds uncommitted, gone: tracked edits reset to
        HEAD (`_reset_tracked`), and files git does not ignore and does not
        track removed — never an ignored one."""
        if not self._worktree_dirty(root):
            return
        self._reset_tracked(root)
        if self._worktree_dirty(root):
            pathspec = self._bookkeeping_pathspec(root)
            self.git("clean", "-fd", *(["--", *pathspec] if pathspec else []),
                     root=root)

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

    # -- the split step --------------------------------------------------------
    #
    # Once per run, once the plan's last phase has merged and before the
    # loop-tail sweep, the refactor check (refactor_check.py) counts every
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
        """The split step, at the loop's turn after `_run_phases`: True →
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
        says it ran, so the run never counts at its tail. A run whose loop
        tail began before it counted — begun on a plugin without the step —
        is not counted: its split would land after its review."""
        rf = self.state.get("refactor")
        if not isinstance(rf, dict):
            rf = {"phases": {}, "left": None}
            if self.state.get("sweep_runs"):
                self.log("[refactor] the loop tail began before this run "
                         "counted, on a plugin without the split step — no "
                         "count in this run")
            else:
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
        which the split step plans from a count of its own — at the run's
        preflight and in its dry run: (the findings, None), or ([], what
        stopped it) where the check cannot count, its message, its fix where
        it has one, and then what git or qlty said. The split step's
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
        try:
            phases = parse_plan(self.plan_path.read_text())[0]
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        groups = self._split_targets(findings)
        fixes = (self.state.get("review") or {}).get("fix_phases") or {}
        fresh = phase_ids_after(phases, set(fixes) | set(rf["phases"]),
                                len(groups))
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
        """The spec repo as a plan's `Target:` names it: its path from the
        stage repo, `../<SpecRepo>`."""
        rel = os.path.relpath(self.spec_root, self.repo_root.resolve())
        return rel if rel.startswith("../") else str(self.spec_root)

    def _append_split_sections(self, rf: dict) -> None:
        """Every split phase on record and not yet in the plan, appended
        after the plan's last phase section and committed in the spec repo
        on its base, as a review's fix phases are."""
        pending = [(pid, ph) for pid, ph in rf["phases"].items()
                   if not ph.get("appended")]
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        present = {p.id for p in parse_plan(text)[0]}
        sections = [split_section(pid, ph["target"],
                                  [finding_of(d) for d in ph["findings"]])
                    for pid, ph in pending if pid not in present]
        if sections:
            self.plan_path.write_text(append_phase_sections(text, sections))
            self._assert_spec_on_base()
            self.specs_git("add", str(self.plan_path))
            ids = ", ".join(f"P{pid}" for pid, _ in pending)
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: append split phases "
                           f"{ids} for the refactor check's findings")
            self.log(f"appended split phase(s) {ids} to the plan")
            self._push_spec()
        for _, ph in pending:
            ph["appended"] = True
        self._save_state()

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
    # the plan, verification.json and the repos' conventions, with the
    # sweep's report as the gate's fact. The funding rule is the driver's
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
            self._reattach = None
        self._save_state()
        self.log(f"[P{phase_id}] left in its per-phase review by an older "
                 "plugin — it merges at its gate, and the slice review reads "
                 "it at the tail")

    def _slice_review(self) -> bool:
        """The slice review, where a merged phase is still unread. True →
        loop again: fix phases were appended.

        A question the run stopped on is answered first
        (`_answer_review_question`). A cycle the fix phases settled by
        refutation alone closes with no review (`_refutation_settles`).
        Otherwise the sweep runs where its record no longer describes the
        tree, and a red no ruling covers waits for the completion consult
        — its fixing phase, its `flake` or its question — unless a
        `complete` already stands on the plan as it is: the consult has
        judged that red. A sweep where nothing ran is unverified, and the
        review is told so.

        Round 1 of a cycle reads every unread phase; a later round reads the
        fix phases its cycle appended, which the round before funded. A
        cycle runs to a pass, a `proceed` ruling or a question: the round's
        call is `review_call`'s, on the round's number within its cycle.
        Work that lands after a cycle closed opens a cycle of its own."""
        rv = self._review_state()
        self._append_fix_sections(rv)
        if isinstance(rv.get("question"), dict):
            self.state["run_phase"] = "review"
            self._save_state()
            return self._answer_review_question(rv)
        subject = self._unreviewed()
        if not subject:
            return False
        self.state["run_phase"] = "review"
        self._save_state()
        if self._refutation_settles(rv, subject):
            return False
        sweep = self._ensure_gate_sweep()
        if self._sweep_blocks(sweep):
            self.log("the slice review waits — the sweep is RED, and the "
                     "completion consult routes a red first")
            self._defer_step("review")
            return False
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
        self._save_state()
        call = review_call(k, verdict)
        routes, unroutable = self._route(verdict, call, subject)
        if call.course == "fix" and unroutable:
            # every finding the round funded is asked, so the answer funds
            # the routed ones with the rest: they go where they were routed
            call = ReviewCall("ask", asked=tuple(
                self._funded_findings(verdict, call)),
                unfunded=call.unfunded, why=(
                    f"Slice review {n} funded {_join(list(unroutable))}, "
                    "and its verdict names no Target of the reviewed phases "
                    "the driver can append a fix phase on for "
                    + ("it" if len(unroutable) == 1 else "them")
                    + ". One further fix round puts "
                    + ("it" if len(unroutable) == 1 else "them")
                    + " in a fix phase on every one of them."))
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
        self._why_next("review", review_why(verdict, call.funded))
        self._append_fix_phases(rv, n, k, routes)
        return True

    def _sweep_blocks(self, sweep: dict) -> bool:
        """Whether the sweep holds a red no ruling covers and no `complete`
        stands on the plan as it is — a red the consult has not judged — or
        one whose `flake` the test-fixer has not worked through yet, which a
        resume mid-fixer finishes first."""
        outcomes = [o for o, _ in self._ruled_rows(sweep.get("results") or [],
                                                   sweep.get("commits"))]
        if "red" not in outcomes:
            return False
        done = self.state.get("consult_complete")
        if not (isinstance(done, dict)
                and done.get("phases") == self.state.get("known_phases")):
            return True
        flakes = done.get("flakes") or {}
        worked = {(rec.get("repo"), rec.get("component"))
                  for rec in self.state.get("flakes") or []
                  if rec.get("consult") == done.get("consult")
                  and rec.get("outcome") is not None}
        return any((row.get("repo"), row.get("component")) not in worked
                   for row in flakes.get("rows") or [])

    def _defer_step(self, name: str) -> None:
        """A seeded step of no phase the run passes over for now, off the
        list while it is pending: its start puts it back where it is taken,
        after the steps taken before it."""
        def drop(steps: list[dict]) -> list[dict]:
            return [s for s in steps
                    if not (s.get("code") == name
                            and s.get("state") == pilot_progress.PENDING)]
        self._progress(drop)

    def _dispatch_review(self, rv: dict, n: int, k: int, subject: list[str],
                         sweep: dict) -> tuple[dict, str | None]:
        """Slice review `n`, round `k` of its cycle, over `subject`: the diff
        files written (`_write_review_diffs`), the prompt built, the
        reviewer spawned. A blocked round, or one that handed back no
        verdict the driver can rule on, stops the run."""
        self.review_dir.mkdir(exist_ok=True)
        review_path = self.review_dir / f"code_review_r{n}.md"
        verdict_path = self.review_dir / f"review_result_r{n}.json"
        rows, held_out, clones = self._write_review_diffs(n, subject)
        tool = TOOLS_DIR / "redact_secrets.py"
        diff_block = REVIEW_DIFF_BLOCK.format(
            rows="\n".join(rows) or "- (no diff: every phase below changed "
                                    "nothing the driver could diff)",
            held_out=held_out, tool=tool)
        sweep_block = self._sweep_block(sweep, SWEEP_STANCE_REVIEW_GREEN,
                                        SWEEP_STANCE_REVIEW_RED)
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
            verify, unfunded_line = delta_verify(prev, self._funded_ids(rv,
                                                                        prev))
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
        self._progress_start("review", n,
                             "Slice review" + (f" {n}" if n >= 2 else ""),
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
                            subject: list[str]) -> tuple[list[str], str,
                                                         list[str]]:
        """The diff slice review `n` reads, one file per repo under
        `<slice>/review/diff_r<n>/`, a section per phase of `subject`:
        `git diff --stat`, then the phase's own diff over the range it
        landed — never the base branch since the slice began, which in
        parallel lanes carries the other lanes' merges — and the commits its
        `Review:` file gained outside its Target (`_doc_ledger_commits`).
        Every section is redacted (`_redact`, AIWF-51), a phase's `Never
        print:` paths held out of its sections, and the spec repo's
        `slices/` tree held out (`_bookkeeping_pathspec`); a section the
        redactor cannot redact stops the run before the reviewer is
        spawned. The folder ignores itself, so no `git add -A` commits it.

        Returns the prompt's rows — a file per repo with each section's
        stat line; a phase that changed nothing the driver could diff, a
        merged phase with no range on record, a ledger line it cannot diff —
        the never-print clause, and the ledger clones the sweep did not
        run in."""
        out_dir = self.review_dir / f"diff_r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / ".gitignore").write_text("*\n")
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            phases = {}
        ranged, unranged = self._landed()
        ranged = [(pid, landed) for pid, landed in ranged if pid in subject]
        never: dict[str, list[str]] = {
            pid: list(phases[pid].never_print or [])
            for pid in subject if pid in phases}
        by_repo: dict[str, list[tuple[str, str, str, str, list[str]]]] = {}
        named: dict[Path, str] = {}
        for pid, landed in ranged:
            by_repo.setdefault(landed["root"], []).append(
                (f"P{pid}", pid, landed["base"], landed["head"],
                 never.get(pid, [])))
            named.setdefault(Path(landed["root"]).resolve(), landed["root"])
        ledgered, ledger_rows = self._doc_ledger_commits(
            ranged, only=set(subject), who="slice review")
        for key, top, pid, review, parent, sha in ledgered:
            by_repo.setdefault(named.setdefault(key, top), []).append(
                (f"P{pid}, ledger {review}", pid, parent, sha, []))
        swept = {Path(root).resolve() for root in self._sweep_targets()}
        clones = list(dict.fromkeys(top for key, top, *_ in ledgered
                                    if key not in swept))
        rows: list[str] = []
        shown: set[str] = set()
        used: set[str] = set()
        for repo, items in by_repo.items():
            pathspec = self._bookkeeping_pathspec(Path(repo))
            sections: list[str] = []
            summaries: list[str] = []
            for label, pid, base, head, held in items:
                excludes = [f":(exclude){p}" for p in held]
                spec = (["--", *(pathspec or ["."]), *excludes]
                        if pathspec or excludes else [])
                rng = f"{base}..{head}"
                stat = self.git("diff", "--stat=100", rng, *spec,
                                root=Path(repo), check=False)
                if not stat:
                    continue
                shown.add(pid)
                diff, stubbed = self._redact(
                    self.git_raw("diff", rng, *spec, root=Path(repo),
                                 check=False),
                    base, head, Path(repo), pid)
                if stubbed:
                    self.log(f"slice review {n}: {label} in {repo} — "
                             f"{stubbed} Secret data line(s) stubbed")
                sections.append(
                    f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                    f"\n\n{stat}\n\n{diff.rstrip(chr(10))}\n")
                summaries.append(f"{label}: {stat.splitlines()[-1].strip()}")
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
        rows += ledger_rows
        for pid in subject:
            if pid in unranged:
                rows.append(
                    f"- P{pid}: merged with no range on record (an earlier "
                    "plugin version, or a resume past a crash at its merge) "
                    "— its changes are not in the files above")
            elif pid not in shown:
                fix = self._fix_phase(pid) or {}
                if fix.get("refuted"):
                    rows.append(
                        f"- P{pid}: changed nothing — the fix phase refuted "
                        f"{_join(list(fix['refuted']))} (the refutation is "
                        f"appended to review {fix.get('review')})")
                else:
                    rows.append(REVIEW_EMPTY_ROW.format(
                        phase_id=pid,
                        target=self.state["phases"][pid].get("target")))
        held_paths = list(dict.fromkeys(p for pid in subject
                                        for p in never.get(pid, [])))
        held_out = (REVIEW_HELD_OUT.format(
            paths=", ".join(f"`{p}`" for p in held_paths),
            excludes=" ".join(shlex.quote(f":(exclude){p}")
                              for p in held_paths))
            if held_paths else "")
        self.log(f"slice review {n}: diff written to {out_dir} "
                 f"({len(used)} repo file(s))")
        return rows, held_out, clones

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
        for row in reversed(self.state.get("history", [])):
            if row.get("role") == "code-reviewer" and row.get("round") == n \
                    and row.get("phase") is None:
                if "findings" in again:
                    row["findings"] = again["findings"]
                break
        self._save_state()
        return again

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
        return [f for f in listed
                if str(f.get("impact") or "").strip().lower() == "blocking"]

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
        try:
            phases = parse_plan(self.plan_path.read_text())[0]
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        fresh = phase_ids_after(phases, set(rv["fix_phases"]), len(routes))
        for pid, (target, ids) in zip(fresh, routes.items(), strict=True):
            rv["fix_phases"][pid] = {
                "review": n, "cycle": rv["cycle"], "round": k,
                "target": target, "ids": list(ids),
                "broadcast": list(broadcast), "appended": False}
        self._save_state()
        self._append_fix_sections(rv)

    def _append_fix_sections(self, rv: dict) -> None:
        """Every fix phase on record and not yet in the plan, appended after
        the plan's last phase section and before whatever section follows
        it, then committed in the spec repo on its base."""
        pending = [(pid, fix) for pid, fix in rv.get("fix_phases", {}).items()
                   if isinstance(fix, dict) and not fix.get("appended")]
        if not pending:
            return
        try:
            text = self.plan_path.read_text()
        except OSError as e:
            raise Bailout("plan_unreadable", details=str(e)) from None
        phases = parse_plan(text)[0]
        present = {p.id for p in phases}
        sections = [self._fix_section(pid, fix, text, phases)
                    for pid, fix in pending if pid not in present]
        if sections:
            self.plan_path.write_text(append_phase_sections(text, sections))
            self._assert_spec_on_base()
            self.specs_git("add", str(self.plan_path))
            ids = ", ".join(f"P{pid}" for pid, _ in pending)
            self.specs_git("commit", "-m",
                           f"slice {self.slice_num}: append fix phases {ids} "
                           f"for slice review {pending[0][1].get('review')}")
            self.log(f"appended fix phase(s) {ids} to the plan")
            self._push_spec()
        for _, fix in pending:
            fix["appended"] = True
        self._save_state()

    def _fix_section(self, pid: str, fix: dict, plan_text: str,
                     phases: list[Phase]) -> str:
        """A fix phase's section: its heading, its Target, the `Never print:`
        and `Review:` lines and the skills of the reviewed phases on that
        Target, and what it resolves."""
        target = fix["target"]
        mine = [p for p in phases
                if (self.state["phases"].get(p.id) or {}).get("target")
                == target]
        never = list(dict.fromkeys(path for p in mine
                                   for path in p.never_print or []))
        ledger = next((p.review for p in mine if p.review), None)
        skills = [name for name, _ in resolve_skills("\n".join(
            phase_section_text(plan_text, p.id) for p in mine))]
        review = f"review/code_review_r{fix['review']}.md"
        named = [*fix["ids"], *(fix.get("broadcast") or [])]
        what = (f"its findings {_join(named)}" if named
                else "its findings tagged blocking")
        lines = [f"### P{pid} — Resolve slice review {fix['review']}'s "
                 f"findings in {target}", "", f"Target: {target}"]
        if ledger:
            lines.append(f"Review: {ledger}")
        if never:
            lines.append("Never print: " + ", ".join(never))
        lines += ["", f"The driver appended this phase for slice review "
                      f"{fix['review']} (`{review}`): resolve {what} in "
                      f"`{target}`, under the review-fix contract. The next "
                      "slice review verifies them."]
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
            resolves=writer_resolves(ids), plan_path=self.plan_path,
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
        """The ids of slice review `n`'s findings tagged blocking, from its
        history row; empty where one has none or the row is missing."""
        for row in reversed(self.state.get("history", [])):
            if row.get("role") == "code-reviewer" and row.get("phase") is None \
                    and row.get("round") == n:
                ids = {str(f.get("id") or "").strip()
                       for f in row.get("findings") or []
                       if isinstance(f, dict)
                       and str(f.get("impact") or "").lower() == "blocking"}
                return set() if "" in ids else ids
        return set()

    def _landed_empty(self, pid: str) -> bool:
        """Whether phase `pid` landed nothing: a range on record whose
        trees are the same, the bookkeeping held out. No range on record
        is not empty — the flag is raised only on evidence."""
        landed = self.state["phases"].get(pid, {}).get("landed")
        if not isinstance(landed, dict) or not landed.get("head"):
            return False
        pathspec = self._bookkeeping_pathspec(Path(landed["root"]))
        return not self.git("diff", "--stat",
                            f"{landed['base']}..{landed['head']}",
                            *(["--", *pathspec] if pathspec else []),
                            root=Path(landed["root"]), check=False)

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
        (`_close_cycle`)."""
        rv["funded"] = {"review": n, "ids": list(funded)}
        if unfunded:
            rv["unfunded"] = [u for u in rv.get("unfunded") or []
                              if isinstance(u, dict) and u.get("review") != n]
            rv["unfunded"].append({"review": n, "outcome": outcome,
                                   "findings": list(unfunded), "why": why})
        self._save_state()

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
        stands in the plan (`_proceed_ruling`) — the answer the run-slice
        session writes, or one written before the review ran — and False
        otherwise."""
        ruling = self._proceed_ruling(n)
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
        review attached, and three courses — fix once more, go on, stop the
        slice. The review and its call stay on record (`question`), so the
        resume acts on the answer without reviewing again
        (`_answer_review_question`)."""
        listed = verdict.get("findings")
        rv["question"] = {
            "review": n, "round": k, "outcome": verdict.get("outcome"),
            "findings": listed if isinstance(listed, list) else [],
            "asked": [str(f.get("id") or "").strip() for f in call.asked],
            "unfunded": list(call.unfunded), "why": call.why,
            "subject": list(subject)}
        self._save_state()
        review = self.review_dir / f"code_review_r{n}.md"
        rel = review.relative_to(self.slice_dir).as_posix()
        attached = review.exists()
        named = "".join(f"\n- {f.get('id', '?')}: {f.get('summary', '')}"
                        for f in call.asked)
        self.log(f"slice review {n} goes to the operator: {call.why}")
        raise Bailout(
            "review_question", question=True, details=call.why + named,
            asks=[review_question_ask(n, k, call, rel, attached)],
            attach=[rel] if attached else [])

    def _answer_review_question(self, rv: dict) -> bool:
        """The operator's answer to the review question the run stopped on
        (`_ask_review`), acted on without reviewing again. A `proceed`
        ruling for the review closes its cycle with its findings recorded
        (`_proceed_ruled`): False, the slice goes on. Without one the answer
        is one further fix round: the review file tagged with the question,
        fix phases appended for the findings the question named — every
        finding tagged blocking where it named none — and True: the loop
        runs them, and the cycle's next round reviews them."""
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
        if self._proceed_ruled(rv, n, k, verdict, call):
            return False
        funded = tuple(i for i in asked.get("asked") or () if i)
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
        self._save_state()
        self.log(f"the operator funded one further fix round after slice "
                 f"review {n}; appending its fix phases")
        # the review after them opens with the resume's own why — it
        # follows the operator's answer — not the findings'
        self._append_fix_phases(rv, n, k, routes, broadcast)
        return True

    # -- the loop-tail gate sweep ---------------------------------------------
    # Slice 152 reached the completion consult with the manual known-red
    # ("owed to the doc phase"); the consult answered `complete`, the test
    # phase pushed to confirm, and CI failed a build the tree could never
    # pass. The sweep makes the tree's whole gate state a driver-run fact
    # BEFORE the loop-tail dispatches, so the fix-or-bail decision is made
    # at the consult — where it costs nothing — never at push time.

    def _sweep_targets(self) -> list[Path]:
        """The repos the loop-tail sweep covers: every repo in the run's
        `bases` record (spec repo excluded — nothing deploys from it) that
        carries a kc manifest. A repo without one has no deterministic
        gates to run."""
        return [root for root, _ in self._touched_roots()
                if (root / ".kubecoder" / "project.yaml").is_file()]

    def _ensure_gate_sweep(self) -> dict:
        """The current sweep record, running the sweep if the recorded one
        no longer describes the tree. Commit-stamped like the per-phase
        gate's green: the record is reused only while every swept repo's
        HEAD is exactly the swept commit — any movement (a consult
        committing mechanical residue, an appended phase merging) re-runs
        the whole sweep, so the report a dispatch consumes always describes
        the tree that dispatch sees. Interrupted mid-sweep there is simply
        no record yet; the next call re-runs it."""
        targets = self._sweep_targets()
        heads = self._sweep_heads(targets)
        sweep = self.state.get("gate_sweep")
        if sweep and sweep.get("commits") == heads \
                and not self._unruled_waivers(sweep):
            return sweep
        return self._run_gate_sweep(targets, heads)

    def _resweep_why(self, heads: dict) -> str | None:
        """The loop's own words for a sweep run again that no ruling says
        why of — a resume into the test phase over a moved tree: the repos
        that moved since the recorded sweep, or the waiver withdrawn since
        it. None with no sweep on record."""
        prev = self.state.get("gate_sweep")
        if not prev:
            return None
        commits = prev.get("commits") or {}
        moved = [Path(repo).name for repo, sha in heads.items()
                 if commits.get(repo) != sha]
        if moved:
            return (f"The tree moved in {', '.join(moved)} since gate sweep "
                    f"{prev.get('run')}")
        return f"A gate ruling gate sweep {prev.get('run')} waived was withdrawn"

    def _sweep_heads(self, targets: list[Path]) -> dict[str, str]:
        """Each sweep target's HEAD, keyed as a sweep record's `commits`
        keys it."""
        return {str(root): self.git("rev-parse", "HEAD", root=root)
                for root in targets}

    def _unruled_waivers(self, sweep: dict) -> bool:
        """Whether the record holds a WAIVED row no gate ruling covers any
        more — the operator withdrew it, so that suite is owed a run."""
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        return any(sweep_row_outcome(row) == "waived"
                   and self._covering(gates, row["repo"],
                                      row["component"]) is None
                   for row in sweep.get("results", []))

    def _run_gate_sweep(self, targets: list[Path], heads: dict) -> dict:
        """The sweep, run: its record set as `gate_sweep`, and kept whole in
        the run records as `sweeps/r<run>.json`."""
        n = self.state["sweep_runs"] = self.state.get("sweep_runs", 0) + 1
        self._save_state()
        started = _now_iso()
        self._progress_start("sweep", n,
                             "Gate sweep" + (f" {n}" if n >= 2 else ""),
                             track="check", why=self._resweep_why(heads))
        out_dir = self.slice_dir / "sweeps" / f"r{n}"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.announce(f"gate sweep r{n} (lint+build+test, "
                      f"{len(targets)} repo(s))")
        t0 = time.monotonic()
        results = []
        trees: dict[str, str] = {}
        gates = [(r, t) for r, t in self._current_rulings()
                 if r.kind == "gate"]
        for root in targets:
            # Read every root's manifest here, the invoking repo included:
            # a phase may have registered a component since the run started,
            # and a sweep that skipped it would leave it untested (#746).
            components = load_project_dirs(root)
            # A command a green of this run stands for is not run again
            # (AIWF-142): the sweep after a consult's commit, above all.
            tree = self._tree_now(root)
            if tree:
                trees[str(Path(root).resolve())] = tree
            ran: list[tuple[list[str], str, str]] = []
            for component, component_dir in components.items():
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
                    results.append(row)
            self._note_greens(root, tree, ran, f"sweep r{n}")
        duration_s = int(time.monotonic() - t0)
        # Red only on a red row: a row that ran nothing is not a failure,
        # and a sweep in which nothing ran at all proved nothing — it is not
        # green either.
        outcomes = [sweep_row_outcome(r) for r in results]
        outcome = ("red" if "red" in outcomes
                   else "green" if "green" in outcomes else "nothing_ran")
        self.state["gate_sweep"] = {
            "run": n, "commits": heads, "outcome": outcome,
            "green": outcome == "green", "ran_at": _now_iso(),
            "trees": trees, "results": results,
        }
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
        self._progress_done()
        self.announce(f"gate sweep r{n} → "
                      + ("RED (" + ", ".join(reds) + ")" if reds
                         else GATE_OUTCOME_LABELS[outcome].lower())
                      + f" ({duration_s}s)")
        return self.state["gate_sweep"]

    def _reused_sweep_row(self, root: Path, component: str, verb: str,
                          found: dict) -> dict:
        """A sweep row an earlier green of this run stands for
        (`_earlier_green`, AIWF-142): not run — its outcome and log those of
        the run it names in `reused`."""
        self.log(f"[sweep] {Path(root).name}/{component} {verb} → not run: "
                 f"{self._earlier_said(found)}")
        return {"repo": str(root), "component": component, "verb": verb,
                "outcome": found["outcome"],
                "green": found["outcome"] == "green", "log": found["log"],
                "duration_s": 0, "reused": found["run"]}

    def _waived_row(self, root: Path, component: str,
                    ruling: Ruling) -> dict:
        """A sweep `test` row a gate ruling covers: not run, recorded with
        the substitute the ruling names — neither green nor red."""
        self.log(f"[sweep] {root.name}/{component} test → WAIVED by plan.md's "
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
        (`_test_counts`, D7), where it counted any. `component_dir` is the
        component's directory as kc
        lists it — where the suite's own files are looked for first.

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
            outcome, tool = self._sweep_exec(argv, root, log_path)
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout",
                details=f"sweep `{' '.join(argv)}` in {root} exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        duration_s = int(time.monotonic() - t0)
        name = f"{root.name}/{component} {verb}"
        killed = (self._sweep_killed(name, began, log_path)
                  if outcome == "red" else [])
        self.log(f"[sweep] {name} → "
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
            row["rerun"] = self._rerun_sweep_test(argv, root, component,
                                                  component_dir, out_dir)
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
                f"warning: [sweep] {name}'s red not checked for a service "
                f"killed for memory — {why}"))
        return [{"name": k["name"], "kind": k["kind"],
                 "memoryLimit": k.get("memoryLimit")} for k in kills]

    def _sweep_exec(self, argv: list[str], root: Path,
                    log_path: Path) -> tuple[str, str | None]:
        """One sweep command's outcome and, for an `unrunnable` one, the
        missing tool — its output into `log_path`. A timeout propagates:
        the first run bails on it, a re-run records it."""
        with open(log_path, "w") as log_file:
            returncode = self._gate_exec(argv, root, log_file)
        # rc 2 is kc's usage error — the component name came from kc's own
        # project list, so that is a driver bug, not a red suite.
        if returncode == 2:
            raise Bailout(
                "protocol_failure",
                details=f"sweep `{' '.join(argv)}` in {root} rejected its "
                        f"arguments (output in {log_path})")
        outcome = kc_outcome(returncode)
        tool = unavailable_tool(log_path) if outcome == "red" else None
        return ("unrunnable" if tool is not None else outcome), tool

    def _rerun_sweep_test(self, argv: list[str], root: Path, component: str,
                          component_dir: Path | None, out_dir: Path) -> dict:
        """A red sweep `test` row's one re-run (AIWF-94): the same command,
        the whole component again — `kc project test` takes no argument
        that narrows it to the failures, and the driver never reads the
        manifest to build one. Its outcome marks the row (`rerun_mark`);
        the row stays red whatever it is, since a flake can be a real bug.
        A re-run that times out records that as its outcome and bails
        nothing — the first run's red already stands; its rc 2 is the
        driver bug it always is."""
        log_path = out_dir / f"{root.name}_{component}_test_rerun.log"
        snapshot = self._results_snapshot(root, component_dir)
        t0 = time.monotonic()
        tool = None
        try:
            outcome, tool = self._sweep_exec(argv, root, log_path)
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        duration_s = int(time.monotonic() - t0)
        rerun = {"outcome": outcome, "log": str(log_path),
                 "duration_s": duration_s}
        if tool is not None:
            rerun["tool"] = tool
        self.log(f"[sweep] {root.name}/{component} test → RED "
                 f"({rerun_mark({'rerun': rerun})}) after its re-run "
                 f"({duration_s}s)"
                 + (f" — cexec tool `{tool}` is not in this environment"
                    if tool else ""))
        rerun["artifacts"] = self._keep_test_artifacts(
            snapshot, root, component, component_dir, out_dir,
            red=outcome == "red", suffix="_rerun")
        return rerun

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
                self.log(f"[sweep] {name}: {src} not copied ({e})")
        if red and component_dir is not None:
            dest = out_dir / f"{base}_{TEST_RESULTS_DIR}{suffix}"
            if self._copy_test_results(
                    f"[sweep] {name}", Path(component_dir) / TEST_RESULTS_DIR,
                    dest, snapshot["tree_before"], since_ns):
                kept.append(str(dest))
        if kept:
            self.log(f"[sweep] {name}: copied "
                     + ", ".join(Path(p).name for p in kept))
        return kept

    def _copy_test_results(self, label: str, src: Path, dest: Path,
                           before: dict, since_ns: int) -> bool:
        """A `test-results/` folder's fresh files copied into `dest` within
        TEST_RESULTS_DIR_CAP (`copy_fresh_tree`) — a sweep `test` row's and
        a red phase-gate test's alike — with what the cap left out and what
        could not be copied logged under `label`: whether it copied any."""
        copied, over, over_bytes, failed = copy_fresh_tree(
            src, dest, before, since_ns, TEST_RESULTS_DIR_CAP)
        if over:
            self.log(f"{label}: {src} is over the "
                     f"{TEST_RESULTS_DIR_CAP / 2**20:g} MB cap — "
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
        `commits`, a red `test` row no ruling covers is `flake` where the
        test-fixer could not settle its suite on that commit
        (`_noted_flake`, AIWF-141) — red, and noted, as an accepted row is."""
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
                if row["verb"] == "test" \
                        and self._noted_flake(row, commits) is not None:
                    out.append(("flake", None))
                    continue
            out.append((raw, None))
        return out

    def _noted_flake(self, row: dict, commits: dict | None) -> dict | None:
        """The record (`state["flakes"]`) of a flake the test-fixer could not
        settle in this row's suite, noted on the commit the row ran on — or
        None. A later commit in that repo is a tree nobody judged a flake
        on, so its red is a red, and so is a red the fixer placed in the
        slice (`_placed_in_slice`): that is no flake on any commit."""
        head = (commits or {}).get(row["repo"])
        if head is None:
            return None
        return next((rec for rec in reversed(self.state.get("flakes") or [])
                     if rec.get("outcome") is not None
                     and not rec.get("settled")
                     and rec.get("placed") != "in_slice"
                     and rec.get("repo") == row["repo"]
                     and rec.get("component") == row["component"]
                     and rec.get("head") == head), None)

    def _placed_in_slice(self, row: dict) -> dict | None:
        """The last record (`state["flakes"]`) of a round in which the
        test-fixer measured this row's suite red in the slice's own work
        (AIWF-294) — or None. It holds for the run, not for one commit:
        the measurement says the slice's work makes those tests fail, and
        the fixer has one round per suite per run, so a `flake` answer on
        that suite later would be judged by no measurement at all."""
        return next((rec for rec in reversed(self.state.get("flakes") or [])
                     if rec.get("placed") == "in_slice"
                     and not rec.get("settled")
                     and rec.get("repo") == row["repo"]
                     and rec.get("component") == row["component"]), None)

    @staticmethod
    def _row_label(row: dict, outcome: str, ruling: Ruling | None,
                   flake: dict | None = None) -> str:
        """A row's label in the sweep block. A red row carries its re-run's
        mark — `RED (reproduced)`, `RED (flaky: passed on re-run)` — where
        it has one, under a ruling too; a row recorded before red rows
        re-ran reads plain `RED`. A red row a container's kill cut short
        reads the kill in place of a mark — `RED: postgres OOMKilled at
        512Mi`, `RED: modern-app tool container lost mid-run` (`killed_label`,
        AIWF-259). A `flake` row names the close-out entry its record
        (`flake`) asks for the card in."""
        mark = rerun_mark(row)
        killed = row.get("killed")
        red = (killed_label(killed) if killed else
               GATE_OUTCOME_LABELS["red"] + (f" ({mark})" if mark else ""))
        if outcome == "accepted":
            return f"{red}, accepted by ruling ({ruling.why})"
        if outcome == "flake":
            entry = (flake or {}).get("entry")
            return (f"{red}, an unsettled flake"
                    + (f" (close-out {entry})" if entry else ""))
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

    def _kept_lines(self, row: dict) -> list[str]:
        """A RED row's sub-lines in the sweep block: its re-run's log and
        the copies both runs kept — none for a row recorded without them —
        and the test-fixer's measurement where it placed the suite's red in
        the slice (`_placed_in_slice`)."""
        rerun = row.get("rerun") or {}
        kept = [*(row.get("artifacts") or []), *(rerun.get("artifacts") or [])]
        lines = []
        if rerun.get("log"):
            lines.append(f"    - re-run: {rerun['log']}")
        if kept:
            lines.append(f"    - copied: {', '.join(kept)}")
        rec = self._placed_in_slice(row) if row["verb"] == "test" else None
        if rec is not None:
            n = rec.get("round")
            lines.append(
                f"    - the test-fixer's measurement (r{n}, "
                f"{self.slice_dir / f'test_fixer_result_r{n}.json'}): red "
                "in this slice's work — "
                + " ".join((rec.get("summary") or "(no summary)").split()))
        return lines

    def _sweep_block(self, sweep: dict, green_stance: str,
                     red_stance: str) -> str:
        """The report as a dispatch carries it — every row with its log
        path, then the stance the caller's dispatch takes on it. A sweep in
        which nothing ran takes the unverified stance, rows or none. The
        stance follows the rows as the rulings leave them: red only on a red
        no ruling covers."""
        if not sweep["results"]:
            rows, stance = "- (nothing ran)", SWEEP_STANCE_NONE
        else:
            commits = sweep["commits"]
            ruled = self._ruled_rows(sweep["results"], commits)
            lines = []
            for repo, sha in commits.items():
                lines.append(f"- {Path(repo).name} @ {sha[:12]}:")
                for r, (outcome, ruling) in zip(sweep["results"], ruled,
                                                strict=True):
                    if r["repo"] != repo:
                        continue
                    flake = (self._noted_flake(r, commits)
                             if outcome == "flake" else None)
                    lines.append(f"  - {r['component']} {r['verb']} → "
                                 f"{self._row_label(r, outcome, ruling, flake)}"
                                 + (f" — {r['log']}" if r.get("log") else ""))
                    if outcome == "red":
                        lines.extend(self._kept_lines(r))
            rows = "\n".join(lines)
            outcomes = [outcome for outcome, _ in ruled]
            outcome = ("red" if "red" in outcomes
                       else "green" if "green" in outcomes else "nothing_ran")
            ruled_any = any(o in ("waived", "accepted") for o in outcomes)
            flake_any = "flake" in outcomes
            every_row = (SWEEP_EVERY_UNMARKED_ROW if flake_any
                         else SWEEP_EVERY_UNRULED_ROW if ruled_any
                         else SWEEP_EVERY_ROW)
            stance = {"green": green_stance.format(every_row=every_row),
                      "red": red_stance,
                      "nothing_ran": SWEEP_STANCE_NONE}[outcome]
            if any(o == "red" and r.get("rerun") for r, (o, _)
                   in zip(sweep["results"], ruled, strict=True)):
                stance += "\n\n" + SWEEP_RERUN_NOTE.format(
                    results_name=TEST_RESULTS_NAME,
                    results_dir=TEST_RESULTS_DIR)
            if ruled_any:
                stance += "\n\n" + SWEEP_RULINGS_NOTE
            if flake_any:
                stance += "\n\n" + SWEEP_FLAKE_NOTE
            if any(o == "red" and r["verb"] == "test"
                   and self._placed_in_slice(r) is not None
                   for r, (o, _) in zip(sweep["results"], ruled, strict=True)):
                stance += "\n\n" + SWEEP_IN_SLICE_NOTE
            if "unrunnable" in outcomes:
                stance += "\n\n" + SWEEP_UNRUNNABLE_NOTE
            if any(o == "red" and r.get("killed") for r, (o, _)
                   in zip(sweep["results"], ruled, strict=True)):
                stance += "\n\n" + SWEEP_KILLED_NOTE
            for o, ruling in ruled:
                if ruling is not None and o in ("waived", "accepted"):
                    self._report_ruling(ruling, "sweep")
        return SWEEP_BLOCK.format(rows=rows, stance=stance)

    # -- follow-up generations ----------------------------------------------

    def _generation_bar(self) -> str:
        """The bar for the NEXT append generation; exhausting it is the
        caller's bail."""
        bar = GENERATION_BARS[min(self.state["generation"] + 1,
                                  GENERATION_CAP)].format(cap=GENERATION_CAP)
        return f"{bar}\n\n{GENERATION_RIDER}"

    def _spend_generation(self, source: str) -> None:
        """A consult/test pass appended phases: spend a generation, or bail
        to the operator when a third one is pending."""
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

    def _push_owed_block(self) -> str:
        """The close-out entries that may describe what the push after the
        completion consult must not carry, as PUSH_OWED_BLOCK with its
        trailing blank line — empty when there are none, so the situation
        reads as it did without them. A report that cannot be read is
        logged and carries no block: the consult never stops over it."""
        try:
            owed = owed_before_push(self.slice_dir)
        except ReportError as e:
            self.log(f"close-out not read for what is owed before the push ({e})")
            return ""
        if not owed:
            return ""
        ids = [entry["id"] for entry, _ in owed]
        noun = "entry" if len(ids) == 1 else "entries"
        self.log(f"completion consult: {len(ids)} close-out {noun} owed before "
                 f"the push: {', '.join(ids)}")
        rows = "\n".join(f"- {entry['id']} — {entry.get('headline', '')} "
                         f"({'; '.join(reasons)})" for entry, reasons in owed)
        return PUSH_OWED_BLOCK.format(rows=rows) + "\n\n"

    def _test_owed_block(self) -> str:
        """The close-out entries due before the test phase, each block with
        its trailing blank line: those that say a criterion of this slice is
        worded wrong as TEST_OWED_BLOCK, then the actions among them — the
        operator's preconditions for the phase — as TEST_PRECONDITION_BLOCK.
        Empty when there are none, and where the project runs no test phase,
        which leaves them to the wrap-up. A report that cannot be read is
        logged and carries no block, as with _push_owed_block."""
        if not self.cfg.test_phase:
            return ""
        try:
            owed = owed_before_test(self.slice_dir)
        except ReportError as e:
            self.log(f"close-out not read for what to fix before the test phase ({e})")
            return ""
        actions = [entry for entry, _ in owed if entry.get("kind") == "action"]
        wording = [(entry, criteria) for entry, criteria in owed
                   if entry.get("kind") != "action"]
        out = ""
        if wording:
            ids = [entry["id"] for entry, _ in wording]
            noun = "entry" if len(ids) == 1 else "entries"
            self.log(f"completion consult: {len(ids)} close-out {noun} to fix before "
                     f"the test phase: {', '.join(ids)}")
            rows = "\n".join(f"- {entry['id']} — {entry.get('headline', '')} "
                             f"({', '.join(criteria)})" for entry, criteria in wording)
            out += TEST_OWED_BLOCK.format(verification_path=self.verification_path,
                                          rows=rows) + "\n\n"
        if actions:
            ids = [entry["id"] for entry in actions]
            what = ("action as a precondition" if len(ids) == 1
                    else "actions as preconditions")
            self.log(f"completion consult: {len(ids)} close-out {what} of the test "
                     f"phase: {', '.join(ids)}")
            rows = "\n".join(
                f"- {entry['id']} — {entry.get('headline', '')}"
                + (f" (check: {entry['check']})" if entry.get("check") else "")
                for entry in actions)
            out += TEST_PRECONDITION_BLOCK.format(rows=rows) + "\n\n"
        return out

    def _completion_consult(self) -> bool:
        """After all phases are done: one fresh consult — 'does the plan
        describe outstanding work?' — carrying the loop-tail sweep and the
        close-out entries owed before the push and before the test phase.
        True → loop again: phases were appended, or the consult's own commit
        turned the sweep red (`_resweep_after_complete`).

        A `complete` is put in state.json (`consult_complete`) before
        anything else runs, and a resume that finds it, on the plan it was
        given, dispatches no consult: the answer stands. Called only once
        `_run_phases` found nothing unfinished, so the plan is unchanged
        exactly while its phase ids are those the consult judged. PilotApp
        slice 008: consult 2 answered `complete` with a one-line comment fix
        committed, the driver was killed in the re-sweep, and the resume
        re-entered here — a full sweep, then a third consult on the same
        plan, which answered the same `complete`.

        `flake` is offered where every red row of the sweep is a `test` row
        (`_flake_rows`, AIWF-141): a `complete` whose red rows the consult
        judged flakes or test races. It is recorded the same way, with those
        rows and the consult's summary as `flakes`, and the test-fixer takes
        them (`_settle_flakes`) — a resume too, for a row it has not finished
        — before the re-sweep; the consult's step stays active through its
        rounds. A row the fixer measured as the slice's own drops the answer
        and loops to a fresh consult instead (`_flake_in_slice`)."""
        self.state["run_phase"] = "consult"
        self._save_state()
        if not self._consult_already_complete():
            sweep = self._ensure_gate_sweep()
            n = self._completion_consults() + 1
            self._progress_start(
                "consult", n,
                "Completion consult" + (f" {n}" if n >= 2 else ""),
                track="check", after="sweep")
            actions = {
                "complete": "the plan describes no outstanding work",
                "appended": "you appended phases for outstanding work "
                            "that clears the bar; the loop re-enters",
                "bail": "something is wrong enough to stop the slice",
            }
            sweep_block = self._sweep_block(sweep, SWEEP_STANCE_CONSULT_GREEN,
                                            SWEEP_STANCE_CONSULT_RED)
            flaky = self._flake_rows(sweep)
            if flaky:
                sweep_block += "\n\n" + SWEEP_FLAKE_ROUTE
                actions["flake"] = (
                    "the plan describes no outstanding work, and every RED "
                    "row is a flake or a test race (above): the test-fixer "
                    "takes them, and the run goes on as after `complete`")
            choice, session = self._consult(
                "completion",
                COMPLETION_CONSULT_SITUATION.format(
                    verification_path=self.verification_path,
                    plan_path=self.plan_path,
                    sweep_block=sweep_block,
                    push_owed_block=self._push_owed_block(),
                    test_owed_block=self._test_owed_block(),
                    generation_bar=self._generation_bar(),
                    verdicts_block=(
                        "" if self.cfg.test_phase else
                        COMPLETION_VERDICTS_BLOCK.format(
                            verification_path=self.verification_path))),
                actions,
                [self.plan_path, self.verification_path],
            )
            if choice["outcome"] == "appended":
                self._progress_done()
                self._after_session_plan_check()
                if self._has_unfinished_phase():
                    self._why_next("check", pilot_progress.clip_why(
                        choice.get("why")) or ("The completion consult "
                                               "appended "
                                               + self._unfinished_ids()))
                    self._spend_generation("the completion consult")
                    return True
                self.log("consult answered `appended` but no unfinished "
                         "phase exists — treating as complete")
            # With no test phase this answer is what goes on to the push and
            # the doc phase, so its verdicts are checked before it is put on
            # record, inside the consult's step: a resume that finds the
            # record is past the check.
            if not self.cfg.test_phase:
                self._assert_verdicts(session, "consult",
                                      "[consult: completion]",
                                      "the completion consult")
            if choice["outcome"] == "complete":
                self._progress_done()
            self.state["consult_complete"] = {
                "consult": self.state.get("consult_seq"),
                "phases": list(self.state.get("known_phases") or []),
                "sweep": sweep.get("run")}
            why = pilot_progress.clip_why(choice.get("why"))
            if why is not None:
                self.state["consult_complete"]["why"] = why
            if choice["outcome"] == "flake":
                self.state["consult_complete"]["flakes"] = {
                    "rows": flaky, "diagnosis": choice.get("summary", "")}
            self._save_state()
        self._settle_flakes()
        if self._flake_in_slice():
            return True
        return self._resweep_after_complete()

    def _completion_consults(self) -> int:
        """The completion consults answered so far — the consult rows of no
        phase (an older run's review-funding consult carries its phase), a
        session-limit wait aside. One a kill cut off left no row, so its redispatch keeps
        its step."""
        return sum(1 for row in self.state.get("history", [])
                   if row.get("role") == "consult" and row.get("phase") is None
                   and row.get("outcome") != "session_limit")

    def _consult_already_complete(self) -> bool:
        """Whether the completion consult already answered `complete` on the
        plan as it stands. A record from before the plan gained a phase is
        dropped; a state without one (a run older than the record) is
        dispatched as it always was."""
        done = self.state.get("consult_complete")
        if not isinstance(done, dict):
            return False
        if done.get("phases") != self.state.get("known_phases"):
            self.state.pop("consult_complete")
            self._save_state()
            return False
        self.log(f"the completion consult already answered "
                 f"`{self._complete_answer(done)}` "
                 f"(consult {done.get('consult')}) and the plan has gained "
                 "nothing since — not dispatched again")
        return True

    @staticmethod
    def _complete_answer(done: dict) -> str:
        """The answer a `consult_complete` record holds, as the log names
        it: `flake` where it carries the rows the consult judged flakes."""
        return "flake" if done.get("flakes") else "complete"

    def _flake_in_slice(self) -> bool:
        """After a `flake`: True where the test-fixer measured a row's red in
        the slice's own work (AIWF-294), the answer dropped so the loop
        hands a fresh completion consult the sweep, that row red with the
        measurement under it and `flake` not offered on it
        (`_placed_in_slice`). The measurement outweighs the consult's
        diagnosis: PilotApp slice 039's product regression, ruled a flake,
        went out with the branch, its card request never filed. No
        generation is spent — the `flake` spent none — and the fresh
        consult's `appended` spends one, as any does. A resume finds the
        records and drops the answer the same way."""
        done = self.state.get("consult_complete") or {}
        if not done.get("flakes"):
            return False
        placed = [rec for rec in self.state.get("flakes") or []
                  if rec.get("consult") == done.get("consult")
                  and rec.get("placed") == "in_slice"
                  and not rec.get("settled")]
        if not placed:
            return False
        names = ", ".join(f"{Path(rec['repo']).name}/{rec['component']}"
                          for rec in placed)
        self.log(f"the test-fixer measured {names} red in this slice's work "
                 "— the consult's `flake` is dropped, and a fresh completion "
                 "consult is handed the measurement")
        self._why_next("check", f"The test-fixer measured {names} red in "
                       "this slice's work, not a flake")
        self.state.pop("consult_complete")
        self._save_state()
        return True

    def _resweep_after_complete(self) -> bool:
        """After a `complete`: the sweep again where the consult's session
        moved a swept HEAD — GENERATION_RIDER has it commit mechanical
        residue — before the test phase or, with none, before the driver's
        push and the doc phase. Before this, a project with no test phase
        pushed that commit unswept (`_test_phase_under_lock` sweeps only
        where there is one), and the doc gate saw it after the push, in the
        primary repo alone.

        Green, or nothing ran: the run goes on with no new consult. Red:
        True, the record dropped, so the loop hands a fresh completion
        consult the red sweep, as a red loop-tail sweep always is
        (SWEEP_STANCE_CONSULT_RED). No generation is spent — `complete`
        spends none — so that consult's bar is the one this consult had. A
        sweep the consult was itself handed is never a reason for another:
        a `complete` over a red that commits nothing goes on, as it always
        did, to a test phase handed the red.

        After a `flake` the same, the test-fixer's commits among those that
        moved a HEAD (`_settle_flakes`); a red row it could not settle is
        `flake`, not red, on the commit it was noted on (`_ruled_rows`)."""
        done = self.state["consult_complete"]
        answer = self._complete_answer(done)
        after = ("the test phase" if self.cfg.test_phase
                 else "the push and the doc phase")
        swept = (self.state.get("gate_sweep") or {}).get("commits") or {}
        moved = [Path(repo).name for repo, sha
                 in self._sweep_heads(self._sweep_targets()).items()
                 if swept.get(repo) != sha]
        if moved:
            self.log(("the completion consult answered `complete` with a "
                      "commit" if answer == "complete" else
                      "the completion consult's `flake` and the test-fixer "
                      "left commits")
                     + f" in {', '.join(moved)} — re-sweeping before "
                     f"{after}")
            self._why_next("check", done.get("why") or (
                (f"The completion consult committed in {', '.join(moved)}"
                 if answer == "complete" else
                 f"The test-fixer committed in {', '.join(moved)} after the "
                 "consult's flake ruling") + ", so the sweep runs again"))
        sweep = self._ensure_gate_sweep()
        if sweep.get("run") == done.get("sweep"):
            return False
        outcomes = [o for o, _ in self._ruled_rows(sweep["results"],
                                                   sweep.get("commits"))]
        if "red" not in outcomes:
            self.log(f"gate sweep r{sweep.get('run')} after the consult's "
                     f"`{answer}` → "
                     + GATE_OUTCOME_LABELS["green" if "green" in outcomes
                                           else "nothing_ran"]
                     + f" — on to {after}, no new consult")
            return False
        self.log(f"gate sweep r{sweep.get('run')} after the consult's "
                 f"`{answer}` → RED — a fresh completion consult is handed "
                 "it; no generation spent")
        self.state.pop("consult_complete")
        self._save_state()
        return True

    # -- a flake in the sweep: the test-fixer's measurement routes it --------
    # PilotApp slice 027: the frontend sweep was red twice on a spec a phase
    # had already seen fail 2 times in 15, the completion consult found "a
    # test race, not a product bug" — and appended P9 for it: two writer and
    # review rounds and a second full sweep, 72 minutes. A red the
    # consult judges a flake now goes to the test-fixer inside the consult's
    # step (AIWF-141). One it measures as older than the slice and cannot
    # settle, or cannot place, becomes a card request in the close-out
    # report, its sweep row noted, and no phase is appended. One it measures
    # as the slice's own goes to a fresh consult as a red that owes a phase
    # (AIWF-294): slice 039's product regression went out with the branch,
    # its card request never filed.

    def _flake_rows(self, sweep: dict) -> list[dict]:
        """The rows a `flake` answer hands the test-fixer: every red row of
        the sweep as the rulings and the noted flakes leave it — none unless
        each is a `test` row, since a red lint or build is no flake, none
        while any names a container's kill (AIWF-259): the fixer is never
        sent at a memory limit, and none while any is in a suite the fixer
        placed in the slice (`_placed_in_slice`, AIWF-294)."""
        ruled = self._ruled_rows(sweep["results"], sweep.get("commits"))
        reds = [row for row, (outcome, _) in zip(sweep["results"], ruled,
                                                 strict=True)
                if outcome == "red"]
        if not reds or any(row["verb"] != "test" or row.get("killed")
                           or self._placed_in_slice(row) is not None
                           for row in reds):
            return []
        return reds

    def _settle_flakes(self) -> None:
        """The test-fixer on each row the consult's `flake` named, in order
        (`_settle_flake`), and the consult's step, which a `flake` left
        active, done after them. A resume finishes the row it was on and
        passes over those done; a record without `flakes` has nothing here.

        A row the fixer could not settle is noted on the HEAD its repo has
        once every row is through — the tree the re-sweep runs on — so that
        a fixer's commit for another suite in that repo does not leave the
        note behind it."""
        done = self.state.get("consult_complete") or {}
        flakes = done.get("flakes")
        if not flakes:
            return
        worked = [self._settle_flake(row, done, flakes.get("diagnosis", ""))
                  for row in flakes.get("rows") or []]
        for rec in self.state.get("flakes") or []:
            if rec.get("consult") == done.get("consult") \
                    and not rec.get("settled"):
                rec["head"] = self.git("rev-parse", "HEAD",
                                       root=Path(rec["repo"]))
        self._save_state()
        if any(worked):
            self._progress_done()

    def _settle_flake(self, row: dict, done: dict, diagnosis: str) -> bool:
        """One row a `flake` answer named: True when it was worked now,
        False when a record of this consult already settles or notes it.

        Its record goes into `state["flakes"]` before the round, with the
        round's number and the repo's HEAD, so a resume reattaches to the
        same round and still knows whether the fixer committed. The round
        over, the record takes the commits the fixer's verdict reported
        (`_record_commits`), the only ones the doc diff credits it with
        (AIWF-285); `head_before` and `head` are the settling's alone.

        One round per suite per run: a suite the fixer already had is not
        dispatched again. Settled is a `clean` that moved the repo's HEAD.
        Anything else is a red the fixer did not settle, routed by where
        its verdict's `placed` says its measurement put it: `in_slice` is
        the slice's own bug, no flake, and gets no entry — a fresh consult
        is handed it (`_flake_in_slice`, AIWF-294); `before_slice`,
        `unplaced`, no `placed` at all, or a suite already had is a flake
        the fixer could not settle, entered once per suite in the close-out
        report as a card request (`_report_flake`)."""
        records = self.state.setdefault("flakes", [])
        suite = (row["repo"], row["component"])
        consult = done.get("consult")
        rec = next((r for r in records if r.get("consult") == consult
                    and (r.get("repo"), r.get("component")) == suite), None)
        if rec is not None and rec.get("outcome") is not None:
            return False
        prior = [r for r in records if r is not rec
                 and (r.get("repo"), r.get("component")) == suite]
        had = [r for r in prior if r.get("round") is not None]
        root = Path(row["repo"])
        name = f"{root.name}/{row['component']} test"
        if rec is None:
            rec = {"repo": row["repo"], "component": row["component"],
                   "consult": consult, "sweep": done.get("sweep"),
                   "round": None, "outcome": None}
            if not had:
                rec["round"] = self.state["test_fixer_rounds"] = \
                    self.state.get("test_fixer_rounds", 0) + 1
                rec["head_before"] = self.git("rev-parse", "HEAD", root=root)
            records.append(rec)
            self._save_state()
        if rec["round"] is None:
            last = had[-1]
            self.log(f"[test-fixer] {name}: the test-fixer had its round on "
                     f"this suite already (r{last['round']}, "
                     f"`{last['outcome']}`) — not dispatched again")
            rec["outcome"] = "not_dispatched"
            settled = False
        else:
            verdict = self._test_fixer_round(row, rec["round"], diagnosis)
            self._record_commits(rec, verdict)
            rec["outcome"] = verdict.get("outcome", "blocked")
            rec["summary"] = verdict.get("summary", "")
            placed = verdict.get("placed")
            rec["placed"] = (placed if placed in FLAKE_PLACEMENTS
                             else "unplaced")
            moved = self.git("rev-parse", "HEAD", root=root) \
                != rec.get("head_before")
            settled = rec["outcome"] == "clean" and moved
            if rec["outcome"] == "clean" and not moved:
                self.log(f"[test-fixer] {name}: `clean` with no commit in "
                         f"{root.name} — not settled")
        rec["settled"] = settled
        rec["head"] = self.git("rev-parse", "HEAD", root=root)
        if settled:
            self.log(f"[test-fixer] {name}: settled — the re-sweep runs on "
                     "its commit")
        elif rec.get("placed") == "in_slice":
            self.log(f"[test-fixer] {name}: measured red in this slice's "
                     "work — no flake and no card; the row stays red and owes "
                     "a phase")
        else:
            rec["entry"] = (next((r["entry"] for r in reversed(prior)
                                  if r.get("entry")), None)
                            or self._report_flake(row, rec, diagnosis, had))
            self.log(f"[test-fixer] {name}: not settled — "
                     + (f"close-out {rec['entry']} asks for its card"
                        if rec["entry"] else "no close-out entry written")
                     + "; the row stays red, noted, and no phase is "
                     "appended")
        self._save_state()
        return True

    def _test_fixer_round(self, row: dict, r: int, diagnosis: str) -> dict:
        """The test-fixer's round `r` on a sweep row, in the row's repo on
        the branch the sweep ran on: its verdict, after the tree is checked
        committed (`_ensure_committed`)."""
        root = Path(row["repo"])
        verdict_path = self.slice_dir / f"test_fixer_result_r{r}.json"
        base = (self.state.get("bases") or {}).get(row["repo"]) \
            or self._current_branch(root)
        start = self._slice_start(root)
        before = (FLAKE_BEFORE_KNOWN.format(sha=start, base_branch=base)
                  if start else FLAKE_BEFORE_UNKNOWN.format(base_branch=base))
        verdict, session = self._spawn(
            "test-fixer",
            FLAKE_FIX_PROMPT.format(
                slice_name=self.slice_name,
                diagnosis=diagnosis.strip() or "(the consult gave none)",
                command=f"kc project test --project {row['component']}",
                root=root, base_branch=base, before=before,
                evidence="\n".join(self._flake_evidence(row)),
                verdict_path=verdict_path),
            root, verdict_path, None, r, agent="test-fixer",
            display="test-fixer")
        return self._ensure_committed(None, "test-fixer", session, root,
                                      verdict, verdict_path) or verdict

    @staticmethod
    def _flake_evidence(row: dict) -> list[str]:
        """A sweep row's logs and kept files, as the test-fixer's dispatch
        and the close-out entry list them."""
        rerun = row.get("rerun") or {}
        lines = [f"- the sweep's run: {row.get('log')}"]
        if rerun.get("log"):
            lines.append(f"- its re-run ({rerun_mark(row)}): {rerun['log']}")
        kept = [*(row.get("artifacts") or []), *(rerun.get("artifacts") or [])]
        if kept:
            lines.append(f"- copied: {', '.join(kept)}")
        return lines

    def _report_flake(self, row: dict, rec: dict, diagnosis: str,
                      had: list[dict]) -> str | None:
        """The close-out entry of a flake the test-fixer could not settle:
        a defect of the suite, labelled FLAKE_LABELS so the fix table closes
        it — loud on an ordinary condition — and its `card:` proposal makes
        it a card request instead (close_out.table_route)."""
        root = Path(row["repo"])
        suite = f"{root.name}/{row['component']}"
        if rec.get("round") is None:
            last = had[-1]
            fixer = (f"The test-fixer had its round on this suite already "
                     f"(r{last['round']}, `{last['outcome']}`), and the "
                     f"suite went red again in gate sweep r{rec['sweep']}. "
                     f"Its hand-back: {last.get('summary') or '(none)'}")
        elif rec["outcome"] == "clean":
            fixer = (f"The test-fixer's round (r{rec['round']}) answered "
                     f"`clean` and committed nothing: "
                     f"{rec.get('summary') or '(no summary)'}")
        else:
            fixer = (f"The test-fixer's round (r{rec['round']}) answered "
                     f"`{rec['outcome']}`: "
                     f"{rec.get('summary') or '(no summary)'}")
        body = (f"The completion consult (consult {rec['consult']}) judged "
                f"the red of `kc project test --project {row['component']}` "
                f"in {root.name}, in gate sweep r{rec['sweep']}, a flake or a "
                f"test race in the tests, not the product: "
                f"{diagnosis.strip() or '(no reasoning given)'}\n\n{fixer}\n\n"
                + "\n".join(self._flake_evidence(row)))
        return self._report(
            "defect",
            f"{suite}'s tests are flaky, and the test-fixer could not make "
            "them deterministic",
            body,
            consequence="the suite can go red at random — in a sweep, a "
                        "phase gate or CI — until those tests are "
                        "deterministic; this run went on past it, its sweep "
                        "row red and noted.",
            provenance=f"witnessed — gate sweep r{rec['sweep']}, consult "
                       f"{rec['consult']}"
                       + (f", test-fixer r{rec['round']}"
                          if rec.get("round") is not None else ""),
            proposal=f"card: make the flaky tests of {suite} deterministic, "
                     "starting from the consult's diagnosis and the "
                     "test-fixer's hand-back above",
            labels={**FLAKE_LABELS, "repo": root.name})

    def _test_phase(self) -> bool:
        """The test phase, inside the loop: 'read the slice-testing-strategy
        doc and execute'. True → blocking findings were appended as phases,
        loop again. A round a crash interrupted keeps its number — a second
        one would look for its verdict under a name the finished round never
        wrote, and re-run the whole verification — and its record for the
        doc diff (`_base_dispatch`).

        That record takes the commits the round's verdict reported, whatever
        its outcome, and takes them again from the verdict file once the
        push check is over (`_pushed_and_recorded`): its nudges resume the
        same session, and a commit one makes — a rebase's, a fix's — goes
        into the same file (AIWF-285)."""
        self.state["run_phase"] = "test"
        pending = self._reattach_round("test-agent", None)
        if pending is None:
            self.state["test_rounds"] = self.state.get("test_rounds", 0) + 1
        self._save_state()
        r = self.state["test_rounds"] if pending is None else pending
        test_plan_doc = self.cfg.test_strategy
        if not test_plan_doc:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} runs the test phase but names no "
                        "`test_phase.strategy` — it has no procedure doc to "
                        "execute")
        base = self._base_branch(self.repo_root)
        # The test session works across every repo the slice touched — it
        # pushes them and verifies what the push deployed — so all of them
        # are refreshed, not just the one it spawns in.
        for root, _ in self._touched_roots():
            self._fetch_origin(root)
        verdict_path = self.slice_dir / f"test_phase_result_r{r}.json"
        prd_line, prd_rulings = self._prd_line()
        for ruling in prd_rulings:
            self._report_ruling(ruling, "test-phase dispatch")
        # Its push check's nudges are the round's step too.
        self._progress_start("test", r,
                             "Test phase" + (f" {r}" if r >= 2 else ""),
                             track="test")
        # The round's commits, for the doc diff: those its verdict reports.
        record = self._base_dispatch("test-agent", r)
        verdict, session = self._spawn(
            "test-agent",
            TEST_PHASE_PROMPT.format(
                slice_name=self.slice_name, base_branch=base,
                test_plan_doc=test_plan_doc, slice_dir=self.slice_dir,
                plan_path=self.plan_path,
                verification_path=self.verification_path,
                close_out_line=dispatch_line(self.report_path),
                prd_line=prd_line,
                starts_line=self._starts_line(),
                hold_block=self._hold_block(),
                push_line=(PUSH_CHECK_LINE.format(cap=PUSH_NUDGE_CAP)
                           if self._push_on() else ""),
                rulings_block=self._rulings_block(),
                sweep_block=self._sweep_block(self.state["gate_sweep"],
                                              SWEEP_STANCE_TEST_GREEN,
                                              SWEEP_STANCE_TEST_RED),
                generation_bar=self._generation_bar(),
                verdict_path=verdict_path),
            self.repo_root, verdict_path, None, r, agent="test-agent",
            display="test-phase",
        )
        self._record_commits(record, verdict)
        if verdict["outcome"] == "blocked":
            raise Bailout("blocked", details=verdict.get("summary", ""))
        # An act outside the run, the operator's (exit 4): the resume
        # re-runs the test phase, as after a `blocked`.
        if verdict["outcome"] == "action":
            raise Bailout("run_action", question=True,
                          details=verdict.get("summary", ""),
                          asks=[run_action_ask(verdict, "test agent")])
        if verdict["outcome"] == "clean":
            # the same re-parse the findings path gets: the push check reads
            # the plan's holds, so a malformed edit is nudged back while the
            # session that made it is still resumable
            self._after_session_plan_check()
            self._assert_verdicts(session, "test-agent", "[test-phase]",
                                  "the test phase")
            self._pushed_and_recorded(session, verdict_path, record, verdict)
            self._progress_done()
            return False
        # findings → blocking phases were appended
        self._after_session_plan_check()
        if not self._has_unfinished_phase():
            self.log("test phase reported `findings` but appended no phase "
                     "— its findings are in the close-out report; treating "
                     "as clean")
            self._assert_verdicts(session, "test-agent", "[test-phase]",
                                  "the test phase")
            self._pushed_and_recorded(session, verdict_path, record, verdict)
            self._progress_done()
            return False
        # The checks again and the next test round both follow these
        # findings.
        why = pilot_progress.clip_why(verdict.get("why")) or (
            "The test phase appended " + self._unfinished_ids())
        self._why_next("check", why)
        self._why_next("test", why)
        self._spend_generation("the test phase")
        self._progress_done()
        return True

    def _pushed_and_recorded(self, session: str | None, verdict_path: Path,
                             record: dict, verdict: dict) -> None:
        """The test round's push check (`_assert_pushed`), then the round's
        `commits` taken again from its verdict file, `verdict` — what the
        spawn returned — where the file carries none: a push nudge resumes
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

    def _assert_verdicts(self, session: str | None, role: str, label: str,
                         who: str) -> None:
        """Before the push check and the doc phase: every criterion in
        verification.json has a verdict the driver accepts (`verdict_gaps`).
        `who` is the round whose answer goes on to them — the test phase's
        `clean`, or its `findings` with no phase appended; where the project
        runs no test phase, the completion consult's `complete` or `flake` —
        and `session` is its session.

        A gap goes back to that session once, under its role's own timeout,
        since recording a verdict can mean verifying the criterion; still
        there, or with no session to nudge, the run bails `unverified`,
        naming each. A `fail` is a verdict and passes the check: the
        criterion the slice did not earn is a finding its author routed
        through the generation bar, a phase or a close-out entry. The bail
        leaves `run_phase` at the stage that stopped, so the resume runs
        that round again and meets the check again; a resume past it — into
        the doc phase, or onto a consult's `complete` on record — is not
        checked."""
        gaps = verdict_gaps(self.verification_path)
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
                gaps = verdict_gaps(self.verification_path)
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
        self.log(f"{label} every criterion in verification.json has its "
                 f"verdict ({verdict_counts(self.verification_path)})")

    def _push_check(self) -> tuple[list[str], list[tuple[Path, str]]]:
        """What the push check sees: one description per repo this slice
        touched whose base branch holds commits `origin` does not, and —
        separately, never in that list — the repos the plan holds that are
        ahead of their origin in exactly the same way, with its reason. A held repo's work
        is meant to stay local, so it is reported, never nudged.

        Re-fetched here rather than trusted from the test phase's dispatch:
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
        write an operator's edit stopped is the resume's to make."""
        key = str(root)
        reported = self.state.setdefault("holds_reported", [])
        if key in reported:
            return
        self.log(f"[push-check] {root.name} is held by the plan ({why}) — "
                 "reported, not nudged")
        headline = f"Push {root.name} by hand when its hold lifts"
        where = (f"The slice's commits sit on `{self._base_branch(root)}` in "
                 "that repo and nowhere else; every repo the plan does not "
                 "hold was pushed as usual.")
        # The plan loop seeds this entry at planning's exit 0, under this
        # headline: the run confirms it with a note rather than a second one.
        try:
            eid = find_by_headline(self.slice_dir, "Outstanding actions",
                                   headline)
            if eid is not None:
                add_note(self.slice_dir, eid, "driver, push check",
                         f"held as planned. {where}")
                self.log(f"close-out {eid} noted: {headline}")
                reported.append(key)
                self._save_state()
                return
        except ReportError as e:
            self.log(f"close-out not searched for the seeded hold ({e})")
        self._report(
            "Outstanding actions", headline,
            f"`plan.md`'s `## Push holds` section holds `{root}`: {why}\n\n"
            + where,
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
        """Before the doc phase: every repo the slice touched is on its
        origin. Nothing in the driver pushes a code phase — `_run_phase`
        ff-merges locally, primary repo and siblings alike — so the push is
        the test phase's, per its procedure doc; this is the check that it
        happened. An unpushed repo nudges that session, capped, then bails
        (the same shape as the doc gate): the driver never pushes another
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
        if not self._push_on():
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
            self.log("[test-phase] unpushed work: " + "; ".join(unpushed))
            if nudges >= PUSH_NUDGE_CAP or not session:
                raise Bailout(
                    "unpushed",
                    details="the test phase left this slice's work unpushed"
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
                self.repo_root, session, "[test-phase]", "test-agent")

    def _doc_phase(self) -> None:
        """The doc phase, after test-complete: one writer, diff-based over
        the whole slice, on its own branch — the writer never pushes. The
        writer and the gate run outside the devlock; the landing takes it
        for the pushes and lets it go after the last. The driver gates the
        result with lint+build+test over what changed (red is nudged back to
        the writer's session), then rebase-merges the branch onto the base
        branch and pushes, then pushes the doc commits the writer made in
        the slice's other repos (`_push_doc_siblings`). The dev roll that
        push triggers is deliberately not tracked: the sweep already proved
        the tree, and the roll lands on its own.

        Between the writer and the gate sweep sits the wrap-up (`_wrap_up`),
        so that one landing carries both: `writer` → `wrap-up` → `gate` →
        `landing` → `siblings` → `done`.

        A project that runs no doc phase has no writer, and the ladder starts
        at the wrap-up — the gate and the landing below are then the
        wrap-up's alone. When nothing waits for the wrap-up either, all of it
        is skipped: the slice's code is already merged and settled by the
        time this is reached. The ladder is the doc phase's own record
        (`doc_phase`, marked `writer: false`) rather than a second one, so a
        resume re-enters it through `run_phase` exactly as before."""
        writes = self.cfg.doc_phase
        if not writes and "doc_phase" not in self.state:
            if not self._wrap_up_waits():
                self.log(f"doc phase disabled in {self.cfg.path.name} — "
                         "skipped; nothing waits for the wrap-up")
                # Reached, with nothing to do: done unrun, with no duration.
                at = _now_iso()
                self._progress(lambda steps: pilot_progress.finish_step(
                    steps, "wrap-up", at))
                return
            self.log(f"doc phase disabled in {self.cfg.path.name} — the "
                     "ladder starts at the wrap-up")
        self.state["run_phase"] = "docs"
        if "doc_phase" not in self.state:
            ds = {"stage": "writer" if writes else "wrap-up", "gate_runs": 0,
                  "nudges": 0, "session": None}
            if not writes:
                ds["writer"] = False
            # Where each other repo's base stood as the ladder began — on
            # origin by now, since the test phase (or `_settle_push`) pushed
            # it — so that `_push_doc_siblings` can tell the run's own
            # commits there from a base origin moved under. Taken once: a
            # resume keeps the first record, and a record from before this
            # field has none.
            primary = self.repo_root.resolve()
            ds["sibling_heads"] = {
                str(root): self.git("rev-parse", base, root=root)
                for root, base in self._touched_roots()
                if root.resolve() != primary}
            self.state["doc_phase"] = ds
        ds = self.state["doc_phase"]
        self._save_state()
        doc_plan_doc = self.cfg.doc_plan
        if writes and not doc_plan_doc:
            raise Bailout(
                "protocol_failure",
                details=f"{self.cfg.path} runs the doc phase but names no "
                        "`doc_phase.plan` — it has no procedure doc to "
                        "execute")
        base = self._base_branch(self.repo_root)
        root = self.repo_root
        branch = f"phase/{self.slice_num}-docs"

        if ds["stage"] == "wrap-up":
            # A resume into the stage starts it again from a clean slate —
            # before the branch setup below, which checks the doc branch out
            # of whatever tree an interrupted attempt left.
            self._wrap_up_clean_slate(branch)

        # Branch setup (fresh or resume; a resume past the writer stage
        # keeps the branch and the work on it). A landing-stage resume with
        # no branch means the merge landed before the crash — only the push
        # is owed; past the landing, only the other repos' pushes are. With
        # no writer there is a doc branch only once a wrap-up landed on it,
        # and nothing here creates one.
        existing = self.git("branch", "--list", branch, root=root)
        if not writes:
            if existing:
                self.git("checkout", branch, root=root)
        elif ds["stage"] == "writer" and not (
                self._reattach and self._reattach.get("role") == "doc-writer"):
            if existing:
                self.git("checkout", base, root=root)
                self.git("branch", "-D", branch, root=root)
            self.git("checkout", "-b", branch, base, root=root)
        elif existing:
            self.git("checkout", branch, root=root)
        elif ds["stage"] not in ("landing", "siblings"):
            ds.update(stage="writer", session=None)
            self.git("checkout", "-b", branch, base, root=root)
        self._save_state()

        if ds["stage"] == "writer":
            diff_rows = self._write_doc_diffs()
            verdict_path = self.slice_dir / "doc_phase_result.json"
            try:
                plan_text = self.plan_path.read_text()
            except OSError:
                plan_text = ""
            # AIWF-249: the writer edits the spec repo on its base branch in
            # the shared tree, so its spec check runs over its own files
            # against the tree as the writer found it — taken at the first
            # dispatch, so a resume or a reattach keeps it.
            if "spec_base" not in ds:
                ds["spec_base"] = self.git("rev-parse", "HEAD",
                                           root=self.spec_root)
                self._save_state()
            # Rendered before the writer starts, so a run that stalls in the
            # doc phase leaves a report that can be read.
            self._render_report()
            self._progress_start("docs", 1, "Doc phase")
            verdict, session = self._spawn(
                "doc-writer",
                DOC_PHASE_PROMPT.format(
                    slice_name=self.slice_name, doc_plan_doc=doc_plan_doc,
                    diff_rows="\n".join(diff_rows) or "  (no merged phase on record)",
                    slice_dir=self.slice_dir, plan_path=self.plan_path,
                    close_out_line=dispatch_line(self.report_path),
                    starts_line=self._starts_line(),
                    branch=branch, root=root, base_branch=base,
                    spec_root=self.spec_root,
                    spec_check=TOOLS_DIR / "spec_check.py",
                    spec_base=ds["spec_base"], verdict_path=verdict_path)
                + build_slice_digest(plan_text),
                self.repo_root, verdict_path, None, 1, agent="doc-writer",
                display="doc-phase",
            )
            verdict = self._ensure_committed(None, "doc-writer", session,
                                             root, verdict, verdict_path)
            self._handle_executor_terminals(verdict, None)
            ds.update(stage="wrap-up", session=session)
            self._save_state()

        if ds["stage"] == "wrap-up":
            # Its step runs on through the doc gate (its nudges of the
            # writer included), the landing and the other repos' pushes —
            # the rest of the ladder lands what it did. A resume into those
            # stages starts nothing.
            self._progress_start("wrap-up", 1, "Wrap-up")
            # Raises no Bailout but a gate's `service_oom_killed` (AIWF-259):
            # whatever else goes wrong in it is left out of the landing, and
            # the stage moves on.
            self._wrap_up(ds, branch)

        if ds["stage"] == "gate":
            self._doc_gate_until_green(ds, branch)
            ds["stage"] = "landing"
            self._save_state()

        # Its own stage, so a bail or a crash after the primary landed
        # resumes into the other repos' pushes without landing it again.
        if ds["stage"] == "landing":
            self._land_doc_branch(branch, base)
            ds["stage"] = "siblings"
            self._save_state()

        if ds["stage"] == "siblings":
            self._push_doc_siblings()
            ds["stage"] = "done"
            self._save_state()
        # The ladder's end, here or where the wrap-up decided that nothing
        # of it lands.
        if ds["stage"] == "done":
            self._progress_done()
        self.devlock.release(self.log)

    def _push_doc_siblings(self) -> None:
        """Push the doc commits the writer made outside the primary repo.

        The doc branch exists in the primary repo only, so a doc edit in
        another repo the slice touched is committed on that repo's base
        branch — after the test phase (or `_settle_push`) pushed it. Nothing
        else sends it: it would sit local and unreported. So once the
        primary has landed, every other repo in `_touched_roots` (the spec
        repo is not one) whose base is ahead of its origin is pushed, by the
        rules the driver's own pushes follow: a plan hold is reported, not
        pushed; a project that never pushes sends nothing; the devlock is
        held over the pushes, as over the primary's. A base that diverged
        from its origin is rebased onto it, unre-gated as the primary's
        landing is, when every commit only it carries is the run's own: the
        ladder recorded each repo's base as it began
        (`doc_phase.sibling_heads`), and origin carrying that sha proves
        every commit only the base carries came after it. CI committing to a
        sibling meanwhile — an image-pin bot after the test phase pushed —
        is that case (AIWF-41). Any other divergence, a dirty tree, a base
        not checked out or a rebase that conflicts is the operator's to
        settle. A push that loses a race to the next such commit fails as
        git's own error with the stage unmoved, so a resume fetches,
        rebases and pushes again; a repo already on its origin owes
        nothing, so a resume just runs this again."""
        primary = self.repo_root.resolve()
        roots = [(root, base) for root, base in self._touched_roots()
                 if root.resolve() != primary]
        if not roots:
            return
        if not self._push_on():
            self.log("[doc-phase] the project does not push — doc commits in "
                     + ", ".join(root.name for root, _ in roots)
                     + " stay local")
            return
        held_why = self._held_roots()
        if any(str(root) not in held_why for root, _ in roots):
            # Before the fetch, as for the primary: nothing another driver
            # pushes lands between the fast-forward check and the push. Kept
            # if the primary's landing already holds it.
            self._acquire_devlock("doc landing")
        for root, base in roots:
            self._fetch_origin(root)
            ahead = self.git("rev-list", "--count", f"origin/{base}..{base}",
                             root=root)
            if ahead in ("", "0"):
                continue
            why = held_why.get(str(root))
            if why is not None:
                self._report_hold(root, why)
                continue
            behind = self.git("rev-list", "--count", f"{base}..origin/{base}",
                              root=root)
            if behind not in ("", "0"):
                self._rebase_doc_sibling(root, base, ahead, behind)
            self._halt_point(f"before pushing {base} in {root}")
            self.git("push", "origin", base, root=root)
            self.log(f"[doc-phase] pushed {base} in {root} ({ahead} "
                     "commit(s) the doc phase left there)")

    def _rebase_doc_sibling(self, root: Path, base: str, ahead: str,
                            behind: str) -> None:
        """Rebase a sibling's diverged base onto its origin when every local
        commit there is the run's own (`_push_doc_siblings` has the rule),
        or bail `blocked` saying why the driver would not."""
        began = (self.state.get("doc_phase", {}).get("sibling_heads", {})
                 .get(str(root)))
        if began is None:
            why = "the run has no record of where the doc phase began there"
        elif not self.git_ok("merge-base", "--is-ancestor", began,
                             f"origin/{base}", root=root):
            why = ("origin does not carry the commit the doc phase began "
                   "from, so not every local commit is the run's own")
        elif self._current_branch(root) != base:
            why = f"{base} is not checked out there"
        elif self._worktree_dirty(root):
            why = "the worktree there is dirty"
        else:
            try:
                self.git("rebase", f"origin/{base}", root=root)
            except Bailout:
                self.git("rebase", "--abort", root=root, check=False)
                raise Bailout(
                    "blocked",
                    details=f"the doc phase's commits on {base} in {root} do "
                            f"not rebase cleanly onto origin/{base} — "
                            "resolve by hand, push, then resume") from None
            self.log(f"[doc-phase] rebased {ahead} commit(s) of {base} in "
                     f"{root} onto origin/{base} ({behind} commit(s) origin "
                     "gained meanwhile)")
            return
        raise Bailout(
            "blocked",
            details=f"{base} in {root} has diverged from origin/{base} "
                    f"({ahead} local commit(s) origin lacks, {behind} on "
                    f"origin that {base} lacks), so the doc phase's commits "
                    "there cannot go out as a fast-forward, and the driver "
                    f"did not rebase them — {why}. Bring {base} up to "
                    f"origin/{base} there and push it by hand, then resume")

    def _doc_never_print(
            self, ranged: list[tuple[str, dict]]) -> dict[Path, list[str]]:
        """{a repo, resolved: the `Never print:` paths of every phase that
        landed there}, in plan order. A path is relative to its phase's
        Target, so it is held out of that repo's sections alone; held out
        of all of them, because a later phase, a fix phase, the consult or
        a test round may touch the same file without the line."""
        try:
            phases = {p.id: p for p in parse_plan(self.plan_path.read_text())[0]}
        except OSError:
            return {}
        held: dict[Path, list[str]] = {}
        for pid, landed in ranged:
            paths = phases[pid].never_print if pid in phases else None
            if paths:
                mine = held.setdefault(Path(landed["root"]).resolve(), [])
                mine.extend(p for p in paths if p not in mine)
        return held

    def _write_doc_diffs(self) -> list[str]:
        """The slice's shipped diff, one file per repo under
        `<slice>/doc_phase/`, a section per merged phase — `git diff --stat`
        at the top of each, then that phase's own diff.

        The ranges are the phases' own landed ranges, never the base branch
        since the slice began: in parallel lanes that range carries whatever
        the other lanes merged meanwhile. The spec repo's `slices/` tree is
        held out, so the driver's own run record and every other slice's
        folder stay out of the diff — and no range reaches the doc branch, so
        a redispatched writer's own commits never read as shipped work. A
        section per phase rather than one range per repo: once another lane's
        merges sit between this slice's commits, its phases' ranges are not
        contiguous.

        A phase's commits outside its Target are in too — the pairs its
        `Review:` file gained since it began, the reviewer's set
        (`_doc_ledger_commits`), each a section after its repo's landings:
        Ansible slice 057's two runbook corrections were on the doc branch
        and in no section (AIWF-67). A repo no phase targets gets a file and
        a row saying the driver pushes no doc edit there
        (`_push_doc_siblings`), so a doc it needs goes in the close-out
        report.

        So are the slice's own commits after its phases — each commit the
        completion consult, a test-agent round or a sweep flake's test-fixer
        reported making, in its verdict's `commits`
        (`_doc_dispatch_commits`) — in one section closing each repo's file,
        a block per commit headed by the commit and its maker (AIWF-260):
        PilotApp slice 066's consult reworded a schema on main, and the
        doc-writer found it by `git log`. A commit is credited by the sha
        its maker reported and nothing else, never by a range over the base
        (AIWF-285): in slice 072 other Pilot sessions committed to the
        shared spec tree inside the consult's and the test round's ranges,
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
        names is held out of each section of its repo's file, the ledger's
        and the reported commits' too (`_doc_never_print`): until 0.10.147
        the doc-writer alone got those files in full. The folder ignores
        itself (`.gitignore`), so no `git add -A` in the spec repo commits
        a diff."""
        out_dir = self.slice_dir / "doc_phase"
        out_dir.mkdir(exist_ok=True)
        (out_dir / ".gitignore").write_text("*\n")
        ranged, unranged = self._landed()
        # Per repo, each section's (header label, row label, base, head,
        # whether it is a reported commit's): the landings in merge order,
        # the ledger commits, then the reported commits, whose blocks make
        # the one section that closes the file.
        by_repo: dict[str, list[tuple[str, str, str, str, bool]]] = {}
        for pid, landed in ranged:
            by_repo.setdefault(landed["root"], []).append(
                (f"P{pid}", f"P{pid}", landed["base"], landed["head"], False))
        ledgered, unhandled = self._doc_ledger_commits(ranged)
        # A ledger or reported commit joins the file of the repo a phase
        # landed in, matched resolved; a repo none landed in gets a file
        # after theirs.
        named: dict[Path, str] = {}
        for repo in by_repo:
            named.setdefault(Path(repo).resolve(), repo)
        for key, top, pid, review, parent, sha in ledgered:
            by_repo.setdefault(named.setdefault(key, top), []).append(
                (f"P{pid}, ledger {review}", f"P{pid} ledger {sha[:12]}",
                 parent, sha, False))
        # A reported commit that comes out empty touched `slices/` alone:
        # no block, and no row says so.
        reported, unreported = self._doc_dispatch_commits(ranged, ledgered)
        for key, top, who, tag, parent, sha in reported:
            by_repo.setdefault(named.setdefault(key, top), []).append(
                (who, f"{tag} {sha[:12]}", parent, sha, True))
        targets = {Path(key).resolve() for key in self.state.get("bases", {})}
        held = self._doc_never_print(ranged)
        rows: list[str] = []
        used: set[str] = set()
        for repo, items in by_repo.items():
            pathspec = self._bookkeeping_pathspec(Path(repo))
            excludes = [f":(exclude){p}"
                        for p in held.get(Path(repo).resolve(), [])]
            spec = (["--", *(pathspec or ["."]), *excludes]
                    if pathspec or excludes else [])
            sections: list[str] = []
            blocks: list[str] = []
            summaries: list[str] = []
            stubbed = 0
            for label, tag, base, head, own in items:
                rng = f"{base}..{head}"
                stat = self.git("diff", "--stat=100", rng, *spec,
                                root=Path(repo), check=False)
                if not stat:
                    continue
                diff, count = self._redact(
                    self.git_raw("diff", rng, *spec, root=Path(repo),
                                 check=False),
                    base, head, Path(repo))
                stubbed += count
                diff = diff.rstrip("\n")
                if own:
                    blocks.append(
                        f"commit {head[:12]}, made by {label}: git diff "
                        f"{base[:12]}..{head[:12]}\n\n{stat}\n\n{diff}\n")
                else:
                    sections.append(
                        f"{repo} — {label}: git diff {base[:12]}..{head[:12]}"
                        f"\n\n{stat}\n\n{diff}\n")
                summaries.append(f"{tag}: {stat.splitlines()[-1].strip()}")
            if blocks:
                sections.append(f"{repo} — {OWN_COMMITS_HEADER}\n\n"
                                + "\n".join(blocks))
            if not sections:
                ids = ", ".join(tag for _, tag, _, _, own in items
                                if not own)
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
            if excludes:
                row += DOC_HELD_OUT.format(paths=", ".join(
                    f"`{p}`" for p in held[Path(repo).resolve()]))
            if Path(repo).resolve() not in targets:
                row += (" — no phase's Target: the driver pushes no doc edit "
                        "there, so a doc this needs goes in the close-out "
                        "report")
            rows.append(row)
        for pid in unranged:
            rows.append(
                f"- P{pid}: merged with no range on record (an earlier "
                "plugin version, or a resume past a crash at its merge) — "
                "its changes are not in the files above")
            self.log(f"doc phase: P{pid} merged with no range on record — "
                     "its changes are not in the diff files")
        return rows + unhandled + unreported

    def _doc_ledger_commits(self, ranged: list[tuple[str, dict]],
                            only: set[str] | None = None,
                            who: str = "doc phase") -> tuple[
            list[tuple[Path, str, str, str, str, str]], list[str]]:
        """The commits merged phases made outside their Targets, for the doc
        and slice review diff files: per phase in state order — of `only`,
        where given — the pairs its `Review:` file gained since the phase
        began, as (resolved root, root, phase id, ledger, parent, sha), in
        ledger order. A commit one of `ranged`'s ranges in that repo
        carries is left to that range's section, and one an earlier line
        named is not repeated. Apart, the dispatch rows of the gained lines
        the driver cannot diff — no checkout, no such commit, a root commit,
        or more than one commit on the line — each logged under `who`. A
        plan that cannot be read holds no ledger."""
        try:
            phases, _ = parse_plan(self.plan_path.read_text())
        except OSError:
            return [], []
        by_id: dict[str, Phase] = {}
        for phase in phases:
            by_id.setdefault(phase.id, phase)
        commits: list[tuple[Path, str, str, str, str, str]] = []
        rows: list[str] = []
        seen: set[tuple[Path, str]] = set()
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
                top, parent, full = resolved
                key = Path(top).resolve()
                if (key, full) in seen:
                    continue
                seen.add((key, full))
                if any(Path(landed["root"]).resolve() == key
                       and self._work_is_in(landed["head"], full, Path(top))
                       and not self._work_is_in(landed["base"], full,
                                                Path(top))
                       for _, landed in ranged):
                    continue
                commits.append((key, top, pid, phase.review, parent, full))
            start_unclear = self._review_set_ambiguous_start(ps)
            for clone, shas in ambiguous:
                if (clone, shas) in start_unclear:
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
            ledgered: list[tuple[Path, str, str, str, str, str]],
    ) -> tuple[list[tuple[Path, str, str, str, str, str]], list[str]]:
        """The slice's own commits after its phases, for the closing section
        of the doc diff files: per round in dispatch order
        (`_base_dispatch_log`), per entry of the `commits` its verdict
        reported, (resolved root, root, who, tag, parent, sha). Apart, the
        dispatch rows of what the driver cannot credit, each logged.

        A commit is credited by the sha the round reported and nothing else
        (AIWF-285). No range over the base, no HEAD compared: in PilotApp
        slice 072 other Pilot sessions committed to the shared spec tree
        inside the consult's and the test round's ranges, and those ranges
        headed some 3,200 lines of theirs as the rounds' own; in slice 069
        the test round rebased main onto origin, its range
        no longer started on its end's history, and its renumbering commit
        and its two fixes were left out — a range that took them in would
        have taken origin's 34 commits by others with them. Nor is a
        reported commit held to be on the base: slice 069's consult reported
        a commit the rebase rewrote after it, and that commit still shows
        the change that shipped.

        An entry is resolved as a ledger pair is (`_ledger_commit`), and
        one the driver cannot diff is a row: no checkout, no such commit, a
        root commit, a merge commit — whose diff against its first parent
        would carry the branch it brought in — or an entry that names no
        repo and sha. A round with no `commits` on record — it handed back
        no verdict, or an earlier plugin version recorded it — is a row,
        and so is one whose verdict carried no list. A commit one of
        `ranged`'s ranges in that repo carries, a ledger commit, or one an
        earlier entry named is not repeated."""
        seen: set[tuple[Path, str]] = {(key, sha)
                                       for key, *_, sha in ledgered}
        commits: list[tuple[Path, str, str, str, str, str]] = []
        rows: list[str] = []
        lost = "any commit it made is not in the files above"
        for who, tag, rec in self._base_dispatch_log():
            reported = rec.get("commits")
            if "commits" not in rec:
                rows.append(f"- {tag}: no commits on record (the round handed "
                            "back no verdict, or an earlier plugin version "
                            f"recorded it) — {lost}")
                self.log(f"doc phase: {tag} has no commits on record — any "
                         "commit it made is not in the diff files")
                continue
            if not isinstance(reported, list):
                rows.append(f"- {tag}: its verdict reported no `commits` list "
                            f"— {lost}")
                self.log(f"doc phase: {tag}'s verdict reported no `commits` "
                         "list — any commit it made is not in the diff files")
                continue
            for entry in reported:
                resolved = self._reported_commit(entry)
                if isinstance(resolved, str):
                    named = (f"{entry['repo']} {entry['sha']}"
                             if _commit_entry(entry)
                             else json.dumps(entry)[:120])
                    rows.append(f"- {tag}: {named} — {resolved}, so its "
                                "changes are not in the files above")
                    self.log(f"doc phase: {tag}: {named} — {resolved}; its "
                             "changes are not in the diff files")
                    continue
                top, parent, sha = resolved
                key = Path(top).resolve()
                if (key, sha) in seen:
                    continue
                seen.add((key, sha))
                if any(Path(landed["root"]).resolve() == key
                       and self._work_is_in(landed["head"], sha, Path(top))
                       and not self._work_is_in(landed["base"], sha,
                                                Path(top))
                       for _, landed in ranged):
                    continue
                commits.append((key, top, who, tag, parent, sha))
        return commits, rows

    def _reported_commit(self, entry: object) -> tuple[str, str, str] | str:
        """An entry of a round's reported `commits` as the doc diff reads it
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
        (who, tag, its record, whose `commits` the doc diff credits): the
        completion consults and the test agent's rounds
        (`_base_dispatch`), each consult followed by the test-fixer rounds
        its `flake` answer bought (`state["flakes"]`, `_settle_flake`), and
        a flake round no recorded consult bought (a run older than the
        record) last. A flake record that dispatched no round contributes
        nothing."""
        flakes = [rec for rec in self.state.get("flakes") or []
                  if isinstance(rec, dict) and rec.get("round") is not None]

        def flake(rec: dict) -> tuple[str, str, dict]:
            n = rec["round"]
            return (f"the test-fixer on a sweep flake (r{n})",
                    f"test-fixer r{n}", rec)

        out: list[tuple[str, str, dict]] = []
        placed: set[int] = set()
        for rec in self.state.get("base_dispatches") or []:
            if not isinstance(rec, dict):
                continue
            n = rec.get("round")
            if rec.get("role") == "consult":
                out.append((f"the completion consult (consult {n})",
                            f"consult {n}", rec))
                for i, other in enumerate(flakes):
                    if other.get("consult") == n and i not in placed:
                        placed.add(i)
                        out.append(flake(other))
            elif rec.get("role") == "test-agent":
                out.append((f"the test agent (test phase r{n})",
                            f"test phase r{n}", rec))
        out += [flake(rec) for i, rec in enumerate(flakes) if i not in placed]
        return out

    def _doc_gate_until_green(self, ds: dict, branch: str) -> None:
        """The driver's own gate on the doc branch (`_run_doc_gate`). Red is
        nudged back to the writer's session (a fix in place, committed,
        never pushed), capped; still red at the cap bails.

        The wrap-up stage may already have run this gate on the very commit
        the doc branch now stands at (`gate_last`): green on its own
        commits, or on the doc branch without them. That run stands for the
        first one here — the gate is the slowest step of the phase, and
        running it twice on one commit proves nothing more. A red one is the
        doc phase's red, and goes straight to the writer's nudge. Taken once:
        the next round runs the gate as ever."""
        last = ds.pop("gate_last", None)
        if last is not None:
            self._save_state()
        while True:
            head = (self.git("rev-parse", "HEAD", root=self.repo_root)
                    if isinstance(last, dict) and last.get("head") else None)
            if head and head == last["head"]:
                green, log_path = bool(last.get("green")), Path(last["log"])
                self.log(f"[doc-phase] gate: the wrap-up stage's run on "
                         f"{head[:12]} stands — "
                         + ("GREEN" if green else "RED") + f" ({log_path})")
            else:
                green, log_path = self._run_doc_gate(ds)
            last = None
            if green:
                return
            session = ds.get("session")
            if ds["nudges"] >= GATE_FIX_CAP or not session:
                raise Bailout(
                    "gate_red",
                    details="the gate sweep (kc project lint+build+test) "
                            "still red after the doc phase"
                            + (f" and {ds['nudges']} nudge(s)"
                               if ds["nudges"] else "")
                            + f" (latest output: {log_path})")
            ds["nudges"] += 1
            self._save_state()
            # A fix job, not a reminder: the doc-writer's own timeout.
            self._nudge(
                DOC_GATE_NUDGE_PROMPT.format(
                    round=ds["nudges"], cap=GATE_FIX_CAP, gate_log=log_path,
                    branch=branch),
                self.repo_root, session, "[doc-phase]", "doc-writer",
                timeout=TIMEOUTS["doc-writer"])
            self._ensure_committed(None, "doc-writer", session,
                                   self.repo_root)

    def _run_doc_gate(self, ds: dict, stem: str = "doc_gate",
                      role: str = "doc-gate",
                      label: str = "[doc-phase]") -> tuple[bool, Path]:
        """The doc phase's deterministic gate, run by the driver: `kc
        project lint` + `build` + `test`, a command per component, over the
        components changed since the run last had them green, fail-fast.
        Fail-fast rather than every red: this gate exists to go green or hand
        ONE red log to the fixer, not to produce a report. Output goes to
        doc_gate_r<N>.log in the slice folder. A command its component
        defines no statement for ran nothing (KC_NOTHING_RAN): not red, so
        never nudged back to the writer, and the gate goes on.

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

        The fixes pass runs it too, on its own branch: `stem`, `role` and
        `label` name its log files, its history rows and its log lines, and
        `ds` is its own count of runs."""
        ds["gate_runs"] += 1
        n = ds["gate_runs"]
        self._save_state()
        started = _now_iso()
        log_path = self.slice_dir / f"{stem}_r{n}.log"
        tree = self._tree_now(self.repo_root)
        reused: dict[str, str] = {}
        ran: list[tuple[list[str], str, str]] = []
        rulings = [(r, t) for r, t in self._current_rulings()
                   if r.kind in ("gate", "accept")
                   and self._covering([(r, t)], self.repo_root, None)]
        self.log(f"{label} gate #{n} running "
                 f"(kc project {' + '.join(SWEEP_VERBS)}, over what changed "
                 "since each component's last green)")
        t0 = time.monotonic()
        outcomes: dict[str, str] = {}
        counts: list[dict] = []
        # Read at the gate, as the sweep reads it: a phase may have
        # registered a component since the run started.
        components = load_project_dirs(self.repo_root)
        try:
            with open(log_path, "w") as log_file:
                for verb, component in ((v, c) for v in SWEEP_VERBS
                                        for c in components):
                    argv = ["kc", "project", verb, "--project", component]
                    cmd = " ".join(argv)
                    outcomes[cmd] = self._doc_gate_cmd(
                        argv, verb, component, rulings, log_file, log_path,
                        tree=tree, reused=reused, counts=counts)
                    if cmd not in reused:
                        ran.append((argv, outcomes[cmd], str(log_path)))
                    if outcomes[cmd] == "red":
                        break
        finally:
            # On a stop too, a timeout or a kill: the gate that runs next
            # on this tree takes what went green before it.
            self._note_greens(self.repo_root, tree, ran, f"{role} r{n}")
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
        extra = {**({"reused": reused} if reused else {}),
                 **({"test_counts": counts} if counts else {})}
        row = self._record(None, role, n, outcome, tail, None, duration_s,
                           extra=extra or None, started_at=started)
        self._keep_gate(role, row, log_path)
        # Each command by its outcome, then the runs whose greens stood for
        # the others: the line that shows what the gate left out.
        by_outcome: dict[str, list[str]] = {}
        for argv, o, _ in ran:
            by_outcome.setdefault(o, []).append(f"{argv[4]} {argv[2]}")
        by_run: dict[str, list[str]] = {}
        for cmd, run in reused.items():
            _, _, verb, _, component = cmd.split()
            by_run.setdefault(run, []).append(f"{component} {verb}")
        self.log(f"{label} gate #{n} → {GATE_OUTCOME_LABELS[outcome]} "
                 f"({duration_s}s) — "
                 + "; ".join(
                     [f"{', '.join(names)} → {GATE_OUTCOME_LABELS.get(o, o)}"
                      for o, names in by_outcome.items()]
                     + (["not run, an earlier green standing: "
                         + "; ".join(f"{', '.join(names)} ({run})"
                                     for run, names in by_run.items())]
                        if reused else [])))
        return outcome != "red", log_path

    def _doc_gate_cmd(self, argv: list[str], verb: str, component: str,
                      rulings: list[tuple[Ruling, ResolvedTarget]],
                      log_file, log_path: Path, tree: str | None = None,
                      reused: dict[str, str] | None = None,
                      counts: list[dict] | None = None) -> str:
        """One doc-gate command's outcome, the rulings applied: `waived`
        (not run) or `accepted` (ran red) where a ruling covers it. A red
        that is cexec's missing-tool line is `unrunnable` — logged, not red,
        so the gate goes on: nothing a doc writer changed can fix it. A red
        a container's kill cut short — a service kc says was OOM-killed since
        the command began, a tool container its output says cexec lost
        (`killed_containers`, AIWF-259) — and no accept ruling covers bails
        `service_oom_killed`, as the phase gate's does: no nudge of the
        writer can fix it, and the memory is the operator's. The bail leaves
        the stage where it is, so the resume runs this gate again. One an
        earlier green of this run stands for on `tree` (`_earlier_green`,
        the tail's rule) is not run either: its outcome is that run's, and
        `reused` maps the command to the run. A `test` that ran adds to
        `counts` what its own output counted (`_test_counts`, D7)."""
        if verb == "test":
            waiver = self._covering([(r, t) for r, t in rulings
                                     if r.kind == "gate"],
                                    self.repo_root, component)
            if waiver is not None:
                log_file.write(f"$ {' '.join(argv)} → waived by plan.md's "
                               "`## Driver rulings` (substitute: "
                               f"{waiver.substitute_text})\n")
                self._report_ruling(waiver, "doc gate")
                return "waived"
        found = self._earlier_green(self.repo_root, argv, tree, tail=True)
        if found is not None:
            log_file.write(f"$ {' '.join(argv)} → not run: "
                           f"{self._earlier_said(found)}\n")
            if reused is not None:
                reused[" ".join(argv)] = found["run"]
            return found["outcome"]
        log_file.write(f"$ {' '.join(argv)}\n")
        log_file.flush()
        start = _file_size(log_path)
        began = datetime.now(UTC)
        try:
            rc = self._doc_gate_exec(argv, log_file)
        except subprocess.TimeoutExpired:
            raise Bailout(
                "timeout",
                details=f"doc-phase gate `{' '.join(argv)}` exceeded "
                        f"{GATE_TIMEOUT}s (output in {log_path})",
            ) from None
        if verb == "test" and counts is not None:
            log_file.flush()
            counts.extend(_test_counts(log_path, start, _file_size(log_path),
                                       component, self.repo_root.name) or ())
        outcome = kc_outcome(rc)
        if outcome == "red":
            log_file.flush()
            tool = unavailable_tool(log_path, start)
            if tool is not None:
                log_file.write(f"→ UNRUNNABLE: cexec tool `{tool}` is not in "
                               "this environment — unverified, not red\n")
                self.log(f"[doc-phase] `{' '.join(argv)}` unrunnable — cexec "
                         f"tool `{tool}` is not in this environment")
                return "unrunnable"
        if outcome == "nothing_ran":
            log_file.write(f"→ nothing ran: {component} defines no {verb} "
                           "statement\n")
        if outcome == "red":
            accept = self._covering([(r, t) for r, t in rulings
                                     if r.kind == "accept" and r.verb == verb],
                                    self.repo_root, component)
            if accept is not None:
                log_file.write("→ RED, accepted by plan.md's `## Driver "
                               f"rulings` ({accept.why})\n")
                self._report_ruling(accept, "doc gate")
                return "accepted"
        if outcome == "red":
            self._doc_gate_kill_check(argv, began, log_file, log_path, start)
        return outcome

    def _doc_gate_kill_check(self, argv: list[str], since: datetime,
                             log_file, log_path: Path, start: int) -> None:
        """Bail `service_oom_killed`, with no phase, where a container's kill
        cut the red doc-gate command `argv` short — begun at `since`, its
        output in the shared gate log from byte `start` on
        (`killed_containers`, AIWF-259). kc not answering is a warning, and
        only the log is read."""
        cmd = " ".join(argv)
        log_file.flush()
        kills = killed_containers(
            since, log_path, start,
            warn=lambda why: self.log(
                f"warning: [doc-phase] the red `{cmd}` not checked for a "
                f"service killed for memory — {why}"))
        if not kills:
            return
        log_file.write(f"→ {killed_label(kills)} — the environment's, not "
                       "the docs': the run stops for the operator\n")
        log_file.flush()
        self.log(f"[doc-phase] {_join([kill_text(k) for k in kills])} while "
                 f"`{cmd}` ran — the environment's, not the docs': the run "
                 "stops for the operator")
        raise oom_killed_bailout(None, kills, f"`{cmd}`", log_path,
                                 self.repo_root)

    def _doc_gate_exec(self, argv: list[str], log_file) -> int:
        """One doc-gate command, in the invoking repo — the seam the doc
        gate's tests replace."""
        return self._gate_exec(argv, self.repo_root, log_file)

    def _land_doc_branch(self, branch: str, base: str) -> None:
        """Rebase-merge the gated doc branch and push — no build tracking;
        the sweep proved the tree, and the resulting dev roll lands on its
        own. A plan holding this repo lands the merge locally and stops
        there: the same ruling the push check honours, where the driver
        pushes the docs. The devlock this takes for the push is released by
        `_doc_phase`, after the other repos' doc pushes."""
        root = self.repo_root
        held = self._held_roots().get(str(root))
        if self._worktree_dirty(root):
            raise Bailout(
                "protocol_failure",
                details="worktree dirty at doc landing — an agent left "
                        "changes outside its commit boundary")
        # Two ways this repo's push is off — the plan holds it for this slice,
        # or the project never pushes — and origin plays no part in either. A
        # repo whose push is off is ahead of its origin by everything the slice
        # landed and stays that way, so the branch rebases onto its own local
        # base and the check below has nothing left to protect.
        pushing = self._push_on() and not held
        onto = f"origin/{base}" if pushing else base
        if pushing:
            # Taken before the fetch, so nothing another driver pushes lands
            # between the rebase target and the push; released once the last
            # doc push is out — the dev roll it triggers is untracked, so
            # there is nothing to hold for.
            self._acquire_devlock("doc landing")
        if self.git("branch", "--list", branch, root=root):
            if pushing:
                self.git("fetch", "origin", root=root)
                # Before any branch mutation: local `base` must not outrun
                # origin. The rebase below targets `origin/{base}`, so a commit
                # that only local `base` carries (an out-of-band fix landed
                # while the run sat at a bail) leaves the two divergent and the
                # `--ff-only` merge dies with a raw "Diverging branches can't be
                # fast-forwarded". Origin moving ahead is the harmless direction
                # — the rebase picks those commits up and local `base` is still
                # an ancestor.
                ahead = self.git("rev-list", "--count",
                                 f"origin/{base}..{base}", root=root)
                if ahead not in ("", "0"):
                    raise Bailout(
                        "blocked",
                        details=f"local {base} has {ahead} commit(s) that "
                                f"origin/{base} lacks, so the doc branch "
                                f"cannot fast-forward onto it — push {base} "
                                "(or resolve why it diverged), then resume")
            self.git("checkout", branch, root=root)
            try:
                self.git("rebase", onto, root=root)
            except Bailout:
                self.git("rebase", "--abort", root=root, check=False)
                raise Bailout(
                    "blocked",
                    details=f"the doc branch {branch} does not rebase "
                            f"cleanly onto {onto} — resolve by hand, "
                            "then resume",
                ) from None
            self.git("checkout", base, root=root)
            self.git("merge", "--ff-only", branch, root=root)
            self.git("branch", "-D", branch, root=root)
        if not pushing:
            if held:
                self._report_hold(root, held)
                self.log(f"[doc-phase] merged into {base} — {root.name} is "
                         "held by the plan, so nothing was pushed")
            else:
                self.log(f"[doc-phase] merged into {base}; the project does "
                         "not push — nothing sent to origin")
            return
        self._halt_point(f"before pushing {base} in {root}")
        self.git("push", "origin", base, root=root)
        self.log(f"[doc-phase] merged into {base} and pushed — the dev roll "
                 "is not tracked")

    # -- the wrap-up -----------------------------------------------------------

    def _wrap_up_waits(self) -> bool:
        """Whether anything waits for the wrap-up — asked by a project that
        runs no doc phase before it enters the ladder at all. A report that
        cannot be read counts as waiting: the stage then records that as its
        soft failure, rather than the run passing it by without a word."""
        try:
            return bool(worklist(self.slice_dir))
        except ReportError as e:
            self.log(f"[wrap-up] its work list could not be read ({e})")
            return True

    def _wrap_up_branch(self) -> str:
        return f"phase/{self.slice_num}-wrap-up"

    def _wrap_up(self, ds: dict, doc_branch: str) -> None:
        """The wrap-up stage: one `dev:wrap-up` session works on what the
        close-out report's table gave it, its commits on branches of its own
        (`phase/<NNN>-wrap-up`); the driver gates them and they land with the
        doc phase, or are left out whole. run-loop.md § After the last phase
        is the contract, and `_wrap_up_run` its steps.

        **The wrap-up is never a reason to stop a run.** A soft failure — the
        session timed out, wrote no verdict or an invalid one, answered
        `blocked`, left changes uncommitted or committed outside its
        branches, or a gate is red with its commits — and equally any error
        the driver meets on the way (a git call that fails, the spec tree
        off its base, a report that cannot be read, a bug here) ends the stage one
        way (`_wrap_up_leave_out`): no commit of it reaches a base or the doc
        branch, in any repo; the store goes back to where it stood; one event
        is entered; and the ladder goes on. No Bailout leaves this method but
        one, and the exit code never changes otherwise. An interrupt goes
        past it, as it does anywhere, and so does a gate's
        `service_oom_killed` (AIWF-259): a container killed for memory under
        the wrap-up's gate is the operator's to give more, and leaving the
        commits out over it would lose them, while the doc gate after would
        meet the same limit. Either way the state is left as it stood — no
        leave-out, no decision — and a resume into the stage starts it over
        from a clean slate (`_wrap_up_clean_slate`).

        Whatever the outcome, the stage ends by moving `doc_phase.stage` on
        (`_wrap_up_decide`), and — when it did anything — by rendering the
        report and committing it."""
        wu = self.state["wrap_up"] = {
            "outcome": None, "reason": None, "session": None, "entries": [],
            "store": None, "repos": {}}
        self._save_state()
        # What the leave-out needs to undo, filled in as the steps go: the
        # branch each tree must stand on after the session (`watch`), and
        # every ref no commit of the wrap-up may reach (`guard`).
        ctx: dict = {"watch": {}, "guard": {}}
        try:
            self._wrap_up_run(ds, doc_branch, wu, ctx)
        except KeyboardInterrupt:
            raise
        except Exception as e:
            if isinstance(e, Bailout) and e.reason == "service_oom_killed":
                self.log("[wrap-up] stopped for the operator, not left out: "
                         "the resume starts the stage over")
                raise
            if isinstance(e, WrapUpLeftOut):
                reason, without = e.reason, e.without
            else:
                reason = (e.details if isinstance(e, Bailout)
                          else f"{type(e).__name__}: {e}")
                without = None
            try:
                self._wrap_up_leave_out(ds, wu, ctx, reason, without)
            except KeyboardInterrupt:
                raise
            except Exception as e2:
                self.log(f"[wrap-up] the leave-out did not finish "
                         f"({type(e2).__name__}: {e2})")
                if wu.get("outcome") is None:
                    wu["reason"] = wu.get("reason") or reason
                    self._wrap_up_decide(ds, wu, "left_out")
        if wu["outcome"] == "skipped":
            return
        self._render_report()
        try:
            self._commit_report(f"slice {self.slice_num}: close-out report "
                                "after the wrap-up")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] close-out report not committed ({why})")

    def _wrap_up_run(self, ds: dict, doc_branch: str, wu: dict,
                     ctx: dict) -> None:
        """The stage's steps, in order; a soft failure raises WrapUpLeftOut
        for `_wrap_up` to end the stage with."""
        writes = ds.get("writer", True)
        primary = self.repo_root
        label = "[wrap-up]"

        # 1. Anything to do?
        try:
            items = worklist(self.slice_dir)
        except ReportError as e:
            raise WrapUpLeftOut(f"its work list could not be read ({e})") from None
        if not items:
            self.log(f"{label} nothing waits for the wrap-up — skipped")
            self._wrap_up_decide(ds, wu, "skipped")
            return
        wu["entries"] = [entry["id"] for entry, _ in items]
        self._save_state()

        # 2. Where the store stood: whatever the report holds uncommitted is
        # committed first, so that one commit is what a soft failure takes
        # the store back to — with every entry the run's agents appended
        # before the wrap-up in it.
        wu["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the wrap-up")
        self._save_state()

        # 3. The branches. Every code repo's base and the doc branch are
        # guarded — held repos too, since the wrap-up may not touch them
        # either — and each tree's post-session branch noted; a repo the
        # wrap-up would branch while it holds uncommitted work is not
        # dispatched into at all, since the wrap-up would carry that work
        # into its commits or the driver discard it after.
        branch = self._wrap_up_branch()
        repos = self._wrap_up_repos(self._held_roots())
        has_doc = writes and bool(self.git("branch", "--list", doc_branch,
                                           root=primary))
        for root, base in self._touched_roots():
            ctx["guard"][(str(root), base)] = self.git("rev-parse", base,
                                                       root=root)
        # With no doc branch yet, the landing below makes one; until the
        # stage has decided, none may exist (a None guard).
        ctx["guard"][(str(primary), doc_branch)] = (
            self.git("rev-parse", doc_branch, root=primary) if has_doc
            else None)
        for root, base in repos:
            home = (doc_branch if has_doc and self._is_primary(root)
                    else base)
            ctx["watch"][str(root)] = {"root": root, "expected": home,
                                       "dirty": self._worktree_dirty(root)}
        for root, _ in self._touched_roots():
            ctx["watch"].setdefault(str(root), {
                "root": root, "expected": self._current_branch(root),
                "dirty": self._worktree_dirty(root)})
        dirty = [root.name for root, _ in repos
                 if ctx["watch"][str(root)]["dirty"]]
        if dirty:
            raise WrapUpLeftOut("uncommitted changes in " + ", ".join(dirty)
                                + " before its dispatch")
        for root, _ in repos:
            home = ctx["watch"][str(root)]["expected"]
            sha = self.git("rev-parse", home, root=root)
            if self.git("branch", "--list", branch, root=root):
                if self._current_branch(root) == branch:
                    self.git("checkout", home, root=root)
                self.git("branch", "-D", branch, root=root)
            self.git("checkout", "-b", branch, sha, root=root)
            wu["repos"][str(root)] = {"branch": branch, "base": sha,
                                      "head": None}
            self._save_state()
            self.log(f"{label} {branch} cut in {root.name} from {home} "
                     f"({sha[:12]})")

        # 4. The dispatch. The spec tree stands on its base, where the
        # session commits the store, as every agent does.
        verdict_path = self.slice_dir / "wrap_up_result.json"
        why = self._dispatch_wrap_up(
            self._wrap_up_prompt(repos, branch, verdict_path), verdict_path,
            wu)

        # 5. After the session, whatever its outcome.
        reasons = [r for r in (why, *self._wrap_up_settle(wu, ctx)) if r]
        if reasons:
            raise WrapUpLeftOut("; ".join(reasons))

        # 6–7. The gate: every other repo it committed to with the gate a
        # phase there gets, then the primary with the doc gate. Nothing has
        # moved a base or the doc branch yet, so a red anywhere leaves it all
        # out — the repos already green included.
        carried: dict[str, int] = {}
        for root, _ in repos:
            info = wu["repos"][str(root)]
            n = self.git("rev-list", "--count", f"{info['base']}..{branch}",
                         root=root)
            if n not in ("", "0"):
                carried[str(root)] = int(n)
        if not carried:
            self.log(f"{label} no commit on any wrap-up branch — nothing to "
                     "gate or land in a code repo")
        for root, base in repos:
            if self._is_primary(root) or str(root) not in carried:
                continue
            green, where = self._wrap_up_sibling_gate(root, branch, base)
            if not green:
                # once more on the same tree before the landing goes on one
                # sample (AIWF-143), as the primary's doc gate is
                self.log(f"{label} the gate in {root.name} is red with its "
                         "commits — once more on the same tree before they "
                         "are left out")
                green, where = self._wrap_up_sibling_gate(root, branch, base)
            if not green:
                raise WrapUpLeftOut(f"the gate in {root.name} is red with its "
                                    f"commits on two runs (output in {where})")
        green_at = None
        if str(primary) in carried:
            green_at = self._wrap_up_primary_gate(ds, branch,
                                                  ctx["watch"][str(primary)])

        # 8. Green. The doc branch moves up to the wrap-up branch, so the
        # doc landing carries both; with no doc phase the doc branch is made
        # here, at the wrap-up branch, for the same landing to take. In every
        # other repo the base fast-forwards, and `_push_doc_siblings` pushes
        # it with the doc-writer's own commits there. Each tree stands on its
        # home branch since the settle; a failure halfway is put back by the
        # leave-out's guard.
        for root, _ in repos:
            if str(root) not in carried:
                continue
            if self._is_primary(root) and not has_doc:
                self.git("checkout", "-b", doc_branch, branch, root=root)
            else:
                self.git("merge", "--ff-only", branch, root=root)
            self.log(f"{label} {carried[str(root)]} commit(s) of {branch} "
                     f"taken into {self._current_branch(root)} in {root.name}")
        if green_at is not None:
            ds["gate_last"] = green_at
        self._wrap_up_decide(ds, wu, "landed")
        self.announce("wrap-up landed")

    def _is_primary(self, root: Path) -> bool:
        return Path(root).resolve() == self.repo_root.resolve()

    def _wrap_up_primary_gate(self, ds: dict, branch: str,
                              watch: dict) -> dict:
        """The doc gate on the wrap-up branch in the primary repo — the doc
        phase's own sweep, run on its commits. Green: that run, for the gate
        stage to take as its first (`gate_last`). Red: run once more on the
        same commits before anything is left out (AIWF-143 — slice 031's
        landing went on one timeout in a suite of 497, and the continuation
        redid its five fixes), and a green there is the landing's green as a
        first one would be. Red twice: once more on the doc branch without
        them, to tell whose red it is — green there, the wrap-up is left out
        and the doc phase goes on from that green; red there too, the
        wrap-up is left out all the same and the red is the doc phase's, for
        the writer's nudge (with no writer nobody is nudged and nothing
        stops: `_wrap_up_decide`).

        A run with its commits that times out counts as a red here
        (`_wrap_up_doc_gate`, AIWF-176 — slice 038's landing went on one run
        of `kc project test` past GATE_TIMEOUT); the run without them is the
        doc phase's own gate, and its timeout stops as it does there."""
        primary = self.repo_root
        home = watch["expected"]
        self.log(f"[wrap-up] the doc gate on {branch}, with its commits")
        self.git("checkout", branch, root=primary)
        try:
            green, log_path, late = self._wrap_up_doc_gate(ds)
            late_again = False
            if not green:
                self.log("[wrap-up] the doc gate "
                         + ("timed out" if late else "is red")
                         + " with its commits — once more on the same tree "
                           "before they are left out")
                green, log_path, late_again = self._wrap_up_doc_gate(ds)
                if green:
                    self.log("[wrap-up] the doc gate is green with its "
                             "commits on its re-run — they land")
            head = self.git("rev-parse", "HEAD", root=primary)
        finally:
            self.git("checkout", home, root=primary)
        if green:
            return {"head": head, "green": True, "log": str(log_path)}
        # Two reds keep their words; a timeout among them says so.
        twice, green_after, red_after = {
            (False, False): ("is red with its commits on two runs",
                             " and green", " and"),
            (True, True): ("timed out with its commits on two runs",
                           " and is green", " and is red"),
            (True, False): ("timed out with its commits, then was red on its "
                            "re-run", ", and is green", ", and is red"),
            (False, True): ("was red with its commits, then timed out on its "
                            "re-run", ", and is green", ", and is red"),
        }[(late, late_again)]
        self.log(f"[wrap-up] the doc gate {twice} — once more on {home} "
                 "without them")
        green_without, log_without = self._run_doc_gate(ds)
        without = {"head": self.git("rev-parse", "HEAD", root=primary),
                   "green": green_without, "log": str(log_without)}
        if green_without:
            raise WrapUpLeftOut(f"the doc gate {twice}{green_after} without "
                                f"them (output in {log_path})", without)
        raise WrapUpLeftOut(f"the doc gate {twice}{red_after} without them — "
                            "that red is the doc phase's (output in "
                            f"{log_without})", without)

    def _wrap_up_doc_gate(self, ds: dict, stem: str = "doc_gate",
                          role: str = "doc-gate",
                          label: str = "[wrap-up]") -> tuple[bool, Path, bool]:
        """One run of the doc gate with the wrap-up's commits: (green, its
        output, whether it timed out). A command past GATE_TIMEOUT is not
        the stop here it is in the doc phase's own gate (`_doc_gate_cmd`):
        the run is red, and gets the re-run a red gets. Any other stop
        passes. The fixes pass's run names its files, rows and lines by
        `stem`, `role` and `label` (`_run_doc_gate`)."""
        try:
            green, log_path = self._run_doc_gate(ds, stem, role, label)
        except Bailout as e:
            if e.reason != "timeout":
                raise
            self.log(f"{label} doc gate #{ds['gate_runs']} timed out — "
                     f"{e.details}")
            return (False, self.slice_dir / f"{stem}_r{ds['gate_runs']}.log",
                    True)
        return green, log_path, False

    def _wrap_up_decide(self, ds: dict, wu: dict, outcome: str) -> None:
        """The stage's outcome and the stage after it, saved together, so a
        crash leaves the ladder either before the decision — and a resume
        starts the stage over — or past it, never at a decided stage it
        would run again.

        The doc phase goes on to its gate whatever the wrap-up did. With no
        writer there is a gate only where there is something to land: a
        landing that ran the doc gate takes it to the gate stage, which
        finds that run on the commit it stands at; a landing in other repos
        alone goes straight to their pushes. Anything else ends the ladder —
        nothing of the wrap-up is there to land. That holds for a wrap-up
        left out on a red the base has without its commits too: this project
        runs no doc gate, so without the wrap-up the run would have
        completed over that red, and the wrap-up is never the reason it
        does not. The red is in the log and in the left-out event."""
        wu["outcome"] = outcome
        last = ds.get("gate_last")
        if ds.get("writer", True):
            ds["stage"] = "gate"
        elif outcome == "landed":
            ds["stage"] = "gate" if last else "siblings"
        else:
            ds.pop("gate_last", None)
            ds["stage"] = "done"
        self._save_state()

    def _phase_roots(self) -> list[Path]:
        """The repos the slice's merged phases landed in, each once, in the
        order the phases merged. A phase merged with no range on record
        names its repo through its Target."""
        ranged, unranged = self._landed()
        roots = [Path(landed["root"]) for _, landed in ranged]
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

    def _wrap_up_gate_text(self, root: Path) -> str:
        """What the wrap-up checks its fixes with in `root`: the targeted
        tests of what it changed, and the verbs that are cheap by nature,
        written for the component it changed; never the suites, which the
        driver's gate after its hand-back runs, once (AIWF-313: in 13 of 13
        wrap-ups that changed code the session ran a component's whole gate,
        13 to 21 minutes, and the driver ran the suites again behind it; no
        red it met was a fix's). A repo whose gate a ruling waives, or with
        no manifest, has none of the driver's behind it, and says so."""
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
        return ("the targeted tests of what you changed, in one process, then "
                f"`kc project lint` and `kc project build` from {root}, each "
                "with `--project <component>` for the component you changed. "
                f"{NOTHING_RAN_HINT}. Not `kc project test`: the driver runs "
                "the suites once, after your hand-back.")

    def _wrap_up_prompt(self, repos: list[tuple[Path, str]], branch: str,
                        verdict_path: Path) -> str:
        rows = [f"  - {root} — branch {branch} — check: "
                f"{self._wrap_up_gate_text(root)}" for root, _ in repos]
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
            spec_root=self.spec_root, spec_prose=spec_prose,
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
            verification_line=(WRAP_UP_VERIFICATION_LINE.format(
                verification_path=self.verification_path)
                if self.cfg.test_phase else ""),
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
            facts["started_at"] = _now_iso()
            self.state["in_flight"] = {
                "phase": None, "role": role, "round": round_,
                "verdict_path": str(verdict_path), "session": None,
                **facts,
            }
            self._save_state()
            t0 = time.monotonic()
            try:
                self._assert_spec_on_base()
                self._assert_current()
                returncode, result = run_kc_session(
                    prompt=prompt, cwd=str(cwd), timeout=TIMEOUTS[role],
                    agent=role, model=model, effort=effort,
                    extra_env=SPAWN_ENV,
                    flags=spawn_flags(role, self.log),
                    progress=lambda line: self._emit(f"    {label} {line}"),
                    on_session=_note_session,
                )
            except subprocess.TimeoutExpired:
                sid = (self.state.get("in_flight") or {}).get("session")
                self.state["in_flight"] = None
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
                self.state["in_flight"] = None
                self._save_state()
                raise
            duration_s = int(time.monotonic() - t0)
            session_id = result.session_id
            verdict = _read_json(verdict_path)
            valid = isinstance(verdict, dict) and _verdict_valid(role, verdict)
            notice = None if valid else session_limit_notice(result)
            if notice is None:
                break
            self.state["in_flight"] = None
            self._record(None, role, round_, "session_limit",
                         notice.replace("\n", " ")[:200], session_id,
                         duration_s, transcript=_transcript_path(cwd, session_id),
                         dispatch=facts)
            self._wait_out_session_limit(notice, label)

        self.state["in_flight"] = None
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
        """After the session, whatever its outcome: what it left uncommitted
        discarded where it left it, the head of each wrap-up branch recorded,
        every tree back on the branch the ladder expects, and a base or the
        doc branch that moved put back where it stood. Returns what it found,
        each a soft failure. Idempotent — the leave-out runs it again, over
        whatever a later step left half done, and a second pass over a
        settled tree finds nothing.

        A tree that held uncommitted work before the dispatch (a held repo:
        the wrap-up is not dispatched into a dirty repo it branches) is left
        as it is — that work is not the wrap-up's to discard. The fixes pass
        settles its own `branch` the same way, under its `label`."""
        problems: list[str] = []
        branch = branch or self._wrap_up_branch()
        for key, watch in ctx["watch"].items():
            root = watch["root"]
            if not watch["dirty"] and self._worktree_dirty(root):
                where = self._current_branch(root)
                self._wrap_up_discard(root)
                problems.append(f"it left uncommitted changes in {root.name} "
                                f"(discarded on {where})")
            info = wu["repos"].get(key)
            if info is not None and self.git("branch", "--list", branch,
                                             root=root):
                info["head"] = self.git("rev-parse", branch, root=root)
            if self._current_branch(root) != watch["expected"]:
                self.git("checkout", watch["expected"], root=root)
        for (key, ref), sha in ctx["guard"].items():
            root = Path(key)
            if sha is None:
                if self.git("branch", "--list", ref, root=root):
                    if self._current_branch(root) == ref:
                        self.git("checkout", self._base_branch(root),
                                 root=root)
                    self.git("branch", "-D", ref, root=root)
                    self.log(f"{label} {ref} in {root.name} deleted — it "
                             "did not exist before the stage")
                continue
            now = self.git("rev-parse", ref, root=root)
            if now == sha:
                continue
            if self._current_branch(root) == ref:
                self.git("reset", "--hard", sha, root=root)
            else:
                self.git("branch", "-f", ref, sha, root=root)
            self.log(f"{label} {ref} in {root.name} was at {now[:12]} — put "
                     f"back to {sha[:12]}")
            problems.append(f"it committed outside its branches ({ref} in "
                            f"{root.name} moved to {now[:12]})")
        self._save_state()
        return problems

    def _wrap_up_discard(self, root: Path) -> None:
        """Discard what the wrap-up left uncommitted in a tree — tracked and
        untracked alike, the slice folder's bookkeeping held out where the
        tree holds it."""
        self._reset_tracked(root)
        pathspec = self._bookkeeping_pathspec(root)
        self.git("clean", "-fd", *(["--", *pathspec] if pathspec else []),
                 root=root)

    def _wrap_up_sibling_gate(self, root: Path, branch: str, base: str,
                              role: str = "wrap-up-gate",
                              label: str = "[wrap-up]") -> tuple[bool, str]:
        """The tests a phase whose Target is this whole repo is gated on, run
        by the driver on the wrap-up branch, a component at a time: (passed,
        where its output is). A repo with no manifest, or one a gate ruling
        waives, passes unrun, as such a phase does. A component whose test
        an earlier green of this run stands for on the branch's tree
        (`_earlier_green`, by the tail's rule: none of its files changed
        since the last sweep, AIWF-313) is not run, the row's `reused`
        naming the run; the first red ends the gate, as kc ends a bare
        `kc project test`, and a component that times out is red. The run
        leaves a `wrap-up-gate` history row, and one thing in it bails: a red
        a container's kill cut short — a service kc says was OOM-killed since
        the command began, a tool container its output says cexec lost
        (`killed_containers`, AIWF-259) — bails `service_oom_killed` with no
        phase, as the phase gate's does, and leaves no row: the memory is
        the operator's, and its red says nothing of the commits. The tree is
        back on `base` either way. What each test that ran counted in its
        own output is the row's `test_counts`, where any counted (D7). The
        fixes pass's run is a `role` of its own, its log lines `label`'s."""
        target = self._repo_path_target(str(root), root)
        ruling = self._gate_ruling(target)
        if ruling is not None:
            self.log(f"{label} the gate in {root.name} is waived by plan.md's "
                     f"`## Driver rulings` (substitute: "
                     f"{ruling.substitute_text}) — not run")
            self._report_ruling(ruling, role.replace("-", " "))
            return True, "waived"
        if target.gate_argv is None:
            self.log(f"{label} no deterministic gate in {root.name} — its "
                     "commits pass unverified")
            return True, "no gate"
        n = 1 + sum(1 for row in self.state["history"]
                    if row.get("role") == role)
        started = _now_iso()
        log_path = self.slice_dir / f"{role.replace('-', '_')}_r{n}.log"
        self.log(f"{label} gate #{n} running in {root.name} on {branch} "
                 f"({' '.join(target.gate_argv)}, over what changed since "
                 "each component's last green)")
        self.git("checkout", branch, root=root)
        t0 = time.monotonic()
        reused: dict[str, str] = {}
        ran: list[tuple[list[str], str, str]] = []
        outcomes: list[str] = []
        counts: list[dict] = []
        tree = None
        try:
            tree = self._tree_now(root)
            with open(log_path, "w") as log_file:
                for component in load_project_dirs(target.gate_cwd):
                    argv = component_gate_argv(component)
                    cmd = " ".join(argv)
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
                    try:
                        outcome = kc_outcome(self._wrap_up_gate_exec(
                            argv, target.gate_cwd, log_file))
                    except subprocess.TimeoutExpired:
                        log_file.write(f"→ timed out after {GATE_TIMEOUT}s\n")
                        outcomes.append("red")
                        break
                    log_file.flush()
                    if outcome == "red":
                        self._wrap_up_kill_check(root, argv, began, log_path,
                                                 label, start)
                    counts += _test_counts(log_path, start,
                                           _file_size(log_path), component,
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

    def _wrap_up_gate_exec(self, argv: list[str], cwd: Path, log_file) -> int:
        """One wrap-up gate command — the seam the wrap-up's tests replace."""
        return self._gate_exec(argv, cwd, log_file)

    def _commit_report(self, message: str, label: str = "[wrap-up]") -> str:
        """Commit the report — the store and the files rendered from it —
        where any changed, staged and committed by name on the spec tree's
        base, as the driver's own report commit is; return the spec repo's
        commit it now stands at. `label` heads the log line."""
        paths = [str(p) for p in (store_path(self.slice_dir), self.report_path,
                                  record_path(self.slice_dir))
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

    def _wrap_up_restore_store(self, sha: str, what: str = "the wrap-up",
                               label: str = "[wrap-up]") -> None:
        """The store as it is in the spec repo's commit `sha`, written over
        the current one, rendered and committed: the entries the run's
        agents appended before the wrap-up are in it, what the wrap-up wrote
        is not. The fixes pass takes its store back the same way, `what`
        and `label` naming it."""
        store = store_path(self.slice_dir)
        text = self.specs_git("show", f"{sha}:./{store.name}")
        tmp = store.with_name(store.name + ".tmp")
        tmp.write_text(text if text.endswith("\n") else text + "\n")
        os.replace(tmp, store)
        self._render_report()
        self._commit_report(f"slice {self.slice_num}: close-out report back to "
                            f"where it stood before {what} ({sha[:12]})",
                            label=label)
        self.log(f"{label} the store is back to {sha[:12]}")

    def _wrap_up_leave_out(self, ds: dict, wu: dict, ctx: dict, reason: str,
                           without: dict | None) -> None:
        """A soft failure, every time the same: the trees put back and every
        guarded ref where it stood — so no commit of the wrap-up reaches a
        base or the doc branch in any repo, the repos whose gate was green
        included; the wrap-up branches stay, unmerged — the store taken
        back, each entry it was given noted with what it did there and why
        it was left out (`wrap_up_dropped`, AIWF-143: without the note the
        store taken back reads as one no wrap-up reached), one event entered
        through the driver's own `_report`, and the ladder moved on. Each
        step is best-effort: the leave-out is what stands between the
        wrap-up and a stopped run, so it cannot be a stop itself.

        Where it left commits on its branches, the event asks to land them:
        its proposal a `fix now` the fixes pass makes on the operator's
        Agree, and its `left_out` record what that landing needs
        — each branch with its cut and its head, and the spec repo's
        commits holding the store before the wrap-up and as it left it,
        committed here before it is taken back (`_wrap_up_landing`)."""
        reason = " ".join(str(reason).split()) or "an unknown failure"
        self.log(f"[wrap-up] left out of the landing: {reason}")
        try:
            self._wrap_up_settle(wu, ctx)
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[wrap-up] the trees could not all be put back ({why})")
        left_at = None
        if wu.get("store"):
            # the store as the wrap-up left it, read before it is taken back
            try:
                left = json.loads(store_path(self.slice_dir).read_text())
            except (OSError, ValueError) as e:
                left = None
                self.log(f"[wrap-up] the store as it left it could not be "
                         f"read ({e}) — its entries are not noted")
            if left is not None:
                # on record in the spec repo, for a landing to bring back
                try:
                    left_at = self._commit_report(
                        f"slice {self.slice_num}: close-out report as the "
                        "wrap-up left it, before it is taken back")
                except Exception as e:
                    why = e.details if isinstance(e, Bailout) else str(e)
                    self.log(f"[wrap-up] the store as it left it was not "
                             f"committed ({why}) — no landing is asked")
            try:
                self._wrap_up_restore_store(wu["store"])
            except Exception as e:
                left = None
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")
            if left is not None and wu.get("entries"):
                branch = self._wrap_up_branch() if wu.get("repos") else None
                try:
                    wrap_up_dropped(self.slice_dir, wu["entries"], left,
                                    reason, branch)
                except Exception as e:
                    self.log(f"[wrap-up] its entries were not noted ({e})")
        ds.pop("gate_last", None)
        if without is not None:
            ds["gate_last"] = without
        wu["reason"] = reason
        try:
            landing = self._wrap_up_landing(wu, left_at)
            body = self._wrap_up_event_body(wu)
            if landing is not None:
                body += "\n\n" + WRAP_UP_LANDING_BODY
            eid = self._report(
                "Notable events",
                WRAP_UP_LEFT_OUT_HEADLINE.format(reason=_clip(reason, 300)),
                body,
                consequence=(WRAP_UP_LEFT_OUT_CONSEQUENCE if landing is None
                             else WRAP_UP_LANDING_CONSEQUENCE),
                provenance="witnessed — the driver's wrap-up stage",
                proposal=None if landing is None else landing["proposal"])
            if eid is not None and landing is not None:
                set_left_out(self.slice_dir, eid, landing["record"])
                self.log(f"[wrap-up] {eid} asks to land its branches: "
                         + landing["proposal"])
        except Exception as e:
            self.log(f"[wrap-up] the event was not entered ({e})")
        self._wrap_up_decide(ds, wu, "left_out")
        self.announce("wrap-up left out")

    def _wrap_up_landing(self, wu: dict, left_at: str | None) -> dict | None:
        """What the left-out event asks to land, where the wrap-up left a
        commit on any of its branches and the store as it left it is on
        record (`left_at`): `{proposal, record}`, the record the event's
        `left_out` — `branches`, a row per repo with a commit on its branch
        (`repo`, `branch`, `cut`, `head`); `store`, the spec repo's commit
        holding the store as the wrap-up left it; `before`, the one holding
        it before the wrap-up; `path`, the store's path in the spec repo at
        both, which a slice's move to `slices/completed/` does not follow;
        and `entries`, the ids it was given. None where there is nothing to
        land."""
        rows = [{"repo": key, "branch": info.get("branch"),
                 "cut": info.get("base"), "head": info.get("head")}
                for key, info in (wu.get("repos") or {}).items()
                if info.get("head") and info.get("base")
                and info["head"] != info["base"]]
        if not rows or not left_at or not wu.get("store"):
            return None
        prefix = self.specs_git("rev-parse", "--show-prefix")
        names = ", ".join(f"`{row['branch']}` in {Path(row['repo']).name}"
                          for row in rows)
        return {
            "proposal": _clip(WRAP_UP_LANDING_PROPOSAL.format(branches=names),
                              asks.PROPOSAL_MAX),
            "record": {"branches": rows, "store": left_at,
                       "before": wu["store"],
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
            paras.append("The store is back to where it stood in the spec "
                         f"repo's `{wu['store'][:12]}`; what the wrap-up wrote "
                         "there is in the history after that commit.")
        return "\n\n".join(paras)

    def _wrap_up_clean_slate(self, doc_branch: str) -> None:
        """A resume into the wrap-up stage starts it again from nothing: each
        tree an interrupted attempt left on its branch put back where the
        ladder expects it (what it held uncommitted discarded), the wrap-up
        branches deleted, a doc branch the attempt had begun to make for a
        project with no doc phase deleted, and the store taken back to where
        it stood before that attempt. Never a failure: what cannot be undone
        is logged, and the stage's own steps meet it again."""
        if self._reattach and self._reattach.get("role") == "wrap-up":
            self._reattach = None
        wu = self.state.get("wrap_up")
        if not isinstance(wu, dict):
            return
        writes = (self.state.get("doc_phase") or {}).get("writer", True)
        branch = self._wrap_up_branch()
        self.log("[wrap-up] the stage starts again from a clean slate")
        for key, info in (wu.get("repos") or {}).items():
            root = Path(key)
            try:
                home = self._base_branch(root)
                if (self._is_primary(root) and writes
                        and self.git("branch", "--list", doc_branch, root=root)):
                    home = doc_branch
                if self._current_branch(root) == info.get("branch", branch):
                    if self._worktree_dirty(root):
                        self._wrap_up_discard(root)
                    self.git("checkout", home, root=root)
                if self.git("branch", "--list", branch, root=root):
                    self.git("branch", "-D", branch, root=root)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] {root.name} not put back ({why})")
        if not writes:
            root = self.repo_root
            try:
                if self.git("branch", "--list", doc_branch, root=root):
                    if self._current_branch(root) == doc_branch:
                        self.git("checkout", self._base_branch(root), root=root)
                    self.git("branch", "-D", doc_branch, root=root)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] {doc_branch} not deleted ({why})")
        if wu.get("store"):
            try:
                self._wrap_up_restore_store(wu["store"])
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[wrap-up] the store could not be taken back ({why})")

    # -- the fixes pass --------------------------------------------------------
    #
    # After the close-out is answered: what the continuation marked `fix now`
    # (`close_out.py fix-now`) is made by a second `dev:wrap-up` dispatch on
    # branches of its own, gated once over the stack as the first wrap-up's
    # commits are, landed and pushed under the run's grants and holds, and
    # recorded by the driver — and a left-out wrap-up's branches, where its
    # event was ruled so, are picked onto those branches and land with them.
    # Its record is state.json's `fixes`. What does not land is carded, for
    # the continuation to file. The one stop is a repo the pass cannot set
    # up (`_fixes_setup`): a bail, `fixes_setup`, before anything is
    # dispatched or carded, every `fix now` mark left on.

    def _fixes_branch(self) -> str:
        return f"phase/{self.slice_num}-fixes"

    def fixes(self) -> None:
        """`run_loop.py fixes`: the fixes pass, on a slice folder wherever it
        stands, `slices/completed/` included. It holds `run.lock` for its
        duration, as `run` does, and records its exit in state.json marked
        as the pass's (`pass: fixes`), so that `wait`, `status` and `stop`
        work on it as on a run. Exit 0 whatever became of the fixes — what
        did is in `fixes` and in `wait`'s end lines; 130 an interrupt, 7
        Pilot's halt, 2 or 3 a refusal at the start; 3 a repo it works in
        that it cannot set up (`_fixes_setup`), with bailout.json's
        `fixes_setup`, nothing carded and every `fix now` mark left on —
        the same command takes the pass up once the repo is back."""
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
        if halt_requested():
            print(f"Halted: {HALT_FILE} is present — Pilot's halt holds, and "
                  "the fixes pass does not start. Run the same command again "
                  "once the file is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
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
        self.state = state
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
        self.state.pop("exit", None)
        # An earlier stop's bailout.json goes with its exit: one present
        # after this pass is this pass's.
        (self.slice_dir / "bailout.json").unlink(missing_ok=True)
        self.state["driver"] = {**self._slice_lock.driver, "pass": "fixes"}
        self.state["in_flight"] = None
        steps = take_close_out_steps(self.state)
        if killed:
            steps = fixes_ended(steps, last_seen)
        # The step its launcher listed pending, on record from here on: the
        # pass starts it, or ends without running and finishes it unrun.
        if not any(s.get("code") == FIXES_STEP for s in steps):
            steps.append(pilot_progress.make_step(FIXES_STEP, FIXES_LABEL))
        self.state[CLOSE_OUT_STEPS] = steps
        self._steps_key = CLOSE_OUT_STEPS
        self._save_state()
        if self.on_start is not None:
            self.on_start()
        try:
            try:
                self.project_dirs = load_project_dirs(self.repo_root)
            except Bailout as e:
                print(f"Error: the fixes pass does not start — {e.details}",
                      file=sys.stderr)
                sys.exit(3)
            self._assert_agents()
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
                {"at": halt.where, "run_phase": "fixes", "ts": _now_iso()})
            self._save_state()
            self.log(f"[fixes] HALTED {halt.where}: {HALT_FILE} is present — "
                     "the same command takes the pass up once it is gone")
            print(f"Halted {halt.where}: {HALT_FILE} is present — run `fixes` "
                  "again once it is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
        except FixesSetupFailed as failed:
            self.devlock.release(self.log)
            self._fixes_bail(failed)
        self.devlock.release(self.log)
        sys.exit(0)

    def _fixes_bail(self, failed: FixesSetupFailed) -> None:
        """The pass's one stop, a repo it cannot set up: bailout.json in
        `_bail`'s schema, reason `fixes_setup`, and exit 3. Not `_bail`:
        the close-out is not rendered over the one Pilot wrote back, and
        the run's `bailouts` are the run's. Nothing is carded, the store is
        not touched, every `fix now` mark stays on and state.json's `fixes`
        entries stay pending — the same command takes the pass up once the
        repo is back."""
        path = self.slice_dir / "bailout.json"
        payload = {"reason": "fixes_setup", "phase": None,
                   "details": failed.details, "consult": None,
                   "question": False, "document": None, "attach": [],
                   "ts": _now_iso()}
        with open(path, "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
        self.log(f"[fixes] BAIL-OUT (fixes_setup): {failed.details[:300]}")
        self.log(f"[fixes] wrote {path}; nothing is carded, and the same "
                 "command takes the pass up once the repo is back")
        print(f"BAIL-OUT (fixes_setup) — see {path}", file=sys.stderr)
        sys.exit(3)

    def _fixes_pass(self) -> None:
        """The pass from where state.json's `fixes` stands: taken up at its
        landing or its record where a crash or a stop left it there — a push
        may be out by then — or started again from a clean slate from
        anywhere before (`_fixes_clean_slate`), as the first wrap-up is. A
        soft failure lands nothing (`_fixes_leave_out`); the record and the
        end follow whatever happened. A repo it cannot set up is no soft
        failure: FixesSetupFailed goes through to `_fixes`, before the
        record and the end."""
        fx = self.state.get("fixes")
        if isinstance(fx, dict) and fx.get("stage") in ("landing", "record"):
            self.log(f"[fixes] the pass is taken up at its {fx['stage']}")
            self._fixes_step_start()
        else:
            if isinstance(fx, dict) and fx.get("stage") not in (None, "done"):
                self._fixes_clean_slate(fx)
            fx = self._fixes_begin()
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
        if fx["stage"] == "landing":
            self._fixes_land(fx)
        if fx["stage"] == "record":
            self._fixes_record(fx)
        self._fixes_end(fx)

    def _fixes_begin(self) -> dict | None:
        """The pass's record, fresh, over what `worklist --fixes` names; None,
        and an outcome `nothing` on record, where it names nothing — the
        pass then ends at once, no dispatch, its step done unrun
        (`fixes_unrun`)."""
        now = _now_iso()
        try:
            items = fixes_worklist(self.slice_dir)
            reason = None
        except ReportError as e:
            items, reason = [], f"its work list could not be read ({e})"
        if not items:
            self.state["fixes"] = {
                "stage": "done", "outcome": "nothing", "reason": reason,
                "started_at": now, "ended_at": now, "entries": {}, "repos": {},
                "gates": []}
            self._save_state()
            # Its step, listed pending, done unrun with no duration, so the
            # continuation's list is whole and no estimate waits on it.
            self._progress(lambda steps: fixes_ended(fixes_unrun(steps, now),
                                                     now))
            self.log("[fixes] " + (reason or "nothing is ruled fix now")
                     + " — the pass ends, nothing done")
            return None
        fx = self.state["fixes"] = {
            "stage": "cut", "outcome": None, "reason": None,
            "started_at": now, "ended_at": None, "store": None,
            "session": None,
            "entries": {entry["id"]: {
                "state": "pending", "landing": bool(entry.get("left_out")),
                "commit": None, "repo": None, "reason": None, "card": None}
                for entry, _ in items},
            "repos": {}, "spec_commits": [], "picked": {}, "gate_runs": 0,
            "gates": []}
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
        started = _now_iso()

        def begin(steps: list[dict]) -> list[dict]:
            steps = pilot_progress.pause(steps, started, CLOSE_OUT_STEP,
                                         reason=FIXES_PAUSE)
            return pilot_progress.start(steps, FIXES_STEP, FIXES_LABEL,
                                        started)

        self._progress(begin)

    def _fixes_run(self, fx: dict, ctx: dict) -> None:
        """The pass up to its landing: its repos set up, the store
        committed, the branches cut, a left-out wrap-up's commits picked,
        the dispatch, the trees settled, the session's card requests read,
        each entry's commits found, and the gate once over the stack. A soft
        failure raises; a repo the pass cannot set up raises
        FixesSetupFailed, a stop, before anything else is done."""
        label, branch = "[fixes]", self._fixes_branch()
        # 1. Each repo the pass works in, on disk and set up as a run's start
        # sets it up, so a gate fails on the fix and not on install state.
        self._fixes_setup()
        # 2. The store as the pass found it, committed: what a clean slate
        # takes it back to, and what the session's writes are read against.
        fx["store"] = self._commit_report(
            f"slice {self.slice_num}: close-out report before the fixes pass",
            label=label)
        self._save_state()
        before = _read_json(store_path(self.slice_dir)) or {}
        # 3. The branches, cut from each repo's current base, in the repos
        # the slice touched less those the plan holds.
        repos = self._wrap_up_repos(self._held_roots())
        for root, base in self._touched_roots():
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
        for root, _ in self._touched_roots():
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
            sha = self.git("rev-parse", base, root=root)
            if self.git("branch", "--list", branch, root=root):
                self.git("branch", "-D", branch, root=root)
            self.git("checkout", "-b", branch, sha, root=root)
            fx["repos"][str(root)] = {"branch": branch, "base": base,
                                      "cut": sha, "head": None, "commits": [],
                                      "landed": None, "pushed": False}
            self._save_state()
            self.log(f"{label} {branch} cut in {root.name} from {base} "
                     f"({sha[:12]})")
        # 4. A left-out wrap-up's landing: its commits picked onto the branch.
        for eid, ent in fx["entries"].items():
            if ent["landing"]:
                self._fixes_pick(fx, eid, branch)
        # 5. The dispatch, over every other entry.
        ids = [eid for eid, ent in fx["entries"].items() if not ent["landing"]]
        reasons: list[str | None] = []
        if ids:
            fx["stage"] = "dispatch"
            self._save_state()
            verdict_path = self.slice_dir / "fixes_result.json"
            round_ = 1 + max((h.get("round") or 1
                              for h in self.state["history"]
                              if h.get("role") == "wrap-up"), default=0)
            reasons.append(self._dispatch_wrap_up(
                self._fixes_prompt(repos, branch, verdict_path), verdict_path,
                fx, label=label, round_=round_, kind="fixes"))
        # 6. After the session, whatever its outcome: the trees settled, and
        # what it took back read off the store.
        reasons += self._wrap_up_settle(fx, ctx, branch=branch, label=label)
        self._fixes_cards_asked(fx, before, ids)
        found = [r for r in reasons if r]
        if found:
            raise FixesLeftOut("; ".join(found))
        # 7. What each branch carries, and an entry with nothing on any.
        self._fixes_read_commits(fx, branch)
        for eid in ids:
            ent = fx["entries"][eid]
            if ent["state"] == "pending" and not self._fixes_entry_commits(fx, eid):
                ent.update(state="carded", card="driver",
                           reason="the wrap-up left it with no fix and no "
                                  "card request")
        self._save_state()
        # 8. The gate, once over the stack.
        fx["stage"] = "gate"
        self._save_state()
        self._fixes_gate(fx, repos, branch)
        fx["stage"] = "landing"
        self._save_state()

    def _fixes_setup(self) -> None:
        """Each repo the pass works in, on disk and set up, before anything
        else of the pass: the primary, every code repo of the run's `bases`
        and every repo a merged phase landed in, each once. The pass runs
        after the run's end, which removes a scratch clone once nothing in
        it is the run's alone (`_remove_scratch_clones`): a clone the plan
        names — a phase's `github:` Target, done or not, or a `## Push
        holds` entry — that is gone is cloned again, unowned, and put on
        the base the run recorded there. Then `kc project setup` in each, as
        at a run's start (`_setup_targets`), whose red stays a warning.

        The roots come from the run's record, never through
        `_resolve_target`: a gone clone the run recorded resolves owned, and
        `ensure_clone` refuses it. A repo that is gone and is no scratch
        clone of the plan's, a clone or a checkout that fails, or a setup
        that raises is FixesSetupFailed, a line per repo."""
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
        try:
            self._setup_targets()
        except Exception as e:
            raise FixesSetupFailed(f"`kc project setup` could not be run: "
                                   f"{_one_line(e)} — fix it, then run the "
                                   "pass again") from e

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

    def _fixes_prompt(self, repos: list[tuple[Path, str]], branch: str,
                      verdict_path: Path) -> str:
        rows = [f"  - {root} — branch {branch} — check: "
                f"{self._wrap_up_gate_text(root)}" for root, _ in repos]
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
            spec_root=self.spec_root,
            hold_block=self._hold_block(WRAP_UP_HOLD_BLOCK),
            plan_path=self.plan_path, slice_dir=self.slice_dir,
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

    def _fixes_read_commits(self, fx: dict, branch: str) -> None:
        """What each fixes branch carries over its cut, `[sha, subject]` in
        order, and the spec repo's commits of the pass (`spec_commits`)."""
        for key, info in fx["repos"].items():
            root = Path(key)
            if not self.git("branch", "--list", branch, root=root):
                info["commits"] = []
                continue
            info["head"] = self.git("rev-parse", branch, root=root)
            out = self.git("log", "--reverse", "--format=%H%x1f%s",
                           f"{info['cut']}..{branch}", root=root)
            info["commits"] = [line.split("\x1f", 1) for line in out.splitlines()
                               if "\x1f" in line]
        fx["spec_commits"] = self._fixes_spec_commits(fx)
        self._save_state()

    def _fixes_spec_commits(self, fx: dict) -> list[list[str]]:
        """The pass's fixes in the spec repo, which the wrap-up commits on
        the branch checked out there, as every agent does: the commits on
        its base since the store the pass began from whose subject names an
        entry of the pass, and that touch more than this slice's folder —
        the store's own commits are not fixes. The tree is shared, so a
        commit of another session's that names the id the same way is
        taken too."""
        start = fx.get("store")
        if not start:
            return []
        try:
            base = self._base_branch(self.spec_root)
            out = self.git("log", "--reverse", "--format=%H%x1f%s",
                           f"{start}..{base}", root=self.spec_root)
            mine = str(self.slice_dir.relative_to(self.spec_root)) + "/"
        except (Bailout, ValueError) as e:
            self.log(f"[fixes] the spec repo's commits not read ({e})")
            return []
        found: list[list[str]] = []
        for line in out.splitlines():
            sha, _, subject = line.partition("\x1f")
            if not any(_names_entry(subject, eid) for eid in fx["entries"]):
                continue
            files = [f for f in self.git("show", "--name-only", "--format=",
                                         sha, root=self.spec_root).splitlines()
                     if f.strip()]
            if files and all(f.startswith(mine) for f in files):
                continue
            found.append([sha, subject])
        return found

    def _fixes_entry_commits(self, fx: dict,
                             eid: str) -> list[tuple[str, str]]:
        """(repo, sha) of each commit the pass made for `eid` — its id in the
        subject, a pick of the left-out wrap-up's not counted — each sha as
        the landing left it (a rebase onto a moved origin maps it,
        `rebased`), the spec repo's last."""
        picked = {old_new[1] for repos in (fx.get("picked") or {}).values()
                  for rows in repos.values() for old_new in rows}
        out: list[tuple[str, str]] = []
        for key, info in fx["repos"].items():
            rebased = info.get("rebased") or {}
            for sha, subject in info.get("commits") or []:
                if sha not in picked and _names_entry(subject, eid):
                    out.append((key, rebased.get(sha, sha)))
        out += [(str(self.spec_root), sha)
                for sha, subject in fx.get("spec_commits") or []
                if _names_entry(subject, eid)]
        return out

    def _fixes_gate(self, fx: dict, repos: list[tuple[Path, str]],
                    branch: str) -> None:
        """The gate once over the stack, as the first wrap-up's: every other
        repo with a commit on its branch with the gate a phase there gets,
        then the primary with the doc gate — each run once more
        on the same tree on a red or a timeout before nothing of
        the pass lands."""
        label = "[fixes]"
        carried = {key for key, info in fx["repos"].items()
                   if info.get("commits")}
        if not carried:
            self.log(f"{label} no commit on any fixes branch — nothing to gate "
                     "or land in a code repo")
            return
        for root, base in repos:
            if self._is_primary(root) or str(root) not in carried:
                continue
            for attempt in (1, 2):
                green, where = self._wrap_up_sibling_gate(
                    root, branch, base, role="fixes-gate", label=label)
                fx["gates"].append({"repo": str(root),
                                    "outcome": "green" if green else "red",
                                    "log": where})
                self._save_state()
                if green:
                    break
                if attempt == 1:
                    self.log(f"{label} the gate in {root.name} is red with the "
                             "fixes — once more on the same tree before "
                             "nothing lands")
            if not green:
                raise FixesLeftOut(f"the fixes were made, and the gate in "
                                   f"{root.name} went red on them twice "
                                   f"(output in {where})")
        primary = next(((root, base) for root, base in repos
                        if self._is_primary(root)), None)
        if primary is not None and str(primary[0]) in carried:
            self._fixes_primary_gate(fx, branch, primary[1])

    def _fixes_primary_gate(self, fx: dict, branch: str, home: str) -> None:
        """The doc gate on the fixes branch in the primary repo,
        run once more on a red or a timeout; red twice, nothing lands."""
        primary = self.repo_root
        self.log(f"[fixes] the doc gate on {branch}, with the fixes")
        self.git("checkout", branch, root=primary)
        late = []
        try:
            for attempt in (1, 2):
                green, log_path, timed_out = self._wrap_up_doc_gate(
                    fx, stem="fixes_doc_gate", role="fixes-doc-gate",
                    label="[fixes]")
                late.append(timed_out)
                fx["gates"].append({"repo": str(primary),
                                    "outcome": ("green" if green else
                                                "timeout" if timed_out
                                                else "red"),
                                    "log": str(log_path)})
                self._save_state()
                if green:
                    break
                if attempt == 1:
                    self.log("[fixes] the doc gate "
                             + ("timed out" if timed_out else "is red")
                             + " with the fixes — once more on the same tree "
                               "before nothing lands")
        finally:
            self.git("checkout", home, root=primary)
        if green:
            return
        went = ("timed out on them twice" if all(late)
                else "went red on them twice" if not any(late)
                else "went red and timed out on them")
        raise FixesLeftOut(f"the fixes were made, and the doc gate {went} "
                           f"(output in {log_path})")

    def _fixes_leave_out(self, fx: dict, ctx: dict, reason: str) -> None:
        """A soft failure — every one of the first wrap-up's: nothing of the
        pass lands. The trees put back and every guarded ref where it stood;
        the fixes branches stay, unmerged, for whoever wants to read them;
        each entry the wrap-up did not take back itself is carded with the
        reason (in the record, `_fixes_record`). The store is not taken back:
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
        fx["reason"] = reason
        fx["stage"] = "record"
        self._save_state()

    def _fixes_land(self, fx: dict) -> None:
        """Each fixes branch fast-forwarded into its base and pushed, as the
        first wrap-up's landing is: a repo the plan holds, or a project that
        does not push, takes the merge and no push; the devlock is held over
        the pushes, where the project names one. A repo already landed — the
        pass taken up after a stop — is passed over. A landing that fails
        stops the landing there: what landed before it stays landed, and the
        entries whose commits did not land are carded with the reason."""
        branch = self._fixes_branch()
        todo = [(Path(key), info) for key, info in fx["repos"].items()
                if info.get("commits") and info.get("landed") is None]
        # A branch that carries nothing has nothing to land, and nothing for
        # anyone to read.
        for key, info in fx["repos"].items():
            if not info.get("commits"):
                with contextlib.suppress(Exception):
                    if self.git("branch", "--list", branch, root=Path(key)) \
                            and self._current_branch(Path(key)) != branch:
                        self.git("branch", "-D", branch, root=Path(key))
        root = None
        try:
            if todo:
                pushing = self._push_on()
                held = self._held_roots()
                if pushing and any(str(r) not in held for r, _ in todo):
                    self._acquire_devlock("fixes landing")
                for root, info in todo:
                    self._fixes_land_repo(root, info, branch,
                                          pushing and str(root) not in held)
                    self._save_state()
        except (KeyboardInterrupt, Halted):
            raise
        except Exception as e:
            why = (e.reason if isinstance(e, FixesLeftOut)
                   else e.details if isinstance(e, Bailout) else str(e))
            where = root.name if root is not None else "a repo"
            fx["failed"] = {"repo": str(root) if root else None, "reason": why}
            if not any(info.get("landed") for info in fx["repos"].values()):
                fx["reason"] = f"its landing failed in {where}: {why}"
            self.log(f"[fixes] the landing stopped in {where}: {why}")
            if root is not None:
                with contextlib.suppress(Exception):
                    base = fx["repos"][str(root)]["base"]
                    if self._current_branch(root) != base:
                        self.git("checkout", base, root=root)
        finally:
            self.devlock.release(self.log)
        fx["stage"] = "record"
        self._save_state()

    def _fixes_land_repo(self, root: Path, info: dict, branch: str,
                         push: bool) -> None:
        """One repo's landing: the base must not have moved since the cut
        but by this landing; pushing, the commits the cut stood on must be
        on origin — the pass pushes its own alone — and a moved origin is
        taken by rebasing the branch onto it, each commit's new sha kept
        (`rebased`). Then the fast-forward, the push, and the branch
        deleted."""
        base, cut, name = info["base"], info["cut"], root.name
        if not self.git("branch", "--list", branch, root=root):
            raise FixesLeftOut(f"{branch} is gone from {name}")
        if not self.git_ok("merge-base", "--is-ancestor", base, branch,
                           root=root):
            raise FixesLeftOut(f"{base} in {name} moved since the fixes branch "
                               "was cut, so the fixes cannot go in as a "
                               "fast-forward")
        if push:
            self.git("fetch", "origin", root=root)
            origin = f"origin/{base}"
            if not self.git_ok("merge-base", "--is-ancestor", cut, origin,
                               root=root):
                raise FixesLeftOut(f"{base} in {name} held commits {origin} "
                                   "lacks when the fixes branch was cut, and "
                                   "the pass pushes its own alone")
            if not self.git_ok("merge-base", "--is-ancestor", origin, branch,
                               root=root):
                if self.git("rev-parse", base, root=root) != cut:
                    raise FixesLeftOut(f"{origin} in {name} moved after the "
                                       f"fixes were merged into {base} — push "
                                       f"{base} there by hand")
                self.git("checkout", branch, root=root)
                rc, out = self._git_attempt("rebase", origin, root=root)
                if rc:
                    self._git_attempt("rebase", "--abort", root=root)
                    self.git("checkout", base, root=root)
                    raise FixesLeftOut(f"the fixes do not rebase cleanly onto "
                                       f"{origin} in {name}")
                rows = self.git("log", "--reverse", "--format=%H%x1f%s",
                                f"{origin}..{branch}", root=root).splitlines()
                info["rebased"] = _match_by_subject(
                    info.get("commits") or [],
                    [line.split("\x1f", 1) for line in rows if "\x1f" in line])
                self.git("checkout", base, root=root)
                self.log(f"[fixes] the fixes rebased onto {origin} in {name}")
        if self._current_branch(root) != base:
            self.git("checkout", base, root=root)
        if self.git("rev-parse", base, root=root) != self.git(
                "rev-parse", branch, root=root):
            self.git("merge", "--ff-only", branch, root=root)
        if push:
            self._halt_point(f"before pushing {base} in {root}")
            self.git("push", "origin", base, root=root)
            info["pushed"] = True
        info["landed"] = self.git("rev-parse", base, root=root)
        # on record before the branch goes: a pass taken up after a stop
        # here finds the repo landed, not its branch gone
        self._save_state()
        self.git("branch", "-D", branch, root=root)
        self.log(f"[fixes] {len(info.get('commits') or [])} commit(s) of "
                 f"{branch} taken into {base} in {name}"
                 + (" and pushed" if push else " — not pushed"))

    def _fixes_record(self, fx: dict) -> None:
        """The record, the driver's, through close_out's functions: each
        landed fix ruled done with what was fixed, the gate on record and
        the commit as the upstream holds it (`fixes_landed`); a left-out
        wrap-up's landing ruled done, and what it wrote to the store brought
        back; each entry that did not land carded — the wrap-up's own card
        request kept, else the driver's (`fixes_card`) — its ruling left
        without a `did` for the continuation to file the card. Then the
        report rendered and committed. Idempotent over a pick-up: an entry
        recorded already is passed over."""
        green = [Path(g["log"]).name for g in fx.get("gates") or []
                 if g.get("outcome") == "green" and g.get("log")]
        gated = (f"the fixes pass's gate green over it ({', '.join(green)})"
                 if green else "no gate of the fixes pass ran on it")
        landed = {key for key, info in fx["repos"].items() if info.get("landed")}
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
                    self._fixes_record_landing(fx, eid, ent, landed, gated)
                else:
                    self._fixes_record_fix(fx, eid, ent, landed, gated)
            if ent["state"] == "carded" and ent.get("card") == "driver":
                try:
                    fixes_card(self.slice_dir, eid, ent["reason"] or "")
                except ReportError as e:
                    self.log(f"[fixes] {eid}'s card request not written ({e})")
            ent["written"] = True
            self._save_state()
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
        fx["ended_at"] = _now_iso()
        self._save_state()

    def _fixes_not_landed(self, fx: dict, keys: list[str]) -> str:
        """Why an entry's commits did not land: the pass's own reason, or the
        landing that stopped short of their repo."""
        if fx.get("reason"):
            return fx["reason"]
        failed = fx.get("failed") or {}
        names = ", ".join(sorted({Path(k).name for k in keys}))
        return (f"the fixes were made and gated green, and their landing in "
                f"{names} did not happen: {failed.get('reason') or 'unknown'}")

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

    def _fixes_record_fix(self, fx: dict, eid: str, ent: dict,
                          landed: set[str], gated: str) -> None:
        mine = self._fixes_entry_commits(fx, eid)
        spec = str(self.spec_root)
        code = [key for key, _ in mine if key != spec]
        if not mine:
            ent.update(state="carded", card="driver",
                       reason=fx.get("reason") or "the wrap-up left it with no "
                                                  "fix and no card request")
            return
        if (fx.get("reason") and code) or any(k not in landed for k in code):
            ent.update(state="carded", card="driver",
                       reason=self._fixes_not_landed(
                           fx, [k for k in code if k not in landed] or code))
            return
        named = "; ".join(f"`{sha[:12]}` in {Path(key).name}" for key, sha in mine)
        key, sha = mine[0] if code else mine[-1]
        pushed = (bool(fx["repos"].get(key, {}).get("pushed")) if key != spec
                  else not self.state.get("spec_unpushed"))
        did = f"fixed in the fixes pass: {named} — " + (
            gated if code else "no gate of the fixes pass covers the spec repo")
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

    def _fixes_record_landing(self, fx: dict, eid: str, ent: dict,
                              landed: set[str], gated: str) -> None:
        """A left-out wrap-up's landing, recorded: its picks landed, what it
        wrote to the store comes back over the store as it stands — every
        commit its strikes name remapped to the one that landed, the
        operator's rulings standing (`restore_wrap_up_writes`) — and the
        event is ruled done, naming what landed."""
        picked = (fx.get("picked") or {}).get(eid) or {}
        if fx.get("reason") or not picked or any(k not in landed for k in picked):
            ent.update(state="carded", card="driver",
                       reason=self._fixes_not_landed(fx, list(picked))
                       if picked else "its branches were not picked")
            return
        final: dict[str, str] = {}
        for key, rows in picked.items():
            rebased = fx["repos"][key].get("rebased") or {}
            for old, new in rows:
                final[old] = rebased.get(new, new)
        named = "; ".join(f"{len(rows)} commit(s) in {Path(key).name}, "
                          f"`{final[rows[-1][0]][:12]}` the last"
                          for key, rows in picked.items())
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
                f"the fixes pass landed its branches ({named})")
            back = (f"; what the wrap-up wrote to the store is back on "
                    f"{_join(restored)}" if restored else "")
        except Exception as e:
            why = e.details if isinstance(e, Bailout) else str(e)
            self.log(f"[fixes] {eid}: what the wrap-up wrote to the store not "
                     f"brought back ({why})")
            back = "; what the wrap-up wrote to the store could not be brought back"
        key = next(iter(picked))
        sha = final[picked[key][-1][0]]
        did = (f"landed the wrap-up's branches in the fixes pass: {named} — "
               f"{gated}{back}")
        try:
            self._fixes_rule(eid, did, key, sha,
                             bool(fx["repos"][key].get("pushed")))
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
        at = _now_iso()

        def end(steps: list[dict]) -> list[dict]:
            steps = fixes_ended(pilot_progress.finish_step(steps, FIXES_STEP,
                                                           at), at)
            return [dict(s, label=label) if s.get("code") == FIXES_STEP
                    else s for s in steps]

        self._progress(end)
        for line in lines:
            self.log(f"[fixes] {line}")
        self.announce("fixes pass over: "
                      + (", ".join(f"{n} {w}" for n, w in counts) or "nothing"))

    def _fixes_clean_slate(self, fx: dict) -> None:
        """A pass that stopped before its landing starts again from nothing:
        each tree it left on its branch put back on its base (what it held
        uncommitted discarded, a pick in progress aborted), the fixes
        branches deleted, and the store taken back to where the pass found
        it. Never a failure: what cannot be undone is logged, and the
        pass's own steps meet it again."""
        branch = self._fixes_branch()
        self.log("[fixes] an earlier pass stopped before its landing — the "
                 "pass starts again from a clean slate")
        for key, info in (fx.get("repos") or {}).items():
            root = Path(key)
            try:
                base = info.get("base") or self._base_branch(root)
                if self._current_branch(root) == branch:
                    self._git_attempt("cherry-pick", "--abort", root=root)
                    if self._worktree_dirty(root):
                        self._wrap_up_discard(root)
                    self.git("checkout", base, root=root)
                if self.git("branch", "--list", branch, root=root):
                    self.git("branch", "-D", branch, root=root)
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[fixes] {root.name} not put back ({why})")
        if fx.get("store"):
            try:
                self._wrap_up_restore_store(fx["store"], what="the fixes pass",
                                            label="[fixes]")
            except Exception as e:
                why = e.details if isinstance(e, Bailout) else str(e)
                self.log(f"[fixes] the store could not be taken back ({why})")

    # -- top level -----------------------------------------------------------

    def _assert_agents(self) -> None:
        """`kc session create-headless --agent` does not validate names — a
        typo'd role spawns a plain SDK session that answers anyway. Assert
        every required definition resolves before dispatching anything."""
        missing = [role for role in REQUIRED_AGENTS
                   if not (AGENTS_DIR / f"{role}.md").is_file()]
        if missing:
            print("Error: agent definition(s) not found: "
                  + ", ".join(missing)
                  + f" (searched {AGENTS_DIR}) — reinstall the dev plugin",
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
            # A plan with no phases is the split step's to plan (the
            # /dev:refactor stage's): the run goes on where the check finds
            # something, and the step plans it from its own count.
            findings, failed = self._start_count()
            none = (f"Error: {self.plan_path} has no `### P<id> — <title>` "
                    "phases, and the refactor check")
            if failed is not None:
                print(f"{none}, whose findings the run's split step would "
                      "plan, could not count: "
                      + failed.replace("\n", "\n  "), file=sys.stderr)
                sys.exit(2)
            if not findings:
                print(f"{none} finds nothing for the run's split step to "
                      "plan.", file=sys.stderr)
                sys.exit(2)
            self.log(f"[refactor] the plan has no phases: the refactor check "
                     f"finds {len(findings)} finding(s), which the split step "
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

    def _run(self) -> None:
        # Before anything is read or written: a halt at the start is not a
        # run, so nothing records it, and the start after it is the same
        # command again.
        if halt_requested():
            print(f"Halted: {HALT_FILE} is present — Pilot's halt holds, and "
                  "the run does not start. Run the same command again once "
                  "the file is gone.", file=sys.stderr)
            sys.exit(EXIT_HALTED)
        if self.state_path.exists():
            if not self.resume:
                print(f"Error: {self.state_path} exists. Pass --resume to "
                      "continue, or delete state.json to restart.",
                      file=sys.stderr)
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
            # Cleared on disk before anything else, `in_flight` still in it:
            # a stale exit under a live run would read as the run's end, and
            # this one may yet be killed before it reattaches. The same write
            # puts this driver's record over the previous one's — the run is
            # wherever this driver runs now. The step the run stopped in is
            # timed from here on, the time it ran before kept: banked at the
            # exit on record, or, for a driver killed with none, up to its
            # last sign of life. The time it stood stopped is not its own.
            killed = self.state.get("exit") is None
            self.state.pop("exit", None)
            self.state["driver"] = dict(self._slice_lock.driver)
            if isinstance(self.state.get("progress"), list):
                self.state["progress"] = self._restart_clock(
                    self.state["progress"], last_seen if killed else None)
            self._save_state()
            self._reattach = self.state.get("in_flight") or None
            self.state["in_flight"] = None
        self._owns_state = True
        if not self.state:
            self.state = {
                "slice": self.slice_name,
                "created_at": _now_iso(),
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
                "consult_seq": 0,
                "in_flight": None,
                "bailouts": [],
                "appended_phases": [],
                "history": [],
            }
        if self.step:
            self.state["step"] = self.step
        (self.slice_dir / "bailout.json").unlink(missing_ok=True)

        # A resume re-enters the stage the bail left off in rather than
        # replaying the consult→test ladder from the top.
        resume_at = self.state.get("run_phase") if self.resume else None

        try:
            # Forced here, inside the try: everything downstream reads it, and
            # a bail handler must never be the first thing to touch it.
            self.log(f"project config: {self.cfg.path}")
            self.project_dirs = load_project_dirs(self.repo_root)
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
            # Before the first dispatch, fresh and resumed alike: a repo
            # whose manifest calls a tool container this pod lacks, or a host
            # whose environment config declares a service it does not run, is
            # a restart only the operator can make.
            self._assert_tools()
            self._assert_services()
            # Then those repos' installs, so a gate fails on the change, not
            # on install state.
            self._setup_targets()

            if resume_at != "docs":
                self._review_state()
                while True:
                    self._run_phases()
                    # What the run grew is split before the loop tail reads
                    # it, once: its split phases loop like any phase.
                    if self._split_step():
                        resume_at = None
                        continue
                    # The slice review before the consult; one a red sweep
                    # held back runs once the consult judged that red.
                    if self._slice_review():
                        resume_at = None
                        continue
                    if resume_at != "test" and self._completion_consult():
                        resume_at = None
                        continue
                    resume_at = None
                    if self._slice_review():
                        continue
                    # The check is behind the run: a seeded sweep, review or
                    # consult it never took is done unrun (AIWF-199).
                    self._finish_unrun("sweep", "review", "consult")
                    if self._test_phase_under_lock():
                        continue
                    break
                # Test-complete: the verification is over and so is the hold.
                # The doc phase's writer and gate run without it; the landing
                # takes it again for the push.
                self.devlock.release(self.log)
                self._settle_push()
            self._doc_phase()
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
            # The interrupt's path at a point where nothing is in flight: no
            # branch restored, `run_phase` left where the resume re-enters.
            self.devlock.release(self.log)
            self._halt(halt)

        self.state["run_phase"] = "done"
        self._save_state()
        self._progress_done()
        # A resume that completed without dispatching anything enters its
        # stops here, with the tree on its base and the run over.
        self._report_bailouts()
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
            resumed = _now_iso()[:16].replace("T", " ")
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

    def _test_phase_under_lock(self) -> bool:
        """The test phase under the devlock, when the project runs one. The
        lock is NOT released between a findings-loop re-entry and the next
        test round — the slice keeps its occupancy while it converges."""
        if not self.cfg.test_phase:
            return False
        # Re-checked here, before the lock, so the test phase never reads a
        # report about a tree that no longer exists — and the sweep's minute
        # is spent outside the hold. After a consult's residue commit the
        # sweep has already run again (`_resweep_after_complete`); this is
        # for a resume into the test stage over a moved tree.
        self._ensure_gate_sweep()
        self._acquire_devlock("test phase")
        return self._test_phase()

    def _acquire_devlock(self, purpose: str) -> None:
        """Idempotent — a caller that finds it held keeps it. The test phase
        takes it for the verification (`_test_phase_under_lock`) and the doc
        landing for its pushes (`_land_doc_branch`, `_push_doc_siblings`);
        each releases its own — the doc landing's once its last push is
        out."""
        if self.devlock.held:
            return
        self.announce(f"acquiring devlock ({purpose})")
        self.devlock.acquire(f"slice {self.slice_num} {purpose}",
                             self.log, self._sleep, halt=halt_requested)

    def _settle_push(self) -> None:
        """The driver's push, for a project that runs no test phase.

        Nothing in the driver pushes a code phase — `_run_phase` ff-merges
        into the base locally, primary repo and siblings alike — so with a
        test phase the push is that phase's, per its procedure doc, and
        `_assert_pushed` is the check that it happened. A project with no
        test phase has no other pusher: without this its siblings never reach
        origin, and if it runs no doc phase either the slice ends with every
        commit still in the pod. The plan's `## Push holds` bind the driver
        exactly as they bind the test phase — a held repo is reported, not
        pushed."""
        if self.cfg.test_phase:
            return
        if not self._push_on():
            self.log("the project does not push — the slice's commits stay "
                     "local")
            return
        held_why = self._held_roots()
        for root, base in self._touched_roots():
            why = held_why.get(str(root))
            if why is not None:
                self._report_hold(root, why)
                continue
            self._halt_point(f"before pushing {base} in {root}")
            self.git("push", "origin", base, root=root)
            self.log(f"pushed {base} in {root}")

    def _bail(self, bail: Bailout) -> None:
        # `run_phase` is left at the stage the run stopped in — that is what
        # `--resume` re-enters in `_run`, instead of replaying the phases →
        # consult → test ladder from the top. The stop itself is on record
        # in `bailouts` and in bailout.json.
        # bailout.json is unlinked on resume; the count lives here so the
        # close-out header can say how often the run stopped, and the details
        # with the stage so the resume can write the stop into the report
        # (`_report_bailouts`).
        # An operator question's document first, so that the records below
        # name it: rendered into the slice's asks/ for the run-slice session
        # to register. One that cannot be written is logged, and the stop
        # stands without it — nothing here may mask the bail.
        document = None
        if bail.question:
            try:
                document = str(render_question_document(
                    self.slice_dir, bail, self.state.get("step")))
                self.log(f"the question's document: {document}")
            except Exception as e:
                self.log(f"the question's document was not written: {e}")
        self.state.setdefault("bailouts", []).append(
            {"reason": bail.reason, "phase": bail.phase,
             "question": bail.question, "ts": _now_iso(),
             "run_phase": self.state.get("run_phase"),
             "details": _clip(bail.details, BAIL_DETAILS_CAP),
             "document": document, "attach": bail.attach})
        self._save_state()
        # The round the resume starts follows this stop.
        track = (f"P{bail.phase}" if bail.phase
                 else BAIL_TRACKS.get(self.state.get("run_phase")))
        if track is not None:
            self._why_next(track, resume_why(bail))
        payload = {
            "reason": bail.reason,
            "phase": bail.phase,
            "details": bail.details,
            "consult": bail.consult,
            "question": bail.question,
            "document": document,
            # slice-relative: the files the session attaches to the document
            "attach": bail.attach,
            "ts": _now_iso(),
        }
        with open(self.slice_dir / "bailout.json", "w") as f:
            json.dump(payload, f, indent=2)
            f.write("\n")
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

    def _halt(self, halt: Halted) -> None:
        """Pilot's halt, met at a safe point: the stop on record in `halts`
        — where, the stage, when — and exit EXIT_HALTED. Not a bail: no
        bailout.json, no close-out render, nothing for the report; the run
        is not over, and `--resume` carries on from the stage it stopped in
        once the file is gone."""
        self.state.setdefault("halts", []).append(
            {"at": halt.where, "run_phase": self.state.get("run_phase"),
             "ts": _now_iso()})
        self._save_state()
        self.log(f"HALTED {halt.where}: {HALT_FILE} is present — state.json "
                 "is current; resume with --resume once it is gone")
        print(f"Halted {halt.where}: {HALT_FILE} is present — resume with "
              "--resume once it is gone.", file=sys.stderr)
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
                 f"{self.state.get('test_rounds', 0)} test round(s), "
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

# The detached driver's control records on the handshake pipe, after
# whatever it wrote to stderr: started (its pid) or the code it exited with
# before it got there. NUL-led, so no message a refusal prints can be one.
DETACH_MARK = b"\0run_loop: "


def detach(body, log_path: Path) -> tuple[int | None, int, str]:
    """Run `body(started)` in a detached grandchild — double fork, its own
    session, stdin and stdout on /dev/null — and return in the parent
    (pid, 0, text) once it has called `started()`, or (None, code, text)
    when it exited before that. `text` is what it wrote to stderr until
    then: until `started()` its stderr is the handshake pipe, so a refusal
    reaches the caller as it does an attached run; after it, stderr is
    log.txt, appended to, so no traceback is lost. The grandchild never
    returns into the caller's stack."""
    sys.stdout.flush()
    sys.stderr.flush()
    read_fd, write_fd = os.pipe()
    first = os.fork()
    if first == 0:
        try:
            os.close(read_fd)
            os.setsid()
            if os.fork() == 0:
                _detached_child(body, log_path, write_fd)
        finally:
            os._exit(0)
    os.close(write_fd)
    data = b""
    with os.fdopen(read_fd, "rb") as pipe:
        while True:
            chunk = pipe.read1(65536)
            if not chunk:
                break
            data += chunk
            mark = data.find(DETACH_MARK)
            if mark >= 0 and b"\n" in data[mark:]:
                break
    os.waitpid(first, 0)
    mark = data.find(DETACH_MARK)
    if mark < 0:
        return None, 1, (data.decode(errors="replace")
                         + "Error: the detached driver died before it "
                           "started\n")
    text = data[:mark].decode(errors="replace")
    verb, _, value = data[mark + len(DETACH_MARK):].decode(
        errors="replace").partition(" ")
    if verb == "started":
        return int(value), 0, text
    return None, int(value), text


def _detached_child(body, log_path: Path, pipe_fd: int) -> None:
    # A shell's background job may start with SIGINT ignored, and a driver
    # that ignores it is one `stop` cannot interrupt.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    null = os.open(os.devnull, os.O_RDWR)
    os.dup2(null, 0)
    os.dup2(null, 1)
    os.dup2(pipe_fd, 2)
    os.close(null)
    # Fresh writers on fds 1 and 2: whatever sys.stdout and sys.stderr were
    # in the parent (a test runner's capture), the driver's are these.
    sys.stdout = open(1, "w", buffering=1, closefd=False)
    sys.stderr = open(2, "w", buffering=1, closefd=False,
                      errors="backslashreplace")
    started = False

    def start() -> None:
        nonlocal started
        sys.stderr.flush()
        os.write(pipe_fd, DETACH_MARK + f"started {os.getpid()}\n".encode())
        log = os.open(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        os.dup2(log, 2)
        os.close(log)
        os.close(pipe_fd)
        started = True

    try:
        body(start)
        code = 0
    except SystemExit as e:
        if e.code is not None and not isinstance(e.code, int):
            print(e.code, file=sys.stderr)
        code = _exit_status(e)
    except BaseException as e:
        traceback.print_exc()
        code = _exit_status(e)
    with contextlib.suppress(Exception):
        sys.stdout.flush()
        sys.stderr.flush()
    if not started:
        os.write(pipe_fd, DETACH_MARK + f"exit {code}\n".encode())
    os._exit(code)


def cmd_fixes(args) -> None:
    """`fixes`: the fixes pass on a slice folder whose run is over."""
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    loop = RunLoop(slice_dir, resume=True, verbose=args.verbose,
                   spec_push=bool(args.spec_push))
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
                   spec_push=bool(getattr(args, "spec_push", False)))
    if args.dry_run:
        cmd_dry_run(loop)
        return
    print(f"run loop log: {loop.log_path}", flush=True)
    if args.detach:
        # A fresh run's steps go to Pilot all pending before any of them is
        # published begun (AIWF-200); a resume's as they stood before the
        # driver went on, read now, before it is spawned.
        before = _read_json(loop.state_path) if args.resume else None
        held = before.get("progress") if isinstance(before, dict) else None

        def first() -> None:
            if args.resume:
                publish_as_it_stood(held, loop.log_path, loop.repo_root)
            else:
                publish_pending_first(loop.state_path, loop.log_path,
                                      loop.repo_root)

        run_detached(loop, Path(args.slice_dir), first=first)
        return
    loop.run()


def gate_mark_minutes(root: Path | None = None) -> int:
    """The `[progress] gate_mark_minutes` of the repo at `root` — of the
    repo this process's cwd is in, where None — as the publishers mark a
    code round's step against it; pilot_progress.GATE_MARK_MINUTES where
    there is no repo, no `.aiworkflowrc`, or one that does not read: a
    publication is never refused over the setting."""
    try:
        if root is None:
            found = subprocess.run(
                ["git", "rev-parse", "--show-toplevel"],
                capture_output=True, text=True, timeout=30)
            if found.returncode != 0 or not found.stdout.strip():
                return pilot_progress.GATE_MARK_MINUTES
            root = Path(found.stdout.strip())
        return project_config.load(Path(root)).gate_mark_minutes
    except (OSError, subprocess.SubprocessError, project_config.ConfigError):
        return pilot_progress.GATE_MARK_MINUTES


def publish_pending_first(state_path: Path, log_path: Path,
                          root: Path | None = None) -> None:
    """A fresh run's first publication, from the launcher — a process of
    the session's own, with its live Pilot credentials: the list the driver
    seeded, every step pending and none with a duration
    (pilot_progress.pending_first), whatever the driver has started since,
    so that each step stands listed ahead on Pilot's side when it starts.
    The first `wait` then publishes it as it stands. Best-effort as every
    publication is: no list sends nothing, and a send that fails is a line
    in the slice's log."""
    state = _read_json(state_path)
    steps = state.get("progress") if isinstance(state, dict) else None
    if not isinstance(steps, list) or not steps:
        return
    pilot_progress.publish_steps(
        pilot_progress.pending_first(steps),
        lambda text: _append_wait_line(log_path, text, tag="launch"),
        gate_mark_minutes=gate_mark_minutes(root))


def publish_as_it_stood(steps, log_path: Path,
                        root: Path | None = None) -> None:
    """A launch's first publication of a list read before its driver was
    spawned — a resume's `progress`, the fixes pass's close-out list
    (`fixes_launch_steps`) — as it stood then: done steps done, a step the
    stop left active still active, pending ones pending, whatever the
    driver has moved on to since, so that a step it starts after the launch
    stood on the work item's first list (AIWF-200). Best-effort as
    `publish_pending_first`: no list sends nothing."""
    if not isinstance(steps, list) or not steps:
        return
    pilot_progress.publish_steps(
        [dict(s) for s in steps if isinstance(s, dict)],
        lambda text: _append_wait_line(log_path, text, tag="launch"),
        gate_mark_minutes=gate_mark_minutes(root))


def _active_fixes(state: dict) -> list[dict]:
    progress = state.get("progress")
    return [s for s in progress if isinstance(s, dict)
            and s.get("code") == FIXES_STEP
            and s.get("state") == pilot_progress.ACTIVE] \
        if isinstance(progress, list) else []


def close_out_steps(state) -> list[dict]:
    """The close-out continuation's list as state.json holds it
    (CLOSE_OUT_STEPS), copied — and, on a state from before that list kept
    the fixes pass's step, the `fixes` step a pass still in flight left
    active in the run's `progress`, so that a pass relaunched across the
    release keeps its one step. A `fixes` step done in `progress` is an
    earlier continuation's, and stays the run's record."""
    if not isinstance(state, dict):
        return []
    held = state.get(CLOSE_OUT_STEPS)
    steps = [dict(s) for s in held if isinstance(s, dict)] \
        if isinstance(held, list) else []
    if any(s.get("code") == FIXES_STEP for s in steps):
        return steps
    return steps + [dict(s) for s in _active_fixes(state)[:1]]


def take_close_out_steps(state: dict) -> list[dict]:
    """`close_out_steps`, the step it moved over from the run's `progress`
    taken out of it."""
    steps = close_out_steps(state)
    held = state.get(CLOSE_OUT_STEPS)
    if not (isinstance(held, list) and any(
            isinstance(s, dict) and s.get("code") == FIXES_STEP
            for s in held)) and _active_fixes(state):
        state["progress"] = [s for s in state["progress"]
                             if not (isinstance(s, dict)
                                     and s.get("code") == FIXES_STEP
                                     and s.get("state")
                                     == pilot_progress.ACTIVE)]
    return steps


def fixes_ended(steps: list[dict], at) -> list[dict]:
    """The close-out continuation's list as the fixes pass leaves it at
    `at` — its end, its driver's exit, or a killed driver's last sign of
    life: the `fixes` step's open stretch banked up to it, so the time the
    pass then stands stopped is not its own, and the close-out's clock,
    paused while the pass ran, running again from it. With no `at`, a
    killed pass and no log to tell when it died, the open stretch is
    dropped and the close-out stays paused until the pass's next start or
    end."""
    if at is None:
        for step in [s for s in steps if s.get("code") == FIXES_STEP
                     and s.get("state") == pilot_progress.ACTIVE
                     and not s.get("paused") and s.get("started")]:
            steps = pilot_progress.bank(steps, step["started"], FIXES_STEP)
        return steps
    steps = pilot_progress.bank(steps, at, FIXES_STEP)
    return pilot_progress.resume(steps, at, CLOSE_OUT_STEP, reason=FIXES_PAUSE)


def fixes_unrun(steps: list[dict], at) -> list[dict]:
    """The close-out continuation's list with a `fixes` step still pending
    — listed by the pass's launcher, never started: the pass found nothing
    marked, or stopped before it began — done unrun at `at`, with no
    duration, so the list is whole and no estimate counts a step that never
    runs. A `fixes` step that ran is left as it is."""
    if not any(s.get("code") == FIXES_STEP
               and s.get("state") == pilot_progress.PENDING for s in steps):
        return steps
    return pilot_progress.finish_step(steps, FIXES_STEP, at)


def fixes_launch_steps(state) -> list[dict] | None:
    """The list the fixes pass's launcher publishes, from state.json as it
    stood before the pass was spawned: the close-out continuation's
    (`close_out_steps`), with `fixes` pending at its end where it holds
    none, so that the pass's step stands listed before its `wait` publishes
    it begun (D2), and as it stood where an earlier attempt left one. None
    with no state."""
    if not isinstance(state, dict):
        return None
    steps = close_out_steps(state)
    if not any(s.get("code") == FIXES_STEP for s in steps):
        steps.append(pilot_progress.make_step(FIXES_STEP, FIXES_LABEL))
    return steps


def steps_shown(state) -> list | None:
    """The list a `wait` on a loop's state file publishes and names in its
    `running` line: the loop's `progress`, or, where the driver is the fixes
    pass, the close-out continuation's (`close_out_steps`) — that work
    item's, never the run's (D2). None where it holds none."""
    if not isinstance(state, dict):
        return None
    driver = state.get("driver")
    if isinstance(driver, dict) and driver.get("pass") == "fixes":
        return close_out_steps(state) or None
    steps = state.get("progress")
    return steps if isinstance(steps, list) else None


class StatePublisher(pilot_progress.Publisher):
    """`wait`'s publisher over a loop's state file, sending the list
    `steps_shown` reads from it."""

    def _read(self) -> list[dict] | None:
        try:
            state = json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return None
        steps = steps_shown(state)
        if steps is None:
            return None
        return pilot_progress.sanitize(
            steps, why=True, gate_mark_minutes=self.gate_mark_minutes,
            loop=self.loop)


def close_out_progress(steps: list[dict], state: str, at: str) -> list[dict]:
    """The close-out continuation's list once its session's `progress
    --close-out <state>` took it at `at`. `pending`: a fresh list, the
    `close-out` step pending alone — each continuation is a work item of
    its own, whose list starts empty. `active`: `close-out` started, put on
    the list where the pending was skipped. `done`: `close-out` finished,
    with the seconds its clock ran — none where it never started — and the
    rest as it stood, `fixes` done with its own."""
    if state == pilot_progress.PENDING:
        return [pilot_progress.make_step(CLOSE_OUT_STEP, CLOSE_OUT_LABEL)]
    if state == pilot_progress.ACTIVE:
        return pilot_progress.start(steps, CLOSE_OUT_STEP, CLOSE_OUT_LABEL, at)
    if not any(s.get("code") == CLOSE_OUT_STEP for s in steps):
        steps = [pilot_progress.make_step(CLOSE_OUT_STEP, CLOSE_OUT_LABEL),
                 *steps]
    return pilot_progress.finish_step(steps, CLOSE_OUT_STEP, at)


def cmd_progress(args) -> None:
    """`progress --close-out`: the close-out continuation's session's
    publish of its own step (D2) — `start` before its first step, which
    lists the step pending and then starts it, two publications in that
    order (PROGRESS_START), then `done` after its last — kept in
    state.json's CLOSE_OUT_STEPS between the calls (`close_out_progress`)
    and sent with the rest of that list, `fixes` as it stands, from this
    process's own environment (pilot_progress.publish_steps). `pending`
    and `active` each make one of `start`'s two moves, as they did before
    `start` took both. Each move writes the state and sends the list as its
    own call would. The run's `progress` and `updated_at` are left as the
    run left them. Refused (exit 2) while a driver holds run.lock, whose
    state it would write under; else exit 0 whatever Pilot answered, what
    could not be published in log.txt and nothing on stdout."""
    slice_dir = Path(args.slice_dir)
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    state_path = slice_dir / "state.json"
    state = _read_json(state_path)
    if not isinstance(state, dict):
        print(f"Error: {state_path} does not exist or does not read — the "
              "run loop has not run this slice, and the close-out follows "
              "its run.", file=sys.stderr)
        sys.exit(2)
    if lock_held(slice_dir / "run.lock"):
        print(f"Error: {slice_dir / 'run.lock'} is held — a driver is running "
              "this slice, and its state is its own: publish the close-out's "
              "step once it has ended.", file=sys.stderr)
        sys.exit(2)
    log_path = slice_dir / "log.txt"

    def log_line(text: str) -> None:
        _append_wait_line(log_path, text, tag="progress")

    held = state.get(CLOSE_OUT_STEPS)
    steps = ([dict(s) for s in held if isinstance(s, dict)]
             if isinstance(held, list) else [])
    moves = ((pilot_progress.PENDING, pilot_progress.ACTIVE)
             if args.close_out == PROGRESS_START else (args.close_out,))
    for move in moves:
        steps = close_out_progress(steps, move, _now_iso())
        state[CLOSE_OUT_STEPS] = steps
        _write_state(state_path, state)
        RunRecords(run_records_dir(slice_dir), log_line).write("state.json",
                                                               state)
        pilot_progress.publish_steps(steps, log_line)
    sys.exit(0)


def run_detached(loop, slice_arg: Path, script: Path = SCRIPT,
                 method: str = "run", first=None) -> None:
    """`run --detach`, either loop's, and `fixes --detach`: the driver goes
    on in its own session, and this process says how to wait on it. `loop`
    has `log_path`, an `on_start` it calls past its refusals, and the
    `method` it runs (`run()`, or the fixes pass's `fixes()`); `script` is
    the loop's own file, whose `stop` and `wait` the lines name. `first`,
    where given, is called once the driver has started and before the lines
    hand the run back — a launch's first publication (`publish_pending_first`,
    `publish_as_it_stood`, plan_loop's `publish_launch`); whatever it raises
    is dropped, so it never fails the launch."""

    def body(started) -> None:
        loop.on_start = started
        getattr(loop, method)()

    pid, code, text = detach(body, loop.log_path)
    if text:
        sys.stderr.write(text)
        sys.stderr.flush()
    if pid is None:
        sys.exit(code)
    if first is not None:
        with contextlib.suppress(Exception):
            first()
    print(f"driver detached: pid {pid} — it outlives this shell; "
          f"`{script.name} stop` interrupts it", flush=True)
    print(f"next: python3 {script} wait {os.path.abspath(slice_arg)}",
          flush=True)
    print(wait_timeout_line(), flush=True)


# `wait` — what the stage's session waits on inside its turn (pilot.md § A
# turn's end is the run's end): a foreground call under the Bash tool's cap,
# re-armed with nothing read in between. Its output is a signal for that
# session, never a report: one state line, then what it needs to act. Each
# return costs the session a model call, so the call is as long as the cap
# lets it be (`wait_default`).
WAIT_DEFAULT = 540          # inside the tool's ten minutes, where no cap is set
WAIT_CEILING = 3300         # the longest default, whatever the cap
WAIT_HEADROOM = 60          # seconds the default leaves under the cap
WAIT_FOR_HELP = (
    "give up waiting after this long (default: a minute under the Bash "
    "tool's cap, BASH_MAX_TIMEOUT_MS in this environment, at most "
    f"{WAIT_CEILING}; {WAIT_DEFAULT} where it is unset); refused under "
    f"{WAIT_DEFAULT}, or under a shorter default, while the driver runs")
WAIT_POLL = 10              # seconds between lock probes
WAIT_RUNNING = 5            # wait's own exit codes, not the run's
WAIT_KILLED = 6
STOP_WAIT = 120
STOP_POLL = 1


BASH_TOOL_MAX_MS = 600000  # the Bash tool's own maximum, where no cap is set


def bash_cap_ms(environ=None) -> int | None:
    """The Bash tool's cap on a foreground call, in milliseconds —
    BASH_MAX_TIMEOUT_MS, which the host's settings put in a session's
    environment — where it is a positive whole number; None otherwise."""
    env = os.environ if environ is None else environ
    try:
        cap_ms = int((env.get("BASH_MAX_TIMEOUT_MS") or "").strip())
    except ValueError:
        return None
    return cap_ms if cap_ms > 0 else None


def wait_default(environ=None) -> int:
    """`wait`'s seconds when `--for` gives none: WAIT_HEADROOM under the
    Bash tool's cap on a foreground call (`bash_cap_ms`), and at most
    WAIT_CEILING. Unset, not a whole number, or a cap that leaves nothing
    under it: WAIT_DEFAULT, inside the tool's own ten minutes."""
    cap_ms = bash_cap_ms(environ)
    if cap_ms is None:
        return WAIT_DEFAULT
    seconds = min(WAIT_CEILING, cap_ms // 1000 - WAIT_HEADROOM)
    return seconds if seconds > 0 else WAIT_DEFAULT


def wait_floor(environ=None) -> int:
    """The shortest `--for` a `wait` on a live driver takes: WAIT_DEFAULT, or
    the default itself where the cap makes that shorter. Claude Code 2.1.354
    tells a session on Opus 5.6 after a long command to "make slow commands
    finish sooner", and two stage sessions took their waits down to
    `--for 10`, over 850 calls each, every one a read of the whole
    conversation (AIWF-312)."""
    return min(WAIT_DEFAULT, wait_default(environ))


def wait_timeout_line(environ=None) -> str:
    """The line after every `next:` line that names a `wait`: the `timeout`
    the session's Bash call for that wait takes — the cap (`bash_cap_ms`),
    or BASH_TOOL_MAX_MS where none is set. Since 0.10.39, 12 of 221 stage
    waits passed 600000 on a host that allows 3600000, ran past it and were
    moved to the background (AIWF-132's review)."""
    return f"timeout: {bash_cap_ms(environ) or BASH_TOOL_MAX_MS}"


def _ended_lines(code: int, slice_dir: Path) -> list[str]:
    """What an ended run leaves for the session: the exit, and by it where a
    halt stopped, or a stop's reason with the document to register and an
    `attach:` line per file it carries — or, for an error, the record to
    diagnose from."""
    lines = [f"ended: exit {code}"]
    if code == EXIT_HALTED:
        halts = (_read_json(slice_dir / "state.json") or {}).get("halts") or []
        where = halts[-1].get("at") if halts else None
        lines.append(f"halted: {where or 'at a safe point'}")
        return lines
    if code not in (3, 4):
        return lines
    bail = _read_json(slice_dir / "bailout.json") or {}
    lines.append(f"reason: {bail.get('reason')}"
                 + (f" (P{bail['phase']})" if bail.get("phase") else ""))
    if bail.get("document"):
        lines.append(f"document: {bail['document']}")
    lines += [f"attach: {os.path.abspath(slice_dir / rel)}"
              for rel in bail.get("attach") or () if isinstance(rel, str)]
    lines.append(f"bailout: {os.path.abspath(slice_dir / 'bailout.json')}")
    return lines


def _wait_ended(record: dict, slice_dir: Path) -> list[str]:
    """`wait`'s lines for an exit on record: the run's (`_ended_lines`), or
    the fixes pass's — its exit, then where a halt stopped it, at exit 0 a
    line per entry it took (`fixes_lines`), or at its bail (exit 3 with a
    bailout.json, `fixes_setup`) the reason, the file, and the pass's own
    command as the relaunch, the same `_wait_relaunch` names for a gone
    pass."""
    code = record.get("code")
    if record.get("pass") != "fixes":
        return _ended_lines(code, slice_dir)
    lines = [f"ended: exit {code}"]
    state = _read_json(slice_dir / "state.json") or {}
    bail_path = slice_dir / "bailout.json"
    if code == EXIT_HALTED:
        halts = state.get("halts") or []
        where = halts[-1].get("at") if halts else None
        lines.append(f"halted: {where or 'at a safe point'}")
    elif code == 0:
        lines += fixes_lines(state.get("fixes"))
    elif code == 3 and bail_path.is_file():
        bail = _read_json(bail_path) or {}
        where = os.path.abspath(slice_dir)
        lines += [f"reason: {bail.get('reason')}",
                  f"bailout: {os.path.abspath(bail_path)}",
                  f"next: python3 {SCRIPT} fixes {where} --detach"]
    return lines


def _wait_relaunch(state: dict, where: str) -> str:
    """The relaunch `wait` names for a driver gone with no exit on record:
    the fixes pass's own command where the driver was the pass's, else the
    run's resume."""
    driver = state.get("driver") if isinstance(state, dict) else None
    if isinstance(driver, dict) and driver.get("pass") == "fixes":
        return f"fixes {where} --detach"
    return f"run {where} --resume --detach"


def cmd_wait(args) -> None:
    """Block until the run ends or `--for` seconds pass, then say which, and
    nothing a session must read: `running` and the step the run is in, with
    the wait to re-arm, `ended: exit <n>` with what the exit leaves, or
    `gone` with the relaunch. A fixes pass is waited on the same way."""
    wait_on_driver(Path(args.slice_dir), "state.json", "run.lock", "log.txt",
                   args.for_seconds, SCRIPT, _wait_relaunch, _wait_ended)


def wait_on_driver(slice_dir: Path, state_name: str, lock_name: str,
                   log_name: str, for_seconds: float | None, script: Path,
                   relaunch: str, ended) -> None:
    """Either loop's `wait`: block while the driver runs or until
    `for_seconds` pass (None: `wait_default()`), then print the signal and
    exit with its code —
    `running`, with the step the driver's state file holds active and how
    long it has run in it (`running: P4 code, 12m`,
    pilot_progress.active_summary; bare where no step is active), and the
    wait to re-arm with its `timeout:` line (5), `ended(record, slice_dir)`'s lines
    for the exit recorded in `state_name` (0), or `gone` and the relaunch
    with `relaunch`'s flags (6) — or, `relaunch` a callable, the command
    `relaunch(state, where)` names. Liveness is the flock or, on this host,
    the pid the state file records (`recorded_driver_live`), read again at
    each probe: a lock put back under a live driver is not `gone`.

    A `for_seconds` under `wait_floor()` is refused while the driver runs (2),
    with the wait to run instead. It is not raised: the session sized its Bash
    call's `timeout` to the short wait, and a longer one would run past that
    and be moved to the background.

    Meanwhile it publishes the driver's steps to Pilot (pilot_progress), the
    list `steps_shown` reads — a fixes pass's, the close-out continuation's:
    at its first probe, at every probe that finds the list changed, and once
    more as it returns, each step's mark computed at the publication against
    the `gate_mark_minutes` of the repo it is run from (`gate_mark_minutes`),
    so a code round's gate still running marks its step as soon as it passes
    them. The driver holds no Pilot credential — this process
    is the Pilot session's, so its token is the live one. What could not be
    published goes to the slice's log `log_name`, never to the output: the
    signal and the exit code are the same with Pilot there, failing or
    absent."""
    state_path = slice_dir / state_name
    if not slice_dir.is_dir():
        print(f"Error: slice directory not found: {slice_dir}",
              file=sys.stderr)
        sys.exit(2)
    if not state_path.exists():
        print(f"Error: {state_path} does not exist — the driver never "
              "started", file=sys.stderr)
        sys.exit(2)
    lock_path = slice_dir / lock_name
    where = os.path.abspath(slice_dir)
    again = f"next: python3 {script} wait {where}\n{wait_timeout_line()}"

    def running(state) -> bool:
        driver = state.get("driver") if isinstance(state, dict) else None
        return (lock_held(lock_path)
                or recorded_driver_live(driver) is not None)

    if for_seconds is None:
        for_seconds = wait_default()
    elif for_seconds < wait_floor() and running(_read_json(state_path)):
        print(f"Error: --for {for_seconds:g} is too short. The loop runs on "
              "its own, so a shorter wait finishes nothing sooner, and each "
              "return costs the session a call. Run the wait as it stands "
              f"here, with no --for:\n{again}", file=sys.stderr)
        sys.exit(2)
    deadline = time.monotonic() + for_seconds
    progress = StatePublisher(
        state_path, lambda text: _append_wait_line(slice_dir / log_name, text),
        gate_mark_minutes=gate_mark_minutes())
    progress.publish(force=True)
    while running(_read_json(state_path)):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(WAIT_POLL, remaining))
        progress.publish()

    progress.publish(force=True)
    state = _read_json(state_path) or {}
    record = state.get("exit")
    if running(state):
        stands = pilot_progress.active_summary(steps_shown(state))
        code, lines = WAIT_RUNNING, [
            f"running: {stands}" if stands else "running", again]
    elif record is not None:
        code, lines = 0, ended(record, slice_dir)
    else:
        tail = (relaunch(state, where) if callable(relaunch)
                else f"run {where} {relaunch}")
        code, lines = WAIT_KILLED, [
            "gone: the driver left no exit record",
            f"next: python3 {script} {tail}"]
    print("\n".join(lines), flush=True)
    sys.exit(code)


def _append_wait_line(log_path: Path, text: str, tag: str = "wait") -> None:
    """One `[wait]` line in the slice's log — `[<tag>]` for another of the
    session's processes, plan_loop's `progress` — in the loops' line format.
    The driver may be appending to the same file: one write of the whole
    line on an O_APPEND descriptor, so the two never interleave inside a
    line. A log that cannot be written loses the line, nothing more."""
    line = f"[{_now_hms()}] [{tag}] {text}\n".encode()
    try:
        fd = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        try:
            os.write(fd, line)
        finally:
            os.close(fd)
    except OSError:
        pass


def cmd_stop(args) -> None:
    """SIGINT the slice's driver — its KeyboardInterrupt path: leases given
    back, state current, the in-flight session left for the resume to
    reattach, exit 130 — and wait for it to let the lock go. Only the
    driver's own pid: the session it runs is the resume's to pick up."""
    slice_dir = Path(args.slice_dir)
    sys.exit(stop_driver(slice_dir / "run.lock", slice_dir / "state.json"))


def stop_driver(lock_path: Path, state_path: Path | None) -> int:
    """SIGINT the driver holding `lock_path` — the pid its note names, on
    this host only — wait up to STOP_WAIT for it to let the lock go, and
    answer `stop`'s exit code: 0 stopped · 1 no driver running, or still
    running after the wait · 2 the driver is on another host, or the note
    names no pid. With `state_path`, the exit the driver recorded there is
    printed; the plan loop, which records none, passes None. Shared by both
    loops' `stop`."""
    if not lock_held(lock_path):
        print(f"no driver is running {lock_path.parent}: {lock_path.name} "
              "is free")
        return 1
    fields = note_fields(holder_note(lock_path))
    here = socket.gethostname()
    if fields.get("host") != here:
        env = fields.get("environment")
        where = f" (environment {env})" if env and env != "(unset)" else ""
        print(f"Error: the driver holding {lock_path} runs on host "
              f"{fields.get('host') or '(unknown)'}{where}, not on {here} — "
              "its pid means nothing here.", file=sys.stderr)
        return 2
    try:
        pid = int(fields.get("pid", ""))
    except ValueError:
        print(f"Error: {lock_path} names no driver pid.", file=sys.stderr)
        return 2
    try:
        os.kill(pid, signal.SIGINT)
    except ProcessLookupError:
        print(f"Error: pid {pid} from {lock_path} is not running, yet the "
              "lock is held.", file=sys.stderr)
        return 1
    print(f"sent SIGINT to the driver (pid {pid}); waiting up to "
          f"{STOP_WAIT}s for it to stop", flush=True)
    deadline = time.monotonic() + STOP_WAIT
    while lock_held(lock_path):
        if time.monotonic() >= deadline:
            print(f"the driver (pid {pid}) still holds {lock_path.name} "
                  f"after {STOP_WAIT}s")
            return 1
        time.sleep(STOP_POLL)
    if state_path is None:
        print("stopped")
        return 0
    record = (_read_json(state_path) or {}).get("exit")
    if record is None:
        print("stopped, but it left no exit record")
    else:
        print(f"stopped: exit {record.get('code')}")
    return 0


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
    split step will append (`_dry_run_split`); `claimer` is the phase whose
    `Creates:` gives a repo with no manifest its gate."""
    if target.gate_argv:
        gate = " ".join(target.gate_argv)
    elif claimer is not None:
        gate = (f"{' '.join(REPO_GATE_ARGV)} (gated once "
                f"P{claimer.id} adds the manifest)")
    else:
        gate = None
    if loop._is_root(target):
        gate += f" (else {' '.join(REPO_GATE_ARGV)} when it runs nothing)"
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
    """A plan with no phases, as the run's split step will plan it: the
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
                          "for the split step to plan")
            return
        groups = loop._split_targets(findings)
    except Bailout as bail:
        errors.append("no phases, and the split step cannot plan: "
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
    otherwise. A plan with no phases lists the phases the split step will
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
        loop.project_dirs = load_project_dirs(loop.repo_root)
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
            creator, false_claim = creation_claim(phases, index)
            if creator is not None:
                print(f"{line}\n        target={phase.target} [project]  "
                      f"(created by P{creator.id})")
                continue
            errors.append(f"phase P{phase.id}: {false_claim or e}")
            print(f"{line}\n        target=INVALID")
    # A plan that does not parse is no plan of the split step's: its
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
        detail = {"gate": f"gate waived, substitute: {ruling.substitute_text}",
                  "accept": f"red {ruling.verb} accepted",
                  "prd": "prd authorized"}[ruling.kind]
        try:
            root = loop._resolve_target(ruling.target).git_root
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


def cmd_status(args) -> None:
    slice_dir = Path(args.slice_dir).resolve()
    state = _read_json(slice_dir / "state.json")
    if not state:
        print("no state.json — the run loop has not started this slice")
        return
    # bailout.json is unlinked at the start of every run, so one present
    # means this run stopped in the stage run_phase names.
    bailed = " (bailed)" if (slice_dir / "bailout.json").exists() else ""
    print(f"slice {state['slice']}  run_phase={state['run_phase']}{bailed}  "
          f"generation={state.get('generation', 0)}  "
          f"bail-outs={len(state.get('bailouts', []))}")
    print(f"  {driver_line(state.get('driver'), slice_dir / 'run.lock')}")
    if isinstance(state.get("spec_unpushed"), dict):
        print(f"  {spec_unpushed_line(state['spec_unpushed'])}")
    fx = state.get("fixes")
    if isinstance(fx, dict):
        print(f"  fixes pass: stage {fx.get('stage')}"
              + (f", {fx['outcome']}" if fx.get("outcome") else "")
              + (f" — {fx['reason']}" if fx.get("reason") else ""))
        for line in fixes_lines(fx):
            print(f"    {line}")
    for pid in state.get("known_phases", []):
        ps = state.get("phases", {}).get(pid)
        if not ps:
            print(f"  P{pid}: pending")
            continue
        print(f"  P{pid}: {ps['status']}"
              + (f" (stage {ps['stage']})" if ps.get("stage") else "")
              + f"  executor×{ps['executor_rounds']} "
                f"gate×{ps.get('gate_runs', 0)}")
    rv = state.get("review")
    if isinstance(rv, dict) and rv.get("runs"):
        print(f"  slice review: {rv['runs']} review(s), round "
              f"{rv.get('round')} of its cycle"
              + (", fix phases open" if rv.get("open") else "")
              + (", a question open" if rv.get("question") else ""))
    for h in state.get("history", [])[-8:]:
        print(f"  {h['ts']}  {('P' + h['phase']) if h.get('phase') else '-'}"
              f"  {h['role']} r{h['round']} → {h['outcome']}")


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
    run_p.set_defaults(func=cmd_run)

    fixes_p = sub.add_parser(
        "fixes", help="the fixes pass, once the close-out is answered: the "
                      "wrap-up makes what the continuation marked fix now "
                      "(close_out.py fix-now) on branches of its own, gated "
                      "once over the stack, landed, pushed and recorded; exit "
                      "0 whatever became of the fixes (state.json's `fixes`, "
                      "`wait`'s end lines), 130 interrupted, 7 halted, 2 or 3 "
                      "refused at the start, 3 a repo it cannot set up "
                      "(bailout.json's `fixes_setup`, every fix now mark "
                      "left on)")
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
    fixes_p.set_defaults(func=cmd_fixes)

    progress_p = sub.add_parser(
        "progress", help="the close-out continuation's publish of its own "
                         "step to Pilot, beside the fixes pass's; exits 0 "
                         "whatever Pilot answered, 2 under a running driver")
    progress_p.add_argument("slice_dir", help="path to the slice folder, "
                                              "slices/completed/ included")
    progress_p.add_argument("--close-out", dest="close_out", required=True,
                            choices=(PROGRESS_START, *pilot_progress.STATES),
                            help="start before the close-out's first step, "
                                 "which lists it and starts it; done after "
                                 "its last, with its seconds; pending or "
                                 "active makes one of start's two moves")
    progress_p.set_defaults(func=cmd_progress)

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
